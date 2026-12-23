from django.test import SimpleTestCase
from django.urls import Resolver404, resolve


class RemovedBankLinkTests(SimpleTestCase):
    def test_manual_linking_has_no_route(self):
        for prefix in ("/api/", "/api/v1/"):
            with self.subTest(prefix=prefix), self.assertRaises(Resolver404):
                resolve(prefix + "accounts/link-bank/")
