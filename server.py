import asyncio
import base64
import hashlib
import os
import secrets
import time
from collections import Counter
from urllib.parse import urlencode, urlsplit

import aiohttp
import jwt
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

import catalog_api
import common as c
import iconpacks
import metrics
import og

TRUST_PROXY = web.AppKey("trust_proxy", bool)
PORT = int(os.getenv("PORT", "8174"))
HOST = os.getenv("WEB_HOST", "127.0.0.1")
ORIGIN = os.getenv("WEB_ORIGIN", f"http://127.0.0.1:{PORT}")
ISSUER = "https://oauth.telegram.org"
CALLBACK = ORIGIN + "/auth/callback"
COOKIE = "__Host-extera"
pending = {}
uploads = set()
used = {}
rates = Counter()
minute = 0


@web.middleware
async def protect(req, handler):
    global minute
    try:
        if req.host != urlsplit(ORIGIN).netloc:
            raise web.HTTPForbidden()
        if minute != int(time.time() / 60):
            rates.clear()
            for table in (pending, used, c.sessions):
                for key in list(table):
                    if table[key][0] <= time.time():
                        del table[key]
            minute = int(time.time() / 60)
        if req.path.startswith(("/api/", "/auth/")):
            changing = req.method != "GET"
            peer = (
                req.headers.get("X-Real-IP", req.remote)
                if c.bot or req.app.get(TRUST_PROXY)
                else req.remote
            )
            if not req.path.startswith("/api/packs/"):
                key = (peer, changing)
                rates[key] += 1
                limit = 50 if changing else 240
                if req.app.get(TRUST_PROXY):
                    # Only the read-only stage shares a loopback SNI proxy.
                    limit = 180 if changing else 2400
                if rates[key] > limit:
                    raise web.HTTPTooManyRequests()
            if changing:
                if (
                    req.method != "POST"
                    or req.headers.get("Origin") != ORIGIN
                    or req.headers.get("X-Extera") != "1"
                ):
                    raise web.HTTPForbidden()
                if req.content_type != "multipart/form-data" and (
                    req.content_length is None or req.content_length > 65536
                ):
                    raise web.HTTPBadRequest()
                if req.content_type == "multipart/form-data" and (
                    req.path
                    not in ("/api/author/new", "/api/author/update", "/api/author/edit")
                    or not req.content_length
                    or req.content_length > 152 * 1024**2
                ):
                    raise web.HTTPBadRequest()
        if (
            req.path.startswith("/api/author/")
            and req.content_type == "multipart/form-data"
        ):
            uid = c.require_user(req)
            if uid in uploads or len(uploads) >= 3:
                raise web.HTTPTooManyRequests()
            uploads.add(uid)
            try:
                async with asyncio.timeout(240):
                    res = await handler(req)
            finally:
                uploads.discard(uid)
        else:
            res = await handler(req)
    except web.HTTPRedirection as exc:
        res = exc
    except web.HTTPException as exc:
        msg = (
            exc.text
            if exc.text
            and not exc.text.startswith(str(exc.status))
            and not exc.content_type.startswith("text/html")
            else ""
        )
        res = web.json_response({"error": msg}, status=exc.status)
    except (ValueError, TypeError, KeyError):
        res = web.json_response({"error": "Проверьте данные"}, status=400)
    except Exception as exc:
        print("Request failed", type(exc).__name__)
        res = web.json_response({"error": "Сервис временно недоступен"}, status=503)
    immutable = res.status == 200 and (
        req.path.startswith("/api/packs/") or req.path.startswith("/static/covers/")
    )
    og_image = res.status == 200 and req.path in ("/robots.txt", "/sitemap.xml") or (
        res.status == 200 and req.path.startswith("/og/")
    )
    res.headers.update(
        {
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self' https://web.telegram.org; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Cache-Control": "public, max-age=86400, immutable"
            if immutable
            else "public, max-age=3600"
            if og_image
            else "no-store"
            if not req.path.startswith("/static/")
            else "no-cache",
        }
    )
    return res


