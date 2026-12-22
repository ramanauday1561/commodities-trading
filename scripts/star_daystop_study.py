"""Experiment mode "stardaystop" (22 Dec 2026, asked by the owner after 22 Dec: "why are we losing continuously?").

What the owner saw on 22 Dec (real Kite fills, the owner's settings AUTO_MIN_SIZE 18, AUTO_TREND_SKIP 1, otm2, 10%
stop): four picks, three of them stopped out, -Rs2,372 before charges. The 12:55 and 13:05 down picks were stopped at
13:02 and 13:19 as NIFTY turned up from the day's low; the server then bought 14:35 up (flat) and 14:45 up (stopped).
A choppy day stops pick after pick. Never tested before: stop buying for the day once the day's picks have hit their
stop a set number of times.

The rule today (orders_server.Auto with the owner's switches): a * lean of 18+ points, not against a trending day,
buys 1 lot two strikes out of the money, stop 10% under the price, out after 30 minutes or at 15:15, leans to 14:55,
at most 2 picks open at once.
The variants:
  STOP1   no new pick after the first pick of the day is stopped out
  STOP2   no new pick after the second pick of the day is stopped out
(A pick counts as stopped once its stop is hit; a lean made after that moment is not bought.)

Data, two layers (as studies starmin3 and startrend):
  1. Kite's real 5-minute option candles (options-live, 4 Nov 2026 on): every published * lean, priced as the shadow
     book prices the owner's setting (shadow.py: min 18, trend skip on, two strikes out, 10% stop, at most 2 open).
  2. Nine years (2017-2026): the * leans as leanfilter_study.walk_forward makes them (models trained only on earlier
     years), with the trend skip, priced from NIFTY's 5-minute candles (star_stop_study.path_pick; premium and b, a from
     Kite's quotes), at most 2 open. Rs a lot a DAY over every trading day.

Pass rule, fixed before the run. A variant replaces today's rule only if, on layer 2, its Rs a day beats today's rule
on average, since 2022, and in at least 70% of the years where either has picks; AND its layer-1 total (real candles)
is at least today's rule's. If both pass, the one with more Rs a day on layer 2 is named. Otherwise nothing changes.
Nothing changes on the order server by this study; the owner decides.

RESULT (run 22 Dec 2026 locally on the data branches; walk-forward * leans 2017-01-02 to 2026-12-22; b 0.534,
a -0.11, premium 0.82%): NEITHER PASSES; nothing changes.
  Layer 2, nine years, Rs a lot a day: today 20.8 (since 2022 18.1, up in 3 of 10 years), STOP1 -13.8 (-41.0; better
    in 6 of 9 years, needs 7), STOP2 5.3 (0.8; better in 4 of 9). Both make less on average and since 2022: stopping
    for the day mostly removes the later picks that win back the morning's losses (2024: today 595 a day, STOP1 63).
  Layer 1, Kite's real candles (32 days, 4 Nov - 22 Dec, owner's settings): today +Rs44,299 (101 picks), STOP1
    +Rs21,516 (60), STOP2 +Rs38,756 (85). On 22 Dec STOP1 would have lost Rs751 instead of Rs2,633 and STOP2 Rs1,567,
    but over all 32 days both make less.
"""
import csv
import glob
import json
import math
import os

import pandas as pd

import shadow as sh
import star_stop_study as ss
import star_trend_study as st

MIN_SIZE, MAX_OPEN, HOLD_LEANS = 18, 2, 3
VARIANTS = {"today": None, "STOP1": 1, "STOP2": 2}


def run_day(picks, limit):
    """picks: [(start, free, stopped, rs)] in time order (start/free comparable: lean index or "HH:MM").
    The picks the server takes with at most MAX_OPEN open and, with `limit`, none after `limit` stop-outs."""
    taken, busy, stops = [], [], []
    for start, free, stopped, rs in sorted(picks, key=lambda p: p[0]):
        busy = [f for f in busy if f > start]
        if limit is not None and sum(f <= start for f in stops) >= limit:
            break
        if len(busy) < MAX_OPEN:
            taken.append(rs)
            busy.append(free)
            if stopped:
                stops.append(free)
    return taken


# ---------------------------------------------------------------- layer 1
def real_stop(idx, day, at, lean, spot, otm=2, stop=10):
    """shadow.price plus whether the stop was hit: {"rs", "free_at", "stopped"} or None."""
    x = sh.price(idx, day, at, lean, spot, otm, stop)
    if x is None:
        return None
    want = [w for w in (sh.hm_add(at, 5 * i) for i in range(sh.HOLD_BARS)) if w < sh.LAST_EXIT]
    full = sh.hm_add(want[-1], 5)
    side = "CE" if lean == "up" else "PE"
    exps = sorted({e for e, t, _ in idx if e > day and t == side})
    k = round(spot / 50) * 50 + (50 * otm if side == "CE" else -50 * otm)
    bars = idx[(exps[0], side, float(k))]
    entry = float(bars[want[0]]["open"])
    hit = any(float(bars[w]["low"]) <= entry * (1 - stop / 100) for w in want if w in bars)
    return {**x, "stopped": bool(hit or x["free_at"] != full)}


