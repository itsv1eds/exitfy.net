import asyncio
import hashlib
import hmac
import html
import json
import os
import secrets
from contextlib import closing
from datetime import datetime, timezone

from aiohttp import web
import catalog_api
import common
import metrics
from common import LIMITED, bot_instance, db, live, require_admin
from core.categories import CATEGORY_KEYS, categories_for, normalize_categories

from decisions import decide

LIMIT = 16
TABLES = {
    "queue": ("admin", "requests_items", "sort_order DESC", "request_id", "status"),
    "users": ("admin", "users_items", "banned DESC, user_id", "user_id", "banned"),
    "catalog": ("catalog", "plugins_items", "sort_order DESC", "slug", "status"),
    "audit": ("audit", "events", "id DESC", "id", None),
}
TASKS = web.AppKey("admin_tasks", set)


def pick(item, *keys):
    return {
        k: item[k] for k in keys if k in item and isinstance(item[k], (str, int, float))
    }


def revision(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def project(section, key, item, actor):
    if section == "audit":
        return pick(item, "created_at", "event", "actor_id", "actor", "request_id")
    base = {"id": str(key), "rev": revision(item)}
    if section == "users":
        return base | pick(
            item, "username", "first_name", "language", "banned", "ban_reason"
        )
    if section == "catalog":
        local = item.get("ru") or item.get("en")
        name = local.get("name") if isinstance(local, dict) else None
        link = ((item.get("channel_message") or {}).get("link")) or ""
        return (
            base
            | pick(item, "status", "version", "updated_at")
            | {
                "name": name or pick(item, "name").get("name"),
                "cover": catalog_api.cover_for(str(key), link),
                "categories": categories_for(item),
            }
        )
    payload = item.get("payload") or {}
    plugin = payload.get("plugin") or payload.get("icon") or {}
    votes = payload.get("moderation_votes") or {}
    media_raw = payload.get("comment_media") or []
    examples = [
        {"idx": i, "type": m.get("type") or "photo"}
        for i, m in enumerate(media_raw)
        if isinstance(m, dict) and m.get("file_id")
    ]
    slug = (
        payload.get("update_slug")
        or payload.get("delete_slug")
        or plugin.get("slug")
        or str(key)
    )
    cover = catalog_api.cover_for(slug)
    if not cover and payload.get("plugin"):
        cover = "/api/admin/req-cover/" + str(key)
    return (
        base
        | pick(item, "type", "status", "submitted_at")
        | pick(
            payload,
            "user_id",
            "username",
            "admin_comment",
            "appeal_comment",
            "description_ru",
            "usage_ru",
            "changelog",
        )
        | pick(plugin, "name", "version", "description", "sha256")
        | {
            "cover": cover,
            "examples": examples,
            "votes": [
                pick(v, "vote", "reason") | {"mine": str(actor) == k}
                for k, v in votes.items()
                if isinstance(v, dict)
            ],
            "decision": bool(payload.get("plugin"))
            and not payload.get("icon")
            and payload.get("submission_type") != "icon"
            and item.get("type") in ("new", "update")
            and not item.get("history_only")
            and str(actor) != str(payload.get("user_id"))
            and not payload.get("update_notification_pending"),
            "appeal": bool(payload.get("is_appeal")),
            "votable": item.get("status") in ("pending", "error", "scheduled")
            and item.get("type") != "delete"
            and not payload.get("update_notification_pending")
            and not item.get("history_only")
            and str(actor) != str(payload.get("user_id")),
        }
    )


def document(section, actor, offset):
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT value FROM documents WHERE key=?",
            ("meta:broadcasts" if section == "broadcast" else "meta:poster",),
        ).fetchone()
    doc = json.loads(row[0]) if row else {}
    result = {}
    if section == "poster":
        result["channels"] = [
            pick(c, "chat_id", "title")
            for c in doc.get("channels", [])
            if actor == c.get("owner_user_id") or actor in (c.get("admin_ids") or [])
        ]
        posts = [
            p for p in reversed(doc.get("posts", [])) if p.get("owner_user_id") == actor
        ]
        items = [
            pick(p, "id", "status", "run_at", "chat_id")
            | {
                "text": html.unescape((p.get("content") or {}).get("html_text") or ""),
                "rev": revision(p),
            }
            for p in posts
        ]
    else:
        items = [
            pick(
                r, "kind", "total", "sent", "failed", "status", "created_at", "actor_id"
            )
            for r in reversed(doc.get("runs", []))
        ]
    return result | {"items": items[offset : offset + LIMIT], "total": len(items)}


