"""Indicators and bar construction."""
import numpy as np
import pandas as pd

import strategy as st


def test_resample_ohlc(m1):
    h = st.resample(m1.iloc[:600], "1h")
    first = m1.iloc[:60]
    assert h.iloc[0]["Open"] == first["Open"].iloc[0]
    assert h.iloc[0]["High"] == first["High"].max()
    assert h.iloc[0]["Low"] == first["Low"].min()
    assert h.iloc[0]["Close"] == first["Close"].iloc[-1]


def test_atr_constant_range():
    df = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0},
                      index=pd.date_range("2024-01-01", periods=50, freq="h"))
    assert np.allclose(st.atr(df, 14).iloc[-1], 2.0)


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert st.rsi(up, 14).iloc[-1] > 99
    mixed = pd.Series(100 + np.sin(np.arange(200)))
    r = st.rsi(mixed, 14).dropna()
    assert ((r >= 0) & (r <= 100)).all()
