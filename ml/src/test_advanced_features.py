import unittest

import numpy as np
import pandas as pd

from advanced_features import build


def sample(seconds, amounts):
    return pd.DataFrame(dict(cc_num=1, trans_date_trans_time=pd.to_datetime(seconds, unit="s"),
                             merchant="shop", category="food", amt=amounts))


class FeatureTests(unittest.TestCase):
    def test_isolation_ties_and_unsorted_input(self):
        df = sample([600, 0, 600, 900, 120], [15, 10, 90, 100, 88])
        df.loc[4, "cc_num"] = 2
        result = build(df)
        self.assertEqual(result.loc[0, "mean_amount_7d"], 10)
        self.assertEqual(result.loc[0, "txn_count_10m"], 1)
        self.assertEqual(result.loc[3, "txn_count_10m"], 2)
        self.assertEqual(result.loc[4, "merchant_days_since"], -1)
        df.loc[[2, 3, 4], "amt"] = 99999
        pd.testing.assert_series_equal(result.loc[0], build(df).loc[0])
        original = sample([600, 0, 600, 900], [15, 10, 90, 100])
        pd.testing.assert_frame_equal(result.iloc[:4], build(original))
        pd.testing.assert_frame_equal(build(original), build(original.iloc[::-1]).sort_index())

    def test_rolling_boundaries(self):
        day = 86400
        df = sample([0, 6*day, 7*day, 7*day+1], [12, 6, 9, 3])
        x = build(df)
        self.assertAlmostEqual(x.loc[2, "spend_acceleration"], np.log1p(6)-np.log1p(2))
        self.assertEqual(x.loc[2, "mean_amount_7d"], 9)
        self.assertEqual(x.loc[3, "mean_amount_7d"], 7.5)
        self.assertEqual(x.loc[2, "merchant_days_since"], 1)
        self.assertEqual(x.loc[2, "hour_share"], 1)

    def test_relative_features(self):
        df = sample(range(6), [2, 4, 6, 8, 10, 8])
        df.loc[4, "merchant"] = "other"
        row = build(df).iloc[-1]
        self.assertAlmostEqual(row.amount_percentile, .7)
        self.assertAlmostEqual(row.amount_cv, np.sqrt(8)/6)
        self.assertAlmostEqual(row.category_amount_ratio, 8/6)
        self.assertAlmostEqual(row.merchant_share, .8)

    def test_invalid_amount(self):
        with self.assertRaises(ValueError):
            build(sample([0], [np.inf]))


if __name__ == "__main__":
    unittest.main()
