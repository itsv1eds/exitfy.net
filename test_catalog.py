import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

import catalog_api as api
import channel_views


class TestCatalog(AioHTTPTestCase):
    async def get_application(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "fixture.sqlite3"

        def connect(name):
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            return conn

        with closing(connect("fixture")) as conn:
            conn.executescript("""
                CREATE TABLE plugins_items(status, payload);
                CREATE TABLE icons_items(status, payload);
                CREATE TABLE users_items(user_id, payload);
                CREATE TABLE subscriptions_items(user_id, slug, position);
                INSERT INTO users_items VALUES('7', '{"language":"en","ban_reason":"PRIVATE"}');
                INSERT INTO subscriptions_items VALUES('7', 'alpha', 1), ('8', 'other', 1);
            """)
            for n, slug in enumerate(
                ("alpha", "beta", "draft", "external", "alpha", "pack"), 1
            ):
                row = {
                    "status": "draft" if slug == "draft" else "published",
                    "slug": slug,
                    "external": slug == "external",
                    "ru": {"name": slug.upper(), "description": "файлы"},
                    "authors": {"ru": "@someone"},
                    "category": "utilities",
                    "published_at": str(n),
                    "file": {"access_hash": "PRIVATE"},
                    "channel_message": {
                        "link": f"https://t.me/Example/{n}"
                        if n != 2
                        else "javascript:bad"
                    },
                }
                table = "icons_items" if slug == "pack" else "plugins_items"
                conn.execute(
                    f"INSERT INTO {table} VALUES (?,?)",
                    (row["status"], json.dumps(row)),
                )
            conn.commit()
        self.views = Path(tmp.name) / "views.json"
        self.enterContext(patch.object(api, "VIEWS", self.views))
        self.packs = self.enterContext(
            patch.object(api.iconpacks, "publications", return_value=[])
        )
        self.enterContext(patch.object(api, "db", connect))
        self.auth = self.enterContext(patch.object(api, "require_user", return_value=7))
        self.live = self.enterContext(
            patch.object(api, "live", side_effect=web.HTTPForbidden)
        )
        app = web.Application()
        api.setup(app)
        return app

    def test_post_markup(self):
        self.assertEqual(
            api.post_text.parse(
                '<blockquote expandable>Текст <u>поста</u></blockquote> <a href="https://t.me/x">автор</a> &amp; <ID>'
            )[0],
            "Текст поста автор & <ID>",
        )

    def test_allowed_styles(self):
        text, nodes = api.post_text.parse(
            '<blockquote expandable><b>Важное</b> <a href="https://t.me/abc">ссылка</a></blockquote>'
        )
        self.assertEqual(text, "Важное ссылка")
        self.assertEqual(nodes[0]["kind"], "text")
        self.assertNotIn("expandable", nodes[0])
        self.assertEqual(nodes[0]["children"][0]["kind"], "b")
        self.assertEqual(nodes[0]["children"][-1]["href"], "https://t.me/abc")
        for value in (
            "file:///tmp/test",
            "javascript:void(0)",
            "https://a@b.c/",
            "//invalid",
        ):
            _, parts = api.post_text.parse(f'<a href="{value}">link</a>')
            self.assertNotIn("href", parts[0])

    async def test_list(self):
        response = await self.client.get(
            "/api/catalog?q=ФАЙЛЫ&category=tools&sort=old&limit=1&page=2"
        )
        body = await response.json()
        self.assertEqual(body["counts"], {"plugin": 3, "icon": 1})
        self.assertEqual(body["total"], 3)
        self.assertEqual([i["slug"] for i in body["items"]], ["beta"])
        self.assertEqual(body["items"][0]["link"], "")
        self.assertNotIn("PRIVATE", await response.text())
        self.assertEqual((await self.client.get("/api/catalog?limit=999")).status, 400)
        self.assertEqual((await self.client.get("/api/catalog/icon/pack")).status, 200)
        for slug in ("draft", "external"):
            self.assertEqual(
                (await self.client.get("/api/catalog/plugin/" + slug)).status, 404
            )
        for n in (1, 5):
            item = await (
                await self.client.get(f"/api/catalog/plugin/alpha~{n}")
            ).json()
            self.assertEqual(item["link"], f"https://t.me/Example/{n}")

    async def test_view_sync(self):
        client = AsyncMock()
        client.get_messages.return_value = [
            SimpleNamespace(id=n, document=True, views=100 + n) for n in range(1, 8)
        ]
        counts = await channel_views.collect(client, "Example", [1, 5])
        self.assertEqual(
            counts, {"https://t.me/example/1": 101, "https://t.me/example/5": 105}
        )
        self.assertEqual(channel_views.post_ids("plugin", "Example"), [1, 5])
        self.assertEqual(channel_views.post_ids("plugin", "Other"), [])
        client.get_messages.return_value = [None]
        with self.assertRaises(RuntimeError):
            await channel_views.collect(client, "Example", [1, 5])

    async def test_popular(self):
        self.views.write_text(
            json.dumps({"https://t.me/example/1": 222, "https://t.me/example/5": 111})
        )
        response = await self.client.get("/api/catalog?sort=popular")
        items = (await response.json())["items"]
        self.assertEqual([i["key"] for i in items], ["alpha~1", "alpha~5", "beta"])
        self.assertEqual([i["views"] for i in items], [222, 111, None])
        detail = await (await self.client.get("/api/catalog/plugin/alpha~1")).json()
        self.assertEqual(detail["views"], 222)
        self.assertNotIn("file_name", detail)
        self.assertEqual(
            (await self.client.get("/api/catalog?feed=latest&sort=popular")).status, 400
        )
        self.assertEqual(
            (await self.client.get("/api/catalog?feed=updated&sort=popular")).status,
            400,
        )
        self.views.write_text(json.dumps({"https://t.me/example/5": 333}))
        page = await (
            await self.client.get("/api/catalog?sort=popular&q=alpha&limit=1")
        ).json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["items"][0]["views"], 333)
        self.assertEqual(page["items"][0]["key"], "alpha~5")

    async def test_popular_ties_and_invalid_views(self):
        with closing(api.db("catalog")) as conn:
            for n, views in enumerate([99, 99, 99, True, 0, "SECRET", -1, 2**64], 101):
                payload = {
                    "status": "published",
                    "slug": f"v{n}",
                    "published_at": "2026-01-01",
                    "updates": [{"date": "2026-02-01"}] if n == 101 else [],
                    "channel_message": {
                        "link": f"https://t.me/Example/{n}",
                        "views": views,
                    },
                }
                conn.execute(
                    "INSERT INTO plugins_items VALUES ('published',?)",
                    (json.dumps(payload),),
                )
            conn.commit()
        response = await self.client.get("/api/catalog?sort=popular")
        self.assertNotIn("SECRET", await response.text())
        items = (await response.json())["items"]
        self.assertEqual(
            [i["key"] for i in items[:4]], ["v101", "v103", "v102", "v105"]
        )
        self.assertTrue(all(i["views"] is None for i in items[4:]))

    async def test_shared_snapshot_and_invalidation(self):
        with patch.object(api, "_snapshot", wraps=api._snapshot) as build:
            await self.client.get("/api/catalog?feed=latest")
            await self.client.get("/api/catalog?feed=updated")
            await self.client.get("/api/catalog?sort=popular")
            self.assertEqual(build.call_count, 1)
            with closing(api.db("catalog")) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                await self.client.get("/api/catalog?type=icon")
                conn.execute("UPDATE plugins_items SET status='hidden'")
                conn.commit()
                response = await self.client.get("/api/catalog?sort=popular")
                self.assertEqual((await response.json())["total"], 0)

    async def test_pack_manifest_and_test_channel(self):
        self.packs.return_value = [
            {
                "slug": "fresh",
                "status": "published",
                "channel_message": {"link": "https://t.me/example/6", "views": 10},
            },
            {
                "slug": "new",
                "status": "published",
                "channel_message": {"link": "https://t.me/Example/7", "views": 20},
            },
            {
                "slug": "test",
                "status": "published",
                "channel_message": {
                    "link": "https://t.me/exteraPluginTest/11",
                    "views": 30,
                },
            },
        ]
        response = await self.client.get("/api/catalog?type=icon&sort=popular")
        result = await response.json()
        self.assertEqual(result["counts"]["icon"], 2)
        self.assertEqual([i["slug"] for i in result["items"]], ["new", "fresh"])
        self.assertEqual((await self.client.get("/api/catalog/icon/test")).status, 404)
        self.assertEqual((await self.client.get("/api/catalog/icon/new")).status, 200)

    async def test_release_feeds(self):
        with closing(api.db("catalog")) as conn:
            for index in range(1, 16):
                row = {
                    "status": "published",
                    "slug": f"p{index}",
                    "published_at": f"2026-12-{index:02}T00:00:00",
                    "updated_at": "2026-12-25T10:00:00",
                    "version": "1.0",
                    "ru": {"version": "2.0"},
                    "updates": [
                        {
                            "date": f"2026-12-{30 - index:02}T08:30:00+05:00",
                            "changelog": "PRIVATE",
                        },
                        {"date": "2026-12-01T10:00:00"},
                        {"date": "invalid"},
                        None,
                    ]
                    if index <= 13
                    else [],
                }
                conn.execute(
                    "INSERT INTO plugins_items VALUES ('published', ?)",
                    (json.dumps(row),),
                )
            conn.commit()
        latest = await (await self.client.get("/api/catalog?feed=latest")).json()
        self.assertEqual(latest["total"], 15)
        self.assertEqual(
            [it["slug"] for it in latest["items"]], [f"p{i}" for i in range(15, 3, -1)]
        )
        self.assertIsNone(latest["items"][0]["updated_at"])
        response = await self.client.get("/api/catalog?feed=updated&lang=en")
        self.assertNotIn("PRIVATE", await response.text())
        updates = await response.json()
        self.assertEqual(updates["total"], 13)
        self.assertEqual(
            [it["slug"] for it in updates["items"]], [f"p{i}" for i in range(1, 13)]
        )
        first = updates["items"][0]
        self.assertEqual(first["version"], "2.0")
        self.assertEqual(first["published_at"], "2026-12-01T00:00:00+00:00")
        self.assertEqual(first["updated_at"], "2026-12-29T03:30:00+00:00")
        full = await (
            await self.client.get("/api/catalog?sort=updated&limit=24")
        ).json()
        self.assertEqual(full["total"], 18)
        self.assertEqual(full["items"][:12], updates["items"])
        self.assertEqual(full["items"][13]["slug"], "p15")
        for query in ("feed=other", "feed=updated&type=icon", "feed=latest&sort=name"):
            self.assertEqual(
                (await self.client.get("/api/catalog?" + query)).status, 400
            )

    def test_release_dates(self):
        data = {
            "published_at": "2026-02-02T15:00:00",
            "updates": [{"date": "2026-02-02T09:00:00"}],
        }
        post = {"date": "2026-02-02T10:00:00+00:00"}
        self.assertEqual(
            api._release_dates(data, post), ("2026-02-02T10:00:00+00:00", None)
        )
        self.assertEqual(api._release_dates({"updates": True}, {}), (None, None))

    async def test_profile(self):
        response = await self.client.get("/api/profile")
        self.assertNotIn("PRIVATE", await response.text())
        self.assertEqual((await response.json())["subscriptions"], ["alpha"])
        body = await (await self.client.get("/api/catalog?subscribed=1")).json()
        self.assertEqual(body["total"], 2)
        self.auth.side_effect = web.HTTPUnauthorized
        for path in ("/api/profile", "/api/catalog?subscribed=1"):
            self.assertEqual((await self.client.get(path)).status, 401)

    async def test_gates(self):
        data = {"language": "en"}
        self.assertEqual(
            (await self.client.post("/api/settings", json=data)).status, 403
        )
        self.live.side_effect = None
        for body, expected in (
            ({"broadcast": 0}, 400),
            ({"paid": True}, 400),
            ({"language": "xx"}, 400),
        ):
            self.assertEqual(
                (await self.client.post("/api/settings", json=body)).status, expected
            )
        sub = {"slug": "draft", "enabled": True}
        self.assertEqual(
            (await self.client.post("/api/subscriptions", json=sub)).status, 404
        )
