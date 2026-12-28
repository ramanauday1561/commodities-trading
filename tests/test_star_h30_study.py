import os
import sys
import unittest
from datetime import date, timedelta

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import star_h30_study as h  # noqa: E402


def frame(n):
    return pd.DataFrame({"d": [date(2026, 1, 5)] * n, "k": range(1, n + 1), "price": 25000.0, "size_pts": 30.0,
                         "since_open": 0.004, "er": 0.6})


class StarH30Test(unittest.TestCase):
    def test_target_is_three_candles_ahead_on_the_same_day(self):
        d = date(2026, 1, 5)
        t = pd.date_range("2026-01-05 09:15", periods=12, freq="5min")                      # six 10-minute candles
        c = np.repeat([100.0, 101.0, 102.0, 103.0, 104.0, 110.0], 2)
        df = h.add_h30(pd.DataFrame({"d": [d] * 4, "k": [1, 2, 3, 4]}),
                       {d: pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c}, index=t)})
        self.assertAlmostEqual(df["y30"][0], 104 / 101 - 1)
        self.assertAlmostEqual(df["y30"][1], 110 / 102 - 1)
        self.assertTrue(df["y30"][2:].isna().all())

    def test_chosen_applies_the_owners_settings(self):
        t = frame(5)
        t.loc[1, "size_pts"] = 24.9                                                            # under the minimum
        t.loc[4, "k"] = 34                                                                     # after 14:55
        p = pd.DataFrame({"pred": [1.0, 1.0, -1.0, 1.0, 1.0], "star": [True, True, True, False, True]})
        self.assertEqual(list(h.chosen(t, p)["k"]), [1])                # k 3 bets against a day trending up
        t["er"] = 0.1
        self.assertEqual(list(h.chosen(t, p)["k"]), [1, 3])
        self.assertEqual(list(h.chosen(t, p, pd.DataFrame({"pred": [1.0, 1, 1, 1, 1]}))["k"]), [1])

    def test_rule_needs_every_condition(self):
        idx = [date(y, 3, d) for y in range(2017, 2027) for d in (2, 3)]
        base = pd.Series(1.0, index=idx)
        self.assertTrue(h.compare(base + 5, base)["passes"])
        self.assertFalse(h.compare(base - 1, base - 5)["passes"])                             # better, but does not earn
        x = base + 5
        x[[d.year < 2021 for d in idx]] = 0.0
        self.assertFalse(h.compare(x, base)["passes"])                                        # worse in the first half

    def test_range_holds_the_mean(self):
        idx = [date(2024, 1, 1) + timedelta(days=i) for i in range(400)]
        z = pd.Series(np.random.default_rng(1).normal(10, 50, 400), index=idx)
        lo, hi = h.spread(z)
        self.assertTrue(lo < z.mean() < hi)

    def test_models_never_see_their_own_year(self):
        import movesize_study as ms
        import nextcandle_study as ns
        rng = np.random.default_rng(0)
        n = 3000
        df = pd.DataFrame(rng.normal(0, 1, (n, len(ms.SIZE_FEATS))), columns=ms.SIZE_FEATS)
        df["year"] = np.repeat([2017, 2018, 2019], n // 3)
        df["y"] = df["y30"] = 0.001 * df[ns.FEATS[0]]
        df["price"], df["size"] = 25000.0, 5.0
        _, a = h.predict(df, seeds=(1,), first_year=2018, workers=1)
        late = df.copy()
        late.loc[late["year"] == 2019, ["y", "y30"]] = 9.0
        _, b = h.predict(late, seeds=(1,), first_year=2018, workers=1)
        pd.testing.assert_frame_equal(a[("H30", 1)], b[("H30", 1)])


if __name__ == "__main__":
    unittest.main()
