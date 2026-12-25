import asyncio
import colorsys
import hashlib
import html
import io
import math
import re
from collections import OrderedDict
from pathlib import Path
from urllib.parse import quote

from aiohttp import web
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import catalog_api
import common
from bot.texts import t
from core.categories import CATEGORY_KEYS

WIDTH = 1200
HEIGHT = 630
HUES = (221, 267, 20, 337, 181, 206, 42)
CACHE_LIMIT = 128

_img_cache: OrderedDict[str, bytes] = OrderedDict()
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
) -> float:
    x, y = pos
    for script, part in _runs(text):
        font = _font(script, size, weight)
        draw.text((x, y), part, font=font, fill=fill)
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


def _radial_background(hue: int, dark_variant: bool = False) -> Image.Image:
    small_w, small_h = 200, 105
    cx, cy = small_w * 0.23, small_h * 0.44
    rx, ry = small_w * 0.85, small_h * 0.95
    if dark_variant:
        c0 = _hsl(hue, 66, 46)
        c1 = _hsl(hue, 54, 30)
        c2 = _hsl(hue + 8, 52, 18)
    else:
        c0 = _hsl(hue, 74, 54)
        c1 = _hsl(hue, 56, 36)
        c2 = _hsl(hue + 8, 54, 21)
    buf = bytearray(small_w * small_h * 3)
    idx = 0
    for y in range(small_h):
        dy = (y - cy) / ry
        dy2 = dy * dy
        for x in range(small_w):
            dx = (x - cx) / rx
            d = min(1.0, math.sqrt(dx * dx + dy2))
            if d < 0.65:
                k = d / 0.65
                r = int(c0[0] + (c1[0] - c0[0]) * k)
                g = int(c0[1] + (c1[1] - c0[1]) * k)
                b = int(c0[2] + (c1[2] - c0[2]) * k)
            else:
                k = (d - 0.65) / 0.35
                r = int(c1[0] + (c2[0] - c1[0]) * k)
                g = int(c1[1] + (c2[1] - c1[1]) * k)
                b = int(c1[2] + (c2[2] - c1[2]) * k)
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            idx += 3
    bg = Image.frombytes("RGB", (small_w, small_h), bytes(buf))
    return bg.resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC).convert("RGBA")


def _draw_gift_motifs(img: Image.Image, slug: str, hue: int) -> None:
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    seed = int(hashlib.sha256(slug.encode("utf-8")).hexdigest()[:8], 16)
    ink = (*_hsl(hue, 60, 14), 56)
    glow = (255, 255, 255, 22)
    cx, cy = 265, 305
    for ring in (155, 235, 315):
        draw.ellipse((cx - ring, cy - ring, cx + ring, cy + ring), outline=glow, width=2)
    for row in range(6):
        for col in range(11):
            px = col * 118 + (row % 2) * 58 + 20
            py = row * 112 + 24
            dist = math.hypot(px - cx, py - cy)
            if dist < 135 or (px > 470 and py > 100 and py < 530):
                continue
            r = 10 + ((seed + row * 7 + col * 13) % 11)
            kind = (seed + row + col) % 3
            if kind == 0:
                pts = [(px, py - r), (px + r, py), (px, py + r), (px - r, py)]
                draw.polygon(pts, fill=ink)
            elif kind == 1:
                draw.rounded_rectangle(
                    (px - r, py - r, px + r, py + r), radius=r // 2, outline=ink, width=3
                )
            else:
                draw.ellipse((px - r // 2, py - r // 2, px + r // 2, py + r // 2), fill=ink)
    img.alpha_composite(overlay)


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


def _rounded_image(src: Image.Image, size: int, radius: int) -> Image.Image:
    im = src.convert("RGBA")
    im.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - im.width) // 2
    oy = (size - im.height) // 2
    canvas.alpha_composite(im, (ox, oy))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size, size), radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(canvas, (0, 0), mask)
    return out


def _draw_fallback_emblem(size: int, accent: tuple[int, int, int]) -> Image.Image:
    badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle((0, 0, size, size), radius=int(size * 0.22), fill=(*accent, 255))
    cx, cy = size // 2, size // 2
    r = int(size * 0.22)
    draw.rounded_rectangle(
        (cx - r, cy - r, cx + r, cy + r), radius=int(r * 0.35), fill=(255, 255, 255, 240)
    )
    knob = int(r * 0.42)
    draw.ellipse((cx - knob, cy - r - knob, cx + knob, cy - r + knob), fill=(255, 255, 255, 240))
    draw.ellipse((cx + r - knob, cy - knob, cx + r + knob, cy + knob), fill=(255, 255, 255, 240))
    return badge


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


