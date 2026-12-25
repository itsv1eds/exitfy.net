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
)


async def groups(request):
    uid = require_user(request)
    live()
    from bot.routers import catalog_flow as catalog
    from bot.routers import joinly_flow as join
    from bot.services.audit import add_audit_event
    from core.storage import flush_documents, load_joinly, save_joinly

    from admin import revision

    bot = bot_instance()
    if request.method == "GET":
        return web.json_response(
            {"ids": catalog._user_joinly_chat_ids(load_joinly(), uid)}
        )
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
    changes = body.get("settings")
    if changes is not None:
        if (
            not isinstance(changes, dict)
            or set(changes) != set(FIELDS)
            or any(type(changes[k]) is not bool for k in FLAGS)
        ):
            raise web.HTTPBadRequest()
        if (
            changes["WelcomeMode"] not in ("personal", "public")
            or type(changes["PostLockSeconds"]) is not int
            or not 0 <= changes["PostLockSeconds"] <= 86400
        ):
            raise web.HTTPBadRequest()
        if any(
            not isinstance(changes[k], str) or not 1 <= len(changes[k]) <= 3500
            for k in ("WelcomeText", "PostRulesText")
        ):
            raise web.HTTPBadRequest()
        if (
            not join._is_valid_welcome_template(changes["WelcomeText"])
            or not isinstance(changes["JoinReactionEmoji"], str)
            or len(changes["JoinReactionEmoji"]) > 12
        ):
            raise web.HTTPBadRequest(text="Проверьте текст приветствия и реакцию")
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
    return web.json_response(
        {
            "id": chat_id,
            "title": group.title,
            "rev": revision(row),
            "settings": {k: row.get(k, join._DEFAULTS[k]) for k in FIELDS},
        }
    )


def setup(app):
    app.router.add_get("/api/groups", groups)
    app.router.add_post("/api/groups", groups)
