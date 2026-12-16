"""The live chart: 10-minute candles, big moves, the scorecard and Grok's budget (no network)."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import grok  # noqa: E402
import live  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def bars(closes, start=(9, 15)):
    """5-minute candles from 09:15 IST with these closes (open = previous close)."""
    t0 = datetime(2026, 10, 27, *start, tzinfo=IST)
    out, prev = [], closes[0]
    for k, c in enumerate(closes):
        out.append((t0 + timedelta(minutes=5 * k), prev, max(prev, c) + 1, min(prev, c) - 1, c))
        prev = c
    return out


class Candles(unittest.TestCase):
    def test_two_5_minute_candles_make_one_10_minute_candle(self):
        c = live.candles10(bars([100.0, 102.0, 101.0, 99.0]))
        self.assertEqual(len(c), 2)
        self.assertEqual((c[0]["open"], c[0]["high"], c[0]["low"], c[0]["close"]), (100.0, 103.0, 99.0, 102.0))
        self.assertEqual(c[1]["time"] - c[0]["time"], 600)
        self.assertEqual(datetime.utcfromtimestamp(c[0]["time"]).strftime("%H:%M"), "09:15")   # IST clock time


class Moves(unittest.TestCase):
    def test_a_drop_of_0_4_pct_in_20_minutes_is_found_once(self):
        closes = [22800.0] * 6 + [22780.0, 22740.0, 22700.0, 22690.0, 22680.0, 22670.0]
        m = live.find_moves(bars(closes))
        self.assertEqual([x["dir"] for x in m], ["down"])                      # not again within 30 minutes
        self.assertLessEqual(m[0]["pct"], -0.4)

    def test_small_wiggles_are_not_moves(self):
        self.assertEqual(live.find_moves(bars([22800.0, 22830.0, 22790.0, 22820.0, 22800.0] * 3)), [])

    def test_known_moves_are_kept(self):
        closes = [22800.0] * 6 + [22700.0] * 4
        first = live.find_moves(bars(closes))
        self.assertEqual(live.find_moves(bars(closes), first), first)


class Scorecard(unittest.TestCase):
    def test_right_side_since_and_the_call(self):
        preds = [{"at": "2026-10-27T09:25+05:30", "pred": 22700.0}, {"at": "2026-10-27T11:05+05:30", "pred": 22780.0},
                 {"at": "2026-10-27T13:05+05:30", "pred": 22770.0}]
        c = live.scorecard(preds, 22753.2, 22749.75 + 50, call_pct=-0.116)
        self.assertEqual(c["right_side_since"], "2026-10-27T11:05+05:30")
        self.assertFalse(c["call_right"])
        self.assertEqual(c["runs"], 3)


class TrackRecord(unittest.TestCase):
    """Each line against "the close = the price then", and Grok's morning read, over the stored days."""

    def test_nearer_than_the_price_then_ties_left_out(self):
        preds = [{"price": 100.0, "pred": 104.0, "ai_close": 101.0},     # close 105: 1 off vs 5 off, nearer
                 {"price": 103.0, "pred": 103.0},                         # the same as the price: left out
                 {"price": 105.5, "pred": 107.0}]                         # 2 off vs 0.5 off: not nearer
        self.assertEqual(live.closer(preds, "pred", 105.0), (1, 2))
        self.assertEqual(live.closer(preds, "ai_close", 105.0), (1, 1))

    def test_record_over_the_stored_days(self):
        store = tempfile.mkdtemp()
        os.makedirs(os.path.join(store, "live"))
        day = lambda move, score, preds: {"card": {"close": 100.0, "move_pct": move}, "morning": {"score": score}, "preds": preds}
        json.dump(day(-0.2, -1, [{"price": 101.0, "pred": 100.5}]), open(os.path.join(store, "live", "2026-10-28.json"), "w"))
        json.dump(day(1.05, -1, [{"price": 98.0, "pred": 97.0, "ai_close": 99.0}, {"price": 99.0, "pred": 99.5}]),
                  open(os.path.join(store, "live", "2026-10-29.json"), "w"))
        json.dump({"preds": [{"price": 1.0, "pred": 1.0}]}, open(os.path.join(store, "live", "2026-10-30.json"), "w"))  # no close yet
        r = live.track_record(store)
        self.assertEqual([x["d"] for x in r["days"]], ["2026-10-28", "2026-10-29"])
        self.assertEqual(r["model"], {"closer": 2, "n": 3, "days": 2})
        self.assertEqual(r["ai"], {"closer": 1, "n": 1, "days": 1})
        self.assertEqual(r["morning"], {"right": 1, "calls": 2, "neutral": 0})


