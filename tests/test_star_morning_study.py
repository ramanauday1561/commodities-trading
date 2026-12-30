import os
import sys
import unittest
from datetime import date, timedelta

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_h30_study as h  # noqa: E402
import star_morning_study as mo  # noqa: E402


class StarMorningTest(unittest.TestCase):
    def test_usual_is_the_days_before_only(self):
        d = [date(2024, 1, 1) + timedelta(days=i) for i in range(130)]
        x = {k: float(i % 10) for i, k in enumerate(d)}
        g = mo.above_usual(x)
        self.assertTrue(all(g[k] for k in d[:100]))                       # too little history: traded
        self.assertTrue(g[d[109]])                                         # 9, usual 4.5
        self.assertFalse(g[d[110]])                                        # 0
        later = {**x, d[129]: 1e9}
        self.assertEqual({k: g[k] for k in d[:129]}, {k: mo.above_usual(later)[k] for k in d[:129]})

    def test_first_20_minutes_stop_at_0935(self):
        t = pd.date_range("2026-01-05 09:15", periods=6, freq="5min")
        g = pd.DataFrame({"Open": 100.0, "High": [101, 102, 101, 101, 150, 150], "Low": [99, 100, 98, 99, 50, 50],
                          "Close": 100.0}, index=t)
        d = date(2026, 1, 5)
        self.assertAlmostEqual(mo.first20({d: g})[d], 0.04)
        self.assertEqual(mo.first20({d: g.iloc[1:]}), {})                  # a missing candle: no value, so traded

    def test_share_is_the_same_as_25_points_at_25000(self):
        t = pd.DataFrame({"price": [25000.0, 10000.0, 10000.0], "size_pts": [25.0, 10.0, 9.9]})
        s = mo.as_share(t)["size_pts"].round(6)
        self.assertEqual(list(s >= h.MIN_PTS), [True, True, False])

    def test_keep_skips_only_days_the_rule_turns_down(self):
        a, b, c = date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)
        df = pd.DataFrame({"d": [a, b, c]})
        self.assertEqual(list(mo.keep(df, {a: True, b: False})["d"]), [a, c])


if __name__ == "__main__":
    unittest.main()
