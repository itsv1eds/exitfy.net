import html
import json
import re
from contextlib import closing
from pathlib import Path

import catalog_api
import common
import post_text
from bot import cache
from core import audit_store, storage
from core.categories import categories_for

CHANNEL = "exteraplugintest"
SOURCES = {"plugin": "exteraPluginsSup", "icon": "exteraIcons"}
TAGS = {
    "b": "b",
    "i": "i",
    "u": "u",
    "s": "s",
    "code": "code",
    "pre": "pre",
    "spoiler": "tg-spoiler",
    "text": "blockquote",
    "link": "a",
}


def _markup(nodes, level=0):
    if not isinstance(nodes, list) or level > 16:
        raise ValueError("Invalid public post nodes")
    pieces = []
    for node in nodes:
        if isinstance(node, str):
            pieces.append(html.escape(node, quote=False))
            continue
        tag = TAGS[node["kind"]]
        href = node.get("href") if tag == "a" else None
        attr = f' href="{html.escape(href, quote=True)}"' if href else ""
        pieces.append(f"<{tag}{attr}>{_markup(node['children'], level + 1)}</{tag}>")
    return "".join(pieces)


def _text(item, field):
    plain = item.get(field) or ""
    nodes = item.get(field + "_nodes")
    if nodes:
        raw = _markup(nodes)
        if post_text.parse(raw) == (plain, nodes):
            return raw
    return html.escape(plain, quote=False)


def _seed(kind, items, artwork):
    rows = []
    for item in items:
        match = re.fullmatch(
            r"https://t\.me/" + SOURCES[kind] + r"/([1-9][0-9]*)", item["link"], re.I
        )
        if not match or item["type"] != kind:
            raise ValueError("Invalid public channel")
        cover = {}
        for key in ("cover", "cover_alt"):
            url = item.get(key)
            if not url:
                continue
            pattern = (
                r"/static/covers/[0-9a-f]{64}\.webp"
                if kind == "plugin"
                else r"/api/packs/[0-9a-f]{64}\.png"
            )
            if not re.fullmatch(pattern, url):
                raise ValueError("Invalid artwork")
            cover[key] = url
        if kind == "icon":
            if type(item.get("icon_count")) is int:
                cover["icon_count"] = item["icon_count"]
            if item.get("empty_pack") is True:
                cover["empty_pack"] = True
        artwork[catalog_api.identity(item)] = cover
        published = item.get("published_at")
        updated = item.get("updated_at")
        categories = categories_for(item)
        rows.append(
            {
                "status": "published",
                "slug": item["slug"],
                "version": item["version"],
                "categories": categories,
                "category": categories[0] if categories else "",
                "stage_categories": categories[:],
                "authors": {"ru": item.get("author", "")},
                "ru": {
                    "name": item["name"],
                    "version": item["version"],
                    "min_version": item.get("min_version", ""),
                    "description": _text(item, "description"),
                    "usage": _text(item, "usage"),
                },
                "published_at": published,
                "updated_at": updated or published,
                "updates": [{"date": updated}] if updated else [],
                "channel_message": {
                    "link": item["link"],
                    "date": published,
                    "message_id": int(match[1]),
                    "views": item.get("views"),
                },
            }
        )
    return rows


def _merge(rows, previous):
    local = []
    overrides = {}
    for item in previous:
        if "stage_categories" not in item:
            local.append(item)
        elif categories_for(item) != item["stage_categories"]:
            overrides[item["channel_message"]["link"]] = categories_for(item)
    for row in rows:
        override = overrides.get(row["channel_message"]["link"])
        if override:
            row.update(categories=override, category=override[0])
    return rows + local


def _check_volume(root, owner_id, channel_id):
    root = root.resolve()
    paths = (
        storage.ADMIN_SQLITE_PATH,
        storage.CATALOG_SQLITE_PATH,
        storage.LEGACY_SQLITE_PATH,
        storage.SECRETS_PATH,
        audit_store.AUDIT_PATH,
        root / "uploads",
    )
    if (
        root != common.DATA
        or root != storage.DATA_DIR
        or root in (common.ROOT, common.REPO, common.REPO / "data", Path("/"))
        or any(not p.resolve().is_relative_to(root) or p.is_symlink() for p in paths)
        or storage.LEGACY_SQLITE_PATH.exists()
        or storage.SECRETS_PATH.exists()
    ):
        raise RuntimeError("Stage storage must be isolated")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = root / ".exitfy-stage"
    identity = json.dumps([owner_id, channel_id])
    if marker.is_symlink():
        raise RuntimeError("Invalid stage marker")
    if marker.exists():
        if marker.read_text() != identity:
            raise RuntimeError("Stage identity mismatch")
    else:
        if any(p.name not in {"lost+found", "uploads"} for p in root.iterdir()):
            raise RuntimeError("Refusing to initialize non-empty stage storage")
        with marker.open("x") as f:
            f.write(identity)


def initialize(root: Path, owner_id: int, channel_id: int, snapshot: dict) -> None:
    if (
        type(owner_id) is not int
        or not 0 < owner_id < 2**52
        or type(channel_id) is not int
        or not -(2**52) < channel_id < 0
    ):
        raise ValueError("Invalid stage identity")
    artwork = {}
    plugins = _seed("plugin", snapshot["plugin"], artwork)
    icons = _seed("icon", snapshot["icon"], artwork)
    _check_volume(root, owner_id, channel_id)
    storage.migrate_storage()
    audit_store.count()
    with closing(common.db("admin")) as db:
        row = db.execute(
            "SELECT value FROM documents WHERE key='app_config'"
        ).fetchone()
    previous = json.loads(row[0]) if row else {}
    prefs = (
        previous.get("moderation", {})
        .get("admin_notification_preferences", {})
        .get(str(owner_id), {})
    )
    channel = {
        "id": channel_id,
        "username": CHANNEL,
        "title": "@" + CHANNEL,
        "default_tags": [],
    }
    storage.save_config(
        {
            "owners": [owner_id],
            "admins_super": [owner_id],
            "admins": [],
            "admins_plugins": [],
            "admins_icons": [],
            "channel": channel,
            "icons_channel": channel.copy(),
            "publish_channel": CHANNEL,
            "storage": {"uploads_dir": str(root.resolve() / "uploads")},
            "archive": {"channel_id": 0, "technical_channel_id": 0},
            "moderation": {
                "forum_chat_id": 0,
                "forum_topic_id": 0,
                "notification_chat_ids": [],
                "admin_notification_preferences": {str(owner_id): prefs},
            },
        }
    )
    storage.save_rules_doc(
        [
            {
                "id": f"rule-{i}",
                "ru": {"btn": html.escape(r["title"]), "body": html.escape(r["body"])},
            }
            for i, r in enumerate(snapshot["rules"])
        ]
    )
    storage.save_plugins(
        {"plugins": _merge(plugins, storage.load_plugins()["plugins"])}
    )
    storage.save_icons({"iconpacks": _merge(icons, storage.load_icons()["iconpacks"])})
    poster = storage.load_poster()
    poster["channels"] = [
        {
            "chat_id": channel_id,
            "title": "@" + CHANNEL,
            "username": CHANNEL,
            "owner_user_id": owner_id,
            "admin_ids": [],
            "admin_labels": [],
        }
    ]
    if any(
        p.get("chat_id") != channel_id or p.get("owner_user_id") != owner_id
        for p in poster["posts"]
    ):
        raise RuntimeError("Unrecognized stage poster target")
    storage.save_poster(poster)
    cache.invalidate()
    catalog_api._stage_artwork = artwork
    catalog_api._cache.clear()
