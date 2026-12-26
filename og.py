import asyncio
import colorsys
import html
import io
import json
import math
import random
import re
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from aiohttp import web
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import catalog_api
import common
from bot.texts import t
from core.categories import CATEGORY_KEYS

WIDTH = 1200
HEIGHT = 630
HUES = (221, 267, 20, 337, 181, 206, 42)
CACHE_LIMIT = 512

_img_cache: OrderedDict[str, bytes] = OrderedDict()
_img_lock = threading.Lock()
_html_cache = (None, "")
_fonts: dict[tuple[str, int, int], ImageFont.FreeTypeFont] = {}

_CYRILLIC = re.compile(r"([\u0400-\u052f\u2116]+)")


def _shade(slug: str) -> int:
    return sum(ord(ch) for ch in slug) % len(HUES)


def _hsl(h: float, s: float, l: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, l / 100.0, s / 100.0)
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def _font(script: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    key = (script, size, weight)
    cached = _fonts.get(key)
    if cached is not None:
        return cached
    filename = (
        "onest-cyrillic-wght-normal.woff2"
        if script == "cyr"
        else "onest-latin-wght-normal.woff2"
    )
    path = common.ROOT / "static" / "dist" / filename
    try:
        font = ImageFont.truetype(str(path), size)
        try:
            font.set_variation_by_axes([weight])
        except Exception:
            pass
    except OSError:
        font = ImageFont.load_default(size=size)
    _fonts[key] = font
    return font


def _runs(text: str):
    parts = _CYRILLIC.split(text)
    for part in parts:
        if not part:
            continue
        yield ("cyr" if _CYRILLIC.fullmatch(part) else "lat", part)


def _measure(text: str, size: int, weight: int) -> float:
    total = 0.0
    for script, part in _runs(text):
        font = _font(script, size, weight)
        total += font.getlength(part)
    return total


def _draw_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[float, float],
    text: str,
    size: int,
    weight: int,
    fill: tuple[int, ...],
    *,
    anchor: str = "la",
) -> float:
    x, y = pos
    for script, part in _runs(text):
        font = _font(script, size, weight)
        draw.text((x, y), part, font=font, fill=fill, anchor=anchor)
        x += font.getlength(part)
    return x - pos[0]


def _wrap(text: str, size: int, weight: int, max_width: int, max_lines: int) -> list[str]:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    words = cleaned.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        if _measure(candidate, size, weight) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            if len(lines) >= max_lines:
                break
            current = word
        else:
            cut = word
            while len(cut) > 1 and _measure(cut + "…", size, weight) > max_width:
                cut = cut[:-1]
            lines.append(cut + "…")
            if len(lines) >= max_lines:
                current = ""
                break
            current = ""
    if current and len(lines) < max_lines:
        lines.append(current)
    elif current and lines:
        last = lines[-1]
        while len(last) > 1 and _measure(last + "…", size, weight) > max_width:
            last = last[:-1].rstrip()
        if not last.endswith("…"):
            lines[-1] = last.rstrip(".,;: ") + "…"
    return lines


@lru_cache(maxsize=16)
def _squircle_mask(size: int, n: float = 4.6) -> Image.Image:
    hi = size * 2
    r = (hi - 1) / 2.0
    cx = cy = r
    pts = []
    steps = 360
    exp = 2.0 / n
    for i in range(steps):
        t_ang = 2.0 * math.pi * i / steps
        ct = math.cos(t_ang)
        st = math.sin(t_ang)
        x = cx + r * math.copysign(abs(ct) ** exp, ct)
        y = cy + r * math.copysign(abs(st) ** exp, st)
        pts.append((x, y))
    mask_hi = Image.new("L", (hi, hi), 0)
    ImageDraw.Draw(mask_hi).polygon(pts, fill=255)
    return mask_hi.resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=16)
def _squircle_rim(size: int, stroke: int = 2) -> Image.Image:
    outer = _squircle_mask(size)
    inner_sz = max(4, size - stroke * 2)
    inner = _squircle_mask(inner_sz)
    ring = Image.new("L", (size, size), 0)
    ring.paste(outer, (0, 0))
    inner_canvas = Image.new("L", (size, size), 0)
    inner_canvas.paste(inner, (stroke, stroke))
    ring_bytes = bytes(max(0, a - b) for a, b in zip(ring.tobytes(), inner_canvas.tobytes()))
    ring = Image.frombytes("L", (size, size), ring_bytes)
    rim = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    alpha_rows = bytearray(size * size)
    rbytes = ring.tobytes()
    for y in range(size):
        fac = 0.24 - 0.18 * (y / max(1, size - 1))
        row_off = y * size
        for x in range(size):
            v = rbytes[row_off + x]
            if v:
                alpha_rows[row_off + x] = int(v * fac)
    rim.putalpha(Image.frombytes("L", (size, size), bytes(alpha_rows)))
    return rim


@lru_cache(maxsize=1)
def _grain_tile(tile_size: int = 256) -> Image.Image:
    rng = random.Random(42079)
    buf = bytearray(tile_size * tile_size * 4)
    for i in range(0, len(buf), 4):
        v = 128 + rng.randint(-28, 28)
        buf[i] = v
        buf[i + 1] = v
        buf[i + 2] = v
        buf[i + 3] = 8
    return Image.frombytes("RGBA", (tile_size, tile_size), bytes(buf))


def _apply_grain(img: Image.Image) -> None:
    tile = _grain_tile()
    tw, th = tile.size
    w, h = img.size
    for y in range(0, h, th):
        for x in range(0, w, tw):
            img.alpha_composite(tile, (x, y))


