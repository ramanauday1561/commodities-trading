import csv
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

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
            self.assertNotIn("vix", s["18|0|0|10"])                          # no VIX known: no rule, nothing else changes
            v = shadow.build(os.path.join(d, "store"), os.path.join(d, "ol"), vix={DAY: {"open": 13.0, "usual": 14.0, "trade": False}})
            x = v["settings"]["18|0|0|10"]
            self.assertEqual((x["picks"], x["rs"]), (1, 530))                # the setting itself is as before
            self.assertEqual((x["vix"]["picks"], x["vix"]["rs"], x["vix"]["skipped_with_picks"], x["vix"]["skipped_rs"]), (0, 0, 1, 530))
            self.assertEqual(v["settings"]["25|0|0|10"]["vix"]["skipped_with_picks"], 0)

    def test_vix_rule_decides_on_new_days_without_the_two_worst(self):
        b = {"picks": 4, "rs": -60, "days": {"2026-12-29": -700, "2026-12-31": -900, "2027-01-01": 1500, "2027-01-04": 40, "2027-01-05": 0}}
        n = {"2026-12-29": 1, "2026-12-31": 1, "2027-01-01": 1, "2027-01-04": 1, "2027-01-05": 0}
        x = shadow.vix_rule(b, n, {d: {"trade": d == "2027-01-01"} for d in n})
        self.assertEqual((x["picks"], x["rs"], x["skipped_days"], x["skipped_with_picks"]), (1, 1500, 4, 3))
        self.assertEqual((x["new"], x["new_rs"], x["new_rs_without_worst_2"]), (2, -860, 0))

    def test_vix_days_use_only_the_days_before(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "vix"))
            days = [(datetime(2026, 7, 28) + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(101)]    # to 5 Nov 2026
            with open(os.path.join(d, "vix", "2026.csv"), "w") as fh:
                fh.write("datetime,open,high,low,close\n" + "".join(
                    f"{x} 09:20,99,99,99,99\n{x} 09:15,{12 if i < 100 else 13},1,1,1\n" for i, x in enumerate(days)))
            v = shadow.vix_days(d)
            self.assertEqual(v, {days[100]: {"open": 13.0, "usual": 12.0, "trade": True}})
            self.assertEqual(shadow.vix_days(None), {})


if __name__ == "__main__":
    unittest.main()
