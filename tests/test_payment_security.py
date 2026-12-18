import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode

from bot.db import Database
from bot.handlers.buy import valid_stars_order
from bot.web import parse_init_data


def signed_data(auth_date, user=None):
    fields = {"auth_date": str(auth_date), "user": json.dumps(user or {"id": 123})}
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", b"test-token", hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class InitDataTests(unittest.TestCase):
    def test_auth_date_and_signature(self):
        now = int(time.time())
        with patch("bot.web.settings", SimpleNamespace(bot_token="test-token")):
            valid = signed_data(now)
            self.assertEqual(parse_init_data(valid)["id"], 123)
            self.assertIsNone(parse_init_data(signed_data(now - 86401)))
            self.assertIsNone(parse_init_data(signed_data(now + 60)))
            self.assertIsNone(parse_init_data(valid + "&auth_date=1"))
            self.assertIsNone(parse_init_data(valid.replace("123", "124")))
            self.assertIsNone(parse_init_data(signed_data(now, {"id": "123"})))


class StarsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.database = Database()
        await self.database.connect(":memory:")
        self.db_patch = patch("bot.handlers.buy.db", self.database)
        self.db_patch.start()
        self.payment_id = await self.database.create_payment(
            123, "start", 60, "XTR", "stars", months=1, devices=2
        )

    async def asyncTearDown(self):
        self.db_patch.stop()
        await self.database.close()

    async def test_order_binding_and_replay(self):
        payload = f"order:{self.payment_id}"
        self.assertIsNotNone(await valid_stars_order(payload, 123, "XTR", 60))
        for invalid_payload, user, currency, amount in (
            ("sub:start", 123, "XTR", 60),
            (payload, 124, "XTR", 60),
            (payload, 123, "RUB", 60),
            (payload, 123, "XTR", 1),
        ):
            self.assertIsNone(await valid_stars_order(invalid_payload, user, currency, amount))
        self.assertTrue(await self.database.claim_stars_payment(self.payment_id, 123, 60, "XTR", "charge-1"))
        self.assertIsNone(await valid_stars_order(payload, 123, "XTR", 60))
        self.assertFalse(await self.database.claim_stars_payment(self.payment_id, 123, 60, "XTR", "charge-1"))
        other = await self.database.create_payment(123, "start", 60, "XTR", "stars", months=1, devices=2)
        self.assertFalse(await self.database.claim_stars_payment(other, 123, 60, "XTR", "charge-1"))
