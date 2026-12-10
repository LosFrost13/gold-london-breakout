import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def synthetic_gold_m1(days: int = 130, seed: int = 0) -> pd.DataFrame:
    """1-minute XAU/USD-like bars (UTC, Sun 23:00 - Fri 21:59) from a trending random walk
    with higher volatility in the London and New York sessions. Used only to test the
    engine's mechanics; real results come from HistData.com data (see README)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01 00:00", periods=days * 1440, freq="1min")
    wd, hr = idx.dayofweek, idx.hour
    open_mkt = ~((wd == 5) | ((wd == 4) & (hr >= 22)) | ((wd == 6) & (hr < 23)))
    idx = idx[open_mkt]
    h = idx.hour
    vol = np.where((h >= 7) & (h < 17), 0.00045, 0.00020)
    drift = 0.25 / (252 * 1380) * np.sign(np.sin(np.arange(len(idx)) / 60000))   # alternating trends
    lr = rng.normal(drift, vol)
    close = 2000 * np.exp(np.cumsum(lr))
    open_ = np.r_[close[0], close[:-1]]
    wig = np.abs(rng.normal(0, vol * 0.6, len(idx))) * close
    high = np.maximum(open_, close) + wig
    low = np.minimum(open_, close) - wig
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close}, index=idx)


@pytest.fixture(scope="session")
def m1():
    return synthetic_gold_m1()
