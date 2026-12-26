import asyncio
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from contextlib import closing
from datetime import datetime, timezone
from html.parser import HTMLParser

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


_TG_ALLOWED_TAGS = {
    "b": "b",
    "strong": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "ins": "u",
    "s": "s",
    "del": "s",
    "strike": "s",
    "code": "code",
    "pre": "pre",
    "blockquote": "blockquote",
    "tg-spoiler": "tg-spoiler",
    "span": "span",
    "tg-emoji": "tg-emoji",
    "a": "a",
}


class _TgHtmlSanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        out_tag = _TG_ALLOWED_TAGS.get(t)
        if not out_tag:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if out_tag == "a":
            href = attr_map.get("href", "").strip()
            if not re.match(r"^(https?://|tg://user\?id=\d+$)", href, re.I):
                return
            self.parts.append(f'<a href="{html.escape(href, quote=True)}">')
            self.stack.append("a")
        elif out_tag == "span":
            if "tg-spoiler" not in attr_map.get("class", "").split():
                return
            self.parts.append('<span class="tg-spoiler">')
            self.stack.append("span")
        elif out_tag == "tg-emoji":
            eid = attr_map.get("emoji-id", "").strip()
            if not eid.isdecimal():
                return
            self.parts.append(f'<tg-emoji emoji-id="{eid}">')
            self.stack.append("tg-emoji")
        elif out_tag == "blockquote":
            exp = " expandable" if "expandable" in attr_map else ""
            self.parts.append(f"<blockquote{exp}>")
            self.stack.append("blockquote")
        else:
            self.parts.append(f"<{out_tag}>")
            self.stack.append(out_tag)

    def handle_endtag(self, tag):
        out_tag = _TG_ALLOWED_TAGS.get(tag.lower())
        if not out_tag or out_tag not in self.stack:
            return
        while self.stack:
            top = self.stack.pop()
            self.parts.append(f"</{top}>")
            if top == out_tag:
                break

    def handle_data(self, data):
        self.parts.append(html.escape(data, quote=False))

    def finish(self):
        while self.stack:
            self.parts.append(f"</{self.stack.pop()}>")
        return "".join(self.parts)


def _sanitize_tg_html(raw: str) -> str:
    parser = _TgHtmlSanitizer()
    parser.feed(str(raw or ""))
    parser.close()
    return parser.finish().strip()


def _normalize_poster_buttons(raw) -> list[list[dict]]:
    if not raw:
        return []
    if not isinstance(raw, list):
        raise web.HTTPBadRequest(text="Некорректный формат кнопок")
    valid_styles = {"danger", "success", "primary"}
    rows = []
    for row in raw[:10]:
        if not isinstance(row, list):
            continue
        built = []
        for btn in row[:8]:
            if not isinstance(btn, dict):
                continue
            text = str(btn.get("text") or "").strip()[:100]
            url = str(btn.get("url") or "").strip()[:512]
            if not text or not url:
                continue
            if not re.match(r"^(https?://|tg://)", url, re.I):
                raise web.HTTPBadRequest(text="Ссылка кнопки должна начинаться с https://, http:// или tg://")
            entry = {"text": text, "url": url}
            style = str(btn.get("style") or "").strip()
            if style in valid_styles:
                entry["style"] = style
            icon_id = str(btn.get("icon_custom_emoji_id") or "").strip()
            if icon_id.isdecimal():
                entry["icon_custom_emoji_id"] = icon_id
            built.append(entry)
        if built:
            rows.append(built)
    return rows


_USER_KNOWN_KEYS = {
    "language",
    "banned",
    "ban_reason",
    "banned_at",
    "ban_permanent",
    "username",
    "primary_username",
    "full_name",
    "first_name",
    "last_name",
    "created_at",
    "last_seen_at",
    "identity_checked_at",
    "rules_read_at",
    "rules_read_ids",
    "quiz_passed_at",
    "broadcast_enabled",
    "broadcast_paid",
    "utc_offset",
    "moderation_preferences",
    "hidden_moderation_templates",
}


def _fmt_epoch_iso(val):
    if isinstance(val, (int, float)) and val > 100000000:
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc).isoformat()
        except (OSError, ValueError, OverflowError):
            return ""
    return val if isinstance(val, str) else ""


