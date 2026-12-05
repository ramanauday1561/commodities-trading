"""The next 10-minute candle: the model's lean, shown as information next to its tested record (29 Oct 2026).

The user asked for a next-candle prediction to buy a CALL or PUT on. nextcandle_study.py tested it on 11 years: the
model's top-20% calls were right 53.1% of the time but lost about Rs73 a lot a trade after option costs, in every year
from 2017. The user chose to see the lean anyway, as information, always beside that record; it is never a CALL / PUT.
  python scripts/nextcandle.py train <intraday_dir> <out_dir>   nightly: fit on all stored candles, write
                                                               <out_dir>/nextcandle-model.txt and nextcandle-meta.json
  lean(model_dir, now)                                         live.py: the lean after the last finished candle
  python scripts/nextcandle.py replay <intraday_dir> <store_dir|-> <YYYY-MM-DD|last>
                                                               one day replayed as the live runs would have made it
5 Nov 2026: the expected SIZE of the next move (movesize_study.py: its error 10.4% below the best plain baseline, better
in all 10 test years; the candles it ranks in its top 10% moved 2.7-4.3 times its bottom 10%). It passed its rule and
is shown beside each lean, with the usual size at that time of day. The leans on big-move candles still lost after
costs (-Rs87 a lot a trade, 0 of 10 years), so the leans stay information.
"""
import json
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

import nextcandle_study as ns

