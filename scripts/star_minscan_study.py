"""Experiment mode "starminscan" (15 Dec 2026, asked by the owner: "rather than guessing 18, 21 and 25, can all the data
give the value?"): AUTO_MIN_SIZE chosen by the data, and checked out of sample.

Every whole value from 12 to 34 points is tried, with the server's limit of 2 open picks (star_min3_study.limit_open)
and its rule (* leans to 14:55, 1 lot two strikes out on real candles, 10% stop inside each candle, 30 minutes).

Choosing the value with the best past result and reading that same result back would flatter it, so the value is
chosen WALK-FORWARD: for each year from 2019, the value whose Rs a lot a DAY was best over all the years before it
(smoothed: the mean of that value and its two neighbours on each side, so one lucky value does not win), then used
for that year, unseen. The out-of-sample result of "choose by data" is compared with the fixed values 18 and 25.

Data, two layers (as studies starmin and starmin3):
  1. Kite's real 5-minute option candles (4 Nov 2026 on): the result of every value, as information (too few days to
     choose on: 23).
  2. Nine years: the * leans as leanfilter_study.walk_forward makes them, priced from NIFTY's 5-minute candles.

Pass rule, fixed before the run. "Choose by data" earns its place only if its out-of-sample Rs a day (2019-2026)
beats BOTH fixed 18 and fixed 25 on average AND since 2022. If it does, the value it picks with all the years to date
(smoothed) is the one to use. If it does not, choosing by data is no better than a fixed value, and the report says
which fixed value did best out of sample.

RESULT (run 15 Dec 2026 locally on the data branches; walk-forward * leans 2017-01-02 to 2026-12-15; b 0.538,
a -0.09, premium 0.852%): DOES NOT PASS: choosing the value by data is no better than a fixed value.
  Walk-forward, out of sample, Rs a lot a day 2019-2026: by data +5.1, fixed 18 -1.6, fixed 25 +48.1; since 2022: by
    data +8.6, fixed 18 -37.9, fixed 25 +83.7. The data's choice wandered year to year (25, 25, 16, 17, 19, 22, 23,
    23): the best past value did not stay best.
  All nine years (smoothed over +-2 points) peak at 24 (+29.6 a day; raw 24 +48.3, 25 +39.0; since 2022 24 +104.9,
    25 +85.2); 23-26 is the plateau, below 21 and above 28 lose. The 23 live days peak at 18 (+Rs36,902; 17-20 all
    +Rs29,500-34,200; 24-25 about +Rs15,400; 27 and up about zero or negative).
  Fixed 25 was the best out of sample; the data's own best over all years is 24, next to it.
"""
import json
import os

import pandas as pd

import star_min3_study as m3
import star_stop_study as ss

GRID = list(range(12, 35))
SMOOTH = 2


def smoothed(scores):
    """{m: mean of scores[m-2..m+2] that exist}."""
    return {m: sum(scores[x] for x in range(m - SMOOTH, m + SMOOTH + 1) if x in scores)
            / len([x for x in range(m - SMOOTH, m + SMOOTH + 1) if x in scores]) for m in scores}


def walk_forward(series, years, first=2019):
    """series: {m: pd.Series Rs a day indexed by date}. Returns per-year chosen value and out-of-sample Rs a day."""
    out = []
    for y in years:
        if y < first:
            continue
        past = {m: float(s[[d.year < y for d in s.index]].mean()) for m, s in series.items()}
        sm = smoothed(past)
        pick = max(sm, key=lambda m: (sm[m], -abs(m - 25)))
        this = {m: float(s[[d.year == y for d in s.index]].mean()) for m, s in series.items()}
        out.append({"year": y, "picked": pick, "oos": this[pick], "fixed18": this[18], "fixed25": this[25]})
    return out


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import nextcandle_study as ns
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        m3.MINS = tuple(GRID)
        l1 = m3.layer1(store, optlive)
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        t = lf.walk_forward(ns.rows(nifty, bank, vix, h=1))
        all_days = sorted(t["d"].unique())
        p = m3.nine_year(t, nifty, b, a, prem / 100)
        series = {m: m3.per_day(p, all_days, m) for m in GRID}
        years = sorted({d.year for d in all_days})
        wf = walk_forward(series, years)
        w = pd.DataFrame(wf)
        recent = w[w["year"] >= 2022]
        res = {"oos_avg": {"by_data": round(float(w["oos"].mean()), 1), "fixed18": round(float(w["fixed18"].mean()), 1),
                           "fixed25": round(float(w["fixed25"].mean()), 1)},
               "since_2022": {"by_data": round(float(recent["oos"].mean()), 1), "fixed18": round(float(recent["fixed18"].mean()), 1),
                              "fixed25": round(float(recent["fixed25"].mean()), 1)}}
        res["passes"] = bool(res["oos_avg"]["by_data"] > max(res["oos_avg"]["fixed18"], res["oos_avg"]["fixed25"])
                             and res["since_2022"]["by_data"] > max(res["since_2022"]["fixed18"], res["since_2022"]["fixed25"]))
        full = smoothed({m: float(s.mean()) for m, s in series.items()})
        since22 = {m: float(s[[d.year >= 2022 for d in s.index]].mean()) for m, s in series.items()}
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(all_days[0]), "to": str(all_days[-1]),
               "walk_forward": [{**x, "oos": round(x["oos"], 1), "fixed18": round(x["fixed18"], 1), "fixed25": round(x["fixed25"], 1)} for x in wf],
               "result": res,
               "value_from_all_years": max(full, key=lambda m: (full[m], -abs(m - 25))),
               "nine_year_rs_a_day": {str(m): round(float(series[m].mean()), 1) for m in GRID},
               "nine_year_smoothed": {str(m): round(v, 1) for m, v in full.items()},
               "since_2022_rs_a_day": {str(m): round(v, 1) for m, v in since22.items()},
               "live_real_candles": {m: {k: v[k] for k in ("picks", "total_rs", "up_days", "down_days")} for m, v in l1.items()}}
        print("STUDY starminscan " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starminscan failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
