import base64
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from aiohttp import web
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from staging_auth import verify


class TelegramStagingAuthTest(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.enterContext(patch("staging_auth.TELEGRAM_KEY", self.key.public_key()))
        self.enterContext(patch("staging_auth.time.time", return_value=1750000000))
        self.user = '{"id":1234567890123,"first_name":"Катя + Alex"}'

    def signed(self, user=None, date=1750000000):
        user = self.user if user is None else user
        message = f"12345:WebAppData\nauth_date={date}\nquery_id=q=1\nuser={user}"
        signature = base64.urlsafe_b64encode(self.key.sign(message.encode()))
        return {
            "user": user,
            "query_id": "q=1",
            "hash": "ignored",
            "auth_date": date,
            "signature": signature.decode().rstrip("="),
        }

    def test_canonical_replay_key(self):
        fields = self.signed()
        uid, replay = verify(urlencode(fields), 12345)
        self.assertEqual(uid, 1234567890123)
        self.assertTrue(replay)
        fields["signature"] += "=="
        del fields["hash"]
        second = urlencode(list(reversed(fields.items()))).replace("+", "%20")
        self.assertEqual(verify(second, 12345), (uid, replay))

    def test_unauthorized(self):
        data = urlencode(self.signed())
        for invalid in (
            None,
            "",
            "a=b",
            data.replace("1234567890123", "1234567890124"),
            data.replace("signature=", "signature=+"),
            data + "&user=other",
            data + "&%75ser=other",
            data + "&signature=mock",
            data + "&hash=another",
            data + "&query_id=q",
            data + "&extra=%0A",
            data + "&extra=%FE",
        ):
            with self.subTest(data=invalid), self.assertRaises(web.HTTPUnauthorized):
                verify(invalid, 12345)
        for bot_id in (12346, 0, False, "12345"):
            with self.subTest(bot=bot_id), self.assertRaises(web.HTTPUnauthorized):
                verify(data, bot_id)

    def test_expiry(self):
        for drift in (-300, 15):
            verify(urlencode(self.signed(date=1750000000 + drift)), 12345)
        for drift in (-301, 16):
            with self.assertRaises(web.HTTPUnauthorized):
                verify(urlencode(self.signed(date=1750000000 + drift)), 12345)

    def test_invalid_signed_user(self):
        for user in (
            "{}",
            "null",
            "[]",
            '{"id":true}',
            '{"id":"12345"}',
            '{"id":-5}',
            '{"id":0}',
            '{"id":123,"id":456}',
            '{"id":4503599627370496}',
        ):
            with self.subTest(user=user), self.assertRaises(web.HTTPUnauthorized):
                verify(urlencode(self.signed(user=user)), 12345)
