"""Experiment mode "starmin3" (15 Dec 2026, asked by the owner after switching AUTO_MIN_SIZE from 25 to 18 that day:
"backtest 18, 21 and 25, what is the best value?").

Study starmin (2 Dec) priced each * lean on its own. The server holds at most 2 picks at once (MAX_OPEN 2; the app's
money also fits about two lots at two strikes out), and a lower minimum buys more leans, so more of them would be
refused. This study adds that limit: within a day, in time order, a lean is bought only while fewer than 2 picks are
open; a pick stays open for its 30 minutes (3 ten-minute leans), or until its stop when the stop is hit.

Values tested: AUTO_MIN_SIZE 18, 21 and 25 points of expected 10-minute move. Everything else as the server: * leans to
14:55, 1 lot, 10% stop inside each 5-minute candle, out after 30 minutes or at 15:15.

Data, two layers (as studies starstop and starmin):
  1. Kite's real 5-minute option candles (options-live, 4 Nov 2026 on), every published * lean, two strikes out of
     the money (what the server buys, AUTO_STRIKE=otm2), Rs120 a round trip.
  2. Nine years (2017-2026): the * leans as leanfilter_study.walk_forward makes them, priced from NIFTY's 5-minute
     candles (star_stop_study.path_pick), premium and b, a from Kite's quotes. Rs a lot a DAY over every trading day.

Pass rule, fixed before the run. A value is "best" only if, on layer 2, its Rs a day beats BOTH other values on
average, since 2022, and in at least 70% of the years where either has picks; AND its layer-1 total (real candles) is
above zero. Otherwise no value is clearly best, and the report says which one each layer favours. Whether any value
earns after costs in most years is reported and does not change the verdict.

RESULT (run 15 Dec 2026 locally on the data branches; walk-forward * leans 2017-01-02 to 2026-12-15; b 0.538,
a -0.09, premium 0.852%): NO VALUE IS CLEARLY BEST; the two layers point opposite ways.
  Layer 2, nine years, Rs a lot a day with at most 2 picks open: 18 -2.6 (since 2022 -36.6, up in 3 of 10 years),
    21 +21.6 (+26.0, up in 5 of 10), 25 +39.0 (+85.2, up in 3 of 10). 25 beats 18 in 7 of 9 years and 21 beats 18 in
    7 of 9; 25 beats 21 on average and since 2022 but in only 5 of 8 years (needs 6). 2024 carries all three (+452 to
    +557 a day); 2025 and 2026 are negative for all three in the model.
  Layer 1, Kite's real candles (23 days, 4 Nov - 15 Dec, two strikes out, at most 2 open): 18 +Rs36,902 (122 picks,
    17 up / 6 down days, +Rs27,601 without its best day), 21 +Rs23,010 (97 picks, 13 / 10), 25 +Rs15,405 (59 picks, 9 / 9).
  Nine years rank 25 > 21 > 18; the live weeks rank 18 > 21 > 25. 18 is the worst value over nine years (worse than
  25 and 21 in 7 of 9 years); 21 is the only one positive in both layers and up in the most years (5 of 10).
"""
import csv
import glob
import json
import math
import os
from datetime import datetime, timedelta, timezone

import pandas as pd

import star_grace_study as sg
import star_stop_study as ss

MINS = (18, 21, 25)
MAX_OPEN, HOLD_LEANS = 2, 3


def limit_open(day_picks):
    """day_picks: [(k, rs, stopped_after_leans)] in time order -> the picks the server could take (at most MAX_OPEN at once)."""
    taken, busy = [], []                      # busy: the lean index each open pick frees its slot at
    for k, rs, hold in sorted(day_picks):
        busy = [f for f in busy if f > k]
        if len(busy) < MAX_OPEN:
            taken.append(rs)
            busy.append(k + hold)
    return taken