def layer1(store_dir, optlive_dir):
    res = {v: {"picks": 0, "rs": 0, "days": {}} for v in VARIANTS}
    for f in sorted(glob.glob(os.path.join(store_dir, "live", "*.json"))):
        day = os.path.basename(f)[:-5]
        path = os.path.join(optlive_dir, "candles", f"{day}.csv")
        if day < sh.FIRST_DAY or not os.path.exists(path):
            continue
        with open(f) as fh:
            doc = json.load(fh)
        with open(path) as fh:
            idx = sh.index_rows(csv.DictReader(fh))
        closes = {sh.hhmm(c): float(c["close"]) for c in doc.get("candles") or []}
        picks = []
        for l in sh.day_picks(doc, idx, day):
            if l["size"] < MIN_SIZE or l["against"]:
                continue
            lean = next(x["lean"] for x in doc["leans"] if x["at"] == l["at"])
            spot = closes[max(t for t in closes if t < l["at"])]
            r = real_stop(idx, day, l["at"], lean, spot)
            if r:
                picks.append((l["at"], r["free_at"], r["stopped"], r["rs"]))
        for v, lim in VARIANTS.items():
            got = run_day(picks, lim)
            res[v]["picks"] += len(got)
            res[v]["rs"] += sum(got)
            res[v]["days"][day] = sum(got)
    return {v: {"picks": x["picks"], "total_rs": int(x["rs"]), "up_days": sum(y > 0 for y in x["days"].values()),
                "down_days": sum(y < 0 for y in x["days"].values()), "days": x["days"]} for v, x in res.items()}


# ---------------------------------------------------------------- layer 2
def nine_year(t, nifty, b, a, prem_pct):
    """Per server * lean (18+, trend skip): day, year, k, when its slot frees (lean index), stopped, Rs a lot."""
    t = t[t["star"] & (t["size_pts"] >= MIN_SIZE) & (t["k"] <= 33)]
    t = t[~((t["d"] >= ss.CAS_FROM) & (t["k"] >= 35))]
    out = []
    for r in t.itertuples():
        side = 1 if r.pred > 0 else -1
        if st.against(side, r.since_open, r.er, r.k):
            continue
        g = nifty.get(r.d)
        w = ss.bars_after(g, r.k) if g is not None else None
        if w is None:
            continue
        prem = prem_pct * r.price
        level, hold, stopped = -0.10 * prem, HOLD_LEANS, False
        for i, (_, c) in enumerate(w.iterrows()):
            worst = (c["Low"] - r.price) if side > 0 else (r.price - c["High"])
            if b * worst + a * (i + 1) / 2 <= level:
                hold, stopped = max(1, math.ceil((i + 1) / 2)), True
                break
        rs = (ss.path_pick(r.price, side, w, prem, b, a, 0.10) - ss.COST_PTS) * ss.LOT
        out.append({"d": r.d, "year": r.year, "k": int(r.k), "free": int(r.k) + hold, "stopped": stopped, "rs": rs})
    return pd.DataFrame(out)


def layer2(p, all_days):
    series = {}
    for v, lim in VARIANTS.items():
        rows = {d: sum(run_day(list(zip(g["k"], g["free"], g["stopped"], g["rs"])), lim)) for d, g in p.groupby("d")}
        series[v] = pd.Series(rows, dtype=float).reindex(all_days, fill_value=0.0)
    yrs = pd.Series([d.year for d in all_days], index=all_days)
    base = series["today"]
    out = {}
    for v, x in series.items():
        by = x.groupby(yrs).mean()
        r = {"rs_per_day": round(float(x.mean()), 2), "since_2022": round(float(x[yrs >= 2022].mean()), 2),
             "years_up": f"{int((by > 0).sum())}/{len(by)}", "by_year": {str(k): round(float(y), 1) for k, y in by.items()}}
        if v != "today":
            diff = (x - base).groupby(yrs).mean()
            either = [y for y in diff.index if (x[yrs == y] != 0).any() or (base[yrs == y] != 0).any()]
            need = math.ceil(0.7 * len(either))
            better = int((diff.reindex(either) > 0).sum())
            r["vs_today"] = {"avg": round(float(x.mean() - base.mean()), 2),
                             "since_2022": round(float(x[yrs >= 2022].mean() - base[yrs >= 2022].mean()), 2),
                             "years_better": f"{better}/{len(either)} (need {need})",
                             "ok": bool(x.mean() > base.mean() and x[yrs >= 2022].mean() > base[yrs >= 2022].mean() and better >= need)}
        out[v] = r
    return out


def verdict(l1, l2):
    ok = [v for v in VARIANTS if v != "today" and l2[v]["vs_today"]["ok"] and l1[v]["total_rs"] >= l1["today"]["total_rs"]]
    return max(ok, key=lambda v: l2[v]["rs_per_day"]) if ok else None


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import nextcandle_study as ns
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        l1 = layer1(store, optlive)
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        t = lf.walk_forward(ns.rows(nifty, bank, vix, h=1))
        all_days = sorted(t["d"].unique())
        l2 = layer2(nine_year(t, nifty, b, a, prem / 100), all_days)
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(t["d"].min()), "to": str(t["d"].max()),
               "layer1_real_options": l1, "layer2_nine_years": l2, "passes": verdict(l1, l2)}
        print("STUDY stardaystop " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY stardaystop failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