def render_item_thumb(item: dict, lang: str = "ru") -> bytes:
    slug = item.get("slug") or item.get("key") or "plugin"
    is_pack = item.get("type") == "icon"
    shade_idx = _shade(slug)
    hue = HUES[shade_idx]
    dark_variant = shade_idx in (4, 6) or is_pack

    size = 512
    img = _radial_background(267 if is_pack else hue, dark_variant=dark_variant).resize(
        (size, size), Image.Resampling.BICUBIC
    )

    icon_size = 310
    ix = (size - icon_size) // 2
    iy = (size - icon_size) // 2
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (ix + 4, iy + 14, ix + icon_size + 4, iy + icon_size + 14),
        radius=68,
        fill=(8, 4, 18, 120),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    img.alpha_composite(shadow)

    cover_file = _cover_path(item)
    if cover_file:
        try:
            with Image.open(cover_file) as opened:
                badge = _rounded_image(opened, icon_size, 64 if not is_pack else 36)
        except OSError:
            badge = _draw_fallback_emblem(icon_size, _hsl(hue, 70, 58))
    else:
        badge = _draw_fallback_emblem(icon_size, _hsl(hue, 70, 58))
    img.alpha_composite(badge, (ix, iy))

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def render_item_card(item: dict, lang: str = "ru") -> bytes:
    slug = item.get("slug") or item.get("key") or "plugin"
    is_pack = item.get("type") == "icon"
    shade_idx = _shade(slug)
    hue = HUES[shade_idx]
    dark_variant = shade_idx in (4, 6) or is_pack
    en = lang == "en"

    img = _radial_background(267 if is_pack else hue, dark_variant=dark_variant)
    _draw_gift_motifs(img, slug, 267 if is_pack else hue)

    scrim = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    sdraw.rounded_rectangle(
        (465, 64, 1138, 566),
        radius=34,
        fill=(18, 15, 28, 178),
        outline=(255, 255, 255, 34),
        width=2,
    )
    badge_text = ("Icon Pack" if en else "Иконпак") if is_pack else ("Plugin" if en else "Плагин")
    cats = item.get("categories") or []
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

    tx = 515
    max_w = 580
    bw = int(_measure(badge_text, 22, 600)) + 36
    sdraw.rounded_rectangle(
        (tx, 108, tx + min(bw, max_w), 152),
        radius=22,
        fill=(188, 169, 255, 42),
        outline=(188, 169, 255, 110),
        width=1,
    )
    img.alpha_composite(scrim)

    icon_size = 250
    ix, iy = 140, 180
    shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (ix + 6, iy + 18, ix + icon_size + 6, iy + icon_size + 18),
        radius=52,
        fill=(8, 4, 18, 130),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    img.alpha_composite(shadow)

    cover_file = _cover_path(item)
    if cover_file:
        try:
            with Image.open(cover_file) as opened:
                badge = _rounded_image(opened, icon_size, 48 if not is_pack else 28)
        except OSError:
            badge = _draw_fallback_emblem(icon_size, _hsl(hue, 70, 58))
    else:
        badge = _draw_fallback_emblem(icon_size, _hsl(hue, 70, 58))
    img.alpha_composite(badge, (ix, iy))

    if not is_pack and cover_file:
        piece_d = 66
        px = ix + icon_size - piece_d + 10
        py = iy + icon_size - piece_d + 6
        pdraw = ImageDraw.Draw(img)
        pdraw.ellipse(
            (px, py, px + piece_d, py + piece_d),
            fill=(255, 255, 255, 255),
            outline=(*_hsl(hue, 56, 52), 255),
            width=4,
        )
        accent_dark = _hsl(hue, 52, 34)
        cx, cy = px + piece_d // 2, py + piece_d // 2
        pdraw.rounded_rectangle((cx - 11, cy - 11, cx + 11, cy + 11), radius=4, fill=accent_dark)
        pdraw.ellipse((cx - 5, cy - 16, cx + 5, cy - 6), fill=accent_dark)
        pdraw.ellipse((cx + 6, cy - 5, cx + 16, cy + 5), fill=accent_dark)

    draw = ImageDraw.Draw(img)
    _draw_text(draw, (tx + 18, 117), badge_text, 22, 600, (232, 220, 255, 255))

    title_lines = _wrap(item.get("name") or slug, 52, 700, max_w, 2)
    y = 176
    for line in title_lines:
        _draw_text(draw, (tx, y), line, 52, 700, (255, 255, 255, 255))
        y += 62

    ver = _short_version(item.get("version") or "")
    author = (item.get("author") or "").split("|")[0].strip()
    meta_parts = []
    if ver:
        meta_parts.append(f"v{ver}")
    if author:
        meta_parts.append(author)
    if item.get("min_version"):
        meta_parts.append(f"exteraGram {item['min_version']}+")
    if meta_parts:
        y += 6
        meta_line = _wrap(" · ".join(meta_parts), 24, 550, max_w, 1)[0]
        _draw_text(draw, (tx, y), meta_line, 24, 550, (214, 206, 232, 238))
        y += 42

    desc = item.get("description") or (
        ("Icon pack for exteraGram" if en else "Набор иконок для exteraGram")
        if is_pack
        else ("Plugin for exteraGram" if en else "Плагин для exteraGram")
    )
    desc_lines = _wrap(desc, 25, 400, max_w, 3 if len(title_lines) == 1 else 2)
    y += 14
    for line in desc_lines:
        _draw_text(draw, (tx, y), line, 25, 400, (238, 234, 246, 225))
        y += 35

    footer_y = 507
    _draw_text(draw, (tx, footer_y), "exitfy.net", 22, 650, (188, 169, 255, 255))
    _draw_text(
        draw,
        (tx + int(_measure("exitfy.net", 22, 650)) + 12, footer_y),
        "·  exteraGram Utilities",
        21,
        450,
        (178, 173, 194, 225),
    )
    views_text = _format_views(item.get("views"))
    if views_text:
        label = views_text + (" views" if en else " просм.")
        vw = _measure(label, 20, 500)
        _draw_text(
            draw,
            (1096 - vw, footer_y + 1),
            label,
            20,
            500,
            (180, 176, 198, 210),
        )

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


