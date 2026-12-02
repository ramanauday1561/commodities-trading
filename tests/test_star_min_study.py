import os
import sys
import unittest
from datetime import date

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_min_study as sm  # noqa: E402


class StarMinTest(unittest.TestCase):
    def test_per_day_counts_days_without_picks(self):
        p = pd.DataFrame({"d": [date(2024, 1, 2), date(2024, 1, 2), date(2024, 1, 3)],
                          "year": [2024] * 3, "size": [30.0, 20.0, 26.0], "rs": [100.0, -50.0, 40.0]})
        days = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)]
        self.assertEqual(sm.per_day(p, days, 25).tolist(), [100.0, 40.0, 0.0])
        self.assertEqual(sm.per_day(p, days, 0).tolist(), [50.0, 40.0, 0.0])

    def test_compare_needs_most_years(self):
        idx = [date(y, 1, 2) for y in (2020, 2021, 2022, 2023)]
        x, base = pd.Series([5.0, 5.0, 5.0, -5.0], index=idx), pd.Series([0.0, 0.0, 0.0, 0.0], index=idx)
        r = sm.compare(x, base)
        self.assertEqual(r["years_better"], "3/4 (need 3)")
        self.assertFalse(r["passes"])                               # second half -5 + 5 = 0: not above zero
        self.assertTrue(sm.compare(pd.Series([5.0] * 4, index=idx), base)["passes"])


if __name__ == "__main__":
    unittest.main()
