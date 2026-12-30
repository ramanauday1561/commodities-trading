"""The shadow book (17 Dec 2026, owner: "layer 2"): every * lean the page published since 4 Nov 2026, priced on Kite's
real 5-minute option candles (options-live) under each setting the order server can run, so the owner can see what
each setting would have made, day by day, beside what the server really did (the Money page). Information only: it
never changes a setting; a change still needs the nine-year backtest and the owner's OK (a single pick swings about
+-Rs1,600, so weeks of these totals cannot prove a setting by themselves).

Settings: AUTO_MIN_SIZE 18 / 21 / 25, AUTO_TREND_SKIP off / on, AUTO_STRIKE atm / otm1 / otm2, stop 10% / 15%.
As the server: * leans from 09:25 to 14:55, the next expiry after the day, 1 lot, bought at the open of the lean's
5-minute candle, sold at the stop (or at a candle's open when it opens under it) or after 30 minutes at the close, by
15:15; at most MAX_OPEN picks open at once; Rs120 of charges a pick. Not modelled: this app's money limit, the daily
loss limit, late or refused orders and the spread (the server's execution log measures those).
  python scripts/shadow.py <store_dir> <optlive_dir> <out_dir> [<intra_dir>]      -> <out_dir>/shadow-nifty.json

The VIX rule (30 Dec 2026, owner; study starmorning, on paper only): each setting also says what it would have made if it
traded only on days when India VIX opens above its usual level (the median open of the 250 trading days before). The day's
VIX comes from the 5-minute history (<intra_dir>, the evening run); without it the days already in the published file
are kept, and a day with no VIX yet counts as traded, as in the study.
When to decide, fixed on 30 Dec 2026 before any of these days were seen from here on: at 20 skipped days, from 31 Dec 2026,
on which the owner's setting (25|1|2|10) had a pick. The rule earns a place on the server only if those skipped days
together LOST money, and still did without their two worst days. Otherwise it is dropped.
"""
import csv
import glob
import json
import math
import os
import statistics
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
FIRST_DAY = "2026-11-04"                       # Kite's option candles start here
MINS, TRENDS, STRIKES, STOPS = (18, 21, 25), (0, 1), (0, 1, 2), (10, 15)
LOT, RS_COST, HOLD_BARS, LAST_LEAN, LAST_EXIT, MAX_OPEN = 65, 120, 6, "14:55", "15:15", 2
VIX_LOOK, VIX_LEAST, VIX_FROM, VIX_NEED = 250, 100, "2026-12-31", 20
TREND_ER, TREND_K = 0.4, 2                     # the server's AUTO_TREND_SKIP rule (orders_server.against_trend)


def hhmm(c):
    """A live-file candle's start, "HH:MM" IST (the chart's times are IST written as UTC)."""
    return datetime.fromtimestamp(c["time"], timezone.utc).strftime("%H:%M")


def key(m, tr, otm, stop):
    return f"{m}|{tr}|{otm}|{stop}"


def hm_add(at, minutes):
    t = datetime.strptime(at, "%H:%M") + timedelta(minutes=minutes)
    return t.strftime("%H:%M")


def index_rows(rows):
    """The day's option candles as {(expiry, type, strike): {"HH:MM": row}}."""
    out = {}
    for r in rows:
        out.setdefault((r["expiry"], r["type"], float(r["strike"])), {})[r["datetime"][11:16]] = r
    return out


def price(idx, day, at, lean, spot, otm, stop):
    """{"rs", "free_at"} for one pick (Rs after charges; when its slot frees), or None when the candles lack it."""
    side = "CE" if lean == "up" else "PE"
    exps = sorted({e for e, t, _ in idx if e > day and t == side})
    if not exps:
        return None
    k = round(spot / 50) * 50 + (50 * otm if side == "CE" else -50 * otm)
    bars = idx.get((exps[0], side, float(k)))
    want = [w for w in (hm_add(at, 5 * i) for i in range(HOLD_BARS)) if w < LAST_EXIT]
    if not bars or not want or want[0] not in bars or want[-1] not in bars:
        return None
    entry = float(bars[want[0]]["open"])
    level = entry * (1 - stop / 100)
    out, free_at = float(bars[want[-1]]["close"]), hm_add(want[-1], 5)
    for w in want:
        b = bars.get(w)
        if b and float(b["low"]) <= level:
            out, free_at = min(level, float(b["open"])), hm_add(w, 5)
            break
    return {"rs": round((out - entry) * LOT - RS_COST), "free_at": free_at}


