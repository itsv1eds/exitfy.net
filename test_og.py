import io

from aiohttp.test_utils import AioHTTPTestCase
from PIL import Image

import og
import server
import stage


SAMPLE = {
    "plugin": [
        {
            "key": "quote_reply",
            "slug": "quote_reply",
            "type": "plugin",
            "name": "QuoteReply",
            "author": "@zwylair",
            "version": "1.0.11",
            "description": "Отправляет цитату с текстом всего сообщения вместо обычного ответа.",
            "description_nodes": [],
            "usage": "Пассивное",
            "usage_nodes": [],
            "min_version": "12.0.1",
            "categories": ["chats"],
            "views": 97908,
            "published_at": "2025-04-20T00:00:00+00:00",
            "updated_at": "2026-04-04T00:00:00+00:00",
            "link": "https://t.me/exteraPluginsSup/108",
        },
        {
            "key": "xss_test",
            "slug": "xss_test",
            "type": "plugin",
            "name": 'Plugin "<script>alert(1)</script>',
            "author": "@tester",
            "version": "2.0",
            "description": 'Desc "quoted" & <tag>',
            "description_nodes": [],
            "usage": "",
            "usage_nodes": [],
            "min_version": "",
            "categories": ["tools"],
            "views": 42,
            "published_at": "2026-01-01T00:00:00+00:00",
            "updated_at": None,
            "link": "https://t.me/exteraPluginsSup/999",
        },
    ],
    "icon": [
        {
            "key": "phosphor_icons",
            "slug": "phosphor_icons",
            "type": "icon",
            "name": "Phosphor Icons",
            "author": "@exteraIcons",
            "version": "1.0",
            "description": "Набор минималистичных иконок",
            "description_nodes": [],
            "usage": "",
            "usage_nodes": [],
            "min_version": "",
            "categories": [],
            "icon_count": 853,
            "views": 12000,
            "published_at": "2025-05-01T00:00:00+00:00",
            "updated_at": None,
            "link": "https://t.me/exteraIcons/5",
        }
    ],
    "rules": [],
}


class OgTest(AioHTTPTestCase):
    async def get_application(self):
        og._img_cache.clear()
        self.old_origin = server.ORIGIN
        server.ORIGIN = "https://exitfy.net"
        return stage.application(SAMPLE, 123456, "itsv1edsbot")

    async def tearDownAsync(self):
        server.ORIGIN = self.old_origin
        await super().tearDownAsync()

    async def test_index_has_site_og_tags(self):
        res = await self.client.get("/", headers={"Host": "exitfy.net"})
        self.assertEqual(res.status, 200)
        body = await res.text()
        self.assertIn('property="og:title" content="exteraGram Utilities"', body)
        self.assertIn('property="og:image" content="https://exitfy.net/og/site.jpg"', body)
        self.assertIn('property="og:image:type" content="image/jpeg"', body)
        self.assertIn('name="twitter:card" content="summary_large_image"', body)

        en_res = await self.client.get(
            "/", headers={"Host": "exitfy.net", "Accept-Language": "en-US,en;q=0.9"}
        )
        self.assertEqual(en_res.status, 200)
        en_body = await en_res.text()
        self.assertIn('<html lang="en">', en_body)
        self.assertIn("Plugins (2) and icon packs (1)", en_body)

    async def test_plugin_page_has_item_og_tags_and_escapes_html(self):
        res = await self.client.get("/plugin/quote_reply", headers={"Host": "exitfy.net"})
        self.assertEqual(res.status, 200)
        body = await res.text()
        self.assertIn("<title>QuoteReply — exteraGram Utilities</title>", body)
        self.assertIn(
            'property="og:url" content="https://exitfy.net/plugin/quote_reply"', body
        )
        self.assertIn(
            'property="og:image" content="https://exitfy.net/og/plugin/quote_reply.png"',
            body,
        )
        self.assertIn("v1.0.11 · @zwylair", body)

        xss = await self.client.get("/plugin/xss_test", headers={"Host": "exitfy.net"})
        self.assertEqual(xss.status, 200)
        xss_body = await xss.text()
        self.assertNotIn("<script>alert(1)</script>", xss_body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", xss_body)

    async def test_missing_plugin_page_returns_404(self):
        res = await self.client.get("/plugin/does-not-exist", headers={"Host": "exitfy.net"})
        self.assertEqual(res.status, 404)

    async def test_og_images_render_valid_1200x630_pngs(self):
        jpg = await self.client.get("/og/site.jpg", headers={"Host": "exitfy.net"})
        self.assertEqual(jpg.status, 200)
        self.assertEqual(jpg.content_type, "image/jpeg")
        with Image.open(io.BytesIO(await jpg.read())) as im:
            self.assertEqual(im.size, (1200, 630))

        for path in (
            "/og/site.png",
            "/og/plugin/quote_reply.png",
            "/og/plugin/quote_reply.png?lang=en",
            "/og/icon/phosphor_icons.png",
        ):
            res = await self.client.get(path, headers={"Host": "exitfy.net"})
            self.assertEqual(res.status, 200, path)
            self.assertEqual(res.content_type, "image/png")
            self.assertIn("public", res.headers.get("Cache-Control", ""))
            raw = await res.read()
            with Image.open(io.BytesIO(raw)) as im:
                self.assertEqual(im.size, (1200, 630))

        missing = await self.client.get(
            "/og/plugin/nope.png", headers={"Host": "exitfy.net"}
        )
        self.assertEqual(missing.status, 404)

    async def test_robots_and_sitemap(self):
        robots = await self.client.get("/robots.txt", headers={"Host": "exitfy.net"})
        self.assertEqual(robots.status, 200)
        self.assertIn("Sitemap: https://exitfy.net/sitemap.xml", await robots.text())

        sitemap = await self.client.get("/sitemap.xml", headers={"Host": "exitfy.net"})
        self.assertEqual(sitemap.status, 200)
        xml = await sitemap.text()
        self.assertIn("<loc>https://exitfy.net/plugin/quote_reply</loc>", xml)
        self.assertIn("<loc>https://exitfy.net/icon/phosphor_icons</loc>", xml)
        self.assertIn("<lastmod>2026-04-04</lastmod>", xml)
