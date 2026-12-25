from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

import author


class TestAuthor(AioHTTPTestCase):
    async def get_application(self):
        app = web.Application()
        author.setup(app)
        return app

    async def test_rules(self):
        with (
            patch.object(author, "require_user", return_value=99),
            patch.object(author, "live"),
            patch.object(author, "user_info", return_value={}),
            patch.object(author, "rules", return_value=[{"title": "Test"}]),
        ):
            response = await self.client.post("/api/author/rules/open", json={})
            self.assertEqual((await response.json())["wait"], author.RULE_READ_SECONDS)
            response = await self.client.post(
                "/api/author/rules/next", json={"index": 0}
            )
            self.assertEqual(response.status, 409)
            response = await self.client.post("/api/author/new", json={})
            self.assertEqual(response.status, 403)

    async def test_ownership(self):
        item = dict(status="rejected", payload=dict(user_id=99))
        self.assertTrue(author.can_appeal(item, 99))
        self.assertFalse(author.can_appeal(item, 100))
        item["payload"]["is_appeal"] = True
        self.assertFalse(author.can_appeal(item, 99))

    async def test_no_live(self):
        with (
            patch.object(author, "require_user", return_value=99),
            patch.object(author, "live", side_effect=web.HTTPForbidden),
        ):
            for endpoint in ("appeal", "new", "update", "delete"):
                response = await self.client.post("/api/author/" + endpoint, json={})
                self.assertEqual(response.status, 403)