def project(section, key, item, actor):
    if section == "audit":
        return pick(item, "created_at", "event", "actor_id", "actor", "request_id")
    base = {"id": str(key), "rev": revision(item)}
    if section == "users":
        extra = {}
        for k, v in item.items():
            if k in _USER_KNOWN_KEYS:
                continue
            if isinstance(v, (str, int, float, bool)):
                extra[k] = str(v)[:160] if isinstance(v, str) else v
            elif isinstance(v, list):
                extra[k] = f"[{len(v)}]"
            elif isinstance(v, dict):
                extra[k] = json.dumps(v, ensure_ascii=False)[:180]
        created_at_val = item.get("created_at") or ""
        last_seen_val = item.get("last_seen_at") or ""
        checked_iso = _fmt_epoch_iso(item.get("identity_checked_at"))
        if created_at_val and created_at_val == last_seen_val and checked_iso:
            try:
                t_cr = datetime.fromisoformat(created_at_val).timestamp()
                t_ch = datetime.fromisoformat(checked_iso).timestamp()
                if abs(t_cr - t_ch) <= 5:
                    created_at_val = ""
                    last_seen_val = ""
            except (TypeError, ValueError):
                pass
        return (
            base
            | pick(
                item,
                "username",
                "primary_username",
                "full_name",
                "first_name",
                "last_name",
                "language",
                "ban_reason",
                "banned_at",
                "rules_read_at",
                "quiz_passed_at",
                "utc_offset",
            )
            | {
                "created_at": created_at_val,
                "last_seen_at": last_seen_val,
                "banned": bool(item.get("banned")),
                "ban_permanent": bool(item.get("ban_permanent")),
                "broadcast_enabled": item.get("broadcast_enabled") is not False,
                "broadcast_paid": bool(item.get("broadcast_paid")),
                "identity_checked_at": checked_iso,
                "avatar_url": f"/api/admin/user-avatar/{key}",
                "extra": extra,
            }
        )
    if section == "catalog":
        ru = item.get("ru") if isinstance(item.get("ru"), dict) else {}
        en = item.get("en") if isinstance(item.get("en"), dict) else {}
        cm = item.get("channel_message") if isinstance(item.get("channel_message"), dict) else {}
        authors = item.get("authors") if isinstance(item.get("authors"), dict) else {}
        reqs = item.get("requirements") if isinstance(item.get("requirements"), dict) else {}
        settings = item.get("settings") if isinstance(item.get("settings"), dict) else {}
        link = str(cm.get("link") or "")
        author_val = authors.get("ru") or authors.get("en") or item.get("author") or ""
        return (
            base
            | pick(item, "status", "version", "published_at", "updated_at")
            | {
                "name": ru.get("name") or en.get("name") or item.get("name") or str(key),
                "name_en": en.get("name") or "",
                "author": str(author_val),
                "min_version": str(reqs.get("min_version") or ru.get("min_version") or ""),
                "has_ui_settings": bool(settings.get("has_ui")),
                "description_ru": str(ru.get("description") or ""),
                "description_en": str(en.get("description") or ""),
                "usage_ru": str(ru.get("usage") or ""),
                "usage_en": str(en.get("usage") or ""),
                "views": int(cm.get("views") or 0) if str(cm.get("views") or "").isdigit() else 0,
                "link": link,
                "has_channel_post": bool(cm.get("message_id")),
                "cover": catalog_api.cover_for(str(key), link),
                "categories": categories_for(item),
            }
        )
    payload = item.get("payload") or {}
    is_unban = item.get("type") == "unban_appeal"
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
    cover = "" if is_unban else catalog_api.cover_for(slug)
    if (
        not is_unban
        and not cover
        and payload.get("plugin")
        and (plugin.get("icon") or plugin.get("file_path") or plugin.get("file_id"))
    ):
        cover = "/api/admin/req-cover/" + str(key)
    uname = str(payload.get("username") or "").lstrip("@")
    uid_str = str(payload.get("user_id") or "")
    display_name = plugin.get("name")
    if is_unban and not display_name:
        if uname:
            display_name = f"Апелляция · @{uname}"
        elif uid_str:
            display_name = f"Апелляция · ID {uid_str}"
        else:
            display_name = "Апелляция на разбан"
    return (
        base
        | pick(item, "type", "status", "submitted_at")
        | pick(
            payload,
            "user_id",
            "username",
            "admin_comment",
            "appeal_comment",
            "appeal_text",
            "description_ru",
            "usage_ru",
            "changelog",
        )
        | pick(plugin, "name", "version", "description", "sha256")
        | {
            "name": display_name or plugin.get("name"),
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
            and str(actor) != uid_str
            and not payload.get("update_notification_pending"),
            "appeal_decision": is_unban
            and item.get("status") == "pending"
            and str(actor) != uid_str,
            "appeal": bool(payload.get("is_appeal")),
            "votable": not is_unban
            and item.get("status") in ("pending", "error", "scheduled")
            and item.get("type") != "delete"
            and not payload.get("update_notification_pending")
            and not item.get("history_only")
            and str(actor) != uid_str,
        }
    )


def document(section, actor, offset, query=None):
    query = query or {}
    with closing(db("admin")) as conn:
        row = conn.execute(
            "SELECT value FROM documents WHERE key=?",
            ("meta:broadcasts" if section == "broadcast" else "meta:poster",),
        ).fetchone()
    doc = json.loads(row[0]) if row else {}
    result = {}
    search = str(query.get("q") or "").strip().casefold()
    flt = str(query.get("filter") or "").strip()
    sort_by = str(query.get("sort") or "").strip()
    if section == "poster":
        result["channels"] = [
            pick(c, "chat_id", "title", "username", "added_at")
            for c in doc.get("channels", [])
            if isinstance(c, dict)
            and (
                actor == c.get("owner_user_id")
                or actor in (c.get("admin_ids") or [])
            )
        ]
        ch_titles = {c.get("chat_id"): str(c.get("title") or "") for c in result["channels"]}
        posts = [
            p
            for p in doc.get("posts", [])
            if isinstance(p, dict) and p.get("owner_user_id") == actor
        ]
        if flt and flt != "all":
            posts = [p for p in posts if p.get("status") == flt]
        if search:
            posts = [
                p
                for p in posts
                if search in str((p.get("content") or {}).get("html_text") or "").casefold()
                or search in str(ch_titles.get(p.get("chat_id"), "")).casefold()
                or search in str(p.get("chat_id") or "")
                or search in str(p.get("id") or "").casefold()
            ]
        if sort_by == "run_at_asc":
            posts.sort(key=lambda p: str(p.get("run_at") or ""))
        elif sort_by == "created_desc":
            posts.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
        else:
            posts.sort(key=lambda p: str(p.get("run_at") or ""), reverse=True)
        items = []
        for p in posts:
            content = p.get("content") or {}
            media = [m for m in (content.get("media") or []) if isinstance(m, dict)]
            items.append(
                pick(
                    p,
                    "id",
                    "status",
                    "run_at",
                    "created_at",
                    "chat_id",
                    "sent_message_id",
                    "delete_at",
                    "error",
                )
                | {
                    "text": str(content.get("html_text") or ""),
                    "buttons": content.get("buttons") if isinstance(content.get("buttons"), list) else [],
                    "repeat_days": int(content.get("repeat_days") or 0),
                    "delete_after_minutes": int(content.get("delete_after_minutes") or 0),
                    "media_count": len(media),
                    "media_types": [str(m.get("type") or "media") for m in media],
                    "rich": bool(content.get("rich")),
                    "rev": revision(p),
                }
            )
    else:
        runs = [r for r in reversed(doc.get("runs", [])) if isinstance(r, dict)]
        if search:
            runs = [
                r
                for r in runs
                if search in str(r.get("text") or "").casefold()
                or search in str(r.get("actor") or "").casefold()
                or search in str(r.get("actor_id") or "")
                or search in str(r.get("kind") or "").casefold()
            ]
        items = [
            pick(
                r,
                "id",
                "kind",
                "total",
                "sent",
                "failed",
                "status",
                "created_at",
                "finished_at",
                "actor_id",
                "actor",
                "text",
            )
            for r in runs
        ]
    return result | {"items": items[offset : offset + LIMIT], "total": len(items)}


