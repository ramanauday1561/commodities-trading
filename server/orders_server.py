"""Order server for your own NIFTY option picks (5 Nov 2026, asked by the user). Runs on a small server with a static
IP (server/setup.sh: a Hostinger VPS in Mumbai since 10 Nov 2026), because since 1 April 2026 Zerodha accepts orders through the
Kite Connect API only from a static IP whitelisted in the Kite developer console. Market data needs no static IP and
stays on GitHub Actions; the website stays on GitHub Pages.

What it does: you enter a pick on the phone (docs/orders.html): the option, the lots, the entry (now, or a limit
price), a stop-loss price, an optional target and a time to be out by. From then on the server runs it by itself:
  1. entry: a LIMIT buy (a "now" entry is priced a little above the best ask and re-priced up to 3 times, then
     cancelled if still not filled: never a MARKET order, so a thin book cannot fill it at any price);
  2. as soon as it fills, a stop-loss order is placed at the exchange (SL: trigger at your stop, limit a few % under
     it), so the stop holds even if this server goes down;
  3. it watches the price every 2 seconds: at your target, or at your exit time, it cancels the stop order and sells
     with a LIMIT order a little under the best bid (re-priced until filled);
  4. a stop order that triggered but did not fill within 10 seconds is re-priced under the bid.
Hard limits, set on the server only (/etc/nifty-orders.env, not from the phone): MAX_LOTS a pick, MAX_OPEN picks at
once, MAX_LOSS_DAY rupees: when today's realised plus open loss reaches it, everything is sold and no new pick is taken
until tomorrow. "Stop everything" on the phone does the same at once. Buying NIFTY options only (the most a pick can
lose is what it paid); intraday (MIS), so Zerodha also squares off anything left at about 15:20.

Privacy: the picks, orders and P&L stay on this server (its own disk) and your phone; nothing is written to the
repository or printed with prices in the logs. The phone talks to the server over HTTPS (Caddy, a certificate for
<ip>.sslip.io) with a long passcode made at setup (240 random bits: it cannot be guessed, so there is no lock-out that
a stranger, or a mistyped passcode on the phone, could use to keep the owner out).
The day's Kite access token comes from the morning login as before (the kite-session branch, encrypted with the API
secret, which this server also holds).

Usage: python3 server/orders_server.py            (systemd runs it; settings from the environment, see setup.sh)
"""
import hmac
import http.client
import subprocess
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import kite  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
API = "https://api.kite.trade"
TICK, TAG = 0.05, "niftyapp"
OPEN_T, LAST_ENTRY_T, LAST_EXIT_T = "09:15", "15:00", "15:15"
ENTRY_TRIES, ENTRY_WAIT, EXIT_WAIT, SL_WAIT = 3, 15, 5, 10       # re-prices; seconds between them
SL_TRIES = 3                    # times Kite may refuse a pick's stop order before the pick is sold
UNSURE_WAIT = {"entry_id": 60, "sl_id": 10, "exit_id": 10}      # s after which an order Kite never answered about, and
                                # does not list, was not placed (longer for a buy: waiting costs nothing, it is not resent)
SELL_STUCK = 60                 # s a sale may take before the phone is told to check Kite
SQUARE_OFF_T = "15:20"          # from here Zerodha squares off MIS itself: no new sell, or the option could be sold twice
DEAD = ("REJECTED", "CANCELLED")
REPO = "ramanauday1561/commodities-trading"
SESSION_URL = f"https://raw.githubusercontent.com/{REPO}/kite-session/session.json"
LEANS_URL = "https://api.github.com/repos/ramanauday1561/commodities-trading/contents/next-nifty.json?ref=site-data"
# 11 Nov 2026: GitHub allows 60 API requests an hour per address without a login, 304 answers included, so polling
# every 20 seconds was refused from 12:2x on and the 12:35 and 12:45 stars were missed; every 75 s is 48 an hour
AUTO_EVERY, AUTO_MAX_AGE, AUTO_STOP, AUTO_HOLD = 75, 180, 0.10, 30   # poll s; a lean older than this is skipped; stop; minutes
FALLBACK_CHARGES_LOT = 120      # Rs a lot for a round trip when Kite's charges API cannot be reached (option_study.py)
# 17 Dec 2026 (owner: "layer 1", learn from every trade what is not luck): how each automatic pick was carried out.
# Kept for the last EXEC_KEEP picks (state "exec_log", across days); a pick past one of these sends a phone alert.
EXEC_KEEP = 200
LOGIN_CHECK_EVERY = 300         # s between checks that Kite still accepts the day's login (Session.check)
EXEC_ALERT = {"delay_s": 90, "fill_s": 45, "slip_rs": 300}   # s from the lean's candle to the order; s to fill; Rs lost to the spread


