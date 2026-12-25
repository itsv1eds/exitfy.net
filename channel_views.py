"""Refresh public post view counts without downloading media or recording viewers."""

import asyncio
import json
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile

from telethon import TelegramClient
from telethon.sessions import MemorySession

from catalog_api import POST, VIEWS, _read_catalog
from common import DATA


async def collect(client, channel, ids):
    result = {}
    if not ids:
        return result
    entity = await client.get_entity(channel)
    for start in range(0, len(ids), 80):
        batch = ids[start : start + 80]
        messages = await asyncio.wait_for(client.get_messages(entity, ids=batch), 95)
        for msg in messages:
            if (
                msg
                and msg.id in batch
                and msg.document
                and type(msg.views) is int
                and msg.views >= 0
            ):
                result[f"https://t.me/{channel.lower()}/{msg.id}"] = msg.views
    if len(result) < len(ids) * 0.85:
        raise RuntimeError("Incomplete Telegram response")
    return result


def post_ids(kind, channel):
    rows, _ = _read_catalog(kind, "ru")
    return sorted(
        {
            int(match[1])
            for item in rows
            if (match := POST.fullmatch(item["link"]))
            and item["link"].lower().startswith(f"https://t.me/{channel.lower()}/")
        }
    )


async def sync(client):
    views = {}
    for kind, channel in (("plugin", "exteraPluginsSup"), ("icon", "exteraIcons")):
        ids = post_ids(kind, channel)
        counts = await collect(client, channel, ids)
        print(f"@{channel}: {len(counts)} / {len(ids)}", flush=True)
        views.update(counts)
    if not views:
        raise ValueError("Catalog is empty")
    VIEWS.parent.mkdir(exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=VIEWS.parent, mode="w", delete=False) as tmp:
        path = Path(tmp.name)
        json.dump(views, tmp, sort_keys=True)
    path.replace(VIEWS)


async def run():
    from core.runtime_config import merge_secrets, read_secrets

    logging.disable(logging.CRITICAL)
    config = merge_secrets({}, read_secrets(DATA / "private" / "runtime.json"))
    cred = config.get("bot_mtproto") or config["userbot"]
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
        await client.start(bot_token=config["bot_token"])
        await sync(client)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as exc:  # noqa: BLE001 — keep Telegram credentials out of logs
        raise SystemExit(type(exc).__name__) from None
