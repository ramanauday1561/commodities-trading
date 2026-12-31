"""The order server for your own picks (server/orders_server.py), against a fake Kite (no network, no orders)."""
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import orders_server as osv  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
SYM = "NIFTY26N0924500CE"


class FakeKite:
    """Orders sit OPEN (or TRIGGER PENDING) until the test fills, triggers or rejects them."""

    def __init__(self):
        self.token, self.book, self.calls, self.prices = "tok", {}, [], {SYM: (100.0, 99.5, 100.5)}

    def place(self, symbol, side, qty, order_type, price, trigger=None, tag=None):
        oid = str(len(self.book) + 1)
        self.book[oid] = {"order_id": oid, "symbol": symbol, "side": side, "qty": qty, "order_type": order_type, "price": price,
                          "trigger": trigger, "tag": tag, "status": "TRIGGER PENDING" if order_type == "SL" else "OPEN",
                          "filled_quantity": 0, "average_price": 0}
        self.calls.append(("place", side, order_type, qty, price, trigger))
        return oid

    def modify(self, oid, price, order_type="LIMIT"):
        self.book[oid]["price"] = price
        self.calls.append(("modify", oid, price))

    def cancel(self, oid):
        if self.book[oid]["status"] == "COMPLETE":
            raise osv.KiteError("InputException: order already complete")
        self.book[oid]["status"] = "CANCELLED"
        self.calls.append(("cancel", oid))

    def orders(self):
        return {k: dict(v) for k, v in self.book.items()}

    def quote(self, symbols):
        out = {}
        for s in symbols:
            if s == "NSE:NIFTY 50":
                out[s] = {"last_price": 24510.0}
            else:
                ltp, bid, ask = self.prices.get(s.split(":")[1], (50.0, 49.5, 50.5))
                out[s] = {"last_price": ltp, "depth": {"buy": [{"price": bid}], "sell": [{"price": ask}]}}
        return out

    def instruments(self):
        return [{"tradingsymbol": f"NIFTY26N09{k}{t}", "name": "NIFTY", "segment": "NFO-OPT", "expiry": "2026-11-09",
                 "strike": str(k), "instrument_type": t, "lot_size": "65"} for k in (24450, 24500, 24550) for t in ("CE", "PE")]

    def charges(self, legs):                                       # Rs 20 brokerage an order, 0.1% STT on sales
        tot = sum(20 + (0.001 * q * p if side == "SELL" else 0) for _, side, q, p in legs)
        return {"total": round(tot, 2), "brokerage": 20.0 * len(legs)}

    def funds(self):
        return {"net": 15000.0, "available": {"opening_balance": 20000.0, "live_balance": 15000.0}}

    def positions(self):
        return [{"tradingsymbol": SYM, "pnl": 650.0}]

    def fill(self, oid, price, qty=None):
        o = self.book[oid]
        o.update(status="COMPLETE", filled_quantity=qty or o["qty"], average_price=price)


class Clock:
    def __init__(self):
        self.t, self.dt = 1000.0, datetime(2026, 11, 6, 10, 0, tzinfo=IST)     # Friday 10:00

    def now(self):
        return self.dt

    def clock(self):
        return self.t


LIMITS = {"max_lots": 2, "max_open": 2, "max_loss_day": 3000}


