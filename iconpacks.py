"""Public @exteraIcons sync. Only locally rasterized PNG previews are served."""

import asyncio
import hashlib
import json
import logging
import math
import random
import re
import tempfile
import zipfile
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import aiohttp
from aiohttp import web
from PIL import Image

from common import DATA, ROOT

CHANNEL = "exteraIcons"
PACKS = DATA / "packs"
LEGACY_PACKS = ROOT / ".icon-cache" / "packs"
MANIFEST = PACKS / "manifest.json"
MAX_PACK = 16 * 1024**2
MAX_ICON = 1024**2
POST = re.compile(r"https://t\.me/exteraIcons/([1-9][0-9]*)", re.IGNORECASE)
DIGEST = re.compile(r"[0-9a-f]{64}")
PREFERRED = (
    "msg_photo_switch2",
    "player_new_repeatall",
    "msg_satellite",
    "msg_sticker",
    "settings_wallet",
    "mini_call_out_16",
    "msg_voice_unmuted",
    "mini_mention_filled_16",
    "voice_volume_mini",
    "msg_mention",
    "msg_jobtitle",
    "qr_flashlight",
    "msg_rate_up",
)


@lru_cache(maxsize=2)
def _load(path, stamp):
    rows = json.loads(path.read_bytes())
    return {
        link.lower(): row
        for row in rows
        if POST.fullmatch(link := row["channel_message"]["link"])
    }


def _index():
    for path in (MANIFEST, LEGACY_PACKS / "manifest.json"):
        try:
            return _load(path, path.stat().st_mtime_ns)
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return {}


def publications():
    return list(_index().values())


def enrich(item):
    row = _index().get(item["link"].lower())
    if not row:
        return
    item.update(
        name=row["ru"]["name"],
        author=row["authors"]["ru"],
        version=row["version"],
        icon_count=row["icon_count"],
    )
    if row.get("empty_pack"):
        item["empty_pack"] = True
    for key in ("cover", "cover_alt"):
        digest = row.get(key)
        if digest and DIGEST.fullmatch(digest) and (
            (PACKS / f"{digest}.png").is_file()
            or (LEGACY_PACKS / f"{digest}.png").is_file()
        ):
            item[key] = f"/api/packs/{digest}.png"


async def _preview(request):
    name = request.match_info["digest"] + ".png"
    for base in (PACKS, LEGACY_PACKS):
        path = base / name
        if not path.is_symlink() and path.is_file():
            return web.FileResponse(
                path, headers={"Cache-Control": "public, max-age=31536000, immutable"}
            )
    raise web.HTTPNotFound()


def setup(app):
    app.router.add_get(r"/api/packs/{digest:[0-9a-f]{64}}.png", _preview)


