from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from .fx import FALLBACK, historical_usd, snapshot
from .ingest import ingest_transaction
from .models import Card, Transaction, UserBehaviorProfile


@override_settings(ML_NORMALIZE_CURRENCY=True, ML_LEGACY_UPLOAD_USD=True)
class CurrencyTests(TestCase):
    def setUp(self):
        self.now = datetime(2025, 2, 4, 12, tzinfo=timezone.utc)
        self.card = Card.objects.create(card_ref="fx")
        self.args = dict(card=self.card, occurred_at=self.now, merchant="shop", category="food_dining")
        cache.clear()
        self.addCleanup(cache.clear)

    @patch("transactions.fx.urlopen")
    def test_quote_cached_and_replayed(self, fetch):
        fetch.return_value = BytesIO(b'{"base":"USD","date":"2025-02-03","rates":{"INR":85}}')
        txn, _, result = ingest_transaction(**self.args, currency="INR", amount=850)
        txn.refresh_from_db()
        self.assertEqual((txn.currency, txn.amount), ("INR", 850))
        self.assertEqual(result["features"]["amt"], 10)
        self.assertEqual(snapshot("INR", self.now), txn.scoring_fx)
        self.assertEqual(historical_usd(txn.amount, "INR", txn.source, txn.scoring_fx), 10)
        fetch.assert_called_once()

    @patch("transactions.fx.urlopen")
    def test_stale_and_outage(self, fetch):
        fetch.return_value = BytesIO(b'{"base":"USD","date":"2024-12-01","rates":{"INR":90}}')
        self.assertEqual(snapshot("INR", self.now)["source"], "fallback")
        fetch.side_effect = TimeoutError()
        self.assertEqual(snapshot("EUR", self.now + timedelta(days=1))["rate"], FALLBACK["EUR"])
        with self.assertRaises(ValueError):
            snapshot("XYZ", self.now)

    @patch("transactions.fx.urlopen")
    def test_interrupted_response_and_negative_cache(self, fetch):
        from http.client import IncompleteRead
        fetch.side_effect = IncompleteRead(b"partial")
        for _ in range(2):
            self.assertEqual(snapshot("INR", self.now)["source"], "fallback")
        fetch.assert_called_once()

    @patch("transactions.fx.urlopen")
    def test_cache_outage_preserves_valid_quote(self, fetch):
        fetch.return_value = BytesIO(b'{"base":"USD","date":"2025-02-04","rates":{"INR":84}}')
        with patch("transactions.fx.cache") as broken:
            broken.get.side_effect = broken.set.side_effect = ConnectionError()
            self.assertEqual(snapshot("INR", self.now)["rate"], 84)

    def test_invalid_rates_cannot_poison_scoring(self):
        for value in [True, -1, 0, float("nan"), float("inf"), "85", 1e-300]:
            cache.set("ml-fx-usd-v1-2025-02-04", {"date": "2025-02-04", "rates": {"INR": value}})
            self.assertEqual(snapshot("INR", self.now)["source"], "fallback")
            self.assertIsNone(historical_usd(100, "INR", "sms", {"rate": value}))

    @patch("transactions.fx.urlopen", side_effect=AssertionError("history must be offline"))
    def test_mixed_history_and_legacy_model_isolation(self, fetch):
        for i in range(52):
            code, value, fx = [("USD", 10, None), ("INR", 800, {"rate": 80})][i % 2]
            Transaction.objects.create(**{**self.args, "occurred_at": self.now - timedelta(days=i+1)},
                                       currency=code, amount=value, scoring_fx=fx,
                                       trans_ref=str(i), source="sms")
        Transaction.objects.create(**self.args, amount=10000, trans_ref="same-time")
        old = UserBehaviorProfile.objects.create(card=self.card, total_txns=53, avg_amount=500,
                                                is_model_trained=True, model_artifact_path="legacy")
        _, _, result = ingest_transaction(**self.args, amount=30, currency="USD")
        self.assertEqual(result["features"]["amt_ratio_to_mean"], 3)
        self.assertEqual(result["features"]["amt_zscore"], 20)
        self.assertEqual(result["graduation_phase"], 2)
        self.assertAlmostEqual(result["personal_score"], .2)
        old.refresh_from_db()
        self.assertEqual(old.model_artifact_path, "legacy")

    def test_legacy_sources(self):
        self.assertEqual(historical_usd(865, "INR", "sms", None), 10)
        for source in ("simulated", "upload", "aa_sandbox"):
            self.assertEqual(historical_usd(865, "INR", source, None), 865)
        with override_settings(ML_LEGACY_UPLOAD_USD=False):
            self.assertEqual(historical_usd(865, "INR", "upload", None), 10)

    @override_settings(ML_NORMALIZE_CURRENCY=False)
    @patch("transactions.fx.urlopen", side_effect=AssertionError("legacy path must be offline"))
    def test_disabled(self, fetch):
        txn, _, result = ingest_transaction(**self.args, amount=865, currency="INR")
        self.assertEqual(result["features"]["amt"], 865)
        self.assertIsNone(txn.scoring_fx)

    @patch("transactions.fx.urlopen")
    def test_api_currency_and_dedup(self, fetch):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient

        fetch.return_value = BytesIO(b'{"base":"USD","date":"2025-02-04","rates":{"INR":85}}')
        self.card.owner = get_user_model().objects.create(username="fx")
        self.card.save()
        client = APIClient()
        client.force_authenticate(user=self.card.owner)
        payload = dict(card=self.card.id, amount="850.00", occurred_at=self.now.isoformat(),
                       merchant="shop", category="food_dining")
        url = "/api/transactions/"
        manual = client.post(url, payload, format="json")
        self.assertEqual(manual.status_code, 201, manual.data)
        self.assertEqual(manual.data["transaction"]["currency"], "USD")
        notify = url + "process_notification/"
        response = client.post(notify, dict(payload, currency="INR"), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.card.transactions.count(), 2)
        self.assertEqual(self.card.transactions.get(currency="INR").scoring_fx["rate"], 85)
        self.assertEqual(client.post(notify, dict(payload, currency="XYZ"), format="json").status_code, 400)

    @patch("urllib.request.urlopen")
    def test_display_rates_reject_partial_live_quote(self, fetch):
        import json
        quote = {"date": datetime.now(timezone.utc).date().isoformat(), "base": "USD",
                 "rates": {"INR": 90}}
        fetch.return_value = BytesIO(json.dumps(quote).encode())
        data = self.client.get("/api/exchange-rates/").json()
        self.assertEqual(data["source"], "fallback")
        self.assertEqual(data["rates"], FALLBACK)
        cache.clear()
        quote["rates"] = dict(FALLBACK, INR=90)
        fetch.return_value = BytesIO(json.dumps(quote).encode())
        data = self.client.get("/api/exchange-rates/").json()
        self.assertEqual(data["source"], "live_ecb")
        self.assertEqual(data["rates"]["INR"], 90)
