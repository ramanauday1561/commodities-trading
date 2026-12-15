import os
import sys
import unittest
from datetime import date

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_minscan_study as sc  # noqa: E402


class StarMinScanTest(unittest.TestCase):
    def test_smoothing_ignores_one_lucky_value(self):
        s = sc.smoothed({18: 0.0, 19: 0.0, 20: 100.0, 21: 0.0, 22: 0.0, 25: 30.0, 26: 30.0, 27: 30.0})
        self.assertEqual(s[20], 20.0)                      # (0+0+100+0+0)/5
        self.assertEqual(s[26], 30.0)

    def test_walk_forward_uses_only_earlier_years(self):
        idx = [date(2019, 1, 2), date(2020, 1, 2), date(2021, 1, 2)]
        series = {18: pd.Series([10.0, -50.0, 0.0], index=idx), 25: pd.Series([0.0, 20.0, 5.0], index=idx)}
        wf = sc.walk_forward(series, [2019, 2020, 2021], first=2020)
        self.assertEqual([(x["year"], x["picked"]) for x in wf], [(2020, 18), (2021, 25)])
        self.assertEqual(wf[0]["oos"], -50.0)              # chosen on 2019 alone, scored on 2020


if __name__ == "__main__":
    unittest.main()