def enabled():
    return bool(
        c.bot and ORIGIN.startswith("https://") and os.getenv("TG_CLIENT_SECRET")
    )


async def session(req):
    uid = None
    privileged = False
    if req.cookies.get(COOKIE):
        try:
            uid = c.require_user(req)
            c.require_admin(req, allow_moderator=True)
            privileged = True
        except (web.HTTPUnauthorized, web.HTTPForbidden):
            pass
    return web.json_response(
        dict(
            user=uid,
            admin=privileged,
            moderator=req.get(c.LIMITED, False),
            login=enabled(),
            bot=getattr(c, "bot_username", None),
        )
    )


def issue(req, uid, username, res, *, mini_app=False):
    if type(uid) is not int or uid <= 0:
        raise web.HTTPUnauthorized()
    c.sessions.pop(req.cookies.get(COOKIE), None)
    sid = secrets.token_urlsafe(32)
    c.sessions[sid] = (time.time() + 3600, uid, username)
    res.set_cookie(
        COOKIE,
        sid,
        secure=True,
        httponly=True,
        samesite="None" if mini_app else "Lax",
        max_age=3600,
        path="/",
    )
    return res


async def mini(req):
    if not c.bot or not ORIGIN.startswith("https://"):
        raise web.HTTPForbidden()
    data = safe_parse_webapp_init_data(c.bot.token, (await req.json())["data"])
    if (
        not data.user
        or not -15 <= time.time() - data.auth_date.timestamp() <= 300
        or data.hash in used
    ):
        raise web.HTTPUnauthorized()
    used[data.hash] = (time.time() + 320,)
    return issue(
        req, data.user.id, data.user.username, web.json_response({}), mini_app=True
    )


async def login(req):
    if not enabled():
        raise web.HTTPForbidden()
    state, verifier, nonce = (secrets.token_urlsafe(32) for i in range(3))
    pending[state] = (time.time() + 300, verifier, nonce)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    fields = dict(
        client_id=c.bot.id,
        redirect_uri=CALLBACK,
        response_type="code",
        scope="openid profile",
        state=state,
        code_challenge=challenge,
        code_challenge_method="S256",
        nonce=nonce,
    )
    res = web.json_response({"url": ISSUER + "/auth?" + urlencode(fields)})
    res.set_cookie(
        "__Host-flow",
        state,
        max_age=300,
        secure=True,
        httponly=True,
        samesite="Lax",
        path="/",
    )
    return res


_jwks_cache = (0.0, {})


async def _jwk_for_token(client: aiohttp.ClientSession, token: str):
    global _jwks_cache
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    now = time.time()
    cached_at, keys = _jwks_cache
    if now - cached_at > 600 or (kid and kid not in keys):
        async with client.get(
            ISSUER + "/.well-known/jwks.json", allow_redirects=False
        ) as resp:
            if resp.status != 200:
                raise ValueError(f"jwks_status_{resp.status}")
            body = await resp.json(content_type=None)
        keys = {
            k.get("kid"): jwt.PyJWK.from_dict(k).key
            for k in (body.get("keys") or [])
            if isinstance(k, dict)
        }
        _jwks_cache = (now, keys)
    if kid and kid in keys:
        return keys[kid]
    if len(keys) == 1:
        return next(iter(keys.values()))
    raise ValueError("jwks_kid_not_found")


