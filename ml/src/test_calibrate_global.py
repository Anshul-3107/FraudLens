import unittest
import numpy as np
import pandas as pd

from calibrate_global import cutoff, evaluate, predict, reliability, split


class CalibrationTests(unittest.TestCase):
    def test_windows(self):
        frame = pd.DataFrame({"trans_date_trans_time": pd.to_datetime(["2020-09-30","2020-10-01","2020-11-01"])})
        self.assertEqual([x.index.tolist() for x in split(frame)], [[0], [1], [2]])

    def test_identity_and_monotonicity(self):
        p = np.linspace(0, 1, 101)
        for spec in [dict(method="platt", weights=[1, 0]), dict(method="beta", weights=[1, 1, 0]),
                     dict(method="isotonic", x=[0, 1], y=[0, 1])]:
            q = predict(spec, p)
            np.testing.assert_allclose(q, p, atol=1e-11)
            self.assertTrue((np.diff(q) >= 0).all())

    def test_threshold_ties(self):
        df = pd.DataFrame(dict(amt=[1, 5, 9, 100], is_fraud=[0, 1, 0, 1]))
        p = np.array([0., .2, .2, 1.])
        for value in [100, 1]:
            df.loc[3, "amt"] = value
            result = evaluate(df, p, cutoff(df, p))
            self.assertEqual(result["cost"], min(evaluate(df, p, t)["cost"] for t in [0., .2, 1., 1.1]))

    def test_bins(self):
        p = np.array([0., .1, .15, 1.])
        self.assertEqual(reliability([0,0,1,1], p)["count"].tolist(), [1, 2, 1])


if __name__ == "__main__":
    unittest.main()
