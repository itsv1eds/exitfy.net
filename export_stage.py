"""Build only from explicitly public fields, source files and rendered images."""

import json
import re
import shutil
import sys
from pathlib import Path

import author
import catalog_api
import common
from bot.languages import SUPPORTED_LANGUAGES
from bot.texts import t
from core.categories import CATEGORY_KEYS

FIELDS = set(
    "key slug type author name version description description_nodes usage usage_nodes link min_version categories cover cover_alt empty_pack icon_count views published_at updated_at".split()
)


def export(dest):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)

    def copy(path, target):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Expected regular file")
        out = dest / target
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out)
        out.chmod(0o644)

    for name in (
        "server.py",
        "stage.py",
        "staging_auth.py",
        "catalog_api.py",
        "common.py",
        "post_text.py",
        "iconpacks.py",
        "og.py",
    ):
        copy(common.ROOT / name, name)
    for name in ("Dockerfile", "requirements-stage.txt"):
        copy(common.ROOT / "deploy" / name, name)
    for name in ("bot/languages.py", "bot/texts.py", "core/categories.py"):
        copy(common.REPO / name, name)
    locales = dest / "bot" / "locales"
    locales.mkdir()
    for lang in SUPPORTED_LANGUAGES:
        keys = [f"category_{key}_label_btn" for key in CATEGORY_KEYS]
        (locales / f"{lang}.json").write_text(
            json.dumps({key: t(key, lang) for key in keys}, ensure_ascii=False)
        )
    for name in (
        "index.html",
        "logo.svg",
        "NOTICE.txt",
        "gram/LICENSE.txt",
        "gram/ADDITIONAL_TERMS.md",
        "site.css",
        "telegram.css",
        "admin.css",
        "author.css",
        "art/grain.png",
        "art/og-site.jpg",
        "art/pattern.webp",
        "dist/app.js",
        "dist/scene.js",
        "dist/onest-cyrillic-wght-normal.woff2",
        "dist/onest-latin-wght-normal.woff2",
    ):
        copy(common.ROOT / "static" / name, "static/" + name)
    snapshot = {"rules": author.rules(), "locales": {"ru": {}, "en": {}}}
    for lang in ("ru", "en"):
        for kind, channel in [("plugin", "exteraPluginsSup"), ("icon", "exteraIcons")]:
            rows = snapshot["locales"][lang][kind] = []
            for item in catalog_api._read_catalog(kind, lang)[0]:
                if not re.fullmatch(
                    r"https://t\.me/" + channel + r"/[1-9][0-9]*", item["link"], re.I
                ):
                    continue
                catalog_api._thumbnail(item)
                if lang == "ru":
                    for key in ("cover", "cover_alt"):
                        url = item.get(key)
                        if not url:
                            continue
                        if re.fullmatch(r"/api/packs/[0-9a-f]{64}\.png", url):
                            filename = ".icon-cache/packs/" + Path(url).name
                        elif re.fullmatch(r"/static/covers/[0-9a-f]{64}\.webp", url):
                            filename = url[1:]
                        else:
                            raise ValueError("Invalid public artwork")
                        copy(common.ROOT / filename, filename)
                rows.append({k: v for k, v in item.items() if k in FIELDS})
            if not rows:
                raise ValueError("Missing " + kind + " snapshot")
            if lang == "ru":
                snapshot[kind] = rows
                print(kind, len(rows))
    (dest / "public.json").write_text(json.dumps(snapshot, ensure_ascii=False))
    for path in dest.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)


if __name__ == "__main__":
    export(Path(sys.argv[1]))