async def callback(req):
    state = req.query.get("state", "")
    if (
        not enabled()
        or not state
        or state != req.cookies.get("__Host-flow")
        or state not in pending
    ):
        raise web.HTTPUnauthorized()
    expires, verifier, nonce = pending.pop(state)
    if expires < time.time():
        raise web.HTTPUnauthorized()
    headers = {
        "Authorization": aiohttp.encode_basic_auth(
            str(c.bot.id), os.environ["TG_CLIENT_SECRET"]
        )
    }
    fields = dict(
        grant_type="authorization_code",
        code=req.query["code"],
        redirect_uri=CALLBACK,
        client_id=str(c.bot.id),
        code_verifier=verifier,
    )
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10)
        ) as client:
            async with client.post(
                ISSUER + "/token",
                headers=headers,
                data=fields,
                allow_redirects=False,
            ) as response:
                payload = await response.json(content_type=None)
                if response.status != 200 or "id_token" not in payload:
                    print(
                        "OAuth token exchange failed",
                        response.status,
                        payload.get("error") if isinstance(payload, dict) else "",
                    )
                    raise ValueError("token_error")
                token = payload["id_token"]
            key = await _jwk_for_token(client, token)
        data = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=str(c.bot.id),
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub"]},
        )
        if "nonce" in data and data.get("nonce") != nonce:
            raise ValueError("nonce_mismatch")
        raw_id = data.get("id", data.get("sub"))
        uid = int(raw_id) if isinstance(raw_id, (int, str)) and str(raw_id).isdigit() else 0
        if uid <= 0:
            raise ValueError("invalid_uid")
        return issue(
            req, uid, data.get("preferred_username"), web.HTTPFound("/")
        )
    except Exception as exc:
        print("OAuth callback failed", type(exc).__name__, str(exc)[:80])
        raise web.HTTPFound("/?login=failed") from None


async def logout(req):
    c.sessions.pop(req.cookies.get(COOKIE), None)
    res = web.json_response({})
    res.set_cookie(COOKIE, "", max_age=0, secure=True, httponly=True, path="/")
    return res


async def public_rules(req):
    import author

    return web.json_response(await asyncio.to_thread(author.rules))


async def index(req):
    if req.path == "/demo":
        return web.FileResponse(c.ROOT / "static" / "demo.html")
    return await og.index_page(req)


_avatar_cache = {}


async def avatar(req):
    uid = c.require_user(req)
    now = time.time()
    cached = _avatar_cache.get(uid)
    if cached and cached[0] > now:
        if cached[1] is None:
            raise web.HTTPNotFound()
        return web.Response(
            body=cached[1],
            content_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=1800"},
        )
    if not c.bot:
        raise web.HTTPNotFound()
    try:
        photos = await c.bot.get_user_profile_photos(uid, limit=1)
        if not photos or not photos.photos:
            _avatar_cache[uid] = (now + 600, None)
            raise web.HTTPNotFound()
        sizes = photos.photos[0]
        pick = sizes[1] if len(sizes) > 1 else sizes[0]
        tg_file = await c.bot.get_file(pick.file_id)
        buf = await c.bot.download_file(tg_file.file_path)
        raw = buf.read() if hasattr(buf, "read") else bytes(buf)
        _avatar_cache[uid] = (now + 1800, raw)
        if len(_avatar_cache) > 256:
            _avatar_cache.pop(next(iter(_avatar_cache)))
        return web.Response(
            body=raw,
            content_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=1800"},
        )
    except web.HTTPException:
        raise
    except Exception:
        _avatar_cache[uid] = (now + 300, None)
        raise web.HTTPNotFound() from None


async def health(req):
    try:
        from contextlib import closing

        with closing(c.db("catalog")) as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:
        raise web.HTTPServiceUnavailable(text="db_unavailable") from None
    return web.json_response(
        {"ok": True, "bot": bool(c.bot), "ts": int(time.time())},
        headers={"Cache-Control": "no-store"},
    )


