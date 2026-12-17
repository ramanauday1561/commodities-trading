import csv
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import shadow  # noqa: E402

DAY = "2026-12-16"


def t(hm):                                          # the live file's candle time: IST written as UTC
    return int(datetime.strptime(f"{DAY} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())


def bar(hm, o, h, l, c, strike=25900.0, typ="PE", exp="2026-12-22"):
    return {"datetime": f"{DAY} {hm}", "tradingsymbol": "X", "expiry": exp, "strike": str(strike), "type": typ,
            "open": o, "high": h, "low": l, "close": c, "volume": 1}


class Shadow(unittest.TestCase):
    def test_price_stop_and_time_exit(self):
        rows = [bar(f"10:{m:02d}", 100, 101, 99, 100) for m in range(5, 60, 5)]
        idx = shadow.index_rows(rows)
        x = shadow.price(idx, DAY, "10:05", "down", 25910, 0, 10)
        self.assertEqual(x, {"rs": -120, "free_at": "10:35"})            # flat for 30 minutes: only the charges
        rows[2]["low"] = 89                                               # the 10:15 candle dips under the 10% stop
        x = shadow.price(shadow.index_rows(rows), DAY, "10:05", "down", 25910, 0, 10)
        self.assertEqual(x, {"rs": round(-10 * 65 - 120), "free_at": "10:20"})
        self.assertIsNone(shadow.price(idx, DAY, "10:05", "down", 25910, 2, 10))   # 25800 PE: no candles
        self.assertIsNone(shadow.price(idx, DAY, "10:05", "up", 25910, 0, 10))     # no CALL candles

    def test_at_most_two_open(self):
        p = [("10:05", {"rs": 1, "free_at": "10:35"}), ("10:15", {"rs": 2, "free_at": "10:45"}),
             ("10:25", {"rs": 4, "free_at": "10:55"}), ("10:35", {"rs": 8, "free_at": "11:05"})]
        self.assertEqual([x["rs"] for x in shadow.take(p)], [1, 2, 8])     # 10:25 waits; the 10:05 pick has gone by 10:35

    def test_trend_from_candles(self):
        c = [{"time": t("09:15"), "open": 100.0, "close": 101.0}, {"time": t("09:25"), "open": 101, "close": 100.5},
             {"time": t("09:35"), "open": 100.5, "close": 102.0}]
        so, er, k = shadow.trend(c, "09:45")
        self.assertEqual((so, k), (2.0, 2))
        self.assertAlmostEqual(er, 0.019803 / (0.00995 + 0.004963 + 0.014815), 2)
        self.assertTrue(shadow.against("down", so, 0.5, k))
        self.assertFalse(shadow.against("down", so, 0.5, 1))                 # under 30 minutes in

    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "store", "live"))
            os.makedirs(os.path.join(d, "ol", "candles"))
            doc = {"candles": [{"time": t(f"{h:02d}:{m:02d}"), "open": 25900.0, "close": 25910.0}
                               for h in (9, 10) for m in (15, 25, 35, 45, 55, 5) if (h, m) >= (9, 15)],
                   "leans": [{"at": "10:05", "lean": "down", "confident": True, "size": 22.0, "er": 0.6, "since_open": -0.5, "k": 6},
                             {"at": "10:15", "lean": "down", "confident": False, "size": 30.0}]}
            json.dump(doc, open(os.path.join(d, "store", "live", f"{DAY}.json"), "w"))
            with open(os.path.join(d, "ol", "candles", f"{DAY}.csv"), "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(bar("10:05", 1, 1, 1, 1)))
                w.writeheader()
                for m in range(5, 60, 5):
                    w.writerow(bar(f"10:{m:02d}", 100, 112, 99, 110))
            b = shadow.build(os.path.join(d, "store"), os.path.join(d, "ol"))
            s = b["settings"]
            self.assertEqual(len(s), 36)
            self.assertEqual((s["18|0|0|10"]["picks"], s["18|0|0|10"]["rs"]), (1, 10 * 65 - 120))
            self.assertEqual(s["25|0|0|10"]["picks"], 0)                     # 22 points: under 25
            self.assertEqual(s["18|1|0|10"]["picks"], 1)                     # with the trend: not skipped
            self.assertEqual(s["18|0|2|10"]["missing"], 1)                   # no 25800 PE candles
            self.assertEqual(b["trading_days"], 1)


if __name__ == "__main__":
    unittest.main()
