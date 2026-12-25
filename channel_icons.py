"""Synchronise public exteraGram artwork, optionally making a separate local preview."""

import argparse
import asyncio
import hashlib
import json
import logging
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import aiohttp
from telethon import TelegramClient, functions, types
from telethon.errors import RPCError
from telethon.sessions import MemorySession

from catalog_api import _item, _read_catalog, _catalog_from_db, identity, TABLES
from common import db, DATA, ROOT
from core.channel_parser import parse_channel_post
from core.runtime_config import merge_secrets, read_secrets
from covers import DEST, save_image
from plugin_metadata import document_metadata, icon_ref, MAX_SOURCE, MAX_BUNDLE

POST = re.compile(r"https://t\.me/exterapluginssup/([1-9][0-9]*)", re.I)
CACHE = ROOT / ".icon-cache"
PREVIEW = CACHE / "catalog.sqlite3"
CHANNEL = "exteraPluginsSup"


def publications(kind):
    with closing(db("catalog")) as conn:
        for (raw,) in conn.execute(
            f"SELECT payload FROM {TABLES[kind]} WHERE status='published'"
        ):
            data = json.loads(raw)
            if _item(data, kind, "ru") is None:
                continue
            post = data.get("channel_message") or {}
            pattern = (
                POST
                if kind == "plugin"
                else re.compile(r"https://t\.me/exteraicons/([1-9][0-9]*)", re.I)
            )
            match = pattern.fullmatch(post.get("link") or "")
            if match and int(match[1]) == post.get("message_id"):
                yield post["message_id"], data


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


async def latest_id():
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=18)
    ) as session:
        async with session.get(
            "https://t.me/s/" + CHANNEL, allow_redirects=False
        ) as response:
            response.raise_for_status()
            page = await response.text()
    return max(
        int(v) for v in re.findall(r'data-post="exteraPluginsSup/(\d+)"', page, re.I)
    )


async def inspect(client, message):
    suffix = Path(message.file.name).suffix.lower()
    if suffix not in (".plugin", ".elyx", ".eaf"):
        return
    if not 0 < message.file.size <= (MAX_SOURCE if suffix == ".plugin" else MAX_BUNDLE):
        return
    path = CACHE / f"{message.document.id}.json"
    if path.exists():
        meta = json.loads(path.read_text())
        if meta["status"] != "no_metadata":
            return meta
    raw = await asyncio.wait_for(client.download_media(message, file=bytes), timeout=60)
    if not raw or len(raw) != message.file.size:
        raise ValueError("Incomplete document")
    info = await asyncio.to_thread(document_metadata, raw, suffix)
    ref = icon_ref(info.get("__icon__"))
    meta = dict(
        sha256=hashlib.sha256(raw).hexdigest(),
        ref=ref,
        status="sticker"
        if ref
        else "unsupported"
        if info.get("__icon__")
        else "no_icon"
        if info
        else "no_metadata",
        version=str(info.get("__version__") or "")[:64],
    )
    write_json(path, meta)
    return meta


def public_fields(row):
    fields = {
        k: row[k]
        for k in ("slug", "status", "published_at", "category", "categories", "version")
        if k in row
    }
    for lang in ("ru", "en", "ua", "zh"):
        fields[lang] = {
            k: v
            for k, v in (row.get(lang) or {}).items()
            if k in ("name", "version", "description", "usage", "min_version")
            and isinstance(v, str)
        }
    fields["authors"] = {
        k: v
        for k, v in (row.get("authors") or {}).items()
        if k in ("ru", "en", "ua", "zh") and isinstance(v, str)
    }
    fields["file"] = {
        k: v
        for k, v in (row.get("file") or {}).items()
        if k in ("file_name", "file_size")
    }
    fields["channel_message"] = {
        k: v
        for k, v in row["channel_message"].items()
        if k in ("date", "link", "message_id")
    }
    fields["settings"] = {"has_ui": (row.get("settings") or {}).get("has_ui") is True}
    fields["updates"] = [
        {"date": u["date"]}
        for u in row.get("updates") or []
        if isinstance(u, dict) and isinstance(u.get("date"), str)
    ]
    return fields


def synced_row(original, message, meta, cutoff):
    post = parse_channel_post(
        message.message or "", message_id=message.id, message_date=message.date
    )
    parsed = (
        post.to_catalog_entry(0, CHANNEL)
        if post and post.is_plugin and (post.ru.get("name") or post.en.get("name"))
        else None
    )
    if not original and not parsed:
        return
    row = public_fields(original or parsed)
    current = _item(row, "plugin", "ru")
    version = meta["version"]
    if original and parsed and message.edit_date and message.edit_date > cutoff:
        new = public_fields(parsed)
        for key in ["ru", "en", "authors", "category", "categories", "settings"]:
            if new.get(key):
                row[key] = new[key]
        if version and current["version"] and version != current["version"]:
            row["updates"].append({"date": message.edit_date.isoformat()})
    if version or current["version"]:
        row["version"] = version or current["version"]
        for lang in ("ru", "en"):
            row[lang]["version"] = row["version"]
    row["file"] = {"file_name": message.file.name, "file_size": message.file.size}
    return row


def save_preview(rows, icons):
    with NamedTemporaryFile(dir=CACHE, delete=False) as temp:
        target = Path(temp.name)
    try:
        with closing(sqlite3.connect(target)) as conn:
            for table, values in (("plugins_items", rows), ("icons_items", icons)):
                conn.execute(f"CREATE TABLE {table}(status TEXT,payload TEXT)")
                conn.executemany(
                    f"INSERT INTO {table} VALUES ('published',?)",
                    ((json.dumps(value, ensure_ascii=False),) for value in values),
                )
            conn.commit()
        target.replace(PREVIEW)
    finally:
        target.unlink(missing_ok=True)


