import html
from datetime import datetime, timezone
from types import SimpleNamespace

from aiohttp import web

from common import bot_instance


async def decide(actor, data):
    from bot.routers import admin_flow as flow
    from bot.services import approval
    from core import request_store as store
    from core.storage import flush_documents

    from admin import check, field

    rid = field(data, "id")
    action = field(data, "decision")
    if data.get("confirm") != action or action not in {
        "approve",
        "reject",
        "schedule",
        "publish",
        "rework",
    }:
        raise web.HTTPBadRequest()
    if not store.acquire_request_lock(rid):
        raise web.HTTPConflict()
    try:
        entry = store.get_request_by_id(rid)
        check(entry, data)
        payload = entry.get("payload") or {}
        if (
            entry.get("history_only")
            or not approval.is_plugin_request(entry)
            or str(payload.get("user_id")) == str(actor)
            or payload.get("update_notification_pending")
            or flow._is_appeal(entry)
            or entry["status"]
            not in {"pending", "approved", "scheduled", "error", "rework"}
        ):
            raise web.HTTPForbidden()
        bot = bot_instance()
        target = SimpleNamespace(from_user=SimpleNamespace(id=actor, username=None))
        label = flow._admin_actor_label(target)
        if action == "rework":
            from bot.services.audit import add_audit_event
            from bot.services.validation import submission_fingerprint

            note = html.escape(field(data, "reason", 1500))
            store.update_request_status(
                rid,
                "rework",
                comment=note,
                actor=label,
                actor_id=actor,
                payload_fields={"rework_fingerprint": submission_fingerprint(payload)},
            )
            add_audit_event(
                "moderation.rework",
                actor_id=actor,
                request_id=rid,
                details={"reason": note},
            )
            flow._schedule_decision_cleanup(
                bot, entry, "Заявка отправлена на доработку", label
            )
            await flush_documents("requests")
            flow.spawn_background(flow._notify_author_rework(bot, entry, note))
            return "Отправлено на доработку"
        if action == "reject":
            await flow._finalize_rejection(
                bot, target, entry, rid, html.escape(field(data, "reason", 1500)), False
            )
            await flush_documents("requests")
            return "Заявка отклонена"
        errors = flow._validate_request_before_publish(entry)
        if errors:
            store.update_request_payload(
                rid,
                {
                    "last_publish_error": "\n".join(errors),
                    "last_publish_error_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            await flush_documents("requests")
            raise web.HTTPConflict(
                text="В заявке есть ошибки. Откройте редактор в Telegram."
            )
        if action == "approve":
            result = approval.approve_request(rid, label, actor)
        else:
            if entry["status"] not in {"approved", "scheduled"}:
                raise web.HTTPConflict(text="Сначала одобрите заявку")
            earliest = flow._publish_not_before_dt_utc(entry)
            if action == "publish":
                if earliest and earliest > datetime.now(timezone.utc):
                    raise web.HTTPConflict(
                        text="Ещё действует ограничение по времени публикации"
                    )
                try:
                    await flow.publish_request(bot, entry, label, actor)
                except Exception as exc:
                    store.update_request_payload(
                        rid,
                        {
                            "last_publish_error": type(exc).__name__,
                            "last_publish_error_at": datetime.now(
                                timezone.utc
                            ).isoformat(),
                        },
                    )
                    await flush_documents("requests")
                    raise web.HTTPBadGateway(
                        text="Не удалось подтвердить публикацию. Проверьте канал перед повтором."
                    ) from None
                await flush_documents("requests")
                return "Опубликовано"
            moment = datetime.fromisoformat(field(data, "run_at"))
            if not moment.tzinfo or (earliest and moment < earliest):
                raise web.HTTPBadRequest(text="Проверьте время публикации")
            result = approval.schedule_request(rid, moment, label, actor)
        if not result:
            raise web.HTTPConflict()
        await flush_documents("requests")
    finally:
        store.release_request_lock(rid)
    await flow._approval_followups(bot, rid)
    return "Одобрено" if action == "approve" else "Публикация запланирована"
