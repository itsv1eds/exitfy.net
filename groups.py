import asyncio

from aiohttp import web

from common import bot_instance, live, require_user

FLAGS = (
    "DeleteServiceMessages",
    "WelcomeEnabled",
    "Enabled",
    "BanMembers",
    "PostGuardEnabled",
    "PostRulesEnabled",
)
FIELDS = (
    *FLAGS,
    "WelcomeMode",
    "WelcomeText",
    "JoinReactionEmoji",
    "PostLockSeconds",
    "PostRulesText",
    "PostLockPermissions",
)


async def groups(request):
    uid = require_user(request)
    live()
    from bot.routers import catalog_flow as catalog
    from bot.routers import joinly_flow as join
    from bot.services.audit import add_audit_event
    from bot.texts import t
    from core.storage import flush_documents, load_joinly, save_joinly

    from admin import revision

    bot = bot_instance()
    if request.method == "GET":
        db_all = load_joinly()
        ids = catalog._user_joinly_chat_ids(db_all, uid)
        resolved = []

        async def _meta(cid):
            row = db_all.get(str(cid)) or {}
            title = str(cid)
            try:
                ch = await asyncio.wait_for(bot.get_chat(cid), timeout=2.0)
                if getattr(ch, "title", None):
                    title = ch.title
            except Exception:
                pass
            return {
                "id": cid,
                "title": title,
                "enabled": bool(row.get("Enabled")),
                "welcome": bool(row.get("WelcomeEnabled")),
                "post_guard": bool(row.get("PostGuardEnabled")),
            }

        if ids:
            resolved = await asyncio.gather(*(_meta(cid) for cid in ids[:30]))
        return web.json_response({"ids": ids, "groups": resolved})

    body = await request.json()
    chat_id = int(body["id"])
    if chat_id >= 0:
        raise web.HTTPBadRequest()
    try:
        member = await bot.get_chat_member(chat_id, uid)
        if member.status not in {"creator", "administrator"}:
            raise web.HTTPForbidden()
        group = await bot.get_chat(chat_id)
        if group.type not in {"group", "supergroup"}:
            raise web.HTTPForbidden()
    except Exception:
        raise web.HTTPForbidden(
            text="Не удалось подтвердить права администратора группы"
        ) from None

    action = str(body.get("action") or "").strip()
    if action == "test_welcome":
        sent = await join._send_welcome(bot, group, member.user, "ru", personal=True)
        if sent is None:
            raw_vars = join._build_welcome_vars(group, member.user)
            row = load_joinly().get(str(chat_id), {})
            template = str(row.get("WelcomeText") or join._DEFAULTS["WelcomeText"])
            if not join._is_valid_welcome_template(template):
                template = join._DEFAULTS["WelcomeText"]
            templ, _ = join._extract_flags(template)
            rendered, kb = join._parse_buttonurl_md(
                templ.format(**join._escape_vars_for_md(raw_vars))
            )
            try:
                await bot.send_message(
                    uid, rendered, parse_mode="MarkdownV2", reply_markup=kb
                )
            except Exception as exc:
                raise web.HTTPConflict(
                    text=f"Не удалось отправить тест в ЛС (откройте диалог с ботом): {exc}"
                ) from None
            return web.json_response({"ok": True, "message": "Тестовое приветствие отправлено вам в ЛС"})
        return web.json_response({"ok": True, "message": "Личное приветствие отправлено в группу"})

    if action == "unlock_now":
        try:
            await join._unlock_chat_now(bot, chat_id)
            add_audit_event("web.joinly_unlock", actor_id=uid, details={"chat_id": chat_id})
        except Exception as exc:
            raise web.HTTPBadGateway(text=f"Не удалось разблокировать чат: {exc}") from None

    if action == "reset":
        db = load_joinly()
        db[str(chat_id)] = {
            k: list(join._DEFAULTS[k])
            if isinstance(join._DEFAULTS[k], list)
            else join._DEFAULTS[k]
            for k in FIELDS
        }
        db[str(chat_id)]["ManualAdmins"] = [uid]
        save_joinly(db)
        await flush_documents("joinly")
        add_audit_event("web.joinly_reset", actor_id=uid, details={"chat_id": chat_id})

    changes = body.get("settings")
    if changes is not None:
        if (
            not isinstance(changes, dict)
            or any(k not in FIELDS for k in changes)
            or any(k not in changes for k in FLAGS)
            or any(type(changes[k]) is not bool for k in FLAGS)
        ):
            raise web.HTTPBadRequest()
        if (
            changes.get("WelcomeMode") not in ("personal", "public")
            or type(changes.get("PostLockSeconds")) is not int
            or not 0 <= changes["PostLockSeconds"] <= 86400
        ):
            raise web.HTTPBadRequest()
        if any(
            not isinstance(changes.get(k), str) or not 1 <= len(changes[k]) <= 3500
            for k in ("WelcomeText", "PostRulesText")
        ):
            raise web.HTTPBadRequest()
        if (
            not join._is_valid_welcome_template(changes["WelcomeText"])
            or not isinstance(changes.get("JoinReactionEmoji", ""), str)
            or len(changes.get("JoinReactionEmoji", "")) > 12
        ):
            raise web.HTTPBadRequest(text="Проверьте текст приветствия и реакцию")
        allowed_perms = set(join._POST_LOCK_PERMISSION_FIELDS)
        perms = changes.get("PostLockPermissions")
        if perms is not None:
            if not isinstance(perms, list):
                raise web.HTTPBadRequest(text="Проверьте список разрешений")
            clean_perms = [str(p) for p in perms if str(p) in allowed_perms]
            if not clean_perms:
                raise web.HTTPBadRequest(text="Выберите хотя бы одно разрешение для ограничения")
            changes["PostLockPermissions"] = clean_perms
        if changes["WelcomeMode"] == "personal" and await join._personal_welcome_error(
            bot, chat_id, refresh=True
        ):
            raise web.HTTPConflict(text="Боту недоступны личные приветствия")
        if changes["Enabled"]:
            for user in (member, await bot.get_chat_member(chat_id, bot.id)):
                if user.status != "creator" and not getattr(
                    user, "can_restrict_members", False
                ):
                    raise web.HTTPForbidden(
                        text="Нужны права на ограничение участников у вас и бота"
                    )
        require_user(request)
        db = load_joinly()
        row = db.setdefault(str(chat_id), {})
        if revision(row) != body.get("rev"):
            raise web.HTTPConflict(text="Настройки изменились, откройте группу заново")
        row.update(changes)
        manual = row.setdefault("ManualAdmins", [])
        if uid not in manual:
            manual.append(uid)
        save_joinly(db)
        await flush_documents("joinly")
        add_audit_event("web.joinly", actor_id=uid, details={"chat_id": chat_id})

    row = load_joinly().get(str(chat_id), {})
    perms_list = [
        {"key": f, "label": join._post_lock_permission_label(f, "ru")}
        for f in join._CHAT_PERMISSION_FIELDS
        if f in join._POST_LOCK_PERMISSION_FIELDS
    ]
    return web.json_response(
        {
            "id": chat_id,
            "title": group.title,
            "rev": revision(row),
            "locked_until": int(row.get("PostLockUntil") or 0),
            "available_permissions": perms_list,
            "preset_welcome": t("join_welcome_community_template", "ru"),
            "settings": {
                k: list(row.get(k, join._DEFAULTS[k]))
                if isinstance(join._DEFAULTS[k], list)
                else row.get(k, join._DEFAULTS[k])
                for k in FIELDS
            },
        }
    )


def setup(app):
    app.router.add_get("/api/groups", groups)
    app.router.add_post("/api/groups", groups)