def _metadata(archive):
    entries = archive.infolist()
    if (
        len(entries) > 3000
        or len({i.filename for i in entries}) != len(entries)
        or sum(i.file_size for i in entries) > 100 * 1024**2
    ):
        raise ValueError("Invalid archive")
    for entry in entries:
        name = entry.filename.rstrip("/")
        if (
            entry.file_size > min(10 * 1024**2, 250 * entry.compress_size)
            or entry.flag_bits & 1
            or entry.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
            or "\\" in name
            or any(p in ("", ".", "..") for p in name.split("/"))
        ):
            raise ValueError("Invalid archive member")
    if archive.getinfo("metadata.json").file_size > 256 * 1024:
        raise ValueError("Metadata too large")
    # Android's JSONObject accepts whole-line comments, e.g. EmptyPack.
    body = archive.read("metadata.json").decode("utf-8-sig")
    meta = json.loads(re.sub(r"(?m)^[ \t]*//[^\n]*", "", body))
    if not isinstance(meta, dict) or not isinstance(meta.get("icons"), dict):
        raise TypeError("Invalid metadata")
    for key in ("packName", "packId"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise ValueError("Missing pack name/id")
    if meta["packId"] in (".", "..") or re.search(r"[/\\]", meta["packId"]):
        raise ValueError("Bad pack id")
    return meta


def _svg(raw):
    import resvg_py

    text = raw.decode("utf-8-sig")
    if len(text) > 65536 or re.search(r"<!(?!--)", text):
        raise ValueError("Unsupported SVG")
    root = ElementTree.fromstring(text)
    allowed = {
        "svg",
        "path",
        "g",
        "rect",
        "circle",
        "polygon",
        "polyline",
        "line",
        "ellipse",
        "defs",
        "linearGradient",
        "radialGradient",
        "stop",
        "clipPath",
        "mask",
    }
    for index, node in enumerate(root.iter()):
        if index > 512 or node.tag.split("}")[-1] not in allowed:
            raise ValueError("Unsupported SVG element")
        if any(k.lower().endswith("href") for k in node.attrib):
            raise ValueError("External reference")
    return resvg_py.svg_to_bytes(
        svg_string=text, width=144, height=144, max_depth=48, skip_system_fonts=True
    )


def _symbol(archive, file):
    if archive.getinfo(file).file_size > MAX_ICON:
        raise ValueError("Icon too large")
    raw = archive.read(file)
    if file.lower().endswith(".svg"):
        raw = _svg(raw)
    with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as img:
        if img.width * img.height > 4_194_304:
            raise ValueError("Bitmap too large")
        return (
            img.convert("RGBA")
            .getchannel("A")
            .resize((144, 144), Image.Resampling.LANCZOS)
        )


def _orbit(icons):
    # exteraGram IconPackPreviewView.drawCircularLayout: center + two staggered rings.
    image = Image.new("L", (516, 516))
    for index in range(13):
        size, radius, alpha, offset = (
            (36, 0, 1, 0)
            if index == 0
            else (24, 46, 0.7, 0)
            if index <= 6
            else (20, 72, 0.3, 30)
        )
        angle = math.radians((index - 1) * 60 + offset)
        x = round((86 + radius * math.cos(angle) - size / 2) * 3)
        y = round((86 + radius * math.sin(angle) - size / 2) * 3)
        mask = icons[index % len(icons)].resize(
            (size * 3, size * 3), Image.Resampling.LANCZOS
        )
        image.paste(mask.point(lambda val, a=alpha: val * a), (x, y))
    result = Image.new("RGBA", image.size, "white")
    result.putalpha(image)
    buf = BytesIO()
    result.save(buf, format="PNG")
    return buf.getvalue()


def render(raw):
    if not 0 < len(raw) <= MAX_PACK:
        raise ValueError("Invalid size")
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        meta = _metadata(archive)
        mapping = meta["icons"]
        names = list(mapping)
        random.Random(hashlib.sha256(raw).digest()).shuffle(names)
        files = dict.fromkeys(mapping[k] for k in (*PREFERRED, *names) if k in mapping)
        symbols = []
        for i, file in enumerate(files):
            if i >= 80 or len(symbols) == 26:
                break
            try:
                mask = _symbol(archive, file)
            except (
                OSError,
                KeyError,
                TypeError,
                ValueError,
                ElementTree.ParseError,
                Image.DecompressionBombError,
            ):
                continue
            if mask.getbbox() or len(files) == 1:
                symbols.append(mask)
    if not symbols:
        raise ValueError("No compatible icons")
    fields = {
        "name": meta["packName"].strip()[:128],
        "author": str(meta.get("author") or "")[:160],
        "version": str(meta.get("version") or "1.0")[:64],
        "icon_count": len(mapping),
    }
    if not symbols[0].getbbox():
        fields["empty_pack"] = True
        return fields, []
    frames = [_orbit(symbols[:13])]
    if len(symbols) == 26:
        frames.append(_orbit(symbols[13:]))
    return fields, frames


def _atomic(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(raw)
    Path(tmp.name).replace(path)


def _entry(raw, message):
    from core.channel_parser import parse_channel_post

    fields, frames = render(raw)
    parsed = parse_channel_post(message.message or "")
    caption = parsed.ru if parsed else {}
    name = fields.pop("name")
    author = fields.pop("author") or caption.get("author", "")
    stamp = message.date.isoformat()
    row = dict(
        fields,
        status="published",
        slug=parsed.get_slug()
        if parsed and caption.get("name")
        else f"icons-{message.id}",
        published_at=stamp,
        ru={"name": name},
        en={"name": name},
        authors={"ru": author, "en": author},
        channel_message={
            "link": f"https://t.me/{CHANNEL}/{message.id}",
            "message_id": message.id,
            "date": stamp,
            "views": message.views or 0,
        },
        file={"file_size": len(raw), "file_name": Path(message.file.name).name},
        source_id=str(message.document.id),
    )
    try:
        updated = datetime.strptime(caption["updated_on"], "%d.%m.%y").replace(
            tzinfo=message.date.tzinfo
        )
        if updated.date() > message.date.date():
            row["updates"] = [{"date": updated.isoformat()}]
    except (KeyError, ValueError):
        pass
    for key, frame in zip(("cover", "cover_alt"), frames):
        digest = hashlib.sha256(frame).hexdigest()
        _atomic(PACKS / f"{digest}.png", frame)
        row[key] = digest
    return row


async def _latest_id():
    async with (
        aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=18)) as session,
        session.get("https://t.me/s/" + CHANNEL, allow_redirects=False) as response,
    ):
        response.raise_for_status()
        page = await response.text()
    return max(
        int(v)
        for v in re.findall(r'data-post="exteraIcons/(\d+)"', page, re.IGNORECASE)
    )


