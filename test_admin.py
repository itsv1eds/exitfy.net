import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

import admin


class TestAdmin(AioHTTPTestCase):
    async def get_application(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "admin.sqlite3"

        def connect(_):
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            return conn

        self.entry = {
            "id": "test",
            "status": "pending",
            "type": "new",
            "payload": {
                "user_id": 8,
                "plugin": {"name": "Проверка", "file_id": "PRIVATE"},
                "moderation_votes": {
                    "4": {"vote": "yes", "reason": "ok", "name": "PRIVATE"}
                },
            },
        }
        with closing(connect(None)) as conn:
            conn.executescript("""
                CREATE TABLE requests_items(sort_order, request_id, status, payload);
                CREATE TABLE events(id, payload);
                CREATE TABLE documents(key, value);
                INSERT INTO events VALUES(1,'{"event":"test","details":{"url":"PRIVATE"}}');
                INSERT INTO documents VALUES('meta:poster','{"channels":[{"owner_user_id":9,"title":"PRIVATE"}],
                    "posts":[{"owner_user_id":7,"id":"my"},{"owner_user_id":9,"id":"PRIVATE"}]}');
            """)
            conn.execute(
                "INSERT INTO requests_items VALUES(1, 'test', 'pending', ?)",
                (json.dumps(self.entry).encode(),),
            )
            conn.commit()
        self.enterContext(patch.object(admin, "db", connect))
        self.auth = self.enterContext(
            patch.object(admin, "require_admin", return_value=7)
        )
        self.live = self.enterContext(
            patch.object(admin, "live", side_effect=web.HTTPForbidden)
        )
        self.bot = self.enterContext(patch.object(admin, "bot_instance"))
        app = web.Application()
        admin.setup(app)
        return app

    async def test_access(self):
        for action in (*admin.ACTIONS, "broadcast"):
            self.assertEqual(
                (await self.client.post("/api/admin/" + action, json={})).status, 403
            )
        self.live.side_effect = None
        self.auth.side_effect = web.HTTPForbidden
        for section in (*admin.TABLES, "poster", "broadcast"):
            self.assertEqual(
                (await self.client.get("/api/admin/" + section)).status, 403
            )
        for action in (*admin.ACTIONS, "broadcast"):
            self.assertEqual(
                (await self.client.post("/api/admin/" + action, json={})).status, 403
            )
        self.bot.assert_not_called()

    async def test_moderator(self):
        def limited(request, *, allow_moderator=False):
            if not allow_moderator:
                raise web.HTTPForbidden()
            request[admin.LIMITED] = True
            return 7

        self.auth.side_effect = limited
        response = await self.client.get("/api/admin/queue")
        item = (await response.json())["items"][0]
        self.assertTrue(item["votable"])
        self.assertNotIn("user_id", item)
        self.assertNotIn("decision", item)
        self.assertEqual(item["votes"], [])
        for section in ("users", "audit", "poster", "broadcast", "catalog"):
            self.assertEqual(
                (await self.client.get("/api/admin/" + section)).status, 403
            )
        self.live.side_effect = None
        for action in ("decision", "ban", "broadcast", "schedule", "category"):
            self.assertEqual(
                (await self.client.post("/api/admin/" + action, json={})).status, 403
            )

    async def test_projection(self):
        for section in ("queue?q=проВерка&filter=pending", "audit", "poster"):
            response = await self.client.get("/api/admin/" + section)
            body = await response.json()
            self.assertEqual(body["total"], 1)
            self.assertFalse(body["writable"])
            self.assertNotIn("PRIVATE", await response.text())
        self.assertEqual(
            (await self.client.get("/api/admin/queue?page=-1")).status, 400
        )

    async def test_validation(self):
        self.live.side_effect = None
        for action, data in [
            ("vote", {"id": "test", "vote": "foo", "reason": "invalid"}),
            ("category", {"id": "plugin", "categories": ["invalid"]}),
            ("ban", {"id": "7", "banned": True}),
            ("broadcast", {"kind": "all", "text": "test"}),
            ("schedule", {"run_at": "2020-01-01", "channel": "-1001"}),
        ]:
            self.assertEqual(
                (await self.client.post("/api/admin/" + action, json=data)).status, 400
            )
        self.bot.assert_not_called()

    async def test_vote(self):
        self.live.side_effect = None
        store, mod, audit = MagicMock(), MagicMock(), MagicMock()
        store.get_request_by_id.return_value = self.entry
        mod.get_pending_vote.return_value = None
        refresh = self.enterContext(
            patch.object(admin, "refresh_vote", new_callable=AsyncMock)
        )
        storage = MagicMock(flush_documents=AsyncMock())
        import bot.services
        import core

        self.enterContext(patch.object(core, "request_store", store, create=True))
        self.enterContext(patch.object(bot.services, "moderation", mod, create=True))
        self.enterContext(
            patch.dict(
                "sys.modules", {"core.storage": storage, "bot.services.audit": audit}
            )
        )
        payload = {"id": "test", "vote": "no", "reason": "invalid", "actor": 99}
        url = "/api/admin/vote"
        self.assertEqual((await self.client.post(url, json=payload)).status, 409)
        mod.start_pending_vote.assert_not_called()
        payload["rev"] = admin.revision(self.entry)
        self.assertEqual((await self.client.post(url, json=payload)).status, 200)
        mod.commit_pending_vote.assert_called_once_with("test", 7, "invalid")
        storage.flush_documents.assert_awaited_once_with("requests")
        refresh.assert_awaited_once()
