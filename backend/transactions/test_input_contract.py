from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Card, Transaction


class InputContractTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="inputs"))

    def test_bad_filters_return_detail(self):
        for endpoint, params in (
            ("summary", {"card": 2**63}),
            ("alerts", {"card": -1, "min_score": "1.1", "ordering": "unknown", "status": "unknown"}),
            ("transactions", {"card": 0, "min_amount": "-1", "flagged": "maybe", "category": "unknown"}),
        ):
            for key, value in params.items():
                with self.subTest(endpoint=endpoint, key=key):
                    response = self.client.get(f"/api/{endpoint}/", {key: value})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(key, response.json()["detail"])

    def test_supported_filters_keep_pagination(self):
        for endpoint, params in (
            ("alerts", {"status": "open", "min_score": "1", "ordering": "-score"}),
            ("transactions", {"min_amount": "0.01", "flagged": "false", "category": "misc_pos"}),
        ):
            response = self.client.get(f"/api/{endpoint}/", params)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["results"], [])

    def test_invalid_writes_return_field_errors_without_creating_records(self):
        payment = dict(merchant="Shop", category="misc_pos", amount="1.00",
                       occurred_at="2026-01-01T00:00:00Z")
        for path, payload, field in (
            ("transactions", dict(payment, card=2**63), "card"),
            ("transactions", dict(payment, merch_lat=0), "merch_long"),
            ("transactions/process_notification", {"amount": "10", "merch_long": 0}, "merch_lat"),
            ("accounts/link-bank", {"account_number": "1234", "home_lat": 1}, "home_long"),
            ("accounts/link-bank", {"account_number": "abcd"}, "account_number"),
        ):
            with self.subTest(path=path, field=field):
                response = self.client.post(f"/api/{path}/", payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIsInstance(response.json()[field], list)
        self.assertFalse(Card.objects.exists())
        self.assertFalse(Transaction.objects.exists())
