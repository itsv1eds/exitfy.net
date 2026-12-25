import json
import tempfile
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase
from PIL import Image

import iconpacks as packs


def make_pack(files, icons=None):
    raw = BytesIO()
    meta = {
        "packId": "my.test",
        "packName": "Test",
        "author": "@maker",
        "version": "2.0",
        "icons": icons
        if icons is not None
        else {f"msg_{n}": f for n, f in enumerate(files)},
    }
    with zipfile.ZipFile(raw, "w") as archive:
        archive.writestr("metadata.json", "{\n // comment\n" + json.dumps(meta)[1:])
        for name, body in files.items():
            archive.writestr(name, body)
    return raw.getvalue()


def png(opacity):
    raw = BytesIO()
    Image.new("RGBA", (16, 16), (0, 0, 0, opacity)).save(raw, "PNG")
    return raw.getvalue()


class TestPack(TestCase):
    def test_native_orbit_and_unique_files(self):
        raw = make_pack(
            {"a.png": png(255)}, {"duplicate": "a.png", "msg_link": "a.png"}
        )
        data, frames = packs.render(raw)
        self.assertEqual(data["icon_count"], 2)
        self.assertEqual(len(frames), 1)
        with Image.open(BytesIO(frames[0])) as image:
            self.assertEqual(image.size, (516, 516))
            self.assertEqual(image.getpixel((258, 258)), (255, 255, 255, 255))
            self.assertAlmostEqual(image.getpixel((258 + 138, 258))[3], 178, delta=1)
            self.assertAlmostEqual(image.getpixel((258, 258 - 216))[3], 76, delta=1)
            self.assertEqual(image.getpixel((0, 0))[3], 0)

    def test_alternate_orbit(self):
        raw = make_pack({f"{n}.png": png(100 + n) for n in range(26)})
        data, frames = packs.render(raw)
        self.assertEqual(len(frames), 2)
        self.assertNotEqual(frames[0], frames[1])
        self.assertEqual(packs.render(raw), (data, frames))

    def test_transparent_pack(self):
        data, frames = packs.render(make_pack({"x.png": png(0)}))
        self.assertTrue(data["empty_pack"])
        self.assertEqual(frames, [])

    def test_unsupported_members(self):
        for name in ("../a.png", "/a.png", "a\\b.png"):
            with self.assertRaises(ValueError):
                packs.render(make_pack({name: png(255)}))
        for svg in (
            '<svg><image href="file:///private"/></svg>',
            "<svg><script>alert()</script></svg>",
            "<!DOCTYPE svg><svg/>",
        ):
            with self.assertRaises(ValueError):
                packs.render(make_pack({"x.svg": svg}))


class TestPackSync(AioHTTPTestCase):
    async def get_application(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.object(packs, "PACKS", root))
        self.enterContext(patch.object(packs, "MANIFEST", root / "manifest.json"))
        app = web.Application()
        packs.setup(app)
        return app

    async def test_sync_and_serve_only_png(self):
        raw = make_pack(
            {
                "x.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>'
            }
        )
        msg = SimpleNamespace(
            id=1,
            document=SimpleNamespace(id=125),
            file=SimpleNamespace(name="test.icons", size=len(raw)),
            views=99,
            message="🇷🇺 [RU]:\nНазвание: Test\nОбновлено: 11.02.26",
            date=datetime(2026, 1, 1, tzinfo=UTC),
        )
        client = AsyncMock()
        client.get_messages.return_value = [msg]
        client.download_media.return_value = raw
        with patch.object(packs, "_latest_id", return_value=1):
            await packs.sync(client)
            msg.views += 1
            await packs.sync(client)
            client.download_media.assert_awaited_once()
            client.get_messages.return_value = []
            with self.assertRaises(RuntimeError):
                await packs.sync(client)
        (entry,) = packs.publications()
        self.assertEqual(entry["channel_message"]["views"], 100)
        self.assertEqual(entry["updates"][0]["date"][:10], "2026-02-11")
        item = {"link": entry["channel_message"]["link"]}
        packs.enrich(item)
        self.assertNotIn("source_id", item)
        self.assertEqual(item["author"], "@maker")
        result = await self.client.get(item["cover"])
        self.assertEqual(result.status, 200)
        self.assertEqual(result.content_type, "image/png")
        self.assertTrue((await result.read()).startswith(b"\x89PNG"))
        for name in ("manifest.json", "x.png", "1.icons", "0" * 64 + ".png"):
            self.assertEqual((await self.client.get("/api/packs/" + name)).status, 404)