class Engine_(unittest.TestCase):
    """The set-up the engine's tests share."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite = self.k

    def tearDown(self):
        self.tmp.cleanup()

    def pick(self, **kw):
        req = {"symbol": SYM, "lots": 1, "stop": 80, **kw}
        return self.e.add(req)

    def trade(self, tid):
        return next(t for t in self.e.state["trades"] if t["id"] == tid)


class Engine(Engine_):
    def test_entry_stop_then_target(self):
        tid = self.pick(target=130)
        self.assertEqual(self.k.calls[0], ("place", "BUY", "LIMIT", 65, osv.up(100.5 * 1.01), None))   # never MARKET
        self.k.fill("1", 101.0)
        self.e.tick()
        t = self.trade(tid)
        self.assertEqual((t["status"], t["avg_in"]), ("open", 101.0))
        self.assertEqual(self.k.calls[-1][:4], ("place", "SELL", "SL", 65))                          # the stop is at the exchange
        self.assertEqual(self.k.calls[-1][5], 80.0)
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.e.tick()
        self.assertIn(("cancel", "2"), self.k.calls)                                                 # stop cancelled first
        self.assertEqual((t["status"], self.k.calls[-1][1:3]), ("exiting", ("SELL", "LIMIT")))
        self.k.fill("3", 130.0)
        self.e.tick()
        self.assertEqual((t["status"], t["pnl"], t["why"]), ("closed", round(29 * 65), "target reached"))
        saved = json.load(open(os.path.join(self.tmp.name, "state.json")))
        self.assertEqual(saved["trades"][0]["status"], "closed")

    def test_app_capital_caps_picks_and_keeps_a_running_total(self):
        self.e.limits["capital"] = 7000.0                    # one lot at ~101.5 costs ~Rs6,640 with charges
        tid = self.pick()
        self.assertEqual(self.e.view()["app_money"]["capital"], 7000.0)
        with self.assertRaisesRegex(ValueError, "this app's money left"):
            self.pick()                                      # a second lot would go past 7,000
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.fill("2", 79.0)                               # stopped out: -21 x 65 less charges
        self.e.tick()
        net = self.trade(tid)["net"]
        m = self.e.view()["app_money"]
        self.assertEqual((m["realized"], m["in_use"], m["free"]), (net, 0, round(7000 + net, 2)))
        self.assertEqual((m["today"]["net"], m["today"]["picks"], m["start_today"], m["now"]), (net, 1, 7000.0, round(7000 + net, 2)))
        self.assertEqual(m["days"], [{"d": "2026-11-06", "net": net, "picks": 1}])
        self.e.state["app"]["days"] = {}                     # a pick closed before the per-day record: still today's
        m = self.e.view()["app_money"]
        self.assertEqual((m["today"]["net"], m["start_today"], m["days"][-1]["net"]), (net, 7000.0, net))
        self.c.dt = self.c.dt.replace(day=9)                 # a new day keeps the running total
        self.e._new_day()
        self.assertEqual(self.e.view()["app_money"]["realized"], net)
        self.assertEqual(self.e.view()["app_money"]["start_today"], round(7000 + net, 2))
        self.assertEqual(self.e.view()["app_money"]["days"], [{"d": "2026-11-06", "net": net, "picks": 1}])   # the first day kept
        self.e.limits["capital"] = 9000.0                    # money added: on top of the result so far, once
        self.e.view()
        m = self.e.view()["app_money"]
        self.assertEqual((m["capital"], m["realized"], m["free"], m["now"]), (9000.0, net, round(9000 + net, 2), round(9000 + net, 2)))
        self.assertEqual(m["added"], [{"d": "2026-11-09", "rs": 2000.0}])
        self.assertEqual((m["since"][:10], m["days"]), ("2026-11-06", [{"d": "2026-11-06", "net": net, "picks": 1}]))
        with open(self.e.path) as f:                         # kept on disk: a restart does not add it again
            self.assertEqual(json.load(f)["app"]["added"], m["added"])
        self.e.limits["capital"] = 0                         # the cap taken off and set again: a fresh start
        self.assertIsNone(self.e.view()["app_money"])
        self.e.limits["capital"] = 9000.0
        self.assertEqual(self.e.view()["app_money"]["realized"], 0.0)

    def test_no_app_capital_no_cap(self):
        self.pick()
        self.pick()
        self.assertIsNone(self.e.view()["app_money"])

    def test_stopped_out_at_the_exchange(self):
        tid = self.pick()
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.fill("2", 79.0)
        self.e.tick()
        t = self.trade(tid)
        self.assertEqual((t["status"], t["pnl"], t["why"]), ("closed", -21 * 65, "stopped out"))
        self.assertEqual(t["out_at"], self.c.dt.isoformat(timespec="seconds"))     # the Next 10 chart marks the sale

    def test_triggered_stop_not_filled_is_repriced(self):
        self.pick()
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.book["2"]["status"] = "OPEN"                       # triggered, the limit not reached
        self.k.prices[SYM] = (70.0, 69.0, 71.0)
        self.e.tick()
        self.c.t += osv.SL_WAIT
        self.e.tick()
        self.assertEqual(self.k.calls[-1], ("modify", "2", osv.down(69.0 * 0.99)))

    def test_now_entry_repriced_then_cancelled(self):
        tid = self.pick()
        for _ in range(osv.ENTRY_TRIES):
            self.c.t += osv.ENTRY_WAIT
            self.e.tick()
        self.assertEqual(sum(1 for c in self.k.calls if c[0] == "modify"), osv.ENTRY_TRIES)
        self.c.t += osv.ENTRY_WAIT
        self.e.tick()
        self.assertEqual(self.trade(tid)["status"], "not entered")
        self.assertIn(("cancel", "1"), self.k.calls)

    def test_exit_time(self):
        tid = self.pick(exit_by="10:30")
        self.k.fill("1", 100.0)
        self.e.tick()
        self.c.dt = self.c.dt.replace(minute=30)
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["why"]), ("exiting", "exit time"))

    def test_day_loss_limit_sells_and_locks(self):
        self.pick(lots=2, stop=90)
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.prices[SYM] = (76.0, 75.0, 77.0)                   # 2 lots x 65 x -24 = -3,120: past the 3,000 limit
        self.e.tick()
        self.assertIn("MAX_LOSS_DAY", self.e.state["locked"])
        self.assertEqual(self.e.state["trades"][0]["status"], "exiting")
        with self.assertRaisesRegex(ValueError, "locked"):
            self.pick()

    def test_stop_everything(self):
        a = self.pick()
        self.k.fill("1", 100.0)
        self.e.tick()
        b = self.pick()
        self.e.stop_all()
        self.assertEqual(self.trade(a)["status"], "exiting")
        self.assertEqual(self.trade(b)["status"], "not entered")
        self.assertTrue(self.e.state["locked"])

    def test_part_filled_entry_keeps_what_filled(self):
        tid = self.pick(limit=100)
        self.k.book["1"].update(status="CANCELLED", filled_quantity=30, average_price=100.0)
        self.e.tick()
        t = self.trade(tid)
        self.assertEqual((t["status"], t["filled"]), ("open", 30))
        self.assertEqual(self.k.calls[-1][3], 30)

    def test_rejected_entry(self):
        tid = self.pick()
        self.k.book["1"].update(status="REJECTED", status_message="Insufficient funds")
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["why"]), ("not entered", "Insufficient funds"))

    def test_checks_before_any_order(self):
        cases = [({"lots": 3}, "lots must be"), ({"stop": 120}, "stop must be below"), ({"target": 90}, "target must be above"),
                 ({"symbol": "BANKNIFTYX"}, "not a NIFTY option"), ({"exit_by": "15:20"}, "exit time"), ({"stop": "x"}, "numbers")]
        for kw, msg in cases:
            with self.subTest(kw=kw), self.assertRaisesRegex(ValueError, msg):
                self.pick(**kw)
        self.c.dt = self.c.dt.replace(hour=15, minute=5)
        with self.assertRaisesRegex(ValueError, "picks are taken"):
            self.pick()
        self.c.dt = self.c.dt.replace(hour=10)
        self.e.limits["max_loss_day"] = 500
        with self.assertRaisesRegex(ValueError, "could lose"):
            self.pick()
        self.e.kite = None
        with self.assertRaisesRegex(ValueError, "no Kite login"):
            self.pick()
        self.assertEqual(self.k.calls, [])

    def test_max_open(self):
        self.pick()
        self.pick()
        with self.assertRaisesRegex(ValueError, "MAX_OPEN"):
            self.pick()

    def test_new_day_starts_clean(self):
        self.pick()
        self.e.stop_all()
        self.c.dt = datetime(2026, 11, 9, 9, 20, tzinfo=IST)
        self.e.tick()
        self.assertEqual((self.e.state["day"], self.e.state["locked"], self.e.state["trades"]), ("2026-11-09", None, []))

    def test_chain(self):
        c = self.e.chain()
        self.assertEqual((c["expiry"], c["spot"], c["lot"], len(c["options"])), ("2026-11-09", 24510.0, 65, 6))

    def test_ticks(self):
        self.assertEqual((osv.up(100.51), osv.down(100.54), osv.down(0.01)), (100.55, 100.5, 0.05))


class Unprotected(Engine_):
    """25 Dec 2026: Kite refuses the stop order after the buy filled. The pick used to stay "entering" for good: no
    stop, no exit time, and counted as Rs0 by the daily loss limit."""

    def refuse_stops(self, times=99):
        real, left = self.k.place, [times]

        def place(symbol, side, qty, order_type, price, trigger=None, **kw):
            if order_type == "SL" and left[0]:
                left[0] -= 1
                raise osv.KiteError("InputException: refused")
            return real(symbol, side, qty, order_type, price, trigger, **kw)
        self.k.place = place

    def sells(self):
        return [o for o in self.k.book.values() if o["side"] == "SELL"]

    def test_refused_stop_is_tried_again_then_the_pick_is_sold(self):
        said = []
        self.e._alert = said.append
        self.refuse_stops()
        tid = self.pick()
        self.k.fill("1", 100.0)
        for n in range(osv.SL_TRIES):
            self.assertEqual(self.sells(), [])
            self.e.tick()
        t = self.trade(tid)
        self.assertEqual((t["status"], t["why"]), ("exiting", "Kite refused the stop order; sold"))
        self.assertEqual([(o["order_type"], o["qty"]) for o in self.sells()], [("LIMIT", 65)])     # one sell, never MARKET
        self.assertEqual(len(said), 1)

    def test_a_stop_refused_once_is_placed_on_the_next_look(self):
        self.refuse_stops(1)
        tid = self.pick()
        self.k.fill("1", 100.0)
        self.e.tick()
        self.assertEqual(self.trade(tid)["status"], "open")
        self.e.tick()
        self.e.tick()
        self.assertEqual([o["order_type"] for o in self.sells()], ["SL"])                          # exactly one stop

    def test_price_already_under_the_stop_sells_at_once(self):
        tid = self.pick()
        self.k.fill("1", 100.0)
        self.k.prices[SYM] = (75.0, 74.5, 75.5)
        self.e.tick()
        self.assertEqual(self.trade(tid)["status"], "exiting")
        self.assertEqual([o["order_type"] for o in self.sells()], ["LIMIT"])                       # no stop order Kite would refuse

    def test_loss_limit_and_exit_time_count_a_pick_without_a_stop(self):
        self.refuse_stops(1)
        tid = self.pick(lots=2, stop=90, exit_by="10:30")
        self.k.fill("1", 100.0)
        self.k.prices[SYM] = (91.0, 90.5, 91.5)
        self.e.tick()
        self.assertLess(self.e._pnl_today(), -1000)                                                # not Rs0
        self.c.dt = self.c.dt.replace(minute=30)
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["why"]), ("exiting", "exit time"))


class StillLive(Engine_):
    """25 Dec 2026: Kite does not cancel an order when asked. The server used to carry on as if it had."""

    def refuse_cancels(self, times):
        real, left = self.k.cancel, [times]

        def cancel(oid):
            if left[0]:
                left[0] -= 1
                raise osv.KiteError("NetworkException: Too many requests")
            return real(oid)
        self.k.cancel = cancel

    def live_sells(self):
        return [o["order_type"] for o in self.k.book.values() if o["side"] == "SELL" and o["status"] in ("OPEN", "TRIGGER PENDING")]

    def test_no_sell_while_the_stop_is_live(self):
        tid = self.pick(target=130)
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.refuse_cancels(2)
        for want in (["SL"], ["SL"], ["LIMIT"], ["LIMIT"]):                    # never both at once
            self.e.tick()
            self.assertEqual(self.live_sells(), want)
        self.k.fill("3", 130.0)
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["why"]), ("closed", "target reached"))

    def test_the_stop_fills_while_it_is_being_cancelled(self):
        tid = self.pick(target=130)
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.refuse_cancels(1)
        self.e.tick()
        self.k.fill("2", 80.0)
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["why"]), ("closed", "stopped out"))
        self.assertEqual(self.live_sells(), [])

    def test_phone_is_told_once_when_a_sale_is_stuck(self):
        said = []
        self.e._alert = said.append
        self.pick(target=130)
        self.k.fill("1", 100.0)
        self.e.tick()
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.refuse_cancels(999)
        for _ in range(60):
            self.e.tick()
            self.c.t += 2
        self.assertEqual(len(said), 1)
        self.assertNotIn(SYM, said[0])                                          # no position in an alert or the log
        self.assertLess(len(self.e.state["trades"][0]["log"]), 10)              # the same refusal is logged once

    def test_a_buy_that_is_not_cancelled_is_not_forgotten(self):
        tid = self.pick()
        self.refuse_cancels(1)
        self.e.stop_all()
        self.assertEqual(self.trade(tid)["status"], "entering")
        self.k.fill("1", 100.0)                                                 # it fills after all
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.live_sells()), ("exiting", ["LIMIT"]))

    def test_a_buy_that_fills_as_the_repricing_gives_up_is_kept_with_a_stop(self):
        tid = self.pick()
        for _ in range(osv.ENTRY_TRIES):
            self.c.t += osv.ENTRY_WAIT
            self.e.tick()
        self.c.t += osv.ENTRY_WAIT
        real = self.k.cancel

        def cancel(oid):
            self.k.fill(oid, 100.0)
            return real(oid)
        self.k.cancel = cancel
        self.e.tick()
        self.assertEqual((self.trade(tid)["status"], self.live_sells()), ("open", ["SL"]))

    def test_stop_everything_reaches_every_pick(self):
        a, b = self.pick(), self.pick()
        self.k.fill("1", 100.0)
        self.k.fill("2", 100.0)
        self.e.tick()
        self.refuse_cancels(1)
        self.e.stop_all()                                                       # Kite says no for the first pick only
        self.assertEqual([self.trade(x)["status"] for x in (a, b)], ["exiting", "exiting"])
        self.e.tick()
        self.assertEqual(self.live_sells(), ["LIMIT", "LIMIT"])

    def test_no_new_sell_once_zerodha_squares_off(self):
        self.pick(target=130)
        self.k.fill("1", 100.0)
        self.e.tick()
        self.c.dt = self.c.dt.replace(hour=15, minute=21)
        self.e.tick()
        self.assertEqual(self.live_sells(), [])


class NoAnswer(Engine_):
    """25 Dec 2026: Kite accepts an order but its answer is lost (a timeout). The server used to know nothing of the
    buy (no stop, no exit), or to send the stop or the sell a second time."""

    def lose_answer(self, side, order_type, reached=True):
        """The next order of this kind gets no answer; reached: it is at the exchange all the same."""
        real, left = self.k.place, [1]

        def place(symbol, s, qty, typ, price, trigger=None, **kw):
            if (s, typ) == (side, order_type) and left[0]:
                left[0] = 0
                if reached:
                    real(symbol, s, qty, typ, price, trigger, **kw)
                raise osv.KiteUnsure("no answer from Kite (TimeoutError)")
            return real(symbol, s, qty, typ, price, trigger, **kw)
        self.k.place = place

    def count(self, side, order_type):
        return sum((o["side"], o["order_type"]) == (side, order_type) for o in self.k.book.values())

    def ticks(self, n):
        for _ in range(n):
            self.e.tick()
            self.c.t += 2

    def test_buy_that_reached_kite_gets_its_stop(self):
        self.lose_answer("BUY", "LIMIT")
        tid = self.pick()
        self.k.fill("1", 100.0)
        self.ticks(3)
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["avg_in"]), ("open", 100.0))
        self.assertEqual((self.count("BUY", "LIMIT"), self.count("SELL", "SL")), (1, 1))

    def test_buy_that_never_reached_kite_is_not_sent_again(self):
        self.lose_answer("BUY", "LIMIT", reached=False)
        tid = self.pick()
        self.ticks(29)
        self.assertEqual(self.trade(tid)["status"], "entering")                 # still being looked for
        self.ticks(5)
        self.assertEqual((self.trade(tid)["status"], self.k.book), ("not entered", {}))

    def test_buy_found_after_the_server_restarts(self):
        real = self.k.place

        def place(*a, **kw):
            real(*a, **kw)
            raise SystemExit                                                    # stopped before Kite answered
        self.k.place = place
        with self.assertRaises(SystemExit):
            self.pick()
        self.k.place = real
        self.k.fill("1", 100.0)
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite = self.k
        self.ticks(2)
        self.assertEqual((self.e.state["trades"][0]["status"], self.count("SELL", "SL")), ("open", 1))

    def test_one_stop_and_one_sell_only(self):
        self.lose_answer("SELL", "SL")
        tid = self.pick(target=130)
        self.k.fill("1", 100.0)
        self.ticks(20)
        self.assertEqual((self.trade(tid)["status"], self.count("SELL", "SL")), ("open", 1))
        self.lose_answer("SELL", "LIMIT")
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.ticks(20)
        self.assertEqual((self.trade(tid)["status"], self.count("SELL", "LIMIT")), ("exiting", 1))
        self.assertEqual(self.k.book["2"]["status"], "CANCELLED")
        self.k.fill("3", 130.0)
        self.ticks(1)
        self.assertEqual((self.trade(tid)["status"], self.trade(tid)["pnl"]), ("closed", 30 * 65))

    def test_stop_that_never_reached_kite_is_placed_again(self):
        self.lose_answer("SELL", "SL", reached=False)
        self.pick()
        self.k.fill("1", 100.0)
        self.ticks(4)
        self.assertEqual(self.count("SELL", "SL"), 0)
        self.ticks(4)
        self.assertEqual(self.count("SELL", "SL"), 1)

    def test_stop_everything_while_the_buy_is_unknown(self):
        self.lose_answer("BUY", "LIMIT")
        tid = self.pick()
        self.e.stop_all()
        self.ticks(2)
        self.assertEqual((self.trade(tid)["status"], self.k.book["1"]["status"]), ("not entered", "CANCELLED"))

    def test_a_clear_refusal_leaves_no_pick(self):
        def place(*a, **kw):
            raise osv.KiteError("InputException: no")
        self.k.place = place
        with self.assertRaisesRegex(ValueError, "Kite refused"):
            self.pick()
        self.assertEqual(self.e.state["trades"], [])

    def test_every_order_has_its_own_tag_kite_accepts(self):
        self.pick(target=130)
        self.k.fill("1", 100.0)
        self.ticks(1)
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.ticks(1)
        tags = [o["tag"] for o in self.k.book.values()]
        self.assertEqual((len(tags), len(set(tags))), (3, 3))
        self.assertTrue(all(x.isalnum() and len(x) <= 20 and x.startswith(osv.TAG) for x in tags))

    def test_which_answers_are_unsure(self):
        import io

        def http_error(code, body):
            return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(json.dumps(body).encode()))
        k = osv.Kite("k", "t")
        for err, unsure in ((TimeoutError(), True), (urllib.error.URLError("reset"), True), (ConnectionResetError(), True),
                            (http_error(503, {"error_type": "NetworkException"}), True),
                            (http_error(400, {"error_type": "InputException"}), False),
                            (http_error(429, {"error_type": "NetworkException"}), False)):
            with self.subTest(err=repr(err)), mock.patch.object(osv.urllib.request, "urlopen", side_effect=err):
                with self.assertRaises(osv.KiteError) as got:
                    k.place(SYM, "BUY", 65, "LIMIT", 100.0)
                self.assertEqual(isinstance(got.exception, osv.KiteUnsure), unsure)


class Http(unittest.TestCase):
    def test_passcode_and_no_lockout(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c = Clock()
        e = osv.Engine(os.path.join(tmp.name, "s.json"), dict(LIMITS), now=c.now, clock=c.clock)
        code = "p" * 32
        srv = ThreadingHTTPServer(("127.0.0.1", 0), osv.handler(e, osv.Guard(code), "https://example.github.io"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_port}/api/state"

        def get(tok):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})) as f:
                    return f.status, json.load(f)
            except urllib.error.HTTPError as err:
                return err.code, None
        status, body = get(code)
        self.assertEqual((status, body["kite"], body["limits"]["max_lots"]), (200, False, 2))
        for bad in ["wrong"] * 12 + ["", code[:-1], code + "p"]:
            self.assertEqual(get(bad)[0], 401)
        self.assertEqual(get(code)[0], 200)                      # wrong ones never keep the owner out


class Charges(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite = self.k

    def tearDown(self):
        self.tmp.cleanup()

    def test_estimate_before_buying(self):
        est = self.e.estimate(SYM, 1)
        self.assertEqual((est["qty"], est["price"], est["paid"]), (65, 100.5, round(100.5 * 65)))
        self.assertEqual(est["charges"]["total"], round(40 + 0.001 * 65 * 100.5, 2))
        self.assertEqual(est["breakeven_pts"], round(est["charges"]["total"] / 65, 2))
        with self.assertRaisesRegex(ValueError, "not a NIFTY option"):
            self.e.estimate("INFY", 1)

    def test_closed_trade_is_counted_after_charges(self):
        tid = self.e.add({"symbol": SYM, "lots": 1, "stop": 80, "target": 130})
        t = next(x for x in self.e.state["trades"] if x["id"] == tid)
        self.assertEqual(t["charges_est"], round(40 + 0.001 * 65 * 80, 2))       # sold at the stop: the worst case
        self.k.fill("1", 101.0)
        self.e.tick()
        self.k.prices[SYM] = (131.0, 130.5, 131.5)
        self.e.tick()
        self.k.fill("3", 130.0)
        self.e.tick()
        ch = round(40 + 0.001 * 65 * 130.0, 2)
        self.assertEqual((t["pnl"], t["charges"], t["net"]), (29 * 65, ch, round(29 * 65 - ch, 2)))
        self.assertAlmostEqual(self.e._pnl_today(), 29 * 65 - ch)                  # the loss limit counts charges

    def test_charges_fall_back_when_kite_cannot_say(self):
        def broken(legs):
            raise osv.KiteError("NetworkException")
        self.k.charges = broken
        c = self.e._charges([(SYM, "BUY", 65, 100)], 1)
        self.assertEqual((c["total"], c["source"]), (osv.FALLBACK_CHARGES_LOT, "estimate"))

    def test_money_today_and_history(self):
        self.k.fill(self.k.place(SYM, "BUY", 65, "LIMIT", 100.0), 100.0)
        self.k.fill(self.k.place(SYM, "SELL", 65, "LIMIT", 110.0), 110.0)
        for o in self.k.book.values():                                            # Kite's order fields
            o.update(tradingsymbol=o["symbol"], transaction_type=o["side"])
        path = os.path.join(self.tmp.name, "money.json")
        m = self.e.money(path)
        ch = round(40 + 0.001 * 65 * 110.0, 2)                                   # paise kept, as Kite shows them
        self.assertEqual(m["today"], {"start": 20000, "pnl": 650, "charges": ch, "net": round(650 - ch, 2),
                                      "now": round(20000 + 650 - ch, 2), "orders": 2})
        self.assertEqual(m["free_to_trade"], 15000)
        self.assertEqual([h["d"] for h in m["history"]], ["2026-11-06"])
        self.assertNotIn(SYM, open(path).read())                                   # totals only, never positions


class KiteCharges(unittest.TestCase):
    def test_charges_are_sent_as_json(self):
        """11 Nov 2026: the real call failed with TypeError (urlencode cannot take a list of orders)."""
        seen = {}
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b""
        def fake(req, timeout):
            seen["type"], seen["body"] = req.get_header("Content-type"), json.loads(req.data)
            import io
            return io.BytesIO(json.dumps({"data": [{"charges": {"total": 30.5, "brokerage": 20, "transaction_tax": 5,
                                                                "gst": {"total": 3.6}}}]}).encode())
        orig, osv.urllib.request.urlopen = osv.urllib.request.urlopen, fake
        try:
            c = osv.Kite("k", "t").charges([(SYM, "BUY", 65, 100.0)])
        finally:
            osv.urllib.request.urlopen = orig
        self.assertEqual(seen["type"], "application/json")
        self.assertEqual(seen["body"][0]["tradingsymbol"], SYM)
        self.assertEqual((c["total"], c["stt"], c["gst"]), (30.5, 5.0, 3.6))


class AutoStar(unittest.TestCase):
    """AUTO_STAR=1: each new * lean becomes a pick by itself, once."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()                                   # Friday 10:00, NIFTY 24,510
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite = self.k
        self.k.prices["NIFTY26N0924500PE"] = (80.0, 79.5, 80.5)
        self.doc = {"date": "2026-11-06", "leans": [
            {"at": "09:45", "lean": "up", "confident": True, "made": "09:45"},      # 15 minutes old: too late
            {"at": "09:55", "lean": "up", "confident": False, "made": "09:59"},     # not a star
            {"at": "10:05", "lean": "down", "confident": True, "made": "09:59"}]}   # fresh star

    def tearDown(self):
        self.tmp.cleanup()

    def test_which_leans(self):
        got = osv.auto_leans(self.doc, self.c.now(), set())
        self.assertEqual([x["id"] for x in got], ["2026-11-06 10:05"])
        self.assertEqual(osv.auto_leans(self.doc, self.c.now(), {"2026-11-06 10:05"}), [])
        self.assertEqual(osv.auto_leans({**self.doc, "date": "2026-11-05"}, self.c.now(), set()), [])

    def test_a_star_becomes_one_pick(self):
        docs = [self.doc, None, self.doc]                                      # then unchanged, then the same again
        a = osv.Auto(self.e, fetch=lambda: docs.pop(0), clock=self.c.clock)
        a.tick()
        self.assertEqual(self.k.calls[0][:4], ("place", "BUY", "LIMIT", 65))     # 1 lot, limit order
        t = self.e.state["trades"][0]
        self.assertEqual((t["symbol"], t["lots"], t["exit_by"]), ("NIFTY26N0924500PE", 1, "10:30"))   # ATM PUT, next expiry
        self.assertEqual(t["stop"], osv.down(80.5 * 0.9))
        self.assertIn("10:05 down", t["auto"])
        self.assertEqual(t["lean_info"]["from"], "github")                     # which lean made the pick
        for _ in range(2):
            self.c.t += osv.AUTO_EVERY
            a.tick()
        self.assertEqual(len(self.e.state["trades"]), 1)                        # never twice

    def test_auto_min_size_skips_small_expected_moves(self):
        self.e.auto_min_size = 25
        small = {**self.doc, "leans": [{**l, "size": 18.0} for l in self.doc["leans"]]}
        osv.Auto(self.e, fetch=lambda: small, clock=self.c.clock).tick()
        self.assertEqual(self.e.state["trades"], [])                           # 18 points: skipped, and not retried
        self.assertTrue(self.e.state["auto_done"])
        self.e.state["auto_done"] = []
        big = {**self.doc, "leans": [{**l, "size": 26.5} for l in self.doc["leans"]]}
        osv.Auto(self.e, fetch=lambda: big, clock=self.c.clock).tick()
        self.assertEqual(len(self.e.state["trades"]), 1)                        # 26.5 points: bought

    def test_skipped_stars_are_kept_with_the_reason(self):
        """23 Nov 2026: ten * leans, each refused for costing more than this app's money, and the Money page said
        only '0 picks'. Refused and too-small leans are now kept for the day with the reason."""
        self.e.limits["capital"] = 1000.0                                      # one lot (~Rs5,200) cannot fit
        osv.Auto(self.e, fetch=lambda: self.doc, clock=self.c.clock).tick()
        self.assertEqual(self.e.state["trades"], [])
        sk = self.e.view()["auto_skipped"]
        self.assertEqual([(x["at"], x["lean"], x["kind"]) for x in sk], [("10:05", "down", "refused")])
        self.assertIn("more than this app's money", sk[0]["why"])
        self.e.limits["capital"] = 0
        self.e.auto_min_size = 25
        self.e.state["auto_done"] = []
        small = {**self.doc, "leans": [{**l, "size": 18.0} for l in self.doc["leans"]]}
        osv.Auto(self.e, fetch=lambda: small, clock=self.c.clock).tick()
        self.assertEqual([x["kind"] for x in self.e.view()["auto_skipped"]], ["refused", "small"])
        self.c.dt = self.c.dt.replace(day=self.c.dt.day + 3)                     # Monday: a new day starts clean
        self.e._new_day()
        self.assertEqual(self.e.view()["auto_skipped"], [])

    def test_late_stars_are_kept_with_the_reason(self):
        """25 Nov 2026: four * leans were neither bought nor listed. A * lean that reaches the server after
        AUTO_MAX_AGE is now listed as "late", but only if it was still fresh at some moment after the server started."""
        a = osv.Auto(self.e, fetch=lambda: {"date": "2026-11-06", "leans": []}, clock=self.c.clock)
        a.tick()                                                               # started at 10:00
        self.c.t += 600
        self.c.dt = self.c.dt.replace(minute=10)                               # 10:10: the 10:05 star arrives late
        a.fetch = lambda: self.doc
        self.c.t += osv.AUTO_EVERY
        a.tick()
        sk = self.e.view()["auto_skipped"]
        self.assertEqual([(x["at"], x["kind"]) for x in sk], [("10:05", "late")])  # 09:45 was stale before the start
        self.assertIn("11 minutes after it was made", sk[0]["why"])
        self.assertEqual(self.e.state["trades"], [])
        a.tick()                                                               # listed once only
        self.assertEqual(len(self.e.view()["auto_skipped"]), 1)

    def test_kite_rejected_star_is_kept_with_the_reason(self):
        """25 Nov 2026: Kite took three * orders, then rejected them for the shared account's margin; the pages showed
        nothing. Such a pick is now listed with Kite's message."""
        osv.Auto(self.e, fetch=lambda: self.doc, clock=self.c.clock).tick()
        oid = self.e.state["trades"][0]["entry_id"]
        self.k.book[oid].update(status="REJECTED", status_message="Insufficient funds. Margin required: 33360.14.")
        self.e.tick()
        self.assertEqual(self.e.state["trades"][0]["status"], "not entered")
        sk = self.e.view()["auto_skipped"]
        self.assertEqual([(x["at"], x["lean"], x["kind"]) for x in sk], [("10:05", "down", "refused")])
        self.assertEqual(sk[0]["why"], "Kite rejected the order: Insufficient funds. Margin required: 33360.14.")

    def test_trend_skip_is_off_unless_set(self):
        """AUTO_TREND_SKIP (1 Dec 2026): a * lean against a clearly trending day is skipped only when the owner sets it."""
        up_day = {**self.doc, "leans": [{**l, "er": 0.6, "since_open": 0.8, "k": 5} for l in self.doc["leans"]]}
        osv.Auto(self.e, fetch=lambda: up_day, clock=self.c.clock).tick()             # off: the 10:05 DOWN lean is bought
        self.assertEqual(len(self.e.state["trades"]), 1)
        self.e.state["trades"], self.e.state["auto_done"] = [], []
        self.e.auto_trend_skip = True
        osv.Auto(self.e, fetch=lambda: up_day, clock=self.c.clock).tick()             # on: down on an up-trending day
        self.assertEqual(self.e.state["trades"], [])
        sk = self.e.view()["auto_skipped"]
        self.assertEqual([(x["at"], x["kind"]) for x in sk], [("10:05", "trend")])
        self.assertIn("+0.8% since the open", sk[0]["why"])

    def test_against_trend_rule(self):
        f = osv.against_trend
        self.assertTrue(f({"lean": "down", "er": 0.4, "since_open": 0.5, "k": 2}))
        self.assertFalse(f({"lean": "up", "er": 0.9, "since_open": 0.5, "k": 5}))      # with the trend
        self.assertFalse(f({"lean": "down", "er": 0.39, "since_open": 0.5, "k": 5}))   # not trending enough
        self.assertFalse(f({"lean": "down", "er": 0.9, "since_open": 0.5, "k": 1}))    # under 30 minutes in
        self.assertFalse(f({"lean": "down"}))                                          # no trend fields: never skipped

    def test_view_says_whether_phone_alerts_are_set_up(self):
        self.assertFalse(self.e.view()["alerts"])                      # no NTFY_TOPIC: the Status page says so
        self.e.notify = print
        self.assertTrue(self.e.view()["alerts"])

    def test_execution_log_for_each_automatic_pick(self):
        """17 Dec 2026 (layer 1): how each automatic pick was carried out, kept across days, with a phone alert when
        it goes past EXEC_ALERT."""
        sent = []
        self.e.notify = sent.append
        self.e._alert = lambda text: self.e._send(text)                     # at once, not in a thread
        self.c.dt = self.c.dt.replace(minute=5, second=20)                     # 20 s after the 10:05 candle started
        doc = {**self.doc, "leans": [{**self.doc["leans"][2], "made": "10:05"}]}
        osv.Auto(self.e, fetch=lambda: doc, clock=self.c.clock).tick()
        t = self.e.state["trades"][0]
        self.assertEqual((t["exec"]["mid_in"], t["exec"]["delay_s"]), (80.0, 20))
        self.c.t += 6
        self.k.fill(t["entry_id"], 80.5)                                      # bought at the ask: Rs0.50 x 65 over the middle
        self.e.tick()
        self.assertEqual((t["exec"]["fill_s"], t["exec"]["slip_in"]), (6, 32.5))
        self.k.prices["NIFTY26N0924500PE"] = (90.0, 89.0, 91.0)
        self.c.dt = self.c.dt.replace(minute=36)                               # past the exit time
        self.e.tick()
        self.assertEqual(t["status"], "exiting")
        self.k.fill(t["exit_id"], 88.0)                                       # Rs2 under the middle of 89 / 91
        self.e.tick()
        rec = self.e.state["exec_log"][-1]
        self.assertEqual((rec["at"], rec["side"], rec["slip_out"], rec["slip_rs"]), ("10:05", "down", 130.0, 162.5))
        self.assertEqual(sent, [])                                             # under every alert level
        ex = self.e.view()["execution"]
        self.assertEqual((ex["picks"], ex["refused"], ex["slip_rs"], ex["delay_s"]), (1, 0, 162.5, 20.0))
        self.assertEqual(self.e.view()["settings"]["stop"], osv.AUTO_STOP)
        self.c.dt = self.c.dt.replace(day=9)                                   # Monday: the log stays
        self.e._new_day()
        self.assertEqual(len(self.e.state["exec_log"]), 1)

    def test_execution_alerts(self):
        sent = []
        self.e.notify = sent.append
        self.e._alert = lambda text: self.e._send(text)                     # at once, not in a thread
        self.c.dt = self.c.dt.replace(minute=7)                                # 2 minutes after the candle: slow
        doc = {**self.doc, "leans": [{**self.doc["leans"][2], "made": "10:05"}]}
        osv.Auto(self.e, fetch=lambda: doc, clock=self.c.clock).tick()
        t = self.e.state["trades"][0]
        self.k.fill(t["entry_id"], 80.5)
        self.e.tick()
        self.k.book[t["sl_id"]].update(status="COMPLETE", filled_quantity=65, average_price=65.0)   # 7.4 under the trigger
        self.e.tick()
        self.assertEqual(t["why"], "stopped out")
        self.assertEqual(len(sent), 1)
        self.assertIn("120 s from the lean to the order", sent[0])
        self.assertIn("lost to the spread", sent[0])
        osv.Auto(self.e, fetch=lambda: {**self.doc, "leans": [{**self.doc["leans"][2], "at": "10:15", "made": "10:07"}]},
                 clock=self.c.clock).tick()
        t2 = self.e.state["trades"][1]
        self.k.book[t2["entry_id"]].update(status="REJECTED", status_message="Insufficient funds.")
        self.e.tick()
        self.assertIn("not bought: Kite rejected the order: Insufficient funds.", sent[-1])
        self.assertEqual(self.e.view()["execution"]["refused"], 1)

    def test_auto_strike_buys_one_strike_out_of_the_money(self):
        self.e.auto_strike = 1                                                 # AUTO_STRIKE=otm1: a PUT 50 points lower
        self.k.prices["NIFTY26N0924450PE"] = (60.0, 59.5, 60.5)
        osv.Auto(self.e, fetch=lambda: self.doc, clock=self.c.clock).tick()
        self.assertEqual(self.e.state["trades"][0]["symbol"], "NIFTY26N0924450PE")

    def test_rate_limit_waits_for_the_reset(self):
        import email.message
        a = osv.Auto(self.e, clock=self.c.clock)
        h = email.message.Message()
        h["X-RateLimit-Reset"] = str(self.c.t + 900)
        calls = []
        def refused(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(osv.LEANS_URL, 403, "rate limit exceeded", h, None)
        orig, osv.urllib.request.urlopen = osv.urllib.request.urlopen, refused
        try:
            a.tick()
            self.c.t += osv.AUTO_EVERY * 3                                       # still before the reset: no request
            a.tick()
            self.assertEqual(len(calls), 1)
            self.c.t += 900
            a.tick()
            self.assertEqual(len(calls), 2)
        finally:
            osv.urllib.request.urlopen = orig
        self.assertLessEqual(3600 / osv.AUTO_EVERY, 50)                          # under GitHub's 60 an hour

    def test_a_refused_star_is_not_retried(self):
        self.e.state["locked"] = "stop everything from the phone"
        a = osv.Auto(self.e, fetch=lambda: self.doc, clock=self.c.clock)
        a.tick()
        self.c.t += osv.AUTO_EVERY
        self.e.state["locked"] = None
        a.tick()
        self.assertEqual((self.e.state["trades"], self.k.calls), ([], []))
        self.assertEqual(self.e.state["auto_done"], ["2026-11-06 10:05"])


class Practice(unittest.TestCase):
    """AUTO_STAR=practice: an automatic pick with no order; scored at the stop or the exit time; not in the real P&L."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite, self.e.auto_mode = self.k, "practice"
        self.k.prices["NIFTY26N0924500PE"] = (80.0, 79.5, 80.5)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_order_and_out_at_the_exit_time(self):
        tid = self.e.auto_pick({"at": "10:05", "lean": "down"})
        self.assertEqual(self.k.calls, [])                                       # nothing sent to Kite
        t = self.e.state["trades"][0]
        self.assertEqual((t["status"], t["avg_in"], t["exit_by"], t["practice"]), ("practice", 80.5, "10:30", True))
        self.k.prices["NIFTY26N0924500PE"] = (90.0, 89.5, 90.5)
        self.e.tick()
        self.assertEqual(t["status"], "practice")
        self.c.dt = self.c.dt.replace(minute=30)
        self.e.tick()
        self.assertEqual((t["status"], t["avg_out"], t["why"], t["pnl"]), ("closed", 89.5, "exit time (practice)", round(9 * 65)))
        self.assertIn("charges", t)
        self.assertEqual(self.e._pnl_today(), 0)                                 # never in the real P&L or the limit
        self.assertEqual(self.e.view()["practice_pnl"], round(9 * 65 - t["charges"], 2))
        self.assertEqual(self.k.calls, [])
        self.assertEqual(tid, t["id"])

    def test_stop(self):
        self.e.auto_pick({"at": "10:05", "lean": "down"})
        t = self.e.state["trades"][0]
        self.k.prices["NIFTY26N0924500PE"] = (70.0, 69.5, 70.5)                  # under the 10% stop (72.45)
        self.e.tick()
        self.assertEqual((t["status"], t["avg_out"], t["why"]), ("closed", t["stop"], "stop (practice)"))


class Local(unittest.TestCase):
    """The lean made on the server, 15-120 s after each 10-minute boundary."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.e.kite = self.k
        self.files = {"nextcandle-model.txt": b"m", "nextcandle-size.txt": b"s",
                      "nextcandle-meta.json": json.dumps({"trained_until": "2026-11-05"}).encode()}
        self.seen = []

    def tearDown(self):
        self.tmp.cleanup()

    def lean(self, model_dir, now, get):
        self.seen.append(get("^NSEI"))
        return {"at": now.strftime("%H:%M"), "lean": "down", "confident": True, "pts": -2.0, "size": 26.4, "typical": 21.0}

    def test_boundaries(self):
        b = osv.LocalLeans.boundary
        t = self.c.dt                                                            # 10:00:00 is not a boundary (09:15 + 10n)
        self.assertIsNone(b(t))
        self.assertIsNone(b(t.replace(minute=5, second=10)))                     # too soon: the bar may not be final
        self.assertEqual(b(t.replace(minute=5, second=20)), "10:05")
        self.assertIsNone(b(t.replace(minute=7, second=5)))                      # too late
        self.assertIsNone(b(t.replace(hour=9, minute=15, second=30)))            # 09:15: nothing finished yet
        self.assertEqual(b(t.replace(hour=15, minute=15, second=30)), "15:15")   # 7 Dec 2026: the auction moved to 15:30
        self.assertIsNone(b(t.replace(hour=15, minute=25, second=30)))           # the 15:25 stub: never a lean

    def test_a_local_star_is_bought_once(self):
        self.k.history5 = lambda tok, a, b: [["2026-11-06T09:55:00+0530", 1, 2, 0.5, 1.5, 0],
                                             ["2026-11-06T10:00:00+0530", 1, 2, 0.5, 1.6, 0],
                                             ["2026-11-06T10:05:00+0530", 1, 2, 0.5, 1.7, 0]]   # still forming
        self.k.prices["NIFTY26N0924500PE"] = (80.0, 79.5, 80.5)
        loc = osv.LocalLeans(self.e, os.path.join(self.tmp.name, "model"), download=self.files.__getitem__, lean=self.lean)
        a = osv.Auto(self.e, fetch=lambda: None, clock=self.c.clock, local=loc)
        self.c.dt = self.c.dt.replace(minute=5, second=20)
        a.tick()
        a.tick()                                                                 # same boundary again: nothing new
        self.assertEqual(len(self.e.state["trades"]), 1)
        self.assertEqual(self.e.state["trades"][0]["auto"], "\u2605 10:05 down")
        self.assertEqual(self.e.state["trades"][0]["lean_info"], {"size": 26.4, "typical": 21.0, "from": "server"})
        bars = self.seen[0][self.c.dt.date()]
        self.assertEqual([str(i)[11:16] for i in bars.index], ["09:55", "10:00"])     # the forming 10:05 bar is left out

    def test_a_network_error_does_not_lose_the_lean(self):
        """26 Dec 2026: the candle was marked done before Kite was asked, so one error lost its lean."""
        self.k.prices["NIFTY26N0924500PE"] = (80.0, 79.5, 80.5)
        bars, asked = [["2026-11-06T10:00:00+0530", 1, 2, 0.5, 1.6, 0]], []

        def history5(tok, a, b):
            asked.append(self.c.t)
            if len(asked) == 1:
                raise osv.KiteUnsure("no answer from Kite (TimeoutError)")
            return bars
        self.k.history5 = history5
        loc = osv.LocalLeans(self.e, os.path.join(self.tmp.name, "model"), download=self.files.__getitem__, lean=self.lean)
        a = osv.Auto(self.e, fetch=lambda: None, clock=self.c.clock, local=loc)
        self.c.dt = self.c.dt.replace(minute=5, second=20)
        for _ in range(20):                                                      # 40 seconds of the 2-second loop
            a.tick()
            self.c.t += 2
        self.assertEqual(asked, [1000.0, 1000.0 + osv.LOCAL_WAIT])               # once more, after a pause, then no more
        self.assertEqual(len(self.e.state["trades"]), 1)                         # bought, and only once

    def test_a_lean_is_tried_a_few_times_only(self):
        loc = osv.LocalLeans(self.e, os.path.join(self.tmp.name, "model"), download=self.files.__getitem__, lean=lambda *a, **k: self.seen.append(1))
        self.c.dt = self.c.dt.replace(minute=5, second=20)
        for _ in range(45):
            self.assertIsNone(loc.check())
            self.c.t += 2
        self.assertEqual(len(self.seen), osv.LOCAL_TRIES)

    def test_a_model_trained_on_today_is_not_used(self):
        self.files["nextcandle-meta.json"] = json.dumps({"trained_until": "2026-11-06"}).encode()
        loc = osv.LocalLeans(self.e, os.path.join(self.tmp.name, "model"), download=self.files.__getitem__, lean=self.lean)
        self.c.dt = self.c.dt.replace(minute=5, second=20)
        self.assertIsNone(loc.check())
        self.assertEqual(self.seen, [])


class KiteLogin(unittest.TestCase):
    """The morning Kite login on the VPS: traded with Kite, saved for both servers, copied to GitHub."""

    def test_login_saved_and_copied(self):
        store, seen = tempfile.mkdtemp(), []
        def fake_login(rt, d, key, secret):
            seen.append((rt, key, secret))
            json.dump({"until": "2026-11-12T06:00+05:30", "token": "enc"}, open(os.path.join(d, osv.kite.SESSION), "w"))
        with mock.patch.object(osv.kite, "login", fake_login):
            out = osv.kite_login("AbC123xyz789", store, "k", "s", push=lambda: True)
        self.assertEqual(out, {"until": "2026-11-12T06:00+05:30", "pushed": True})
        self.assertEqual(seen, [("AbC123xyz789", "k", "s")])

    def test_junk_and_kite_refusals(self):
        with mock.patch.object(osv.kite, "login", side_effect=AssertionError("must not be called")):
            for bad in (None, "", "short", "has spaces in it", "x" * 80):
                with self.assertRaisesRegex(ValueError, "not a Kite request token"):
                    osv.kite_login(bad, tempfile.mkdtemp(), "k", "s", push=lambda: True)
        with mock.patch.object(osv.kite, "login", side_effect=RuntimeError("TokenException: secret-ish text")):
            with self.assertRaises(ValueError) as e:
                osv.kite_login("AbC123xyz789", tempfile.mkdtemp(), "k", "s", push=lambda: True)
        self.assertNotIn("AbC123xyz789", str(e.exception))                       # the token is never echoed


class LoginCheck(unittest.TestCase):
    """23 Dec 2026: Kite refused the day's login and nothing told the owner."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.k = Clock(), FakeKite()
        self.e = osv.Engine(os.path.join(self.tmp.name, "state.json"), dict(LIMITS), now=self.c.now, clock=self.c.clock)
        self.sent = []
        self.e._alert = self.sent.append
        self.s = osv.Session(self.e, "k", "s", self.tmp.name, fetch=lambda: b"")

    def tearDown(self):
        self.tmp.cleanup()

    def refuse(self, symbols):
        raise osv.KiteError("TokenException: Incorrect `api_key` or `access_token`.")

    def test_refused_login_alerts_once_then_recovers(self):
        self.e.kite = self.k
        good = self.k.quote
        self.k.quote = self.refuse
        self.s.check(t=1000)
        self.s.check(t=1100)                                   # under 5 minutes: not checked again
        self.s.check(t=1400)                                   # checked again, still refused: no second alert
        self.assertEqual(len(self.sent), 1)
        self.assertIn("log in again", self.sent[0])
        self.k.quote = good
        self.s.check(t=1800)
        self.assertEqual(self.sent[-1], "Kite login works again.")
        self.s.check(t=2200)
        self.assertEqual(len(self.sent), 2)

    def login_file(self, tok, at, until="2026-11-07T06:00+05:30"):
        return json.dumps({"at": at, "until": until, "token": osv.kite._fernet("s").encrypt(tok.encode()).decode()}).encode()

    def test_a_refused_login_is_replaced_by_a_later_one_from_github(self):
        # 30 Dec 2026: the second login of a day went through GitHub's job, not this box
        self.c.dt = datetime(2026, 11, 6, 10, 0, tzinfo=IST)
        path = os.path.join(self.tmp.name, osv.kite.SESSION)
        with open(path, "wb") as f:
            f.write(self.login_file("first", "2026-11-06T07:42+05:30"))
        self.s.refresh()
        self.assertEqual(self.e.kite.token, "first")
        with mock.patch.object(osv.Kite, "quote", self.refuse.__func__):
            for t, raw in ((1000, self.login_file("first", "2026-11-06T07:42+05:30")),          # nothing newer yet
                           (1060, self.login_file("old", "2026-11-06T06:15+05:30")),            # an earlier login
                           (1120, self.login_file("ended", "2026-11-06T09:00+05:30", "2026-11-06T09:30+05:30")),
                           (1180, b"404: Not Found"), (1240, b"")):
                self.s.fetch = lambda raw=raw: raw
                self.s.check(t=t)
                self.s.refresh()
                self.assertEqual(self.e.kite.token, "first")
            self.s.fetch = lambda: self.login_file("second", "2026-11-06T09:59+05:30")
            self.s.check(t=1300)
            self.s.refresh()
        self.assertEqual(self.e.kite.token, "second")
        self.e.kite = self.k                                   # Kite accepts it
        self.s.check(t=1360)
        self.assertEqual((len(self.sent), self.sent[-1]), (2, "Kite login works again."))

    def test_a_working_login_is_never_swapped(self):
        self.c.dt = datetime(2026, 11, 6, 10, 0, tzinfo=IST)
        self.e.kite = self.k
        self.s.fetch = mock.Mock()
        self.s.check(t=1000)
        self.s.fetch.assert_not_called()

    def test_no_login_alerts_after_09_05(self):
        self.e.kite = None
        self.c.dt = datetime(2026, 11, 6, 9, 0, tzinfo=IST)
        self.s.check(t=1000)
        self.assertEqual(self.sent, [])                        # 09:00: still time to log in
        self.c.dt = datetime(2026, 11, 6, 9, 10, tzinfo=IST)
        self.s.check(t=1400)
        self.s.check(t=1800)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("No Kite login", self.sent[0])

    def test_quiet_outside_the_session_and_on_network_errors(self):
        self.e.kite = None
        self.c.dt = datetime(2026, 11, 7, 10, 0, tzinfo=IST)   # Saturday
        self.s.check(t=1000)
        self.c.dt = datetime(2026, 11, 10, 10, 0, tzinfo=IST)  # NSE holiday (10 Nov 2026)
        self.s.check(t=1400)
        self.c.dt = datetime(2026, 11, 6, 15, 20, tzinfo=IST)  # after 15:15
        self.s.check(t=1800)
        self.assertEqual(self.sent, [])
        self.e.kite = self.k
        self.c.dt = datetime(2026, 11, 6, 10, 0, tzinfo=IST)
        def down(symbols):
            raise OSError("timed out")
        self.k.quote = down
        self.s.check(t=2200)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
