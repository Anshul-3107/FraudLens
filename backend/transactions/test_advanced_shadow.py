import json
import os
import tempfile
import threading
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

import pandas as pd
from django.db import transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from . import advanced_shadow as shadow
from .ingest import ingest_transaction
from .management.commands.advanced_shadow_report import summarize
from .models import Alert, Card, Transaction, UserBehaviorProfile


@override_settings(FRAUDLENS_ENV="staging", ADVANCED_SHADOW_ENABLED=True, ML_NORMALIZE_CURRENCY=True,
                   FRAUDLENS_MODEL_MODE="ensemble", SHADOW_MODE_ENABLED=False)
class ShadowTests(TransactionTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.enterContext(override_settings(ADVANCED_SHADOW_DIR=self.directory))
        self.addCleanup(self.close_sink)
        self.card = Card.objects.create(card_ref="sensitive-123")
        self.args = dict(card=self.card, occurred_at=timezone.now(), amount=14.23, currency="USD",
                         merchant="sensitive-shop", category="food_dining")

    def close_sink(self):
        shadow._sink(self.directory, os.getpid()).close()
        shadow._sink.cache_clear()

    def drain(self):
        shadow.drain(timeout=30)

    def test_gates(self):
        for changes in [dict(FRAUDLENS_ENV="production"), dict(ADVANCED_SHADOW_ENABLED=False),
                        dict(ML_NORMALIZE_CURRENCY=False), dict(SHADOW_MODE_ENABLED=True),
                        dict(FRAUDLENS_MODEL_MODE="standalone_candidate")]:
            with override_settings(**changes), patch.object(shadow, "_submit") as submit:
                self.assertFalse(shadow.enabled())
                shadow.schedule(None, None, 0)
                submit.assert_not_called()

    def test_rollback(self):
        with patch.object(shadow, "_submit") as submit:
            with transaction.atomic():
                ingest_transaction(**self.args)
                submit.assert_not_called()
                transaction.set_rollback(True)
            submit.assert_not_called()
            self.assertFalse(Transaction.objects.exists())

    def test_queue_full(self):
        with patch.object(shadow, "_slots", threading.BoundedSemaphore(0)), patch.object(shadow._pool, "submit") as submit:
            txn, _, _ = ingest_transaction(**self.args)
            self.assertTrue(txn.pk)
            submit.assert_not_called()

    def test_slow_failure(self):
        started, finish = threading.Event(), threading.Event()

        def fail(rows, **kwargs):
            started.set()
            if not finish.wait(8):
                raise TimeoutError()
            raise RuntimeError("sensitive failure")

        with patch("transactions.advanced_service.predict_advanced", side_effect=fail):
            try:
                txn, alert, result = ingest_transaction(**self.args)
                self.assertTrue(started.wait(4))
                self.assertEqual(Alert.objects.filter(transaction=txn).exists(), result["flagged"])
                self.assertEqual(alert is not None, result["flagged"])
            finally:
                finish.set()
                self.drain()
        self.assertEqual(summarize(self.directory)["events"], {"error": 1})
        event = next(self.directory.glob("*.jsonl")).read_text()
        self.assertNotIn("sensitive", event)
        self.assertEqual(json.loads(event)["error_type"], "RuntimeError")

    @skipUnless(os.getenv("RUN_ADVANCED_REPLAY") == "1", "requires local candidate artifacts")
    def test_saved_artifacts(self):
        txn, alert, result = ingest_transaction(**self.args)
        self.drain()
        log = next(self.directory.glob("*.jsonl")).read_text()
        row = json.loads(log)
        self.assertEqual(row["status"], "ok", row)
        self.assertEqual(row["baseline_final"], result["score"])
        self.assertEqual(row["candidate_flag"], row["raw"] >= .16)
        self.assertNotIn("sensitive", log)
        self.assertFalse(set(row) & {"pk", "transaction_id", "amount", "inputs", "features", "merchant"})
        self.assertEqual(summarize(self.directory)["labeled_rows"], 0)
        self.assertEqual(UserBehaviorProfile.objects.get(card=self.card).total_txns, 1)
        self.assertEqual(Alert.objects.count(), int(result["flagged"]))

    def test_disagreement_both_directions(self):
        from .ml_service import score_transaction
        prod = score_transaction(**{key: value for key, value in self.args.items() if key != "currency"})
        for flagged in [True, False]:
            score = .95 if flagged else .01
            baseline = dict(prod, score=score, global_score=score, flagged=flagged)
            candidate = pd.DataFrame(dict(raw=[1-score], platt=[score]))
            with patch("transactions.ingest.score_transaction", return_value=baseline), \
                    patch("transactions.advanced_service.advanced_reasons",
                          return_value=[dict(factor="hour_share", impact=.5, text="sensitive")]), \
                    patch("transactions.advanced_service.predict_advanced", return_value=candidate):
                txn, alert, result = ingest_transaction(**self.args)
                self.drain()
            self.assertEqual(result["score"], score)
            self.assertEqual(Alert.objects.filter(transaction=txn).exists(), flagged)
            if flagged:
                self.assertEqual(alert.score, score)
        report = summarize(self.directory)
        self.assertEqual(report["candidate_only"], 1)
        self.assertEqual(report["baseline_only"], 1)
        self.assertEqual(report["mean_disagreement"], 1)
        self.assertEqual(report["factor_counts"], {"hour_share": 1})
        self.assertNotIn("sensitive", next(self.directory.glob("*.jsonl")).read_text())

    def test_explanation_failure_keeps_scores(self):
        prediction = pd.DataFrame(dict(raw=[.95], platt=[.75]))
        with patch("transactions.advanced_service.predict_advanced", return_value=prediction), \
                patch("transactions.advanced_service.advanced_reasons", side_effect=RuntimeError("private")):
            ingest_transaction(**self.args)
            self.drain()
        report = summarize(self.directory)
        self.assertEqual(report["events"], {"ok": 1})
        self.assertEqual(report["explanation_errors"], 1)
        self.assertNotIn("private", next(self.directory.glob("*.jsonl")).read_text())

    @patch("transactions.advanced_service.predict_advanced")
    def test_late_arrival_uses_original_history(self, predict):
        predict.return_value = pd.DataFrame(dict(raw=[.02], platt=[.01]))
        from datetime import timedelta
        with transaction.atomic():
            ingest_transaction(**self.args)
            Transaction.objects.create(**{**self.args, "occurred_at": self.args["occurred_at"] - timedelta(minutes=1)},
                                       trans_ref="late-entry")
        self.drain()
        self.assertEqual(summarize(self.directory)["events"], {"ok": 1})
        self.assertEqual(predict.call_args.args[0][0]["txn_count_10m"], 0)

    def test_edited_amount_skips_comparison(self):
        with transaction.atomic():
            txn, _, _ = ingest_transaction(**self.args)
            Transaction.objects.filter(pk=txn.pk).update(amount=72)
        self.drain()
        self.assertEqual(summarize(self.directory)["events"], {"input_mismatch": 1})

    def test_profile_failure_rolls_back_payment(self):
        with patch("transactions.personal_ml_service.update_behavior_profile_online", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                ingest_transaction(**self.args)
        self.assertFalse(Transaction.objects.exists())
        self.assertFalse(Alert.objects.exists())

    def test_personal_evidence_cannot_change_shadow_flag(self):
        prediction = pd.DataFrame(dict(raw=[.02], platt=[.01]))
        evidence = dict(status="available", unusual=True, anomaly_score=.98, boundary=.7)
        with patch("transactions.advanced_service.predict_advanced", return_value=prediction), \
                patch("transactions.personal_evidence.personal_evidence", return_value=evidence):
            ingest_transaction(**self.args)
            self.drain()
        report = summarize(self.directory)
        self.assertEqual(report["unusual_without_global_flag"], 1)
        self.assertEqual(report["mean_platt"], .01)
        self.assertNotIn("anomaly_score", next(self.directory.glob("*.jsonl")).read_text())

    @override_settings(ADVANCED_DRIFT_ENABLED=True)
    def test_drift_failure_preserves_comparison(self):
        prediction = pd.DataFrame(dict(raw=[.02], platt=[.01]))
        with patch("transactions.advanced_service.predict_advanced", return_value=prediction), \
                patch("transactions.drift.observe", side_effect=OSError("private")):
            ingest_transaction(**self.args)
            self.drain()
        report = summarize(self.directory)
        self.assertEqual(report["drift_status"], {"error": 1})
        self.assertEqual(report["events"], {"ok": 1})
        self.assertEqual(report["mean_platt"], .01)
