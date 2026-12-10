"""Every feature and signal at a bar's close must use only data up to that close."""
import numpy as np
import pandas as pd

import strategy as st
from analysis import FINAL


def test_features_unchanged_when_future_is_scrambled(m1):
    cut = m1.index[len(m1) // 2]
    m2 = m1.copy()
    future = m2.index > cut
    rng = np.random.default_rng(1)
    m2.loc[future, ["Open", "High", "Low", "Close"]] *= rng.uniform(0.9, 1.1, (future.sum(), 1))
    a, b = st.build_ltf(m1, FINAL), st.build_ltf(m2, FINAL)
    # bars that closed strictly before the cut
    done = a.index + pd.Timedelta(FINAL.entry_tf) <= cut - pd.Timedelta("1min")
    cols = ["trend", "atr_htf", "london_high", "london_low", "atr"]
    pd.testing.assert_frame_equal(a.loc[done, cols], b.loc[done, cols])
    sa, sb = st.sig_asia_breakout_15m(a, FINAL), st.sig_asia_breakout_15m(b, FINAL)
    pd.testing.assert_frame_equal(sa.loc[done], sb.loc[done])


def test_daily_trend_comes_from_previous_completed_day(m1):
    b = st.build_ltf(m1, FINAL)
    d = st.resample(m1, "24h", offset="22h")
    ema = d["Close"].ewm(span=FINAL.trend_ema, adjust=False).mean()
    trend = np.sign(d["Close"] - ema).where(np.arange(len(d)) >= FINAL.trend_ema, 0)
    # a 15m bar closing during day D (after its 22:00 UTC start) sees the trend of day D-1
    t = b.index[-200]
    close_time = t + pd.Timedelta(FINAL.entry_tf)
    last_done = d.index[d.index + pd.Timedelta("24h") <= close_time][-1]
    assert b.loc[t, "trend"] == trend.loc[last_done]


def test_london_range_only_known_after_it_ends(m1):
    b = st.build_ltf(m1, FINAL)
    utc = b.index.tz_localize("UTC").tz_convert("Europe/London")
    lh = np.asarray(utc.hour + utc.minute / 60)
    in_range = (lh >= 8) & (lh < 11)
    assert b.loc[in_range, "london_high"].isna().all()
