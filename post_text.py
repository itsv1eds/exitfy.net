"""Public Telegram text as typed nodes. Never return an HTML attribute map."""

import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

TAGS = {
    "strong": "b",
    "b": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "ins": "u",
    "s": "s",
    "del": "s",
    "strike": "s",
    "tg-spoiler": "spoiler",
    "blockquote": "text",
    "code": "code",
    "pre": "pre",
    "a": "link",
    "tg-emoji": "text",
}


class PostText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.nodes = []
        self.stack = [("", self.nodes)]
        self.parts = []

    def handle_data(self, data):
        if data:
            self.stack[-1][1].append(data)
            self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.handle_data("\n")
            return
        attrs = dict(attrs)
        typ = TAGS.get(tag)
        if tag == "span" and attrs.get("class") == "tg-spoiler":
            typ = "spoiler"
        if not typ or len(self.stack) > 16:
            self.handle_data(self.get_starttag_text())
            return
        node = {"kind": typ, "children": []}
        if typ == "link":
            href = attrs.get("href") or ""
            try:
                url = urlsplit(href)
                if (
                    url.scheme in ("https", "http")
                    and url.hostname
                    and not url.username
                    and not re.search(r"[\\\x00-\x20]", href)
                    and len(href) <= 2048
                ):
                    node["href"] = href
            except ValueError:
                pass
        self.stack[-1][1].append(node)
        self.stack.append((tag, node["children"]))

    def handle_endtag(self, tag):
        if tag == self.stack[-1][0]:
            self.stack.pop()
        elif tag not in TAGS:
            self.handle_data("</" + tag + ">")


def parse(text):
    if "<" not in text and "&" not in text:
        return text, None
    parser = PostText()
    try:
        parser.feed(text)
        parser.close()
    except (ValueError, AssertionError):
        return text, None
    return "".join(parser.parts), parser.nodes if any(
        isinstance(v, dict) for v in parser.nodes
    ) else None
