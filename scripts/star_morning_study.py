"""Experiment mode "starmorning" (30 Dec 2026, asked by the owner): three morning rules in place of a fixed 25 points.

Why: the owner asked whether the day's minimum could be set at the start of the day. Choosing the number from past
results (starminscan) and comparing with the usual move at that time of day (starrel) both did worse than a fixed 25.
This asks instead whether some days are not worth trading at all, and whether 25 should grow and shrink with NIFTY.

BASE    the owner's settings: * leans of 25+ points to 14:55, not against a trending day, 10% stop, 30 minutes, at most
        2 open, 1 lot.
VIX     BASE, only on days when India VIX opens above its usual level: the median open of the 250 trading days before.
FIRST20 BASE, only on days when NIFTY's range from 09:15 to 09:35 (high - low, as a share of the open) is above its
        usual one: the median of the 250 trading days before. The first lean comes at 09:35, so it is known in time.
SHARE   BASE with a minimum of 0.10% of NIFTY in place of 25 points (the same at 25,000; 10 points at 10,000).
"Usual" uses only the days before, so nothing is fitted. A day with too little history (under 100 days) is traded.

Models, data and pricing as study starh30's H10: walk-forward by year from 2017, 5 seeds, the average of the 5 judged,
Rs a lot a day after costs from NIFTY's 5-minute candles. The lot (65) and the costs are today's in every year.

Pass rule, fixed before the run. A rule may replace BASE only if, on the nine years, its Rs a day is (a) better than
BASE's on average, (b) better in both halves of the years, (c) better since 2022, (d) better in at least 70% of the
years in which either made a pick, (e) above zero on average and since 2022, and, because three rules are tried at once
and one could win by luck, (f) better on average in at least 4 of the 5 seeds.
Reported beside it, not part of the rule: a 90% range of the difference (whole weeks redrawn), what the skipped days
made, SHARE with each year's points brought to a NIFTY of 25,000, Kite's real option candles since 4 Nov 2026, and
neighbouring levels of each rule. A neighbour that looks better is NOT a result: it was picked after looking.
Nothing changes on the server by this study.

RESULT (run 30 Dec 2026 locally on the data branches; 2,463 days, 2017-01-02 to 2026-12-30; b 0.532, a -0.11, premium
0.812%; average of 5 seeds; no 25-point * lean in 2017-2019): VIX PASSES, narrowly. FIRST20 and SHARE DO NOT PASS.
  Rs a lot a day (since 2022): BASE +37.9 (+74.1), VIX +50.7 (+90.6), FIRST20 +36.4 (+66.8), SHARE -28.4 (-19.3).
  VIX - BASE +12.8 (90% range -5.6 to +32.9), halves +17.4 / +18.9, 5 of 7 years (need 5; 2023 and 2026 worse), all 5
    seeds better. Neighbours: usual at the 30% / 70% point +1.0 / +1.7; VIX over 12, 14, 16, 18: +2.2, +0.6, -0.2, -7.7.
  Kite's real candles since 4 Nov, average of the seeds: BASE +Rs23,252, VIX +22,938, FIRST20 +17,617, SHARE +20,705.
CHECKED AFTER THE RESULT, on VIX (information, the pass rule above was not changed):
  - 3 of the 154 skipped days that had picks make most of the gain (7 Apr 2025, 29 Oct 2021, 20 Sep 2024): without
    them +2.5 a day, without the worst 5 -1.2.
  - It depends on the look-back: median of 60 days +2.2, 125 +2.9, 250 +12.8, 375 +9.8, 500 -1.6; only 250 and 375 pass.
  - The same on/off pattern moved to other dates does as well 3.3% of the time; with three rules tried, about 1 in 10.
  So it is not solid enough to act on by itself. To decide it needs new days: VIX has opened under its usual level only
  since 21 Dec 2026.
"""
import json
import os

import pandas as pd

import star_h30_study as h
import star_min3_study as m3
import star_stop_study as ss

LOOK, LEAST, AT = 250, 100, 25000


def above_usual(x, q=0.5):
    """{date: True when the day's value is above the q-quantile of the LOOK days before it, or too little history}."""
    x = pd.Series(x, dtype=float).dropna().sort_index()
    usual = x.shift(1).rolling(LOOK, min_periods=LEAST).quantile(q)
    return ((x > usual) | usual.isna()).to_dict()


def vix_open(vix):
    return {d: float(g["Open"].iloc[0]) for d, g in vix.items() if len(g)}


