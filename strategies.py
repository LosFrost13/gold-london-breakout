"""
Object-oriented interface to the research engine.

Every strategy family tested in this project is a subclass of `Strategy`. A subclass says
which bars it trades on (`build_bars`) and how it turns them into entry signals
(`generate_signals`). The shared, bar-by-bar execution engine in `strategy.run_engine` does
the rest, so the same rules for fills, stops, costs and financing apply to every family.

    Strategy (abstract)
    ├── HourlyStrategy                  1H bars + daily trend (build_hourly)
    │   ├── PullbackStrategy
    │   ├── AsiaBreakoutStrategy
    │   ├── PrevDayBreakoutStrategy
    │   └── PrevDaySweepStrategy
    └── IntradayStrategy                15m bars + higher-timeframe bias (build_ltf)
        ├── SessionBreakoutStrategy     <- the final strategy (London session)
        ├── SessionTrapStrategy
        └── HtfBarBreakoutStrategy

Usage:
    from strategies import make_strategy
    from analysis import FINAL
    result = make_strategy(FINAL).run(m1, start="2023-01-01", end="2026-01-01")
    result.trades, result.stats()

`tests/test_strategies.py` checks that every class produces exactly the same trades as the
original functional entry point `strategy.backtest`, so all published results are unchanged.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pandas as pd

import strategy as st


@dataclass
class BacktestResult:
    """Trades plus the bars and parameters that produced them."""
    trades: pd.DataFrame
    bars: pd.DataFrame
    params: st.Params
    strategy_name: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def n_trades(self) -> int:
        return len(self.trades)

    def stats(self) -> dict:
        """Headline statistics (trades, win rate, average R, t-stat, drawdown...)."""
        return st.stats(self.trades, self.params)

    def r_multiples(self) -> pd.Series:
        if self.trades.empty:
            return pd.Series(dtype=float)
        return self.trades.sort_values("exit_time")["r_multiple"].reset_index(drop=True)


class Strategy(ABC):
    """Base class: bars -> signals -> shared execution engine."""

    #: the value of `Params.family` this class implements
    family: str = ""

    def __init__(self, params: st.Params):
        self.params = params

    # -- what each strategy family must define ------------------------------------------
    @abstractmethod
    def build_bars(self, m1: pd.DataFrame) -> pd.DataFrame:
        """Entry-timeframe bars with every feature the signal needs, known at each bar close."""

    @abstractmethod
    def generate_signals(self, bars: pd.DataFrame) -> pd.DataFrame:
        """DataFrame with `side` (+1 long, -1 short, 0 none) and `stop` per bar."""

    # -- shared behaviour ------------------------------------------------------------------
    def run(self, m1: pd.DataFrame, start=None, end=None) -> BacktestResult:
        bars = self.build_bars(m1)
        sig = self.generate_signals(bars)
        self.validate_signals(sig)
        trades, bars = st.run_engine(m1, bars, sig, self.params, start, end)
        return BacktestResult(trades=trades, bars=bars, params=self.params,
                              strategy_name=type(self).__name__)

    @staticmethod
    def validate_signals(sig: pd.DataFrame) -> None:
        """Guard rails: sides are -1/0/+1 and every signal carries a stop on the losing side."""
        if not set(sig["side"].unique()) <= {-1, 0, 1}:
            raise ValueError("signal sides must be -1, 0 or +1")
        live = sig["side"] != 0
        if sig.loc[live, "stop"].isna().any():
            raise ValueError("every signal needs a stop price")

    def describe(self) -> str:
        doc = (type(self).__doc__ or "").strip().splitlines()
        return f"{type(self).__name__} ({self.family}): {doc[0] if doc else ''}"

    def __repr__(self) -> str:
        return f"{type(self).__name__}(family={self.family!r}, session={self.params.session!r})"


class HourlyStrategy(Strategy, ABC):
    """Families that trade 1H bars with the previous completed daily candle as trend filter."""

    def build_bars(self, m1):
        return st.build_hourly(m1, self.params)


class IntradayStrategy(Strategy, ABC):
    """Families that trade 15m (entry_tf) bars with a higher-timeframe bias (bias_tf)."""

    def build_bars(self, m1):
        return st.build_ltf(m1, self.params)


# ---------------------------------------------------------------------------- 1H families
class PullbackStrategy(HourlyStrategy):
    """Trend pullback: RSI dip against the daily trend, entry on resumption."""
    family = "pullback"

    def generate_signals(self, bars):
        return st.sig_pullback(bars, self.params)


class AsiaBreakoutStrategy(HourlyStrategy):
    """London breakout of the Asian range on 1H closes, with the daily trend."""
    family = "asia_breakout"

    def generate_signals(self, bars):
        return st.sig_asia_breakout(bars, self.params)


class PrevDayBreakoutStrategy(HourlyStrategy):
    """Previous-day high / low breakout with the daily trend."""
    family = "pdh_breakout"

    def generate_signals(self, bars):
        return st.sig_pdh_breakout(bars, self.params)


class PrevDaySweepStrategy(HourlyStrategy):
    """Sweep of the previous day's extreme followed by a 1H change of character."""
    family = "pd_sweep"

    def generate_signals(self, bars):
        return st.sig_pd_sweep(bars, self.params)


# ---------------------------------------------------------------------------- 15m families
class SessionBreakoutStrategy(IntradayStrategy):
    """First 15m close beyond the session opening range, in the daily trend (final strategy)."""
    family = "session_breakout"

    def generate_signals(self, bars):
        return st.sig_asia_breakout_15m(bars, self.params)


class SessionTrapStrategy(IntradayStrategy):
    """Liquidity trap: sweep of the session range, then a 15m close back inside it."""
    family = "session_trap"

    def generate_signals(self, bars):
        return st.sig_asia_trap_15m(bars, self.params)


class HtfBarBreakoutStrategy(IntradayStrategy):
    """First 15m close beyond the previous completed higher-timeframe candle."""
    family = "htf_bar_breakout"

    def generate_signals(self, bars):
        return st.sig_htf_bar_breakout(bars, self.params)


# ---------------------------------------------------------------------------- registry
REGISTRY: dict[str, type[Strategy]] = {
    cls.family: cls for cls in [
        PullbackStrategy, AsiaBreakoutStrategy, PrevDayBreakoutStrategy, PrevDaySweepStrategy,
        SessionBreakoutStrategy, SessionTrapStrategy, HtfBarBreakoutStrategy]
}
# legacy family names used during the research phase
REGISTRY["asia_breakout_15m"] = SessionBreakoutStrategy
REGISTRY["asia_trap_15m"] = SessionTrapStrategy


def make_strategy(params: st.Params) -> Strategy:
    """Factory: the Strategy subclass for `params.family`."""
    try:
        return REGISTRY[params.family](params)
    except KeyError:
        raise ValueError(f"unknown strategy family {params.family!r}; "
                         f"choose from {sorted(REGISTRY)}") from None
