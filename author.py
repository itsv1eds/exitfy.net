import asyncio
import html
import json
import logging
import math
import re
import tempfile
import time
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web
from common import USERNAME, bot_instance, db, live, require_user
from bot.constants import RULE_READ_SECONDS
from bot.limits import BOT_UPLOAD_BYTES
from bot.services.rules_store import default_rules, rule_text
from bot.texts import t
from core.categories import CATEGORY_KEYS, categories_for, normalize_categories
from core.plugin_formats import plugin_extension, plugin_file_limit


GATES = web.AppKey("author_gates", dict)
LOCK = web.AppKey("author_lock", asyncio.Lock)
FIELDS = ("description_ru", "description_en", "usage_ru", "usage_en")


def plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))


def user_info(uid):
    with closing(db("storage")) as conn:
        row = conn.execute(
            "SELECT payload FROM users_items WHERE user_id=?", (str(uid),)
        ).fetchone()
        return json.loads(row[0]) if row else {}


def rules():
    with closing(db("storage")) as conn:
        row = conn.execute(
            "SELECT value FROM documents WHERE key='rules_catalog'"
        ).fetchone()
    items = json.loads(row[0]) if row else default_rules()
    return [
        dict(
            id=str(r.get("id") or i),
            title=plain(rule_text(r, "btn", "ru")),
            body=plain(rule_text(r, "body", "ru")),
        )
        for i, r in enumerate(items)
    ]


def _live_user(uid):
    try:
        from core.user_store import get_user

        u = get_user(uid)
        if isinstance(u, dict) and u:
            return u
    except Exception:
        pass
    return user_info(uid)


def own_plugins(uid, username):
    import catalog_api
    import metrics
    from core.catalog import find_user_plugins

    handle = username or (user_info(uid).get("username") or "")
    entries = list(find_user_plugins(uid, handle))
    stats_map = metrics.stats_for_slugs(
        [entry.get("slug", "") for entry in entries]
    )
    for entry in entries:
        loc = entry.get("ru") or entry.get("en") or {}
        fields = {
            k: plain((entry.get(k[-2:]) or {}).get(k[:-3])) for k in FIELDS
        }
        link = ((entry.get("channel_message") or {}).get("link")) or ""
        slug = entry["slug"]
        yield dict(
            slug=slug,
            name=loc.get("name") or slug,
            version=loc.get("version"),
            cover=catalog_api.cover_for(slug, link),
            categories=categories_for(entry),
            stats=stats_map.get(
                slug.lower(), {"opens": 0, "tg_clicks": 0, "shares": 0}
            ),
            **fields,
        )


def can_appeal(entry, uid):
    payload = entry.get("payload") or {}
    return (
        payload.get("user_id") == uid
        and entry.get("status") == "rejected"
        and not payload.get("is_appeal")
        and not entry.get("history_only")
    )


def own_requests(uid):
    import catalog_api

    with closing(db("storage")) as conn:
        rows = conn.execute(
            "SELECT payload FROM requests_items WHERE payload_user_id=? ORDER BY updated_at DESC",
            (uid,),
        )
        for row in rows:
            entry = json.loads(row[0])
            payload = entry.get("payload") or {}
            if payload.get("user_id") != uid or entry.get("history_only"):
                continue
            plugin = payload.get("plugin") or {}
            status = entry.get("status")
            reason = ""
            if status in ("rejected", "rework"):
                reason = next(
                    (
                        plain(h.get("comment"))
                        for h in reversed(entry.get("history") or [])
                        if h.get("status") == status
                    ),
                    "",
                )
            editable = (
                status in ("pending", "rework", "error", "approved", "scheduled")
                and entry.get("type") in ("new", "update")
                and bool(plugin)
            )
            extra = (
                {k: plain(payload.get(k)) for k in (*FIELDS, "changelog")}
                if editable
                else {}
            )
            slug = (
                payload.get("update_slug")
                or payload.get("delete_slug")
                or plugin.get("slug")
                or entry["id"]
            )
            yield dict(
                editable=editable,
                categories=categories_for(payload),
                **extra,
                id=entry["id"],
                name=plugin.get("name") or entry["id"],
                version=plugin.get("version"),
                cover=catalog_api.cover_for(slug),
                type=entry.get("type"),
                status=status,
                updated=entry.get("updated_at"),
                reason=reason,
                appeal=can_appeal(entry, uid),
            )