class Retire(unittest.TestCase):
    """After a fair trial, a line below half is retired: hidden, and the AI is not asked any more (31 Oct 2026)."""

    def rec(self, days, closer, n, right=0, calls=0):
        return {"model": {"closer": closer, "n": n, "days": days}, "ai": {"closer": closer, "n": n, "days": days},
                "morning": {"right": right, "calls": calls}}

    def test_trial_then_below_half(self):
        self.assertEqual(live.retired(self.rec(14, 1, 10)), {"model": False, "ai": False, "morning": False})
        self.assertEqual(live.retired(self.rec(15, 4, 10))["ai"], True)
        self.assertEqual(live.retired(self.rec(15, 5, 10))["ai"], False)                # half is not below half
        self.assertTrue(live.retired(self.rec(15, 5, 10, right=9, calls=20))["morning"])
        self.assertFalse(live.retired(self.rec(15, 5, 10, right=10, calls=20))["morning"])
        self.assertFalse(live.retired(None)["model"])


class PausedFeed(unittest.TestCase):
    def test_paused_bars_are_left_out_and_their_candles_marked(self):
        t0 = datetime(2026, 11, 2, 15, 5, tzinfo=IST)
        bars = [(t0 + timedelta(minutes=5 * k), o, h, l, c) for k, (o, h, l, c) in enumerate(
            [(23310.95, 23315.65, 23302.7, 23313.25), (23310.95, 23338.65, 23310.95, 23330.25),
             (23331.1, 23331.1, 23330.35, 23331.1), (23331.1, 23331.1, 23331.1, 23331.1), (23331.1, 23440.8, 23331.1, 23440.8)])]
        kept, gone = live.drop_frozen(bars)
        self.assertEqual([t.strftime("%H:%M") for t in gone], ["15:15", "15:20"])
        c = live.candles10(kept, gone)
        self.assertEqual([(datetime.utcfromtimestamp(x["time"]).strftime("%H:%M"), x.get("paused", False)) for x in c],
                         [("15:05", False), ("15:25", False)])
        c = live.candles10(bars[:4], gone[:1])                                       # 15:15 kept, but its bar paused
        self.assertTrue(c[-1]["paused"])
        st = {"candles": [{"time": c[0]["time"] - 600, "close": 23300.0}] + c, "leans": [{"at": "15:15", "lean": "up"}]}
        self.assertIsNone(live.next_day(st))                                         # a paused candle is not scored


class NextRecord(unittest.TestCase):
    """The Next 10 min page's live record over finished days (2 Nov 2026: -Rs19,095 over 3 days)."""

    def test_days_scored_like_the_page(self):
        store = tempfile.mkdtemp()
        os.makedirs(os.path.join(store, "live"))
        t0 = int(datetime(2026, 10, 30, 15, 5).replace(tzinfo=None).timestamp()) // 86400 * 86400 + (15 * 60 + 5) * 60
        c = [{"time": t0 + 600 * k, "close": v} for k, v in enumerate([100.0, 110.0, 105.0, 104.0])]   # 15:05 ... 15:35
        leans = [{"at": "15:15", "lean": "up"}, {"at": "15:25", "lean": "down"}, {"at": "15:05", "lean": "up"}]
        json.dump({"candles": c, "leans": leans}, open(os.path.join(store, "live", "2026-07-30.json"), "w"))   # before the closing auction
        json.dump({"candles": c, "leans": leans}, open(os.path.join(store, "live", "2026-11-02.json"), "w"))   # today
        r = live.next_record(store, "2026-11-02")
        self.assertEqual((r["days"], r["leans"], r["right"]), (1, 1, 1))              # 15:25 stub and first candle skipped
        self.assertEqual(r["rs"], round((0.5 * 10 - 1.85) * 65))
        self.assertEqual(r["losing_days"], 0)
        os.rename(os.path.join(store, "live", "2026-07-30.json"), os.path.join(store, "live", "2026-08-03.json"))
        self.assertIsNone(live.next_record(store, "2026-11-02"))                      # closing auction: no 15:15 lean counted


