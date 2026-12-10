"""Charts for the notebook and the report. Reads results/final_trades.csv and the 1-minute data."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

import analysis as an
import strategy as st

FIG = Path(__file__).parent / "figures"
INK, MUTED, GRID = "#1a1a19", "#5f5e5a", "#ebeae6"
BLUE, ORANGE, UP, DOWN, VIOLET = "#2a78d6", "#eb6834", "#1baf7a", "#e34948", "#6250d6"
TINT = {"early": "#f1f0ec", "selection": "#eaf1fb", "q1_2026": "#f4f1fa", "holdout": "#fdf0e8"}
SHORT = {"early": "2021–22", "selection": "2023–25 (selection)", "q1_2026": "Q1 2026", "holdout": "Apr–Oct 2026 (unseen)"}

plt.rcParams.update({
    "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "savefig.facecolor": "#fcfcfb",
    "axes.edgecolor": "#d6d5d0", "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.axisbelow": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "legend.frameon": False, "savefig.dpi": 180, "savefig.bbox": "tight",
})


def trades():
    return pd.read_csv(an.OUT / "final_trades.csv", parse_dates=["entry_time", "exit_time"]).sort_values("exit_time")


def _shade(ax, label_y=None):
    for k, (a, b, _) in an.PERIODS.items():
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color=TINT[k], zorder=0, lw=0)
        if label_y is not None:
            ax.text(pd.Timestamp(a) + pd.Timedelta(days=8), label_y, SHORT[k], fontsize=7.5, color=MUTED, va="top")


def equity_chart(t, risk=0.005):
    eq = 100 * np.cumprod(1 + risk * t.r_multiple.to_numpy())
    x = np.r_[pd.Timestamp("2021-03-01"), t.exit_time]
    y = np.r_[100, eq]
    dd = y / np.maximum.accumulate(y) - 1
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    _shade(a1); _shade(a2)
    a1.step(x, y, where="post", color=BLUE, lw=1.6)
    a1.axhline(100, color=MUTED, lw=0.8)
    a1.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v:,.0f}k"))
    a1.set_title(f"Gold London breakout: equity, $100k start, 0.5% risk per trade ({len(t)} trades)")
    lo_, hi_ = a1.get_ylim()
    for k, (a, b, _) in an.PERIODS.items():                         # labels along the empty bottom edge
        y = lo_ + (0.09 if k == "holdout" else 0.02) * (hi_ - lo_)
        a1.text(pd.Timestamp(a) + pd.Timedelta(days=8), y, SHORT[k], fontsize=7.5, color=MUTED, va="bottom")
    a2.fill_between(x, dd, 0, step="post", color=BLUE, alpha=0.25, lw=0)
    a2.step(x, dd, where="post", color=BLUE, lw=1)
    a2.axhline(-0.10, color=ORANGE, lw=1, ls="--")
    a2.text(x[0] + pd.Timedelta(days=8), -0.10, "prop-firm 10% limit", color=ORANGE, fontsize=7.5, va="bottom")
    a2.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    a2.set_title("Drawdown from peak (closed trades)")
    a2.set_xlim(pd.Timestamp("2021-03-01"), pd.Timestamp("2026-11-01"))
    fig.tight_layout(); fig.savefig(FIG / "equity.png"); plt.close(fig)


def yearly_and_r_chart(t, by_year):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.3))
    yrs = list(by_year)
    vals = [by_year[y]["return"] for y in yrs]
    labels = [str(y) if y != 2026 else "2026\n(to 23 Oct)" for y in yrs]
    a1.bar(labels, vals, color=[BLUE if v >= 0 else ORANGE for v in vals], width=0.65)
    a1.axhline(0, color=MUTED, lw=0.8)
    a1.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    for i, (v, y) in enumerate(zip(vals, yrs)):
        a1.text(i, v + (0.008 if v >= 0 else -0.008), f"{v:+.1%}", ha="center", va="bottom" if v >= 0 else "top", fontsize=8, color=INK)
    a1.set_ylim(min(vals) - 0.06, max(vals) + 0.06)
    a1.set_title("Return by calendar year (0.5% risk)")
    r = t.r_multiple.clip(-1.5, 8)
    bins = np.r_[-1.5, -1.2, -0.8, -0.2, 0, 0.2, 1, 2, 3, 4, 5, 6, 7, 8.01]
    counts, edges = np.histogram(r, bins=bins)
    lab = ["≤−1.2", "−1.2 to −0.8", "−0.8 to −0.2", "−0.2 to 0", "0 to 0.2", "0.2–1", "1–2", "2–3", "3–4", "4–5", "5–6", "6–7", "7+"]
    a2.bar(range(len(counts)), counts, color=[ORANGE if e < 0 else BLUE for e in edges[:-1]], width=0.75)
    a2.set_xticks(range(len(counts)), lab, rotation=45, ha="right", fontsize=7)
    a2.set_title("Trade results in R (all trades)")
    a2.set_ylabel("Trades")
    fig.tight_layout(); fig.savefig(FIG / "yearly_and_r.png"); plt.close(fig)


def example_trades(t, m1):
    """Four trades on 15-minute candles: the entry day with the London range, plus the exit."""
    bars = st.resample(m1, "15min")
    hold = t[t.entry_time >= "2026-04-01"]; sel = t[(t.entry_time >= "2023-01-01") & (t.entry_time < "2026-01-01")]
    picks = [
        ("Unseen 2026, winner", hold[(hold.r_multiple > 1) & (hold.exit_reason != "end of data")].sort_values("r_multiple").iloc[-1]),
        ("Unseen 2026, loser", hold[hold.r_multiple < -0.9].iloc[len(hold[hold.r_multiple < -0.9]) // 2]),
        ("2023–25, breakeven-plus exit", sel[sel.r_multiple.between(0.03, 0.15) & (sel.side == "long")].iloc[5]),
        ("2023–25, big runner", sel[sel.r_multiple.between(4, 8) & (sel.side == "long") & (sel.entry_time >= "2024-01-01")].iloc[0]),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.6))
    for ax, (title, r) in zip(axes.flat, picks):
        day = r.entry_time.tz_localize("UTC").tz_convert("Europe/London").normalize()
        lo_utc = (day + pd.Timedelta(hours=7)).tz_convert("UTC").tz_localize(None)
        hi_utc = lo_utc + pd.Timedelta(hours=12)
        w = bars.loc[lo_utc:hi_utc]
        x = np.arange(len(w)); col = np.where(w.Close >= w.Open, UP, DOWN)
        ax.vlines(x, w.Low, w.High, color=col, lw=0.8)
        ax.bar(x, (w.Close - w.Open).abs().clip(lower=0.05), bottom=np.minimum(w.Open, w.Close), color=col, width=0.7)
        r0 = (day + pd.Timedelta(hours=8)).tz_convert("UTC").tz_localize(None)
        r1 = (day + pd.Timedelta(hours=11)).tz_convert("UTC").tz_localize(None)
        rng = m1.loc[r0:r1 - pd.Timedelta(minutes=1)]
        xi = lambda ts: w.index.get_indexer([ts.floor("15min")], method="nearest")[0]
        ax.add_patch(plt.Rectangle((xi(r0) - 0.5, rng.Low.min()), xi(r1) - xi(r0), rng.High.max() - rng.Low.min(),
                                   color=VIOLET, alpha=0.10, lw=0))
        ax.hlines([rng.High.max(), rng.Low.min()], xi(r0) - 0.5, len(w), color=VIOLET, lw=1)
        s = 1 if r.side == "long" else -1
        risk = abs(r.entry - r.initial_stop)
        ax.axhline(r.initial_stop, color=DOWN, lw=1, ls=":")
        ax.axhline(r.entry + s * risk, color=UP, lw=1, ls=":")
        ei = xi(r.entry_time)
        ax.plot(ei, r.entry, marker="^" if s == 1 else "v", color=BLUE, ms=9, zorder=5)
        ax.text(xi(r0), rng.High.max(), " London range 08–11", fontsize=7, color=VIOLET, va="bottom")
        ax.text(len(w) - 1, r.initial_stop, "stop ", fontsize=7, color=DOWN, ha="right", va="bottom")
        ax.text(len(w) - 1, r.entry + s * risk, "+1R ", fontsize=7, color=UP, ha="right", va="bottom")
        ticks = x[::8]
        ax.set_xticks(ticks, [w.index[i].strftime("%H:%M") for i in ticks], fontsize=7)
        held = f"{r.hours_held / 24:.1f} days" if r.hours_held >= 24 else f"{r.hours_held:.0f} h"
        ax.set_title(f"{title}: {r.side} {r.entry_time:%d %b %Y}, exit {r.exit_time:%d %b} ({held}) {r.r_multiple:+.2f}R",
                     fontsize=8.5)
        ax.set_xlabel("UTC, 15-minute candles on the entry day", fontsize=7.5)
    fig.tight_layout(); fig.savefig(FIG / "example_trades.png"); plt.close(fig)
    return [(title, r) for title, r in picks]


def make_all(res):
    FIG.mkdir(exist_ok=True)
    t = trades()
    equity_chart(t)
    yearly_and_r_chart(t, {int(k): v for k, v in res["final"]["by_year"].items()})
    return example_trades(t, an.load())