async def overview(request):
    uid = require_user(request)
    items = rules()
    u = _live_user(uid)
    return web.json_response(
        dict(
            requests=list(own_requests(uid)),
            plugins=list(own_plugins(uid, request.get(USERNAME))),
            rules=items,
            accepted=bool(u.get("rules_read_at") or not items),
            categories={k: t(f"category_{k}_label_btn") for k in CATEGORY_KEYS},
        )
    )


async def gate(request):
    uid = require_user(request)
    items = rules()
    u = _live_user(uid)
    if not items or u.get("rules_read_at"):
        return web.json_response({"accepted": True})
    rule_ids = [r["id"] for r in items]
    read_ids = [
        str(x) for x in (u.get("rules_read_ids") or []) if str(x) in rule_ids
    ]
    next_unread = next(
        (i for i, rid in enumerate(rule_ids) if rid not in read_ids), len(items)
    )
    if next_unread >= len(items):
        try:
            from core.user_store import flush_user_store, update_user

            update_user(
                uid,
                rules_read_at=datetime.now(timezone.utc).isoformat(),
                rules_read_ids=rule_ids,
            )
            await flush_user_store()
        except Exception:
            pass
        return web.json_response({"accepted": True})

    gates = request.app[GATES]
    now = time.monotonic()
    key = json.dumps(items, ensure_ascii=False)
    saved, index, start = gates.get(uid, (None, next_unread, now))
    if saved != key or now - start > 7200 or index < next_unread:
        index, start = next_unread, now
    if request.match_info["action"] == "next":
        live()
        body = await request.json()
        if (
            not isinstance(body, dict)
            or body.get("index") != index
            or gates.get(uid) != (key, index, start)
        ):
            raise web.HTTPConflict(text="Откройте текущий раздел правил заново.")
        if now - start < RULE_READ_SECONDS:
            raise web.HTTPConflict(text="Дождитесь окончания таймера.")
        from core.user_store import flush_user_store, update_user

        cur_id = rule_ids[index]
        if cur_id not in read_ids:
            read_ids.append(cur_id)
        next_idx = next(
            (i for i, rid in enumerate(rule_ids) if rid not in read_ids),
            len(items),
        )
        if next_idx >= len(items):
            update_user(
                uid,
                rules_read_at=datetime.now(timezone.utc).isoformat(),
                rules_read_ids=read_ids,
            )
            gates.pop(uid, None)
            await flush_user_store()
            return web.json_response({"accepted": True})
        update_user(uid, rules_read_ids=read_ids)
        await flush_user_store()
        index, start = next_idx, now
    gates[uid] = key, index, start
    return web.json_response(
        dict(
            index=index,
            total=len(items),
            rule=items[index],
            wait=max(0, math.ceil(RULE_READ_SECONDS - (now - start))),
        )
    )


def check(value, error):
    if not value:
        raise web.HTTPBadRequest(text=error)


