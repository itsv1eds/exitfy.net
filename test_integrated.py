import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


class IntegrationTest(unittest.TestCase):
    def test_isolated_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {
                "DATA_DIR": folder,
                "HOME": folder,
                "TMPDIR": folder,
                "WEB_WRITE": "1",
                "PATH": os.defpath,
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            if os.environ.get("BOT_ROOT"):
                env["BOT_ROOT"] = os.environ["BOT_ROOT"]
            subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--worker"],
                cwd=folder,
                env=env,
                check=True,
                timeout=60,
            )


def worker():
    import common
    from aiohttp import FormData, web
    from aiohttp.test_utils import TestClient, TestServer
    from core import storage, user_store

    root = Path.cwd()
    if (
        common.DATA != root
        or any(root.iterdir())
        or any(
            not path.is_relative_to(root)
            for path in (
                storage.ADMIN_SQLITE_PATH,
                storage.CATALOG_SQLITE_PATH,
                storage.LEGACY_SQLITE_PATH,
                storage.SECRETS_PATH,
            )
        )
    ):
        raise RuntimeError("Storage must be isolated")

    storage.migrate_storage()
    storage.save_config({"storage": {"uploads_dir": str(root / "uploads")}})
    storage.save_plugins({"plugins": [{"slug": "fixture", "status": "published"}]})
    storage.save_users(
        {"users": {"123": {"language": "ru", "rules_read_at": "2026-01-01"}}}
    )
    storage._SAVE_INTERVAL = user_store._SAVE_INTERVAL = 0

    from bot.routers import user_flow

    import author
    import catalog_api

    uid = 123
    common.sessions["fixture"] = (float("inf"), uid, "fixture")
    photo = SimpleNamespace(photo=[SimpleNamespace(file_id="example")])
    common.bot = SimpleNamespace(send_photo=AsyncMock(return_value=photo))
    app = web.Application()
    catalog_api.setup(app)
    author.setup(app)
    case = unittest.TestCase()

    async def run():
        async with TestClient(
            TestServer(app), headers={"Cookie": "__Host-extera=fixture"}
        ) as client:

            async def post(path, **kwargs):
                response = await client.post("/api/" + path, **kwargs)
                case.assertEqual(response.status, 200, await response.text())
                return await response.json()

            settings = await post(
                "settings", json={"language": "en", "broadcast": False}
            )
            case.assertEqual(settings["language"], "en")
            case.assertFalse(settings["broadcast"])
            for enabled in (True, False):
                profile = await post(
                    "subscriptions", json={"slug": "fixture", "enabled": enabled}
                )
                case.assertEqual(
                    profile["subscriptions"], ["fixture"] if enabled else []
                )

            form = FormData()
            for field in author.FIELDS:
                form.add_field(field, "Fixture description and usage")
            form.add_field("categories", '["tools"]')
            form.add_field(
                "plugin",
                (
                    b'__id__ = "sample_plugin"\n'
                    b'__name__ = "Sample plugin"\n'
                    b'__author__ = "@fixture"\n'
                    b'__version__ = "1.2.3"\n'
                    b'__description__ = "A fixture plugin"\n'
                    b'__app_version__ = ">=13.1.1"\n'
                ),
                filename="sample.plugin",
            )
            form.add_field("example", b"fixture", filename="example.png")
            with patch.object(
                user_flow, "notify_admins_request", new_callable=AsyncMock
            ) as notify:
                result = await post("author/new", data=form)
                notify.assert_awaited_once()
            common.bot.send_photo.assert_awaited_once()
            case.assertEqual(result, {"id": "sample_plugin", "status": "pending"})
            with closing(common.db("admin")) as conn:
                row = conn.execute(
                    "SELECT payload FROM requests_items WHERE request_id=?",
                    (result["id"],),
                ).fetchone()
                entry = json.loads(row["payload"])
                path = Path(entry["payload"]["plugin"]["file_path"])
                case.assertTrue(path.is_relative_to(root) and path.is_file())
                case.assertEqual(
                    entry["payload"]["comment_media"][0]["file_id"], "example"
                )

    asyncio.run(run())


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        unittest.main()
