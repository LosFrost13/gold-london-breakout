"""The object-oriented interface must reproduce the functional engine exactly."""
from dataclasses import replace

import pandas as pd
import pytest

import strategy as st
from analysis import FINAL
from strategies import (REGISTRY, HourlyStrategy, IntradayStrategy, SessionBreakoutStrategy,
                        Strategy, make_strategy)

FAMILIES = ["session_breakout", "session_trap", "htf_bar_breakout",
            "pullback", "asia_breakout", "pdh_breakout", "pd_sweep"]


def test_factory_returns_final_strategy_class():
    s = make_strategy(FINAL)
    assert isinstance(s, SessionBreakoutStrategy) and isinstance(s, IntradayStrategy)
    assert isinstance(s, Strategy)


def test_hierarchy():
    for fam, cls in REGISTRY.items():
        assert issubclass(cls, (HourlyStrategy, IntradayStrategy))
    with pytest.raises(TypeError):
        Strategy(FINAL)                                    # abstract
    with pytest.raises(ValueError):
        make_strategy(replace(FINAL, family="nope"))


@pytest.mark.parametrize("family", FAMILIES)
def test_oop_matches_functional_engine(m1, family):
    p = replace(FINAL, family=family) if family in ("session_breakout", "session_trap", "htf_bar_breakout") \
        else replace(st.Params(), family=family, session="london")
    old, _ = st.backtest(m1, p)
    new = make_strategy(p).run(m1).trades
    pd.testing.assert_frame_equal(old.reset_index(drop=True), new.reset_index(drop=True))


def test_result_object(m1):
    res = make_strategy(FINAL).run(m1)
    assert res.strategy_name == "SessionBreakoutStrategy"
    assert res.n_trades == len(res.trades)
    if res.n_trades:
        assert "Win rate" in res.stats()


def test_signal_validation():
    bad = pd.DataFrame({"side": [0, 2], "stop": [None, 1.0]})
    with pytest.raises(ValueError):
        Strategy.validate_signals(bad)
