from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from django.test import TestCase

from .advanced_explain import descriptions, explain
from .advanced_service import advanced_features
from .ml_service import _load_module, get_bundle
from .models import Card, Transaction


class ExplanationTests(TestCase):
    def setUp(self):
        self.card = Card.objects.create(card_ref="explain")
        self.now = datetime(2025, 1, 20, 12, tzinfo=timezone.utc)
        self.extra = _load_module("fraudlens_advanced_features", "advanced_features.py")
        self.base = get_bundle().features
        self.cols = self.base.FEATURES + ["iso_score"] + self.extra.NAMES

    def event(self, n):
        for i in range(n):
            Transaction.objects.create(card=self.card, merchant="shop", category="food_dining",
                                       amount=850, currency="INR", source="sms", scoring_fx={"rate": 85},
                                       occurred_at=self.now - timedelta(days=i, minutes=5), trans_ref=str(i))
        ctx = {}
        row = advanced_features(card=self.card, merchant="shop", category="food_dining",
                                amount_usd=30, occurred_at=self.now, context=ctx)
        return dict(row, iso_score=.5), ctx

    def test_no_fabricated_baselines(self):
        row, ctx = self.event(0)
        texts = descriptions(row, ctx)
        self.assertFalse(set(self.extra.NAMES).intersection(texts))
        self.assertNotIn("location", texts)
        row, ctx = self.event(1)
        texts = descriptions(row, ctx)
        for name in ("category_amount_ratio", "spend_acceleration", "amount_cv"):
            self.assertNotIn(name, texts)

    def test_history_and_groups(self):
        row, ctx = self.event(7)
        texts = descriptions(row, ctx)
        self.assertIn("USD 10.00", texts["mean_amount_7d"])
        self.assertIn("USD 30.00", texts["category_amount_ratio"])
        self.assertIn("0 of 7", texts["hour_share"])  # 11:55 is outside the noon hour
        model = SimpleNamespace(feature_names_in_=self.cols)
        for key in self.extra.NAMES:
            values = np.zeros((1, len(self.cols)+1))
            values[0, self.cols.index(key)] = .75
            values[0, self.cols.index("amt")] = .7
            values[0, self.cols.index("log_amt")] = -.8
            values[0, -1] = 5
            with patch.object(_load_module("explain", "explain.py"), "shap_contribs", return_value=values):
                self.assertEqual(explain(model, row, ctx), [dict(factor=key, impact=.75, text=texts[key])])
