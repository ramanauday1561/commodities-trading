"""Experiment mode "starh30" (28 Dec 2026, asked by the owner): should the direction model learn the next 30 minutes
instead of the next 10?

Why: the server buys a * lean and holds the option for 30 minutes, but the model behind the lean is trained on the
next 10-minute candle. In nextcandle_study (HORIZON=3) a model trained on 30 minutes lost 0.27 option points a trade
against 1.12 for the 10-minute one. It was never tried with the 25-point minimum.

The two models, the same in every way but the target (LightGBM, nextcandle.PARAMS, the same 15 inputs, walk-forward by
year from 2017, each year from models trained only on the years before it):
  H10  today's: the next candle's move (10 minutes)
  H30  the move from this candle's close to the close three candles later (30 minutes, same day)
A * is the top 20% of each model's own training predictions, as live. The expected move (size) is today's size model
for both. One training run can be lucky when the edge is this thin, so each model is trained with 5 seeds and judged on
the average of the 5 (Rs a lot a day on each date).

The picks, for both, by the owner's settings: a * lean with 25+ points expected, to 14:55, not against a trending day
(star_trend_study.against), 10% stop inside each 5-minute candle, out after 30 minutes, at most 2 open.

Data and pricing as study starmin3: (1) nine years, the option priced from NIFTY's 5-minute candles (b, a and the
premium from Kite's saved quotes), Rs a lot a day after costs; (2) as information, since 4 Nov 2026, Kite's real option
candles two strikes out, with both models trained on the years before 2026 (too few days to decide on).

Pass rule, fixed before the run. H30 may replace H10 for the * leans only if, on the nine years, its Rs a day is
  (a) better than H10's on average, (b) better in both halves of the years, (c) better since 2022, (d) better in at
  least 70% of the years in which either made a pick, and (e) above zero on average and since 2022.
Reported beside it, not part of the rule: a 90% range for the difference (whole weeks redrawn 2,000 times), each seed
on its own, how often each is right over 30 minutes, and AGREE (H10's picks that H30 points the same way as). AGREE is
information only: if it looks good it needs a study of its own. Nothing changes on the server by this study.

RESULT (run 28 Dec 2026 locally on the data branches; 2,461 days, 2017-01-02 to 2026-12-28; b 0.534, a -0.09, premium
0.82%; average of 5 seeds): DOES NOT PASS.
  Rs a lot a day: H10 +44.3 (since 2022 +86.9), H30 +34.7 (+53.1). H30 - H10: -9.7 on average (90% range -41.7 to
    +20.2), halves +7.5 / -30.2, since 2022 -33.9, better in 4 of 7 years (need 5). No 25-point * lean in 2017-2019.
  H30 is right a little more often over 30 minutes (its picks 52.8% vs 51.6%; all its * leans 53.4% vs 53.0%) but earns
    less: 2024 +179.5 a day vs +376.7. It did better in 2025 (-10.3 vs -127.3).
  Kite's real candles since 4 Nov (models trained before 2026): H10 49-59 picks, +Rs18,482 to +27,565 by seed; H30
    42-53 picks, +Rs3,690 to +10,284.
  AGREE (information): +46.8 a day, +2.5 over H10, second half -1.4: no real difference; not worth a study of its own.
  Two things about today's model: the seed alone moves it between +35.2 and +54.4 a day, and 2024 makes most of its
    result (by year 2020-2026: -15.2, +24.6, +108.5, +37.4, +376.7, -127.3, +40.3).
"""
import csv
import json
import math
import os
import multiprocessing
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import star_grace_study as sg
import star_min3_study as m3
import star_stop_study as ss
from star_trend_study import against

SEEDS, MIN_PTS, LAST_K, LIVE_FROM = (1, 2, 3, 4, 5), 25, 33, "2026-11-04"


