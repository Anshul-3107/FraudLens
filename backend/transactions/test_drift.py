from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from django.test import SimpleTestCase, override_settings

from . import drift


class DriftTests(SimpleTestCase):
    def setUp(self):
        self.y = np.arange(1000) % 10 == 0
        self.frame = pd.DataFrame(dict(raw=self.y*.85, platt=self.y*.99, amt=np.arange(1000)))
        self.edges = drift.edges_for(self.frame)
        self.stats = drift.aggregate(self.frame, self.y, self.edges)
        self.ref = dict(stats=self.stats, edges=self.edges, model="test")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(override_settings(ADVANCED_SHADOW_DIR=Path(tmp.name)))
        drift.directory().mkdir()

    def test_identical_and_sparse(self):
        self.assertEqual(drift.compare(self.ref, self.stats)["status"], "no_signal")
        self.assertEqual(drift.compare(self.ref, {})["status"], "insufficient_data")
        small = drift.aggregate(self.frame.iloc[:100], self.y[:100], self.edges)
        self.assertEqual(drift.compare(self.ref, small)["status"], "insufficient_data")

    def test_feature_score_shift_without_labels(self):
        data = self.frame.assign(amt=5000, raw=.9, platt=.95)
        stats = drift.aggregate(data, np.full(1000, np.nan), self.edges)
        report = drift.compare(self.ref, stats)
        for key in ("high_shift:amt", "high_shift:raw", "high_shift:platt", "alert_rate"):
            self.assertIn(key, report["signals"])
        self.assertIsNone(report["current"]["precision"])
        self.assertIsNone(report["current"]["brier"])
        self.assertEqual(report["label_status"], "insufficient")

    def test_label_shift(self):
        stats = drift.aggregate(self.frame, np.roll(self.y, 1), self.edges)
        report = drift.compare(self.ref, stats)
        self.assertEqual(set(report["signals"]), {"precision", "recall", "brier", "ece"})
        self.assertIn("retraining", report["recommendation"])

    def test_windows_and_populations(self):
        today = date(2026, 1, 1)
        for age in (0, 1, 2, 90):
            drift.store(self.ref, self.stats, "simulated", today-timedelta(days=age))
        drift.store(self.ref, self.stats, "other", today)
        drift.store(self.ref, self.stats, "simulated", today)
        combined = drift.window(self.ref, "simulated", today, 2)
        self.assertEqual(combined["rows"], 3000)
        self.assertEqual(combined["tp"], 300)
        self.assertEqual(drift.window(self.ref, "other", today, 90)["rows"], 1000)
        self.assertEqual(drift.window(dict(self.ref, model="changed"), "other", today, 90), {})

    @patch("transactions.drift.model_key", return_value="test")
    def test_single_event_and_version_guard(self, key):
        scores = SimpleNamespace(raw=.9, platt=.8, iso_score=.5)
        self.assertEqual(drift.observe({"amt": 10}, scores, True, "other"), "missing_reference")
        (drift.directory()/drift.REFERENCE).write_text(json.dumps(self.ref))
        self.assertEqual(drift.observe({"amt": 10}, scores, True, "other"), "recorded")
        day = drift.datetime.now(drift.timezone.utc).date()
        current = drift.window(self.ref, "other", day, 1)
        self.assertEqual(current["labeled"], 0)
        self.assertEqual(current["alerts"], 1)
        key.return_value = "changed"
        self.assertEqual(drift.observe({"amt": 10}, scores, True, "other"), "error")
