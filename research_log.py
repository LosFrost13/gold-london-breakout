"""
Gold-only research log: every strategy family tested on gold during the project, in order,
with the result that decided the next step. These figures were recorded from the experiment
runs at the time; the engine in strategy.py contains every family, so each can be re-run.
"""
import pandas as pd

LOG = [
    ("1", "Prop-firm rules on daily bars (50 EMA trend, 20 EMA pullback, RSI trigger, ATR stop), GLD ETF",
     "2005–16 / 2017–26", "−0.18R / +0.14R per trade; −0.03R over 121 trades", "No edge after costs"),
    ("2", "Intraday SMC: sweep of Asian or previous-day liquidity, 5m change of character, order-block entry, 4H EMA bias",
     "2023 / Jan 2024–Oct 2026", "+0.21R (32 trades) / −0.08R (78 trades, 37% win)", "Failed on unseen data"),
    ("3", "Four 1H setups: pullback + break of structure, Asian breakout, previous-day breakout, previous-day sweep",
     "2021–23 / 2024–Oct 2026", "Best: previous-day breakout +0.02R / +0.34R", "Kept previous-day breakout"),
    ("3b", "Best possible exit for every 2021–23 entry (sell at the exact high within 5 days)",
     "2021–23", "Average 1.0–1.7R even with perfect hindsight", "A +1.3R/trade target is not realistic"),
    ("4", "12 exit variants: partial vs full position, 1R/1.5R/2R trail, with/without add-ons",
     "2021–23 & 2024–26", "Full position, 1.5R trail: +0.03R / +0.66R", "Adopted (beat baseline in both periods)"),
    ("5", "Allow up to 3 open trades instead of 1",
     "2023–Mar 2026", "~28 → ~59 trades a year; +26% → +62%", "Adopted"),
    ("6", "Timeframes: 4H trend + 15m, 1H trend + 5m, daily trend + 15m entry",
     "2023–Mar 2026", "+0.08R / −0.09R / +0.52R per trade", "Daily trend + 15m entry adopted"),
    ("7", "21 vs 50 EMA; alternative management (breakeven 1.5R, 50% off at 2.5R, 1.5R stop steps)",
     "2023–Mar 2026", "50 EMA + current management best (+0.52R, 43% win)", "Kept 50 EMA and current management"),
    ("8", "Seven 15m setups: previous-day, Asian, London, New York breakouts and liquidity traps",
     "2023–Mar 2026", "London breakout best: +0.63R, 46% win, +96%", "Adopted London breakout"),
    ("9", "Win-rate tweaks: breakeven stop at +0.1R; bank 1/3 at +1R; rising/falling EMA filter",
     "2023–25", "Breakeven +0.1R: 62% win, +0.60R (others cost more or did nothing)", "Adopted breakeven +0.1R"),
    ("10", "Final rules run once on unseen data",
     "Apr–Oct 2026", "37 trades, 54% win, +0.12R, +2.1%", "Edge much smaller than in-sample"),
]

VARIANTS_TRIED = "more than 50"


def table():
    return pd.DataFrame(LOG, columns=["Step", "What was tested on gold", "Period(s)", "Result", "Decision"]).set_index("Step")
