"""Experiment mode "starfed" (9 Dec 2026, asked by the owner before the 10 Dec session: "consider the Fed results"):
should the automatic * picks stand aside on the session right after a Fed decision?

The Fed announces at 14:00 ET, after NIFTY's close (00:30 IST): a decision dated d moves the next NSE session after d
(us_events.py, "after_close"). The 09:15 signal already stands aside then (todaycall.skipped_for_us_events); the *
picks do not.

Variants tested (fixed before the run), each against the server's rule as it runs (orders_server.Auto: * leans of
25+ points expected, entries until 14:55, the next expiry, 1 lot, 10% stop, out after 30 minutes or at 15:15):
  DAY     no * pick at all on the session after a Fed decision
  MORNING no * pick from the 09:25 to the 10:15 lean (the first hour) on that session
Data: the scheduled FOMC decision dates (scoreboard events/us-recent.json, from federalreserve.gov, 2021 on), the *
leans as leanfilter_study.walk_forward makes them, priced from NIFTY's 5-minute candles with the stop inside each
candle (star_stop_study.path_pick), premium and b, a from Kite's quotes, as studies startrend and stargrace. Kite's
real option candles (4 Nov 2026 on) hold no session after a Fed decision yet, so there is no real-candle layer.

Pass rule, fixed before the run. A variant passes only if, over 2021-2026, (1) the picks it skips lose money on
average after costs, and (2) the rule with the skip earns more Rs a lot a DAY than the server's rule on average, since
2022, and in at least 4 of the 6 years. A pass goes to the owner as an optional switch; nothing changes otherwise.

RESULT (run 9 Dec 2026 locally on the data branches; 47 sessions after a Fed decision, 2021-01-01 to 2026-12-09;
b 0.538, a -0.10, premium 0.868%): NEITHER VARIANT PASSES.
  Server rule, 2021-2026: 1,568 picks, +Rs50 a pick; on sessions after a Fed decision 41 picks, -Rs65 a pick (17 won);
  on other sessions +Rs53.
  DAY (skip the whole session): skips 41 picks, -Rs2,660 in total; Rs a day +1.8 better on average but -1.7 since 2022,
    better in 3 of 6 years (by year the skipped picks made: 2021 -4,709, 2022 -5,073, 2024 -986, 2025 +704, 2026
    +7,405). MORNING (skip 09:25-10:15): skips only 8 picks, -Rs521 a pick (3 won), +2.9 a day, +3.4 since 2022, but
    better in 3 of 6 years (needs 4).
  Post-Fed sessions were worse on average, but 41 picks (8 in the first hour) are too few, and in 2026 they made money.
  The server is unchanged; the owner can stand aside for a Fed day by hand (AUTO_STAR=practice for the day).
"""
import json
import os
import subprocess
from datetime import date

import pandas as pd

import star_stop_study as ss

MORNING_K = 5                                    # the 10:15 lean (09:25 + 10 x 5 minutes)


def fed_sessions(fomc, sessions):
    """The NSE session right after each Fed decision date (the first session strictly after it)."""
    s = sorted(sessions)
    out = set()
    for d in fomc:
        nxt = next((x for x in s if x > d), None)
        if nxt:
            out.add(nxt)
    return out


def skip(variant, day, k, fed):
    if day not in fed:
        return False
    return True if variant == "DAY" else k <= MORNING_K


def picks(t, nifty, b, a, prem_pct, fed):
    t = t[t["star"] & (t["size_pts"] >= ss.MIN_SIZE) & (t["k"] <= 33) & (t["year"] >= 2021)]
    t = t[~((t["d"] >= ss.CAS_FROM) & (t["k"] >= 35))]
    out = []
    for r in t.itertuples():
        g = nifty.get(r.d)
        w = ss.bars_after(g, r.k) if g is not None else None
        if w is None:
            continue
        side = 1 if r.pred > 0 else -1
        rs = (ss.path_pick(r.price, side, w, prem_pct * r.price, b, a, 0.10) - ss.COST_PTS) * ss.LOT
        out.append({"d": r.d, "year": r.year, "k": int(r.k), "rs": rs, "fed": r.d in fed,
                    "DAY": skip("DAY", r.d, int(r.k), fed), "MORNING": skip("MORNING", r.d, int(r.k), fed)})
    return pd.DataFrame(out)


def test(p, all_days, variant):
    base = p.groupby("d")["rs"].sum().reindex(all_days, fill_value=0.0)
    kept = p[~p[variant]].groupby("d")["rs"].sum().reindex(all_days, fill_value=0.0)
    yrs = pd.Series([d.year for d in all_days], index=all_days)
    diff = (kept - base).groupby(yrs).mean()
    sk = p[p[variant]]
    r = {"skipped": {"picks": int(len(sk)), "rs_per_pick": round(float(sk["rs"].mean()), 1) if len(sk) else None,
                     "won": int((sk["rs"] > 0).sum()), "total_rs": int(round(sk["rs"].sum()))},
         "per_day_better": round(float(kept.mean() - base.mean()), 2),
         "since_2022": round(float(kept[yrs >= 2022].mean() - base[yrs >= 2022].mean()), 2),
         "years_better": f"{int((diff > 0).sum())}/{len(diff)} (need 4)",
         "by_year_skipped_rs": {str(y): int(round(v)) for y, v in sk.groupby("year")["rs"].sum().items()}}
    r["passes"] = bool(len(sk) and r["skipped"]["rs_per_pick"] < 0 and r["per_day_better"] > 0 and r["since_2022"] > 0
                       and int((diff > 0).sum()) >= 4)
    return r


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import nextcandle_study as ns
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        with open(os.path.join(store, "events", "us-recent.json")) as fh:
            fomc = [date.fromisoformat(x) for x in json.load(fh)["fomc"]]
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        t = lf.walk_forward(ns.rows(nifty, bank, vix, h=1))
        all_days = sorted(d for d in t["d"].unique() if d.year >= 2021)
        fed = fed_sessions([d for d in fomc if d <= all_days[-1]], all_days)
        p = picks(t, nifty, b, a, prem / 100, fed)
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(all_days[0]), "to": str(all_days[-1]),
               "fed_sessions": len(fed), "server_rule": {"picks": int(len(p)), "rs_per_pick": round(float(p["rs"].mean()), 1),
               "on_fed_sessions": {"picks": int(p["fed"].sum()), "rs_per_pick": round(float(p.loc[p["fed"], "rs"].mean()), 1)
                                   if p["fed"].any() else None},
               "other_sessions_rs_per_pick": round(float(p.loc[~p["fed"], "rs"].mean()), 1)},
               "DAY": test(p, all_days, "DAY"), "MORNING": test(p, all_days, "MORNING")}
        out["passes"] = [v for v in ("DAY", "MORNING") if out[v]["passes"]]
        print("STUDY starfed " + json.dumps(out), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starfed failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