class StarReportCard(unittest.TestCase):
    def test_stars_counted_per_day_and_in_total(self):
        store = tempfile.mkdtemp()
        os.makedirs(os.path.join(store, "live"))
        t0 = int(datetime(2026, 11, 11, 10, 5).replace(tzinfo=None).timestamp()) // 86400 * 86400 + (10 * 60 + 5) * 60
        c = [{"time": t0 + 600 * k, "close": v} for k, v in enumerate([100.0, 110.0, 105.0, 104.0])]   # 10:05 ... 10:35
        leans = [{"at": "10:15", "lean": "up", "confident": True, "size": 30.2},      # +10: right, a 25+ star
                 {"at": "10:25", "lean": "up", "confident": True, "size": 18.0},      # -5: wrong
                 {"at": "10:35", "lean": "down", "confident": False}]   # -1: right, not a star
        json.dump({"candles": c, "leans": leans}, open(os.path.join(store, "live", "2026-11-11.json"), "w"))
        r = live.next_record(store, "2026-11-12")
        self.assertEqual(r["by_day"][0]["star"], {"leans": 2, "right": 1, "pts": 5.0})
        self.assertEqual(r["star"], {"days": 1, "leans": 2, "right": 1, "pts": 5.0, "up_days": 1})
        self.assertEqual((r["leans"], r["right"]), (3, 2))
        self.assertEqual(r["by_day"][0]["star_big"], {"leans": 1, "right": 1, "pts": 10.0})
        self.assertEqual(r["star_big"], {"min_size": 25, "days": 1, "leans": 1, "right": 1, "pts": 10.0, "up_days": 1})


class StarAlert(unittest.TestCase):
    def test_only_star_leans_alert_with_side_and_strike(self):
        now = datetime(2026, 11, 11, 10, 25, 40, tzinfo=IST)
        self.assertIsNone(live.star_alert({"at": "10:25", "lean": "up", "pts": 2.0, "confident": False}, 25012.0, now))
        a = live.star_alert({"at": "10:25", "lean": "down", "pts": -3.4, "confident": True, "size": 12.5}, 25037.0, now)
        self.assertEqual((a["kind"], a["side"]), ("star", "PUT"))
        self.assertIn("10:25-10:35", a["body"])
        self.assertIn("25,050 PUT", a["body"])
        self.assertIn("Made 10:25:40", a["body"])
        self.assertIn("\u00b112.5", a["body"])


class Budget(unittest.TestCase):
    def test_stops_at_the_daily_cap_and_needs_the_key(self):
        st = {"grok_calls": grok.DAILY_CAP}
        with mock.patch.object(grok, "ask") as a:
            self.assertIsNone(grok.Budget(st).ask("x"))
        a.assert_not_called()
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(grok.ask("x"))

    def test_json_from_an_answer(self):
        self.assertEqual(grok.json_from('Sure: {"score": -1, "reasons": ["a"]} ok'), {"score": -1, "reasons": ["a"]})
        self.assertIsNone(grok.json_from("no json"))


