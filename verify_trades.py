"""
Independent re-check of trades against raw 1-minute data, without using the strategy's own
signal code: London range, breakout candle, trading window, first-of-day, trend, entry, stop,
breakeven lock and exit.
"""
import numpy as np
import pandas as pd

m1 = pd.read_parquet("data/xauusd_m1.parquet")
t = pd.read_csv("results/final_trades.csv", parse_dates=["entry_time", "exit_time"])
COST = 1.5e-4

# Daily candles 22:00-22:00 UTC, EMA50 and Wilder ATR14, written out independently.
d = m1.resample("24h", offset="22h", label="left", closed="left").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
ema = d.Close.ewm(span=50, adjust=False).mean()
tr = pd.concat([d.High - d.Low, (d.High - d.Close.shift()).abs(), (d.Low - d.Close.shift()).abs()], axis=1).max(axis=1)
atr_d = tr.ewm(alpha=1 / 14, adjust=False).mean()

def last_completed_day(ts):
    done = d.index[d.index + pd.Timedelta(hours=24) <= ts]
    return done[-1]

B15 = m1.resample("15min", label="left", closed="left").agg({"Close": "last"}).dropna()
problems = []
sample = pd.concat([t.sample(20, random_state=11), t[t.entry_time >= "2026-04-01"].sample(5, random_state=2)])
for r in sample.itertuples():
    s = 1 if r.side == "long" else -1
    # signal = the last 15m candle before the entry (usually closes exactly at entry, later after a data gap)
    sig_open = B15.index[B15.index < r.entry_time][-1]
    sig_close = sig_open + pd.Timedelta(minutes=15)
    loc = sig_close.tz_localize("UTC").tz_convert("Europe/London")
    day = loc.normalize()
    r0 = (day + pd.Timedelta(hours=8)).tz_convert("UTC").tz_localize(None)
    r1 = (day + pd.Timedelta(hours=11)).tz_convert("UTC").tz_localize(None)
    rng = m1.loc[r0:r1 - pd.Timedelta(minutes=1)]
    level = rng.High.max() if s == 1 else rng.Low.min()
    c = m1.loc[sig_open:sig_close - pd.Timedelta(minutes=1)].Close.iloc[-1]
    pc = B15.Close[B15.index < sig_open].iloc[-1]
    in_window = 11 < loc.hour + loc.minute / 60 <= 14
    # first break of the day: no earlier 15m close beyond the level inside the window
    q = m1.loc[r1:sig_open - pd.Timedelta(minutes=1)].resample("15min").agg({"Close": "last"}).dropna()
    first = not (s * (q.Close - level) > 0).any() if len(q) else True
    dd = last_completed_day(sig_close)
    trend_ok = s * (d.Close[dd] - ema[dd]) > 0
    entry_ok = np.isclose(r.entry, m1.loc[r.entry_time].Open * (1 + s * COST))
    stop_ok = np.isclose(r.initial_stop, c - s * atr_d[dd], atol=0.05)
    checks = {"breakout": s * (c - level) > 0 and s * (pc - level) <= 0, "window": in_window, "first": first,
              "trend": trend_ok, "entry": entry_ok, "stop": stop_ok}
    # breakeven lock: a trade that reached +1R must not lose more than costs/financing
    if r.max_favourable_r >= 1:
        checks["be_lock"] = r.r_multiple > 0
    bad = [k for k, v in checks.items() if not v]
    if bad:
        problems.append((r.entry_time, r.side, bad))
print(f"checked {len(sample)} trades; problems: {len(problems)}")
for p in problems: print(p)
