import unittest

import pandas as pd

from feature_removal import COMPACT, FULL, NAMES, ROOT, VARIANTS, XGB_ISO_FEATURES, report


class RemovalTests(unittest.TestCase):
    def test_single_removals(self):
        self.assertEqual(len(VARIANTS), 10)
        for col in NAMES:
            self.assertEqual(VARIANTS["without_" + col], [x for x in FULL if x != col])
        self.assertEqual(len(set(map(tuple, VARIANTS.values()))), 10)

    def test_compact(self):
        singles = pd.read_csv(ROOT / "validation.csv").set_index("variant").loc[NAMES]
        self.assertEqual(COMPACT, singles.validation_ap.nlargest(3).index.tolist())
        self.assertEqual(VARIANTS["compact"], XGB_ISO_FEATURES + COMPACT)

    def test_deltas(self):
        ref = dict(validation_ap=.9, total_cost=100, fp=5, fn=2)
        other = dict(validation_ap=.91, total_cost=85, fp=2, fn=3)
        row = report({"combined": ref, "compact": other}).loc["compact"]
        self.assertAlmostEqual(row.delta_validation_ap, .01)
        self.assertEqual((row.delta_total_cost, row.delta_fp, row.delta_fn), (-15, -3, 1))


if __name__ == "__main__":
    unittest.main()
