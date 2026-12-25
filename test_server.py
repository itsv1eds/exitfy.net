import os
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

from aiohttp.test_utils import AioHTTPTestCase

import common
import decisions
import server


class TestSite(AioHTTPTestCase):
    async def get_application(self):
        self.enterContext(patch.object(common, "sessions", {}))
        self.enterContext(patch.object(common, "bot", None))
        self.enterContext(patch.object(server, "used", {}))
        self.enterContext(patch.object(server, "pending", {}))
        return server.app()

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.origin = (
            "https://" + self.client.server.host + ":" + str(self.client.server.port)
        )
        self.enterContext(patch.object(server, "ORIGIN", self.origin))
        self.headers = {"Origin": self.origin, "X-Extera": "1"}

    async def test_private(self):
        for endpoint in (
            "admin/queue",
            "admin/preferences",
            "author",
            "profile",
            "groups",
        ):
            response = await self.client.get("/api/" + endpoint)
            self.assertEqual(response.status, 401)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual((await self.client.post("/api/login", json={})).status, 403)
        self.assertEqual((await self.client.get("/api/session")).status, 200)

    async def test_mini(self):
        common.bot = SimpleNamespace(token="fixture")
        data = SimpleNamespace(
            hash="fixture",
            user=SimpleNamespace(id=77, username=None),
            auth_date=SimpleNamespace(timestamp=time.time),
        )
        with patch.object(server, "safe_parse_webapp_init_data", return_value=data):
            url = "/api/mini"
            first = await self.client.post(
                url, json={"data": "test"}, headers=self.headers
            )
            self.assertEqual(first.status, 200)
            cookie = first.cookies[server.COOKIE]
            self.assertTrue(cookie["secure"] and cookie["httponly"])
            self.assertEqual(
                (
                    await self.client.post(
                        url, json={"data": "test"}, headers=self.headers
                    )
                ).status,
                401,
            )
            self.assertEqual(common.sessions[cookie.value][1], 77)

    async def test_login(self):
        common.bot = SimpleNamespace(id=123)
        with patch.dict(os.environ, TG_CLIENT_SECRET="fixture"):
            result = await self.client.post("/api/login", json={}, headers=self.headers)
            args = parse_qs(urlsplit((await result.json())["url"]).query)
            self.assertEqual(args["code_challenge_method"], ["S256"])
            self.assertEqual(args["state"], [result.cookies["__Host-flow"].value])
            self.assertNotIn("fixture", await result.text())

    async def test_publish(self):
        from bot.routers import admin_flow
        from core import request_store, storage

        import admin

        item = {
            "id": "abc",
            "type": "new",
            "status": "approved",
            "payload": {"user_id": 99, "plugin": {"name": "Fixture"}},
        }
        self.enterContext(
            patch.object(request_store, "get_request_by_id", return_value=item)
        )
        self.enterContext(
            patch.object(storage, "flush_documents", new_callable=AsyncMock)
        )
        self.enterContext(
            patch.object(
                admin_flow, "_validate_request_before_publish", return_value=[]
            )
        )
        self.enterContext(patch.object(decisions, "bot_instance", return_value=None))
        publish = self.enterContext(
            patch.object(admin_flow, "publish_request", new_callable=AsyncMock)
        )
        await decisions.decide(
            7,
            dict(
                id="abc",
                decision="publish",
                confirm="publish",
                rev=admin.revision(item),
            ),
        )
        publish.assert_awaited_once()
