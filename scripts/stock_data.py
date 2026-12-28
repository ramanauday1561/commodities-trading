"""5-minute candles, with volume, of NIFTY's 11 heaviest stocks from Kite Connect (29 Dec 2026, asked by the owner).

Usage: python scripts/stock_data.py update <dir>   (dir = a copy of the stocks-data branch; needs a valid Kite login)
Why: the Next 10 models only see NIFTY, Bank NIFTY and India VIX prices. The heavy stocks move the index, and their
traded volume is information an index does not have (study bigstocks). Prices only: nothing here places an order.
The stocks are the app's own list (results_calendar.HEAVY: today's heavyweights, all in the index since 2015).
Files: <dir>/<SYMBOL>/<YYYY>.csv.gz with datetime (IST, the candle's start), open, high, low, close, volume; session
candles of finished days only. A run starts at the last stored day of each stock and saves year by year, so a stopped
run goes on where it was. Kite adjusts old prices for splits and bonuses: use moves within a day, not price levels.
"""
import glob
import os
import sys
import time as _time
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from results_calendar import HEAVY

IST = ZoneInfo("Asia/Kolkata")
START = date(2015, 1, 1)
SYMBOLS = [t[:-3] for t in HEAVY]                                  # "HDFCBANK.NS" -> "HDFCBANK"
COLS = ["datetime", "open", "high", "low", "close", "volume"]


def last_day(d, sym):
    files = sorted(glob.glob(os.path.join(d, sym, "*.csv.gz")))
    if not files:
        return None
    return date.fromisoformat(pd.read_csv(files[-1], usecols=["datetime"])["datetime"].iloc[-1][:10])


def save(d, sym, rows):
    """Add Kite's rows to the stock's year files (a stored candle is replaced by the new one); returns the days."""
    df = pd.DataFrame([(t.replace(tzinfo=None), *x) for t, *x in rows], columns=COLS)
    t = df["datetime"].dt.time
    df = df[(t >= time(9, 15)) & (t <= time(15, 25))]
    os.makedirs(os.path.join(d, sym), exist_ok=True)
    for year, g in df.groupby(df["datetime"].dt.year):
        path = os.path.join(d, sym, f"{year}.csv.gz")
        if os.path.exists(path):
            g = pd.concat([pd.read_csv(path, parse_dates=["datetime"]), g])
        g = g.drop_duplicates("datetime", keep="last").sort_values("datetime")
        g.to_csv(path, index=False, date_format="%Y-%m-%d %H:%M", compression={"method": "gzip", "mtime": 0})
    return int(df["datetime"].dt.date.nunique())


def update(d, now=None, history=None, instruments=None, pause=2):
    """{symbol: days added}; history(token, start, end) -> [(IST start, o, h, l, c, volume)]."""
    import kite
    now = now or datetime.now(IST)
    if history is None:
        s = kite.session()
        if not s:
            print("stock data: no Kite login", flush=True)
            return None
        history = lambda token, a, b: kite.history(s[0], s[1], token, "5minute", a, b)
    rows = (instruments or (lambda: kite.instruments("NSE")))()
    tokens = {r["tradingsymbol"]: int(r["instrument_token"]) for r in rows if r.get("instrument_type") == "EQ" and r["tradingsymbol"] in SYMBOLS}
    end = now.date() if now.time() >= time(15, 45) else now.date() - timedelta(days=1)          # finished days only
    out = {}
    for sym in SYMBOLS:
        if sym not in tokens:
            print(f"stock data: {sym} is not in Kite's list", flush=True)
            continue
        have = last_day(d, sym)
        a, n = (have + timedelta(days=1) if have else START), 0
        while a <= end:
            b = min(date(a.year, 12, 31), end)
            for tries in (1, 2, 3):
                try:
                    got = history(tokens[sym], datetime.combine(a, time(0, 0)), datetime.combine(b, time(23, 59, 59)))
                    break
                except Exception as e:
                    print(f"stock data: {sym} {a.year}, try {tries}: {e}", flush=True)
                    got = None
                    _time.sleep(pause * tries)
            if got is None:
                break                                               # no hole: the next run starts again from here
            n += save(d, sym, got) if got else 0
            a = b + timedelta(days=1)
        out[sym] = n
        print(f"stock data: {sym} +{n} days, to {last_day(d, sym)}", flush=True)
    return out


def load(d, sym, max_frozen=0.1):
    """The stock's candles as Open, High, Low, Close, Volume by datetime (IST, naive), without the days Kite's feed was
    frozen: more than a tenth of the candles with no volume (24 Apr 2015: Infosys stands at 2,044 all day, from 509)."""
    files = sorted(glob.glob(os.path.join(d, sym, "*.csv.gz")))
    if not files:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"], dtype=float)
    df = pd.concat([pd.read_csv(f, parse_dates=["datetime"]) for f in files]).set_index("datetime")
    day = df.index.normalize()
    df = df[(df["volume"] == 0).groupby(day).transform("mean") <= max_frozen]
    return df.rename(columns=str.capitalize)


if __name__ == "__main__":
    if sys.argv[1:2] == ["update"]:
        update(sys.argv[2])