class Main(unittest.TestCase):
    def setUp(self):
        self.dd, self.store = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.today = {"date": "2026-10-27", "status": "open",
                      "preopen": {"prev_close": 22753.2, "moves_pct": {}, "close": {"direction": "down", "pred_pct": -0.1},
                                  "recorded": {"made_at": "08:57", "close": {"direction": "down", "pred_pct": -0.116},
                                               "from_open": {"direction": "down", "trade": True}}},
                      "intraday": {"price": 22700.0, "move_pct": -0.23, "open": 22760.0, "direction": "down"},
                      "record": {"recent": []}}
        json.dump(self.today, open(os.path.join(self.dd, "today-nifty.json"), "w"))
        json.dump({"pred_close": 22690.0, "p10": 22600.0, "p90": 22780.0}, open(os.path.join(self.dd, "intraday-nifty.json"), "w"))

    def run_at(self, mode, h, m, closes=None, grok_answer="Oil fell on reports of a ceasefire."):
        with mock.patch.object(grok, "ask", return_value=grok_answer) as a, \
                mock.patch("status.notify", return_value={"ntfy": "sent"}) as n:
            out = live.main(self.dd, self.store, mode, datetime(2026, 10, 27, h, m, tzinfo=IST),
                            get_bars=lambda: bars(closes or [22760.0, 22750.0]))
        return out, a, n

    def test_grok_predictions_are_off(self):
        """16 Dec 2026 (owner): no morning read and no AI close guess; the "why it moved" notes stay."""
        self.assertFalse(live.GROK_PREDICTIONS)
        out, a, _ = self.run_at("morning", 8, 50, grok_answer='{"score": 1, "reasons": ["x"]}')
        self.assertIsNone(out["morning"])
        a.assert_not_called()
        closes = [22760.0] * 6 + [22740.0, 22700.0, 22660.0, 22650.0]
        out, a, n = self.run_at("run", 10, 5, closes, grok_answer='{"close": 22735}')
        self.assertNotIn("ai_close", out["preds"][-1])
        self.assertIn("Why (Grok): ", n.call_args.args[0]["body"])                   # the move note is still asked

    @mock.patch.object(live, "GROK_PREDICTIONS", True)
    def test_morning_read_once(self):
        ans = '{"score": -1, "reasons": ["Infosys fell", "oil up", "weak Asia"], "big_event": false, "event": ""}'
        out, a, _ = self.run_at("morning", 8, 50, grok_answer=ans)
        self.assertEqual((out["morning"]["score"], len(out["morning"]["reasons"])), (-1, 3))
        _, a2, _ = self.run_at("morning", 8, 57, grok_answer=ans)
        a2.assert_not_called()

    def test_run_adds_a_prediction_candles_trade_lines_and_a_move_alert(self):
        closes = [22760.0] * 6 + [22740.0, 22700.0, 22660.0, 22650.0]               # 09:15-10:05, then a drop
        out, a, n = self.run_at("run", 10, 5, closes)
        self.assertEqual(out["preds"][-1]["pred"], 22690.0)
        self.assertEqual(len(out["candles"]), 5)
        self.assertEqual(out["trade"], {"side": "PUT", "entry": 22760.0, "stop": 22873.8})
        self.assertEqual(out["call"]["target"], round(22753.2 * (1 - 0.116 / 100), 2))
        self.assertEqual(len(out["moves"]), 1)
        self.assertIn("Why (Grok): Oil fell", n.call_args.args[0]["body"])
        _, _, n2 = self.run_at("run", 10, 15, closes)                                # the same move is not sent again
        n2.assert_not_called()

    def test_old_moves_on_a_first_run_are_kept_but_not_alerted(self):
        closes = [22760.0] * 6 + [22740.0, 22700.0, 22660.0, 22650.0]
        out, a, n = self.run_at("run", 13, 0, closes)
        self.assertEqual(len(out["moves"]), 1)
        n.assert_not_called()
        self.assertFalse(any("moved" in c.args[0] for c in a.call_args_list))      # no note asked for an old move

    @mock.patch.object(live, "GROK_PREDICTIONS", True)
    def test_the_ai_predicts_the_close_beside_our_model(self):
        closes = [22760.0] * 6 + [22740.0, 22720.0]
        ans = '{"close": 22735, "direction": "down", "confidence": 60, "why": "Slipping with banks."}'
        out, a, _ = self.run_at("run", 9, 55, closes, grok_answer=ans)
        p = out["preds"][-1]
        self.assertEqual((p["pred"], p["ai_close"], p["ai_conf"]), (22690.0, 22735.0, 60))
        out, a, _ = self.run_at("run", 9, 55, closes, grok_answer='{"close": 30000}')     # not a forecast: dropped
        self.assertNotIn("ai_close", out["preds"][-1])

    def test_a_retired_ai_is_not_asked(self):
        closes = [22760.0] * 6 + [22740.0, 22720.0]
        with mock.patch.object(live, "track_record", return_value={"retired": {"ai": True, "morning": True}}):
            out, a, _ = self.run_at("run", 9, 55, closes, grok_answer='{"close": 22735}')
            self.assertNotIn("ai_close", out["preds"][-1])
            self.assertFalse(any("predict" in str(c.args[0]).lower() and "close" in str(c.args[0]).lower() for c in a.call_args_list))
            out, a, _ = self.run_at("morning", 8, 50, grok_answer='{"score": 1, "reasons": []}')
            self.assertIsNone(out["morning"])

    def test_next_candle_page_file_keeps_the_days_leans(self):
        lean = {"at": "10:15", "lean": "up", "pts": 2.0, "confident": False, "record": {"text": "x"}}
        with mock.patch.object(live, "_next", return_value=lean):
            self.run_at("run", 10, 5, [22760.0] * 10)
        with mock.patch.object(live, "_next", return_value={**lean, "at": "10:25", "lean": "down"}):
            self.run_at("run", 10, 15, [22760.0] * 12)
        nx = json.load(open(os.path.join(self.dd, "next-nifty.json")))
        self.assertEqual([(x["at"], x["lean"], x["made"]) for x in nx["leans"]], [("10:15", "up", "10:05"), ("10:25", "down", "10:15")])
        self.assertNotIn("next", json.load(open(os.path.join(self.dd, "live-nifty.json"))))   # the Live page is unchanged

    def test_no_session_no_file(self):
        self.today["date"] = "2026-10-26"
        json.dump(self.today, open(os.path.join(self.dd, "today-nifty.json"), "w"))
        self.assertIsNone(self.run_at("run", 10, 5)[0])