# ---------------------------------------------------------------- layer 1
def layer1(store_dir, optlive_dir):
    by_min = {m: {"picks": 0, "rs": 0, "days": {}} for m in MINS}
    for f in sorted(glob.glob(os.path.join(store_dir, "live", "*.json"))):
        day = os.path.basename(f)[:-5]
        path = os.path.join(optlive_dir, "candles", f"{day}.csv")
        if day < "2026-11-04" or not os.path.exists(path):
            continue
        with open(f) as fh:
            d = json.load(fh)
        with open(path) as fh:
            rows = list(csv.DictReader(fh))
        closes = {datetime.fromtimestamp(c["time"], timezone.utc).strftime("%H:%M"): c["close"] for c in d.get("candles") or []}
        leans = []
        for x in d.get("leans") or []:
            if not x.get("confident") or x["at"] > "14:55":
                continue
            before = [t for t in closes if t < x["at"]]
            if not before:
                continue
            r = sg.real_pick(rows, day, x["at"], x["lean"], closes[max(before)], "10%", 2)
            if r:
                k = (int(x["at"][:2]) * 60 + int(x["at"][3:]) - (9 * 60 + 25)) // 10
                leans.append((k, float(x.get("size") or 0), r["rs"]))
        for m in MINS:
            taken = limit_open([(k, rs, HOLD_LEANS) for k, s, rs in leans if s >= m])
            if taken:
                by_min[m]["picks"] += len(taken)
                by_min[m]["rs"] += sum(taken)
                by_min[m]["days"][day] = sum(taken)
    out = {}
    for m, v in by_min.items():
        dd = v["days"]
        out[str(m)] = {"picks": v["picks"], "total_rs": int(v["rs"]), "rs_per_pick": round(v["rs"] / v["picks"]) if v["picks"] else None,
                       "days": len(dd), "up_days": sum(x > 0 for x in dd.values()), "down_days": sum(x < 0 for x in dd.values()),
                       "without_best_day": int(v["rs"] - max(dd.values())) if dd else 0}
    return out


# ---------------------------------------------------------------- layer 2
def nine_year(t, nifty, b, a, prem_pct):
    """Per * lean of 18+ points: day, year, k, size, Rs a lot after costs, and how many leans it stayed open."""
    t = t[t["star"] & (t["size_pts"] >= min(MINS)) & (t["k"] <= 33)]
    t = t[~((t["d"] >= ss.CAS_FROM) & (t["k"] >= 35))]
    out = []
    for r in t.itertuples():
        g = nifty.get(r.d)
        w = ss.bars_after(g, r.k) if g is not None else None
        if w is None:
            continue
        side, prem = (1 if r.pred > 0 else -1), prem_pct * r.price
        level, hold = -0.10 * prem, HOLD_LEANS
        for i, (_, c) in enumerate(w.iterrows()):                     # when the stop frees the slot (10-minute leans)
            worst = (c["Low"] - r.price) if side > 0 else (r.price - c["High"])
            if b * worst + a * (i + 1) / 2 <= level:
                hold = max(1, math.ceil((i + 1) / 2))
                break
        rs = (ss.path_pick(r.price, side, w, prem, b, a, 0.10) - ss.COST_PTS) * ss.LOT
        out.append({"d": r.d, "year": r.year, "k": int(r.k), "size": float(r.size_pts), "rs": rs, "hold": hold})
    return pd.DataFrame(out)


def per_day(p, all_days, m):
    rows = {}
    for d, g in p[p["size"] >= m].groupby("d"):
        rows[d] = sum(limit_open(list(zip(g["k"], g["rs"], g["hold"]))))
    return pd.Series(rows, dtype=float).reindex(all_days, fill_value=0.0)


def layer2(p, all_days):
    series = {m: per_day(p, all_days, m) for m in MINS}
    yrs = pd.Series([d.year for d in all_days], index=all_days)
    out = {}
    for m, x in series.items():
        by = x.groupby(yrs).mean()
        r = {"rs_per_day": round(float(x.mean()), 2), "since_2022": round(float(x[yrs >= 2022].mean()), 2),
             "years_up": f"{int((by > 0).sum())}/{len(by)}", "by_year": {str(k): round(float(v), 1) for k, v in by.items()},
             "picks": int(sum(len(limit_open(list(zip(g["k"], g["rs"], g["hold"])))) for _, g in p[p["size"] >= m].groupby("d")))}
        beats = {}
        for o, y in series.items():
            if o == m:
                continue
            diff = (x - y).groupby(yrs).mean()
            either = [yy for yy in diff.index if (x[yrs == yy] != 0).any() or (y[yrs == yy] != 0).any()]
            need = math.ceil(0.7 * len(either))
            beats[str(o)] = {"avg": round(float(x.mean() - y.mean()), 2),
                             "since_2022": round(float(x[yrs >= 2022].mean() - y[yrs >= 2022].mean()), 2),
                             "years_better": f"{int((diff.reindex(either) > 0).sum())}/{len(either)} (need {need})",
                             "ok": bool(x.mean() > y.mean() and x[yrs >= 2022].mean() > y[yrs >= 2022].mean()
                                        and int((diff.reindex(either) > 0).sum()) >= need)}
        r["vs"] = beats
        out[str(m)] = r
    return out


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
        best = [m for m in MINS if all(v["ok"] for v in l2[str(m)]["vs"].values()) and l1[str(m)]["total_rs"] > 0]
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(t["d"].min()), "to": str(t["d"].max()),
               "layer1_real_options": l1, "layer2_nine_years": l2, "best": best[0] if best else None}
        print("STUDY starmin3 " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starmin3 failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
