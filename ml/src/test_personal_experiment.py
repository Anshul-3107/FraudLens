import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import personal_experiment as pe


class PersonalExperimentTests(unittest.TestCase):
    def test_boundaries(self):
        n = np.array([0, 15, 16, 50, 51, 100, 101, 200])
        trained = np.array([True]*7+[False])
        np.testing.assert_allclose(pe.legacy(0., 1., n, trained), [0,0,.15,.15,.5,.5,.7,.15])

    def test_eligibility_and_bound(self):
        p = np.linspace(0, 1, 101)
        self.assertEqual(pe.dynamic_weight(.5, 0), 0.)
        self.assertTrue((pe.dynamic_weight(p, 3000) <= .25).all())
        self.assertGreater(pe.dynamic_weight(.5, 500), pe.dynamic_weight(.5, 20))

    def test_selection(self):
        history = pd.DataFrame(dict(is_fraud=[0]*110+[1]))
        self.assertEqual(pe.select_history(history, "last20").index[0], 91)
        self.assertEqual(pe.select_history(history, "exclude_known").is_fraud.sum(), 0)
        self.assertEqual(len(pe.select_history(history, "full")), 111)

    def test_mock_replay(self):
        times = pd.date_range("2020-08-01", "2020-12-01", freq="12h")
        d = pd.DataFrame(dict(trans_date_trans_time=times, cc_num=1, amt=50.,
                              is_fraud=np.arange(len(times))%2, prior=999,
                              original=.2, combined=.2, global_p=.05))
        scores = np.linspace(.35, .75, len(times))
        with patch.object(pe, "fit", return_value=dict(method="platt", weights=[1.,0.])) as fake:
            rows, spec = pe.compare(d, "full", scores, np.full(len(d), 120))
        self.assertEqual(len(fake.call_args.args[1]), len(pe.split(d)[0]))
        self.assertEqual(len(rows), 6)
        self.assertEqual(spec["evaluation_rows"], len(pe.split(d)[2]))
        json.dumps(rows, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
