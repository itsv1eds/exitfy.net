import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace
import io

from PIL import Image

from covers import sources, download, identity, read_ref
from catalog_api import _thumbnail


class TestCovers(IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.item = {
            "version": "1",
            "key": "demo",
            "file_name": "demo.plugin",
            "link": "https://t.me/Example/12",
            "type": "plugin",
        }
        self.raw = b'__icon__ = "GramSet/0"\nraise Exception()'
        self.plugin = self.root / "demo.plugin"
        self.plugin.write_bytes(self.raw)
        self.refs = list(sources([self.item], self.root, None))
        self.output = self.root / "static" / "covers"
        self.picture = Path("static/gram/msg_sendfile.webp").read_bytes()

    async def test_published_only(self):
        digest = hashlib.sha256(self.raw).hexdigest()
        self.assertEqual(read_ref(self.plugin, digest), ("GramSet", 0))
        self.assertIsNone(read_ref(self.plugin, "0" * 64))
        self.assertFalse(list(sources([dict(self.item, link="")], self.root, None)))
        (self.root / "all-submission-files").mkdir()
        (self.root / "all-submission-files" / (digest + ".plugin")).write_bytes(
            self.raw
        )
        (self.root / "all-files-manifest.json").write_text(
            json.dumps(
                [
                    {
                        "sha256": digest,
                        "names": ["demo.plugin"],
                        "request_ids": ["id"],
                        "metadata": {"version": "1"},
                    }
                ]
            )
        )
        for status in ("pending", "published"):
            (self.root / "all-requests.json").write_text(
                json.dumps({"requests": [{"status": status, "id": "id"}]})
            )
            self.assertEqual(
                len(list(sources([self.item], None, self.root))),
                int(status == "published"),
            )

    async def test_local_thumbnail(self):
        (self.root / "GramSet").mkdir()
        (self.root / "GramSet/0.webp").write_bytes(self.picture)
        self.assertEqual(await download(self.refs, None, self.root, self.output), 1)
        with patch("catalog_api.__file__", str(self.root / "api.py")):
            _thumbnail(self.item)
            self.assertEqual(
                self.item["cover"], "/static/covers/" + identity(self.item) + ".webp"
            )
            with Image.open(self.root / self.item["cover"][1:]) as pic:
                self.assertEqual(pic.format, "WEBP")
                self.assertFalse(pic.getexif())
            other = {**self.item, "version": "2"}
            del other["cover"]
            _thumbnail(other)
            self.assertNotIn("cover", other)

    async def test_animated_thumbnail(self):
        thumb = SimpleNamespace(file_size=len(self.picture))
        sticker = SimpleNamespace(is_animated=True, thumbnail=thumb)
        bot = AsyncMock()
        bot.get_sticker_set.return_value = SimpleNamespace(stickers=[sticker])
        bot.download.return_value = io.BytesIO(self.picture)
        self.assertEqual(await download(self.refs, bot, None, self.output), 1)
        bot.download.assert_awaited_once_with(thumb)

    def test_literal_assignment_like_client(self):
        raw = (
            b'__icon__ = "Early/1"\r'
            b'if False:\r    __icon__ = "Nested/2"\r'
            b'"""\r__icon__ = "InsideString/3"\r"""\r'
            b"#" + b"a" * 40000 + b"\r"
            b'__icon__ = (\r "Last_" "Set/00"\r)\r'
            b"__icon__ = dangerous_call()\r"
        )
        self.plugin.write_bytes(raw)
        self.assertEqual(read_ref(self.plugin), ("Last_Set", 0))
        for ref in [
            "msg_plugins",
            "Pack/-1",
            "P/12/3",
            "https://t.me/pack",
            "Pack/1234567890",
            "../fake",
        ]:
            self.plugin.write_text(f'__icon__ = "{ref}"')
            self.assertIsNone(read_ref(self.plugin))

    def test_archive_metainfo_only(self):
        from zipfile import ZipFile

        for ext in (".eaf", ".elyx"):
            path = self.root / ("test" + ext)
            with ZipFile(path, "w") as archive:
                archive.writestr("main.py", "raise RuntimeError('must never execute')")
                archive.writestr("refmap.yml", "metainfo: folder/meta.yaml")
                archive.writestr(
                    "folder/meta.yaml", "icon: RealSet/42\ndate: 2026-01-01\n"
                )
            self.assertEqual(read_ref(path), ("RealSet", 42))
            with ZipFile(path, "w") as archive:
                archive.writestr("refmap.yml", "metainfo: ../meta.yaml")
                archive.writestr("../meta.yaml", "icon: Untrusted/1")
            self.assertIsNone(read_ref(path))

    def test_channel_fields_and_version_change(self):
        from channel_icons import synced_row
        from datetime import datetime, timezone

        stamp = datetime(2026, 12, 22, tzinfo=timezone.utc)
        original = {
            "slug": "demo",
            "status": "published",
            "version": "1",
            "ru": {"name": "demo", "version": "1"},
            "channel_message": {
                "link": "https://t.me/exteraPluginsSup/10",
                "date": "2026-12-01",
            },
            "file": {"access_hash": "private", "file_id": "internal"},
            "submitters": [500],
            "raw_html": "internal",
        }
        m = SimpleNamespace(
            message="🇷🇺 [RU]:\nНазвание: demo\nОписание: test\n#Plugins",
            id=10,
            date=stamp,
            edit_date=stamp,
            file=SimpleNamespace(name="demo.plugin", size=128),
        )
        cutoff = datetime(2026, 12, 19, tzinfo=timezone.utc)
        same = synced_row(original, m, {"version": "1"}, cutoff)
        self.assertEqual(same["updates"], [])
        new = synced_row(original, m, {"version": "2"}, cutoff)
        self.assertEqual(new["updates"], [{"date": stamp.isoformat()}])
        self.assertEqual(new["version"], "2")
        self.assertEqual(new["file"], {"file_name": "demo.plugin", "file_size": 128})
        self.assertNotIn("raw_html", new)
        self.assertNotIn("submitters", new)
