"""Offline import of plugin artwork. Only decoded sticker thumbnails reach static/."""

import argparse
import asyncio
import hashlib
import io
import json
import logging
import re
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps

from catalog_api import _read_catalog, identity
from plugin_metadata import icon_ref, document_metadata, MAX_SOURCE, MAX_BUNDLE
from common import DATA
from core.runtime_config import read_secrets, merge_secrets

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "static" / "covers"


def read_ref(path, expected=None):
    ext = path.suffix.lower()
    if (
        ext not in (".plugin", ".elyx", ".eaf")
        or path.is_symlink()
        or not path.is_file()
    ):
        return
    if path.stat().st_size > (MAX_SOURCE if ext == ".plugin" else MAX_BUNDLE):
        return
    raw = path.read_bytes()
    if expected and hashlib.sha256(raw).hexdigest() != expected:
        return
    return icon_ref(document_metadata(raw, ext).get("__icon__"))


def archived(root, items):
    published = {
        str(r["id"])
        for r in json.loads((root / "all-requests.json").read_text())["requests"]
        if r.get("status") == "published"
    }
    index = defaultdict(set)
    catalog = {(it["file_name"], it["version"]): it for it in items}
    freq = Counter((it["file_name"], it["version"]) for it in items)
    for f in json.loads((root / "all-files-manifest.json").read_text()):
        digest = f["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest):
            continue
        for name in f["names"]:
            meta = f["metadata"] or {}
            key = (name, str(meta.get("version") or ""))
            item = catalog.get(key)
            if not item or freq[key] != 1:
                continue
            if not published.intersection(f["request_ids"]):
                # Older files from the bot have no request record. Match all public metadata.
                if f["request_ids"] or not any(
                    src.startswith("telegram:exteraPluginsRobot:")
                    for src in f.get("sources", [])
                ):
                    continue
                author = item["author"].split("|")[0].strip().casefold()
                raw = str(meta.get("author") or "").strip().casefold()
                handles = re.findall(r"@[a-z0-9_]+", author)
                same = author == raw or (
                    handles
                    and handles == re.findall(r"@[a-z0-9_]+", raw)[: len(handles)]
                )
                if not author or not same or meta.get("name") != item["name"]:
                    continue
            index[key].add(digest)
    return index


def sources(items, folder, history):
    index = archived(history, items) if history else {}
    names = Counter(it["file_name"] for it in items)
    for item in items:
        name = item["file_name"]
        if not name.lower().endswith((".plugin", ".elyx", ".eaf")) or not item["link"]:
            continue
        ref = (
            read_ref(folder / name)
            if folder and names[name] == 1 and Path(name).name == name
            else None
        )
        matches = index.get((name, item["version"]), set())
        if (
            not ref
            and item["version"]
            and name.lower().endswith(".plugin")
            and len(matches) == 1
        ):
            digest = next(iter(matches))
            ref = read_ref(
                history / "all-submission-files" / (digest + ".plugin"), digest
            )
        if ref:
            yield identity(item), ref


def save_image(raw, key, dest):
    if len(raw) > 1024 * 1024 or not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError
    with Image.open(io.BytesIO(raw), formats=["WEBP", "PNG", "JPEG"]) as pic:
        if max(pic.size) > 2048:
            raise ValueError
        out = ImageOps.contain(pic.convert("RGBA"), (320, 320))
        dest.mkdir(exist_ok=True, parents=True)
        thumb = Image.frombytes("RGBA", out.size, out.tobytes())
        buf = io.BytesIO()
        thumb.save(buf, "WEBP", quality=90)
        (dest / (key + ".webp")).write_bytes(buf.getvalue())


async def download(refs, bot, local, dest):
    cache = {}
    count = 0
    for key, (pack, number) in refs:
        try:
            if (dest / (key + ".webp")).is_file():
                continue
            if local:
                path = local / pack / (str(number) + ".webp")
                if (
                    not path.is_file()
                    or path.is_symlink()
                    or not path.resolve().is_relative_to(local.resolve())
                    or path.stat().st_size > 1024 * 1024
                ):
                    continue
                raw = path.read_bytes()
            else:
                if pack not in cache:
                    cache[pack] = (await bot.get_sticker_set(name=pack)).stickers
                sticker = cache[pack][number]
                file = (
                    sticker.thumbnail
                    if sticker.is_animated or sticker.is_video
                    else sticker
                )
                if not file or not file.file_size or file.file_size > 1024 * 1024:
                    continue
                raw = (await bot.download(file)).getvalue()
                await asyncio.sleep(0.2)
            save_image(raw, key, dest)
            count += 1
        except (IndexError, OSError, ValueError, Image.DecompressionBombError):
            continue
        except Exception as exc:
            from aiogram.exceptions import TelegramBadRequest

            if not isinstance(exc, TelegramBadRequest):
                raise
    return count


_checked_live: set[tuple[str, str]] = set()


async def sync_live_covers(bot, limit: int = 30) -> int:
    from contextlib import closing
    import catalog_api
    from common import db

    dest = DATA / "covers"
    dest.mkdir(parents=True, exist_ok=True)
    index_path = dest / "index.json"
    try:
        live_idx = json.loads(index_path.read_bytes())
    except (OSError, ValueError):
        live_idx = {}
    by_link = dict(live_idx.get("by_link") or {})
    by_slug = dict(live_idx.get("by_slug") or {})

    items, _ = catalog_api._read_catalog("plugin", "ru")
    items_by_slug = {it["slug"]: it for it in items}

    candidates = []
    with closing(db("catalog")) as conn:
        rows = conn.execute(
            "SELECT slug, payload FROM plugins_items ORDER BY sort_order DESC"
        ).fetchall()
    for row in rows:
        slug = row["slug"]
        it = items_by_slug.get(slug)
        if not it or not it.get("link"):
            continue
        key = identity(it)
        if catalog_api._cover_exists(key + ".webp"):
            continue
        if catalog_api.cover_for(slug, it["link"]):
            continue
        try:
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            continue
        finfo = payload.get("file") or {}
        file_id = finfo.get("file_id")
        ext = "." + str(finfo.get("file_extension") or "").lstrip(".").lower()
        if not file_id or ext not in (".plugin", ".elyx", ".eaf"):
            continue
        if (key, file_id) in _checked_live:
            continue
        candidates.append((key, slug, it["link"], file_id, ext))
        if len(candidates) >= limit:
            break

    if not candidates:
        return 0

    sticker_cache = {}
    saved = 0
    for key, slug, link, file_id, ext in candidates:
        _checked_live.add((key, file_id))
        try:
            tg_file = await bot.get_file(file_id)
            max_bytes = MAX_SOURCE if ext == ".plugin" else min(MAX_BUNDLE, 25 * 1024 * 1024)
            if not tg_file or not tg_file.file_path or (tg_file.file_size and tg_file.file_size > max_bytes):
                continue
            buf = await bot.download_file(tg_file.file_path)
            raw_plugin = buf.read() if hasattr(buf, "read") else bytes(buf)
            ref = icon_ref(document_metadata(raw_plugin, ext).get("__icon__"))
            if not ref:
                continue
            pack, number = ref
            if pack not in sticker_cache:
                sticker_cache[pack] = (await bot.get_sticker_set(name=pack)).stickers
            sticker = sticker_cache[pack][number]
            sfile = (
                sticker.thumbnail
                if sticker.is_animated or sticker.is_video
                else sticker
            )
            if not sfile or (sfile.file_size and sfile.file_size > 1024 * 1024):
                continue
            sbuf = await bot.download(sfile)
            raw_img = sbuf.getvalue() if hasattr(sbuf, "getvalue") else sbuf.read()
            save_image(raw_img, key, dest)
            fname = key + ".webp"
            by_link[link.lower()] = fname
            by_slug[slug.lower()] = fname
            saved += 1
            await asyncio.sleep(0.25)
        except Exception:
            continue

    if saved:
        index_path.write_text(
            json.dumps({"by_link": by_link, "by_slug": by_slug}, ensure_ascii=False)
        )
        catalog_api.invalidate_cache()
    return saved


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", type=Path)
    parser.add_argument("--published", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--telegram", action="store_true")
    mode.add_argument("--stickers", type=Path)
    args = parser.parse_args()
    refs = list(sources(_read_catalog("plugin", "ru")[0], args.published, args.history))
    print("Ссылок на иконки", len(refs))
    if args.telegram:
        from aiogram import Bot

        logging.disable(logging.CRITICAL)
        config = merge_secrets({}, read_secrets(DATA / "private" / "runtime.json"))
        async with Bot(config["bot_token"]) as bot:
            count = await download(refs, bot, None, DEST)
    elif args.stickers:
        count = await download(refs, None, args.stickers, DEST)
    else:
        return
    print("Обложек сохранено", count)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        raise SystemExit("Импорт прерван (" + type(exc).__name__ + ")") from None