def listing(section, actor, query, limited=False):
    page = query.get("page", "0")
    if not page.isdecimal() or len(page) > 6:
        raise web.HTTPBadRequest()
    offset = int(page) * LIMIT
    if section not in TABLES:
        return document(section, actor, offset)
    source, table, order, key, status = TABLES[section]
    where = "1"
    params = []
    if limited:
        if section != "queue":
            raise web.HTTPForbidden()
        where = """status IN ('pending','scheduled','error')
          AND json_extract(CAST(payload AS TEXT),'$.type') IN ('new','update')
          AND COALESCE(json_extract(CAST(payload AS TEXT),'$.history_only'),0)=0
          AND COALESCE(json_extract(CAST(payload AS TEXT),'$.payload.update_notification_pending'),0)=0
          AND COALESCE(CAST(json_extract(CAST(payload AS TEXT),'$.payload.user_id') AS TEXT),'') != ?"""
        params.append(str(actor))
    value = query.get("filter", "")
    if status and value:
        where += f" AND {status}=?"
        params.append(value)
    search = query.get("q", "").strip()
    if len(search) > 160:
        raise web.HTTPBadRequest()
    if search:
        paths = {
            "queue": ("payload.plugin.name", "payload.username", "payload.user_id"),
            "catalog": ("name", "ru.name", "en.name"),
            "users": ("username", "first_name"),
            "audit": ("event", "actor_id", "request_id"),
        }[section]
        if limited:
            paths = ("payload.plugin.name",)
        columns = [key] + [
            f"json_extract(CAST(payload AS TEXT),'$.{p}')" for p in paths
        ]
        where += " AND (" + " OR ".join(f"instr(fold({c}),?)" for c in columns) + ")"
        params.extend([search.casefold()] * len(columns))
    with closing(db(source)) as conn:
        conn.create_function("fold", 1, lambda s: str(s or "").casefold())
        total = conn.execute(
            f"SELECT count(*) FROM {table} WHERE {where}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT {key},payload FROM {table} WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, LIMIT, offset],
        )
        items = [project(section, k, json.loads(raw), actor) for k, raw in rows]
    if limited:
        for item in items:
            for field_name in (
                "user_id",
                "username",
                "appeal_comment",
                "admin_comment",
                "decision",
            ):
                item.pop(field_name, None)
            item["votes"] = [v for v in item["votes"] if v["mine"]]
    return {
        "items": items,
        "total": total,
        "categories": CATEGORY_KEYS if section == "catalog" else [],
    }


async def read(request):
    actor = require_admin(
        request, allow_moderator=request.match_info["section"] == "queue"
    )
    result = await asyncio.to_thread(
        listing,
        request.match_info["section"],
        actor,
        request.query,
        request.get(LIMITED, False),
    )
    try:
        live()
        writable = True
    except web.HTTPForbidden:
        writable = False
    return web.json_response(
        result | {"limit": LIMIT, "writable": writable},
        headers={"Cache-Control": "no-store"},
    )


def field(data, key, limit=200):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise web.HTTPBadRequest(text="Проверьте заполнение полей")
    return value.strip()


def check(item, data):
    if not item or revision(item) != data.get("rev"):
        raise web.HTTPConflict(text="Данные изменились. Обновите список")


async def refresh_vote(bot, rid, updated):
    from bot.routers.moderation_flow import _refresh_vote_surfaces

    await _refresh_vote_surfaces(bot, rid, updated, {}, None)


async def vote(actor, data):
    rid = field(data, "id")
    choice = field(data, "vote")
    reason = field(data, "reason", 500)
    if choice not in ("yes", "no"):
        raise web.HTTPBadRequest()
    from bot.services import moderation as mod
    from bot.services.audit import add_audit_event
    from core import request_store as store
    from core.storage import flush_documents

    if not store.acquire_request_lock(rid):
        raise web.HTTPConflict()
    try:
        entry = store.get_request_by_id(rid)
        check(entry, data)
        if (
            entry.get("type") not in {"new", "update"}
            or not mod.can_accept_vote(entry)
            or str((entry.get("payload") or {}).get("user_id")) == str(actor)
        ):
            raise web.HTTPForbidden()
        if mod.get_pending_vote(rid, actor):
            raise web.HTTPConflict(text="Завершите начатое голосование в боте")
        mod.start_pending_vote(rid, actor, "", str(actor), choice)
        updated = mod.commit_pending_vote(rid, actor, reason)
        if not updated:
            raise web.HTTPConflict()
        await flush_documents("requests")
        add_audit_event(
            "web.vote", actor_id=actor, request_id=rid, details={"vote": choice}
        )
    finally:
        store.release_request_lock(rid)
    try:
        await refresh_vote(bot_instance(), rid, updated)
    except Exception:
        return "Голос записан. Не удалось обновить карточку в Telegram"
    return "Голос записан"


async def ban(actor, data):
    uid = field(data, "id", 16)
    if (
        not uid.isdecimal()
        or int(uid) <= 0
        or int(uid) == actor
        or type(data.get("banned")) is not bool
    ):
        raise web.HTTPBadRequest()
    from bot.cache import get_admins
    from bot.services.audit import add_audit_event
    from core import user_store as users

    target = int(uid)
    if target in get_admins():
        raise web.HTTPForbidden()
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT payload FROM users_items WHERE user_id=?", (str(target),)
        ).fetchone()
    check(json.loads(row[0]) if row else None, data)
    if users.is_user_banned(target) == data["banned"]:
        raise web.HTTPConflict()
    if data["banned"]:
        users.ban_user(target, field(data, "reason", 500))
    else:
        users.unban_user(target)
    await users.flush_user_store()
    add_audit_event(
        "web.ban" if data["banned"] else "web.unban",
        actor_id=actor,
        details={"user_id": target},
    )
    return "Доступ изменён"