def trend(candles, at):
    """(since_open %, er, k) at the lean `at` from the day's NIFTY candles (5 or 10 minutes), as nextcandle.lean does:
    the 10-minute closes from 09:25 to the lean, NIFTY's move since the open as a share of the distance travelled."""
    by = {hhmm(c): c for c in candles}
    if "09:15" not in by:
        return None
    ts = sorted(by)
    step = (int(ts[1][:2]) * 60 + int(ts[1][3:]) - 9 * 60 - 15) if len(ts) > 1 else 10    # 5- or 10-minute candles
    ends = {hm_add(t, step): c for t, c in by.items()}                                     # by the time each one closed
    k = (int(at[:2]) * 60 + int(at[3:]) - (9 * 60 + 25)) // 10
    closes = [ends.get(hm_add("09:25", 10 * j)) for j in range(k + 1)]
    if k < 0 or any(c is None for c in closes):
        return None
    o, c = float(by["09:15"]["open"]), [float(x["close"]) for x in closes]
    path = abs(math.log(c[0] / o)) + sum(abs(math.log(c[j] / c[j - 1])) for j in range(1, len(c)))
    so = c[-1] / o - 1
    return round(so * 100, 3), (round(abs(math.log1p(so)) / path, 3) if path > 0 else 0.0), k


def against(lean, so, er, k):
    side = 1 if lean == "up" else -1
    return k >= TREND_K and er >= TREND_ER and so != 0 and (1 if so > 0 else -1) != side


def day_picks(doc, idx, day):
    """Each * lean the server could buy that day, priced every way: [{"at", "size", "against", "p": {(otm, stop): x}}]."""
    candles = doc.get("candles") or []
    closes = {hhmm(c): float(c["close"]) for c in candles}
    out = []
    for x in doc.get("leans") or []:
        if not x.get("confident") or not ("09:25" <= x["at"] <= LAST_LEAN):
            continue
        before = [t for t in closes if t < x["at"]]
        if not before:
            continue
        if x.get("er") is not None and x.get("since_open") is not None:
            so, er, k = float(x["since_open"]), float(x["er"]), int(x.get("k", 0))
        else:
            tr = trend(candles, x["at"])
            if tr is None:
                continue
            so, er, k = tr
        p = {(o, s): price(idx, day, x["at"], x["lean"], closes[max(before)], o, s) for o in STRIKES for s in STOPS}
        out.append({"at": x["at"], "size": float(x.get("size") or 0), "against": against(x["lean"], so, er, k), "p": p})
    return out


def take(picks):
    """The picks the server could hold, at most MAX_OPEN at once (time order)."""
    taken, busy = [], []
    for at, x in sorted(picks, key=lambda y: y[0]):
        busy = [f for f in busy if f > at]
        if len(busy) < MAX_OPEN:
            taken.append(x)
            busy.append(x["free_at"])
    return taken


def vix_days(intra_dir):
    """{day: {"open", "usual", "trade"}} since FIRST_DAY from the stored 5-minute India VIX (star_morning_study's rule)."""
    opens = {}
    for f in sorted(glob.glob(os.path.join(intra_dir or "", "vix", "*.csv")))[-24:]:       # two years hold 250 trading days
        with open(f) as fh:
            for r in sorted(csv.DictReader(fh), key=lambda x: x["datetime"]):
                opens.setdefault(r["datetime"][:10], float(r["open"]))
    out, past = {}, []
    for day in sorted(opens):
        if day >= FIRST_DAY and len(past) >= VIX_LEAST:
            usual = statistics.median(past[-VIX_LOOK:])
            out[day] = {"open": opens[day], "usual": round(usual, 2), "trade": opens[day] > usual}
        past.append(opens[day])
    return out