def _editorial_background(
    width: int,
    height: int,
    hue: int,
    *,
    dark_variant: bool = False,
    center: tuple[float, float] = (0.24, 0.46),
    right_scrim: bool = False,
) -> Image.Image:
    sw = 240
    sh = max(64, int(round(sw * height / width)))
    cx, cy = sw * center[0], sh * center[1]
    rx, ry = sw * 0.72, sh * 0.88
    cx2, cy2 = sw * 0.92, sh * 0.14
    if dark_variant:
        c0 = _hsl(hue, 64, 40)
        c1 = _hsl(hue, 52, 22)
        c2 = _hsl(hue + 8, 32, 9)
    else:
        c0 = _hsl(hue, 72, 46)
        c1 = _hsl(hue, 56, 26)
        c2 = _hsl(hue + 8, 34, 10)
    c_cool = _hsl(hue + 38, 42, 20)
    buf = bytearray(sw * sh * 3)
    idx = 0
    for y in range(sh):
        yn = y / max(1, sh - 1)
        dy = (y - cy) / ry
        dy2 = dy * dy
        dyc = (y - cy2) / (sh * 0.75)
        dyc2 = dyc * dyc
        vig = max(0.0, (yn - 0.54) / 0.46) * 0.36
        for x in range(sw):
            xn = x / max(1, sw - 1)
            dx = (x - cx) / rx
            d = min(1.0, math.sqrt(dx * dx + dy2))
            if d < 0.58:
                k = (d / 0.58) ** 1.15
                r = c0[0] + (c1[0] - c0[0]) * k
                g = c0[1] + (c1[1] - c0[1]) * k
                b = c0[2] + (c1[2] - c0[2]) * k
            else:
                k = (d - 0.58) / 0.42
                r = c1[0] + (c2[0] - c1[0]) * k
                g = c1[1] + (c2[1] - c1[1]) * k
                b = c1[2] + (c2[2] - c1[2]) * k
            dxc = (x - cx2) / (sw * 0.65)
            dc = min(1.0, math.sqrt(dxc * dxc + dyc2))
            glow = ((1.0 - dc) ** 2) * 0.24
            r = r * (1.0 - glow) + c_cool[0] * glow
            g = g * (1.0 - glow) + c_cool[1] * glow
            b = b * (1.0 - glow) + c_cool[2] * glow
            if right_scrim and xn > 0.18:
                rt = min(1.0, (xn - 0.18) / 0.58)
                rk = (rt * rt * rt * (rt * (rt * 6.0 - 15.0) + 10.0)) * 0.42
                r = r * (1.0 - rk) + 14 * rk
                g = g * (1.0 - rk) + 13 * rk
                b = b * (1.0 - rk) + 20 * rk
            if vig > 0.0:
                r *= 1.0 - vig
                g *= 1.0 - vig
                b *= 1.0 - vig
            buf[idx] = max(0, min(255, int(r)))
            buf[idx + 1] = max(0, min(255, int(g)))
            buf[idx + 2] = max(0, min(255, int(b)))
            idx += 3
    bg = Image.frombytes("RGB", (sw, sh), bytes(buf))
    out = bg.resize((width, height), Image.Resampling.BICUBIC).convert("RGBA")
    _apply_grain(out)
    return out


@lru_cache(maxsize=1)
def _gift_backdrops() -> list[tuple[str, tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]]:
    path = common.ROOT / "static" / "gift-backdrops.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for row in raw:
        if not isinstance(row, list) or len(row) < 5:
            continue
        def _rgb(h):
            h = str(h).lstrip("#")
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        try:
            out.append((str(row[0]), _rgb(row[1]), _rgb(row[2]), _rgb(row[3]), _rgb(row[4])))
        except ValueError:
            continue
    return out


def _gift_hash(slug: str) -> int:
    h = 2166136261
    for ch in "gift-v3:" + (slug or ""):
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def _gift_colors(slug: str, is_pack: bool = False):
    backdrops = _gift_backdrops()
    if backdrops and not is_pack:
        _, c_center, c_edge, c_pat, c_txt = backdrops[_gift_hash(slug) % len(backdrops)]
        return c_center, c_edge, c_pat, c_txt
    hue = 267 if is_pack else HUES[_shade(slug)]
    return (
        _hsl(hue, 72, 48),
        _hsl(hue + 6, 56, 22),
        _hsl(hue, 60, 14),
        _hsl(hue, 78, 84),
    )


@lru_cache(maxsize=16)
def _motif_stamp(category: str) -> Image.Image | None:
    clean = category if category in CATEGORY_KEYS else "plugin"
    path = common.ROOT / "static" / "art" / "motifs" / f"{clean}.png"
    if not path.is_file():
        path = common.ROOT / "static" / "art" / "motifs" / "plugin.png"
    if not path.is_file():
        return None
    try:
        with Image.open(path) as im:
            return im.convert("RGBA")
    except OSError:
        return None


