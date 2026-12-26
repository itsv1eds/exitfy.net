import asyncio
import re
import sqlite3
import threading
import time
from contextlib import closing

from aiohttp import web

import catalog_api
import common

ALLOWED_EVENTS = frozenset(
    {
        "plugin_open",
        "plugin_tg_click",
        "plugin_share",
        "feed_switch",
        "tab_switch",
        "search",
        "lang_switch",
    }
)
SAFE_TOKEN = re.compile(r"^[a-zA-Z0-9_~:/.-]{1,120}$")
_lock = threading.Lock()
_initialized = False


def _db_path():
    return common.DATA / "web_metrics.sqlite3"


def _connect():
    global _initialized
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5)
    conn.row_factory = sqlite3.Row
    if not _initialized:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                event TEXT NOT NULL,
                target TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_event_target ON events(event, target)"
        )
        conn.commit()
        _initialized = True
    return conn


def record(event: str, target: str = "", source: str = "") -> None:
    if event not in ALLOWED_EVENTS:
        return
    clean_target = target.strip()[:120] if isinstance(target, str) else ""
    clean_source = source.strip()[:40] if isinstance(source, str) else ""
    if clean_target and not SAFE_TOKEN.fullmatch(clean_target):
        clean_target = re.sub(r"[^a-zA-Z0-9_~:/.-]+", "-", clean_target)[:120]
    if clean_source and not SAFE_TOKEN.fullmatch(clean_source):
        clean_source = ""
    now = int(time.time())
    with _lock, closing(_connect()) as conn:
        conn.execute(
            "INSERT INTO events (ts, event, target, source) VALUES (?, ?, ?, ?)",
            (now, event, clean_target, clean_source),
        )
        if now % 50 == 0:
            conn.execute("DELETE FROM events WHERE ts < ?", (now - 30 * 86400,))
        conn.commit()


def summary(days: int = 7) -> dict:
    now = int(time.time())
    since = now - days * 86400
    since_24h = now - 86400
    try:
        with _lock, closing(_connect()) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM events WHERE ts >= ?", (since,)
            ).fetchone()[0]
            last_24h = conn.execute(
                "SELECT COUNT(*) FROM events WHERE ts >= ?", (since_24h,)
            ).fetchone()[0]
            by_event = {
                row["event"]: row["cnt"]
                for row in conn.execute(
                    "SELECT event, COUNT(*) AS cnt FROM events WHERE ts >= ? GROUP BY event ORDER BY cnt DESC",
                    (since,),
                )
            }
            by_source = {
                row["source"]: row["cnt"]
                for row in conn.execute(
                    "SELECT source, COUNT(*) AS cnt FROM events WHERE ts >= ? AND source != '' GROUP BY source ORDER BY cnt DESC LIMIT 8",
                    (since,),
                )
            }
            plugin_rows = conn.execute(
                """
                SELECT
                    target AS slug,
                    SUM(CASE WHEN event = 'plugin_open' THEN 1 ELSE 0 END) AS opens,
                    SUM(CASE WHEN event = 'plugin_tg_click' THEN 1 ELSE 0 END) AS tg_clicks,
                    SUM(CASE WHEN event = 'plugin_share' THEN 1 ELSE 0 END) AS shares,
                    COUNT(*) AS score
                FROM events
                WHERE ts >= ? AND target != '' AND event IN ('plugin_open', 'plugin_tg_click', 'plugin_share')
                GROUP BY target
                ORDER BY opens DESC, tg_clicks DESC, score DESC
                LIMIT 8
                """,
                (since,),
            ).fetchall()
            day_rows = conn.execute(
                """
                SELECT
                    strftime('%Y-%m-%d', ts, 'unixepoch') AS day,
                    SUM(CASE WHEN event = 'plugin_open' THEN 1 ELSE 0 END) AS opens,
                    SUM(CASE WHEN event = 'plugin_tg_click' THEN 1 ELSE 0 END) AS tg_clicks,
                    COUNT(*) AS total
                FROM events
                WHERE ts >= ?
                GROUP BY day
                ORDER BY day ASC
                """,
                (since,),
            ).fetchall()
    except sqlite3.Error:
        return {
            "days": days,
            "total": 0,
            "last_24h": 0,
            "by_event": {},
            "by_source": {},
            "top_plugins": [],
            "daily": [],
        }

    top_plugins = []
    for row in plugin_rows:
        slug = row["slug"]
        top_plugins.append(
            {
                "slug": slug,
                "cover": catalog_api.cover_for(slug),
                "opens": row["opens"],
                "tg_clicks": row["tg_clicks"],
                "shares": row["shares"],
            }
        )
    by_day = {r["day"]: dict(r) for r in day_rows}
    daily = []
    for offset in range(days - 1, -1, -1):
        dstr = time.strftime("%Y-%m-%d", time.gmtime(now - offset * 86400))
        entry = by_day.get(dstr)
        daily.append(
            {
                "day": dstr,
                "opens": int(entry["opens"]) if entry else 0,
                "tg_clicks": int(entry["tg_clicks"]) if entry else 0,
                "total": int(entry["total"]) if entry else 0,
            }
        )
    return {
        "days": days,
        "total": total,
        "last_24h": last_24h,
        "by_event": by_event,
        "by_source": by_source,
        "top_plugins": top_plugins,
        "daily": daily,
    }


def stats_for_slugs(slugs) -> dict[str, dict]:
    clean = [s.strip().lower() for s in slugs if isinstance(s, str) and s.strip()]
    if not clean:
        return {}
    result = {s: {"opens": 0, "tg_clicks": 0, "shares": 0} for s in clean}
    placeholders = ",".join("?" for _ in clean)
    try:
        with _lock, closing(_connect()) as conn:
            rows = conn.execute(
                f"""
                SELECT
                    LOWER(target) AS slug,
                    SUM(CASE WHEN event = 'plugin_open' THEN 1 ELSE 0 END) AS opens,
                    SUM(CASE WHEN event = 'plugin_tg_click' THEN 1 ELSE 0 END) AS tg_clicks,
                    SUM(CASE WHEN event = 'plugin_share' THEN 1 ELSE 0 END) AS shares
                FROM events
                WHERE LOWER(target) IN ({placeholders})
                  AND event IN ('plugin_open', 'plugin_tg_click', 'plugin_share')
                GROUP BY LOWER(target)
                """,
                clean,
            ).fetchall()
        for row in rows:
            result[row["slug"]] = {
                "opens": row["opens"] or 0,
                "tg_clicks": row["tg_clicks"] or 0,
                "shares": row["shares"] or 0,
            }
    except sqlite3.Error:
        pass
    return result


async def track(request: web.Request) -> web.Response:
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    event = data.get("event")
    if event not in ALLOWED_EVENTS:
        raise web.HTTPBadRequest()
    target = data.get("target") or data.get("slug") or ""
    await asyncio.to_thread(
        record, event, target, data.get("source", "")
    )
    return web.json_response({"ok": True})


def setup(app: web.Application) -> None:
    app.router.add_post("/api/metrics", track)
