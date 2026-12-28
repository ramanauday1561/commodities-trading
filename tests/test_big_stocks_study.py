import os
import sys
import unittest
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import big_stocks_study as bs  # noqa: E402

DAYS = [d.date() for d in pd.bdate_range("2026-01-05", periods=15)]


def candles(seed, drift=0.0):
    rng, parts = np.random.default_rng(seed), []
    for d in DAYS:
        t = pd.date_range(f"{d} 09:15", periods=20, freq="5min")                       # ten 10-minute candles
        c = 1000 * np.exp(np.cumsum(rng.normal(drift, 0.001, 20)))
        parts.append(pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": 100.0}, index=t))
    return pd.concat(parts)


def nifty_rows():
    out = []
    for d in DAYS:
        for k in range(1, 9):
            out.append({"d": d, "k": k, "price": 25000.0 + k, "r1": 0.001, "since_open": 0.002})
    return pd.DataFrame(out)


class BigStocksTest(unittest.TestCase):
    def test_moves_volume_and_lead(self):
        up = candles(1, 0.01)                                                               # rises in every candle
        up.loc[up.index >= pd.Timestamp(f"{DAYS[-1]} 09:35"), "Volume"] = 300.0
        out = bs.add_big(nifty_rows(), {"HDFCBANK": up})
        x = out[(out["d"] == DAYS[-1]) & (out["k"] == 2)].iloc[0]                       # the 09:35 candle
        c = up[up.index.date == DAYS[-1]]["Close"].values
        self.assertAlmostEqual(x["lead1"], c[5] / c[3] - 1 - 0.001)
        self.assertAlmostEqual(x["leadday"], c[5] / c[0] - 1 - 0.002)
        self.assertAlmostEqual(x["hdfc"], x["lead1"])
        self.assertAlmostEqual(x["vol"], np.log(3.0))                                       # three times its usual volume
        self.assertAlmostEqual(x["flow1"], 3.0)
        self.assertEqual((x["up1"], x["upday"]), (1.0, 1.0))
        self.assertTrue(np.isnan(x["rel"]))
        self.assertTrue(out[out["d"] == DAYS[0]]["vol"].isna().all())                       # no days before: blank

    def test_only_what_is_known_when_the_lean_is_made(self):
        s = {"HDFCBANK": candles(1), "TCS": candles(2)}
        whole = bs.add_big(nifty_rows(), s)
        cut = pd.Timestamp(f"{DAYS[-1]} 10:15")                                             # the end of candle k = 5
        part = bs.add_big(nifty_rows(), {n: x[x.index < cut] for n, x in s.items()})
        known = (whole["d"] < DAYS[-1]) | (whole["k"] <= 5)
        pd.testing.assert_frame_equal(whole[known], part[known])
        self.assertTrue(part[~known]["lead1"].isna().all())

    def test_size_rule(self):
        n = 500
        t = pd.DataFrame({"year": np.repeat(range(2017, 2027), n // 10), "y": 0.001, "size": 20.0})
        off = lambda e: pd.Series(20.0 + e, index=t.index)
        self.assertTrue(bs.size_test(t, {"BASE": off(5.0), "STOCKS": off(4.5)})["passes"])
        self.assertFalse(bs.size_test(t, {"BASE": off(5.0), "STOCKS": off(4.95)})["passes"])    # only 1% smaller
        late = off(4.0)
        late[t["year"] < 2020] = 25.5
        self.assertFalse(bs.size_test(t, {"BASE": off(5.0), "STOCKS": late})["passes"])         # 7 of 10 years

    def test_futures_pay_costs(self):
        c = pd.DataFrame({"d": DAYS[:2], "k": 3, "pred": [1.0, -1.0], "y30": [0.001, 0.001], "price": 25000.0, "size_pts": 30.0})
        x = bs.futures(c, DAYS)
        self.assertAlmostEqual(x[DAYS[0]], (0.001 - 0.0004) * 25000 * 65)
        self.assertAlmostEqual(x[DAYS[1]], (-0.001 - 0.0004) * 25000 * 65)
        self.assertEqual(x[DAYS[2]], 0.0)


if __name__ == "__main__":
    unittest.main()
