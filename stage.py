"""Read-only public snapshot and Telegram Mini App identity. No bot token or bot DB."""

import json
import os
import re
import time

from aiohttp import web

import catalog_api
import common
import iconpacks
import og
import server
import staging_auth


def application(snapshot, bot_id, username):
    if not re.fullmatch(r"[a-zA-Z0-9_]{5,32}", username) or not 0 < bot_id < 2**52:
        raise ValueError("Invalid test bot identity")
    app = web.Application(middlewares=[server.protect], client_max_size=65536)
    app[server.TRUST_PROXY] = True
    counts = {kind: len(snapshot[kind]) for kind in catalog_api.TABLES}
    locales = snapshot.get("locales") or {}

    def read_snapshot(kind, lang):
        bucket = locales.get(lang) or locales.get("ru") or snapshot
        return [item.copy() for item in bucket[kind]], counts

    app[catalog_api.READER] = read_snapshot

    async def session(req):
        entry = common.sessions.get(req.cookies.get(server.COOKIE))
        uid = entry[1] if entry and entry[0] > time.time() else None
        return web.json_response(
            dict(staging=True, login=False, admin=False, user=uid, bot=username)
        )

    async def mini(req):
        if not server.ORIGIN.startswith("https://"):
            raise web.HTTPForbidden()
        body = await catalog_api._body(req)
        uid, key = staging_auth.verify(body.get("data"), bot_id)
        if key in server.used:
            raise web.HTTPUnauthorized()
        server.used[key] = (time.time() + 320,)
        return server.issue(req, uid, None, web.json_response({}), mini_app=True)

    async def rules(req):
        return web.json_response(snapshot["rules"])

    app.add_routes(
        [
            web.get("/", server.index),
            web.get("/api/catalog", catalog_api.catalog),
            web.get("/api/catalog/{type}/{slug}", catalog_api.detail),
            web.get("/api/rules", rules),
            web.get("/api/session", session),
            web.post("/api/mini", mini),
            web.post("/api/logout", server.logout),
            web.static("/static", common.ROOT / "static"),
        ]
    )
    iconpacks.setup(app)
    og.setup(app)
    return app


if __name__ == "__main__":
    if server.ORIGIN != "https://exitfy.net":
        raise RuntimeError("Set WEB_ORIGIN=https://exitfy.net")
    snapshot = json.loads((common.ROOT / "public.json").read_bytes())
    app = application(
        snapshot, int(os.environ["STAGE_BOT_ID"]), os.environ["STAGE_BOT_USERNAME"]
    )
    web.run_app(app, host="0.0.0.0", port=server.PORT, access_log=None)