def vix_rule(b, counts, vix):
    """One setting's book under the VIX rule: its picks and Rs on the days it trades, and what the skipped days made."""
    off = [d for d in b["days"] if not vix.get(d, {}).get("trade", True)]
    had = [d for d in off if counts[d]]
    new = sorted(b["days"][d] for d in had if d >= VIX_FROM)
    return {"picks": b["picks"] - sum(counts[d] for d in off), "rs": b["rs"] - sum(b["days"][d] for d in off),
            "skipped_days": len(off), "skipped_with_picks": len(had), "skipped_rs": sum(b["days"][d] for d in off),
            "new": len(new), "new_rs": sum(new), "new_rs_without_worst_2": sum(new[2:])}


def build(store_dir, optlive_dir, now=None, vix=None):
    vix = vix or {}
    book = {key(m, tr, o, s): {"picks": 0, "rs": 0, "won": 0, "missing": 0, "days": {}}
            for m in MINS for tr in TRENDS for o in STRIKES for s in STOPS}
    counts = {k: {} for k in book}
    days = []
    for f in sorted(glob.glob(os.path.join(store_dir, "live", "*.json"))):
        day = os.path.basename(f)[:-5]
        path = os.path.join(optlive_dir, "candles", f"{day}.csv")
        if day < FIRST_DAY or not os.path.exists(path):
            continue
        with open(f) as fh:
            doc = json.load(fh)
        with open(path) as fh:
            idx = index_rows(csv.DictReader(fh))
        leans = day_picks(doc, idx, day)
        days.append(day)
        for m in MINS:
            for tr in TRENDS:
                want = [l for l in leans if l["size"] >= m and not (tr and l["against"])]
                for o in STRIKES:
                    for s in STOPS:
                        b = book[key(m, tr, o, s)]
                        b["missing"] += sum(l["p"][(o, s)] is None for l in want)
                        got = take([(l["at"], l["p"][(o, s)]) for l in want if l["p"][(o, s)]])
                        b["picks"] += len(got)
                        b["rs"] += sum(x["rs"] for x in got)
                        b["won"] += sum(x["rs"] > 0 for x in got)
                        b["days"][day] = sum(x["rs"] for x in got)
                        counts[key(m, tr, o, s)][day] = len(got)
    if vix:
        for k, b in book.items():
            b["vix"] = vix_rule(b, counts[k], vix)
    now = now or datetime.now(IST)
    return {"made": now.isoformat(timespec="seconds"), "from": days[0] if days else None, "to": days[-1] if days else None,
            "trading_days": len(days), "settings": book,
            "keys": "AUTO_MIN_SIZE|AUTO_TREND_SKIP (1 on)|AUTO_STRIKE (strikes out of the money)|stop %",
            "costs_rs": RS_COST, "max_open": MAX_OPEN,
            "vix": {"days": {d: vix[d] for d in days if d in vix}, "need": VIX_NEED, "from": VIX_FROM} if vix else None}


def known_vix(out_dir):
    """The VIX days in the file published before (the 10-minute runs have no VIX history)."""
    try:
        with open(os.path.join(out_dir, "shadow-nifty.json")) as fh:
            return (json.load(fh).get("vix") or {}).get("days") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def main(store_dir, optlive_dir, out_dir, intra_dir=None):
    out = build(store_dir, optlive_dir, vix={**known_vix(out_dir), **vix_days(intra_dir)})
    os.makedirs(out_dir, exist_ok=True)
    tmp = os.path.join(out_dir, "shadow-nifty.json.tmp")
    with open(tmp, "w") as fh:
        json.dump(out, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(out_dir, "shadow-nifty.json"))
    print(f"shadow book: {out['trading_days']} days, {out['from']} to {out['to']}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