def add_h30(df, nifty):
    """y30: the move from row k's close to the close three 10-minute candles later, the same day (NaN when none)."""
    import nextcandle_study as ns
    parts = []
    for d in df["d"].unique():
        c = ns.tens(nifty[d])["Close"]
        parts.append(pd.DataFrame({"d": d, "k": c.index, "y30": (c.reindex(c.index + 3).values / c.values) - 1}))
    return df.merge(pd.concat(parts), on=["d", "k"], how="left")


def _fit(job):
    """One year's predictions: (year, name, test index, prediction, star)."""
    import lightgbm as lgb
    import leanfilter_study as lf
    year, name, seed, xtr, ytr, xte, idx = job
    lo, hi = np.quantile(ytr, [0.01, 0.99])
    m = lgb.train({**lf.PARAMS, "seed": seed, "num_threads": 1}, lgb.Dataset(xtr, np.clip(ytr, lo, hi)), num_boost_round=300)
    p = m.predict(xte)
    return name, seed, idx, p, np.abs(p) >= np.quantile(np.abs(m.predict(xtr)), 0.8)


def pool(workers):
    """Fresh processes ("spawn"), not copies: a copy made after LightGBM has run in this process waits for ever for
    threads it does not have (29 Dec 2026: GitHub's Tests hung for 6 hours once another test had trained a model)."""
    return ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))


def predict(df, seeds=SEEDS, first_year=2017, workers=4, names=("H10", "H30")):
    """df with size_pts, and {(name, seed): DataFrame(pred, star)} on the test rows."""
    import movesize_study as ms
    import nextcandle_study as ns
    jobs = []
    for y in sorted(df["year"].unique()):
        if y < first_year:
            continue
        te = df[df["year"] == y]
        past = df[df["year"] < y]
        for name, col in ((n, {"H10": "y", "H30": "y30"}[n]) for n in names):
            tr = past[past[col].notna()]
            jobs += [(y, name, s, tr[ns.FEATS].values, tr[col].values, te[ns.FEATS].values, te.index) for s in seeds]
        tr = past[past["y"].notna()]
        jobs.append((y, "size", 1, tr[ms.SIZE_FEATS].values, (tr["size"] / tr["price"]).values, te[ms.SIZE_FEATS].values, te.index))
    got = {}
    with pool(workers) as ex:
        for name, seed, idx, p, star in ex.map(_fit, jobs):
            got.setdefault((name, seed), []).append(pd.DataFrame({"pred": p, "star": star}, index=idx))
    got = {k: pd.concat(v) for k, v in got.items()}
    size = got.pop(("size", 1))["pred"]
    t = df.loc[size.index].copy()
    t["size_pts"] = size * t["price"]
    return t, got


def chosen(t, p, other=None):
    """The rows the server would act on (before the 2-open limit); other: keep only those it points the same way as."""
    t = t.assign(pred=p["pred"], star=p["star"])
    t = t[t["star"] & (t["size_pts"] >= MIN_PTS) & (t["k"] <= LAST_K)]
    if other is not None:
        t = t[np.sign(t["pred"]) == np.sign(other["pred"].reindex(t.index))]
    skip = [against(1 if r.pred > 0 else -1, r.since_open, r.er, r.k) for r in t.itertuples()]
    return t[~np.array(skip, dtype=bool)]


def compare(x, y):
    """x (H30) against y (H10), Rs a day by date: the pass rule's conditions."""
    yrs = pd.Series([d.year for d in x.index], index=x.index)
    diff = (x - y).groupby(yrs).mean()
    either = [k for k in diff.index if (x[yrs == k] != 0).any() or (y[yrs == k] != 0).any()]
    diff = diff.reindex(either)
    half, need, rec = len(diff) // 2, math.ceil(0.7 * len(diff)), yrs >= 2022
    r = {"better_avg": round(float((x - y).mean()), 1),
         "halves": [round(float(diff.iloc[:half].mean()), 1), round(float(diff.iloc[half:].mean()), 1)],
         "better_since_2022": round(float((x - y)[rec].mean()), 1),
         "years_better": f"{int((diff > 0).sum())}/{len(diff)} (need {need})",
         "own": [round(float(x.mean()), 1), round(float(x[rec].mean()), 1)],
         "by_year_diff": {str(k): round(float(v), 1) for k, v in diff.items()}}
    r["passes"] = bool(r["better_avg"] > 0 and all(h > 0 for h in r["halves"]) and r["better_since_2022"] > 0
                       and int((diff > 0).sum()) >= need and all(v > 0 for v in r["own"]))
    return r