SITE_BANNER = common.ROOT / "static" / "art" / "og-site.jpg"


def render_site_card(counts: dict | None = None) -> bytes:
    if SITE_BANNER.is_file():
        with Image.open(SITE_BANNER) as im:
            out = io.BytesIO()
            im.convert("RGB").save(out, format="PNG", optimize=True)
            return out.getvalue()
    img = _radial_background(267, dark_variant=True)
    _draw_gift_motifs(img, "exitfy-net-exteragram-utilities", 267)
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
    cached = _img_cache.get(cache_key)
    if cached is not None:
        _img_cache.move_to_end(cache_key)
        return cached
    data = builder()
    _img_cache[cache_key] = data
    if len(_img_cache) > CACHE_LIMIT:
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
    img_query = "?lang=en&v=2" if lang == "en" else "?v=2"
    body = _inject_meta(
        server.ORIGIN,
        title=_item_og_title(item),
        description=_item_og_description(item, lang),
        url=f"{server.ORIGIN}/{kind}/{encoded}",
        image_url=f"{server.ORIGIN}/og/{kind}/{encoded}.png{img_query}",
        image_width=1200,
        image_height=630,
        twitter_card="summary_large_image",
        lang=lang,
    )
    return web.Response(text=body, content_type="text/html")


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
    item, _ = await _find_item(request, kind, key, lang)
    if not item:
        raise web.HTTPNotFound()
    ident = catalog_api.identity(item)
    cache_key = f"thumb:{kind}:{lang}:{ident}:{item.get('cover', '')}"
    png = await asyncio.to_thread(
        _cached_png, cache_key, lambda: render_item_thumb(item, lang)
    )
    return web.Response(
        body=png,
        content_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


async def item_image(request: web.Request) -> web.Response:
    lang = _detect_lang(request)
    kind = request.match_info["type"]
    key = request.match_info["slug"]
    item, _ = await _find_item(request, kind, key, lang)
    if not item:
        raise web.HTTPNotFound()
    ident = catalog_api.identity(item)
    cache_key = f"{kind}:{lang}:{ident}:{item.get('views')}:{item.get('cover', '')}"
    png = await asyncio.to_thread(
        _cached_png, cache_key, lambda: render_item_card(item, lang)
    )
    return web.Response(
        body=png,
        content_type="image/png",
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


def setup(app: web.Application) -> None:
    app.add_routes(
        [
            web.get("/robots.txt", robots_txt),
            web.get("/sitemap.xml", sitemap_xml),
            web.get("/legal", legal_page),
            web.get("/api/openapi.json", openapi_json),
            web.get("/api/docs", api_docs),
            web.get("/og/site.jpg", site_banner_jpg),
            web.get("/og/site.png", site_image),
            web.get("/og/thumb/{type:plugin|icon}/{slug}.png", item_thumb),
            web.get("/og/{type:plugin|icon}/{slug}.png", item_image),
            web.get("/{type:plugin|icon}/{slug}", item_page),
        ]
    )