async def category(actor, data):
    slug = field(data, "id")
    try:
        keys = normalize_categories(data.get("categories"), strict=True)
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not keys:
        raise web.HTTPBadRequest(text="Выберите от одной до трёх категорий")
    from bot.services.audit import add_audit_event
    from core.catalog import invalidate_catalog_cache
    from core.storage import flush_documents, load_plugins, save_plugins

    doc = load_plugins()
    matches = [p for p in doc["plugins"] if p.get("slug") == slug]
    if len(matches) != 1:
        raise web.HTTPConflict()
    item = matches[0]
    check(item, data)
    item.update(category=keys[0], categories=keys)
    if "category_label" in item:
        item["category_label"] = ", ".join(keys)
    if "category_keys" in item:
        item["category_keys"] = keys
    if "category_key" in item:
        item["category_key"] = keys[0]
    item["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_plugins(doc)
    invalidate_catalog_cache()
    await flush_documents("plugins")
    add_audit_event(
        "web.category", actor_id=actor, details={"slug": slug, "categories": keys}
    )
    return "Категории в каталоге обновлены"


async def schedule(actor, data):
    try:
        when = datetime.fromisoformat(field(data, "run_at"))
        channel = int(field(data, "channel"))
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not when.tzinfo or when <= datetime.now(timezone.utc):
        raise web.HTTPBadRequest(text="Выберите будущее время")
    text = html.escape(field(data, "text", 3500))
    from bot.services import poster
    from core.storage import flush_documents

    if not poster.can_manage(poster.get_channel(channel), actor):
        raise web.HTTPForbidden()
    if not await poster.is_channel_admin(bot_instance(), channel, actor):
        raise web.HTTPForbidden()
    repeat = int(data.get("repeat_days", 0))
    delete = int(data.get("delete_after_minutes", 0))
    if not 0 <= repeat <= 365 or not 0 <= delete <= 2879:
        raise web.HTTPBadRequest()
    poster.add_post(
        actor,
        channel,
        when.astimezone(timezone.utc).isoformat(),
        {"html_text": text, "repeat_days": repeat, "delete_after_minutes": delete},
    )
    await flush_documents("poster")
    return "Пост запланирован"


async def cancel(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    pid = field(data, "id")
    check(poster.get_post(pid), data)
    if not poster.cancel_post(pid, actor):
        raise web.HTTPConflict()
    await flush_documents("poster")
    return "Публикация отменена"


async def broadcast(actor, data, tasks):
    kind = field(data, "kind")
    text = html.escape(field(data, "text", 3500))
    if kind not in ("all", "moderation") or data.get("confirm") != kind:
        raise web.HTTPBadRequest()
    from bot.cache import get_admins
    from bot.services.broadcast import claim_broadcast, deliver_broadcast
    from core.user_store import is_broadcast_enabled, list_users

    recipients = (
        sorted(get_admins())
        if kind == "moderation"
        else sorted(
            {
                int(u["user_id"])
                for u in list_users()
                if u.get("user_id")
                and not u.get("banned")
                and is_broadcast_enabled(int(u["user_id"]))
            }
        )
    )
    if not recipients:
        raise web.HTTPConflict(text="Нет получателей")
    bot = bot_instance()
    run = await claim_broadcast(
        kind, len(recipients), text=text, actor_id=actor, actor=str(actor)
    )
    if not run:
        raise web.HTTPConflict(text="Рассылка уже выполняется")
    task = asyncio.create_task(deliver_broadcast(bot, recipients, text, run))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return f"Рассылка запущена для {len(recipients)} получателей"


ACTIONS = {
    "decision": decide,
    "vote": vote,
    "ban": ban,
    "category": category,
    "schedule": schedule,
    "cancel": cancel,
}


async def write(request):
    actor = require_admin(
        request, allow_moderator=request.match_info["action"] == "vote"
    )
    live()
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    action = request.match_info["action"]
    if action == "broadcast":
        message = await broadcast(actor, data, request.app[TASKS])
    else:
        message = await ACTIONS[action](actor, data)
    return web.json_response({"message": message})


async def drain(app):
    await asyncio.gather(*app[TASKS], return_exceptions=True)


async def preferences(request):
    uid = require_admin(request, allow_moderator=True)
    from bot.routers.admin_flow import _admin_notification_label_items
    from bot.services.admin_notifications import (
        admin_notification_preferences,
        set_admin_notification_preference,
    )
    from bot.services.audit import add_audit_event
    from core.storage import flush_all

    labels = dict(_admin_notification_label_items(uid, "ru"))
    if request.method == "POST":
        live()
        data = await request.json()
        key = data["key"]
        if key not in labels or type(data["enabled"]) is not bool:
            raise web.HTTPBadRequest()
        set_admin_notification_preference(uid, key, data["enabled"])
        await flush_all()
        add_audit_event(
            "admin.notification_preference_changed",
            actor_id=uid,
            details={"key": key, "enabled": data["enabled"]},
        )
    prefs = admin_notification_preferences(uid)
    return web.json_response(
        [
            {"key": k, "label": v, "enabled": prefs.get(k, True)}
            for k, v in labels.items()
        ]
    )


def _overview_data(actor, limited=False):
    from collections import Counter

    from core.storage import load_config

    cfg = load_config()
    queue_counts = Counter()
    with closing(db("admin")) as conn:
        for row in conn.execute("SELECT status, COUNT(*) AS cnt FROM requests_items GROUP BY status"):
            queue_counts[row["status"] or "unknown"] = row["cnt"]
        total_users = conn.execute("SELECT COUNT(*) FROM users_items").fetchone()[0]
        banned_users = 0
        broadcast_on = 0
        for row in conn.execute("SELECT payload FROM users_items"):
            try:
                u = json.loads(row["payload"])
            except (ValueError, TypeError):
                continue
            if u.get("banned"):
                banned_users += 1
            if u.get("broadcast_enabled", True):
                broadcast_on += 1
        subs_count = conn.execute("SELECT COUNT(*) FROM subscriptions_items").fetchone()[0]
    with closing(db("catalog")) as conn:
        plugins_total = conn.execute(
            "SELECT COUNT(*) FROM plugins_items WHERE status='published'"
        ).fetchone()[0]
        icons_total = conn.execute(
            "SELECT COUNT(*) FROM icons_items WHERE status='published'"
        ).fetchone()[0]
    recent_audit = []
    if not limited:
        try:
            with closing(db("audit")) as conn:
                for row in conn.execute(
                    "SELECT payload FROM events ORDER BY id DESC LIMIT 6"
                ):
                    try:
                        ev = json.loads(row["payload"])
                    except (ValueError, TypeError):
                        continue
                    recent_audit.append(
                        {
                            "created_at": ev.get("timestamp") or ev.get("created_at") or "",
                            "event": ev.get("event") or "",
                            "actor": ev.get("actor") or "",
                            "actor_id": ev.get("actor_id"),
                            "request_id": ev.get("request_id") or "",
                        }
                    )
        except Exception:
            pass
    backup_cfg = cfg.get("backup") if isinstance(cfg.get("backup"), dict) else {}
    maint_cfg = cfg.get("maintenance") if isinstance(cfg.get("maintenance"), dict) else {}
    blocklist = cfg.get("plugin_blocklist") if isinstance(cfg.get("plugin_blocklist"), list) else []
    return {
        "writable": bool(common.bot and os.getenv("WEB_WRITE") == "1"),
        "limited": limited,
        "queue": {
            "pending": queue_counts["pending"],
            "rework": queue_counts["rework"],
            "approved": queue_counts["approved"],
            "scheduled": queue_counts["scheduled"],
            "rejected": queue_counts["rejected"],
            "published": queue_counts["published"],
            "error": queue_counts["error"],
            "total": sum(queue_counts.values()),
        },
        "catalog": {"plugins": plugins_total, "icons": icons_total},
        "users": {
            "total": total_users,
            "banned": banned_users,
            "broadcast": broadcast_on,
            "subscriptions": subs_count,
        },
        "backup": {
            "auto_enabled": bool(backup_cfg.get("auto_enabled")),
            "interval_hours": backup_cfg.get("interval_hours", 12),
            "last_run": backup_cfg.get("last_run"),
            "recipients_count": len(backup_cfg.get("recipients") or []),
        },
        "maintenance": {
            "enabled": bool(maint_cfg.get("enabled")),
            "message": str(maint_cfg.get("message") or ""),
        },
        "blocklist_count": len(blocklist),
        "recent_audit": recent_audit,
        "metrics": metrics.summary(7),
    }


async def overview(request):
    actor = require_admin(request, allow_moderator=True)
    limited = bool(request.get(LIMITED))
    data = await asyncio.to_thread(_overview_data, actor, limited)
    return web.json_response(data, headers={"Cache-Control": "private, no-store"})


def _enrich_blocklist(slugs: list[str], meta_map: dict) -> list[dict]:
    if not slugs:
        return []
    wanted = set(slugs)
    catalog_info = {}
    try:
        with closing(db("catalog")) as conn:
            for row in conn.execute("SELECT slug, payload FROM plugins_items"):
                s = (row["slug"] or "").lower()
                if s in wanted:
                    d = json.loads(row["payload"])
                    loc = d.get("ru") or d.get("en") or {}
                    link = ((d.get("channel_message") or {}).get("link")) or ""
                    catalog_info[s] = {
                        "name": loc.get("name") or s,
                        "description": (loc.get("description") or "")[:240],
                        "cover": catalog_api.cover_for(s, link),
                    }
    except Exception:
        pass
    req_info = {}
    try:
        with closing(db("admin")) as conn:
            for row in conn.execute(
                "SELECT request_id, payload FROM requests_items ORDER BY sort_order DESC"
            ):
                d = json.loads(row["payload"])
                p = d.get("payload") or {}
                pl = p.get("plugin") or {}
                cand = (
                    (pl.get("slug") or p.get("update_slug") or row["request_id"] or "")
                    .strip()
                    .lower()
                )
                if cand in wanted and cand not in req_info:
                    req_info[cand] = {
                        "name": pl.get("name") or cand,
                        "description": (
                            p.get("description_ru") or pl.get("description") or ""
                        )[:240],
                        "reason": (d.get("admin_comment") or "")[:240],
                    }
    except Exception:
        pass
    out = []
    for slug in sorted(slugs):
        saved = meta_map.get(slug) if isinstance(meta_map.get(slug), dict) else {}
        cat = catalog_info.get(slug) or {}
        req = req_info.get(slug) or {}
        out.append(
            {
                "slug": slug,
                "name": saved.get("name") or cat.get("name") or req.get("name") or slug,
                "description": saved.get("description")
                or cat.get("description")
                or req.get("description")
                or "",
                "reason": saved.get("reason") or req.get("reason") or "",
                "cover": saved.get("cover")
                or cat.get("cover")
                or catalog_api.cover_for(slug),
            }
        )
    return out


async def blocklist(request):
    actor = require_admin(request, allow_moderator=False)
    from bot.services.audit import add_audit_event
    from core.storage import flush_all, load_config, save_config

    cfg = load_config()
    items = [
        str(x).strip().lower()
        for x in (cfg.get("plugin_blocklist") or [])
        if str(x).strip()
    ]
    meta_map = (
        dict(cfg.get("plugin_blocklist_meta"))
        if isinstance(cfg.get("plugin_blocklist_meta"), dict)
        else {}
    )
    if request.method == "POST":
        live()
        data = await request.json()
        slug = field(data, "slug", 120).lower()
        mode = data.get("action")
        if not slug or mode not in ("add", "remove"):
            raise web.HTTPBadRequest()
        if mode == "add":
            if slug not in items:
                items.append(slug)
            entry = dict(meta_map.get(slug) or {})
            if data.get("description"):
                entry["description"] = field(data, "description", 300)
            if data.get("reason"):
                entry["reason"] = field(data, "reason", 300)
            cover = catalog_api.cover_for(slug)
            if cover:
                entry["cover"] = cover
            if entry:
                meta_map[slug] = entry
        elif mode == "remove":
            items = [x for x in items if x != slug]
            meta_map.pop(slug, None)
        cfg["plugin_blocklist"] = items
        cfg["plugin_blocklist_meta"] = meta_map
        save_config(cfg)
        await flush_all()
        add_audit_event(
            f"admin.blocklist.{mode}",
            actor_id=actor,
            details={"slug": slug},
        )
    enriched = await asyncio.to_thread(_enrich_blocklist, items, meta_map)
    return web.json_response(
        {
            "writable": bool(common.bot and os.getenv("WEB_WRITE") == "1"),
            "items": enriched,
        },
        headers={"Cache-Control": "private, no-store"},
    )


async def trigger_backup(request):
    actor = require_admin(request, allow_moderator=False)
    bot = bot_instance()
    from bot.services.audit import add_audit_event
    from bot.services.backup import send_backup

    error = await send_backup(bot, actor)
    add_audit_event(
        "backup.manual.web",
        actor_id=actor,
        details={"ok": error is None, "error": error or ""},
    )
    if error:
        raise web.HTTPBadGateway(text=str(error))
    return web.json_response({"message": "Бэкап отправлен в Telegram"})


async def toggle_maintenance(request):
    actor = require_admin(request, allow_moderator=False)
    live()
    data = await request.json()
    enabled = data.get("enabled")
    if type(enabled) is not bool:
        raise web.HTTPBadRequest()
    from bot.services.audit import add_audit_event
    from core.storage import flush_all, load_config, save_config

    cfg = load_config()
    maint = dict(cfg.get("maintenance") or {})
    maint["enabled"] = enabled
    cfg["maintenance"] = maint
    save_config(cfg)
    await flush_all()
    add_audit_event(
        "admin.maintenance_toggled",
        actor_id=actor,
        details={"enabled": enabled},
    )
    return web.json_response(
        {
            "enabled": enabled,
            "message": "Режим обслуживания включён" if enabled else "Режим обслуживания выключен",
        }
    )


async def templates(request):
    uid = require_admin(request, allow_moderator=True)
    from bot.services.reason_templates import (
        load_reason_templates,
        visible_reason_templates,
    )
    from core.storage import load_config

    cfg = load_config()
    result = {}
    for kind in ("reject", "approve", "update_reject", "update_approve"):
        try:
            vals = load_reason_templates(cfg, kind, "ru")
            result[kind] = visible_reason_templates(vals, kind, uid)
        except Exception:
            result[kind] = []
    return web.json_response(result, headers={"Cache-Control": "private, no-store"})


_req_cover_miss = set()


async def req_cover(request):
    require_admin(request, allow_moderator=True)
    req_id = request.match_info["req_id"]
    if req_id in _req_cover_miss:
        raise web.HTTPNotFound()
    digest = hashlib.sha256(req_id.encode()).hexdigest()
    dest = common.DATA / "covers"
    dest.mkdir(parents=True, exist_ok=True)
    cached = dest / f"req_{digest}.webp"
    if cached.is_file():
        return web.FileResponse(
            cached, headers={"Cache-Control": "private, max-age=3600"}
        )
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT payload FROM requests_items WHERE request_id=?", (req_id,)
        ).fetchone()
    if not row:
        _req_cover_miss.add(req_id)
        raise web.HTTPNotFound()
    entry = json.loads(row[0])
    payload = entry.get("payload") or {}
    plugin = payload.get("plugin") or {}
    file_path = plugin.get("file_path")
    file_id = plugin.get("file_id")
    ext = "." + str(plugin.get("file_extension") or plugin.get("ext") or "plugin").lstrip(".").lower()
    if ext not in (".plugin", ".elyx", ".eaf"):
        fname = str(plugin.get("file_name") or "")
        ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ".plugin"
    if ext not in (".plugin", ".elyx", ".eaf"):
        _req_cover_miss.add(req_id)
        raise web.HTTPNotFound()

    raw_plugin = None
    if file_path and os.path.isfile(file_path):
        try:
            with open(file_path, "rb") as fh:
                raw_plugin = fh.read(25 * 1024 * 1024)
        except OSError:
            raw_plugin = None
    if raw_plugin is None and file_id:
        bot = bot_instance()
        if bot:
            try:
                tg_file = await bot.get_file(file_id)
                if tg_file and tg_file.file_path and (not tg_file.file_size or tg_file.file_size <= 25 * 1024 * 1024):
                    buf = await bot.download_file(tg_file.file_path)
                    raw_plugin = buf.read() if hasattr(buf, "read") else bytes(buf)
            except Exception:
                raw_plugin = None
    if not raw_plugin:
        _req_cover_miss.add(req_id)
        raise web.HTTPNotFound()

    import covers
    from plugin_metadata import document_metadata, icon_ref

    ref = icon_ref(document_metadata(raw_plugin, ext).get("__icon__"))
    if not ref:
        _req_cover_miss.add(req_id)
        raise web.HTTPNotFound()
    bot = bot_instance()
    if not bot:
        raise web.HTTPNotFound()
    try:
        pack, number = ref
        stickers = (await bot.get_sticker_set(name=pack)).stickers
        sticker = stickers[number]
        sfile = (
            sticker.thumbnail
            if sticker.is_animated or sticker.is_video
            else sticker
        )
        if not sfile:
            raise web.HTTPNotFound()
        sbuf = await bot.download(sfile)
        raw_img = sbuf.getvalue() if hasattr(sbuf, "getvalue") else sbuf.read()
        covers.save_image(raw_img, digest, dest)
        src = dest / f"{digest}.webp"
        if src.is_file():
            src.replace(cached)
    except web.HTTPException:
        raise
    except Exception:
        _req_cover_miss.add(req_id)
        raise web.HTTPNotFound() from None
    if not cached.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(
        cached, headers={"Cache-Control": "private, max-age=3600"}
    )


async def example_media(request):
    require_admin(request, allow_moderator=True)
    req_id = request.match_info["req_id"]
    idx_raw = request.match_info["idx"]
    if not idx_raw.isdecimal():
        raise web.HTTPBadRequest()
    idx = int(idx_raw)
    cache_dir = common.DATA / "tmp_media"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key_hash = hashlib.sha256(f"{req_id}:{idx}".encode()).hexdigest()[:24]
    for ext_try in ("mp4", "jpg", "png", "webp"):
        existing = cache_dir / f"{key_hash}.{ext_try}"
        if existing.is_file():
            return web.FileResponse(
                existing, headers={"Cache-Control": "private, max-age=1800"}
            )
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT payload FROM requests_items WHERE request_id=?", (req_id,)
        ).fetchone()
    if not row:
        raise web.HTTPNotFound()
    entry = json.loads(row[0])
    media = (entry.get("payload") or {}).get("comment_media") or []
    if idx < 0 or idx >= len(media) or not isinstance(media[idx], dict):
        raise web.HTTPNotFound()
    file_id = media[idx].get("file_id")
    kind = media[idx].get("type") or "photo"
    if not file_id:
        raise web.HTTPNotFound()
    bot = bot_instance()
    if not bot:
        raise web.HTTPNotFound()
    try:
        tg_file = await bot.get_file(file_id)
        if not tg_file or not tg_file.file_path or (tg_file.file_size and tg_file.file_size > 20 * 1024 * 1024):
            raise web.HTTPNotFound()
        buf = await bot.download_file(tg_file.file_path)
        raw = buf.read() if hasattr(buf, "read") else bytes(buf)
    except web.HTTPException:
        raise
    except Exception:
        raise web.HTTPNotFound() from None
    ext = (tg_file.file_path.rsplit(".", 1)[-1] if "." in tg_file.file_path else "").lower()
    if kind == "video" or ext == "mp4":
        ext = "mp4"
    elif ext not in ("jpg", "jpeg", "png", "webp"):
        ext = "jpg"
    if ext == "jpeg":
        ext = "jpg"
    out_path = cache_dir / f"{key_hash}.{ext}"
    out_path.write_bytes(raw)
    return web.FileResponse(
        out_path, headers={"Cache-Control": "private, max-age=1800"}
    )


