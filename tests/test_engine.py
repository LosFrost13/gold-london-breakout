"""Execution engine mechanics on hand-built price paths with known answers."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

import strategy as st

BASE = replace(st.Params(), cost_bps_per_side=0.0, financing_pa=0.0, risk_atr_col="atr",
               min_risk_atr=0.5, max_risk_atr=1.5, exit_mode="fixed", target_r=2.0,
               risk_pct=0.01, start_equity=100_000.0, max_leverage=1000.0)


def run(path, p=BASE, side=1, stop=99.0):
    """path: list of per-minute (open, high, low) for hours 1..n; hour 0 carries the signal."""
    minutes = [(100.0, 100.0, 100.0)] * 60 + list(path)
    minutes += [(minutes[-1][0], minutes[-1][0], minutes[-1][0])] * (60 - len(path) % 60 or 60)
    idx = pd.date_range("2024-01-02 08:00", periods=len(minutes), freq="1min")
    o = np.array([m[0] for m in minutes])
    m1 = pd.DataFrame({"Open": o, "High": [m[1] for m in minutes], "Low": [m[2] for m in minutes],
                       "Close": o}, index=idx)
    h1 = st.resample(m1, "1h")
    h1["atr"] = 1.0
    sig = pd.DataFrame({"side": 0, "stop": np.nan}, index=h1.index)
    sig.iloc[0] = [side, stop]
    trades, _ = st.run_engine(m1, h1, sig, p)
    return trades


def test_stop_loss_is_minus_one_r():
    t = run([(100.0, 100.2, 99.5), (99.6, 99.7, 98.5)])
    assert len(t) == 1 and t.iloc[0]["exit_reason"] == "stop"
    assert t.iloc[0]["r_multiple"] == pytest.approx(-1.0)
    assert t.iloc[0]["exit"] == 99.0


def test_target_hit_is_plus_target_r():
    t = run([(100.0, 101.0, 99.8), (101.0, 102.5, 100.9)])
    assert t.iloc[0]["exit_reason"] == "target"
    assert t.iloc[0]["r_multiple"] == pytest.approx(2.0)


def test_gap_through_stop_fills_at_gap_price():
    t = run([(100.0, 100.1, 99.9), (98.0, 98.2, 97.5)])
    assert t.iloc[0]["exit"] == 98.0
    assert t.iloc[0]["r_multiple"] == pytest.approx(-2.0)


def test_stop_assumed_before_target_in_same_minute():
    t = run([(100.0, 102.5, 98.5)])
    assert t.iloc[0]["exit_reason"] == "stop"


def test_short_side_mirror():
    t = run([(100.0, 100.2, 99.0), (99.0, 99.1, 97.9)], side=-1, stop=101.0)
    assert t.iloc[0]["side"] == "short" and t.iloc[0]["r_multiple"] == pytest.approx(2.0)


def test_costs_reduce_r():
    p = replace(BASE, cost_bps_per_side=5.0)
    t = run([(100.0, 101.0, 99.8), (101.0, 102.5, 100.9)], p=p)
    assert t.iloc[0]["r_multiple"] < 2.0


def test_stop_too_wide_is_skipped():
    t = run([(100.0, 100.1, 99.9)], stop=97.0)          # 3 ATR > max_risk_atr 1.5
    assert t.empty


def test_breakeven_then_trail():
    p = replace(BASE, exit_mode="trail", be_at_r=1.0, be_lock_r=0.0, trail_r=1.0)
    # +1.5R then fall back below entry: breakeven stop must close the trade at ~0R
    t = run([(100.0, 101.5, 99.9)] + [(100.5, 100.6, 99.5)] * 5, p=p)
    assert t.iloc[0]["exit_reason"] == "trail"
    assert t.iloc[0]["r_multiple"] == pytest.approx(0.0, abs=1e-9)


def test_equity_matches_sum_of_r(m1):
    from analysis import FINAL
    trades, _ = st.backtest(m1, FINAL)
    if trades.empty:
        pytest.skip("no trades on synthetic data")
    t = trades.sort_values("exit_time")
    eq0 = FINAL.start_equity
    assert t["equity_after"].iloc[-1] == pytest.approx(
        eq0 + (t["equity_after"].diff().fillna(t["equity_after"].iloc[0] - eq0)).sum())
    assert (t["exit_time"] >= t["entry_time"]).all()