_CATALOG_SORTS = {
    "updated": "COALESCE(json_extract(CAST(payload AS TEXT),'$.updated_at'), json_extract(CAST(payload AS TEXT),'$.published_at'), '') DESC",
    "published": "COALESCE(json_extract(CAST(payload AS TEXT),'$.published_at'), json_extract(CAST(payload AS TEXT),'$.channel_message.date'), '') DESC, sort_order DESC",
    "old": "COALESCE(json_extract(CAST(payload AS TEXT),'$.published_at'), '') ASC",
    "name": "fold(COALESCE(NULLIF(json_extract(CAST(payload AS TEXT),'$.ru.name'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.name'),''), slug)) ASC",
    "views": "CAST(COALESCE(json_extract(CAST(payload AS TEXT),'$.channel_message.views'), 0) AS INTEGER) DESC",
}
_USER_SORTS = {
    "banned_at": "COALESCE(json_extract(CAST(payload AS TEXT),'$.banned_at'), '') DESC, CAST(user_id AS INTEGER) DESC",
    "joined": "COALESCE(json_extract(CAST(payload AS TEXT),'$.created_at'), json_extract(CAST(payload AS TEXT),'$.quiz_passed_at'), '') DESC, CAST(user_id AS INTEGER) DESC",
    "active": "COALESCE(NULLIF(json_extract(CAST(payload AS TEXT),'$.last_seen_at'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.rules_read_at'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.quiz_passed_at'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.created_at'),''), '') DESC, CAST(user_id AS INTEGER) DESC",
    "name": "fold(COALESCE(NULLIF(json_extract(CAST(payload AS TEXT),'$.full_name'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.first_name'),''), NULLIF(json_extract(CAST(payload AS TEXT),'$.username'),''), user_id)) ASC",
    "id_desc": "CAST(user_id AS INTEGER) DESC",
    "id_asc": "CAST(user_id AS INTEGER) ASC",
}


