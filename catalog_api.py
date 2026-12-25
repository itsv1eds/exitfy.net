import asyncio
import hashlib
import json
import re
import threading
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from aiohttp import web

import iconpacks
import post_text
from common import DATA, ROOT, db, live, require_user

# isort: split
from bot.languages import SUPPORTED_LANGUAGES, language_fallbacks, normalize_language
from bot.texts import t
from core.categories import CATEGORY_KEYS, categories_for

TABLES = {"plugin": "plugins_items", "icon": "icons_items"}
POST = re.compile(r"https://t\.me/[a-zA-Z0-9_]+/([1-9][0-9]*)")


READER = web.AppKey("catalog_reader", object)
_stage_artwork = None
VIEWS = ROOT / ".icon-cache" / "views.json"
_cache = {}
_cache_lock = threading.Lock()


def identity(item):
    return hashlib.sha256(
        json.dumps(
            [item[k] for k in ("key", "link", "version")],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


_cover_index_cache = None
LIVE_COVERS = DATA / "covers"


def invalidate_cache():
    global _cover_index_cache
    with _cache_lock:
        _cache.clear()
    _cover_index_cache = None


def _cover_exists(filename: str) -> bool:
    if not filename:
        return False
    return (LIVE_COVERS / filename).is_file() or (
        Path(__file__).parent / "static" / "covers" / filename
    ).is_file()


def _cover_index():
    global _cover_index_cache
    if _cover_index_cache is not None:
        return _cover_index_cache
    by_link = {}
    by_slug = {}
    for index_path in (
        Path(__file__).parent / "static" / "covers" / "index.json",
        LIVE_COVERS / "index.json",
    ):
        try:
            data = json.loads(index_path.read_bytes())
            by_link.update(data.get("by_link") or {})
            by_slug.update(data.get("by_slug") or {})
        except (OSError, ValueError):
            continue
    _cover_index_cache = (by_link, by_slug)
    return _cover_index_cache


def cover_for(slug: str, link: str = "") -> str:
    by_link, by_slug = _cover_index()
    fallback = None
    if link:
        fallback = by_link.get(link.lower())
    if not fallback and slug:
        clean = slug.split("~", 1)[0].lower()
        fallback = by_slug.get(clean)
    if fallback and _cover_exists(fallback):
        return "/static/covers/" + fallback
    return ""


def _thumbnail(item):
    if _stage_artwork is not None:
        item.update(_stage_artwork.get(identity(item), {}))
        return
    if item["type"] == "icon":
        iconpacks.enrich(item)
    elif item["type"] == "plugin" and item["link"]:
        filename = identity(item) + ".webp"
        if _cover_exists(filename):
            item["cover"] = "/static/covers/" + filename
            return
        by_link, by_slug = _cover_index()
        fallback = by_link.get(item["link"].lower()) or by_slug.get(
            (item.get("slug") or "").lower()
        )
        if fallback and _cover_exists(fallback):
            item["cover"] = "/static/covers/" + fallback


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _obj(value):
    return value if isinstance(value, dict) else {}


def _timestamp(value):
    try:
        stamp = datetime.fromisoformat(_text(value))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        return stamp.astimezone(UTC).isoformat()
    except (ValueError, OverflowError):
        return None


def _release_dates(data, post):
    published = _timestamp(data.get("published_at"))
    sent = _text(post.get("date"))
    if not published or re.search(r"(?:Z|[+-]\d\d:\d\d)$", sent):
        published = _timestamp(sent) or published
    # updated_at also changes on edits to a post's text or categories.
    updates = data.get("updates")
    history = updates if isinstance(updates, list) else []
    updated = max(
        (
            stamp
            for entry in history
            if (stamp := _timestamp(_obj(entry).get("date")))
            and (not published or stamp > published)
        ),
        default=None,
    )
    return published, updated


def _updates_list(data):
    raw = data.get("updates")
    if not isinstance(raw, list):
        return []
    out = []
    for entry in raw:
        obj = _obj(entry)
        ver = _text(obj.get("version"))
        stamp = _timestamp(obj.get("date"))
        raw_log = _text(obj.get("changelog"))
        changelog, changelog_nodes = post_text.parse(raw_log) if raw_log else ("", [])
        if ver or changelog or stamp:
            out.append(
                {
                    "version": ver,
                    "date": stamp,
                    "changelog": changelog,
                    "changelog_nodes": changelog_nodes,
                }
            )
    out.sort(key=lambda x: x["date"] or "", reverse=True)
    return out


def _item(data, kind, lang):
    slug = _text(data.get("slug"))
    if not slug or "/" in slug or data.get("status") != "published":
        return None
    source = _obj(data.get("source"))
    if data.get("external") or _text(source.get("type")).lower() == "external":
        return None

    langs = language_fallbacks(lang)
    localized = [_obj(data.get(code)) for code in langs]

    def field(name):
        return next((s for row in localized if (s := _text(row.get(name)))), "")

    authors = _obj(data.get("authors"))
    post = _obj(data.get("channel_message"))
    link = _text(post.get("link"))
    if link.lower().startswith("https://t.me/exteraplugintest/"):
        return None
    published, updated = _release_dates(data, post)
    file = _obj(data.get("file"))
    size = file.get("file_size")
    try:
        categories = categories_for(data) if kind == "plugin" else []
    except ValueError:
        categories = []
    description, description_nodes = post_text.parse(field("description"))
    usage, usage_nodes = post_text.parse(field("usage"))
    return {
        "type": kind,
        "slug": slug,
        "key": slug,
        "name": field("name") or slug,
        "description": description,
        "description_nodes": description_nodes,
        "author": next((s for code in langs if (s := _text(authors.get(code)))), ""),
        "version": _text(_obj(data.get("ru")).get("version"))
        or _text(_obj(data.get("en")).get("version"))
        or _text(data.get("version"))
        or field("version"),
        "views": _views(post.get("views")),
        "published_at": published,
        "updated_at": updated,
        "updates": _updates_list(data) if kind == "plugin" else [],
        "categories": categories,
        "usage": usage,
        "usage_nodes": usage_nodes,
        "min_version": field("min_version")
        or _text(_obj(data.get("requirements")).get("min_version")),
        "has_settings": _obj(data.get("settings")).get("has_ui") is True,
        "size": size if type(size) is int and size > 0 else 0,
        "file_name": _text(file.get("file_name")).split("/")[-1],
        "link": link if POST.fullmatch(link) else "",
        "date": _text(data.get("published_at"))
        or _text(post.get("date"))
        or _text(data.get("updated_at")),
    }


def _views(value):
    return value if type(value) is int and 0 <= value <= 2**31 - 1 else None


def _post_views():
    try:
        return _obj(json.loads(VIEWS.read_bytes()))
    except (OSError, ValueError):
        return {}


def _signature(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except FileNotFoundError:
        return None


def _read_catalog(kind, lang):
    # Shared across simultaneous feed requests. Never cache users or subscriptions.
    with _cache_lock, closing(db("catalog")) as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
        if not path:
            return _catalog_from_db(conn, kind, lang)
        revision = tuple(
            _signature(p)
            for p in (Path(path), Path(path + "-wal"), VIEWS, iconpacks.MANIFEST)
        )
        cached = _cache.get(lang)
        if not cached or cached[0] != (path, revision):
            snapshot = _snapshot(conn, lang)
            _cache[lang] = (path, revision), snapshot
        else:
            snapshot = cached[1]
        return [item.copy() for item in snapshot[kind]], {
            key: len(rows) for key, rows in snapshot.items()
        }


def _catalog_from_db(conn, kind, lang):
    snapshot = _snapshot(conn, lang)
    return snapshot[kind], {key: len(rows) for key, rows in snapshot.items()}


def _snapshot(conn, lang):
    views = _post_views() if _stage_artwork is None else {}
    packs = {}
    for data in iconpacks.publications() if _stage_artwork is None else ():
        item = _item(data, "icon", lang)
        if item and item["link"]:
            packs[item["link"].lower()] = item
    snapshot = {}
    for kind, table in TABLES.items():
        items = []
        for row in conn.execute(
            f"SELECT payload FROM {table} WHERE status='published'"
        ):
            try:
                data = _obj(json.loads(row["payload"]))
            except (ValueError, TypeError):
                continue
            item = _item(data, kind, lang)
            if item and (kind != "icon" or item["link"].lower() not in packs):
                items.append(item)
        if kind == "icon":
            items.extend(packs.values())
        for item in items:
            count = _views(views.get(item["link"].lower()))
            if count is not None and (item["views"] is None or count > item["views"]):
                item["views"] = count
        items.sort(
            key=lambda i: (i["published_at"] or "", i["date"], i["slug"]), reverse=True
        )
        slugs = Counter(i["slug"] for i in items)
        for index, item in enumerate(items):
            if slugs[item["slug"]] > 1:
                post = POST.fullmatch(item["link"])
                item["key"] += "~" + (post[1] if post else str(index))
        snapshot[kind] = items
    return snapshot


def _popular(item):
    post = POST.fullmatch(item["link"])
    return (
        item["views"] if item["views"] is not None else -1,
        item["updated_at"] or item["published_at"] or "",
        int(post[1]) if post else 0,
    )


def _profile(uid):
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT payload FROM users_items WHERE user_id=?", (str(uid),)
        ).fetchone()
        user = _obj(json.loads(row["payload"])) if row else {}
        subs = conn.execute(
            "SELECT slug FROM subscriptions_items WHERE user_id=? ORDER BY position",
            (str(uid),),
        ).fetchall()
    return {
        "id": uid,
        "username": _text(user.get("username")),
        "first_name": _text(user.get("first_name")),
        "language": normalize_language(user.get("language")),
        "broadcast": bool(user.get("broadcast_enabled", True)),
        "paid": user.get("broadcast_paid") is True,
        "subscriptions": [row["slug"] for row in subs],
    }


def _private(data):
    return web.json_response(data, headers={"Cache-Control": "private, no-store"})


async def catalog(request):
    query = request.query
    kind = query.get("type", "plugin")
    feed = query.get("feed", "")
    sort = query.get("sort", "updated" if feed == "updated" else "new")
    lang = normalize_language(query.get("lang"))
    category = query.get("category", "")
    version_filter = query.get("version", "").strip().casefold()
    words = query.get("q", "").casefold().split()
    try:
        page = int(query.get("page", "1"))
        limit = int(query.get("limit", "12"))
    except ValueError:
        raise web.HTTPBadRequest()
    if (
        kind not in TABLES
        or sort not in ("new", "old", "name", "updated", "popular")
        or feed not in ("", "latest", "updated")
        or (feed and kind != "plugin")
        or (feed == "latest" and sort != "new")
        or (feed == "updated" and sort != "updated")
        or not 1 <= page <= 100000
        or not 1 <= limit <= (24 if feed else 96)
        or len(query.get("q", "")) > 200
    ):
        raise web.HTTPBadRequest()
    restricted = query.get("subscribed") == "1"
    if restricted:
        if READER in request.app:
            raise web.HTTPForbidden()
        subscribed = set(_profile(require_user(request))["subscriptions"])
    items, counts = await asyncio.to_thread(
        request.app.get(READER, _read_catalog), kind, lang
    )
    if feed:
        date_key = "published_at" if feed == "latest" else "updated_at"
        items = [item for item in items if item[date_key]]
    if restricted:
        items = [
            i
            for i in items
            if kind == "plugin" and ("all" in subscribed or i["slug"] in subscribed)
        ]
    if words:
        ru_to_en = str.maketrans(
            "йцукенгшщзхъфывапролджэячсмитьбюё",
            "qwertyuiop[]asdfghjkl;'zxcvbnm,.`",
        )
        en_to_ru = str.maketrans(
            "qwertyuiop[]asdfghjkl;'zxcvbnm,.`",
            "йцукенгшщзхъфывапролджэячсмитьбюё",
        )

        def _dl_dist(a: str, b: str, limit: int) -> int:
            if abs(len(a) - len(b)) > limit:
                return limit + 1
            if a == b:
                return 0
            la, lb = len(a), len(b)
            d = [[0] * (lb + 1) for _ in range(la + 1)]
            for i in range(la + 1):
                d[i][0] = i
            for j in range(lb + 1):
                d[0][j] = j
            for i in range(1, la + 1):
                row_min = limit + 1
                for j in range(1, lb + 1):
                    cost = 0 if a[i - 1] == b[j - 1] else 1
                    val = min(
                        d[i - 1][j] + 1,
                        d[i][j - 1] + 1,
                        d[i - 1][j - 1] + cost,
                    )
                    if (
                        i > 1
                        and j > 1
                        and a[i - 1] == b[j - 2]
                        and a[i - 2] == b[j - 1]
                    ):
                        val = min(val, d[i - 2][j - 2] + 1)
                    d[i][j] = val
                    if val < row_min:
                        row_min = val
                if row_min > limit:
                    return limit + 1
            return d[la][lb]

        def _word_score(word: str, title_hay: str, full_hay: str, tokens: list[str]) -> int:
            variants = {word}
            t1 = word.translate(ru_to_en)
            t2 = word.translate(en_to_ru)
            if t1 != word:
                variants.add(t1)
            if t2 != word:
                variants.add(t2)
            for v in variants:
                if v in title_hay:
                    return 0
            for v in variants:
                if v in full_hay:
                    return 1
            for v in variants:
                if len(v) < 3:
                    continue
                lim = 1 if len(v) <= 5 else 2
                for tok in tokens:
                    if len(tok) < 2:
                        continue
                    if _dl_dist(v, tok, lim) <= lim:
                        return 2
                    if len(tok) > len(v) and _dl_dist(v, tok[: len(v)], 1) <= 1:
                        return 2
            return -1

        def _search_filter(seq):
            out = []
            for idx, it in enumerate(seq):
                title_hay = f"{it['name']} {it['slug']}".casefold()
                full_hay = " ".join(
                    it[k] for k in ("name", "author", "slug", "description", "usage")
                ).casefold()
                tokens = re.findall(r"[a-zа-яё0-9]+", full_hay)
                total_score = 0
                ok = True
                for w in words:
                    s = _word_score(w, title_hay, full_hay, tokens)
                    if s < 0:
                        ok = False
                        break
                    total_score += s
                if ok:
                    out.append((total_score, idx, it))
            return out

        scored = _search_filter(items)
        if sort == "new":
            scored.sort(key=lambda x: (x[0], x[1]))
        items = [x[2] for x in scored]
        other_kind = "icon" if kind == "plugin" else "plugin"
        other_items, _ = await asyncio.to_thread(
            request.app.get(READER, _read_catalog), other_kind, lang
        )
        counts = {
            kind: len(items),
            other_kind: len(_search_filter(other_items)),
        }
    facets = Counter(key for item in items for key in item["categories"])
    if category and category != "all":
        items = [i for i in items if category in i["categories"]]
    if version_filter:
        items = [
            i
            for i in items
            if version_filter in (i.get("version") or "").casefold()
            or any(
                version_filter in (u.get("version") or "").casefold()
                for u in (i.get("updates") or [])
            )
        ]
    if sort == "name":
        items.sort(key=lambda i: i["name"].casefold())
    elif sort == "popular":
        items.sort(key=_popular, reverse=True)
    elif sort == "updated":
        items.sort(key=lambda i: i["updated_at"] or "", reverse=True)
    elif sort == "old":
        items.reverse()
    start = (page - 1) * limit
    for it in items[start : start + limit]:
        _thumbnail(it)
    result = {
        "items": [
            {
                k: v
                for k, v in item.items()
                if k
                in (
                    "cover",
                    "cover_alt",
                    "icon_count",
                    "empty_pack",
                    "views",
                    "key",
                    "type",
                    "name",
                    "slug",
                    "author",
                    "version",
                    "published_at",
                    "updated_at",
                    "categories",
                    "description",
                    "description_nodes",
                    "link",
                )
            }
            for item in items[start : start + limit]
        ],
        "total": len(items),
        "page": page,
        "limit": limit,
        "counts": counts,
        "categories": [
            {
                "id": key,
                "name": t(f"category_{key}_label_btn", lang),
                "count": facets[key],
            }
            for key in CATEGORY_KEYS
            if facets[key]
        ],
    }
    return _private(result) if restricted else web.json_response(result)


async def detail(request):
    kind = request.match_info["type"]
    key = request.match_info["slug"]
    if kind not in TABLES:
        raise web.HTTPNotFound()
    items, _ = await asyncio.to_thread(
        request.app.get(READER, _read_catalog),
        kind,
        normalize_language(request.query.get("lang")),
    )
    for item in items:
        if key in (item["key"], item["slug"]):
            _thumbnail(item)
            item.pop("file_name", None)
            return web.json_response(item)
    raise web.HTTPNotFound()


async def profile(request):
    return _private(_profile(require_user(request)))


async def _body(request):
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        body = await request.json()
    except ValueError:
        raise web.HTTPBadRequest()
    if not body or not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


async def settings(request):
    uid = require_user(request)
    live()
    body = await _body(request)
    changes = {}
    if body.keys() - {"language", "broadcast"}:
        raise web.HTTPBadRequest()
    if "language" in body:
        if body["language"] not in SUPPORTED_LANGUAGES:
            raise web.HTTPBadRequest()
        changes["language"] = body["language"]
    if "broadcast" in body:
        if not isinstance(body["broadcast"], bool):
            raise web.HTTPBadRequest()
        changes["broadcast_enabled"] = body["broadcast"]
    from core.user_store import flush_user_store, update_user

    update_user(uid, **changes)
    await flush_user_store()
    return _private(_profile(uid))


async def subscription(request):
    uid = require_user(request)
    live()
    body = await _body(request)
    slug = body.get("slug")
    if (
        set(body) != {"slug", "enabled"}
        or not isinstance(body["enabled"], bool)
        or not _text(slug)
    ):
        raise web.HTTPBadRequest()
    if body["enabled"] and slug != "all":
        items, _ = await asyncio.to_thread(_read_catalog, "plugin", "ru")
        if not any(i["slug"] == slug for i in items):
            raise web.HTTPNotFound()
    from core.storage import flush_documents
    from core.subscription_store import add_subscription, remove_subscription

    action = add_subscription if body["enabled"] else remove_subscription
    action(uid, slug)
    await flush_documents("subscriptions")
    return _private(_profile(uid))


def setup(app):
    app.router.add_get("/api/catalog", catalog)
    app.router.add_get("/api/catalog/{type}/{slug}", detail)
    app.router.add_get("/api/profile", profile)
    app.router.add_post("/api/settings", settings)
    app.router.add_post("/api/subscriptions", subscription)
