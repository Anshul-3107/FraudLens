"""Offline checks without fitting estimators."""
import unittest

import numpy as np
import pandas as pd

import currency_experiment as exp


class CurrencyTest(unittest.TestCase):
    def setUp(self):
        self.x = pd.DataFrame({f: [2., 3.] for f in exp.FEATURES}, index=[4, 9])

    def test_conversion(self):
        np.testing.assert_allclose(exp.normalize([5, 850], [1, 85]), [5, 10])
        for bad in [0, -1, np.nan, np.inf, [1]]:
            with self.assertRaises(ValueError):
                exp.normalize([1, 2], bad)

    def test_variants(self):
        for variant in "ABC":
            base = exp.inputs(self.x, variant)
            scaled = exp.inputs(self.x.assign(amt=self.x.amt * 85), variant, 85)
            pd.testing.assert_frame_equal(base, scaled)
        self.assertTrue(exp.RELATIVE.isdisjoint(exp.inputs(self.x, "A")))
        self.assertTrue(exp.ABSOLUTE.isdisjoint(exp.inputs(self.x, "B")))
        self.assertEqual(exp.inputs(self.x, "C", cold=True).amt_zscore.sum(), 0)
        self.assertEqual(self.x.amt_zscore.sum(), 5)

    def test_existing_bundle(self):
        x = exp.read_split("test").head(1000)
        bundle = exp.load("C")
        reference = exp.score(bundle, x[exp.FEATURES].copy())
        scaled = exp.inputs(x.assign(amt=x.amt * 85), "C", 85)
        np.testing.assert_allclose(reference, exp.score(bundle, scaled))


if __name__ == "__main__":
    unittest.main()
