from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Card, Transaction


@override_settings(ML_LEGACY_UPLOAD_USD=True)
class DashboardTests(APITestCase):
    def test_summary_streams_multiple_batches_and_reflects_new_currency(self):
        for i in range(260):
            self.payment(str(i), 85, "INR", {"rate": 85, "batch": i})
        first = self.client.get("/api/summary/").json()
        self.assertEqual((first["currency"], first["total_spend"]), ("INR", 22100))
        self.payment("usd", 5, "USD")
        second = self.client.get("/api/summary/").json()
        self.assertEqual((second["currency"], second["total_spend"]), ("USD", 265))
        self.assertEqual(second["monthly"][0]["count"], 261)

    def setUp(self):
        user = get_user_model().objects.create_user(username="dashboard")
        self.client.force_authenticate(user)
        self.card = Card.objects.create(owner=user, card_ref="dashboard")
        self.when = datetime(2025, 2, 1, tzinfo=timezone.utc)

    def payment(self, ref, amount, code, fx=None, source="sms", **kwargs):
        return Transaction.objects.create(
            card=self.card, trans_ref=ref, merchant="Shop", amount=amount, currency=code,
            scoring_fx=fx, source=source, category=kwargs.get("category", "grocery_pos"),
            occurred_at=kwargs.get("when", self.when))

    @patch("transactions.fx.urlopen", side_effect=AssertionError("Must use recorded rates"))
    def test_mixed_currency_months_and_categories(self, fetch):
        self.payment("a", 10, "USD", when=self.when-timedelta(microseconds=1))
        self.payment("b", 850, "INR", {"rate": 85})
        self.payment("c", 800, "INR", {"rate": 80}, category="food_dining")
        data = self.client.get("/api/summary/").json()
        self.assertEqual((data["currency"], data["total_spend"], data["transaction_count"]),
                         ("USD", 30, 3))
        self.assertEqual(data["estimated_fx_count"], 0)
        self.assertEqual(data["by_category"], [
            {"category": "grocery_pos", "total": 20, "count": 2},
            {"category": "food_dining", "total": 10, "count": 1}])
        self.assertEqual(data["monthly"], [
            {"month": "2025-01", "total": 10, "count": 1},
            {"month": "2025-02", "total": 20, "count": 2}])
        fetch.assert_not_called()

    def test_legacy_and_estimated_conversions(self):
        self.payment("a", 5, "INR", source="upload")
        self.payment("b", 865, "INR")
        self.payment("c", 865, "INR", {"rate": 86.5, "source": "fallback"})
        data = self.client.get("/api/summary/").json()
        self.assertEqual((data["currency"], data["total_spend"], data["estimated_fx_count"]),
                         ("USD", 25, 2))

    def test_date_boundaries_match_list_and_keep_inr(self):
        self.payment("a", 1, "USD", when=self.when-timedelta(microseconds=1))
        self.payment("b", 40, "INR")
        self.payment("c", 50, "INR", when=self.when+timedelta(days=1, microseconds=-1))
        self.payment("d", 1, "USD", when=self.when+timedelta(days=1))
        params = {"date_from": "2025-02-01", "date_to": "2025-02-01"}
        result = self.client.get("/api/summary/", params).json()
        self.assertEqual((result["currency"], result["total_spend"]), ("INR", 90))
        listing = self.client.get("/api/transactions/", params).json()
        self.assertEqual(listing["count"], result["transaction_count"])
        self.assertEqual(listing["count"], 2)

    def test_unknown_currency_never_silently_added(self):
        self.payment("a", 50, "XYZ")
        self.assertEqual(self.client.get("/api/summary/").status_code, 422)