async def collect(client, preview):
    channel = await client.get_entity(CHANNEL)
    links = dict(publications("plugin"))
    items = _read_catalog("plugin", "ru")[0]
    known = {
        int(p["link"].rsplit("/", 1)[1]): p for p in items if POST.fullmatch(p["link"])
    }
    dates = [d for p in items for d in (p["published_at"], p["updated_at"]) if d]
    cutoff = datetime.fromisoformat(max(dates))
    ids = set(links)
    if preview:
        end = await latest_id()
        if end - max(ids) > 2000:
            raise ValueError("Catalog is too old for incremental preview")
        ids.update(range(max(ids) + 1, end + 1))
    messages = {}
    ids = sorted(ids, reverse=True)
    for i in range(0, len(ids), 80):
        batch = await asyncio.wait_for(
            client.get_messages(channel, ids=ids[i : i + 80]), timeout=95
        )
        messages.update({m.id: m for m in batch if m and m.document and m.file.name})
        print("Проверено постов", min(i + 80, len(ids)), "из", len(ids), flush=True)
    if len(messages) < len(links) * 0.85:
        raise RuntimeError("Channel result incomplete")
    stats = Counter()
    stats["unavailable"] = len(set(links) - messages.keys())
    queue = asyncio.Semaphore(3)
    results = {}
    rows = {}

    async def work(mid, message):
        original = links.get(mid)
        if not original and "#plugins" not in (message.message or "").lower():
            return
        async with queue:
            meta = await inspect(client, message)
        if meta is None:
            stats["unsupported_file"] += 1
            return
        if not preview:
            doc = original.get("file") or {}
            if doc.get("sha256") and doc["sha256"] != meta["sha256"]:
                stats["changed"] += 1
                return
            if (
                doc.get("file_name")
                and doc["file_name"].casefold() != message.file.name.casefold()
            ) or (
                meta["version"]
                and known[mid]["version"]
                and meta["version"] != known[mid]["version"]
            ):
                stats["changed"] += 1
                return
        else:
            row = synced_row(original, message, meta, cutoff)
            if not row:
                return
            rows[mid] = row
        results[mid] = meta
        stats[meta["status"]] += 1

    await asyncio.gather(*(work(mid, m) for mid, m in messages.items()))
    if preview:
        if len(rows) < len(links) * 0.85:
            raise RuntimeError("Incomplete preview")
        save_preview(
            [rows[mid] for mid in sorted(rows)],
            [public_fields(v) for _, v in publications("icon")],
        )
    write_json(
        CACHE / "posts.json", {str(mid): messages[mid].document.id for mid in results}
    )
    print("Документы", len(results), dict(stats), flush=True)
    return results


def preview_items():
    with closing(sqlite3.connect(PREVIEW.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return _catalog_from_db(conn, "plugin", "ru")[0]


async def stickers(client, items, results):
    groups = {}
    for item in items:
        match = POST.fullmatch(item["link"])
        info = results.get(int(match[1])) if match else None
        if not info or not info["ref"]:
            continue
        pack, idx = info["ref"]
        groups.setdefault(pack, {}).setdefault(idx, []).append(identity(item))
    stats = Counter()
    queue = asyncio.Semaphore(3)

    async def fetch(pack, indices):
        async with queue:
            pending = {
                index: keys
                for index, keys in indices.items()
                if any(not (DEST / (key + ".webp")).is_file() for key in keys)
            }
            if not pending:
                return
            try:
                response = await client(
                    functions.messages.GetStickerSetRequest(
                        types.InputStickerSetShortName(pack), hash=0
                    )
                )
            except RPCError as e:
                stats[type(e).__name__] += sum(len(g) for g in pending.values())
                return
            for index, keys in pending.items():
                if not 0 <= index < len(response.documents):
                    stats["out_of_range"] += len(keys)
                    continue
                doc = response.documents[index]
                thumb = (
                    None
                    if doc.mime_type == "image/webp" and doc.size <= 1024**2
                    else -1
                )
                try:
                    raw = await client.download_media(doc, file=bytes, thumb=thumb)
                    if not raw:
                        raise ValueError
                    for key in keys:
                        save_image(raw, key, DEST)
                    stats["downloaded"] += len(keys)
                except (OSError, ValueError, RPCError) as e:
                    stats[type(e).__name__] += len(keys)

    await asyncio.gather(*(fetch(pack, indices) for pack, indices in groups.items()))
    print("Стикеры", dict(stats), flush=True)
    print(
        "Карточек с обложками",
        sum((DEST / (identity(i) + ".webp")).exists() for i in items),
        "из",
        len(items),
        flush=True,
    )


async def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    CACHE.mkdir(exist_ok=True, mode=0o700)
    conf = merge_secrets({}, read_secrets(DATA / "private" / "runtime.json"))
    cred = conf.get("bot_mtproto") or conf["userbot"]
    c = TelegramClient(
        MemorySession(),
        int(cred["api_id"]),
        cred["api_hash"],
        receive_updates=False,
        connection_retries=2,
        request_retries=2,
        timeout=12,
    )
    try:
        await c.start(bot_token=conf["bot_token"])
        result = await collect(c, args.preview)
        items = preview_items() if args.preview else _read_catalog("plugin", "ru")[0]
        await stickers(c, items, result)
    finally:
        await c.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
