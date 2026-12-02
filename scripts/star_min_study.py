"""Experiment mode "starmin" (2 Dec 2026, asked by the owner: "is 25 the ideal minimum, or another value?"): the
server's AUTO_MIN_SIZE, tested on a finer grid with the stop priced inside each 5-minute candle.

Study starsize (17 Nov) tried 20 / 25 / 30 with the stop seen only at 10-minute closes; since then studies starstop and
startrend price the stop inside each candle and Kite's real option candles cover 4 Nov - 2 Dec. This re-asks the
question with both.

Thresholds tested: 0 (every * lean), 15, 18, 20, 22, 25 (today), 28, 30, 35 points of expected 10-minute move.
Everything else is the server's rule (orders_server.Auto): * leans until 14:55, the next expiry after today, 1 lot,
10% stop, out after 30 minutes or at 15:15. Each lean is priced on its own: the one-pick-at-a-time effect of the
app's money (APP_CAPITAL) is not modelled, so busy thresholds look a little better here than they would trade.

Data, two layers (as studies starstop and startrend):
  1. Kite's real 5-minute option candles (options-live) with the * leans the page published, TWO strikes out of the
     money (what the server buys since 24 Nov, AUTO_STRIKE=otm2) and at the money; Rs120 a round trip.
  2. Nine years: the * leans as leanfilter_study.walk_forward makes them, priced from NIFTY's 5-minute candles with
     the stop inside each candle (star_stop_study.path_pick), premium = layer 1's median, b and a from Kite's quotes.

The measure is Rs a lot a DAY (all the day's picks added up, over every trading day of the years tested), because a
lower minimum buys more picks: what counts is the money a day, not a pick.

Pass rule, fixed before the run. A threshold replaces 25 only if, on layer 2, its Rs a day beats 25's on average, in
both halves of the years, since 2022, and in at least 70% of the years where either has picks; AND on layer 1 its
total beats 25's at two strikes out. If several pass, the one with the best layer-2 average. 25 stays otherwise.
Whether any threshold earns after costs (Rs a day above 0 in 7+ of 10 years) is reported and does not change the
verdict. A pass goes to the owner before the server changes.

RESULT (run 2 Dec 2026 locally on the data branches; walk-forward * leans 2017-01-02 to 2026-12-02; b 0.543,
a -0.15; premium 0.874%): NO OTHER VALUE PASSES; 25 STAYS.
  Layer 2, nine years, Rs a lot a DAY (every trading day): 0 -319, 15 -52, 18 -34, 20 -24, 22 -16, 25 +21.5 (the best;
    +34 a pick, 1,564 picks), 28 +8, 30 +1, 35 +10. Against 25: every lower value is worse since 2022 (-73 to -248 a
    day) and in 8 of 9-10 years; every higher value is worse on average and in both halves (better in 4 of 7 years).
    None earns after costs in most years (25: up in 3 of 10).
  Layer 1, Kite's real candles (17 days, 4 Nov - 2 Dec), two strikes out, Rs in total: 0 +3,527 (142 picks), 15
    +7,157, 18 +15,289 (109), 20 +12,103 (90), 22 +10,699 (74), 25 +5,408 (56), 28 -3,278 (38), 30 +529, 35 -480.
    The live days favour 18-22 (the 18-25 band made about +Rs9,900 on 53 picks; under 18 lost), but 17 days are a
    small sample and nine years say the opposite in nearly every year. Re-check when ~30 more live days are stored.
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

MINS = (0, 15, 18, 20, 22, 25, 28, 30, 35)
BASE = 25


def star_leans_all(store_dir, since="2026-11-04"):
    """[(day, 'HH:MM', side, NIFTY at the lean, size)] for every published * lean up to 14:55 (any size)."""
    out = []
    for f in sorted(glob.glob(os.path.join(store_dir, "live", "*.json"))):
        day = os.path.basename(f)[:-5]
        if day < since:
            continue
        with open(f) as fh:
            d = json.load(fh)
        closes = {datetime.fromtimestamp(c["time"], timezone.utc).strftime("%H:%M"): c["close"] for c in d.get("candles") or []}
        for x in d.get("leans") or []:
            if not x.get("confident") or x["at"] > "14:55":
                continue
            before = [t for t in closes if t < x["at"]]
            if before:
                out.append((day, x["at"], x["lean"], closes[max(before)], float(x.get("size") or 0)))
    return out


def layer1(store_dir, optlive_dir):
    picks, cache = [], {}
    for day, at, lean, spot, size in star_leans_all(store_dir):
        path = os.path.join(optlive_dir, "candles", f"{day}.csv")
        if not os.path.exists(path):
            continue
        if day not in cache:
            with open(path) as fh:
                cache[day] = list(csv.DictReader(fh))
        r2, r0 = (sg.real_pick(cache[day], day, at, lean, spot, "10%", o) for o in (2, 0))
        if r2 and r0:
            picks.append({"day": day, "size": size, "otm2": r2["rs"], "atm": r0["rs"]})
    days = len({p["day"] for p in picks})
    out = {}
    for m in MINS:
        v = [p for p in picks if p["size"] >= m]
        out[str(m)] = {"picks": len(v), "otm2_rs": int(sum(p["otm2"] for p in v)), "atm_rs": int(sum(p["atm"] for p in v)),
                       "won": sum(p["otm2"] > 0 for p in v)}
    return {"days": days, "by_min": out}


def nine_year(t, nifty, b, a, prem_pct):
    """Per * lean (any size): day, year, size and Rs a lot after costs (10% stop inside the candle)."""
    t = t[t["star"] & (t["k"] <= 33)]
    t = t[~((t["d"] >= ss.CAS_FROM) & (t["k"] >= 35))]
    out = []
    for r in t.itertuples():
        g = nifty.get(r.d)
        w = ss.bars_after(g, r.k) if g is not None else None
        if w is None:
            continue
        side = 1 if r.pred > 0 else -1
        rs = (ss.path_pick(r.price, side, w, prem_pct * r.price, b, a, 0.10) - ss.COST_PTS) * ss.LOT
        out.append({"d": r.d, "year": r.year, "size": float(r.size_pts), "rs": rs})
    return pd.DataFrame(out)


def per_day(p, all_days, m):
    """Rs a day for threshold m over every trading day (0 on days without a pick)."""
    s = p[p["size"] >= m].groupby("d")["rs"].sum()
    return s.reindex(all_days, fill_value=0.0)


def compare(x, base):
    yrs = pd.Series([d.year for d in x.index], index=x.index)
    xs, bs = x.groupby(yrs).mean(), base.groupby(yrs).mean()
    either = [y for y in xs.index if (x[yrs == y] != 0).any() or (base[yrs == y] != 0).any()]
    diff = (xs - bs).reindex(either)
    half, need = len(diff) // 2, math.ceil(0.7 * len(diff))
    r = {"better_avg": round(float(x.mean() - base.mean()), 1),
         "halves": [round(float(diff.iloc[:half].mean()), 1), round(float(diff.iloc[half:].mean()), 1)] if half else None,
         "since_2022": round(float(x[yrs >= 2022].mean() - base[yrs >= 2022].mean()), 1),
         "years_better": f"{int((diff > 0).sum())}/{len(diff)} (need {need})"}
    r["passes"] = bool(r["better_avg"] > 0 and r["halves"] and all(h > 0 for h in r["halves"]) and r["since_2022"] > 0
                       and int((diff > 0).sum()) >= need)
    return r


def layer2(p, all_days):
    base = per_day(p, all_days, BASE)
    out = {}
    for m in MINS:
        x = per_day(p, all_days, m)
        yrs = pd.Series([d.year for d in x.index], index=x.index)
        by = x.groupby(yrs).mean()
        out[str(m)] = {"trades": int((p["size"] >= m).sum()), "rs_per_day": round(float(x.mean()), 1),
                       "rs_per_trade": round(float(p.loc[p["size"] >= m, "rs"].mean()), 1) if (p["size"] >= m).any() else None,
                       "years_up": f"{int((by > 0).sum())}/{len(by)}",
                       "by_year_per_day": {str(k): int(round(v)) for k, v in by.items()},
                       "vs_25": compare(x, base) if m != BASE else None}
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
        base1 = l1["by_min"][str(BASE)]["otm2_rs"]
        ok = [m for m in MINS if m != BASE and l2[str(m)]["vs_25"]["passes"] and l1["by_min"][str(m)]["otm2_rs"] > base1]
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(t["d"].min()), "to": str(t["d"].max()),
               "layer1_real_options": l1, "layer2_nine_years": l2,
               "passes": max(ok, key=lambda m: l2[str(m)]["rs_per_day"]) if ok else None}
        print("STUDY starmin " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starmin failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
