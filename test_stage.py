from unittest.mock import patch
from aiohttp.test_utils import AioHTTPTestCase
import server
import stage
import common


class TestReadOnlyStage(AioHTTPTestCase):
    async def get_application(self):
        self.enterContext(patch.object(server, "used", {}))
        self.enterContext(patch.object(common, "sessions", {}))
        return stage.application(
            {"plugin": [], "icon": [], "rules": []}, 12345, "test_bot"
        )

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.origin = f"https://{self.client.server.host}:{self.client.server.port}"
        self.enterContext(patch.object(server, "ORIGIN", self.origin))
        self.headers = {"X-Extera": "1", "Origin": self.origin}

    async def test_isolation(self):
        self.assertEqual((await self.client.get("/api/catalog")).status, 200)
        for url in (
            "/api/profile",
            "/api/admin/queue",
            "/api/author",
            "/api/groups",
            "/public.json",
            "/.icon-cache/packs/manifest.json",
        ):
            self.assertEqual((await self.client.get(url)).status, 404)
        self.assertEqual(
            (await self.client.get("/api/catalog?subscribed=1")).status, 403
        )
        self.assertEqual(
            (
                await self.client.post(
                    "/api/mini", json={"data": "bad"}, headers=self.headers
                )
            ).status,
            401,
        )
        self.assertEqual(
            (await self.client.post("/api/mini", json={"data": "bad"})).status, 403
        )

    async def test_session_and_replay(self):
        with patch.object(
            stage.staging_auth, "verify", return_value=(222, "unique")
        ) as check:
            res = await self.client.post(
                "/api/mini", headers=self.headers, json={"data": "fixture"}
            )
            check.assert_called_once_with("fixture", 12345)
            self.assertEqual(res.status, 200)
            cookie = res.cookies[server.COOKIE]
            self.assertTrue(cookie["secure"] and cookie["httponly"])
            auth = {"Cookie": server.COOKIE + "=" + cookie.value}
            state = await (await self.client.get("/api/session", headers=auth)).json()
            self.assertEqual(
                state,
                dict(login=False, admin=False, staging=True, bot="test_bot", user=222),
            )
            replay = await self.client.post(
                "/api/mini", headers=self.headers, json={"data": "fixture"}
            )
            self.assertEqual(replay.status, 401)
            self.assertEqual(
                (
                    await self.client.post(
                        "/api/logout", headers=self.headers | auth, json={}
                    )
                ).status,
                200,
            )
            self.assertIsNone(
                (await (await self.client.get("/api/session", headers=auth)).json())[
                    "user"
                ]
            )
