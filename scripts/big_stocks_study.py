"""Experiment mode "bigstocks" (29 Dec 2026, asked by the owner): do NIFTY's 11 heaviest stocks help the Next 10 models,
and what would that do to the F&O picks?

Why: the two models (direction, and the size of the next move) see NIFTY, Bank NIFTY and India VIX prices only. The
heavy stocks move the index, and their traded volume is information the index itself does not have.
Data: 5-minute candles with volume from Kite since 2015 (stock_data.py, the stocks-data branch), joined into the same
10-minute candles as NIFTY's, known when the lean is made. 11 new inputs, equal weight over the stocks that have the
candle (blank, never guessed, when none has):
  lead1, lead30, leadday   the stocks' average move over 10 minutes, 30 minutes and since the open, less NIFTY's own
  up1, upday               the share of the stocks that rose in the last candle, and that are up since the open
  vol                      their volume in the last candle against the same candle's average on the 20 days before (log)
  flow1, flow30            that volume signed by each stock's move, last candle and the last three
  hdfc, rel, icici         HDFC Bank's, Reliance's and ICICI Bank's last 10-minute move less NIFTY's

BASE is today's two models; STOCKS is the same two models with the 11 inputs added to both. Otherwise all as study
starh30: walk-forward by year from 2017, each year from models trained only on the years before it, the direction model
as the average of 5 training seeds, the owner's settings (25+ points, to 14:55, trend skip, 10% stop, 30 minutes, at
most 2 open), options priced from NIFTY's 5-minute candles, Rs a lot a day after costs.

Pass rules, fixed before the run and before any of the stock data was looked at:
  1. PICKS: STOCKS may replace BASE for the * leans only if starh30's five conditions hold (better on average, in both
     halves of the years, since 2022, in at least 70% of the years with a pick, and above zero overall and since 2022).
  2. SIZE: the size model may get the inputs on its own only if its average error is at least 2% smaller than today's
     and smaller in at least 8 of the 10 years.
Reported beside them, not part of the rules: DIR (stock inputs in the direction model only), how often the leans are
right over 10 and 30 minutes, the 90% range of the difference, Kite's real option candles since 4 Nov 2026, how much
the new inputs are used, and the same picks as one lot of NIFTY futures held 30 minutes with no stop (0.04% a round
trip, futures_study). The 11 stocks are today's heavyweights; picking them with hindsight can only flatter STOCKS.
Nothing changes on the server by this study.

Data rule, set after the download and before the run: a stock's day is left out when more than a tenth of its candles
have no volume (Kite's feed was frozen: 0-14 days a stock, in 2015 and on 10 Jul 2017).

RESULT (run 29 Dec 2026 locally on the data branches; 2,461 days, 2017-01-02 to 2026-12-28): NEITHER RULE PASSES.
  1. PICKS, Rs a lot a day: BASE +44.3 (since 2022 +86.9), STOCKS +49.3 (+102.2): +5.0 on average (90% range -17.0 to
     +28.3), halves -13.5 / +22.3, better in 3 of 7 years (need 5). All of the gain is 2025 (-30.5 vs -127.3) and 2024
     (+394.9 vs +376.7); worse in 2021, 2022, 2023 and 2026. DIR: +47.8, 4 of 7 years, fails too.
  2. SIZE: average error 7.840 points vs 7.863, 0.3% smaller (need 2%), 8 of 10 years.
  Right (5 seeds): every lean over 10 minutes 51.3% vs 51.3%; * leans 53.0% vs 53.3%; the picks over 30 minutes 53.2%
    vs 51.6%. The new inputs take 33% of the direction model's splits and add nothing to its 10-minute score: noise.
  Kite's real option candles since 4 Nov (models trained before 2026), average of the seeds: BASE +Rs22,697, STOCKS
    +Rs20,326, DIR +Rs15,888.
  The same picks as one lot of NIFTY futures for 30 minutes, no stop: BASE -Rs79 a day, STOCKS -Rs33, DIR -Rs40; 2025
    -Rs789 / -673 / -765 a day. Futures lose with or without the stocks.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import star_h30_study as h
import star_min3_study as m3
import star_stop_study as ss

BIG = ["lead1", "lead30", "leadday", "up1", "upday", "vol", "flow1", "flow30", "hdfc", "rel", "icici"]
NAMED = {"hdfc": "HDFCBANK", "rel": "RELIANCE", "icici": "ICICIBANK"}
VOL_DAYS, FUT_COST_PCT, LOT = 20, 0.04, 65


def tens(x):
    """One stock's 5-minute candles -> per (d, k): its 10-minute and 30-minute moves, its move since the open, and its
    volume against the same candle on the days before."""
    start = x.index.normalize() + pd.Timedelta(hours=9, minutes=15)
    k = ((x.index - start) / pd.Timedelta(minutes=10)).astype(int)
    g = x.groupby([x.index.date, k]).agg(o=("Open", "first"), c=("Close", "last"), v=("Volume", "sum"), n=("Close", "size"))
    g = g[g["n"] == 2]
    g.index.names = ["d", "k"]
    c, v = g["c"].unstack("k"), g["v"].unstack("k")
    opn = g["o"].unstack("k").get(0)
    usual = v.rolling(VOL_DAYS, min_periods=10).mean().shift(1)
    r1 = c / c.shift(1, axis=1) - 1
    if 0 in c.columns:
        r1[0] = c[0] / opn - 1
    parts = {"r1": r1, "r30": c / c.shift(3, axis=1) - 1, "day": c.div(opn, axis=0) - 1, "rv": (v / usual).where(usual > 0)}
    return pd.DataFrame({n: p.stack() for n, p in parts.items()})


def add_big(df, stocks):
    """df (nextcandle rows) with the BIG columns; stocks: {symbol: 5-minute candles}."""
    t = {s: tens(x) for s, x in stocks.items() if len(x)}
    w = pd.concat(t, names=["s"]).reset_index()
    r30n = df["price"] / df.groupby("d")["price"].shift(3) - 1           # NIFTY's own last three candles
    w["up1"], w["upday"] = (w["r1"] > 0).where(w["r1"].notna()), (w["day"] > 0).where(w["day"].notna())
    w["lrv"] = np.log(w["rv"].where(w["rv"] > 0))
    w["flow"] = np.sign(w["r1"]) * w["rv"]
    m = w.groupby(["d", "k"])[["r1", "r30", "day", "up1", "upday", "lrv", "flow"]].agg(lambda s: s.astype(float).mean())
    m["flow30"] = m["flow"].groupby("d").transform(lambda s: s.rolling(3, min_periods=1).mean())
    out = df.join(m.add_prefix("s_"), on=["d", "k"])
    out["lead1"], out["lead30"] = out["s_r1"] - out["r1"], out["s_r30"] - r30n
    out["leadday"] = out["s_day"] - out["since_open"]
    out["vol"], out["flow1"] = out["s_lrv"], out["s_flow"]
    out["up1"], out["upday"], out["flow30"] = out["s_up1"], out["s_upday"], out["s_flow30"]
    for n, s in NAMED.items():
        one = t[s]["r1"].rename("one") if s in t else None
        out[n] = out.join(one, on=["d", "k"])["one"] - out["r1"] if one is not None else np.nan
    return out.drop(columns=[c for c in out.columns if c.startswith("s_")])


def predict(df, seeds=h.SEEDS, first_year=2017, workers=4):
    """Test rows, {(BASE|STOCKS, seed): DataFrame(pred, star)} and {BASE|STOCKS: expected move in points}."""
    import movesize_study as ms
    import nextcandle_study as ns
    jobs, sets = [], {"BASE": [], "STOCKS": BIG}
    for y in sorted(df["year"].unique()):
        if y < first_year:
            continue
        te, tr = df[df["year"] == y], df[(df["year"] < y) & df["y"].notna()]
        for name, more in sets.items():
            f, z = ns.FEATS + more, ms.SIZE_FEATS + more
            jobs += [(y, name, s, tr[f].values, tr["y"].values, te[f].values, te.index) for s in seeds]
            jobs.append((y, "size " + name, 1, tr[z].values, (tr["size"] / tr["price"]).values, te[z].values, te.index))
    got = {}
    with ProcessPoolExecutor(workers) as ex:
        for name, seed, idx, p, star in ex.map(h._fit, jobs):
            got.setdefault((name, seed), []).append(pd.DataFrame({"pred": p, "star": star}, index=idx))
    got = {k: pd.concat(v) for k, v in got.items()}
    size = {n: got.pop(("size " + n, 1))["pred"] for n in sets}
    t = df.loc[size["BASE"].index]
    return t, got, {n: v * t["price"] for n, v in size.items()}


def size_test(t, size):
    """Rule 2: the average error of the expected move, points."""
    ok = t["y"].notna()
    err = pd.DataFrame({n: (v - t["size"]).abs()[ok] for n, v in size.items()})
    by = err.groupby(t["year"][ok]).mean()
    gain = 1 - err["STOCKS"].mean() / err["BASE"].mean()
    better = int((by["STOCKS"] < by["BASE"]).sum())
    return {"error": {n: round(float(err[n].mean()), 3) for n in err}, "smaller_by_pct": round(float(gain * 100), 2),
            "years_better": f"{better}/{len(by)}", "passes": bool(gain >= 0.02 and better >= 8)}


def futures(c, days):
    """Rs a day: the picks as one lot of NIFTY futures for 30 minutes, no stop, at most 2 open."""
    c = c[c["y30"].notna()]
    rs = (np.sign(c["pred"]) * c["y30"] - FUT_COST_PCT / 100) * c["price"] * LOT
    p = pd.DataFrame({"d": c["d"], "k": c["k"], "size": c["size_pts"], "rs": rs, "hold": m3.HOLD_LEANS})
    return m3.per_day(p, days, h.MIN_PTS)


def used(df):
    """The share of each model's splitting gain that goes to the new inputs, trained on all the years."""
    import lightgbm as lgb
    import leanfilter_study as lf
    import movesize_study as ms
    import nextcandle_study as ns
    tr, out = df[df["y"].notna()], {}
    for name, f, y in (("direction", ns.FEATS + BIG, tr["y"]), ("size", ms.SIZE_FEATS + BIG, tr["size"] / tr["price"])):
        m = lgb.train(lf.PARAMS, lgb.Dataset(tr[f].values, y.clip(y.quantile(0.01), y.quantile(0.99)).values), num_boost_round=300)
        g = pd.Series(m.feature_importance("gain"), index=f)
        g = (g / g.sum() * 100).round(1)
        out[name] = {"new_inputs_pct": round(float(g[BIG].sum()), 1), **g[BIG].sort_values(ascending=False).head(5).to_dict()}
    return out


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import movesize_study as ms
        import nextcandle_study as ns
        import stock_data as sd
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        stocks = {s: sd.load(os.environ.get("STOCKS_DIR", "stocks"), s) for s in sd.SYMBOLS}
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        df = h.add_h30(lf.trend_inputs(ms.add_size(ns.rows(nifty, bank, vix, h=1))), nifty).reset_index(drop=True)
        df = add_big(df, stocks)
        t, preds, size = predict(df)
        days, cache = sorted(t["d"].unique()), {}
        series, fut, info = {}, {}, {}
        for name, d_from, s_from in (("BASE", "BASE", "BASE"), ("STOCKS", "STOCKS", "STOCKS"), ("DIR", "STOCKS", "BASE")):
            tt, per, fper = t.assign(size_pts=size[s_from]), [], []
            for s in h.SEEDS:
                p = preds[(d_from, s)]
                c = h.chosen(tt, p)
                x, f = m3.per_day(m3.nine_year(c, nifty, b, a, prem / 100), days, h.MIN_PTS), futures(c, days)
                per.append(x)
                fper.append(f)
                right = lambda q, col: round(float((np.sign(q["pred"]) == np.sign(q[col]))[q[col].notna() & (q[col] != 0)].mean()), 4)
                al = t.assign(pred=p["pred"], star=p["star"])
                info.setdefault(name, []).append({
                    "seed": s, "leans": int(len(c)), "options_rs_a_day": round(float(x.mean()), 1), "futures_rs_a_day": round(float(f.mean()), 1),
                    "right_10m_all": right(al, "y"), "right_10m_stars": right(al[al["star"]], "y"),
                    "right_30m_picks": right(c, "y30"), "live_real_options": h.live(c, optlive, cache)})
            series[name], fut[name] = pd.concat(per, axis=1).mean(axis=1), pd.concat(fper, axis=1).mean(axis=1)
        yrs = pd.Series([d.year for d in days], index=days)
        res = h.compare(series["STOCKS"], series["BASE"])
        res["range_90"] = h.spread(series["STOCKS"] - series["BASE"])
        by = lambda x: {str(k): round(float(v), 1) for k, v in x.groupby(yrs).mean().items()}
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(days[0]), "to": str(days[-1]), "days": len(days),
               "stock_rows_pct": {str(y): round(float(g.notna().mean() * 100), 1) for y, g in df["lead1"].groupby(df["year"])},
               "rule1_picks": res, "rule2_size": size_test(t, size), "info_DIR": h.compare(series["DIR"], series["BASE"]),
               "options_by_year": {n: by(x) for n, x in series.items()}, "futures_by_year": {n: by(x) for n, x in fut.items()},
               "seeds": info, "inputs_used": used(df)}
        print("STUDY bigstocks " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY bigstocks failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
