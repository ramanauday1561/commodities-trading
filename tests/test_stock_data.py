import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import stock_data as sd  # noqa: E402

LIST = [{"tradingsymbol": s, "instrument_token": str(i + 1), "instrument_type": "EQ"} for i, s in enumerate(sd.SYMBOLS)]


def candles(token, a, b):
    """One day a year, 1 June: two session candles and one after the close."""
    day = datetime(a.year, 6, 1, tzinfo=sd.IST)
    if not a.replace(tzinfo=sd.IST) <= day <= b.replace(tzinfo=sd.IST):
        return []
    return [(day + timedelta(hours=9, minutes=m), 1.0, 2.0, 0.5, 1.5, 100.0 * token) for m in (15, 20, 400)]


class StockDataTest(unittest.TestCase):
    now = datetime(2017, 12, 1, 0, 30, tzinfo=sd.IST)

    def test_saves_by_year_and_only_session_candles(self):
        with tempfile.TemporaryDirectory() as d:
            out = sd.update(d, self.now, candles, lambda: LIST)
            self.assertEqual(out["HDFCBANK"], 3)
            x = sd.load(d, "HDFCBANK")
            self.assertEqual(len(x), 6)                                   # 2015, 2016, 2017; the 15:40 candle left out
            self.assertEqual(x["Volume"].iloc[0], 100.0)
            self.assertEqual(sd.update(d, self.now, candles, lambda: LIST)["HDFCBANK"], 0)

    def test_a_frozen_day_is_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [(datetime(2015, 4, day, 9, 15, tzinfo=sd.IST) + timedelta(minutes=5 * i), 1.0, 1.0, 1.0, 1.0,
                     0.0 if day == 24 and i > 1 else 50.0) for day in (23, 24) for i in range(20)]
            sd.save(d, "INFY", rows)
            self.assertEqual(sorted(set(sd.load(d, "INFY").index.day)), [23])

    def test_a_failure_leaves_no_hole_and_the_next_run_goes_on(self):
        def broken(token, a, b):
            if a.year == 2016:
                raise RuntimeError("HTTP 500")
            return candles(token, a, b)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sd.update(d, self.now, broken, lambda: LIST, pause=0)["TCS"], 1)
            self.assertEqual(sd.update(d, self.now, candles, lambda: LIST)["TCS"], 2)
            self.assertEqual(sorted(set(sd.load(d, "TCS").index.year)), [2015, 2016, 2017])


if __name__ == "__main__":
    unittest.main()
