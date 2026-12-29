"""Today's call: tiers, walk-forward, live record (no network)."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime

import numpy as np
import pandas as pd
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import todaycall as tc  # noqa: E402


class Calls(unittest.TestCase):
    def test_tiers(self):
        past = np.linspace(0, 1, 101)
        self.assertEqual(tc.tier_of(0.95, past), "very_strong")
        self.assertEqual(tc.tier_of(0.85, past), "strong")
        self.assertEqual(tc.tier_of(0.60, past), "lean")
        self.assertEqual(tc.tier_of(0.10, past), "none")

    def test_walk_forward_learns_a_real_signal_and_never_uses_the_future(self):
        rng = np.random.default_rng(0)
        X = rng.normal(size=(300, 3))
        y = 0.01 * X[:, 0] + rng.normal(0, 0.003, 300)
        p = tc.walk_forward(X, y)
        self.assertTrue(np.isnan(p[: tc.MIN_HIST]).all())
        ok = ~np.isnan(p)
        self.assertGreater((np.sign(p[ok]) == np.sign(y[ok])).mean(), 0.85)
        y2 = y.copy()
        y2[200:] = 99.0                                   # changing the future must not change earlier predictions
        self.assertTrue(np.allclose(tc.walk_forward(X, y2)[:201], p[:201], equal_nan=True))

    def test_call_block_reports_tier_accuracy(self):
        rng = np.random.default_rng(1)
        X = rng.normal(size=(300, 2))
        y = 0.01 * X[:, 0] + rng.normal(0, 0.004, 300)
        b = tc.call_block(X, y, np.array([2.5, 0.0]))
        self.assertEqual(b["direction"], "up")
        self.assertEqual(b["tier"], "very_strong")
        self.assertGreater(b["tiers"]["very_strong"]["accuracy"], b["tiers"]["all_days"]["accuracy"])

    def test_record_is_scored_only_after_the_close(self):
        nd = pd.DataFrame({"open": [100.0, 101.0], "close": [100.0, 99.0]},
                          index=pd.to_datetime(["2026-10-12", "2026-10-13"]))
        rec = [{"d": "2026-10-13", "gap": {"direction": "up", "tier": "strong"}, "close": {"direction": "up", "tier": "lean"}}]
        tc.resolve(rec, nd, date(2026, 10, 13), datetime(2026, 10, 13, 14, 0))
        self.assertNotIn("result", rec[0])
        tc.resolve(rec, nd, date(2026, 10, 13), datetime(2026, 10, 13, 16, 0))
        self.assertTrue(rec[0]["result"]["gap_hit"])
        self.assertFalse(rec[0]["result"]["close_hit"])
        s = tc.summarize_record(rec)
        self.assertEqual(s["gap"]["strong"], {"calls": 1, "hits": 1})
        self.assertEqual(s["close"]["lean"], {"calls": 1, "hits": 0})

    def test_a_day_is_scored_again_on_the_official_close(self):
        days = pd.to_datetime(["2026-12-08", "2026-12-09"])
        rec = [{"d": "2026-12-09", "gap": {"direction": "up", "tier": "none"}, "close": {"direction": "down", "tier": "none"}}]
        nd = pd.DataFrame({"open": [25885.15, 25937.9], "close": [25935.35, 25911.4]}, index=days)
        tc.resolve(rec, nd, date(2026, 12, 9), datetime(2026, 12, 9, 15, 50))
        self.assertEqual((rec[0]["result"]["close"], rec[0]["result"]["close_hit"]), (25911.4, True))
        nd.loc[days[1], "close"] = 25963.35                                          # the closing auction's price
        tc.resolve(rec, nd, date(2026, 12, 10), datetime(2026, 12, 10, 8, 30))
        self.assertEqual((rec[0]["result"]["close"], rec[0]["result"]["close_hit"]), (25963.35, False))
        tc.resolve(rec, nd.iloc[:1], date(2026, 12, 10), datetime(2026, 12, 10, 9, 0))      # the day itself is missing
        self.assertEqual(rec[0]["result"]["close"], 25963.35)

    def test_a_scored_trade_can_be_saved_and_a_failed_save_keeps_the_old_file(self):
        # 28-29 Dec 2026: "wins" came out as a numpy integer and today-nifty.json was cut off in the middle
        rec = [{"d": "2026-11-26", "gap": {"direction": "up", "tier": "none"}, "close": {"direction": "up", "tier": "none"},
                "from_open": {"direction": "up", "tier": "strong", "pred_pct": 0.3, "trade": True}}]
        nd = pd.DataFrame({"open": [100.0, 101.0], "high": [102.0, 103.0], "low": [99.0, 100.9], "close": [101.0, 102.0]},
                          index=pd.to_datetime(["2026-11-25", "2026-11-26"]))
        tc.resolve(rec, nd, date(2026, 11, 27), datetime(2026, 11, 27, 8, 30))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "today-nifty.json")
            tc.save(path, tc.summarize_record(rec))
            with open(path) as f:
                self.assertEqual(json.load(f)["from_open"]["wins"], 1)
            with self.assertRaises(TypeError):
                tc.save(path, {"a": 1, "b": np.int64(2)})
            with open(path) as f:
                self.assertEqual(json.load(f)["from_open"]["trades"], 1)

    def test_a_day_is_not_scored_against_the_wrong_day_before(self):
        rec = [{"d": "2026-12-23", "gap": {"direction": "up", "tier": "none"}, "close": {"direction": "down", "tier": "none"}}]
        hole = pd.DataFrame({"open": [25730.15, 25409.6], "close": [25562.55, 25526.0]},
                            index=pd.to_datetime(["2026-12-21", "2026-12-23"]))                    # no 22 Dec
        tc.resolve(rec, hole, date(2026, 12, 23), datetime(2026, 12, 23, 16, 0))
        self.assertNotIn("result", rec[0])
        hole.loc[pd.Timestamp("2026-12-22")] = [25570.9, 25465.2]
        tc.resolve(rec, hole.sort_index(), date(2026, 12, 24), datetime(2026, 12, 24, 8, 30))
        self.assertEqual((rec[0]["result"]["prev_close"], rec[0]["result"]["close_hit"]), (25465.2, False))
        # a session the calendar does not list (Diwali's evening session) is not a hole
        rec = [{"d": "2026-12-22", "gap": {"direction": "up", "tier": "none"}, "close": {"direction": "up", "tier": "none"}}]
        extra = pd.DataFrame({"open": [1.0, 2.0, 3.0], "close": [1.0, 2.0, 3.0]},
                             index=pd.to_datetime(["2026-12-19", "2026-12-21", "2026-12-22"]))
        tc.resolve(rec, extra, date(2026, 12, 22), datetime(2026, 12, 22, 16, 0))
        self.assertEqual(rec[0]["result"]["prev_close"], 2.0)

    def test_from_open_signal_is_scored_from_the_open(self):
        nd = pd.DataFrame({"open": [100.0, 101.0, 100.0], "close": [100.0, 99.0, 101.0]},
                          index=pd.to_datetime(["2026-10-12", "2026-10-13", "2026-10-14"]))
        call = {"direction": "up", "tier": "none"}
        rec = [{"d": "2026-10-13", "gap": call, "close": call,
                "from_open": {"direction": "down", "tier": "strong", "pred_pct": -0.2, "trade": True}},
               {"d": "2026-10-14", "gap": call, "close": call,
                "from_open": {"direction": "up", "tier": "lean", "pred_pct": 0.05, "trade": False}}]
        tc.resolve(rec, nd, date(2026, 10, 14), datetime(2026, 10, 14, 16, 0))
        # sold at 101, closed at 99: +1.98% minus costs (not "right vs yesterday's close")
        self.assertAlmostEqual(rec[0]["result"]["from_open_pct"], round(-(99 / 101 - 1) * 100 - tc.TRADE_COST_PCT, 3))
        self.assertNotIn("from_open_pct", rec[1]["result"])          # no trade: nothing to score
        s = tc.summarize_record(rec)
        self.assertEqual((s["from_open"]["trades"], s["from_open"]["wins"], s["from_open"]["days"]), (1, 1, 2))

    def test_trade_with_the_stop_for_the_history_page(self):
        nd = pd.DataFrame({"open": [100.0, 101.0, 100.0], "high": [100.0, 101.6, 100.2], "low": [100.0, 98.5, 99.0],
                           "close": [100.0, 99.0, 101.0]}, index=pd.to_datetime(["2026-10-12", "2026-10-13", "2026-10-14"]))
        call = {"direction": "up", "tier": "none"}
        rec = [{"d": d, "gap": call, "close": call, "from_open": {"direction": side, "tier": "strong", "trade": True}}
               for d, side in (("2026-10-13", "down"), ("2026-10-14", "up"))]
        tc.resolve(rec, nd, date(2026, 10, 14), datetime(2026, 10, 14, 16, 0))
        self.assertEqual((rec[0]["result"]["stopped"], rec[0]["result"]["with_stop_pct"]),       # high 101.6 > 101.505
                         (True, round(-tc.STOP_PCT - tc.TRADE_COST_PCT, 3)))
        self.assertEqual((rec[1]["result"]["stopped"], rec[1]["result"]["with_stop_pct"]),       # low 99.0 < 99.5
                         (True, round(-tc.STOP_PCT - tc.TRADE_COST_PCT, 3)))
        rows = tc.summarize_record(rec)["recent"]
        self.assertEqual([r["from_open_dir"] for r in rows], ["up", "down"])

    def test_stop_matches_the_status_page(self):
        import status
        self.assertEqual(tc.STOP_PCT, status.STOP_PCT)

    def test_from_open_block_trades_only_top_days(self):
        rng = np.random.default_rng(2)
        X = rng.normal(size=(300, 2))
        y = 0.01 * X[:, 0] + rng.normal(0, 0.004, 300)
        self.assertTrue(tc.from_open_block(X, y, np.array([2.5, 0.0]))["trade"])
        self.assertFalse(tc.from_open_block(X, y, np.array([0.01, 0.0]))["trade"])
        self.assertIn("from_open", tc.from_open_block(X, y, np.array([0.0, 0.0]))["trade_stats"])

    def test_from_open_stands_aside_after_heavyweight_results(self):
        rng = np.random.default_rng(2)
        X = rng.normal(size=(300, 2))
        y = 0.01 * X[:, 0] + rng.normal(0, 0.004, 300)
        hist = np.zeros(300, bool)
        hist[::10] = True
        b = tc.from_open_block(X, y, np.array([2.5, 0.0]), hist, True)
        self.assertFalse(b["trade"])
        self.assertTrue(b["skipped_for_results"])
        self.assertTrue(tc.from_open_block(X, y, np.array([2.5, 0.0]), hist, False)["trade"])
        self.assertLess(b["trade_stats"]["days"], tc.from_open_block(X, y, np.array([2.5, 0.0]))["trade_stats"]["days"])

    def test_from_open_stands_aside_after_us_events(self):
        rng = np.random.default_rng(2)
        X = rng.normal(size=(300, 2))
        y = 0.01 * X[:, 0] + rng.normal(0, 0.004, 300)
        b = tc.from_open_block(X, y, np.array([2.5, 0.0]), us_today=["Fed decision 28 Oct"])
        self.assertEqual((b["trade"], b["skipped_for_us_events"], b["us_events"]), (False, True, ["Fed decision 28 Oct"]))
        self.assertTrue(tc.from_open_block(X, y, np.array([2.5, 0.0]), us_today=[])["trade"])
        self.assertFalse(tc.from_open_block(X, y, np.array([0.0, 0.0]), us_today=["x"])["skipped_for_us_events"])

    def test_us_events_hit_the_next_session(self):
        ev = {"fomc": [date(2026, 10, 28)], "cpi": [date(2026, 10, 23)], "jobs": [date(2026, 11, 6)]}
        self.assertEqual(tc.us_since(ev, date(2026, 10, 28), date(2026, 10, 29)), ["Fed decision 28 Oct"])
        self.assertEqual(tc.us_since(ev, date(2026, 10, 27), date(2026, 10, 28)), [])      # the Fed comes after the close
        self.assertEqual(tc.us_since(ev, date(2026, 10, 23), date(2026, 10, 26)), ["US inflation (CPI) 23 Oct"])  # Fri -> Mon

    def test_us_calendar_is_fetched_once_a_day_and_kept_when_a_source_fails(self):
        import tempfile
        from unittest import mock
        d = tempfile.mkdtemp()
        html = "2026 FOMC Meetings January 27-28 March 17-18*"
        with mock.patch.object(tc.us_events, "_get", return_value=html) as g, mock.patch.dict(os.environ, {}, clear=True):
            ev = tc.us_calendar(d, date(2026, 10, 28))
            self.assertIn(date(2026, 1, 28), ev["fomc"])
            tc.us_calendar(d, date(2026, 10, 28))
            self.assertEqual(g.call_count, 1)
        with mock.patch.object(tc.us_events, "_get", side_effect=OSError("down")), mock.patch.dict(os.environ, {}, clear=True):
            self.assertIn(date(2026, 1, 28), tc.us_calendar(d, date(2026, 10, 29))["fomc"])

    def test_value_at_uses_only_finished_bars(self):
        s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-10-13 03:00", "2026-10-13 04:00"]).tz_localize("UTC"))
        self.assertEqual(tc.value_at(s, pd.Timestamp("2026-10-13 03:59", tz="UTC")), 1.0)
        self.assertTrue(np.isnan(tc.value_at(s, pd.Timestamp("2026-10-13 02:00", tz="UTC"))))

    def test_history_has_every_input_and_no_gaps(self):
        days = pd.bdate_range("2026-09-01", "2026-09-30")
        nd = pd.DataFrame({"open": np.linspace(100, 110, len(days)), "close": np.linspace(100.5, 110.5, len(days))},
                          index=days)
        hours = pd.date_range("2026-08-30", "2026-10-01", freq="h", tz="UTC")
        series = {k: pd.Series(np.linspace(1, 2, len(hours)), index=hours) for k in {**tc.OVERNIGHT, **tc.INDIA}}
        series["usdinr"] = pd.Series(dtype=float)                       # a missing input becomes 0, not NaN
        df = tc.history(nd, series)
        self.assertTrue(set(tc.GAP_FEATS) <= set(df.columns) and set(tc.FRESH_FEATS) <= set(df.columns))
        self.assertFalse(df[tc.GAP_FEATS + tc.FRESH_FEATS].isna().any().any())
        self.assertTrue((df["usdinr"] == 0).all())
        self.assertFalse(df[tc.OPEN_FEATS].isna().any().any())
        c = nd["close"]                                                  # ret3: the 3-day move to the previous close
        d = df.index[-1]
        i = list(nd.index).index(d)
        self.assertAlmostEqual(df.loc[d, "ret3"], c.iloc[i - 1] / c.iloc[i - 4] - 1)

    def test_from_open_signal_leaves_only_crude_out(self):
        self.assertEqual(set(tc.FRESH_FEATS) - set(tc.OPEN_FEATS), {"crude"})
        self.assertEqual(set(tc.OPEN_FEATS) - set(tc.FRESH_FEATS), {"ret3"})
        self.assertIn("crude", tc.GAP_FEATS)

    def test_us_futures_split_at_the_us_close(self):
        # Fri 16 Oct 2026: NIFTY closes 10:00 UTC, the US cash session closes 20:00 UTC (EDT); Monday's call at 03:40 UTC
        hours = pd.date_range("2026-10-16 00:00", "2026-10-19 04:00", freq="h", tz="UTC")
        es = pd.Series(100.0, index=hours)
        es[es.index >= "2026-10-16 15:00"] = 101.0                       # +1% during the US session
        es[es.index >= "2026-10-18 23:00"] = 99.99                       # -1% after it (the weekend reaction)
        f = tc.overnight_features({"es": es}, date(2026, 10, 16), date(2026, 10, 19),
                                  pd.Timestamp("2026-10-19 03:40", tz="UTC"), 0.0)
        self.assertAlmostEqual(f["es_day"], 0.01, places=6)
        self.assertAlmostEqual(f["es_night"], -0.01, places=6)
        self.assertAlmostEqual((1 + f["es_day"]) * (1 + f["es_night"]) - 1, f["es"], places=9)
        self.assertEqual((f["nq_day"], f["nq_night"]), (0.0, 0.0))     # input missing: no signal, not an error
        self.assertEqual(tc.us_close(date(2026, 12, 4)).hour, 21)        # EST in winter


class BandAccuracy(unittest.TestCase):
    def test_small_moves_are_scored_on_their_own(self):
        row = {0.0: {"accuracy": 0.76, "share": 1.0}, 0.0025: {"accuracy": 0.90, "share": 0.6},
               0.005: {"accuracy": 0.96, "share": 0.38}, 0.01: {"accuracy": 0.99, "share": 0.1}}
        self.assertAlmostEqual(tc.band_accuracy(row, 0.0), (0.76 - 0.90 * 0.6) / 0.4, places=3)   # 0.55, not 0.76
        self.assertEqual(tc.band_accuracy(row, 0.01), 0.99)                                       # top bucket


if __name__ == "__main__":
    unittest.main()


class DailyGuaranteesLastSession(unittest.TestCase):
    """3 Nov 2026: Yahoo's 5-year series still ended on Friday at 02:09 IST on Tuesday; the full one had Monday."""

    def frame(self, days):
        idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days])
        return pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": range(1, len(days) + 1)}, index=idx, dtype=float)

    def test_full_series_then_intraday_fill(self):
        import todaycall as t
        from datetime import datetime as dt
        now = dt(2026, 11, 3, 2, 9, tzinfo=t.IST)
        old, new = self.frame(["2026-10-29", "2026-10-30"]), self.frame(["2026-10-29", "2026-10-30", "2026-11-02"])
        self.assertEqual(t.daily(now, get=lambda p: new).index[-1].date().isoformat(), "2026-11-02")
        self.assertEqual(t.daily(now, get=lambda p: old if p == "5y" else new).index[-1].date().isoformat(), "2026-11-02")
        bars = pd.DataFrame({"Open": [10.0, 11.0], "High": [12.0, 12.0], "Low": [9.0, 10.0], "Close": [11.0, 11.5]},
                            index=pd.DatetimeIndex(["2026-11-02 03:45", "2026-11-02 09:45"], tz="UTC"))
        with mock.patch("dailyfill.daily_from_intraday", return_value={"open": 10.0, "high": 12.0, "low": 9.0, "close": 11.5}):
            out = t.daily(now, get=lambda p: old, bars=lambda: bars)
        self.assertEqual((out.index[-1].date().isoformat(), out["close"].iloc[-1]), ("2026-11-02", 11.5))
        with mock.patch("dailyfill.daily_from_intraday", return_value=None):
            self.assertEqual(t.daily(now, get=lambda p: old, bars=lambda: bars).index[-1].date().isoformat(), "2026-10-30")
