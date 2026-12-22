"""Django history vs independent batch calculations, using an isolated test DB."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import skipUnless

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.test import TestCase, override_settings

from .advanced_service import advanced_features, predict_advanced, score_advanced
from .ml_service import _load_module, compute_features, get_bundle
from .models import Card, Transaction, UserBehaviorProfile

ROOT = Path(settings.ML_ARTIFACTS_DIR)
FOLDER = ROOT / "advanced_experiment"


@override_settings(ML_NORMALIZE_CURRENCY=False)
class AdvancedParity(TestCase):
    def test_boundaries_mixed_currency_and_isolation(self):
        t = datetime(2025, 2, 8, 12, tzinfo=timezone.utc)
        card = Card.objects.create(card_ref="one")
        other = Card.objects.create(card_ref="two")
        for i, age in enumerate([604801, 604800, 86400, 601, 600, 1, 0, -1, 90]):
            Transaction.objects.create(card=other if i == 8 else card, trans_ref=str(i),
                                       occurred_at=t-timedelta(seconds=age), merchant="store",
                                       category="food_dining", amount=850, currency="INR",
                                       source="sms", scoring_fx={"rate": 85})
        event = dict(card=card, occurred_at=t.astimezone(timezone(timedelta(hours=5, minutes=30))),
                     merchant="store", category="food_dining")
        with self.assertNumQueries(1):
            row = advanced_features(**event, amount_usd=10)
        self.assertEqual(len(row), 23)
        self.assertEqual(row["mean_amount_7d"], 10)
        self.assertEqual(row["txn_count_10m"], 2)
        self.assertEqual(row["category_amount_ratio"], 1)
        self.assertEqual(row["amount_percentile"], .5)
        self.assertEqual(row["amount_cv"], 0)
        self.assertEqual(row["hour"], 12)
        self.assertAlmostEqual(row["hour_share"], 2/6)
        self.assertAlmostEqual(row["spend_acceleration"], np.log1p(40)-np.log1p(10/6), places=6)
        self.assertAlmostEqual(row["merchant_days_since"], 1/86400)
        self.assertEqual(len(compute_features(**event, amount=10)), 14)
        with self.assertRaises(ValueError):
            advanced_features(**event, amount_usd=float("nan"))

    def test_first_event(self):
        card = Card.objects.create(card_ref="empty")
        row = advanced_features(card=card, occurred_at=datetime.now(timezone.utc),
                                merchant="store", category="food_dining", amount_usd=1)
        self.assertEqual(row["amount_percentile"], .5)
        self.assertEqual(row["merchant_days_since"], -1.)
        self.assertEqual(row["category_amount_ratio"], 1.)
        self.assertEqual(row["spend_acceleration"], 0.)
        self.assertEqual(row["merchant_share"], 0.)

    @skipUnless(os.getenv("RUN_ADVANCED_REPLAY") == "1", "requires local raw files and calibrated artifacts")
    def test_dataset_replay(self):
        ml = get_bundle().features
        extra = _load_module("fraudlens_advanced_features", "advanced_features.py")
        parts = []
        ids = None
        for file in ("fraudTrain.csv", "fraudTest.csv"):
            for chunk in pd.read_csv(ROOT.parent / "data/raw" / file, chunksize=100000,
                                     parse_dates=["trans_date_trans_time"]):
                if ids is None:
                    ids = chunk.cc_num.unique()[:5]
                parts.append(chunk.loc[chunk.cc_num.isin(ids)].copy())
        batch = ml.build_features(pd.concat(parts, ignore_index=True))
        batch[extra.NAMES] = extra.build(batch)
        rows, indices = [], []
        for cc, group in batch.groupby("cc_num"):
            first = group.iloc[0]
            card = Card.objects.create(card_ref=str(cc), home_lat=first.lat, home_long=first.long)
            Transaction.objects.bulk_create([
                Transaction(card=card, trans_ref=r.trans_num, merchant=r.merchant,
                            category=r.category, amount=r.amt, currency="USD",
                            occurred_at=r.trans_date_trans_time.to_pydatetime().replace(tzinfo=timezone.utc))
                for r in group.itertuples()])
            sample = pd.concat([group.head(16), group.tail(4), group[group.is_fraud == 1].head(10),
                                group.sample(min(20, len(group)), random_state=42)])
            for r in sample.loc[~sample.index.duplicated()].itertuples():
                event = dict(card=card, merchant=r.merchant, category=r.category, amount_usd=r.amt,
                             merch_lat=r.merch_lat, merch_long=r.merch_long,
                             occurred_at=r.trans_date_trans_time.to_pydatetime().replace(tzinfo=timezone.utc))
                rows.append(advanced_features(**event))
                indices.append(r.Index)
        expected = batch.loc[indices, ml.FEATURES + extra.NAMES].copy()
        actual = pd.DataFrame(rows, index=indices)
        for key in expected:
            np.testing.assert_allclose(actual[key], expected[key], atol=1e-6, rtol=1e-6, err_msg=key)
        iso = joblib.load(ROOT / "isolation_forest.joblib")
        expected["iso_score"] = -iso.score_samples(expected[iso.feature_names_in_])
        model = joblib.load(FOLDER / "combined.joblib")
        raw = model.predict_proba(expected[model.feature_names_in_])[:, 1].astype(float)
        a, b = json.loads((FOLDER / "calibration/calibrators.json").read_text())["specs"]["platt"]["weights"]
        p = np.clip(raw, 1e-12, 1-1e-12)
        calibrated = 1 / (1 + np.exp(-(a*np.log(p/(1-p))+b)))
        got = predict_advanced(rows)
        for key, values in [("iso_score", expected.iso_score), ("raw", raw), ("platt", calibrated)]:
            np.testing.assert_allclose(got[key], values, atol=1e-7, rtol=0, err_msg=key)
        explanation = _load_module("explain", "explain.py")
        shap = explanation.shap_contribs(model, expected)
        margins = model.predict(expected[model.feature_names_in_], output_margin=True)
        np.testing.assert_allclose(shap.sum(axis=1), margins, atol=1e-4, rtol=1e-5)
        self.assertAlmostEqual(score_advanced(**event)["raw"], raw[-1])
        top = int(np.argmax(raw))
        target = batch.loc[indices[top]]
        actual_score = score_advanced(card=Card.objects.get(card_ref=str(target.cc_num)),
                                      occurred_at=target.trans_date_trans_time.to_pydatetime().replace(tzinfo=timezone.utc),
                                      amount_usd=target.amt, merchant=target.merchant, category=target.category,
                                      merch_lat=target.merch_lat, merch_long=target.merch_long)
        self.assertTrue(actual_score["reasons"])
        self.assertLessEqual(len(actual_score["reasons"]), 3)
        weights = dict(zip(model.feature_names_in_, shap[top, :-1]))
        for reason in actual_score["reasons"]:
            members = explanation.GROUPS.get(reason["factor"], [reason["factor"]])
            self.assertAlmostEqual(reason["impact"], sum(float(weights[k]) for k in members), delta=.00051)
        self.assertFalse(UserBehaviorProfile.objects.exists())
        print("Parity rows", len(rows), "historical events", len(batch), "frauds", batch.loc[indices].is_fraud.sum(),
              "max raw difference", abs(got.raw - raw).max())