def first20(nifty):
    out = {}
    for d, g in nifty.items():
        w = g.between_time("09:15", "09:34")
        if len(w) == 4:
            out[d] = float((w["High"].max() - w["Low"].min()) / w["Open"].iloc[0])
    return out


def as_share(t, pct=0.10):
    """size_pts rescaled so that h.MIN_PTS (25) stands for pct % of NIFTY."""
    return t.assign(size_pts=t["size_pts"] / t["price"] * 100 * h.MIN_PTS / pct)


def keep(c, gate):
    return c[[gate.get(d, True) for d in c["d"]]]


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
        df = lf.trend_inputs(ms.add_size(ns.rows(nifty, bank, vix, h=1))).reset_index(drop=True)
        t, preds = h.predict(df, names=("H10",))
        days, cache = sorted(t["d"].unique()), {}
        yrs = pd.Series([d.year for d in days], index=days)
        level = pd.Series(t.groupby("d")["price"].first()).reindex(days)
        v, f = vix_open(vix), first20(nifty)
        gates = {"VIX": above_usual(v), "FIRST20": above_usual(f)}
        near = {**{f"VIX q{q}": above_usual(v, q) for q in (0.3, 0.7)},
                **{f"VIX {n}+": {d: x >= n for d, x in v.items()} for n in (12, 14, 16, 18)},
                **{f"FIRST20 q{q}": above_usual(f, q) for q in (0.3, 0.7)}}
        shares = {"SHARE": 0.10, **{f"SHARE {p}%": p for p in (0.08, 0.09, 0.11, 0.12)}}
        per, live, picks = {}, {}, {}
        for s in h.SEEDS:
            p = preds[("H10", s)]
            base = h.chosen(t, p)
            sets = {"BASE": base, **{n: keep(base, g) for n, g in {**gates, **near}.items()},
                    **{n: h.chosen(as_share(t, x), p) for n, x in shares.items()}}
            priced = m3.nine_year(base, nifty, b, a, prem / 100)
            for n, c in sets.items():
                q = m3.nine_year(c, nifty, b, a, prem / 100) if n in shares else keep(priced, {**gates, **near}.get(n, {}))
                per.setdefault(n, []).append(m3.per_day(q, days, h.MIN_PTS))
                picks.setdefault(n, []).append(int(sum(len(m3.limit_open(list(zip(g["k"], g["rs"], g["hold"]))))
                                                       for _, g in q.groupby("d"))))
                if n in ("BASE", "VIX", "FIRST20", "SHARE"):
                    live.setdefault(n, []).append(h.live(c, optlive, cache))
                if n in ("BASE", "SHARE"):                        # every year's points at a NIFTY of 25,000, same costs
                    cost, up = ss.COST_PTS * ss.LOT, AT / q["d"].map(level).astype(float)
                    per.setdefault(n + "@25k", []).append(m3.per_day(q.assign(rs=(q["rs"] + cost) * up - cost), days, h.MIN_PTS))
        mean = {n: pd.concat(x, axis=1).mean(axis=1) for n, x in per.items()}
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(days[0]), "to": str(days[-1]), "days": len(days),
               "rs_a_day": {n: {"all": round(float(x.mean()), 1), "since_2022": round(float(x[yrs >= 2022].mean()), 1),
                                "picks_by_seed": picks.get(n)} for n, x in mean.items()},
               "by_year": {n: {str(k): round(float(z), 1) for k, z in mean[n].groupby(yrs).mean().items()}
                           for n in ("BASE", "VIX", "FIRST20", "SHARE")},
               "live_real_by_seed": live, "rules": {}}
        for n in ("VIX", "FIRST20", "SHARE"):
            r = h.compare(mean[n], mean["BASE"])
            seeds = [round(float(x.mean() - y.mean()), 1) for x, y in zip(per[n], per["BASE"])]
            r["seeds_diff"], r["range_90"] = seeds, h.spread(mean[n] - mean["BASE"])
            r["passes"] = bool(r["passes"] and sum(z > 0 for z in seeds) >= 4)
            if n in gates:
                off = pd.Series([not gates[n].get(d, True) for d in days], index=days)
                r["skipped_days"], r["skipped_days_made_rs"] = int(off.sum()), int(mean["BASE"][off].sum())
                r["traded_days_made_rs"] = int(mean["BASE"][~off].sum())
            out["rules"][n] = r
        print("STUDY starmorning " + json.dumps(out, default=str), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starmorning failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
