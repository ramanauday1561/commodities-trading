"""Experiment mode "starrbi" (16 Dec 2026, asked by the owner: "backtest RBI days"): should the automatic * picks
stand aside on the day the RBI announces a monetary policy decision?

Unlike the Fed, the RBI announces during NIFTY's session: the Governor's statement at 10:00 IST on the decision day
(the last day of the MPC meeting) in every meeting from 2021 on. The 09:15 signal does not treat these days apart.

Variants tested (fixed before the run), each against the server's rule as it runs since 15 Dec 2026 (orders_server.Auto:
* leans of 18+ points expected, entries until 14:55, the next expiry, 1 lot, 10% stop, out after 30 minutes or at 15:15):
  DAY       no * pick at all on an RBI decision day
  ANNOUNCE  no * pick from the 09:55 to the 10:45 lean (the hour around the 10:00 statement) on that day
  MORNING   no * pick from the 09:25 lean to the 10:45 lean (before the statement and the hour after it)
Data: the MPC decision dates below, read on 16 Dec 2026 from rbi.org.in (Scripts/AnnualPolicy.aspx, the date each
"Resolution of the Monetary Policy Committee" was published; off-cycle meetings 27 Mar 2020, 22 May 2020, 4 May 2022
included); the * leans as leanfilter_study.walk_forward makes them, priced from NIFTY's 5-minute candles with the stop
inside each candle (star_stop_study.path_pick), premium and b, a from Kite's quotes, as study starfed. Kite's real
option candles (4 Nov 2026 on) hold one RBI day (4 Dec 2026), too few for a real-candle layer.

Pass rule, fixed before the run (as starfed). A variant passes only if, over 2021-2026, (1) the picks it skips lose
money on average after costs, and (2) the rule with the skip earns more Rs a lot a DAY than the server's rule on average,
since 2022, and in at least 4 of the 6 years. A pass goes to the owner as an optional switch; nothing changes otherwise.
RESULT (run 16 Dec 2026 locally on the data branches; 37 RBI decision days, 2021-01-01 to 2026-12-16; b 0.537,
a -0.09, premium 0.845%): NO VARIANT PASSES. RBI days were BETTER than other days, not worse.
  Server rule (18+ points), 2021-2026: 4,590 picks, -Rs13 a pick; on RBI days 97 picks, +Rs133 a pick (49 won); on
  other days -Rs16.
  DAY (skip the whole day): would skip +Rs12,893 of picks; Rs a day -8.8 worse, -12.3 since 2022, better in 2 of 6 years
    (by year the skipped picks made: 2021 -2,154, 2022 +2,901, 2023 +867, 2024 +5,641, 2025 -241, 2026 +5,877).
  ANNOUNCE (09:55-10:45): skips 10 picks, +Rs495 a pick; -3.4 a day, better in 2 of 6 years.
  MORNING (09:25-10:45): skips 20 picks, +Rs297 a pick; -4.0 a day, better in 2 of 6 years.
  Standing aside on RBI days would have cost money. The server is unchanged.
"""
import json
import os
from datetime import date

import pandas as pd

import star_stop_study as ss

MIN_SIZE = 18.0                                  # AUTO_MIN_SIZE since 15 Dec 2026
VARIANTS = {"DAY": (0, 99), "ANNOUNCE": (3, 8), "MORNING": (0, 8)}   # lean k: 0 = 09:25, 3 = 09:55, 8 = 10:45
RBI = [date.fromisoformat(x) for x in [
    "2016-10-04", "2016-12-07", "2017-02-08", "2017-04-06", "2017-06-07", "2017-08-02", "2017-10-04", "2017-12-06",
    "2018-02-07", "2018-04-05", "2018-06-06", "2018-08-01", "2018-10-05", "2018-12-05", "2019-02-07", "2019-04-04",
    "2019-06-06", "2019-08-07", "2019-10-04", "2019-12-05", "2020-02-06", "2020-03-27", "2020-05-22", "2020-08-06",
    "2020-10-09", "2020-12-04", "2021-02-05", "2021-04-07", "2021-06-04", "2021-08-06", "2021-10-08", "2021-12-08",
    "2022-02-10", "2022-04-08", "2022-05-04", "2022-06-08", "2022-08-05", "2022-09-30", "2022-12-07", "2023-02-08",
    "2023-04-06", "2023-06-08", "2023-08-10", "2023-10-06", "2023-12-08", "2024-02-08", "2024-04-05", "2024-06-07",
    "2024-08-08", "2024-10-09", "2024-12-06", "2025-02-07", "2025-04-09", "2025-06-06", "2025-08-06", "2025-10-01",
    "2025-12-05", "2026-02-06", "2026-04-08", "2026-06-05", "2026-08-05", "2026-10-07", "2026-12-04",
]]