def up(x):
    """Price rounded up to the tick."""
    return round(-(-round(x / TICK, 6) // 1) * TICK, 2)


def down(x):
    return max(TICK, round((round(x / TICK, 6) // 1) * TICK, 2))


def trading_day(d):
    """NSE trading day (scripts/calendars.py; plain weekdays if exchange_calendars is missing)."""
    try:
        import calendars
        return calendars.is_session(d, "XBOM")
    except Exception:
        return d.weekday() < 5


def hm(now):
    return now.strftime("%H:%M")


class KiteError(RuntimeError):
    pass


class KiteUnsure(KiteError):
    """No clear answer (a timeout, a lost connection, an HTTP 5xx): an order sent may or may not have reached the
    exchange. Any other KiteError is a refusal: nothing was placed."""


class Kite:
    """The few Kite Connect calls the server needs (orders, quotes, instruments)."""

    def __init__(self, key, token):
        self.key, self.token = key, token

    def _call(self, method, path, data=None, raw=False, as_json=False):
        h = {"X-Kite-Version": "3", "User-Agent": "nifty-orders", "Authorization": f"token {self.key}:{self.token}"}
        if as_json:                                                   # a list of orders: urlencode cannot take it
            body, h["Content-Type"] = json.dumps(data).encode(), "application/json"
        else:
            body = urllib.parse.urlencode(data).encode() if data is not None else None
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, data=body, headers=h, method=method), timeout=15) as f:
                return f.read().decode() if raw else json.load(f)["data"]
        except urllib.error.HTTPError as e:
            try:
                j = json.load(e)
            except Exception:
                j = {}
            raise (KiteUnsure if e.code >= 500 else KiteError)(
                f"{j.get('error_type', 'HTTP ' + str(e.code))}: {j.get('message', '')}".strip()) from None
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:   # timeouts are OSErrors
            raise KiteUnsure(f"no answer from Kite ({type(e).__name__})") from None

    def place(self, symbol, side, qty, order_type, price, trigger=None, tag=TAG):
        d = {"exchange": "NFO", "tradingsymbol": symbol, "transaction_type": side, "quantity": qty, "product": "MIS",
             "order_type": order_type, "price": f"{price:.2f}", "validity": "DAY", "tag": tag}
        if trigger is not None:
            d["trigger_price"] = f"{trigger:.2f}"
        return self._call("POST", "/orders/regular", d)["order_id"]

    def modify(self, order_id, price, order_type="LIMIT"):
        self._call("PUT", f"/orders/regular/{order_id}", {"order_type": order_type, "price": f"{price:.2f}"})

    def cancel(self, order_id):
        self._call("DELETE", f"/orders/regular/{order_id}")

    def orders(self):
        """{order_id: {status, filled_quantity, average_price, status_message}} for today."""
        return {o["order_id"]: o for o in self._call("GET", "/orders")}

    def quote(self, symbols):
        q = "&".join("i=" + urllib.parse.quote(s) for s in symbols)
        return self._call("GET", f"/quote?{q}")

    def charges(self, legs):
        """Kite's own charges (its virtual contract note) for [(symbol, "BUY"/"SELL", qty, price)]: the total and its
        parts in rupees (brokerage, STT, exchange and SEBI fees, stamp duty, GST)."""
        rows = [{"order_id": str(i), "exchange": "NFO", "tradingsymbol": s, "transaction_type": side, "variety": "regular",
                 "product": "MIS", "order_type": "LIMIT", "quantity": int(q), "average_price": float(p)}
                for i, (s, side, q, p) in enumerate(legs, 1)]
        out = {"total": 0.0, "brokerage": 0.0, "stt": 0.0, "exchange": 0.0, "sebi": 0.0, "stamp": 0.0, "gst": 0.0}
        for r in self._call("POST", "/charges/orders", rows, as_json=True):
            c = r.get("charges") or {}
            for k, src in (("total", "total"), ("brokerage", "brokerage"), ("stt", "transaction_tax"),
                           ("exchange", "exchange_turnover_charge"), ("sebi", "sebi_turnover_charge"), ("stamp", "stamp_duty")):
                out[k] += float(c.get(src) or 0)
            out["gst"] += float((c.get("gst") or {}).get("total") or 0)
        return {k: round(v, 2) for k, v in out.items()}

    def funds(self):
        """The equity segment of the account: opening balance, live balance, money free to trade."""
        return self._call("GET", "/user/margins/equity")

    def positions(self):
        return self._call("GET", "/portfolio/positions").get("net", [])

    def history5(self, instrument, start, end):
        """5-minute candles [[time, o, h, l, c, volume], ...] (market data: any IP)."""
        q = urllib.parse.urlencode({"from": f"{start:%Y-%m-%d %H:%M:%S}", "to": f"{end:%Y-%m-%d %H:%M:%S}"})
        return self._call("GET", f"/instruments/historical/{instrument}/5minute?{q}").get("candles", [])

    def instruments(self):
        import csv
        import io
        return list(csv.DictReader(io.StringIO(self._call("GET", "/instruments/NFO", raw=True))))


def best(q):
    """(ltp, bid, ask) from a full quote."""
    d = q.get("depth") or {}
    bid = next((x["price"] for x in d.get("buy", []) if x.get("price")), None)
    ask = next((x["price"] for x in d.get("sell", []) if x.get("price")), None)
    return q.get("last_price"), bid, ask


class Engine:
    """Your picks and the orders for them. One lock; the HTTP threads and the 2-second loop both use it."""

    def __init__(self, state_path, limits, now=None, clock=time.time):
        self.path, self.limits = state_path, limits
        self.now = now or (lambda: datetime.now(IST))
        self.clock = clock
        self.lock = threading.RLock()
        self.kite, self.contracts, self.contracts_day = None, {}, None
        self.auto_mode = ""                     # "on": real orders, "practice": no orders, "": off (AUTO_STAR)
        self.auto_strike = 0                    # strikes out of the money for automatic picks (AUTO_STRIKE, 17 Nov 2026)
        self.auto_min_size = 0.0                # only * leans whose expected move is this many points or more (AUTO_MIN_SIZE)
        self.auto_trend_skip = False            # skip * leans against a trending day (AUTO_TREND_SKIP, 1 Dec 2026)
        self.notify = None                      # a phone alert (text) -> None; main() sets it when NTFY_TOPIC is set
        self.state = {"day": None, "locked": None, "trades": []}
        try:
            self.state.update(json.load(open(state_path)))
        except (OSError, ValueError):
            pass
        self._new_day()

    # ------------------------------------------------------------------ state
    def _new_day(self):
        today = self.now().date().isoformat()
        if self.state.get("day") != today:
            for t in self.state["trades"]:                    # MIS: Zerodha squared off anything left yesterday
                if t["status"] in ("entering", "open", "exiting"):
                    print(f"pick {t['id']} was still {t['status']} at the end of {self.state.get('day')}: check Kite", flush=True)
            self.state = {"day": today, "locked": None, "trades": [], "app": self.state.get("app"),
                          "exec_log": self.state.get("exec_log", [])}
            self.save()

    # ------------------------------------------------------------------ this app's own money (APP_CAPITAL)
    # 17 Nov 2026 (asked by the owner): the Kite wallet is shared with another app, so this server may use only its own
    # money: APP_CAPITAL rupees (17,062.60 when set) plus what its real picks have made or lost since, after charges;
    # a pick is refused when its cost would go past what is left. The running total survives new days and, since
    # 28 Dec 2026, a new APP_CAPITAL: the difference is money added (or taken out), never a fresh start. 0 or unset: no
    # cap (Kite's own funds are the only limit); a cap after that starts from zero.
    def _app(self):
        cap = float(self.limits.get("capital") or 0)
        a = self.state.get("app") or {}
        if a.get("base") != cap:
            now = self.now().isoformat(timespec="seconds")
            if a.get("base") and cap:
                a = {**a, "base": cap, "added": (a.get("added") or []) + [{"d": now[:10], "rs": round(cap - a["base"], 2)}]}
            else:
                a = {"base": cap, "realized": 0.0, "since": now}
            self.state["app"] = a
            self.save()
        self.state["app"] = a
        return a

    def _app_money(self):
        """{"capital", "realized", "in_use", "free"} in rupees, or None with no cap."""
        a = self._app()
        if not a["base"]:
            return None
        real = [t for t in self.state["trades"] if not t.get("practice") and t["status"] != "not entered"]
        live = [t for t in real if t["status"] in ("entering", "open", "exiting")]
        in_use = sum((t.get("avg_in") or t["entry_price"]) * (t.get("filled") or t["qty"]) + t.get("charges_est", 0) for t in live)
        # today from today's own picks (the state holds only today's): right even for a pick that closed before the
        # per-day record existed (17 Nov 2026: the page showed Rs0.00 for a day with a -Rs248.47 pick)
        closed = [t for t in real if t["status"] == "closed" and t.get("net") is not None]
        today_closed = round(sum(t["net"] for t in closed), 2)
        days = {d: dict(v) for d, v in (a.get("days") or {}).items()}
        # 19 Nov 2026: a result booked before the per-day record existed (17 Nov's -Rs248.47) goes on the first day,
        # so the days add up to the running total
        gap = round(a["realized"] - sum(v["net"] for v in days.values()), 2)
        if abs(gap) >= 0.01:
            first = days.setdefault(a["since"][:10], {"net": 0.0, "picks": 0})
            first["net"], first["picks"] = round(first["net"] + gap, 2), max(first["picks"], 1)
        if closed:
            days[self.state["day"]] = {"net": today_closed, "picks": len(closed)}
        open_pnl = sum(self._pnl(t) for t in live)
        # 17 Nov 2026 (owner: "show only this app's money"): the Money page reads these instead of Kite's whole account
        return {"capital": a["base"], "realized": round(a["realized"], 2), "since": a["since"], "in_use": round(in_use, 2),
                "added": a.get("added") or [],
                "free": round(a["base"] + a["realized"] - in_use, 2),
                "start_today": round(a["base"] + a["realized"] - today_closed, 2),
                "today": {"net": round(today_closed + open_pnl, 2), "closed": round(today_closed, 2), "open": round(open_pnl, 2),
                          "picks": len(real), "open_picks": len(live),
                          "charges": round(sum(t.get("charges", t.get("charges_est", 0)) for t in real), 2)},
                "now": round(a["base"] + a["realized"] + open_pnl, 2),
                "days": [{"d": d, **v} for d, v in sorted(days.items())][-60:]}

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f)
        os.replace(tmp, self.path)

    def log(self, t, msg):
        t.setdefault("log", []).append(f"{hm(self.now())} {msg}")

    def lot_size(self, symbol):
        return int(self.contracts.get(symbol, {}).get("lot_size") or 0)

    def load_contracts(self):
        today = self.now().date().isoformat()
        if self.kite and self.contracts_day != today:
            self.contracts = {r["tradingsymbol"]: r for r in self.kite.instruments()
                              if r.get("name") == "NIFTY" and r.get("segment") == "NFO-OPT" and r.get("expiry", "") >= today}
            self.contracts_day = today

    # ------------------------------------------------------------------ charges and money
    def _charges(self, legs, lots):
        """Kite's charges for these legs, or about FALLBACK_CHARGES_LOT a lot when Kite cannot say (marked "estimate")."""
        try:
            c = self.kite.charges(legs)
            c["source"] = "kite"
            return c
        except Exception as e:                                          # never block an exit on a charges lookup
            print(f"charges: {type(e).__name__}", flush=True)
            return {"total": float(FALLBACK_CHARGES_LOT * max(lots, 1)), "source": "estimate"}

    def estimate(self, sym, lots):
        """Before buying: what one round trip at today's price costs, and the move needed just to cover it."""
        with self.lock:
            if not self.kite:
                raise ValueError("no Kite login today: log in on the Kite page first")
            self.load_contracts()
            sym = str(sym or "").strip().upper()
            if sym not in self.contracts:
                raise ValueError(f"{sym or 'the option'} is not a NIFTY option trading today")
            lots = max(1, int(lots or 1))
            qty = lots * self.lot_size(sym)
            ltp, bid, ask = best(self.kite.quote([f"NFO:{sym}"]).get(f"NFO:{sym}", {}))
            ref = ask or ltp
            if not ref or not qty:
                raise ValueError("no price for that option right now")
            c = self._charges([(sym, "BUY", qty, ref), (sym, "SELL", qty, ref)], lots)
            return {"symbol": sym, "qty": qty, "price": ref, "paid": round(ref * qty), "charges": c,
                    "breakeven_pts": round(c["total"] / qty, 2)}

    def money(self, history_path=None):
        """The account's money today from Kite: the day's P&L before and after charges, the balance, and one row a day
        kept on this server (totals only, never positions)."""
        k = self.kite                                                   # Kite calls only: not under the trading lock
        if not k:
            raise ValueError("no Kite login today: log in on the Kite page first")
        f = k.funds()
        av = f.get("available") or {}
        pnl = sum(float(p.get("pnl") or 0) for p in k.positions())
        done = [o for o in k.orders().values() if o.get("status") == "COMPLETE" and int(o.get("filled_quantity") or 0)]
        legs = [(o["tradingsymbol"], o["transaction_type"], int(o["filled_quantity"]), float(o["average_price"])) for o in done]
        ch = self._charges(legs, len(legs) // 2) if legs else {"total": 0.0, "source": "kite"}
        start = float(av.get("opening_balance") or 0)
        day = {"start": round(start, 2), "pnl": round(pnl, 2), "charges": round(ch["total"], 2), "net": round(pnl - ch["total"], 2),
               "now": round(start + pnl - ch["total"], 2), "orders": len(done)}         # paise kept (12 Nov 2026, as Kite shows)
        hist = {}
        if history_path:
            with self.lock:                                           # one writer at a time
                try:
                    hist = json.load(open(history_path))
                except (OSError, ValueError):
                    pass
                hist[self.state["day"] or self.now().date().isoformat()] = day
                hist = dict(sorted(hist.items())[-90:])
                tmp = history_path + ".tmp"
                with open(tmp, "w") as fh:
                    json.dump(hist, fh)
                os.replace(tmp, history_path)
        return {"day": self.state["day"], "now": self.now().isoformat(timespec="seconds"), "today": day,
                "charges": ch, "free_to_trade": round(float(f.get("net") or 0), 2), "app_money": self._app_money(),
                "history": [{"d": d, **v} for d, v in hist.items()]}

    def auto_pick(self, lean):
        """A pick for one * lean (Auto): the option of the next expiry after today on its side, at the money or, with
        AUTO_STRIKE (17 Nov 2026, the owner chose cheaper strikes), that many 50-point strikes out of the money."""
        with self.lock:
            if not self.kite:
                raise ValueError("no Kite login today")
            self.load_contracts()
            today = self.now().date().isoformat()
            exps = sorted({r["expiry"] for r in self.contracts.values() if r["expiry"] > today})
            spot = self.kite.quote(["NSE:NIFTY 50"]).get("NSE:NIFTY 50", {}).get("last_price")
            if not exps or not spot:
                raise ValueError("no expiry or no NIFTY price")
            typ = "CE" if lean["lean"] == "up" else "PE"
            k = round(spot / 50) * 50 + (1 if typ == "CE" else -1) * 50 * self.auto_strike
            sym = next((s for s, r in self.contracts.items() if r["expiry"] == exps[0] and r["instrument_type"] == typ
                        and float(r["strike"]) == k), None)
            if not sym:
                raise ValueError(f"no {k} {typ} for {exps[0]}")
            ltp, bid, ask = best(self.kite.quote([f"NFO:{sym}"]).get(f"NFO:{sym}", {}))
            ref = ask or ltp
            if not ref:
                raise ValueError(f"no price for {sym}")
            sent = self.clock()
            out = min((self.now() + timedelta(minutes=AUTO_HOLD)).strftime("%H:%M"), LAST_EXIT_T)
            if self.auto_mode == "practice":
                return self._practice(sym, ref, ltp, down(ref * (1 - AUTO_STOP)), out, lean)
            tid = self.add({"symbol": sym, "lots": 1, "stop": down(ref * (1 - AUTO_STOP)), "exit_by": out})
            t = next(x for x in self.state["trades"] if x["id"] == tid)
            t["auto"] = f"\u2605 {lean['at']} {lean['lean']}"
            t["lean_info"] = lean_info(lean)
            t["exec"] = {"lean_at": lean["at"], "sent": sent, "mid_in": round((bid + ask) / 2, 2) if bid and ask else ref,
                         "delay_s": self._since_candle(lean["at"])}
            self.log(t, f"placed by itself for the \u2605 lean {lean['at']} {lean['lean']} ({lean_text(lean)})")
            self.save()
            return tid

    def _practice(self, sym, ref, ltp, stop, exit_by, lean):
        """AUTO_STAR=practice (11 Nov 2026): everything a real automatic pick does, except sending the order. Bought at
        the ask then, sold at the stop (when the last price reaches it) or at the bid at the exit time; Kite's charges.
        Kept with the day's picks, marked practice, and never counted in the real P&L or the daily loss limit."""
        now = self.now()
        if not (OPEN_T <= hm(now) < LAST_ENTRY_T) or now.weekday() >= 5:
            raise ValueError(f"picks are taken from {OPEN_T} to {LAST_ENTRY_T} on market days")
        qty = self.lot_size(sym)
        t = {"id": uuid.uuid4().hex[:8], "symbol": sym, "lots": 1, "qty": qty, "limit": None, "stop": stop, "target": None,
             "exit_by": exit_by, "status": "practice", "made": now.isoformat(timespec="seconds"), "filled": qty,
             "avg_in": ref, "avg_out": None, "ltp": ltp, "why": None, "practice": True,
             "auto": f"\u2605 {lean['at']} {lean['lean']}", "lean_info": lean_info(lean)}
        self.log(t, f"practice: would buy {qty} at {ref} for the \u2605 lean {lean['at']} {lean['lean']} (no order sent)")
        self.state["trades"].append(t)
        self.save()
        return t["id"]

    def _practice_tick(self, now):
        open_ = [t for t in self.state["trades"] if t["status"] == "practice"]
        if not open_ or not self.kite:
            return
        quotes = self.kite.quote([f"NFO:{s}" for s in {t["symbol"] for t in open_}])
        for t in open_:
            ltp, bid, _ = best(quotes.get(f"NFO:{t['symbol']}", {}))
            t["ltp"] = ltp
            if ltp and ltp <= t["stop"]:
                self._closed(t, t["stop"], "stop (practice)")
            elif hm(now) >= t["exit_by"]:
                self._closed(t, bid or ltp or t["avg_in"], "exit time (practice)")

    # ------------------------------------------------------------------ the phone's requests
    def skip_note(self, lean, kind, why):
        """Keep a * lean that was not bought, with the reason, in the day's state (auto_skipped)."""
        with self.lock:
            self.state.setdefault("auto_skipped", []).append(
                {"at": lean["at"], "lean": lean["lean"], "size": lean.get("size"), "kind": kind, "why": why,
                 "when": self.now().isoformat(timespec="seconds")})
            if kind == "refused" and "Kite" in why:                  # the broker said no: an execution problem
                self._exec_add({"d": self.state["day"], "at": lean["at"], "side": lean["lean"], "refused": why})
            self.save()

    def view(self):
        with self.lock:
            open_loss = sum(self._pnl(t) for t in self.state["trades"] if not t.get("practice"))
            practice = sum(self._pnl(t) for t in self.state["trades"] if t.get("practice"))
            return {"day": self.state["day"], "now": self.now().isoformat(timespec="seconds"), "kite": bool(self.kite),
                    "locked": self.state["locked"], "limits": self.limits, "auto": self.auto_mode, "alerts": bool(self.notify), "day_pnl": round(open_loss, 2),
                    "practice_pnl": round(practice, 2), "app_money": self._app_money(),
                    "auto_skipped": self.state.get("auto_skipped", []), "execution": self.exec_summary(),
                    "settings": {"min_size": self.auto_min_size, "strike": self.auto_strike,
                                 "trend_skip": self.auto_trend_skip, "stop": AUTO_STOP, "max_open": self.limits["max_open"]},
                    "trades": [{k: v for k, v in t.items() if k not in ("entry_id", "sl_id", "exit_id")} for t in self.state["trades"]]}

    def add(self, req):
        with self.lock:
            self._new_day()
            now, L = self.now(), self.limits
            sym = str(req.get("symbol", "")).strip().upper()
            try:
                lots = int(req.get("lots", 0))
                stop = float(req["stop"])
                limit = float(req["limit"]) if req.get("limit") not in (None, "") else None
                target = float(req["target"]) if req.get("target") not in (None, "") else None
            except (KeyError, TypeError, ValueError):
                raise ValueError("lots, stop, limit and target must be numbers; a stop is required")
            exit_by = str(req.get("exit_by") or "15:10")[:5]
            if not self.kite:
                raise ValueError("no Kite login today: log in on the Kite page first")
            if self.state["locked"]:
                raise ValueError(f"locked for today: {self.state['locked']}")
            if not (OPEN_T <= hm(now) < LAST_ENTRY_T) or now.weekday() >= 5:
                raise ValueError(f"picks are taken from {OPEN_T} to {LAST_ENTRY_T} on market days")
            self.load_contracts()
            if sym not in self.contracts:
                raise ValueError(f"{sym or 'the option'} is not a NIFTY option trading today")
            if not 1 <= lots <= L["max_lots"]:
                raise ValueError(f"lots must be 1 to {L['max_lots']} (MAX_LOTS on the server)")
            live = [t for t in self.state["trades"] if t["status"] in ("entering", "open", "exiting")]
            if len(live) >= L["max_open"]:
                raise ValueError(f"already {len(live)} open picks (MAX_OPEN {L['max_open']})")
            if not (hm(now) < exit_by <= LAST_EXIT_T):
                raise ValueError(f"the exit time must be after now and no later than {LAST_EXIT_T}")
            q = self.kite.quote([f"NFO:{sym}"]).get(f"NFO:{sym}", {})
            ltp, bid, ask = best(q)
            ref = limit or ask or ltp
            if not ref:
                raise ValueError("no price for that option right now")
            if not 0 < stop < ref:
                raise ValueError(f"the stop must be below the entry price ({ref})")
            if target is not None and target <= ref:
                raise ValueError(f"the target must be above the entry price ({ref})")
            qty = lots * self.lot_size(sym)
            if qty <= 0:
                raise ValueError("no lot size for that option")
            est = self._charges([(sym, "BUY", qty, ref), (sym, "SELL", qty, stop)], lots)
            risk = (ref - stop) * qty + est["total"]
            if risk > L["max_loss_day"] + self._pnl_today():
                raise ValueError(f"this pick could lose about Rs{risk:,.0f}, more than what is left of today's limit")
            price = up(limit) if limit else up(ask * 1.01 if ask else ltp * 1.02)
            m = self._app_money()
            cost = price * qty + est["total"]
            if m is not None and cost > m["free"]:
                raise ValueError(f"this pick needs about Rs{cost:,.0f}, more than this app's money left (Rs{m['free']:,.0f} of APP_CAPITAL)")
            t = {"id": uuid.uuid4().hex[:8], "symbol": sym, "lots": lots, "qty": qty, "limit": limit, "stop": stop,
                 "target": target, "exit_by": exit_by, "status": "entering", "made": now.isoformat(timespec="seconds"),
                 "entry_price": price, "tries": 0, "since": self.clock(), "filled": 0, "avg_in": None, "avg_out": None,
                 "ltp": ltp, "why": None, "charges_est": round(est["total"], 2)}
            self.log(t, f"buy {qty} limit {price}")
            self.state["trades"].append(t)                          # kept before it is sent: never an order we do not know of
            try:
                self._place(t, "entry_id", "BUY", qty, "LIMIT", price)
            except KiteUnsure as e:                                 # it may be at the exchange: the loop finds out
                self._kite_said(t, e)
            except KiteError as e:
                self.state["trades"].remove(t)
                self.save()
                raise ValueError(f"Kite refused the order: {e}")
            self.save()
            return t["id"]

    def exit(self, tid, why="exit from the phone"):
        with self.lock:
            t = next((x for x in self.state["trades"] if x["id"] == tid), None)
            if not t:
                raise ValueError("no such pick")
            self._exit(t, why)
            self.save()

    def stop_all(self, why="stop everything from the phone"):
        with self.lock:
            self.state["locked"] = why
            for t in self.state["trades"]:
                if t["status"] in ("entering", "open"):
                    self._exit(t, why)
            self.save()

    # ------------------------------------------------------------------ the 2-second loop
    def tick(self):
        with self.lock:
            self._new_day()
            if self.kite:
                self._practice_tick(self.now())
            live = [t for t in self.state["trades"] if t["status"] in ("entering", "open", "exiting")]
            if not live or not self.kite:
                self.save()
                return
            orders = self.kite.orders()
            quotes = self.kite.quote([f"NFO:{s}" for s in {t["symbol"] for t in live}])
            for t in live:
                ltp, bid, ask = best(quotes.get(f"NFO:{t['symbol']}", {}))
                t["ltp"], t["bid"], t["ask"] = ltp, bid, ask
                if self._waiting(t, orders):
                    continue
                try:
                    getattr(self, "_" + t["status"])(t, orders, ltp, bid, ask)
                except KiteError as e:
                    self._kite_said(t, e)
                if t["status"] == "exiting" and self.clock() - t.setdefault("leaving", self.clock()) >= SELL_STUCK and not t.get("stuck"):
                    t["stuck"] = True
                    self._alert(f"A pick has not been sold after {SELL_STUCK} seconds of trying: check Kite now.")
            if self.state["locked"] is None and self._pnl_today() <= -self.limits["max_loss_day"]:
                self.state["locked"] = f"today's loss reached Rs{self.limits['max_loss_day']:,} (MAX_LOSS_DAY)"
                for t in self.state["trades"]:
                    if t["status"] in ("entering", "open"):
                        self._exit(t, self.state["locked"])
            self.save()

    # 25 Dec 2026: an order that Kite accepted but whose answer was lost (a timeout) was unknown to this server: a buy
    # with no stop and no exit, or a second stop or sell on top of the first. Every order now carries its own tag, saved
    # with the pick before it is sent; after a lost answer the order is looked up by that tag in Kite's order list, and
    # nothing is sent again until it is found, or still not listed after UNSURE_WAIT.
    def _place(self, t, field, side, qty, order_type, price, trigger=None):
        t["sent"] = t.get("sent", 0) + 1
        t["pending"] = {"field": field, "tag": f"{TAG}{t['id']}{t['sent']}", "since": self.clock()}    # Kite: 20 characters at most
        self.save()
        try:
            t[field] = self.kite.place(t["symbol"], side, qty, order_type, price, trigger=trigger, tag=t["pending"]["tag"])
        except KiteUnsure:
            t["pending"]["since"] = self.clock()
            raise
        except KiteError:
            del t["pending"]
            raise
        del t["pending"]

    def _waiting(self, t, orders):
        """True while it is not known whether the pick's last order reached Kite (`orders`: read just now)."""
        p = t.get("pending")
        if not p:
            return False
        o = next((o for o in orders.values() if o.get("tag") == p["tag"] or p["tag"] in (o.get("tags") or [])), None)
        if o:
            t[p["field"]] = o["order_id"]
            self.log(t, "Kite has the order")
        elif self.clock() - p["since"] < UNSURE_WAIT[p["field"]]:
            return True
        else:
            self.log(t, "Kite does not have the order")
            if p["field"] == "entry_id":                            # never bought late: the lean has moved on
                t["status"], t["why"] = "not entered", "Kite did not answer and has no such order"
                if t.get("exec"):
                    _, at, side = (t["auto"].split() + ["", "", ""])[:3]
                    self._exec_add({"d": self.state["day"], "at": at, "side": side, "refused": t["why"]})
        del t["pending"]
        return t["status"] == "not entered"

    def _kite_said(self, t, e):
        """Kite's refusal in the pick's log, once however often it repeats (the loop tries again every 2 seconds)."""
        msg = f"Kite: {e}"
        if not (t.get("log") and t["log"][-1].endswith(msg)):
            self.log(t, msg)

    def _entering(self, t, orders, ltp, bid, ask):
        if t.get("drop"):                                           # being cancelled
            return self._drop_entry(t)
        o = orders.get(t["entry_id"], {})
        st = o.get("status")
        if st == "COMPLETE" or (st in ("REJECTED", "CANCELLED") and int(o.get("filled_quantity") or 0)):
            self._filled(t, o)                                      # part filled, rest cancelled: keep what we have
            return self._open(t, orders, ltp, bid, ask)
        if st in ("REJECTED", "CANCELLED"):
            t["status"], t["why"] = "not entered", o.get("status_message") or st.lower()
            if t.get("auto"):                                       # 25 Nov 2026: Kite refused three * picks for margin
                _, at, side = (t["auto"].split() + ["", "", ""])[:3]
                self.skip_note({"at": at, "lean": side, "size": (t.get("lean_info") or {}).get("size")}, "refused",
                               f"Kite rejected the order: {t['why']}")
            return self.log(t, f"entry {st.lower()}: {t['why']}")
        if hm(self.now()) >= t["exit_by"]:
            return self._exit(t, "exit time reached before the entry filled")
        if t["limit"] is None and self.clock() - t["since"] >= ENTRY_WAIT:
            if t["tries"] >= ENTRY_TRIES:
                t["drop"] = {"why": "not filled after re-pricing; cancelled", "sell": False}
                return self._drop_entry(t)
            t["tries"] += 1
            t["entry_price"], t["since"] = up((ask or ltp) * 1.01), self.clock()
            self.kite.modify(t["entry_id"], t["entry_price"])
            self.log(t, f"re-priced the buy to {t['entry_price']}")

    def _filled(self, t, o):
        """Bought: the pick is "open" from here, stop order or not, so the daily loss limit counts it and the exit time
        applies (25 Dec 2026: it stayed "entering" until Kite took the stop, and a refused stop left it with neither)."""
        t["filled"], t["avg_in"] = int(o["filled_quantity"]), float(o["average_price"])
        t["status"], t["since"] = "open", self.clock()
        self.log(t, f"bought {t['filled']} at {t['avg_in']}")
        self._exec_in(t)

    def _protect(self, t):
        """The stop order at the exchange. Refused SL_TRIES times: sell, a pick is never held without a stop."""
        trig = down(t["stop"])
        price = down(trig - max(1.0, trig * 0.05))
        t["sl_tries"] = t.get("sl_tries", 0) + 1
        try:
            self._place(t, "sl_id", "SELL", t["filled"], "SL", price, trigger=trig)
        except KiteUnsure:
            raise                                                   # it may be there: _waiting finds out first
        except KiteError as e:
            self.log(t, f"Kite refused the stop order: {e}")
            if t["sl_tries"] >= SL_TRIES:
                self._alert("Kite refused a pick's stop order: the server is selling the pick now.")
                self._exit(t, "Kite refused the stop order; sold")
            return
        self.log(t, f"stop-loss at the exchange: trigger {trig}, limit {price}")

    def _open(self, t, orders, ltp, bid, ask):
        if not t.get("sl_id") and ltp is not None and ltp <= t["stop"]:   # already under it: Kite would refuse the stop
            return self._exit(t, "stop reached; sold by the server")
        o = orders.get(t.get("sl_id"), {})
        st = o.get("status")
        if st == "COMPLETE":
            return self._closed(t, float(o["average_price"]), "stopped out")
        if st in ("REJECTED", "CANCELLED"):                          # no stop at the exchange any more: get out
            self.log(t, f"the stop order was {st.lower()}: {o.get('status_message') or ''}")
            t["sl_id"] = None
            return self._exit(t, "stop order rejected; sold")
        if st == "OPEN":                                             # triggered, limit not reached
            if self.clock() - t.setdefault("sl_seen", self.clock()) >= SL_WAIT and bid:
                self.kite.modify(t["sl_id"], down(bid * 0.99))
                t["sl_seen"] = self.clock()
                self.log(t, f"the stop triggered; re-priced to {down(bid * 0.99)}")
            return
        if t["target"] is not None and ltp is not None and ltp >= t["target"]:
            return self._exit(t, "target reached")
        if hm(self.now()) >= t["exit_by"]:
            return self._exit(t, "exit time")
        if not t.get("sl_id"):
            self._protect(t)

    def _exiting(self, t, orders, ltp, bid, ask):
        if not t.get("exit_id"):                                    # the stop is not cancelled yet, or Kite refused the sell
            return self._leave(t)
        o = orders.get(t.get("exit_id"), {})
        st = o.get("status")
        if st == "COMPLETE":
            return self._closed(t, float(o["average_price"]), t["why"])
        if st in DEAD:
            self.log(t, f"the sell was {st.lower()}: {o.get('status_message') or ''}; trying again")
            t["exit_id"] = None
            return self._sell(t, ltp, bid)
        if self.clock() - t["since"] >= EXIT_WAIT and (bid or ltp):
            p = down((bid or ltp) * 0.98)
            self.kite.modify(t["exit_id"], p)
            t["since"] = self.clock()
            self.log(t, f"re-priced the sell to {p}")

    def _exit(self, t, why):
        """Get out of a pick. Never raises on Kite's refusal: the loop carries on from where it stopped, and the other
        picks ("Stop everything", the daily loss limit) still get their turn."""
        if t["status"] == "entering":
            t["drop"] = {"why": why, "sell": True}
            step = self._drop_entry
        elif t["status"] == "open":
            t["why"], t["status"], t["exit_id"], t["leaving"] = why, "exiting", None, self.clock()
            self.log(t, f"selling: {why}")
            step = self._leave
        else:
            return
        try:
            step(t)
        except KiteError as e:
            self._kite_said(t, e)

    def _drop_entry(self, t):
        """Cancel the buy, and let go of it only when Kite shows it cancelled (25 Dec 2026: a buy whose cancel failed was
        called "not entered" and could still fill, an option nobody was watching). What it bought before that is sold
        (drop "sell") or kept as a normal pick (the re-pricing ran out just as it filled)."""
        if t.get("pending"):
            return
        said = None
        try:
            self.kite.cancel(t["entry_id"])
        except KiteError as e:                                      # it may have just filled
            said = e
        o = self.kite.orders().get(t["entry_id"], {})
        if o.get("status") not in DEAD + ("COMPLETE",):
            return self._kite_said(t, said or "the buy is not cancelled yet")
        drop = t.pop("drop")
        if int(o.get("filled_quantity") or 0):
            self._filled(t, o)
            return self._exit(t, drop["why"]) if drop["sell"] else self._protect(t)
        t["status"], t["why"] = "not entered", drop["why"]
        self.log(t, f"entry cancelled: {drop['why']}")
        if t.get("exec") and not drop["sell"]:
            _, at, side = (t["auto"].split() + ["", "", ""])[:3]
            self._exec_add({"d": self.state["day"], "at": at, "side": side, "refused": t["why"]})

    def _leave(self, t):
        """Sell, but only once Kite shows the stop order gone (25 Dec 2026: when its cancel failed the server sold with
        the stop still live, two sells for one option)."""
        if t.get("pending"):
            return
        if t.get("sl_id"):
            said = None
            try:
                self.kite.cancel(t["sl_id"])
            except KiteError as e:                                  # it may have just filled
                said = e
            o = self.kite.orders().get(t["sl_id"], {})
            if o.get("status") == "COMPLETE":
                return self._closed(t, float(o["average_price"]), "stopped out")
            if o.get("status") not in DEAD:
                return self._kite_said(t, said or "the stop is not cancelled yet")
            t["sl_id"] = None
        q = self.kite.quote([f"NFO:{t['symbol']}"]).get(f"NFO:{t['symbol']}", {})
        ltp, bid, ask = best(q)
        if t.get("exec") is not None:
            t["exec"]["mid_out"] = round((bid + ask) / 2, 2) if bid and ask else (ltp or t["avg_in"])
        self._sell(t, ltp, bid)

    def _sell(self, t, ltp, bid):
        if hm(self.now()) >= SQUARE_OFF_T:
            return self._kite_said(t, "after 15:20 Zerodha squares it off")
        p = down((bid or ltp or t["avg_in"]) * 0.98)
        self._place(t, "exit_id", "SELL", t["filled"], "LIMIT", p)
        t["since"] = self.clock()

    def _closed(self, t, avg_out, why):
        t["status"], t["avg_out"], t["why"] = "closed", avg_out, why
        t["out_at"] = self.now().isoformat(timespec="seconds")       # 18 Nov 2026: the Next 10 chart marks the sale
        t["pnl"] = round((avg_out - t["avg_in"]) * t["filled"], 2)
        c = self._charges([(t["symbol"], "BUY", t["filled"], t["avg_in"]), (t["symbol"], "SELL", t["filled"], avg_out)], t["lots"])
        t["charges"], t["net"] = round(c["total"], 2), round(t["pnl"] - c["total"], 2)
        if not t.get("practice"):                                     # this app's running total (APP_CAPITAL)
            a = self._app()
            a["realized"] = round(a["realized"] + t["net"], 2)
            day = a.setdefault("days", {}).setdefault(self.state["day"], {"net": 0.0, "picks": 0})
            day["net"], day["picks"] = round(day["net"] + t["net"], 2), day["picks"] + 1
        self.log(t, f"sold {t['filled']} at {avg_out}: {why}; charges Rs{c['total']:.2f}")
        if t.get("exec") is not None and not t.get("practice"):
            self._exec_out(t, avg_out, why)

    # ------------------------------------------------------------------ how each automatic pick was carried out
    def _since_candle(self, at):
        """Seconds from the start of the lean's 10-minute candle to now (the lean is made 15 s after it starts)."""
        try:
            hh, mm = (int(x) for x in at.split(":"))
        except (AttributeError, ValueError):
            return None
        now = self.now()
        return max(0, round((now - now.replace(hour=hh, minute=mm, second=0, microsecond=0)).total_seconds()))

    def _exec_in(self, t):
        x = t.get("exec")
        if x is None:
            return
        x["fill_s"] = round(self.clock() - x["sent"])
        x["slip_in"] = round((t["avg_in"] - x["mid_in"]) * t["filled"], 2)     # Rs paid over the middle of bid and ask
        x["tries"] = t.get("tries", 0)

    def _exec_out(self, t, avg_out, why):
        x = t["exec"]
        ref = down(t["stop"]) if why == "stopped out" else x.get("mid_out", avg_out)  # the stop's trigger, or the middle price
        slip_out = round((ref - avg_out) * t["filled"], 2)
        _, at, side = (t["auto"].split() + ["", "", ""])[:3]
        rec = {"d": self.state["day"], "at": at, "side": side, "delay_s": x.get("delay_s"), "fill_s": x.get("fill_s"),
               "tries": x.get("tries", 0), "slip_in": x.get("slip_in", 0.0), "slip_out": slip_out,
               "slip_rs": round(x.get("slip_in", 0.0) + slip_out, 2), "exit": why, "net": t.get("net")}
        self._exec_add(rec)
        bad = [f"{rec['delay_s']} s from the lean to the order" if (rec["delay_s"] or 0) > EXEC_ALERT["delay_s"] else "",
               f"{rec['fill_s']} s to fill" if (rec["fill_s"] or 0) > EXEC_ALERT["fill_s"] else "",
               f"Rs{rec['slip_rs']:,.0f} lost to the spread" if rec["slip_rs"] > EXEC_ALERT["slip_rs"] else ""]
        bad = [b for b in bad if b]
        if bad:
            self._alert(f"\u2605 {at} {side}: " + "; ".join(bad))

    def _exec_add(self, rec):
        log = self.state.setdefault("exec_log", [])
        log.append(rec)
        del log[:-EXEC_KEEP]
        if rec.get("refused"):
            self._alert(f"\u2605 {rec['at']} {rec['side']} not bought: {rec['refused']}")

    def _alert(self, text):
        print(f"execution: {text}", flush=True)
        if self.notify:                       # in the background: the 2-second loop (stops, exits) never waits on it
            threading.Thread(target=self._send, args=(text,), daemon=True).start()

    def _send(self, text):
        try:
            self.notify(text)
        except Exception as e:                                          # an alert never stops trading
            print(f"alert: {type(e).__name__}", flush=True)

    def exec_summary(self, days=20):
        """The last `days` trading days of automatic picks: how fast and how close to the middle price they traded."""
        log = self.state.get("exec_log", [])
        ds = sorted({r["d"] for r in log})[-days:]
        rows = [r for r in log if r["d"] in ds]
        done = [r for r in rows if "slip_rs" in r]
        def avg(k):
            v = [r[k] for r in done if r.get(k) is not None]
            return round(sum(v) / len(v), 1) if v else None
        return {"days": len(ds), "picks": len(done), "refused": len(rows) - len(done), "delay_s": avg("delay_s"),
                "fill_s": avg("fill_s"), "slip_rs": avg("slip_rs"), "slip_total": round(sum(r["slip_rs"] for r in done), 2),
                "alert_at": EXEC_ALERT, "last": rows[-10:]}

    def _pnl(self, t):
        """Rupees after charges (the daily loss limit counts them): closed at the sale price less Kite's charges, open at
        the last price less the charges estimated when it was placed."""
        if t.get("pnl") is not None:
            return t["pnl"] - t.get("charges", t.get("charges_est", 0))
        if t["status"] in ("open", "exiting", "practice") and t.get("avg_in") and t.get("ltp"):
            return (t["ltp"] - t["avg_in"]) * t["filled"] - t.get("charges_est", 0)
        return 0

    def _pnl_today(self):
        return sum(self._pnl(t) for t in self.state["trades"] if t["made"][:10] == self.state["day"] and not t.get("practice"))

    # ------------------------------------------------------------------ the option list for the phone
    def chain(self, expiry=None, width=8):
        with self.lock:
            if not self.kite:
                raise ValueError("no Kite login today")
            self.load_contracts()
            exps = sorted({r["expiry"] for r in self.contracts.values()})[:3]
            exp = expiry if expiry in exps else (exps[0] if exps else None)
            spot = self.kite.quote(["NSE:NIFTY 50"]).get("NSE:NIFTY 50", {}).get("last_price")
            rows = [r for r in self.contracts.values() if r["expiry"] == exp]
            strikes = sorted({float(r["strike"]) for r in rows}, key=lambda k: abs(k - (spot or 0)))[:2 * width + 1]
            pick = sorted((r for r in rows if float(r["strike"]) in strikes), key=lambda r: (float(r["strike"]), r["instrument_type"]))
            q = self.kite.quote([f"NFO:{r['tradingsymbol']}" for r in pick]) if pick else {}
            return {"expiries": exps, "expiry": exp, "spot": spot, "lot": int(pick[0]["lot_size"]) if pick else None,
                    "options": [{"symbol": r["tradingsymbol"], "strike": float(r["strike"]), "type": r["instrument_type"],
                                 "ltp": q.get(f"NFO:{r['tradingsymbol']}", {}).get("last_price")} for r in pick]}


def lean_info(lean):
    """What an automatic pick was bought on (19 Nov 2026: a pick came on a day whose published * leans were all under
    25 points, and nothing showed which lean it was): the expected and usual move and where the lean was made."""
    return {k: lean.get(k) for k in ("size", "typical", "from") if lean.get(k) is not None}


def lean_text(lean):
    i = lean_info(lean)
    return (f"expected {i['size']} pts" if "size" in i else "no size") + (f", usual {i['typical']}" if "typical" in i else "") \
        + f", made {'on this server' if i.get('from') == 'server' else 'on GitHub/the VPS run'}"


def auto_leans(doc, now, done):
    """The * leans to act on now: today's, confident, made at most AUTO_MAX_AGE seconds ago (the page records the minute
    it was made, so up to a minute more), and not tried before (done: the ids already tried today)."""
    today = now.date().isoformat()
    if not doc or doc.get("date") != today:
        return []
    out = []
    for l in doc.get("leans") or []:
        lid = f"{today} {l.get('at')}"
        if not l.get("confident") or lid in done or l.get("lean") not in ("up", "down"):
            continue
        try:
            made = datetime.strptime(f"{today} {l.get('made') or l['at']}", "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo)
        except (KeyError, ValueError):
            continue
        if 0 <= (now - made).total_seconds() <= AUTO_MAX_AGE + 60:
            out.append({"from": "github", **l, "id": lid})            # 19 Nov 2026: which lean made the pick
    return out


def late_leans(doc, now, done, since):
    """25 Nov 2026 (four * leans were neither bought nor listed as refused): today's * leans that reached the server
    only after AUTO_MAX_AGE, though they were still fresh at some moment after it started (since), and not tried."""
    today = now.date().isoformat()
    if not doc or doc.get("date") != today or since is None:
        return []
    out = []
    for l in doc.get("leans") or []:
        lid = f"{today} {l.get('at')}"
        if not l.get("confident") or lid in done or l.get("lean") not in ("up", "down"):
            continue
        try:
            made = datetime.strptime(f"{today} {l.get('made') or l['at']}", "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo)
        except (KeyError, ValueError):
            continue
        age, fresh_until = (now - made).total_seconds(), made + timedelta(seconds=AUTO_MAX_AGE + 60)
        if age > AUTO_MAX_AGE + 60 and fresh_until >= since:
            out.append({**l, "id": lid, "late_min": int(age // 60)})
    return out


TREND_ER, TREND_K = 0.4, 2                      # study startrend's rule (star_trend_study.against)


def against_trend(lean):
    """True when a * lean bets against a clearly trending day (needs the lean's er, since_open and k)."""
    try:
        er, so, k = float(lean["er"]), float(lean["since_open"]), int(lean["k"])
    except (KeyError, TypeError, ValueError):
        return False
    side = 1 if lean.get("lean") == "up" else -1
    return k >= TREND_K and er >= TREND_ER and so != 0 and (1 if so > 0 else -1) != side


class Auto:
    """AUTO_STAR=1 (11 Nov 2026, asked by the owner: "make it place orders automatically"): each new * lean becomes a
    pick by itself. The at-the-money option of the next expiry after today on the lean's side (CALL up, PUT down),
    1 lot, stop 10% under the price, out after 30 minutes. Every pick goes through Engine.add like a phone pick (the
    limits, the Kite login, the hours), and each lean is tried once only, even if the order is refused. The * leans
    lost Rs53-72 a lot a trade in the 2017-2026 tests (star_hold_study.py)."""

    def __init__(self, engine, fetch=None, clock=time.time, local=None):
        self.engine, self.clock, self.etag, self.checked = engine, clock, None, 0.0
        self.fetch = fetch or self._fetch
        self.local = local                                   # LocalLeans: the lean made here, seconds after each candle
        self.started = None                                  # first tick: leans older than this are not "late"

    def _fetch(self):
        """next-nifty.json from the site-data branch through GitHub's API (no CDN delay); None when unchanged
        (a 304 answer to If-None-Match does not count against GitHub's rate limit)."""
        h = {"Accept": "application/vnd.github.raw+json", "User-Agent": "nifty-orders"}
        if self.etag:
            h["If-None-Match"] = self.etag
        try:
            with urllib.request.urlopen(urllib.request.Request(LEANS_URL, headers=h), timeout=10) as f:
                self.etag = f.headers.get("ETag")
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return None
            if e.code in (403, 429):                                   # rate limited: wait for GitHub's reset time
                try:
                    reset = float(e.headers.get("X-RateLimit-Reset") or 0)
                except (TypeError, ValueError):
                    reset = 0
                self.checked = max(self.checked, min(reset, self.clock() + 3600) - AUTO_EVERY)
                print(f"auto: GitHub rate limit; next check in {max(0, int(self.checked + AUTO_EVERY - self.clock()))} s", flush=True)
                return None
            raise

    def tick(self):
        if self.started is None:
            self.started = self.engine.now()
        docs = []
        if self.local:
            try:
                d = self.local.check()
                if d:
                    docs.append(d)
            except Exception as err:                          # the GitHub path below still runs
                print(f"auto: local lean failed: {type(err).__name__}: {err}", flush=True)
        if self.clock() - self.checked >= AUTO_EVERY:
            self.checked = self.clock()
            d = self.fetch()
            if d is not None:
                docs.append(d)
        for doc in docs:
            self._act(doc)

    def _act(self, doc):
        e = self.engine
        with e.lock:
            e._new_day()
            done = e.state.setdefault("auto_done", [])
            todo = auto_leans(doc, e.now(), set(done))
            late = late_leans(doc, e.now(), set(done), self.started)
            for l in todo + late:
                done.append(l["id"])                         # before trying: never twice, even after a refusal
            e.save()
        for l in late:
            print(f"auto: star {l['at']} {l['lean']} not bought: reached the server {l['late_min']} min after it was made", flush=True)
            self._skipped(l, "late", f"the lean reached the server {l['late_min']} minutes after it was made "
                                     f"(picks are bought only in the first {(AUTO_MAX_AGE + 60) // 60} minutes)")
        # AUTO_MIN_SIZE (17 Nov 2026, the owner's choice after study starsize: 25+ points was +Rs28 a trade over nine
        # years but up in only 3 of 7 years, so it did not pass): a * lean is bought only when its expected 10-minute
        # move is at least that many NIFTY points; without a size it is skipped
        if e.auto_min_size:
            keep = []
            for l in todo:
                if float(l.get("size") or 0) >= e.auto_min_size:
                    keep.append(l)
                else:
                    print(f"auto: star {l['at']} {l['lean']} skipped: expected move {l.get('size', '?')} pts, under AUTO_MIN_SIZE {e.auto_min_size:g}", flush=True)
                    self._skipped(l, "small", f"expected move {l.get('size', '?')} pts, under {e.auto_min_size:g}")
            todo = keep
        # AUTO_TREND_SKIP (1 Dec 2026, the owner's choice): skip a * lean that bets against a clearly trending day (30+
        # minutes in, NIFTY's move since the open at least 40% of the distance travelled, the lean on the other side).
        # Study startrend: on Kite's real candles (4 Nov-1 Dec) the 20 such leans lost Rs19,758; over nine years the rule
        # is better on average but in only 3 of 7 years, so it did NOT pass. Off unless set; a lean without the trend
        # fields is never skipped.
        if e.auto_trend_skip:
            keep = []
            for l in todo:
                if against_trend(l):
                    print(f"auto: star {l['at']} {l['lean']} skipped: against the day's trend ({l.get('since_open')}% since the open)", flush=True)
                    self._skipped(l, "trend", f"against the day's trend (NIFTY {l.get('since_open'):+}% since the open)")
                else:
                    keep.append(l)
            todo = keep
        for l in todo:
            try:
                tid = e.auto_pick(l)
                print(f"auto: star {l['at']} {l['lean']}: {'practice ' if e.auto_mode == 'practice' else ''}pick {tid} ({lean_text(l)})", flush=True)
            except (ValueError, KiteError) as err:
                print(f"auto: star {l['at']} {l['lean']} not placed: {err}", flush=True)
                self._skipped(l, "refused", str(err))

    def _skipped(self, lean, kind, why):
        """23 Nov 2026 (owner: the Money page showed 0 picks on a day of ten * leans, each refused for costing more than
        this app's money): every * lean not bought is kept with the day's state, so the Orders and Money pages can say
        why. kind "small": under AUTO_MIN_SIZE (by design); "trend": against the day's trend (AUTO_TREND_SKIP); "refused": the order or a limit said no (since 25 Nov 2026
        also an order Kite took and then rejected, e.g. for the shared account's margin); "late" (25 Nov 2026): the
        lean reached the server too late to buy."""
        self.engine.skip_note(lean, kind, why)


MODEL_URL = "https://raw.githubusercontent.com/ramanauday1561/commodities-trading/site-data/"
MODEL_FILES = ("nextcandle-model.txt", "nextcandle-size.txt", "nextcandle-meta.json")
LEAN_TOKENS = {"^NSEI": 256265, "^NSEBANK": 260105, "^INDIAVIX": 264969}
LOCAL_FROM, LOCAL_UNTIL = 15, 120                # seconds after a 10-minute boundary: Kite's 5-minute bar has closed
LOCAL_TRIES, LOCAL_WAIT = 3, 10                  # tries at one lean; seconds between them (26 Dec 2026)


class LocalLeans:
    """The Next 10 lean made on this server (11 Nov 2026): GitHub's runs start up to minutes late and its API limits
    polling, so the lean is also computed here, 15 seconds after each 10-minute candle, from Kite's 5-minute candles
    (NIFTY, Bank NIFTY, India VIX) with the same code (nextcandle.lean) and the same model, downloaded from site-data
    once each morning. Replayed on 11 Nov 2026: 33 of 33 published leans matched (side, star and points), and it
    also made the 09:35 lean that the late GitHub run missed. The model is retrained each evening on that day, so a
    model trained on today is never used (it would know the day's own candles)."""

    def __init__(self, engine, model_dir, download=None, lean=None):
        self.engine, self.dir, self.done, self.model_day = engine, model_dir, set(), None
        self.tries = {}                         # {(day, boundary): (how many, when to try again)}
        self.download = download or (lambda name: urllib.request.urlopen(MODEL_URL + name, timeout=20).read())
        self.lean = lean

    @staticmethod
    def boundary(now):
        """'HH:MM' of the 10-minute boundary just passed (09:25 ... 15:15) when now is 15-120 s after it, else None.
        (nextcandle.last_full decides whether the 15:15 candle gets a lean: not during the 15:15 closing auction of
        3 Aug - 4 Dec 2026; the auction moved to 15:30 on 7 Dec 2026.)"""
        m = (now.hour * 60 + now.minute - (9 * 60 + 15)) * 60 + now.second
        n, into = divmod(m, 600)
        if n < 1 or not LOCAL_FROM <= into < LOCAL_UNTIL:
            return None
        b = 9 * 60 + 15 + 10 * n
        hm_ = f"{b // 60:02d}:{b % 60:02d}"
        return hm_ if hm_ <= "15:15" else None

    def _model(self, today):
        if self.model_day == today:
            return True
        os.makedirs(self.dir, exist_ok=True)
        for name in MODEL_FILES:
            tmp = os.path.join(self.dir, name + ".tmp")
            with open(tmp, "wb") as f:
                f.write(self.download(name))
            os.replace(tmp, os.path.join(self.dir, name))
        with open(os.path.join(self.dir, "nextcandle-meta.json")) as f:
            trained = json.load(f).get("trained_until", "")
        if trained >= today:
            print(f"local lean: the model is trained on {trained}, not before today; skipped", flush=True)
            return False
        self.model_day = today
        return True

    def _get(self, now):
        import pandas as pd
        k = self.engine.kite

        def get(sym):
            rows = k.history5(LEAN_TOKENS[sym], (now - timedelta(days=9)).replace(tzinfo=None), now.replace(tzinfo=None))
            if not rows:
                return {}
            df = pd.DataFrame([r[1:5] for r in rows], columns=["Open", "High", "Low", "Close"],
                              index=pd.DatetimeIndex([pd.Timestamp(r[0]).tz_convert("Asia/Kolkata").tz_localize(None) for r in rows]))
            df = df[df.index <= pd.Timestamp(now.replace(tzinfo=None)) - pd.Timedelta(minutes=5)]    # finished bars only
            return {d: g for d, g in df.groupby(df.index.date)}
        return get

    def check(self):
        e = self.engine
        now = e.now()
        b = self.boundary(now)
        today = now.date().isoformat()
        if not b or (today, b) in self.done or not e.kite or now.weekday() >= 5:
            return None
        # 26 Dec 2026: one network error used to lose this candle's lean here. Now a failed try, or a candle Kite does
        # not list yet, is tried again (LOCAL_TRIES in all, so the loop that watches open picks is not held up for long)
        n, again = self.tries.get((today, b), (0, 0))
        if e.clock() < again:
            return None
        self.tries = {(today, b): (n + 1, e.clock() + LOCAL_WAIT)}
        if n + 1 >= LOCAL_TRIES:
            self.done.add((today, b))
        if not self._model(today):
            self.done.add((today, b))
            return None
        if self.lean is None:
            import nextcandle
            self.lean = nextcandle.lean
        out = self.lean(self.dir, now, get=self._get(now))
        if not out:
            return None
        self.done.add((today, b))
        print(f"local lean {out['at']} {out['lean']}{' (star)' if out.get('confident') else ''}, expected {out.get('size', '?')} pts", flush=True)
        return {"date": today, "leans": [{**{x: out[x] for x in ("at", "lean", "confident", "size", "typical", "er", "since_open", "k")
                                             if x in out},
                                          "made": now.strftime("%H:%M"), "from": "server"}]}


def kite_login(request_token, store, key, secret, push=None):
    """The morning Kite login on this box (11 Nov 2026): the Kite page sends the one-time request_token here instead
    of to GitHub's "Kite login" job. Traded for the day's access token (kite.login: saved encrypted with the API
    secret, which only this box and GitHub hold), then copied to the kite-session branch so GitHub's jobs keep working
    as the fallback (needs GH_TOKEN in /etc/nifty-market.env). Returns {"until", "pushed"}."""
    if not (isinstance(request_token, str) and 8 <= len(request_token) <= 64 and request_token.isalnum()):
        raise ValueError("that is not a Kite request token")
    try:
        kite.login(request_token, store, key, secret)
    except Exception as e:                                  # Kite's answer, never the token
        raise ValueError(f"Kite did not accept the login ({type(e).__name__}); try again from the Kite page") from None
    with open(os.path.join(store, kite.SESSION)) as f:
        until = json.load(f)["until"]
    pushed = False
    if push is None and os.environ.get("GH_TOKEN"):
        app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        push = lambda: subprocess.run(["bash", os.path.join(app, "scripts", "store.sh"), "push", "kite-session", store, "--squash"],
                                      capture_output=True, timeout=60, env={**os.environ, "GITHUB_REPOSITORY": REPO}).returncode == 0
    if push:
        try:
            pushed = bool(push())
        except Exception:
            pushed = False
    print(f"kite login: done here, until {until}; copied to GitHub: {'yes' if pushed else 'no'}", flush=True)
    return {"until": until, "pushed": pushed}


class Session:
    """The day's access token from the morning Kite login (the kite-session branch), checked every minute until found."""

    def __init__(self, engine, key, secret, store, fetch=None):
        self.engine, self.key, self.secret, self.store = engine, key, secret, store
        self.fetch = fetch or (lambda: urllib.request.urlopen(SESSION_URL, timeout=15).read())
        self.checked = 0
        self.last_check, self.warned, self.bad = 0.0, {}, False

    def refresh(self):
        tok = kite.load(self.store, self.secret, self.engine.now())
        if not tok and time.time() - self.checked >= 60:
            self.checked = time.time()
            try:
                os.makedirs(self.store, exist_ok=True)
                with open(os.path.join(self.store, kite.SESSION), "wb") as f:
                    f.write(self.fetch())
                tok = kite.load(self.store, self.secret, self.engine.now())
            except Exception as e:
                print(f"kite session: {type(e).__name__}", flush=True)
        with self.engine.lock:
            if tok and (not self.engine.kite or self.engine.kite.token != tok):
                self.engine.kite = Kite(self.key, tok)
                print("kite session: today's login found", flush=True)
            elif not tok:
                self.engine.kite = None

    # 30 Dec 2026: a second login that day went through GitHub's job (the Kite page's fallback), and this box looks at
    # the kite-session branch only when it has no login of its own: with its own one refused, it would have kept that
    # one, and bought nothing, until the next morning. Called from check(), never from the loop that watches the stops.
    def newer_login(self):
        """Save the branch's login over this box's when it was made later; refresh() then takes it. True when it did."""
        path = os.path.join(self.store, kite.SESSION)
        try:
            raw = self.fetch()
            with tempfile.TemporaryDirectory() as d:                 # only one that opens and is still in date
                with open(os.path.join(d, kite.SESSION), "wb") as f:
                    f.write(raw)
                if not kite.load(d, self.secret, self.engine.now()):
                    return False
            with open(path) as f:
                if json.loads(raw)["at"] <= json.load(f)["at"]:
                    return False
            with open(path + ".tmp", "wb") as f:
                f.write(raw)
            os.replace(path + ".tmp", path)
        except Exception as e:
            print(f"kite session: {type(e).__name__}", flush=True)
            return False
        print("kite session: a newer login was made through GitHub; using it", flush=True)
        return True

    # 23 Dec 2026: Kite refused the 06:15 login all day ("Incorrect api_key or access_token") and nothing told the
    # owner; the server could not have bought a pick. Now, on trading days from 08:45 to 15:15, every 5 minutes: is
    # there a login, and does Kite still accept it? One phone alert a day for each problem, and one when it works again.
    def check(self, t=None):
        e = self.engine
        now = e.now()
        if not ("08:45" <= hm(now) < LAST_EXIT_T) or not trading_day(now.date()):
            return
        t = time.time() if t is None else t
        if t - self.last_check < (60 if self.bad else LOGIN_CHECK_EVERY):          # refused: look every minute
            return
        self.last_check, day = t, now.date().isoformat()
        k = e.kite
        if not k:
            if hm(now) >= "09:05" and self.warned.get("none") != day:
                self.warned["none"] = day
                e._alert("No Kite login yet today: log in on the Kite page, or no \u2605 pick can be bought.")
            return
        try:
            k.quote(["NSE:NIFTY 50"])
        except KiteError as err:
            if "TokenException" in str(err) or "403" in str(err):
                self.bad = True
                if self.warned.get("bad") != day:
                    self.warned["bad"] = day
                    e._alert("Kite refused today's login (it no longer works): log in again on the Kite page. "
                             "No \u2605 pick can be bought until then.")
                self.newer_login()
            return
        except Exception:                                              # the network, not the login
            return
        if self.bad:
            self.bad = False
            e._alert("Kite login works again.")


class Guard:
    """The passcode check, in constant time. Until 26 Dec 2026 ten wrong ones in an hour refused the right one too, so
    anyone could lock the owner out of "Stop everything" (and one typo did it in 30 seconds: the page asks every 3)."""

    def __init__(self, passcode):
        self.passcode = passcode.encode()

    def ok(self, given):
        return bool(given) and hmac.compare_digest(given.encode(), self.passcode)


def handler(engine, guard, origin, history_path=None, login=None):
    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):                          # no request lines (they would show what was asked)
            pass

        def _send(self, code, body):
            b = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_OPTIONS(self):
            self._send(204, {})

        def _auth(self):
            h = self.headers.get("Authorization", "")
            if guard.ok(h[7:] if h.startswith("Bearer ") else ""):
                return True
            self._send(401, {"error": "wrong passcode"})
            return False

        def do_GET(self):
            if not self._auth():
                return
            u = urllib.parse.urlparse(self.path)
            try:
                if u.path == "/api/state":
                    return self._send(200, engine.view())
                q = urllib.parse.parse_qs(u.query)
                if u.path == "/api/estimate":
                    return self._send(200, engine.estimate(q.get("symbol", [""])[0], q.get("lots", ["1"])[0]))
                if u.path == "/api/money":
                    return self._send(200, engine.money(history_path))
                if u.path == "/api/chain":
                    return self._send(200, engine.chain(urllib.parse.parse_qs(u.query).get("expiry", [None])[0]))
            except (ValueError, KiteError) as e:
                return self._send(400, {"error": str(e)})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._auth():
                return
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 10000)
                req = json.loads(self.rfile.read(n) or b"{}")
                p = self.path.rstrip("/")
                if p == "/api/picks":
                    return self._send(200, {"id": engine.add(req)})
                if p.startswith("/api/picks/") and p.endswith("/exit"):
                    engine.exit(p.split("/")[3])
                    return self._send(200, {"ok": True})
                if p == "/api/kite-login" and login:
                    return self._send(200, login(req.get("request_token")))
                if p == "/api/stop":
                    engine.stop_all()
                    return self._send(200, {"ok": True})
            except (ValueError, KiteError) as e:
                return self._send(400, {"error": str(e)})
            self._send(404, {"error": "not found"})
    return H


def limits_from_env():
    return {"max_lots": int(os.environ.get("MAX_LOTS", "1")), "max_open": int(os.environ.get("MAX_OPEN", "2")),
            "max_loss_day": int(os.environ.get("MAX_LOSS_DAY", "3000")),
            "capital": float(os.environ.get("APP_CAPITAL", "0") or 0)}


def main():
    key, secret, code = (os.environ.get(k, "").strip() for k in ("KITE_API_KEY", "KITE_API_SECRET", "ORDERS_PASSCODE"))
    if not (key and secret and len(code) >= 24):
        sys.exit("KITE_API_KEY, KITE_API_SECRET and ORDERS_PASSCODE (24+ characters) must be set (/etc/nifty-orders.env)")
    data = os.environ.get("ORDERS_DATA", "/var/lib/nifty-orders")
    os.makedirs(data, exist_ok=True)
    engine = Engine(os.path.join(data, "state.json"), limits_from_env())
    sess = Session(engine, key, secret, os.path.join(data, "kite"))
    mode = os.environ.get("AUTO_STAR", "0").strip().lower()
    engine.auto_mode = "on" if mode == "1" else "practice" if mode in ("practice", "paper") else ""
    strike = os.environ.get("AUTO_STRIKE", "0").strip().lower().replace("otm", "") or "0"
    engine.auto_strike = int(strike) if strike in ("0", "1", "2") else 0
    try:
        engine.auto_min_size = max(0.0, float(os.environ.get("AUTO_MIN_SIZE", "0") or 0))
    except ValueError:
        engine.auto_min_size = 0.0
    engine.auto_trend_skip = os.environ.get("AUTO_TREND_SKIP", "0").strip() == "1"
    topic = os.environ.get("NTFY_TOPIC", "").strip()                   # /etc/nifty-market.env; never printed
    if topic:
        engine.notify = lambda text: urllib.request.urlopen(urllib.request.Request(
            f"https://ntfy.sh/{topic}", data=text.encode(), headers={"Title": "Order server", "Tags": "warning"}), timeout=10).read()
    auto = None
    if engine.auto_mode:
        local = None
        if os.environ.get("AUTO_LOCAL", "1").strip() != "0":
            try:
                import lightgbm, numpy, pandas  # noqa: F401  (setup.sh installs them; without them only GitHub's leans)
                local = LocalLeans(engine, os.path.join(data, "model"))
            except ImportError as err:
                print(f"local leans off: {err}", flush=True)
        auto = Auto(engine, local=local)
    srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("ORDERS_PORT", "8787"))),
                              handler(engine, Guard(code), os.environ.get("ALLOW_ORIGIN", "https://ramanauday1561.github.io"),
                                      os.path.join(data, "money.json"),
                                      login=lambda rt: kite_login(rt, os.path.join(data, "kite"), key, secret)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def login_watch():                                              # its own thread: a slow Kite never holds up a stop
        while True:
            try:
                sess.check()
            except Exception as e:
                print(f"login check: {type(e).__name__}", flush=True)
            time.sleep(20)
    threading.Thread(target=login_watch, daemon=True).start()
    print(f"orders server up; limits {engine.limits}; automatic star picks "
          f"{ {'on': 'ON', 'practice': 'PRACTICE (no orders)'}.get(engine.auto_mode, 'off') }"
          f"{'; leans made here too' if auto and auto.local else ''}", flush=True)
    while True:
        try:
            sess.refresh()
            engine.tick()
            if auto:
                auto.tick()
        except Exception as e:                                       # keep going; the exchange holds each stop
            print(f"loop: {type(e).__name__}: {e}", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