async def read_upload(request, directory):
    check(request.content_type == "multipart/form-data", "Нужна форма с файлами.")
    reader = await request.multipart()
    fields, files = {}, {}
    async for part in reader:
        key = getattr(part, "name", None)
        check(
            key
            in (
                *FIELDS,
                "id",
                "updated",
                "categories",
                "slug",
                "comment",
                "changelog",
                "plugin",
                "example",
            )
            and key not in fields
            and key not in files,
            "Неверные поля формы.",
        )
        path = None
        limit = 8192
        if key == "plugin":
            ext = plugin_extension(part.filename or "")
            check(
                ext,
                "Поддерживаются .plugin, .elyx, .eaf и архивы .elyx.zip или .eaf.zip.",
            )
            path = directory / ("upload." + ext)
            limit = plugin_file_limit(path)
        elif key == "example":
            ext = Path(part.filename or "").suffix.lower()
            check(
                ext in (".jpg", ".jpeg", ".png", ".mp4"), "Прикрепите JPG, PNG или MP4."
            )
            path = directory / ("example" + ext)
            limit = BOT_UPLOAD_BYTES if ext == ".mp4" else 10 * 1024**2
        buf = bytearray()
        size = 0
        with path.open("wb") if path else nullcontext() as stream:
            while chunk := await part.read_chunk(65536):
                size += len(chunk)
                check(size <= limit, "Превышен размер файла или текста.")
                if path:
                    stream.write(chunk)
                else:
                    buf.extend(chunk)
        if path:
            check(size, "Файл пуст.")
            files[key] = path
        else:
            fields[key] = buf.decode("utf-8").strip()
    check(len(files) == 2, "Приложите плагин и пример работы.")
    return fields, files


def field(values, key, minimum=1):
    raw = values.get(key, "")
    check(
        isinstance(raw, str) and minimum <= len(raw.strip()) <= 2000,
        f"Длина текста от {minimum} до 2000 символов.",
    )
    return html.escape(raw.strip(), quote=False)


async def example_media(bot, uid, path):
    from aiogram.exceptions import TelegramAPIError
    from aiogram.types import FSInputFile

    try:
        if path.suffix == ".mp4":
            message = await bot.send_video(uid, FSInputFile(path))
            return {"type": "video", "file_id": message.video.file_id}
        message = await bot.send_photo(uid, FSInputFile(path))
        return {"type": "photo", "file_id": message.photo[-1].file_id}
    except TelegramAPIError:
        raise web.HTTPBadRequest(
            text="Не удалось загрузить пример. Запустите бота и проверьте формат файла."
        )


def target_plugin(uid, username, slug):
    from core.catalog import find_user_plugins
    from core.request_store import get_user_requests

    handle = username or (user_info(uid).get("username") or "")
    old = next(
        (p for p in find_user_plugins(uid, handle) if p.get("slug") == slug), None
    )
    with closing(db("catalog")) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM plugins_items WHERE slug=? AND status='published'",
            (slug,),
        ).fetchone()[0]
    if count > 1:
        raise web.HTTPConflict(
            text="Найдено несколько публикаций с этим именем. Уточните публикацию у модератора."
        )
    if not old:
        raise web.HTTPNotFound(text="Плагин не найден среди ваших публикаций.")
    for item in get_user_requests(uid):
        data = item.get("payload") or {}
        if item.get("status") in ("pending", "rework", "approved", "scheduled") and (
            data.get("update_slug") == slug or data.get("delete_slug") == slug
        ):
            raise web.HTTPConflict(text="Заявка на изменение этого плагина уже есть.")
    return old


def replacement(uid, values, plugin):
    from bot.routers.user_flow import _editable_own_request
    from bot.services.approval import request_update_limit_message
    from bot.services.validation import validate_request_replacement

    item = _editable_own_request(values.get("id"), uid)
    if not item or (item.get("updated_at") or "") != values.get("updated"):
        raise web.HTTPConflict(text="Заявка изменилась. Откройте её заново.")
    limit = request_update_limit_message(item, "ru")
    if limit:
        raise web.HTTPConflict(text=plain(limit))
    check(
        validate_request_replacement(item, plugin)[0], "Проверьте ID и версию плагина."
    )
    return item


