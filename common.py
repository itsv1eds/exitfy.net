import os
import sqlite3
import sys
import time
from pathlib import Path

from aiohttp import web

ROOT = Path(__file__).resolve().parent
REPO = Path(os.getenv("BOT_ROOT", ROOT.parent / "exteraPluginsRobot")).resolve()
sys.path.append(str(REPO))
DATA = Path(os.environ.setdefault("DATA_DIR", str(REPO / "data"))).resolve()
os.environ.setdefault("SQLITE_PATH", str(DATA / "storage.sqlite3"))
LIMITED = web.RequestKey("limited", bool)
USERNAME = web.RequestKey("username", str)
sessions = {}
bot = None


def db(name):
    if name not in ("storage", "admin", "catalog", "audit", "archive", "history"):
        raise ValueError
    if name == "storage":
        name = "admin"
    path = DATA / f"{name}.sqlite3"
    if name in {"catalog", "admin"}:
        from core.storage_layout import ADMIN_SQLITE_PATH, CATALOG_SQLITE_PATH

        path = ADMIN_SQLITE_PATH if name == "admin" else CATALOG_SQLITE_PATH
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    conn.row_factory = sqlite3.Row
    return conn


def live():
    if bot is None or os.getenv("WEB_WRITE") != "1":
        raise web.HTTPForbidden(text="Доступно только при подключении к боту")


def bot_instance():
    live()
    return bot


def require_user(request):
    session = sessions.get(request.cookies.get("__Host-extera"))
    if not session or session[0] <= time.time():
        raise web.HTTPUnauthorized()
    _, uid, request[USERNAME] = session
    from core.user_store import is_user_banned

    if is_user_banned(uid):
        raise web.HTTPForbidden()
    return uid


def require_admin(request, *, allow_moderator=False):
    uid = require_user(request)
    from bot.cache import get_admin_role

    role = get_admin_role(uid)
    request[LIMITED] = role == "admin"
    if role != "super" and not (allow_moderator and role == "admin"):
        raise web.HTTPForbidden()
    return uid
