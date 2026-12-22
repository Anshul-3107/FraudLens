"""Release-specific, deterministic predictions with no external datasets or fitting."""
from datetime import datetime, timezone
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings

from .advanced_service import predict_advanced
from .ingest import ingest_transaction
from .ml_service import get_bundle, score_transaction
from .models import Alert, Card, Transaction


@override_settings(FRAUDLENS_ENV="staging", FRAUDLENS_MODEL_MODE="ensemble",
                   ML_NORMALIZE_CURRENCY=True, ADVANCED_DECISIONS_ENABLED=False,
                   ADVANCED_SHADOW_ENABLED=False, SHADOW_MODE_ENABLED=False)
class ModelReleaseTests(TestCase):
    def setUp(self):
        self.event = dict(card=Card.objects.create(card_ref="release"),
                          occurred_at=datetime(2025, 2, 4, 12, tzinfo=timezone.utc),
                          merchant="shop", category="grocery_pos")

    def test_frozen_predictions_and_shared_inference(self):
        for amount, baseline, raw, calibrated in [
            (10, .29845676, .43586391, .12923462),
            (100, .00090889, .00175543, .00110939),
            (920, .99992526, .99991751, .99716651),
        ]:
            with self.subTest(amount=amount):
                capture = {}
                score = score_transaction(**self.event, amount=amount, capture=capture)
                self.assertNotIn("history", capture)
                self.assertAlmostEqual(score["score"], baseline, delta=1e-6)
                rows = [capture["features"]]
                independent = predict_advanced(rows).iloc[0]
                with patch.object(get_bundle().iso, "score_samples", side_effect=AssertionError):
                    shared = predict_advanced(rows, shared_iso=capture["iso"]).iloc[0]
                self.assertEqual(shared.to_dict(), independent.to_dict())
                self.assertAlmostEqual(shared.raw, raw, delta=1e-6)
                self.assertAlmostEqual(shared.platt, calibrated, delta=1e-6)

    def test_promotion_failure_and_rollback(self):
        # Equal timestamps ensure all three requests see identical prior history.
        def submit():
            return ingest_transaction(**self.event, currency="USD", amount=10)

        _, original, baseline = submit()
        self.assertAlmostEqual(original.threshold, .2)
        with override_settings(ADVANCED_DECISIONS_ENABLED=True):
            self.assertEqual(self.client.get("/api/health/").status_code, 200)
            _, alert, candidate = submit()
            self.assertEqual(len(candidate["features"]), 23)
            self.assertAlmostEqual(alert.threshold, .16)
            self.assertAlmostEqual(alert.score, .43586391, delta=1e-6)
            self.assertTrue(candidate["reasons"])
            with patch("transactions.advanced_service._bundle", side_effect=ValueError):
                self.assertEqual(self.client.get("/api/health/").status_code, 503)
                with self.assertRaises(ValueError):
                    submit()
                self.assertEqual(Transaction.objects.count(), 2)
                self.assertEqual(Alert.objects.count(), 2)
        with patch("transactions.advanced_service._bundle", side_effect=AssertionError):
            self.assertEqual(self.client.get("/api/health/").status_code, 200)
            _, restored, result = submit()
            self.assertEqual(result, baseline)
            self.assertEqual(restored.score, original.score)

    def test_alert_creation_changes_only_during_promotion(self):
        for promoted in (False, True, False):
            with override_settings(ADVANCED_DECISIONS_ENABLED=promoted):
                txn, alert, result = ingest_transaction(**self.event, currency="USD", amount=7)
                expected = .19118898 if promoted else .03728218
                self.assertAlmostEqual(result["score"], expected, delta=1e-6)
                self.assertEqual(result["flagged"], promoted)
                self.assertEqual(alert is not None, promoted)
                self.assertEqual(Alert.objects.filter(transaction=txn).exists(), promoted)
        self.assertEqual(Alert.objects.count(), 1)

    @override_settings(ADVANCED_DECISIONS_ENABLED=True)
    def test_invalid_activation_rejected(self):
        for change in [dict(FRAUDLENS_ENV="production"), dict(ML_NORMALIZE_CURRENCY=False),
                       dict(ADVANCED_SHADOW_ENABLED=True), dict(SHADOW_MODE_ENABLED=True),
                       dict(FRAUDLENS_MODEL_MODE="standalone_candidate")]:
            with override_settings(**change), self.assertRaises(ImproperlyConfigured):
                score_transaction(**self.event, amount=10)