PARAMS = {"objective": "regression", "learning_rate": 0.03, "num_leaves": 15, "min_data_in_leaf": 400,
          "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 5.0, "verbose": -1, "seed": 1}
RECORD = {"right_pct": 53.1, "rs_per_lot": -73, "years_up": "0 of 10",
          "text": "tested 2017-2026: its most confident calls were right 53% of the time but lost about Rs73 a lot per "
                  "trade after option costs, in every year"}
# Trading every lean, day by day (nextcandle_study.day_record(), run 30 Oct 2026 on 2,371 days, 2017 - 29 Oct 2026):
# the page places each day's score among these, so a bad day reads as the usual result, and a good day as the exception.
DAY_RECORD = {"days": 2371, "from": "2017-01-02", "to": "2026-10-29", "profit_share": 0.105, "avg_rs": -3621,
              "quantiles": {"1": -11923, "5": -8690, "10": -7275, "25": -5333, "50": -3801, "75": -1913, "90": 91,
                            "95": 1705, "99": 6233}}
SIZE_RECORD = {"better_than_baseline_pct": 10.4, "years_better": "10 of 10", "top_vs_bottom": "2.7-4.3x",
               "text": "tested 2017-2026: its error was 10% below the usual size at that time of day, in every year"}
LAST_FULL = "15:15"
# 9 Nov 2026: since 3 Aug 2026 NSE closes F&O stocks with a closing auction: continuous trading stops at 15:15 and
# NIFTY stays where it is until the auction sets the close at 15:30 (the stored 15:15 and 15:20 bars are flat on every
# day since; the 15:25 bar jumps to the close). The 15:15 lean is then about a candle NIFTY cannot move in: a sure
# loss of the costs (Rs120 a lot on the page's pricing; on real option prices 3 of its 4 days lost). The last lean on
# those days is for the 15:05 candle.
# 5 Dec 2026 (SEBI's revised timings, effective 7 Dec 2026): F&O stocks trade normally until 15:30 and the closing
# auction moves to 15:30-15:40, so NIFTY moves in the 15:15 candle again and the 15:15 lean comes back (the 15:25
# candle is still a 5-minute stub, never in the test).
CAS_FROM, CAS_TO, LAST_FULL_CAS = date(2026, 8, 3), date(2026, 12, 7), "15:05"


def last_full(day):
    """The start of the last 10-minute candle a lean is made for on that day."""
    return LAST_FULL_CAS if CAS_FROM <= day < CAS_TO else LAST_FULL
STALE = pd.Timedelta(minutes=6)          # runs come about 40 seconds into each candle; more than 6 minutes in is stale                     # the 15:25 candle is only 5 minutes; it was never in the test, so no lean for it


def train(intra_dir, out_dir, before=None):
    """before: a date; train only on candles of earlier days (replay: the model as it was that morning)."""
    import lightgbm as lgb
    import intraday_data
    df = ns.rows(*(intraday_data.load(intra_dir, k) for k in ("nifty", "banknifty", "vix")))
    if before is not None:
        df = df[df["d"] < before]
    y = df["y"].clip(df["y"].quantile(0.01), df["y"].quantile(0.99))
    m = lgb.train(PARAMS, lgb.Dataset(df[ns.FEATS].values, y.values), num_boost_round=300)
    cut = float(np.quantile(np.abs(m.predict(df[ns.FEATS].values)), 0.8))
    os.makedirs(out_dir, exist_ok=True)
    m.save_model(os.path.join(out_dir, "nextcandle-model.txt"))
    import movesize_study as ms
    sz = ms.add_size(df).dropna(subset=["y"])
    rel = sz["size"] / sz["price"]
    s = lgb.train(PARAMS, lgb.Dataset(sz[ms.SIZE_FEATS].values, rel.clip(rel.quantile(0.01), rel.quantile(0.99)).values),
                  num_boost_round=300)
    s.save_model(os.path.join(out_dir, "nextcandle-size.txt"))
    typical = {str(int(k)): float(v) for k, v in rel.groupby(sz["k"]).mean().items()}       # usual size by candle, as a share
    meta = {"trained_until": str(df["d"].max()), "candles": len(df), "confident_cut": cut, "record": RECORD,
            "day_record": DAY_RECORD, "size_typical": typical, "size_record": SIZE_RECORD}
    json.dump(meta, open(os.path.join(out_dir, "nextcandle-meta.json"), "w"))
    print(f"nextcandle: trained on {len(df)} candles to {meta['trained_until']}", flush=True)
    return meta


def yahoo_days(symbol):
    """The last few days of 5-minute candles as {date: DataFrame} (IST, naive), like intraday_data.load()."""
    import prices
    raw = prices.download(symbol, period="5d", interval="5m", auto_adjust=False, progress=False)
    kite_feed = prices.source_of(raw) == "kite"
    raw.columns = [c[0] if isinstance(c, tuple) else c for c in raw.columns]
    raw = raw.dropna(subset=["Open", "High", "Low", "Close"])
    idx = pd.DatetimeIndex(raw.index)
    raw.index = (idx.tz_localize("UTC") if idx.tz is None else idx).tz_convert("Asia/Kolkata").tz_localize(None)
    raw = raw[(raw.index.time >= pd.Timestamp("09:15").time()) & (raw.index.time <= pd.Timestamp("15:25").time())]
    from intraday_data import drop_frozen
    keep = (lambda g: g) if kite_feed else drop_frozen          # the frozen feed is Yahoo's (kite.py)
    return {d: keep(g[["Open", "High", "Low", "Close"]]) for d, g in raw.groupby(raw.index.date)}


def lean(model_dir, now, get=yahoo_days):
    """{"at", "lean", "pts", "confident", "record"} for the candle after the last finished one today, or None."""
    import lightgbm as lgb
    mp, meta_p = os.path.join(model_dir, "nextcandle-model.txt"), os.path.join(model_dir, "nextcandle-meta.json")
    if not os.path.exists(mp) or not os.path.exists(meta_p):
        return None
    days = {k: get(s) for k, s in (("nifty", "^NSEI"), ("bank", "^NSEBANK"), ("vix", "^INDIAVIX"))}
    today = now.date()
    if today not in days["nifty"]:
        return None
    df = ns.rows(days["nifty"], days["bank"], days["vix"], live=True)
    df = df[df["d"] == today]
    if df.empty:
        return None
    last = df.iloc[-1]
    meta = json.load(open(meta_p))
    p = float(lgb.Booster(model_file=mp).predict(df[ns.FEATS].values[-1:])[0])
    start = pd.Timestamp(today) + pd.Timedelta(hours=9, minutes=15) + pd.Timedelta(minutes=10 * (int(last["k"]) + 1))
    if start.strftime("%H:%M") > last_full(today):
        return None
    # the candle the lean is for must be the one starting now: when the feed has paused (the last full candle is older)
    # or the run is late, that candle is already under way and a lean for it would be stale
    if now.replace(tzinfo=None) - start.to_pydatetime() > STALE:
        return None
    out = {"at": start.strftime("%H:%M"), "lean": "up" if p > 0 else "down", "pts": round(p * float(last["price"]), 1),
           "confident": abs(p) >= meta["confident_cut"], "record": meta["record"]}
    # 1 Dec 2026: how the day is trending when the lean is made (as leanfilter_study.trend_inputs: NIFTY's move since
    # the open, and that move as a share of the distance travelled since the open, in log moves), for the server's
    # optional AUTO_TREND_SKIP (study startrend)
    lr = np.log1p(df["r1"].astype(float))
    path = float(lr.abs().sum() + abs(np.log1p(float(df["since_open"].iloc[0])) - float(lr.iloc[0])))
    so = float(last["since_open"])
    out["since_open"] = round(so * 100, 3)                 # % since the open
    out["er"] = round(abs(float(np.log1p(so))) / path, 3) if path > 0 else 0.0
    out["k"] = int(last["k"])
    sp = os.path.join(model_dir, "nextcandle-size.txt")
    if os.path.exists(sp):                                 # the expected size of the next move (movesize_study.py)
        import movesize_study as ms
        z = ms.add_size(df)
        out["size"] = round(float(lgb.Booster(model_file=sp).predict(z[ms.SIZE_FEATS].values[-1:])[0]) * float(last["price"]), 1)
        t = (meta.get("size_typical") or {}).get(str(int(last["k"])))     # the move from candle k to k+1 (train: by row k)
        out["typical"] = round(t * float(last["price"]), 1) if t else None
    return out


def replay(day, intra_dir, store_dir=None, work=None):
    """One day's leans as the live runs would have made them (2 Nov 2026, after a -Rs11,222 day: a replay by hand
    showed the same lean on 33 of 35 candles, so nothing was broken). The model is trained only on the days before;
    at each candle's start (40 seconds in, as the runs) a lean from the candles known then; each scored on the day's
    stored candles like the page (1 lot of an at-the-money option: half NIFTY's move, about Rs120 a round trip).
    With store_dir: beside what the live page showed that day (live.next_day), and the candles where the two differ."""
    import tempfile
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    import intraday_data
    ist = ZoneInfo("Asia/Kolkata")
    full = {sym: intraday_data.load(intra_dir, name) for sym, name in (("^NSEI", "nifty"), ("^NSEBANK", "banknifty"), ("^INDIAVIX", "vix"))}
    days = sorted(full["^NSEI"])
    day = days[-1] if day in (None, "", "last") else pd.Timestamp(day).date()
    if day not in full["^NSEI"]:
        return None
    work = work or tempfile.mkdtemp()
    meta = train(intra_dir, work, before=day)
    g = full["^NSEI"][day]
    c = ns.tens(g)
    closes = c["Close"].values
    starts = [pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15) + pd.Timedelta(minutes=10 * int(k)) for k in c.index]
    rows = []
    for j in range(1, len(c)):
        st = starts[j]
        if st.strftime("%H:%M") > last_full(day):
            break
        def get(sym, st=st):
            known = {d: x for d, x in full[sym].items() if day - timedelta(days=20) <= d <= day}
            if day in known:
                known[day] = known[day][known[day].index < st]
            return known
        r = lean(work, (st + pd.Timedelta(seconds=40)).to_pydatetime().replace(tzinfo=ist), get=get)
        if not r or r["at"] != st.strftime("%H:%M"):
            continue
        side, move = (1 if r["lean"] == "up" else -1), float(closes[j] - closes[j - 1])
        rows.append({"at": r["at"], "lean": r["lean"], "pts": r["pts"], "confident": bool(r["confident"]),
                     "move": round(move, 2), "right": move * side > 0, "rs": int(round((0.5 * side * move - 1.85) * 65))})
    total = lambda xs: {"leans": len(xs), "right": sum(x["right"] for x in xs), "rs": sum(x["rs"] for x in xs)}
    out = {"day": str(day), "trained_until": meta["trained_until"], "replay": total(rows),
           "confident_only": total([x for x in rows if x["confident"]]), "leans": rows}
    path = os.path.join(store_dir, "live", f"{day}.json") if store_dir else None
    if path and os.path.exists(path):
        import live
        st = json.load(open(path))
        out["live"] = live.next_day(st)
        mine = {x["at"]: x for x in rows}
        theirs = {l["at"]: l["lean"] for l in st.get("leans") or []}
        both = [a for a in mine if a in theirs]
        out["same_lean"] = f"{sum(mine[a]['lean'] == theirs[a] for a in both)} of {len(both)}"
        out["differ"] = [{"at": a, "live": theirs[a], "replay": mine[a]["lean"], "replay_rs": mine[a]["rs"]}
                         for a in both if mine[a]["lean"] != theirs[a]]
    print("STUDY nextreplay " + json.dumps({k: v for k, v in out.items() if k != "leans"}), flush=True)
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["train"]:
        train(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["replay"]:
        replay(sys.argv[4] if len(sys.argv) > 4 else "last", sys.argv[2], None if sys.argv[3] in ("-", "") else sys.argv[3])