def listing(section, actor, query, limited=False):
    page = query.get("page", "0")
    if not page.isdecimal() or len(page) > 6:
        raise web.HTTPBadRequest()
    offset = int(page) * LIMIT
    if section not in TABLES:
        return document(section, actor, offset, query)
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
          AND COALESCE(CAST(payload AS TEXT),'$.payload.user_id') IS NOT NULL
          AND COALESCE(CAST(json_extract(CAST(payload AS TEXT),'$.payload.user_id') AS TEXT),'') != ?"""
        params.append(str(actor))
    value = query.get("filter", "")
    if status and value:
        where += f" AND {status}=?"
        params.append(value)
    sort_key = str(query.get("sort") or "").strip()
    if section == "catalog":
        order = _CATALOG_SORTS.get(sort_key, _CATALOG_SORTS["published"])
    elif section == "users":
        if not sort_key:
            sort_key = "banned_at" if value == "1" else "active"
        order = _USER_SORTS.get(sort_key, _USER_SORTS["active"])
    search = query.get("q", "").strip()
    if len(search) > 160:
        raise web.HTTPBadRequest()
    if search:
        paths = {
            "queue": ("payload.plugin.name", "payload.username", "payload.user_id", "payload.appeal_text"),
            "catalog": ("name", "ru.name", "en.name", "authors.ru", "authors.en"),
            "users": ("username", "primary_username", "full_name", "first_name", "ban_reason"),
            "audit": ("event", "actor_id", "actor", "request_id"),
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
    if section == "users" and items:
        uid_list = [str(it["id"]) for it in items]
        placeholders = ",".join("?" for _ in uid_list)
        subs_map = {}
        reqs_map = {}
        try:
            with closing(db("admin")) as conn:
                for uid_val, cnt in conn.execute(
                    f"SELECT user_id, COUNT(*) FROM subscriptions_items WHERE user_id IN ({placeholders}) GROUP BY user_id",
                    uid_list,
                ):
                    subs_map[str(uid_val)] = int(cnt)
                for uid_val, cnt in conn.execute(
                    f"SELECT CAST(json_extract(CAST(payload AS TEXT),'$.payload.user_id') AS TEXT) AS uid, COUNT(*) FROM requests_items WHERE CAST(json_extract(CAST(payload AS TEXT),'$.payload.user_id') AS TEXT) IN ({placeholders}) GROUP BY uid",
                    uid_list,
                ):
                    if uid_val:
                        reqs_map[str(uid_val)] = int(cnt)
        except Exception:
            pass
        need_ban_date = {str(it["id"]) for it in items if it.get("banned") and not it.get("banned_at")}
        ban_dates = {}
        if need_ban_date:
            try:
                with closing(db("audit")) as conn:
                    for (raw_ev,) in conn.execute(
                        "SELECT payload FROM events ORDER BY id DESC LIMIT 2000"
                    ):
                        try:
                            ev = json.loads(raw_ev)
                        except (ValueError, TypeError):
                            continue
                        if ev.get("event") not in ("web.ban", "moderation.ban", "moderation.author_banned"):
                            continue
                        det = ev.get("details") or {}
                        target_s = str(det.get("user_id") or "")
                        if target_s in need_ban_date and target_s not in ban_dates:
                            ts = ev.get("created_at") or ev.get("timestamp") or ""
                            if ts:
                                ban_dates[target_s] = ts
                            if len(ban_dates) == len(need_ban_date):
                                break
            except Exception:
                pass
        for it in items:
            sid = str(it["id"])
            it["subscriptions_count"] = subs_map.get(sid, 0)
            it["requests_count"] = reqs_map.get(sid, 0)
            if not it.get("banned_at") and sid in ban_dates:
                it["banned_at"] = ban_dates[sid]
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
    section = request.match_info["section"]
    actor = require_admin(request, allow_moderator=section == "queue")
    result = await asyncio.to_thread(
        listing,
        section,
        actor,
        request.query,
        request.get(LIMITED, False),
    )
    if section == "users" and result.get("items"):
        bot = bot_instance()
        if bot:
            to_resolve = []
            for it in result["items"]:
                if not it.get("username") and not it.get("full_name") and not it.get("first_name"):
                    if not it.get("identity_checked_at") and str(it["id"]).isdecimal():
                        to_resolve.append(int(it["id"]))
                if len(to_resolve) >= 12:
                    break
            if to_resolve:
                try:
                    from bot.services.chat_info import get_chat_labels

                    labels = await asyncio.wait_for(
                        get_chat_labels(bot, to_resolve, resolve_members=True),
                        timeout=3.5,
                    )
                    for it in result["items"]:
                        uid_i = int(it["id"]) if str(it["id"]).isdecimal() else None
                        info = labels.get(uid_i) if uid_i is not None else None
                        if info:
                            if info.get("username") and not it.get("username"):
                                it["username"] = info["username"]
                            if info.get("name") and not it.get("full_name"):
                                it["full_name"] = info["name"]
                except Exception:
                    pass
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
        bot = bot_instance()
        if bot:
            try:
                from bot.services.chat_info import get_chat_labels

                await asyncio.wait_for(
                    get_chat_labels(bot, [target], resolve_members=True), timeout=2.5
                )
            except Exception:
                pass
    else:
        users.unban_user(target)
        try:
            from core.request_store import list_requests, update_request_status
            from core.storage import flush_documents

            closed_any = False
            for req in list_requests():
                if req.get("type") == "unban_appeal" and req.get("status") == "pending":
                    rp = req.get("payload") if isinstance(req.get("payload"), dict) else {}
                    if str(rp.get("user_id") or "") == str(target):
                        update_request_status(
                            str(req.get("id")),
                            "published",
                            comment="Пользователь разблокирован",
                            actor_id=actor,
                        )
                        closed_any = True
            if closed_any:
                await flush_documents("requests")
        except Exception:
            pass
    await users.flush_user_store()
    add_audit_event(
        "web.ban" if data["banned"] else "web.unban",
        actor_id=actor,
        details={"user_id": target},
    )
    return "Доступ изменён"


async def appeal_decision(actor, data):
    req_id = field(data, "id", 80)
    choice = field(data, "decision", 20)
    if choice not in ("approve", "deny", "banfinal") or data.get("confirm") != choice:
        raise web.HTTPBadRequest()
    from bot.services.audit import add_audit_event
    from core import user_store as users
    from core.request_store import get_request_by_id, update_request_status
    from core.storage import flush_documents

    entry = get_request_by_id(req_id)
    if not entry or entry.get("type") != "unban_appeal":
        raise web.HTTPNotFound(text="Апелляция не найдена")
    check(entry, data)
    if entry.get("status") != "pending":
        raise web.HTTPConflict(text="Апелляция уже рассмотрена")
    payload = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}
    target_uid = int(payload.get("user_id") or 0)
    if target_uid == actor:
        raise web.HTTPForbidden()

    if choice == "approve":
        if target_uid:
            users.unban_user(target_uid)
        update_request_status(
            req_id, "published", comment="Апелляция одобрена", actor_id=actor
        )
        add_audit_event(
            "moderation.appeal_approved",
            actor_id=actor,
            request_id=req_id,
            details={"user_id": target_uid},
        )
        notify_key = "appeal_approved"
        msg = "Апелляция одобрена, пользователь разблокирован"
    elif choice == "banfinal":
        if target_uid:
            users.update_user(target_uid, banned=True, ban_permanent=True)
        update_request_status(
            req_id,
            "rejected",
            comment="Апелляция отклонена, бан окончательный",
            actor_id=actor,
        )
        add_audit_event(
            "moderation.appeal_banned_final",
            actor_id=actor,
            request_id=req_id,
            details={"user_id": target_uid},
        )
        notify_key = "appeal_banned_final"
        msg = "Апелляция отклонена, бан установлен навсегда"
    else:
        update_request_status(
            req_id, "rejected", comment="Апелляция отклонена", actor_id=actor
        )
        add_audit_event(
            "moderation.appeal_denied",
            actor_id=actor,
            request_id=req_id,
            details={"user_id": target_uid},
        )
        notify_key = "appeal_denied"
        msg = "Апелляция отклонена"

    await users.flush_user_store()
    await flush_documents("requests")

    bot = bot_instance()
    if bot:
        try:
            from bot.routers.admin_flow import delete_forum_request_message

            await delete_forum_request_message(bot, entry)
        except Exception:
            pass
        if target_uid:
            try:
                from bot.locales import t
                from core.user_store import get_lang

                await bot.send_message(
                    target_uid,
                    t(notify_key, get_lang(target_uid)),
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except Exception:
                pass
    return msg


async def delete_user_data(actor, data):
    uid = field(data, "id", 16)
    if (
        not uid.isdecimal()
        or int(uid) <= 0
        or int(uid) == actor
        or str(data.get("confirm") or "") != uid
    ):
        raise web.HTTPBadRequest()
    from bot.cache import get_admins
    from bot.services.audit import add_audit_event
    from core import user_store as users
    from core.storage import flush_documents, load_subscriptions, save_subscriptions

    target = int(uid)
    if target in get_admins():
        raise web.HTTPForbidden(text="Нельзя удалить данные администратора")
    removed = users.delete_user(target)
    await users.flush_user_store()
    subs_doc = load_subscriptions()
    subs = subs_doc.get("subscriptions") if isinstance(subs_doc.get("subscriptions"), dict) else {}
    had_subs = str(target) in subs
    if had_subs:
        subs.pop(str(target), None)
        subs_doc["subscriptions"] = subs
        save_subscriptions(subs_doc)
        await flush_documents("subscriptions")
    av_path = common.DATA / "avatars" / f"u_{target}.jpg"
    if av_path.is_file():
        try:
            av_path.unlink()
        except OSError:
            pass
    _avatar_miss.pop(str(target), None)
    add_audit_event(
        "web.user_deleted",
        actor_id=actor,
        details={"user_id": target, "had_record": removed, "had_subs": had_subs},
    )
    return "Все сохранённые данные пользователя удалены"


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


async def catalog_edit(actor, data):
    slug = field(data, "id", 160)
    try:
        keys = normalize_categories(data.get("categories"), strict=True)
    except ValueError:
        raise web.HTTPBadRequest(text="Проверьте категории") from None
    if not keys:
        raise web.HTTPBadRequest(text="Выберите от одной до трёх категорий")
    from bot.services.audit import add_audit_event
    from core.catalog import invalidate_catalog_cache
    from core.storage import flush_documents, load_plugins, save_plugins

    doc = load_plugins()
    matches = [p for p in doc["plugins"] if p.get("slug") == slug]
    if len(matches) != 1:
        raise web.HTTPConflict(text="Плагин не найден")
    item = matches[0]
    check(item, data)
    name = field(data, "name", 120)
    name_en = str(data.get("name_en") or "").strip()[:120]
    author = str(data.get("author") or "").strip()[:200]
    version = str(data.get("version") or "").strip()[:60]
    min_version = str(data.get("min_version") or "").strip()[:40]
    has_ui = bool(data.get("has_ui_settings"))
    desc_ru = str(data.get("description_ru") or "").strip()[:3500]
    desc_en = str(data.get("description_en") or "").strip()[:3500]
    usage_ru = str(data.get("usage_ru") or "").strip()[:3500]
    usage_en = str(data.get("usage_en") or "").strip()[:3500]

    ru = item.setdefault("ru", {})
    en = item.setdefault("en", {})
    ru["name"] = name
    ru["description"] = desc_ru
    ru["usage"] = usage_ru
    if version:
        ru["version"] = version
    if min_version:
        ru["min_version"] = min_version
    en["name"] = name_en or name
    if desc_en:
        en["description"] = desc_en
    if usage_en:
        en["usage"] = usage_en
    if version:
        en["version"] = version
        item["version"] = version
    if min_version:
        en["min_version"] = min_version
    authors = item.setdefault("authors", {})
    authors["ru"] = author
    if not authors.get("en"):
        authors["en"] = author
    reqs = item.setdefault("requirements", {})
    reqs["min_version"] = min_version
    settings = item.setdefault("settings", {})
    settings["has_ui"] = has_ui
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

    channel_note = ""
    if data.get("sync_channel"):
        cm = item.get("channel_message") or {}
        message_id = cm.get("message_id")
        if message_id:
            try:
                from bot.services.publish import build_channel_post
                from userbot.client import get_userbot

                userbot = await get_userbot()
                if not userbot:
                    channel_note = " (пост в канале не обновлён: юзербот недоступен)"
                else:
                    entry = {
                        "payload": {
                            "plugin": {
                                "name": name,
                                "author": author,
                                "description": desc_ru or desc_en,
                                "version": version or item.get("version") or "",
                                "min_version": min_version,
                                "has_ui_settings": has_ui,
                            },
                            "description_ru": desc_ru,
                            "description_en": desc_en,
                            "usage_ru": usage_ru,
                            "usage_en": usage_en,
                            "categories": keys,
                            "category": keys[0],
                        }
                    }
                    post_text = build_channel_post(entry)
                    ent = await userbot.get_publish_entity()
                    ok = await userbot.edit_channel_text(ent, int(message_id), post_text)
                    channel_note = " и пост в канале обновлён" if ok else " (пост в канале не изменён)"
            except Exception as exc:
                channel_note = f" (не удалось обновить пост: {exc})"
    add_audit_event(
        "web.catalog_edit",
        actor_id=actor,
        details={"slug": slug, "categories": keys, "version": version},
    )
    return f"Плагин обновлён в каталоге{channel_note}"


async def catalog_delete(actor, data, tasks):
    slug = field(data, "id", 160)
    reason = field(data, "reason", 500)
    if str(data.get("confirm") or "") != slug:
        raise web.HTTPBadRequest()
    from bot.services.audit import add_audit_event
    from bot.services.request_publication import (
        notify_plugin_authors_removed,
        remove_published_plugin,
    )
    from core.catalog import invalidate_catalog_cache

    try:
        removed = await remove_published_plugin(slug)
    except ValueError as exc:
        raise web.HTTPConflict(text=str(exc)) from None
    invalidate_catalog_cache()
    add_audit_event(
        "moderation.plugin_deleted",
        actor_id=actor,
        details={"item": slug, "reason": reason},
    )
    bot = bot_instance()
    if bot:
        t = asyncio.create_task(notify_plugin_authors_removed(bot, removed, reason))
        tasks.add(t)
        t.add_done_callback(tasks.discard)
    return "Плагин удалён из каталога"


async def schedule(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    send_now = bool(data.get("send_now"))
    try:
        channel = int(field(data, "channel", 32))
    except ValueError:
        raise web.HTTPBadRequest() from None
    if send_now:
        when = datetime.now(timezone.utc)
    else:
        try:
            when = datetime.fromisoformat(field(data, "run_at"))
        except ValueError:
            raise web.HTTPBadRequest() from None
        if not when.tzinfo or when <= datetime.now(timezone.utc):
            raise web.HTTPBadRequest(text="Выберите будущее время")
    raw_text = str(data.get("text") or "").strip()
    if not raw_text or len(raw_text) > 4096:
        raise web.HTTPBadRequest(text="Проверьте текст поста (1–4096 символов)")
    text = _sanitize_tg_html(raw_text)
    buttons = _normalize_poster_buttons(data.get("buttons"))
    if not poster.can_manage(poster.get_channel(channel), actor):
        raise web.HTTPForbidden()
    if not await poster.is_channel_admin(bot_instance(), channel, actor):
        raise web.HTTPForbidden(text="Нет прав администратора в канале")
    repeat = int(data.get("repeat_days", 0) or 0)
    delete = int(data.get("delete_after_minutes", 0) or 0)
    if not 0 <= repeat <= 365 or not 0 <= delete <= 2879:
        raise web.HTTPBadRequest()
    entry = poster.add_post(
        actor,
        channel,
        when.astimezone(timezone.utc).isoformat(),
        {
            "html_text": text,
            "buttons": buttons,
            "repeat_days": repeat,
            "delete_after_minutes": delete,
            "rich": bool(data.get("rich")),
        },
    )
    if send_now:
        ok = await poster.deliver_post(bot_instance(), entry)
        await flush_documents("poster")
        if not ok:
            raise web.HTTPBadGateway(text="Не удалось отправить пост сейчас — проверьте права бота")
        return "Пост отправлен в канал"
    await flush_documents("poster")
    return "Пост запланирован"


async def poster_edit(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    pid = field(data, "id", 64)
    post = poster.get_post(pid)
    if not post:
        raise web.HTTPNotFound(text="Пост не найден")
    if post.get("owner_user_id") != actor:
        raise web.HTTPForbidden()
    if not await poster.is_channel_admin(bot_instance(), post.get("chat_id"), actor):
        raise web.HTTPForbidden(text="Нет прав администратора в канале")
    check(post, data)
    raw_text = str(data.get("text") or "").strip()
    if not raw_text or len(raw_text) > 4096:
        raise web.HTTPBadRequest(text="Проверьте текст поста")
    new_text = _sanitize_tg_html(raw_text)
    buttons = _normalize_poster_buttons(data.get("buttons"))
    old_content = dict(post.get("content") or {})
    status = post.get("status")
    run_at_iso = None
    if status == "scheduled" and data.get("run_at"):
        try:
            when = datetime.fromisoformat(str(data["run_at"]))
        except ValueError:
            raise web.HTTPBadRequest(text="Некорректная дата") from None
        if not when.tzinfo or when <= datetime.now(timezone.utc):
            raise web.HTTPBadRequest(text="Выберите будущее время")
        run_at_iso = when.astimezone(timezone.utc).isoformat()
    if status == "sent":
        await poster.edit_sent_post(bot_instance(), post, new_text, buttons)
    old_content["html_text"] = new_text
    old_content["buttons"] = buttons
    if "repeat_days" in data:
        rd = int(data.get("repeat_days") or 0)
        if not 0 <= rd <= 365:
            raise web.HTTPBadRequest()
        old_content["repeat_days"] = rd
    if "delete_after_minutes" in data:
        dm = int(data.get("delete_after_minutes") or 0)
        if not 0 <= dm <= 2879:
            raise web.HTTPBadRequest()
        old_content["delete_after_minutes"] = dm
    if not poster.update_post(
        pid, actor, content=old_content, run_at_iso=run_at_iso, allow_sent=True
    ):
        raise web.HTTPConflict()
    await flush_documents("poster")
    return "Пост обновлён"


async def poster_delete_sent(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    pid = field(data, "id", 64)
    post = poster.get_post(pid)
    if not post:
        raise web.HTTPNotFound(text="Пост не найден")
    if post.get("owner_user_id") != actor:
        raise web.HTTPForbidden()
    if str(data.get("confirm") or "") != pid:
        raise web.HTTPBadRequest()
    await poster.delete_sent_post(bot_instance(), post)
    await flush_documents("poster")
    return "Пост удалён из канала"


async def poster_send_now(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    pid = field(data, "id", 64)
    post = poster.get_post(pid)
    if not post or post.get("status") != "scheduled":
        raise web.HTTPConflict(text="Пост не найден или уже обработан")
    if post.get("owner_user_id") != actor:
        raise web.HTTPForbidden()
    if not await poster.is_channel_admin(bot_instance(), post.get("chat_id"), actor):
        raise web.HTTPForbidden(text="Нет прав администратора в канале")
    ok = await poster.deliver_post(bot_instance(), post)
    await flush_documents("poster")
    if not ok:
        raise web.HTTPBadGateway(text="Не удалось отправить пост")
    return "Пост отправлен в канал"


async def poster_channel_add(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    raw = field(data, "channel", 120)
    bot = bot_instance()
    if not bot:
        raise web.HTTPServiceUnavailable()
    chat_ref = int(raw) if re.fullmatch(r"-?\d+", raw) else raw if raw.startswith("@") else "@" + raw
    try:
        chat = await bot.get_chat(chat_ref)
        if chat.type not in ("channel", "supergroup", "group"):
            raise web.HTTPBadRequest(text="Укажите канал или группу")
    except web.HTTPException:
        raise
    except Exception:
        raise web.HTTPBadRequest(text="Бот не найден в этом канале. Добавьте бота в администраторы канала") from None
    user_ok = await poster.is_channel_admin(bot, chat.id, actor)
    bot_ok = await poster.is_channel_admin(bot, chat.id, bot.id)
    if not user_ok or not bot_ok:
        raise web.HTTPForbidden(text="Вы и бот должны быть администраторами канала")
    entry = poster.upsert_channel(chat.id, chat.title or str(chat.id), chat.username or "", actor)
    await flush_documents("poster")
    return f"Канал «{entry['title']}» подключён"


async def poster_channel_remove(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    try:
        chat_id = int(field(data, "channel", 32))
    except ValueError:
        raise web.HTTPBadRequest() from None
    ch = poster.get_channel(chat_id)
    if not ch:
        raise web.HTTPNotFound(text="Канал не найден")
    if not poster.remove_channel(chat_id, actor):
        raise web.HTTPForbidden()
    await flush_documents("poster")
    return "Канал отключён"


async def cancel(actor, data):
    from bot.services import poster
    from core.storage import flush_documents

    pid = field(data, "id")
    post = poster.get_post(pid)
    check(post, data)
    if not poster.cancel_post(pid, actor):
        raise web.HTTPConflict()
    await flush_documents("poster")
    return "Публикация отменена"


async def broadcast(actor, data, tasks):
    kind = field(data, "kind")
    raw_text = str(data.get("text") or "").strip()
    if not raw_text or len(raw_text) > 4096:
        raise web.HTTPBadRequest(text="Проверьте текст рассылки")
    text = _sanitize_tg_html(raw_text)
    if not text or kind not in ("all", "moderation") or data.get("confirm") != kind:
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
    "appeal_decision": appeal_decision,
    "vote": vote,
    "ban": ban,
    "user_delete": delete_user_data,
    "category": category,
    "catalog_edit": catalog_edit,
    "schedule": schedule,
    "poster_edit": poster_edit,
    "poster_delete_sent": poster_delete_sent,
    "poster_send_now": poster_send_now,
    "poster_channel_add": poster_channel_add,
    "poster_channel_remove": poster_channel_remove,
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
    elif action == "catalog_delete":
        message = await catalog_delete(actor, data, request.app[TASKS])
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
    m_summary = metrics.summary(7)
    for tp in m_summary.get("top_plugins") or []:
        if isinstance(tp, dict) and tp.get("slug") and not tp.get("cover"):
            tp["cover"] = catalog_api.cover_for(str(tp["slug"]))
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
        "metrics": m_summary,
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
    audit_blocked = {}
    try:
        with closing(db("audit")) as conn:
            for (raw_ev,) in conn.execute(
                "SELECT payload FROM events ORDER BY id DESC LIMIT 3000"
            ):
                try:
                    ev = json.loads(raw_ev)
                except (ValueError, TypeError):
                    continue
                if ev.get("event") not in ("admin.blocklist.add", "moderation.plugin_blocked"):
                    continue
                det = ev.get("details") or {}
                cand = str(det.get("slug") or det.get("plugin_id") or "").strip().lower()
                if cand in wanted and cand not in audit_blocked:
                    ts = ev.get("created_at") or ev.get("timestamp") or ""
                    if ts:
                        audit_blocked[cand] = {
                            "blocked_at": ts,
                            "blocked_by": ev.get("actor_id"),
                        }
    except Exception:
        pass
    out = []
    for slug in sorted(slugs):
        saved = meta_map.get(slug) if isinstance(meta_map.get(slug), dict) else {}
        cat = catalog_info.get(slug) or {}
        req = req_info.get(slug) or {}
        aud = audit_blocked.get(slug) or {}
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
                "blocked_at": saved.get("blocked_at") or aud.get("blocked_at") or "",
                "blocked_by": saved.get("blocked_by") or aud.get("blocked_by"),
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
        if not slug or mode not in ("add", "edit", "remove"):
            raise web.HTTPBadRequest()
        if mode == "add":
            if slug not in items:
                items.append(slug)
            entry = dict(meta_map.get(slug) or {})
            if not entry.get("blocked_at"):
                entry["blocked_at"] = datetime.now(timezone.utc).isoformat()
                entry["blocked_by"] = actor
            if data.get("description") is not None and str(data.get("description")).strip():
                entry["description"] = field(data, "description", 300)
            if data.get("reason") is not None and str(data.get("reason")).strip():
                entry["reason"] = field(data, "reason", 300)
            cover = catalog_api.cover_for(slug)
            if cover:
                entry["cover"] = cover
            meta_map[slug] = entry
        elif mode == "edit":
            if slug not in items:
                raise web.HTTPNotFound(text="Запись не найдена")
            entry = dict(meta_map.get(slug) or {})
            desc_raw = str(data.get("description") or "").strip()[:300]
            reason_raw = str(data.get("reason") or "").strip()[:300]
            entry["description"] = desc_raw
            entry["reason"] = reason_raw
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


_req_cover_miss: dict[str, float] = {}
_avatar_miss: dict[str, float] = {}


async def user_avatar(request):
    require_admin(request, allow_moderator=False)
    uid = request.match_info["uid"]
    if not uid.isdecimal() or int(uid) <= 0:
        raise web.HTTPBadRequest()
    now = time.monotonic()
    miss_at = _avatar_miss.get(uid)
    if miss_at and now - miss_at < 600:
        raise web.HTTPNotFound()
    dest = common.DATA / "avatars"
    dest.mkdir(parents=True, exist_ok=True)
    cached = dest / f"u_{uid}.jpg"
    if cached.is_file() and time.time() - cached.stat().st_mtime < 86400:
        return web.FileResponse(
            cached, headers={"Cache-Control": "private, max-age=3600"}
        )
    bot = bot_instance()
    if not bot:
        raise web.HTTPNotFound()
    try:
        photos = await bot.get_user_profile_photos(int(uid), limit=1)
        if not photos.photos or not photos.photos[0]:
            _avatar_miss[uid] = now
            raise web.HTTPNotFound()
        sizes = photos.photos[0]
        chosen = next((s for s in sizes if (s.width or 0) <= 320), sizes[0])
        buf = await bot.download(chosen)
        raw = buf.getvalue() if hasattr(buf, "getvalue") else buf.read()
        if not raw or len(raw) > 2 * 1024 * 1024:
            _avatar_miss[uid] = now
            raise web.HTTPNotFound()
        cached.write_bytes(raw)
        _avatar_miss.pop(uid, None)
    except web.HTTPException:
        raise
    except Exception:
        _avatar_miss[uid] = now
        raise web.HTTPNotFound() from None
    return web.FileResponse(
        cached, headers={"Cache-Control": "private, max-age=3600"}
    )


async def req_cover(request):
    require_admin(request, allow_moderator=True)
    req_id = request.match_info["req_id"]
    now = time.monotonic()
    miss_at = _req_cover_miss.get(req_id)
    if miss_at and now - miss_at < 300:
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
        _req_cover_miss[req_id] = now
        raise web.HTTPNotFound()
    entry = json.loads(row[0])
    payload = entry.get("payload") or {}
    plugin = payload.get("plugin") or {}

    import covers
    from plugin_metadata import document_metadata, icon_ref

    ref = icon_ref(plugin.get("icon"))
    if not ref:
        file_path = plugin.get("file_path") or ""
        file_id = plugin.get("file_id")
        ext = "." + str(plugin.get("file_extension") or plugin.get("ext") or "plugin").lstrip(".").lower()
        if ext not in (".plugin", ".elyx", ".eaf"):
            fname = str(plugin.get("file_name") or "")
            ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ".plugin"
        raw_plugin = None
        if ext in (".plugin", ".elyx", ".eaf"):
            candidates = [file_path]
            if file_path.startswith("/app/data"):
                candidates.append(file_path.replace("/app/data", str(common.DATA), 1))
            for cand in candidates:
                if cand and os.path.isfile(cand):
                    try:
                        with open(cand, "rb") as fh:
                            raw_plugin = fh.read(25 * 1024 * 1024)
                        break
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
            if raw_plugin:
                ref = icon_ref(document_metadata(raw_plugin, ext).get("__icon__"))
    if not ref:
        _req_cover_miss[req_id] = now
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
            _req_cover_miss[req_id] = now
            raise web.HTTPNotFound()
        sbuf = await bot.download(sfile)
        raw_img = sbuf.getvalue() if hasattr(sbuf, "getvalue") else sbuf.read()
        covers.save_image(raw_img, digest, dest)
        src = dest / f"{digest}.webp"
        if src.is_file():
            src.replace(cached)
        _req_cover_miss.pop(req_id, None)
    except web.HTTPException:
        raise
    except Exception:
        _req_cover_miss[req_id] = now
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


_stats_fails = {}


async def admin_stats(request):
    import time as _time

    peer = request.headers.get("X-Real-IP") or request.remote or ""
    now = _time.time()
    rec = _stats_fails.get(peer)
    if rec and rec[0] > now and rec[1] >= 10:
        raise web.HTTPTooManyRequests(text="Too many invalid API key attempts")
    provided = _extract_bearer(request)
    owner = await asyncio.to_thread(_match_api_key, provided, peer, True)
    authed = owner is not None
    if not authed:
        try:
            require_admin(request, allow_moderator=True)
            authed = True
        except web.HTTPException:
            pass
    if not authed:
        if peer:
            prev_exp, prev_cnt = rec if (rec and rec[0] > now) else (now + 300, 0)
            _stats_fails[peer] = (prev_exp if prev_cnt else now + 300, prev_cnt + 1)
            if len(_stats_fails) > 512:
                for k in list(_stats_fails):
                    if _stats_fails[k][0] <= now:
                        del _stats_fails[k]
        raise web.HTTPUnauthorized(text="Invalid or missing admin API key")
    if peer in _stats_fails:
        _stats_fails.pop(peer, None)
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
    app.router.add_get("/api/admin/user-avatar/{uid}", user_avatar)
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
        "/api/admin/{action:decision|appeal_decision|vote|category|catalog_edit|catalog_delete|ban|user_delete|schedule|poster_edit|poster_delete_sent|poster_send_now|poster_channel_add|poster_channel_remove|cancel|broadcast}",
        write,
    )