def _api_keys_path():
    return common.DATA / "private" / "admin_api_keys.json"


def _load_api_keys() -> dict:
    path = _api_keys_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("keys"), dict):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"keys": {}}


def _save_api_keys(data: dict) -> None:
    path = _api_keys_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def _ensure_user_api_key(uid: int, username: str = "", role: str = "", rotate: bool = False) -> dict:
    data = _load_api_keys()
    keys = data["keys"]
    suid = str(uid)
    existing = keys.get(suid)
    if not rotate and isinstance(existing, dict) and isinstance(existing.get("key"), str) and len(existing["key"]) >= 24:
        if username and existing.get("username") != username:
            existing["username"] = username
            _save_api_keys(data)
        return existing
    now = datetime.now(timezone.utc).isoformat()
    rec = {
        "key": "exf_" + secrets.token_urlsafe(32),
        "user_id": uid,
        "username": username or (existing or {}).get("username") or "",
        "role": role or (existing or {}).get("role") or "admin",
        "created_at": now,
        "last_used_at": "",
        "uses": 0,
        "last_ip": "",
    }
    keys[suid] = rec
    _save_api_keys(data)
    return rec


def _revoke_user_api_key(uid: int) -> bool:
    data = _load_api_keys()
    if str(uid) in data["keys"]:
        del data["keys"][str(uid)]
        _save_api_keys(data)
        return True
    return False