def skip(variant, day, k, rbi):
    lo, hi = VARIANTS[variant]
    return day in rbi and lo <= k <= hi


def picks(t, nifty, b, a, prem_pct, rbi):
    t = t[t["star"] & (t["size_pts"] >= MIN_SIZE) & (t["k"] <= 33) & (t["year"] >= 2021)]
    t = t[~((t["d"] >= ss.CAS_FROM) & (t["k"] >= 35))]
    out = []
    for r in t.itertuples():
        g = nifty.get(r.d)
        w = ss.bars_after(g, r.k) if g is not None else None
        if w is None:
            continue
        side = 1 if r.pred > 0 else -1
        rs = (ss.path_pick(r.price, side, w, prem_pct * r.price, b, a, 0.10) - ss.COST_PTS) * ss.LOT
        row = {"d": r.d, "year": r.year, "k": int(r.k), "rs": rs, "rbi": r.d in rbi}
        row.update({v: skip(v, r.d, int(r.k), rbi) for v in VARIANTS})
        out.append(row)
    return pd.DataFrame(out)


def main():
    try:
        import intraday_data
        import leanfilter_study as lf
        import nextcandle_study as ns
        import star_fed_study as sf
        optlive, store = os.environ.get("OPTLIVE_DIR", "optlive"), os.environ.get("STORE_DIR", "store")
        nifty, bank, vix = (intraday_data.load(os.environ.get("INTRADAY_DIR", "intra"), k) for k in ("nifty", "banknifty", "vix"))
        prem = ss.layer1(store, optlive)["premium_pct_median"] or 0.8
        cal = lf.calibrate(optlive)
        b, a = (cal["b"], cal["a"]) if cal.get("pairs", 0) >= 100 else (0.5, 0.0)
        t = lf.walk_forward(ns.rows(nifty, bank, vix, h=1))
        all_days = sorted(d for d in t["d"].unique() if d.year >= 2021)
        rbi = {d for d in RBI if all_days[0] <= d <= all_days[-1]}
        missing = sorted(str(d) for d in rbi if d not in set(all_days))
        p = picks(t, nifty, b, a, prem / 100, rbi)
        on = p["rbi"]
        out = {"pricing": {"b": b, "a": a, "premium_pct": prem}, "from": str(all_days[0]), "to": str(all_days[-1]),
               "rbi_days": len(rbi), "rbi_days_not_in_data": missing,
               "server_rule": {"picks": int(len(p)), "rs_per_pick": round(float(p["rs"].mean()), 1),
                               "on_rbi_days": {"picks": int(on.sum()),
                                               "rs_per_pick": round(float(p.loc[on, "rs"].mean()), 1) if on.any() else None},
                               "other_days_rs_per_pick": round(float(p.loc[~on, "rs"].mean()), 1)}}
        for v in VARIANTS:
            out[v] = sf.test(p, all_days, v)
        out["passes"] = [v for v in VARIANTS if out[v]["passes"]]
        print("STUDY starrbi " + json.dumps(out), flush=True)
        return out
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"STUDY starrbi failed: {e!r}", flush=True)


if __name__ == "__main__":
    main()
