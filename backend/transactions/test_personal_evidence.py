import tempfile
from datetime import timedelta
from unittest.mock import patch

import pandas as pd
from django.test import TestCase, override_settings
from django.utils import timezone

from .advanced_service import advanced_features, score_advanced
from .management.commands.prepare_personal_evidence import history_for, save_model, training_frame
from .models import Card, Transaction, UserBehaviorProfile
from .personal_evidence import artifact_path, personal_evidence
from .personal_ml_service import PERSONAL_IF_FEATURES


class StubDetector:
    feature_names_in_ = PERSONAL_IF_FEATURES
    offset_ = -.6

    def score_samples(self, frame):
        return [-.95]


@override_settings(ML_NORMALIZE_CURRENCY=True)
class EvidenceTests(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(override_settings(ML_PERSONAL_DIR=directory.name))
        self.card = Card.objects.create(card_ref="example")
        self.now = timezone.now().replace(microsecond=0)
        self.event = dict(card=self.card, merchant="shop", amount_usd=10,
                          category="food_dining", occurred_at=self.now)
        for i in range(24):
            Transaction.objects.create(card=self.card, amount=850, currency="INR", source="sms",
                                       scoring_fx={"rate": 85}, merchant="shop", category="food_dining",
                                       is_fraud_label=i == 3, trans_ref=str(i),
                                       occurred_at=self.now-timedelta(hours=i))
        self.history, self.targets = history_for(self.card, self.now)
        self.features = advanced_features(**self.event)

    def read(self, at=None, n=23):
        return personal_evidence(self.card, at or self.now, self.features, n)

    def test_window_and_units(self):
        self.assertEqual(len(self.history), 23)
        self.assertEqual(len(self.targets), 22)
        frame = training_frame(self.card, self.history, self.targets)
        self.assertTrue((frame.amt == 10).all())
        self.assertEqual(frame.iloc[0].txn_count_24h, 0)
        self.assertEqual(frame.iloc[-1].txn_count_24h, 22)

    def test_no_fallback_to_foreign_or_future_artifact(self):
        self.assertEqual(self.read()["status"], "missing")
        self.assertEqual(self.read(n=19)["status"], "insufficient_history")
        save_model(self.card, self.targets, StubDetector())
        self.assertEqual(self.read(self.targets[-1][0].occurred_at)["status"], "future_history")
        self.assertTrue(self.read()["unusual"])
        self.card.owner_id = 123
        self.assertEqual(self.read()["status"], "incompatible")
        self.card.card_ref = "unreg_example"
        self.assertEqual(self.read()["status"], "unregistered")

    def test_broken_model(self):
        path = artifact_path(self.card)
        path.parent.mkdir(parents=True)
        path.write_bytes(b"broken")
        self.assertEqual(self.read(), {"status": "error"})

    @patch("transactions.advanced_service.advanced_reasons", return_value=[])
    @patch("transactions.advanced_service.predict_advanced")
    def test_anomaly_never_changes_risk(self, predict, reasons):
        predict.return_value = pd.DataFrame([dict(raw=.1, platt=.03, iso_score=.2)])
        before = score_advanced(**self.event)
        save_model(self.card, self.targets, StubDetector())
        after = score_advanced(**self.event)
        self.assertTrue(after.pop("personal_evidence")["unusual"])
        self.assertEqual(before.pop("personal_evidence")["status"], "missing")
        self.assertEqual(before, after)
        self.assertEqual(after["fraud_probability"], .03)
        self.assertFalse(after["flagged"])
        self.assertFalse(UserBehaviorProfile.objects.exists())
