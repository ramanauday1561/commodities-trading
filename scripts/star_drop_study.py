"""A limit on the app's total fall, next to the daily one (1 Jan 2027).

The order server stops for the day at MAX_LOSS_DAY, but nothing stops a slow slide over weeks. Nine years at the
owner's settings (25 points, 10% stop, trend skip, 1 lot) had falls of more than Rs80,000 from the best point, more than
the app's own money, and nearly all the profit came from 2024.

Tested: once the running result is LEVEL or more under its best since the last pause (known at the close), no picks for
PAUSE sessions, then a fresh start. PAUSE stands in for the owner looking at it and turning the picks on again.
One level, chosen before the run: Rs15,000 (about a fifth of the app's money, five full daily limits).

PASS RULE (fixed before the run; models of star_h30_study.py, each year predicted from earlier years only, 5 seeds):
with PAUSE 60, in at least 4 of 5 seeds and on average, (1) the worst fall is at least 25% smaller and (2) the total
since 2017 is at least 90% of today's; and (3) both also hold on average with PAUSE 20 and with PAUSE 120. Otherwise it
is not added to the server. Costs: Rs120 a pick, the bid-ask gap not included. Rs10,000 and Rs25,000 are shown only.

    INTRADAY_DIR=... STORE_DIR=... OPTLIVE_DIR=... python scripts/star_drop_study.py
"""
import json
import os
import sys

import pandas as pd

LEVEL, SHOWN, PAUSE, OTHER_PAUSES = 15000, (10000, 25000), 60, (20, 120)


def paused(x, level, pause):
    """The day results x with the limit: 0 on paused days. A day's result decides only about the days after it."""
    out, run, best, off = [], 0.0, 0.0, 0
    for v in x:
        if off:
            off -= 1
            out.append(0.0)
            continue
        out.append(float(v))
        run += float(v)
        best = max(best, run)
        if best - run >= level:
            off, run, best = pause, 0.0, 0.0
    return pd.Series(out, index=x.index)


def fall(x):
    """The deepest fall from the best running total (Rs, as a positive number)."""
    c = x.cumsum()
    return float((c.cummax().clip(lower=0) - c).max())


def holds(x, y):
    """Conditions 1 and 2 for the limited results y against x: pairs (worst fall, total), or averages of them."""
    return bool(y[0] <= 0.75 * x[0] and y[1] >= 0.9 * x[1])


def main():
    import intraday_data
    import leanfilter_study as lf
    import movesize_study as ms
    import nextcandle_study as ns
    import star_h30_study as h
    import star_min3_study as m3
    import star_stop_study as ss
    optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
    nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
    prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
    cal = lf.calibrate(optlive)
    b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
    df = lf.trend_inputs(ms.add_size(ns.rows(nifty, bank, vix, h=1))).reset_index(drop=True)
    t, preds = h.predict(df, names=("H10",))
    days = sorted(t["d"].unique())
    pairs = lambda y: (fall(y), float(y.sum()))
    rows = []
    for s in h.SEEDS:
        x = m3.per_day(m3.nine_year(h.chosen(t, preds[("H10", s)]), nifty, b, a, prem / 100), days, h.MIN_PTS)
        r = {"now": pairs(x)}
        for lv, p in [(LEVEL, PAUSE)] + [(LEVEL, p) for p in OTHER_PAUSES] + [(lv, PAUSE) for lv in SHOWN]:
            r[f"{lv}/{p}"] = pairs(paused(x, lv, p))
        rows.append(r)
    avg = {k: tuple(round(sum(r[k][i] for r in rows) / len(rows)) for i in (0, 1)) for k in rows[0]}
    main_key = f"{LEVEL}/{PAUSE}"
    seeds_ok = sum(holds(r["now"], r[main_key]) for r in rows)
    robust = {str(p): holds(avg["now"], avg[f"{LEVEL}/{p}"]) for p in OTHER_PAUSES}
    out = {"days": len(days), "to": str(days[-1]), "fall_and_total": avg, "seeds_ok": f"{seeds_ok} of {len(rows)}",
           "average_ok": holds(avg["now"], avg[main_key]), "other_pauses_ok": robust}
    out["pass"] = bool(seeds_ok >= 4 and out["average_ok"] and all(robust.values()))
    print("STUDY stardrop " + json.dumps(out), flush=True)


if __name__ == "__main__":
    sys.exit(main())