if __name__ == "__main__":
    unittest.main()


class Replay(unittest.TestCase):
    def test_each_step_sees_only_what_was_known_and_is_scored(self):
        import replay
        t0 = datetime(2026, 10, 27, 9, 15, tzinfo=IST)
        b = [(t0 + timedelta(minutes=5 * k), 22750.0, 22760.0, 22740.0, 22750.0 + k) for k in range(75)]
        heads = [{"at": datetime(2026, 10, 27, 8, 0, tzinfo=IST), "title": "Oil near 6-month high"},
                 {"at": datetime(2026, 10, 27, 13, 0, tzinfo=IST), "title": "Nifty slips after lunch"}]
        prompts = []

        def ask(p, **kw):
            prompts.append(p)
            return '{"close": 22900, "direction": "up", "confidence": 60, "why": "x"}' if len(prompts) % 2 else '{"close": 30000}'
        with tempfile.TemporaryDirectory() as dd, tempfile.TemporaryDirectory() as st:
            out = replay.main(dd, st, datetime(2026, 10, 27).date(), ask=ask, bars=b, heads=heads, pc=22753.2)
            self.assertTrue(os.path.exists(os.path.join(dd, "replay-nifty-2026-10-27.json")))
        self.assertEqual(len(out["steps"]), 37)                                  # 09:25 ... 15:25
        self.assertTrue(all("Nifty slips" not in p for p in prompts[:21]))       # 13:00 news hidden before 13:05
        self.assertIn("Nifty slips", prompts[-1])
        self.assertTrue(all(s.get("ai_close") in (None, 22900.0) for s in out["steps"]))   # 30000 is not a forecast
        self.assertEqual(out["summary"]["steps"], 19)