async def sync(client):
    PACKS.mkdir(mode=0o700, parents=True, exist_ok=True)
    end = await _latest_id()
    if end > 2000:
        raise ValueError("Channel too large for full scan")
    entity = await client.get_entity(CHANNEL)
    old = _index()
    rows = []
    for start in range(1, end + 1, 80):
        batch = await asyncio.wait_for(
            client.get_messages(
                entity, ids=list(range(start, min(start + 80, end + 1)))
            ),
            timeout=95,
        )
        for msg in batch:
            if not (
                msg
                and msg.document
                and msg.file.name
                and msg.file.name.lower().endswith(".icons")
                and 0 < msg.file.size <= MAX_PACK
            ):
                continue
            prev = old.get(f"https://t.me/{CHANNEL.lower()}/{msg.id}")
            if (
                prev
                and prev["source_id"] == str(msg.document.id)
                and all(
                    (PACKS / f"{prev[k]}.png").is_file()
                    for k in ("cover", "cover_alt")
                    if k in prev
                )
            ):
                rows.append(
                    dict(
                        prev,
                        channel_message=dict(
                            prev["channel_message"], views=msg.views or 0
                        ),
                    )
                )
                continue
            raw = await asyncio.wait_for(
                client.download_media(msg, file=bytes), timeout=60
            )
            if not raw or len(raw) != msg.file.size:
                raise ValueError("Incomplete document")
            rows.append(await asyncio.to_thread(_entry, raw, msg))
    if not rows or len(rows) < len(old) * 0.85:
        raise RuntimeError("Channel response incomplete")
    _atomic(MANIFEST, json.dumps(rows, ensure_ascii=False).encode())
    print(
        "Наборов @exteraIcons",
        len(rows),
        "с видимыми иконками",
        sum("cover" in row for row in rows),
    )


async def run():
    from core.runtime_config import merge_secrets, read_secrets
    from telethon import TelegramClient
    from telethon.sessions import MemorySession

    logging.disable(logging.CRITICAL)
    conf = merge_secrets({}, read_secrets(DATA / "private" / "runtime.json"))
    cred = conf.get("bot_mtproto") or conf["userbot"]
    client = TelegramClient(
        MemorySession(),
        int(cred["api_id"]),
        cred["api_hash"],
        receive_updates=False,
        connection_retries=2,
        request_retries=2,
        timeout=12,
    )
    try:
        await client.start(bot_token=conf["bot_token"])
        await sync(client)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as exc:  # noqa: BLE001 - never include Telegram credentials in logs
        raise SystemExit(type(exc).__name__) from None
