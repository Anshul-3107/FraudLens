import unittest

import pandas as pd

from audit_thresholds import GRID, best, policies, summarize


class ThresholdTests(unittest.TestCase):
    def test_grid_matches_direct_cost_including_ties(self):
        df = pd.DataFrame(dict(amt=[12., 80., 100., 2., 7.],
                               score=[.02, .2, .2, .45, .8], is_fraud=[0, 0, 1, 1, 0]))
        for fee in (1, 5, 10, 20):
            self.assertEqual(best(df, fee), min(GRID, key=lambda t: summarize(df, t, fee)["cost_usd"]))
        metrics = summarize(df, .2, 5)
        self.assertEqual((metrics["alerts"], metrics["fp"], metrics["fn"], metrics["cost_usd"]),
                         (4, 2, 0, 20))

    def test_sparse_and_unseen_groups_use_pooled_threshold(self):
        df = pd.DataFrame(dict(amt=[20., 5.], score=[.6, .4], is_fraud=[1, 0], band=["0", "1-4"]))
        result = policies(df, .2, 5)
        self.assertEqual(result["adaptive"], result["pooled"])


if __name__ == "__main__":
    unittest.main()