def _prune_tmp_media(max_age_days: int = 7, max_bytes: int = 150 * 1024 * 1024) -> int:
    cache_dir = c.DATA / "tmp_media"
    if not cache_dir.is_dir():
        return 0
    now = time.time()
    cutoff = now - max_age_days * 86400
    entries = []
    removed = 0
    for p in cache_dir.iterdir():
        if not p.is_file():
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        if st.st_mtime < cutoff:
            p.unlink(missing_ok=True)
            removed += 1
        else:
            entries.append((st.st_mtime, st.st_size, p))
    total = sum(sz for _, sz, _ in entries)
    if total > max_bytes:
        entries.sort(key=lambda x: x[0])
        for _, sz, p in entries:
            if total <= max_bytes:
                break
            p.unlink(missing_ok=True)
            total -= sz
            removed += 1
    return removed


async def cover_file(req):
    name = req.match_info["name"]
    if not name or "/" in name or "\\" in name or not name.endswith(".webp"):
        raise web.HTTPNotFound()
    for base in (c.DATA / "covers", c.ROOT / "static" / "covers"):
        path = base / name
        if path.is_file():
            return web.FileResponse(
                path, headers={"Cache-Control": "public, max-age=604800"}
            )
    raise web.HTTPNotFound()


def app():
    import admin
    import author
    import groups

    site = web.Application(middlewares=[protect], client_max_size=152 * 1024**2)
    site.add_routes(
        [
            web.get("/", index),
            web.get("/health", health),
            web.get("/demo", index),
            web.get("/api/session", session),
            web.get("/api/avatar", avatar),
            web.get("/api/rules", public_rules),
            web.post("/api/login", login),
            web.post("/api/mini", mini),
            web.get("/auth/callback", callback),
            web.post("/api/logout", logout),
            web.get("/static/covers/{name}", cover_file),
            web.static("/static", c.ROOT / "static"),
        ]
    )
    for module in (catalog_api, iconpacks, metrics, og, author, admin, groups):
        module.setup(site)
    return site


async def integrated():
    if not ORIGIN.startswith("https://") or urlsplit(ORIGIN).path:
        raise ValueError("Set WEB_ORIGIN to your HTTPS origin")
    os.chdir(c.REPO)
    import main

    old_start, old_stop = main.on_startup, main.on_shutdown
    runner = web.AppRunner(app(), access_log=None)
    cover_task = None

    async def _cover_loop(bot):
        import covers

        await asyncio.sleep(5)
        tick = 0
        while True:
            try:
                saved = await covers.sync_live_covers(bot, limit=40)
                if saved:
                    print(f"Synced {saved} new plugin covers")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print("Cover sync failed:", type(exc).__name__, exc)
            if tick % 6 == 0:
                try:
                    await iconpacks.run()
                    catalog_api.invalidate_cache()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    print("Iconpacks sync failed:", type(exc).__name__, exc)
                try:
                    await asyncio.to_thread(_prune_tmp_media)
                except Exception:
                    pass
            tick += 1
            await asyncio.sleep(300)

    async def _on_published(bot_obj, entry):
        import covers

        catalog_api.invalidate_cache()
        try:
            saved = await covers.sync_live_covers(bot_obj, limit=5)
            if saved:
                print(f"Synced {saved} cover(s) right after publish")
        except Exception as exc:
            print("Instant cover sync failed:", type(exc).__name__, exc)
        catalog_api.invalidate_cache()

    async def start(bot):
        nonlocal cover_task
        await old_start(bot)
        c.bot = bot
        try:
            c.bot_username = (await bot.get_me()).username
        except Exception:
            c.bot_username = None
        from bot.services.request_publication import register_post_publish_hook

        register_post_publish_hook(_on_published)
        await runner.setup()
        await web.TCPSite(runner, HOST, PORT).start()
        cover_task = asyncio.create_task(_cover_loop(bot))

    async def stop(bot):
        if cover_task:
            cover_task.cancel()
        await runner.cleanup()
        await old_stop(bot)

    main.on_startup, main.on_shutdown = start, stop
    await main.main()


if __name__ == "__main__":
    if os.getenv("WEB_WITH_BOT") == "1":
        asyncio.run(integrated())
    else:
        web.run_app(app(), host="127.0.0.1", port=PORT, access_log=None)
