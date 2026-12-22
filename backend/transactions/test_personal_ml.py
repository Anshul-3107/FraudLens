from datetime import datetime, timezone
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .ingest import ingest_transaction
from .models import Card, Transaction, UserBehaviorProfile
from .personal_ml_service import (
    determine_graduation_phase,
    train_personal_model_for_card,
    update_behavior_profile_online,
)

User = get_user_model()


class PersonalMlTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="personal_tester", password="password123")
        self.card = Card.objects.create(
            owner=self.user,
            card_ref="bank_test_1234",
            label="HDFC Bank A/c •• 1234",
            home_lat=19.0760,
            home_long=72.8777,
        )

    def test_determine_graduation_phase(self):
        for count, trained, phase in [(5, False, 1), (25, False, 2), (60, True, 3),
                                      (120, True, 4), (120, False, 2)]:
            self.assertEqual(determine_graduation_phase(count, trained), (phase, 1., 0.))

    def test_personal_evidence_cannot_create_or_suppress_alerts(self):
        from unittest.mock import patch
        from .personal_ml_service import PERSONAL_IF_FEATURES, score_personal_transaction
        UserBehaviorProfile.objects.create(card=self.card, total_txns=120,
            is_model_trained=True, model_artifact_path="mock")
        with patch("transactions.personal_ml_service.joblib.load") as load:
            for score, anomaly in [(0.01, 1.), (0.99, 0.)]:
                load.return_value.score_samples.return_value = [-anomaly]
                result = score_personal_transaction(self.card, dict.fromkeys(PERSONAL_IF_FEATURES, 1), score)
                self.assertEqual(result["personal_score"], anomaly)
                self.assertEqual(result["final_score"], score)

    def test_online_behavior_profile_update(self):
        t1 = datetime(2026, 1, 10, 14, 0, 0, tzinfo=timezone.utc)
        update_behavior_profile_online(self.card, 150.0, t1, "Starbucks", "food_dining")

        profile = UserBehaviorProfile.objects.get(card=self.card)
        self.assertEqual(profile.total_txns, 1)
        self.assertEqual(profile.avg_amount, 150.0)
        self.assertIn(14, profile.active_hours)
        self.assertIn("Starbucks", profile.frequent_merchants)

        # Add second transaction
        t2 = datetime(2026, 1, 10, 16, 0, 0, tzinfo=timezone.utc)
        update_behavior_profile_online(self.card, 250.0, t2, "Amazon", "shopping_net")
        profile.refresh_from_db()
        self.assertEqual(profile.total_txns, 2)
        self.assertEqual(profile.avg_amount, 200.0)
        self.assertIn(16, profile.active_hours)

    def test_ingest_transaction_populates_scoring_personal_metadata(self):
        t = datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc)
        txn, alert, result = ingest_transaction(
            card=self.card,
            occurred_at=t,
            merchant="Local Grocery",
            category="grocery_pos",
            amount=50.0,
        )
        self.assertIsNotNone(txn)
        self.assertIn("graduation_phase", result)
        self.assertIn("weights", result)
        self.assertEqual(result["graduation_phase"], 1)

        # Profile updated automatically
        profile = UserBehaviorProfile.objects.get(card=self.card)
        self.assertEqual(profile.total_txns, 1)

    def test_train_personal_model_requires_minimum_transactions(self):
        res = train_personal_model_for_card(self.card.id)
        self.assertFalse(res["success"])
        self.assertIn("At least 20 are required", res["error"])