def replace_entry(uid, values, payload):
    from bot.services.approval import record_user_request_update
    from bot.services.audit import add_audit_event
    from bot.services.moderation import reset_vote_round_fields
    from core import request_store as store

    item = replacement(uid, values, payload["plugin"])
    rid = item["id"]
    if not store.acquire_request_lock(rid):
        raise web.HTTPConflict()
    try:
        rework = item["status"] == "rework"
        note = field(values, "comment")
        payload.update(reset_vote_round_fields(item["payload"], after_rework=rework))
        if not rework:
            payload.update(record_user_request_update(item["payload"]))
        payload.update(
            dict.fromkeys(
                (
                    "scheduled_at",
                    "publish_retry_at",
                    "approved_at",
                    "approved_by",
                    "approved_by_id",
                    "approval_notified_for",
                    "approval_notification_progress",
                    "approval_notification_retry_at",
                    "last_publish_error",
                    "last_publish_error_at",
                    "moderation_file_id",
                    "moderation_file_name",
                )
            )
        )
        payload.update(last_update_note=note, update_notification_pending=True)
        payload.pop("submission_type", None)
        store.update_request_status(
            rid,
            "pending",
            comment=note,
            actor=str(uid),
            actor_id=uid,
            payload_fields=payload,
        )
        add_audit_event(
            "moderation.request_updated",
            actor_id=uid,
            request_id=rid,
            details={"comment": note},
        )
        return store.get_request_by_id(rid)
    finally:
        store.release_request_lock(rid)


async def plugin_request(request, uid, username, kind, bot):
    from bot.helpers import get_uploads_subdir
    from bot.services.submission import (
        PluginData,
        _unique_upload_name,
        build_submission_payload,
        prepare_submission_categories,
    )
    from bot.services.validation import (
        check_duplicate_pending,
        validate_new_submission,
        validate_update_submission,
    )
    from core.plugin_parser import PluginParseError, parse_plugin_file
    from core.request_store import add_request

    uploads = get_uploads_subdir("plugins")
    with tempfile.TemporaryDirectory(dir=uploads) as temp:
        try:
            values, files = await read_upload(request, Path(temp))
            categories = normalize_categories(
                json.loads(values.get("categories", "[]")), strict=True
            )
            check(categories, "Выберите до трёх категорий.")
            source = files["plugin"]
            meta = await asyncio.to_thread(parse_plugin_file, source)
        except (ValueError, PluginParseError, UnicodeError):
            raise web.HTTPBadRequest(
                text="Проверьте категории, формат и метаданные плагина."
            )
        ext = plugin_extension(source)
        allowed = (
            "sdk_version",
            "elyx_version",
            "requirements",
            "requires",
            "localized",
            "compiled",
            "main",
            "metainfo",
            "icon",
            "link",
        )
        plugin = PluginData(
            meta.id,
            meta.name,
            meta.description,
            meta.author,
            meta.version,
            meta.min_version,
            meta.has_ui_settings,
            str(source),
            file_extension=ext,
            app_version=meta.app_version,
            metadata={k: meta.optional[k] for k in allowed if k in meta.optional},
        )
        payload = build_submission_payload(
            uid, username, plugin, *(field(values, k) for k in FIELDS), categories
        )
        check(
            meta.version and meta.min_version,
            "Укажите версию и минимальную версию клиента в плагине.",
        )
        if values.get("comment"):
            payload["admin_comment"] = field(values, "comment")
        slug = values.get("slug")
        if kind == "edit":
            item = replacement(uid, values, payload["plugin"])
            field(values, "comment")
            if item.get("type") == "update":
                payload["changelog"] = field(values, "changelog")
            valid, error = True, None
        elif kind == "update":
            old = target_plugin(uid, username, slug)
            payload.update(
                old_plugin=old,
                update_slug=slug,
                submission_type=kind,
                changelog=field(values, "changelog"),
            )
            valid, error = validate_update_submission(payload["plugin"], old)
        else:
            valid, error = validate_new_submission(payload["plugin"])
        check(
            valid,
            {
                "version_same": "Версия уже опубликована.",
                "version_lower": "Нужна более новая версия.",
                "pending_file_id_mismatch": "ID плагина не совпадает с опубликованным.",
                "min_version_too_low": "Минимальная версия клиента слишком низкая.",
                "plugin_blocked": "Этот плагин заблокирован.",
            }.get(error, "Проверьте название и ID. Возможно, плагин уже опубликован."),
        )

        def duplicate_check():
            if (
                kind != "edit"
                and check_duplicate_pending(meta.id, meta.name, exclude_user_id=uid)[0]
            ):
                raise web.HTTPConflict(text="Этот плагин уже ожидает рассмотрения.")

        duplicate_check()
        try:
            await prepare_submission_categories(payload, bot=bot)
        except (ValueError, PluginParseError):
            raise web.HTTPBadRequest(text="Не удалось записать категории в плагин.")
        payload["comment_media"] = [await example_media(bot, uid, files["example"])]
        async with request.app[LOCK]:
            require_user(request)
            duplicate_check()
            if kind == "update":
                target_plugin(uid, username, slug)
            dest = uploads / _unique_upload_name(meta.id, ext)
            source.replace(dest)
            payload["plugin"]["file_path"] = str(dest)
            if kind == "edit":
                try:
                    return replace_entry(uid, values, payload)
                except web.HTTPException:
                    dest.unlink(missing_ok=True)
                    raise
            return add_request(payload, request_type=kind)