def _draw_category_motifs(
    img: Image.Image,
    slug: str,
    category: str,
    pattern_rgb: tuple[int, int, int],
    *,
    center: tuple[float, float],
    inner_r: float,
    outer_r: float,
    scale: int = 2,
    skip_right_x: int = 0,
) -> None:
    stamp = _motif_stamp(category)
    if stamp is None:
        return
    alpha_ch = stamp.getchannel("A")
    colored = Image.new("RGBA", stamp.size, (*pattern_rgb, 255))
    colored.putalpha(alpha_ch)
    seed = _gift_hash(slug)
    w, h = img.size
    cx, cy = w * center[0], h * center[1]
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    step_x = 74 * scale
    step_y = 66 * scale
    cols = int(w // step_x) + 2
    rows = int(h // step_y) + 2
    for row in range(rows):
        for col in range(cols):
            px = int(col * step_x + (row % 2) * (step_x * 0.5))
            py = int(row * step_y + 18 * scale)
            dist = math.hypot(px - cx, py - cy)
            if dist < inner_r or dist > outer_r:
                continue
            fade = 1.0
            if skip_right_x:
                fade_start = skip_right_x * 0.68
                fade_end = skip_right_x * 1.18
                if px >= fade_end:
                    continue
                if px > fade_start:
                    ft = (px - fade_start) / max(1.0, fade_end - fade_start)
                    fade = 1.0 - (ft * ft * (3.0 - 2.0 * ft))
            sz = int((18 + ((seed + row * 7 + col * 11) % 14)) * scale)
            angle = ((seed + row * 23 + col * 47) % 56) - 28
            icon_im = colored.resize((sz, sz), Image.Resampling.LANCZOS).rotate(
                angle, resample=Image.Resampling.BICUBIC, expand=True
            )
            alpha_mul = 0.34 * fade
            a = icon_im.getchannel("A").point(lambda v: int(v * alpha_mul))
            icon_im.putalpha(a)
            overlay.alpha_composite(
                icon_im, (px - icon_im.width // 2, py - icon_im.height // 2)
            )
    img.alpha_composite(overlay)


@lru_cache(maxsize=128)
def _gift_background_cached(
    width: int,
    height: int,
    c_center: tuple[int, int, int],
    c_edge: tuple[int, int, int],
    center: tuple[float, float],
    right_scrim: bool,
) -> Image.Image:
    sw = 240
    sh = max(64, int(round(sw * height / width)))
    cx, cy = sw * center[0], sh * center[1]
    rx, ry = sw * 0.78, sh * 0.92
    buf = bytearray(sw * sh * 3)
    idx = 0
    for y in range(sh):
        yn = y / max(1, sh - 1)
        dy = (y - cy) / ry
        dy2 = dy * dy
        vig = max(0.0, (yn - 0.52) / 0.48) * 0.34
        for x in range(sw):
            xn = x / max(1, sw - 1)
            dx = (x - cx) / rx
            d = min(1.0, math.sqrt(dx * dx + dy2))
            k = d ** 1.15
            r = c_center[0] + (c_edge[0] - c_center[0]) * k
            g = c_center[1] + (c_edge[1] - c_center[1]) * k
            b = c_center[2] + (c_edge[2] - c_center[2]) * k
            if right_scrim and xn > 0.18:
                rt = min(1.0, (xn - 0.18) / 0.58)
                rk = (rt * rt * rt * (rt * (rt * 6.0 - 15.0) + 10.0)) * 0.44
                r = r * (1.0 - rk) + 12 * rk
                g = g * (1.0 - rk) + 11 * rk
                b = b * (1.0 - rk) + 18 * rk
            if vig > 0.0:
                r *= 1.0 - vig
                g *= 1.0 - vig
                b *= 1.0 - vig
            buf[idx] = max(0, min(255, int(r)))
            buf[idx + 1] = max(0, min(255, int(g)))
            buf[idx + 2] = max(0, min(255, int(b)))
            idx += 3
    bg = Image.frombytes("RGB", (sw, sh), bytes(buf))
    out = bg.resize((width, height), Image.Resampling.BICUBIC).convert("RGBA")
    _apply_grain(out)
    return out


def _gift_background(
    width: int,
    height: int,
    c_center: tuple[int, int, int],
    c_edge: tuple[int, int, int],
    *,
    center: tuple[float, float] = (0.24, 0.46),
    right_scrim: bool = False,
) -> Image.Image:
    return _gift_background_cached(
        width, height, c_center, c_edge, center, right_scrim
    ).copy()


def _radial_background(hue: int, dark_variant: bool = False) -> Image.Image:
    return _editorial_background(WIDTH, HEIGHT, hue, dark_variant=dark_variant)


def _compose_squircle_shadow(
    canvas: Image.Image,
    pos: tuple[int, int],
    size: int,
    hue: int,
    scale: int = 2,
) -> None:
    mask = _squircle_mask(size)
    tint = _hsl(hue, 45, 5)
    layers = (
        (0, 12 * scale, 40 * scale, 84),
        (0, 20 * scale, 18 * scale, 98),
        (0, 5 * scale, 7 * scale, 64),
    )
    for ox, oy, blur, alpha in layers:
        pad = blur * 2 + 8
        box = size + pad * 2
        sh = Image.new("RGBA", (box, box), (0, 0, 0, 0))
        solid = Image.new("RGBA", (size, size), (*tint, alpha))
        sh.paste(solid, (pad, pad), mask)
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        canvas.alpha_composite(sh, (pos[0] + ox - pad, pos[1] + oy - pad))


def _rounded_image(
    src: Image.Image,
    size: int,
    *,
    is_pack: bool = False,
    scale: int = 2,
) -> Image.Image:
    im = src.convert("RGBA")
    if is_pack:
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
        return out
    fitted = ImageOps.fit(im, (size, size), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    mask = _squircle_mask(size)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(fitted, (0, 0), mask)
    return out


def _draw_fallback_emblem(
    size: int,
    c_center: tuple[int, int, int],
    c_edge: tuple[int, int, int],
) -> Image.Image:
    grad = Image.new("RGBA", (64, 64))
    gbuf = bytearray(64 * 64 * 4)
    idx = 0
    for y in range(64):
        for x in range(64):
            k = (x + y) / 126.0
            r = int(c_center[0] + (c_edge[0] - c_center[0]) * k)
            g = int(c_center[1] + (c_edge[1] - c_center[1]) * k)
            b = int(c_center[2] + (c_edge[2] - c_center[2]) * k)
            gbuf[idx] = min(255, int(r * 0.86 + 34))
            gbuf[idx + 1] = min(255, int(g * 0.86 + 34))
            gbuf[idx + 2] = min(255, int(b * 0.86 + 34))
            gbuf[idx + 3] = 255
            idx += 4
    grad = Image.frombytes("RGBA", (64, 64), bytes(gbuf)).resize(
        (size, size), Image.Resampling.BICUBIC
    )
    badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    badge.paste(grad, (0, 0), _squircle_mask(size))
    filled_path = common.ROOT / "static" / "art" / "motifs" / "plugin-filled.png"
    stamp = None
    if filled_path.is_file():
        try:
            with Image.open(filled_path) as im:
                stamp = im.convert("RGBA")
        except OSError:
            stamp = None
    if stamp is None:
        stamp = _motif_stamp("plugin")
    if stamp is not None:
        icon_sz = int(size * 0.56)
        resized = stamp.resize((icon_sz, icon_sz), Image.Resampling.LANCZOS)
        white = Image.new("RGBA", (icon_sz, icon_sz), (255, 255, 255, 255))
        a = resized.getchannel("A").point(lambda v: int(v * 0.94))
        white.putalpha(a)
        off = (size - icon_sz) // 2
        badge.alpha_composite(white, (off, off))
    return badge


def _cover_path(item: dict) -> Path | None:
    cover = item.get("cover") or ""
    if re.fullmatch(r"/static/covers/[0-9a-f]{64}\.webp", cover):
        name = Path(cover).name
        for base in (common.DATA / "covers", common.ROOT / "static" / "covers"):
            path = base / name
            if path.is_file():
                return path
        return None
    if re.fullmatch(r"/api/packs/[0-9a-f]{64}\.png", cover):
        name = Path(cover).name
        for base in (common.DATA / "packs", common.ROOT / ".icon-cache" / "packs"):
            path = base / name
            if path.is_file():
                return path
        return None
    return None


def _short_version(value: str) -> str:
    first = (value or "").splitlines()[0] if value else ""
    first = re.sub(r"^plugin version:\s*", "", first, flags=re.I)
    first = re.sub(r"^v(?=\d)", "", first, flags=re.I)
    return first.strip()


def _format_views(views) -> str:
    if type(views) is not int:
        return ""
    return f"{views:,}".replace(",", " ")


def _detect_lang(request: web.Request) -> str:
    q = (request.query.get("lang") or "").lower()
    if q in ("ru", "en"):
        return q
    header = (request.headers.get("Accept-Language") or "").lower()
    if not header:
        return "ru"
    for part in header.split(","):
        code = part.split(";")[0].strip().split("-")[0]
        if code in ("ru", "uk", "be", "kk"):
            return "ru"
        if code == "en":
            return "en"
    return "en"


def _encode_image(img: Image.Image, fmt: str = "jpg") -> bytes:
    out = io.BytesIO()
    rgb = img.convert("RGB")
    if fmt == "jpg":
        rgb.save(out, format="JPEG", quality=90, subsampling=0)
    else:
        rgb.save(out, format="PNG", compress_level=1)
    return out.getvalue()


def render_item_thumb(item: dict, lang: str = "ru", fmt: str = "jpg") -> bytes:
    slug = item.get("slug") or item.get("key") or "plugin"
    is_pack = item.get("type") == "icon"
    c_center, c_edge, c_pat, _ = _gift_colors(slug, is_pack=is_pack)
    cats = item.get("categories") or []
    cat_key = cats[0] if (not is_pack and cats) else "plugin"

    scale = 1
    size = 512
    img = _gift_background(
        size, size, c_center, c_edge, center=(0.5, 0.44)
    )
    if not is_pack:
        _draw_category_motifs(
            img,
            slug,
            cat_key,
            c_pat,
            center=(0.5, 0.48),
            inner_r=172,
            outer_r=360,
            scale=scale,
        )

    icon_size = 312
    ix = (size - icon_size) // 2
    iy = (size - icon_size) // 2

    cover_file = _cover_path(item)
    if cover_file:
        try:
            with Image.open(cover_file) as opened:
                badge = _rounded_image(opened, icon_size, is_pack=is_pack, scale=scale)
        except OSError:
            badge = _draw_fallback_emblem(icon_size, c_center, c_edge)
    else:
        badge = _draw_fallback_emblem(icon_size, c_center, c_edge)
    img.alpha_composite(badge, (ix, iy))
    return _encode_image(img, fmt)


def render_item_card(item: dict, lang: str = "ru", fmt: str = "jpg") -> bytes:
    slug = item.get("slug") or item.get("key") or "plugin"
    is_pack = item.get("type") == "icon"
    c_center, c_edge, c_pat, c_txt = _gift_colors(slug, is_pack=is_pack)
    en = lang == "en"
    cats = item.get("categories") or []
    cat_key = cats[0] if (not is_pack and cats) else "plugin"

    S = 1
    W, H = WIDTH, HEIGHT
    img = _gift_background(
        W,
        H,
        c_center,
        c_edge,
        center=(0.24, 0.46),
        right_scrim=True,
    )
    if not is_pack:
        _draw_category_motifs(
            img,
            slug,
            cat_key,
            c_pat,
            center=(0.21, 0.50),
            inner_r=168 * S,
            outer_r=430 * S,
            scale=S,
            skip_right_x=455 * S,
        )

    icon_size = 296 * S
    ix, iy = 92 * S, (H - icon_size) // 2

    cover_file = _cover_path(item)
    if cover_file:
        try:
            with Image.open(cover_file) as opened:
                badge = _rounded_image(opened, icon_size, is_pack=is_pack, scale=S)
        except OSError:
            badge = _draw_fallback_emblem(icon_size, c_center, c_edge)
    else:
        badge = _draw_fallback_emblem(icon_size, c_center, c_edge)
    img.alpha_composite(badge, (ix, iy))

    draw = ImageDraw.Draw(img)
    tx = 468 * S
    max_w = 656 * S

    badge_text = (
        ("Icon Pack" if en else "Иконпак")
        if is_pack
        else ("Plugin" if en else "Плагин")
    )
    if not is_pack and cats and cats[0] in CATEGORY_KEYS:
        cat_label = t(f"category_{cats[0]}_label_btn", "en" if en else "ru")
        if cat_label:
            badge_text = f"{'Plugin' if en else 'Плагин'} · {cat_label}"
    elif is_pack and item.get("icon_count"):
        badge_text = (
            f"Icon Pack · {item['icon_count']} icons"
            if en
            else f"Иконпак · {item['icon_count']} иконок"
        )

    name = item.get("name") or slug
    title_size = 56 * S
    title_lines = _wrap(name, title_size, 700, max_w, 2)
    if len(title_lines) > 1 and max(_measure(ln, title_size, 700) for ln in title_lines) > max_w * 0.92:
        title_size = 48 * S
        title_lines = _wrap(name, title_size, 700, max_w, 2)
    line_step = int(title_size * 1.12)

    pill_h = 38 * S
    gap_pill_title = 24 * S
    title_block_h = title_size + line_step * (len(title_lines) - 1)
    gap_title_meta = 22 * S
    meta_h = 30 * S
    gap_meta_div = 30 * S
    gap_div_foot = 30 * S
    foot_h = 22 * S
    total_h = (
        pill_h
        + gap_pill_title
        + title_block_h
        + gap_title_meta
        + meta_h
        + gap_meta_div
        + gap_div_foot
        + foot_h
    )
    pill_y = (H - total_h) // 2

    bw = int(_measure(badge_text, 19 * S, 600)) + 44 * S
    pill_w = min(bw, max_w)
    pill_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pill_layer)
    pdraw.rounded_rectangle(
        (tx, pill_y, tx + pill_w, pill_y + pill_h),
        radius=pill_h // 2,
        fill=(255, 255, 255, 26),
        outline=(255, 255, 255, 38),
        width=S,
    )
    dot_r = 4 * S
    dot_cx = tx + 18 * S
    dot_cy = pill_y + pill_h // 2
    pdraw.ellipse(
        (dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r),
        fill=(*c_txt, 255),
    )
    img.alpha_composite(pill_layer)
    draw = ImageDraw.Draw(img)
    _draw_text(
        draw,
        (tx + 30 * S, pill_y + 25 * S),
        badge_text,
        19 * S,
        600,
        (240, 234, 252, 245),
        anchor="ls",
    )

    y_base = pill_y + pill_h + gap_pill_title + int(title_size * 0.84)
    for line in title_lines:
        _draw_text(draw, (tx, y_base), line, title_size, 700, (255, 255, 255, 255), anchor="ls")
        y_base += line_step

    ver = _short_version(item.get("version") or "")
    author = (item.get("author") or "").split("|")[0].strip()
    meta_y = pill_y + pill_h + gap_pill_title + title_block_h + gap_title_meta + 22 * S
    mx = tx
    if ver:
        v_txt = f"v{ver}"
        vw = int(_measure(v_txt, 19 * S, 600)) + 20 * S
        vh = 30 * S
        v_top = meta_y - 22 * S
        v_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(v_layer).rounded_rectangle(
            (mx, v_top, mx + vw, v_top + vh),
            radius=9 * S,
            fill=(255, 255, 255, 30),
        )
        img.alpha_composite(v_layer)
        draw = ImageDraw.Draw(img)
        _draw_text(draw, (mx + 10 * S, meta_y), v_txt, 19 * S, 600, (245, 242, 252, 245), anchor="ls")
        mx += vw + 14 * S
    rest_meta = []
    if author:
        rest_meta.append(author)
    if item.get("min_version"):
        mv = str(item["min_version"]).strip().rstrip("+")
        rest_meta.append(f"exteraGram {mv}+")
    if rest_meta:
        meta_line = _wrap(" · ".join(rest_meta), 22 * S, 500, max(120 * S, tx + max_w - mx), 1)[0]
        _draw_text(draw, (mx, meta_y), meta_line, 22 * S, 500, (214, 208, 232, 226), anchor="ls")

    div_y = meta_y + 8 * S + gap_meta_div
    div_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(div_layer).line(
        [(tx, div_y), (tx + max_w, div_y)], fill=(255, 255, 255, 28), width=S
    )
    img.alpha_composite(div_layer)
    draw = ImageDraw.Draw(img)

    footer_y = div_y + gap_div_foot + 14 * S
    brand_col = (*c_txt, 255)
    bw_host = _draw_text(draw, (tx, footer_y), "exitfy.net", 22 * S, 650, brand_col, anchor="ls")
    _draw_text(
        draw,
        (tx + bw_host + 12 * S, footer_y),
        "·  exteraGram Utilities",
        21 * S,
        450,
        (206, 200, 222, 188),
        anchor="ls",
    )
    views_text = _format_views(item.get("views"))
    if views_text:
        label = views_text + (" views" if en else " просм.")
        vw = _measure(label, 20 * S, 500)
        _draw_text(
            draw,
            (tx + max_w - vw, footer_y),
            label,
            20 * S,
            500,
            (206, 200, 222, 188),
            anchor="ls",
        )

    return _encode_image(img, fmt)


SITE_BANNER = common.ROOT / "static" / "art" / "og-site.jpg"


def render_site_card(counts: dict | None = None) -> bytes:
    if SITE_BANNER.is_file():
        with Image.open(SITE_BANNER) as im:
            out = io.BytesIO()
            im.convert("RGB").save(out, format="PNG", optimize=True)
            return out.getvalue()
    img = _radial_background(267, dark_variant=True)
    draw = ImageDraw.Draw(img)

    panel = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(panel)
    pdraw.rounded_rectangle(
        (86, 86, 1114, 544),
        radius=38,
        fill=(18, 15, 28, 186),
        outline=(255, 255, 255, 36),
        width=2,
    )
    tx = 324
    stats = ""
    if counts:
        p_count = counts.get("plugin", 0)
        i_count = counts.get("icon", 0)
        stats = f"{p_count} плагинов  ·  {i_count} иконпаков"
        sw = int(_measure(stats, 25, 600)) + 44
        pdraw.rounded_rectangle(
            (tx, 316, tx + sw, 368),
            radius=26,
            fill=(161, 138, 245, 48),
            outline=(188, 169, 255, 110),
            width=1,
        )
    img.alpha_composite(panel)

    badge = _draw_fallback_emblem(136, (161, 138, 245))
    img.alpha_composite(badge, (144, 156))

    draw = ImageDraw.Draw(img)
    _draw_text(draw, (tx, 160), "exteraGram Utilities", 62, 700, (255, 255, 255, 255))
    _draw_text(
        draw,
        (tx, 242),
        "Каталог плагинов и иконпаков для exteraGram",
        30,
        450,
        (225, 220, 240, 235),
    )

    if stats:
        _draw_text(draw, (tx + 22, 327), stats, 25, 600, (232, 220, 255, 255))

    _draw_text(draw, (144, 464), "exitfy.net", 28, 650, (188, 169, 255, 255))
    _draw_text(
        draw,
        (144 + int(_measure("exitfy.net", 28, 650)) + 16, 464),
        "·  Открыть в браузере или Telegram Mini App",
        26,
        450,
        (178, 174, 196, 225),
    )

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def _cached_png(cache_key: str, builder) -> bytes:
    with _img_lock:
        cached = _img_cache.get(cache_key)
        if cached is not None:
            _img_cache.move_to_end(cache_key)
            return cached
    data = builder()
    with _img_lock:
        _img_cache[cache_key] = data
        _img_cache.move_to_end(cache_key)
        while len(_img_cache) > CACHE_LIMIT:
            _img_cache.popitem(last=False)
    return data


def _base_html() -> str:
    global _html_cache
    path = common.ROOT / "static" / "index.html"
    mtime = path.stat().st_mtime_ns
    if _html_cache[0] != mtime:
        _html_cache = (mtime, path.read_text(encoding="utf-8"))
    return _html_cache[1]


def _inject_meta(
    origin: str,
    *,
    title: str,
    description: str,
    url: str,
    image_url: str,
    image_type: str = "image/png",
    image_width: int = 1200,
    image_height: int = 630,
    twitter_card: str = "summary_large_image",
    lang: str = "ru",
) -> str:
    esc = lambda s: html.escape(s, quote=True)
    tags = "\n    ".join(
        [
            f'<meta name="description" content="{esc(description)}" />',
            f'<link rel="canonical" href="{esc(url)}" />',
            '<meta property="og:site_name" content="exteraGram Utilities" />',
            '<meta property="og:type" content="website" />',
            f'<meta property="og:url" content="{esc(url)}" />',
            f'<meta property="og:title" content="{esc(title)}" />',
            f'<meta property="og:description" content="{esc(description)}" />',
            f'<meta property="og:image" content="{esc(image_url)}" />',
            f'<meta property="og:image:width" content="{image_width}" />',
            f'<meta property="og:image:height" content="{image_height}" />',
            f'<meta property="og:image:type" content="{esc(image_type)}" />',
            f'<meta name="twitter:card" content="{esc(twitter_card)}" />',
            f'<meta name="twitter:title" content="{esc(title)}" />',
            f'<meta name="twitter:description" content="{esc(description)}" />',
            f'<meta name="twitter:image" content="{esc(image_url)}" />',
        ]
    )
    page = _base_html()
    if lang == "en":
        page = page.replace('<html lang="ru">', '<html lang="en">', 1)
    page = page.replace(
        "<title>exteraGram Utilities</title>",
        f"<title>{esc(title)}</title>\n    {tags}",
        1,
    )
    return page


async def _find_item(request: web.Request, kind: str, key: str, lang: str = "ru"):
    if kind not in catalog_api.TABLES:
        return None, None
    reader = request.app.get(catalog_api.READER, catalog_api._read_catalog)
    items, counts = await asyncio.to_thread(reader, kind, lang)
    for item in items:
        if key in (item["key"], item["slug"]):
            catalog_api._thumbnail(item)
            return item, counts
    lower = key.casefold()
    for item in items:
        if lower in (item["key"].casefold(), item["slug"].casefold()):
            catalog_api._thumbnail(item)
            return item, counts
    return None, counts


def _item_og_title(item: dict) -> str:
    name = item.get("name") or item.get("slug") or "Plugin"
    author = (item.get("author") or "").split("|")[0].strip()
    return f"{name} · {author}" if author else name


def _item_og_description(item: dict, lang: str = "ru") -> str:
    body = " ".join((item.get("description") or "").split())
    if not body:
        body = "Plugin for exteraGram" if lang == "en" else "Плагин для exteraGram"
    return body[:200] + ("…" if len(body) > 200 else "")


async def index_page(request: web.Request) -> web.Response:
    import server

    lang = _detect_lang(request)
    reader = request.app.get(catalog_api.READER, catalog_api._read_catalog)
    _, counts = await asyncio.to_thread(reader, "plugin", lang)
    if lang == "en":
        desc = "Plugins and icon packs catalog for exteraGram."
        if counts:
            desc = (
                f"Plugins ({counts.get('plugin', 0)}) and icon packs "
                f"({counts.get('icon', 0)}) catalog for exteraGram."
            )
    else:
        desc = "Каталог плагинов и иконпаков для exteraGram."
        if counts:
            desc = (
                f"Каталог плагинов ({counts.get('plugin', 0)}) и иконпаков "
                f"({counts.get('icon', 0)}) для exteraGram."
            )
    has_banner = SITE_BANNER.is_file()
    body = _inject_meta(
        server.ORIGIN,
        title="exteraGram Utilities",
        description=desc,
        url=server.ORIGIN + "/",
        image_url=server.ORIGIN + ("/og/site.jpg" if has_banner else "/og/site.png"),
        image_type="image/jpeg" if has_banner else "image/png",
        lang=lang,
    )
    return web.Response(text=body, content_type="text/html")


async def item_page(request: web.Request) -> web.Response:
    import server

    lang = _detect_lang(request)
    kind = request.match_info["type"]
    key = request.match_info["slug"]
    item, counts = await _find_item(request, kind, key, lang)
    if not item:
        has_banner = SITE_BANNER.is_file()
        body = _inject_meta(
            server.ORIGIN,
            title="exteraGram Utilities",
            description=(
                "Plugins and icon packs for exteraGram"
                if lang == "en"
                else "Плагины и иконпаки для exteraGram"
            ),
            url=server.ORIGIN + "/",
            image_url=server.ORIGIN + ("/og/site.jpg" if has_banner else "/og/site.png"),
            image_type="image/jpeg" if has_banner else "image/png",
            lang=lang,
        )
        return web.Response(text=body, status=404, content_type="text/html")
    encoded = quote(item["key"], safe="~")
    bucket = int(time.time() // 86400)
    img_query = f"?lang=en&v=9&b={bucket}" if lang == "en" else f"?v=9&b={bucket}"
    ident = catalog_api.identity(item)
    warm_key = f"v9:jpg:{bucket}:{kind}:{lang}:{ident}:{item.get('views')}:{item.get('cover', '')}"
    asyncio.create_task(
        asyncio.to_thread(_cached_png, warm_key, lambda: render_item_card(item, lang, "jpg"))
    )
    body = _inject_meta(
        server.ORIGIN,
        title=_item_og_title(item),
        description=_item_og_description(item, lang),
        url=f"{server.ORIGIN}/{kind}/{encoded}",
        image_url=f"{server.ORIGIN}/og/{kind}/{encoded}.jpg{img_query}",
        image_type="image/jpeg",
        image_width=1200,
        image_height=630,
        twitter_card="summary_large_image",
        lang=lang,
    )
    return web.Response(
        text=body,
        content_type="text/html",
        headers={"Cache-Control": "public, max-age=300, must-revalidate"},
    )


async def site_banner_jpg(request: web.Request) -> web.Response:
    if not SITE_BANNER.is_file():
        raise web.HTTPNotFound()
    return web.Response(
        body=SITE_BANNER.read_bytes(),
        content_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


async def site_image(request: web.Request) -> web.Response:
    reader = request.app.get(catalog_api.READER, catalog_api._read_catalog)
    _, counts = await asyncio.to_thread(reader, "plugin", "ru")
    banner_sig = SITE_BANNER.stat().st_mtime_ns if SITE_BANNER.is_file() else 0
    cache_key = f"site:{banner_sig}:{counts.get('plugin', 0)}:{counts.get('icon', 0)}"
    png = await asyncio.to_thread(_cached_png, cache_key, lambda: render_site_card(counts))
    return web.Response(
        body=png,
        content_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def item_thumb(request: web.Request) -> web.Response:
    lang = _detect_lang(request)
    kind = request.match_info["type"]
    key = request.match_info["slug"]
    fmt = "jpg" if request.path.endswith(".jpg") else "png"
    item, _ = await _find_item(request, kind, key, lang)
    if not item:
        raise web.HTTPNotFound()
    ident = catalog_api.identity(item)
    bucket = int(time.time() // 86400)
    cache_key = f"v9:thumb:{fmt}:{bucket}:{kind}:{lang}:{ident}:{item.get('cover', '')}"
    card_key = f"v9:{fmt}:{bucket}:{kind}:{lang}:{ident}:{item.get('views')}:{item.get('cover', '')}"
    if card_key not in _img_cache:
        asyncio.create_task(
            asyncio.to_thread(_cached_png, card_key, lambda: render_item_card(item, lang, fmt))
        )
    data = await asyncio.to_thread(
        _cached_png, cache_key, lambda: render_item_thumb(item, lang, fmt)
    )
    return web.Response(
        body=data,
        content_type="image/jpeg" if fmt == "jpg" else "image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


async def item_image(request: web.Request) -> web.Response:
    lang = _detect_lang(request)
    kind = request.match_info["type"]
    key = request.match_info["slug"]
    fmt = "jpg" if request.path.endswith(".jpg") else "png"
    item, _ = await _find_item(request, kind, key, lang)
    if not item:
        raise web.HTTPNotFound()
    ident = catalog_api.identity(item)
    bucket = int(time.time() // 86400)
    cache_key = f"v9:{fmt}:{bucket}:{kind}:{lang}:{ident}:{item.get('views')}:{item.get('cover', '')}"
    data = await asyncio.to_thread(
        _cached_png, cache_key, lambda: render_item_card(item, lang, fmt)
    )
    return web.Response(
        body=data,
        content_type="image/jpeg" if fmt == "jpg" else "image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


async def robots_txt(request: web.Request) -> web.Response:
    import server

    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        "Disallow: /auth/\n"
        f"Sitemap: {server.ORIGIN}/sitemap.xml\n"
    )
    return web.Response(
        text=body,
        content_type="text/plain",
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def sitemap_xml(request: web.Request) -> web.Response:
    import server

    reader = request.app.get(catalog_api.READER, catalog_api._read_catalog)
    urls = [f"<url><loc>{html.escape(server.ORIGIN + '/')}</loc></url>"]
    for kind in ("plugin", "icon"):
        items, _ = await asyncio.to_thread(reader, kind, "ru")
        for item in items:
            loc = f"{server.ORIGIN}/{kind}/{quote(item['key'], safe='~')}"
            lastmod = (item.get("updated_at") or item.get("published_at") or "")[:10]
            mod_tag = f"<lastmod>{html.escape(lastmod)}</lastmod>" if lastmod else ""
            urls.append(f"<url><loc>{html.escape(loc)}</loc>{mod_tag}</url>")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    return web.Response(
        text=xml,
        content_type="application/xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def openapi_json(request: web.Request) -> web.Response:
    import server

    spec = {
        "openapi": "3.1.0",
        "info": {
            "title": "exteraGram Utilities Public API",
            "version": "1.0.0",
            "description": "Public read-only JSON API for the exteraGram plugins and icon packs catalog.",
        },
        "servers": [{"url": server.ORIGIN}],
        "paths": {
            "/api/catalog": {
                "get": {
                    "summary": "List plugins or icon packs",
                    "parameters": [
                        {"name": "type", "in": "query", "schema": {"type": "string", "enum": ["plugin", "icon"], "default": "plugin"}},
                        {"name": "lang", "in": "query", "schema": {"type": "string", "enum": ["ru", "en", "ua", "zh"], "default": "ru"}},
                        {"name": "sort", "in": "query", "schema": {"type": "string", "enum": ["new", "popular", "updated", "old", "name"], "default": "new"}},
                        {"name": "feed", "in": "query", "schema": {"type": "string", "enum": ["latest", "updated"]}},
                        {"name": "category", "in": "query", "schema": {"type": "string"}},
                        {"name": "version", "in": "query", "schema": {"type": "string"}, "description": "Filter by current or historical version string"},
                        {"name": "q", "in": "query", "schema": {"type": "string", "maxLength": 200}},
                        {"name": "page", "in": "query", "schema": {"type": "integer", "minimum": 1, "default": 1}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 96, "default": 12}},
                    ],
                    "responses": {"200": {"description": "Paginated catalog items, totals, and category facets"}},
                }
            },
            "/api/catalog/{type}/{slug}": {
                "get": {
                    "summary": "Get plugin or icon pack details",
                    "parameters": [
                        {"name": "type", "in": "path", "required": True, "schema": {"type": "string", "enum": ["plugin", "icon"]}},
                        {"name": "slug", "in": "path", "required": True, "schema": {"type": "string"}},
                        {"name": "lang", "in": "query", "schema": {"type": "string", "enum": ["ru", "en", "ua", "zh"], "default": "ru"}},
                    ],
                    "responses": {
                        "200": {"description": "Item details with formatted description, usage, current version, and updates changelog history"},
                        "404": {"description": "Item not found"},
                    },
                }
            },
            "/api/rules": {
                "get": {
                    "summary": "Get publishing rules",
                    "responses": {"200": {"description": "List of rule sections"}},
                }
            },
            "/og/site.jpg": {
                "get": {
                    "summary": "Site Open Graph preview image (1200x630 JPEG)",
                    "responses": {"200": {"description": "JPEG image"}},
                }
            },
            "/og/{type}/{slug}.png": {
                "get": {
                    "summary": "Item Open Graph preview card (1200x630 PNG)",
                    "parameters": [
                        {"name": "type", "in": "path", "required": True, "schema": {"type": "string", "enum": ["plugin", "icon"]}},
                        {"name": "slug", "in": "path", "required": True, "schema": {"type": "string"}},
                        {"name": "lang", "in": "query", "schema": {"type": "string", "enum": ["ru", "en"], "default": "ru"}},
                    ],
                    "responses": {"200": {"description": "PNG image"}, "404": {"description": "Item not found"}},
                }
            },
        },
    }
    return web.json_response(spec, headers={"Cache-Control": "public, max-age=3600"})


async def api_docs(request: web.Request) -> web.Response:
    import server

    origin = html.escape(server.ORIGIN, quote=True)
    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>API - exteraGram Utilities</title>
  <link rel="stylesheet" href="/static/docs.css" />
</head>
<body>
  <main>
    <h1>exteraGram Utilities Public API</h1>
    <p>Read-only JSON API for the catalog. OpenAPI 3.1 schema: <a href="/api/openapi.json">/api/openapi.json</a> · <a href="/">Back to catalog</a></p>
    <section class="ep">
      <div class="row"><span class="m">GET</span><code>/api/catalog</code></div>
      <p>List plugins or icon packs. Query params: <code>type</code> (plugin|icon), <code>lang</code> (ru|en|ua|zh), <code>sort</code> (new|popular|updated|old|name), <code>feed</code> (latest|updated), <code>category</code>, <code>version</code>, <code>q</code>, <code>page</code>, <code>limit</code> (1-96). Each plugin includes <code>version</code> and <code>updates</code> history for version tracking.</p>
      <pre>curl "{origin}/api/catalog?type=plugin&amp;sort=updated&amp;version=3.1&amp;lang=en&amp;limit=12"</pre>
    </section>
    <section class="ep">
      <div class="row"><span class="m">GET</span><code>/api/catalog/{{type}}/{{slug}}</code></div>
      <p>Get full details for a single plugin or icon pack (<code>type</code> = plugin or icon).</p>
      <pre>curl "{origin}/api/catalog/plugin/markpost?lang=en"</pre>
    </section>
    <section class="ep">
      <div class="row"><span class="m">GET</span><code>/api/rules</code></div>
      <p>Publishing rules for the catalog.</p>
      <pre>curl "{origin}/api/rules"</pre>
    </section>
    <section class="ep">
      <div class="row"><span class="m">GET</span><code>/og/{{type}}/{{slug}}.png</code></div>
      <p>Generated 1200x630 Open Graph preview image for a plugin or icon pack. Site banner: <code>/og/site.jpg</code>.</p>
      <pre>curl -I "{origin}/og/plugin/markpost.png?lang=en"</pre>
    </section>
  </main>
</body>
</html>"""
    return web.Response(
        text=doc,
        content_type="text/html",
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def legal_page(request: web.Request) -> web.Response:
    lang = _detect_lang(request)
    en = lang == "en"
    title = "Legal, Privacy & FAQ - exteraGram Utilities" if en else "Правовая информация, приватность и FAQ - exteraGram Utilities"
    if en:
        content = """
    <h1>Legal, Privacy &amp; FAQ</h1>
    <p><a href="/">Back to catalog</a> · <a href="/api/docs">Public API</a> · <a href="/legal?lang=ru">Русская версия</a></p>

    <section class="ep">
      <h2>1. Disclaimer &amp; Affiliation</h2>
      <p>exitfy.net (exteraGram Utilities) is an independent community catalog linked to <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a> and <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a>. Owner: <a href="https://t.me/itsv2eds">@itsv2eds</a>. It is not affiliated with, endorsed by, or officially connected to Telegram Messenger Inc. or the official exteraGram developers. All trademarks and brand names belong to their respective owners.</p>
      <p>Plugins and icon packs are submitted by third-party authors. Every submission goes through catalog rules and moderation checks, but third-party code is installed and used at your own risk.</p>
    </section>

    <section class="ep">
      <h2>2. Privacy Policy &amp; Cookies</h2>
      <p>Browsing the catalog requires no account and sets no tracking cookies. There are no ads, analytics scripts, or third-party trackers.</p>
      <p>When you sign in via Telegram (browser OIDC or Telegram Mini App), we store only your numeric Telegram ID, optional username, selected language, notification preferences, subscriptions, and submitted plugin requests. We never receive or store your phone number or password.</p>
      <p>Authentication uses one strictly necessary <code>HttpOnly; Secure</code> session cookie (<code>__Host-extera</code>, 1-hour lifetime). You can clear your session anytime via Log out in your profile or request data removal via <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a>.</p>
    </section>

    <section class="ep">
      <h2>3. Copyright &amp; Content Removal (DMCA)</h2>
      <p>Authors retain full rights to their plugins and icon packs. If you are a copyright holder or author and want to update or remove a listing, contact us through <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a> or the channel administrators at <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a> with a link to the item. Valid removal requests are processed promptly.</p>
    </section>

    <section class="ep">
      <h2>4. Frequently Asked Questions</h2>
      <p><strong>How do I install a plugin or icon pack?</strong> Open any card, tap "Open in Telegram", download the file from the channel post, and import it in exteraGram.</p>
      <p><strong>How are plugins checked?</strong> Submissions are reviewed by moderators against the <a href="/">publishing rules</a> before appearing in the catalog.</p>
      <p><strong>How do I publish my own plugin?</strong> Sign in with Telegram and open "Add plugin" in the top bar, or submit directly via <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a>.</p>
      <p><strong>Is there a public API?</strong> Yes, read-only JSON endpoints and OpenAPI 3.1 schema are documented at <a href="/api/docs">/api/docs</a>.</p>
      <p><strong>Is the website open source?</strong> Yes, the site source code is published on GitHub at <a href="https://github.com/itsv1eds/exitfy.net" target="_blank" rel="noopener">github.com/itsv1eds/exitfy.net</a>.</p>
    </section>
"""
    else:
        content = """
    <h1>Правовая информация, приватность и FAQ</h1>
    <p><a href="/">Вернуться в каталог</a> · <a href="/api/docs">Публичное API</a> · <a href="/legal?lang=en">English version</a></p>

    <section class="ep">
      <h2>1. О проекте и отказ от ответственности</h2>
      <p>exitfy.net (exteraGram Utilities) - независимый каталог сообщества для канала <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a> и бота <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a>. Владелец: <a href="https://t.me/itsv2eds">@itsv2eds</a>. Проект не аффилирован с Telegram Messenger Inc. и официальными разработчиками exteraGram. Все товарные знаки принадлежат их правообладателям.</p>
      <p>Плагины и иконпаки публикуют сторонние авторы. Заявки проходят проверку по правилам каталога и модерацию, но установку стороннего кода пользователь выполняет на свой риск.</p>
    </section>

    <section class="ep">
      <h2>2. Конфиденциальность и cookies</h2>
      <p>Просмотр каталога доступен без регистрации. На сайте нет рекламы, сторонних счётчиков и рекламных трекеров.</p>
      <p>При входе через Telegram (в браузере или через Mini App) сохраняются только числовой Telegram ID, при наличии username, выбранный язык, настройки уведомлений, подписки на плагины и ваши заявки. Номер телефона и пароль сайт не запрашивает и не хранит.</p>
      <p>Для авторизации используется одна техническая cookie <code>__Host-extera</code> (<code>HttpOnly; Secure</code>, срок жизни 1 час). Выйти можно в профиле в любой момент; запрос на удаление данных принимается через администрацию <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a>.</p>
    </section>

    <section class="ep">
      <h2>3. Авторские права и удаление публикаций</h2>
      <p>Права на плагины и наборы иконок принадлежат их авторам. Если вы автор или правообладатель и хотите обновить описание или удалить публикацию из каталога, напишите в <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a> или администрации <a href="https://t.me/exteraPluginsSup">@exteraPluginsSup</a> со ссылкой на карточку.</p>
    </section>

    <section class="ep">
      <h2>4. Частые вопросы (FAQ)</h2>
      <p><strong>Как установить плагин или иконпак?</strong> Откройте карточку, нажмите «Открыть в Telegram», скачайте файл из поста и импортируйте его в exteraGram.</p>
      <p><strong>Проверяются ли плагины?</strong> Да, перед публикацией заявки проходят модерацию по правилам каталога.</p>
      <p><strong>Как добавить свой плагин или обновление?</strong> Войдите через Telegram и нажмите «Добавить плагин» в шапке сайта, либо отправьте заявку через <a href="https://t.me/exteraPluginsRobot">@exteraPluginsRobot</a>.</p>
      <p><strong>Есть ли открытое API?</strong> Да, публичные методы и схема OpenAPI 3.1 описаны на странице <a href="/api/docs">/api/docs</a>.</p>
      <p><strong>Исходный код сайта открыт?</strong> Да, исходный код веб-клиента и API опубликован на GitHub: <a href="https://github.com/itsv1eds/exitfy.net" target="_blank" rel="noopener">github.com/itsv1eds/exitfy.net</a>.</p>
    </section>
"""
    doc = f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="/static/docs.css" />
</head>
<body>
  <main>{content}
  </main>
</body>
</html>"""
    return web.Response(
        text=doc,
        content_type="text/html",
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def _warm_recent_og(app: web.Application) -> None:
    await asyncio.sleep(2.0)
    try:
        reader = app.get(catalog_api.READER, catalog_api._read_catalog)
        items, _ = await asyncio.to_thread(reader, "plugin", "ru")
        bucket = int(time.time() // 86400)
        for item in items[:30]:
            catalog_api._thumbnail(item)
            ident = catalog_api.identity(item)
            key = f"v9:jpg:{bucket}:plugin:ru:{ident}:{item.get('views')}:{item.get('cover', '')}"
            await asyncio.to_thread(
                _cached_png, key, lambda it=item: render_item_card(it, "ru", "jpg")
            )
    except Exception:
        pass


def setup(app: web.Application) -> None:
    app.on_startup.append(lambda a: asyncio.create_task(_warm_recent_og(a)))
    app.add_routes(
        [
            web.get("/robots.txt", robots_txt),
            web.get("/sitemap.xml", sitemap_xml),
            web.get("/legal", legal_page),
            web.get("/api/openapi.json", openapi_json),
            web.get("/api/docs", api_docs),
            web.get("/og/site.jpg", site_banner_jpg),
            web.get("/og/site.png", site_image),
            web.get("/og/thumb/{type:plugin|icon}/{slug}.jpg", item_thumb),
            web.get("/og/thumb/{type:plugin|icon}/{slug}.png", item_thumb),
            web.get("/og/{type:plugin|icon}/{slug}.jpg", item_image),
            web.get("/og/{type:plugin|icon}/{slug}.png", item_image),
            web.get("/{type:plugin|icon}/{slug}", item_page),
        ]
    )