def _match_api_key(provided: str, peer_ip: str = "", record_use: bool = True):
    if not provided:
        return None
    from bot.cache import get_admin_role

    data = _load_api_keys()
    for suid, rec in data["keys"].items():
        stored = rec.get("key") if isinstance(rec, dict) else None
        if not isinstance(stored, str):
            continue
        if hmac.compare_digest(provided, stored):
            uid = int(suid) if suid.isdecimal() else 0
            role = get_admin_role(uid) if uid else None
            if role not in ("super", "admin"):
                return None
            if record_use:
                rec["uses"] = int(rec.get("uses") or 0) + 1
                rec["last_used_at"] = datetime.now(timezone.utc).isoformat()
                if peer_ip:
                    rec["last_ip"] = peer_ip
                rec["role"] = role
                _save_api_keys(data)
            return {"user_id": uid, "username": rec.get("username") or "", "role": role}
    return None


def _extract_bearer(request) -> str:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (
        (request.headers.get("X-API-Key") or "").strip()
        or (request.query.get("key") or "").strip()
    )


def _stats_payload() -> dict:
    from collections import Counter

    by_status = Counter()
    by_type = Counter()
    pending_by_type = Counter()
    pending_appeal = 0
    total_requests = 0
    with closing(db("admin")) as conn:
        for row in conn.execute("SELECT status, payload FROM requests_items"):
            total_requests += 1
            st = row["status"] or "unknown"
            by_status[st] += 1
            try:
                entry = json.loads(row["payload"])
            except (ValueError, TypeError):
                continue
            rtype = entry.get("type") or "unknown"
            by_type[rtype] += 1
            if st == "pending":
                pending_by_type[rtype] += 1
                if (entry.get("payload") or {}).get("is_appeal"):
                    pending_appeal += 1
        total_users = conn.execute("SELECT COUNT(*) FROM users_items").fetchone()[0]
        banned_users = conn.execute(
            "SELECT COUNT(*) FROM users_items WHERE banned=1"
        ).fetchone()[0]
        subs_count = conn.execute(
            "SELECT COUNT(*) FROM subscriptions_items"
        ).fetchone()[0]
    with closing(db("catalog")) as conn:
        plugins_total = conn.execute(
            "SELECT COUNT(*) FROM plugins_items WHERE status='published'"
        ).fetchone()[0]
        icons_total = conn.execute(
            "SELECT COUNT(*) FROM icons_items WHERE status='published'"
        ).fetchone()[0]
    m = metrics.summary(7)
    return {
        "requests": {
            "total": total_requests,
            "pending": by_status["pending"],
            "pending_new": pending_by_type["new"],
            "pending_update": pending_by_type["update"],
            "pending_delete": pending_by_type["delete"],
            "pending_appeal": pending_appeal,
            "rework": by_status["rework"],
            "scheduled": by_status["scheduled"],
            "approved": by_status["approved"],
            "published": by_status["published"],
            "rejected": by_status["rejected"],
            "error": by_status["error"],
            "total_new": by_type["new"],
            "total_update": by_type["update"],
            "total_delete": by_type["delete"],
        },
        "catalog": {
            "plugins": plugins_total,
            "icons": icons_total,
        },
        "users": {
            "total": total_users,
            "banned": banned_users,
            "subscriptions": subs_count,
        },
        "metrics_7d": {
            "total": m["total"],
            "last_24h": m["last_24h"],
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


async def admin_stats(request):
    provided = _extract_bearer(request)
    peer = request.headers.get("X-Real-IP") or request.remote or ""
    owner = await asyncio.to_thread(_match_api_key, provided, peer, True)
    authed = owner is not None
    if not authed:
        try:
            require_admin(request, allow_moderator=True)
            authed = True
        except web.HTTPException:
            pass
    if not authed:
        raise web.HTTPUnauthorized(text="Invalid or missing admin API key")
    data = await asyncio.to_thread(_stats_payload)
    return web.json_response(
        data, headers={"Cache-Control": "private, no-store"}
    )


async def admin_api_key(request):
    actor = require_admin(request, allow_moderator=True)
    role = "admin" if request.get(LIMITED) else "super"
    username = request.get(common.USERNAME) or ""
    if request.method == "POST":
        rec = await asyncio.to_thread(
            _ensure_user_api_key, actor, username, role, True
        )
        try:
            from bot.services.audit import add_audit_event

            add_audit_event("admin.api_key_rotated", actor_id=actor, actor=username)
        except Exception:
            pass
        return web.json_response(
            {"key": rec["key"], "message": "Ваш личный API-ключ перевыпущен"},
            headers={"Cache-Control": "private, no-store"},
        )
    rec = await asyncio.to_thread(
        _ensure_user_api_key, actor, username, role, False
    )
    return web.json_response(
        {
            "key": rec["key"],
            "uses": rec.get("uses") or 0,
            "last_used_at": rec.get("last_used_at") or "",
        },
        headers={"Cache-Control": "private, no-store"},
    )


async def admin_api_keys_registry(request):
    actor = require_admin(request)
    if request.method == "POST":
        body = await request.json()
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        action = body.get("action")
        if action == "identify":
            probe = str(body.get("key") or "").strip()
            match = await asyncio.to_thread(_match_api_key, probe, "", False)
            if not match:
                return web.json_response(
                    {"found": False, "message": "Ключ не найден среди активных ключей админов"}
                )
            return web.json_response({"found": True, "owner": match})
        if action == "revoke":
            target_uid = body.get("user_id")
            if not str(target_uid or "").isdecimal():
                raise web.HTTPBadRequest()
            removed = await asyncio.to_thread(_revoke_user_api_key, int(target_uid))
            if removed:
                try:
                    from bot.services.audit import add_audit_event

                    add_audit_event(
                        "admin.api_key_revoked",
                        actor_id=actor,
                        details={"target_user_id": int(target_uid)},
                    )
                except Exception:
                    pass
            return web.json_response(
                {"ok": removed, "message": "Ключ отозван" if removed else "Ключ не найден"}
            )
        raise web.HTTPBadRequest()

    data = await asyncio.to_thread(_load_api_keys)
    items = []
    for suid, rec in data["keys"].items():
        if not isinstance(rec, dict):
            continue
        k = str(rec.get("key") or "")
        items.append(
            {
                "user_id": int(suid) if suid.isdecimal() else suid,
                "username": rec.get("username") or "",
                "role": rec.get("role") or "admin",
                "prefix": (k[:10] + "…" + k[-4:]) if len(k) > 16 else "•••",
                "created_at": rec.get("created_at") or "",
                "last_used_at": rec.get("last_used_at") or "",
                "uses": int(rec.get("uses") or 0),
                "last_ip": rec.get("last_ip") or "",
            }
        )
    items.sort(key=lambda x: x["last_used_at"] or x["created_at"], reverse=True)
    return web.json_response(
        {"items": items}, headers={"Cache-Control": "private, no-store"}
    )


def setup(app):
    app.router.add_get("/api/admin/overview", overview)
    app.router.add_get("/api/admin/stats", admin_stats)
    app.router.add_get("/api/admin/api-key", admin_api_key)
    app.router.add_post("/api/admin/api-key", admin_api_key)
    app.router.add_get("/api/admin/api-keys", admin_api_keys_registry)
    app.router.add_post("/api/admin/api-keys", admin_api_keys_registry)
    app.router.add_get("/api/admin/templates", templates)
    app.router.add_get("/api/admin/req-cover/{req_id}", req_cover)
    app.router.add_get("/api/admin/media/{req_id}/{idx}", example_media)
    app.router.add_get("/api/admin/blocklist", blocklist)
    app.router.add_post("/api/admin/blocklist", blocklist)
    app.router.add_post("/api/admin/backup", trigger_backup)
    app.router.add_post("/api/admin/maintenance", toggle_maintenance)
    app.router.add_get("/api/admin/preferences", preferences)
    app.router.add_post("/api/admin/preferences", preferences)
    app[TASKS] = set()
    app.on_shutdown.append(drain)
    app.router.add_get(
        "/api/admin/{section:queue|catalog|users|poster|audit|broadcast}", read
    )
    app.router.add_post(
        "/api/admin/{action:decision|vote|category|ban|schedule|cancel|broadcast}",
        write,
    )