def spread(z, n=2000, seed=0):
    """The 5% and 95% points of the mean of z (Rs a day), whole weeks redrawn."""
    wk = [f"{d.isocalendar()[0]}-{d.isocalendar()[1]:02d}" for d in z.index]
    g = z.groupby(wk).agg(["sum", "count"]).values
    i = np.random.default_rng(seed).integers(0, len(g), (n, len(g)))
    s = g[i].sum(axis=1)
    return [round(float(v), 1) for v in np.quantile(s[:, 0] / s[:, 1], [0.05, 0.95])]


def live(c, optlive_dir, cache):
    """Rs on Kite's real option candles since 4 Nov 2026 (two strikes out, at most 2 open): (picks, Rs)."""
    got = {}
    for r in c[c["d"].astype(str) >= LIVE_FROM].itertuples():
        day, m = str(r.d), 9 * 60 + 25 + 10 * int(r.k)
        path = os.path.join(optlive_dir, "candles", f"{day}.csv")
        if day not in cache:
            cache[day] = list(csv.DictReader(open(path))) if os.path.exists(path) else []
        x = sg.real_pick(cache[day], day, f"{m // 60:02d}:{m % 60:02d}", "up" if r.pred > 0 else "down", r.price, "10%", 2)
        if x:
            got.setdefault(day, []).append((int(r.k), x["rs"], m3.HOLD_LEANS))
    taken = [rs for v in got.values() for rs in m3.limit_open(v)]
    return len(taken), int(sum(taken))


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import movesize_study as ms
        import nextcandle_study as ns
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        df = add_h30(lf.trend_inputs(ms.add_size(ns.rows(nifty, bank, vix, h=1))), nifty).reset_index(drop=True)
        t, preds = predict(df)
        days, cache = sorted(t["d"].unique()), {}
        series, info = {}, {}
        for name in ("H10", "H30", "AGREE"):
            per = []
            for s in SEEDS:
                p = preds[("H30" if name == "H30" else "H10", s)]
                c = chosen(t, p, preds[("H30", s)] if name == "AGREE" else None)
                x = m3.per_day(m3.nine_year(c, nifty, b, a, prem / 100), days, MIN_PTS)
                per.append(x)
                ok = c[c["y30"].notna() & (c["y30"] != 0)]
                st = t.assign(pred=p["pred"], star=p["star"])
                st = st[st["star"] & st["y30"].notna() & (st["y30"] != 0)]
                info.setdefault(name, []).append({
                    "seed": s, "leans": int(len(c)), "rs_a_day": round(float(x.mean()), 1),
                    "since_2022": round(float(x[[d.year >= 2022 for d in days]].mean()), 1),
                    "right_30m_picks": round(float((np.sign(ok["pred"]) == np.sign(ok["y30"])).mean()), 3),
                    "right_30m_all_stars": round(float((np.sign(st["pred"]) == np.sign(st["y30"])).mean()), 3),
                    "live_real": live(c, optlive, cache)})
            series[name] = pd.concat(per, axis=1).mean(axis=1)
        yrs = pd.Series([d.year for d in days], index=days)
        res = compare(series["H30"], series["H10"])
        res["range_90"] = spread(series["H30"] - series["H10"])
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(days[0]), "to": str(days[-1]), "days": len(days),
               "rs_a_day_by_year": {n: {str(k): round(float(v), 1) for k, v in x.groupby(yrs).mean().items()} for n, x in series.items()},
               "seeds": info, "H30_vs_H10": res, "info_AGREE_vs_H10": compare(series["AGREE"], series["H10"])}
        print("STUDY starh30 " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starh30 failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