def simple_request(uid, username, kind, values):
    from bot.services.audit import add_audit_event
    from core.request_store import add_request, get_request_by_id, update_request_status

    check(isinstance(values, dict), "Неверный формат.")
    if kind == "delete":
        slug = values.get("slug")
        old = target_plugin(uid, username, slug)
        loc = old.get("ru") or old.get("en") or {}
        plugin = dict(
            id=slug,
            name=loc.get("name") or slug,
            version=loc.get("version"),
            min_version=loc.get("min_version"),
        )
        return add_request(
            dict(
                user_id=uid,
                username=username,
                plugin=plugin,
                delete_slug=slug,
                submission_type="delete",
                admin_comment=field(values, "comment"),
            ),
            request_type="delete",
        )
    rid = values.get("id")
    check(isinstance(rid, str) and rid, "Укажите заявку.")
    entry = get_request_by_id(rid)
    if not entry or not can_appeal(entry, uid):
        raise web.HTTPNotFound(text="Апелляция недоступна.")
    update_request_status(
        rid,
        "pending",
        comment="Апелляция автора",
        payload_fields=dict(
            is_appeal=True,
            appeal_comment=field(values, "comment", 40),
            moderation_votes={},
        ),
    )
    add_audit_event(
        "moderation.appeal_submitted", actor_id=uid, actor=username, request_id=rid
    )
    return get_request_by_id(rid)


async def submit(request):
    uid = require_user(request)
    live()
    kind = request.match_info["kind"]
    if kind == "new" and not _live_user(uid).get("rules_read_at") and rules():
        raise web.HTTPForbidden(text="Сначала прочитайте правила.")
    from bot.routers.user_flow import notify_admins_request
    from core.storage import flush_documents

    bot = bot_instance()
    username = request.get(USERNAME) or ""
    if kind in ("new", "update", "edit"):
        entry = await plugin_request(request, uid, username, kind, bot)
    else:
        values = await request.json()
        async with request.app[LOCK]:
            entry = simple_request(uid, username, kind, values)
    await flush_documents("requests")
    try:
        if kind == "edit":
            from bot.routers.user_flow import _notify_admins_request_updated

            await _notify_admins_request_updated(bot, entry)
        else:
            await notify_admins_request(bot, entry)
    except Exception:
        logging.warning("Author request notification failed for %s", entry["id"])
    return web.json_response({"id": entry["id"], "status": entry["status"]})


def setup(app):
    app[GATES] = {}
    app[LOCK] = asyncio.Lock()
    app.router.add_get("/api/author", overview)
    app.router.add_post("/api/author/rules/{action:open|next}", gate)
    app.router.add_post("/api/author/{kind:new|update|edit|delete|appeal}", submit)
