import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class StageStorageTest(unittest.TestCase):
    def test_isolated_bootstrap(self):
        with tempfile.TemporaryDirectory() as parent:
            env = {
                "DATA_DIR": str(Path(parent) / "stage"),
                "HOME": parent,
                "TMPDIR": parent,
                "WEB_WRITE": "1",
                "PATH": os.defpath,
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            if "BOT_ROOT" in os.environ:
                env["BOT_ROOT"] = os.environ["BOT_ROOT"]
            for mode in ("first", "restart"):
                subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), mode],
                    env=env,
                    cwd=parent,
                    check=True,
                    timeout=60,
                )


def worker(mode):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    import admin
    import author
    import catalog_api
    import common
    import stage_storage
    from bot.cache import get_admins, get_admin_role, get_config
    from bot.services.admin_notifications import admin_notification_preferences
    from core import storage

    root = Path.cwd() / "stage"
    test = unittest.TestCase()
    owner = 212
    channel = -100123
    plugin = dict(
        type="plugin",
        key="alpha",
        slug="alpha",
        link="https://t.me/exteraPluginsSup/19",
        version="2.0",
        author="@example",
        name="Alpha",
        published_at="2026-03-01T00:00:00+00:00",
        updated_at="2026-04-02T00:00:00+00:00",
        views=999,
        categories=["appearance"],
        description="Текст & цитата",
        description_nodes=[
            "Текст & ",
            {"kind": "text", "children": [{"kind": "b", "children": ["цитата"]}]},
        ],
        usage="Ссылка",
        usage_nodes=[
            {
                "kind": "link",
                "href": "https://example.com/?a=1&b=2",
                "children": ["Ссылка"],
            }
        ],
        cover="/static/covers/" + "d" * 64 + ".webp",
        submitters=[{"user_id": owner}],
    )
    icon = dict(
        type="icon",
        key="icons",
        slug="icons",
        link="https://t.me/exteraIcons/2",
        version="1.0",
        name="Icons",
        cover="/api/packs/" + "a" * 64 + ".png",
        cover_alt="/api/packs/" + "b" * 64 + ".png",
        icon_count=12,
    )
    snapshot = {
        "plugin": [plugin],
        "icon": [icon],
        "rules": [{"title": "Условия", "body": "A < B & C"}],
    }
    setup = stage_storage.initialize
    with test.assertRaises(RuntimeError):
        setup(root.parent, owner, channel, snapshot)
    if mode == "first":
        root.mkdir()
        (root / "existing").touch()
        with test.assertRaises(RuntimeError):
            setup(root, owner, channel, snapshot)
        (root / "existing").unlink()
    setup(root, owner, channel, snapshot)
    with test.assertRaises(RuntimeError):
        setup(root, owner + 1, channel, snapshot)
    with test.assertRaises(RuntimeError):
        setup(root, owner, channel - 1, snapshot)
    test.assertEqual(get_admins(), {owner})
    test.assertEqual(get_admin_role(owner), "super")
    test.assertIsNone(get_admin_role(owner + 1))
    test.assertEqual(get_config()["channel"]["id"], channel)
    test.assertEqual(get_config()["moderation"]["forum_chat_id"], 0)
    test.assertEqual(get_config()["archive"]["channel_id"], 0)
    test.assertEqual(author.rules(), snapshot["rules"])
    test.assertFalse(list(author.own_plugins(owner, None)))
    test.assertEqual(
        admin.listing("poster", owner, {})["channels"][0]["chat_id"], channel
    )
    test.assertEqual(admin.listing("poster", owner + 1, {})["channels"], [])
    test.assertFalse(storage.SECRETS_PATH.exists())

    app = web.Application()
    admin.setup(app)
    catalog_api.setup(app)
    common.bot = object()
    common.sessions["test"] = (float("inf"), owner, None)
    common.sessions["other"] = (float("inf"), owner + 1, None)

    async def run():
        async with TestClient(
            TestServer(app), headers={"Cookie": "__Host-extera=test"}
        ) as client:
            response = await client.get(
                "/api/admin/users", headers={"Cookie": "__Host-extera=other"}
            )
            test.assertEqual(response.status, 403)
            page = await (await client.get("/api/catalog")).json()
            test.assertEqual(page["counts"], {"plugin": 1, "icon": 1})
            test.assertEqual(
                page["items"][0]["description_nodes"], plugin["description_nodes"]
            )
            data = await (await client.get("/api/catalog/plugin/alpha")).json()
            for field in (
                "version",
                "published_at",
                "updated_at",
                "views",
                "author",
                "cover",
                "usage",
                "usage_nodes",
            ):
                test.assertEqual(data[field], plugin[field])
            entry = await (await client.get("/api/catalog/icon/icons")).json()
            for field in ("cover", "cover_alt", "icon_count"):
                test.assertEqual(entry[field], icon[field])
            audit = await (await client.get("/api/admin/audit")).json()
            if mode == "first":
                test.assertEqual(audit["total"], 0)
                changes = await client.post(
                    "/api/admin/preferences",
                    json={"key": "new_plugins", "enabled": False},
                )
                test.assertEqual(changes.status, 200, await changes.text())
                items = await (await client.get("/api/admin/catalog")).json()
                category = await client.post(
                    "/api/admin/category",
                    json={
                        "id": "alpha",
                        "rev": items["items"][0]["rev"],
                        "categories": ["tools"],
                    },
                )
                test.assertEqual(category.status, 200, await category.text())
                sub = await client.post(
                    "/api/subscriptions", json={"slug": "alpha", "enabled": True}
                )
                test.assertEqual(sub.status, 200, await sub.text())
            else:
                test.assertGreaterEqual(audit["total"], 2)
            test.assertFalse(admin_notification_preferences(owner)["new_plugins"])
            result = await (await client.get("/api/catalog?subscribed=1")).json()
            test.assertEqual(result["total"], 1)
            test.assertEqual(result["items"][0]["categories"], ["tools"])

    asyncio.run(run())


if __name__ == "__main__":
    worker(sys.argv[1])
