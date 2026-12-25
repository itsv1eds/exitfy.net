import base64
import hashlib
import json
import re
import time
from urllib.parse import parse_qsl

from aiohttp import web
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

TELEGRAM_KEY = Ed25519PublicKey.from_public_bytes(
    bytes.fromhex("e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d")
)


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def verify(data: str, bot_id: int) -> tuple[int, str]:
    try:
        if type(bot_id) is not int or not 0 < bot_id < 2**52:
            raise ValueError
        if not isinstance(data, str) or not 0 < len(data) <= 65536:
            raise ValueError
        fields = _unique(
            parse_qsl(
                data,
                strict_parsing=True,
                keep_blank_values=True,
                errors="strict",
                max_num_fields=64,
            )
        )
        encoded = fields.pop("signature")
        fields.pop("hash", None)
        if not re.fullmatch(r"[A-Za-z0-9_-]{86}(?:==)?", encoded):
            raise ValueError
        signature = base64.urlsafe_b64decode(encoded[:86] + "==")
        lines = [f"{bot_id}:WebAppData"]
        for key, value in sorted(fields.items()):
            if not re.fullmatch(r"[a-zA-Z0-9_]+", key) or "\n" in value or "\r" in value:
                raise ValueError
            lines.append(f"{key}={value}")
        message = "\n".join(lines).encode()
        TELEGRAM_KEY.verify(signature, message)
        if not re.fullmatch(r"[0-9]{1,12}", fields["auth_date"]):
            raise ValueError
        if not -15 <= time.time() - int(fields["auth_date"]) <= 300:
            raise ValueError
        user = json.loads(fields["user"], object_pairs_hook=_unique)
        uid = user["id"]
        if type(uid) is not int or not 0 < uid < 2**52:
            raise ValueError
        return uid, hashlib.sha256(message).hexdigest()
    except (InvalidSignature, ValueError, TypeError, KeyError, RecursionError):
        raise web.HTTPUnauthorized() from None
