"""
Final strategy definition, backtest runs and statistics for the gold London-breakout project.
Everything in the notebook and the PDF report comes from run_all() -> results/results.json.
"""
import json
from dataclasses import replace, asdict
from pathlib import Path

import numpy as np
import pandas as pd

import strategy as st

DATA = Path(__file__).parent / "data" / "xauusd_m1.parquet"
OUT = Path(__file__).parent / "results"

# ---------------------------------------------------------------------------- final rules (frozen)
FINAL = replace(
    st.Params(),
    family="session_breakout", session="london",       # 08:00-11:00 London-time range, trade 11:00-14:00
    bias_tf="24h", trend_ema=50,                       # daily close vs 50 EMA (22:00 UTC daily close)
    entry_tf="15min",                                  # 15-minute close through the range
    risk_atr_col="atr_htf", min_risk_atr=0.5, max_risk_atr=1.5,   # stop = 1 daily ATR(14)
    exit_mode="trail", be_at_r=1.0, be_lock_r=0.1, trail_r=1.5,   # +1R: stop to +0.1R; then trail 1.5R behind best
    risk_pct=0.005, max_units=3, overlap=True,         # 0.5% risk per trade, up to 3 open
    cost_bps_per_side=1.5, financing_pa=0.04,          # spread+slippage and overnight financing
)
ORIGINAL = replace(FINAL, be_lock_r=0.0)               # same rules, breakeven at exactly 0R

PERIODS = {   # (start, end-exclusive, label)
    "early":     ("2021-03-01", "2023-01-01", "Mar 2021 – Dec 2022 (robustness check, seen)"),
    "selection": ("2023-01-01", "2026-01-01", "2023 – 2025 (strategy selected here)"),
    "q1_2026":   ("2026-01-01", "2026-04-01", "Jan – Mar 2026 (seen during selection)"),
    "holdout":   ("2026-04-01", "2026-11-01", "Apr – Oct 2026 (unseen, run once)"),
}


def load():
    return pd.read_parquet(DATA)


def run(m1, p, start="2021-03-01", end=None):
    t, _ = st.backtest(m1, p, start=start, end=end)
    return t.sort_values("exit_time").reset_index(drop=True)


def summary(t, risk=0.005):
    t = t.sort_values("exit_time")
    r = t["r_multiple"].to_numpy()
    if len(r) == 0:
        return {"trades": 0}
    eq = np.r_[1.0, np.cumprod(1 + risk * r)]
    years = max((t["exit_time"].max() - t["entry_time"].min()).days / 365.25, 1e-9)
    wins, losses = r[r > 0], r[r <= 0]
    losing = (pd.Series(r) <= 0).astype(int)
    return {
        "trades": int(len(r)), "trades_per_year": len(r) / years,
        "win_rate": float((r > 0).mean()),
        "avg_win_r": float(wins.mean()) if len(wins) else None,
        "avg_loss_r": float(losses.mean()) if len(losses) else None,
        "avg_r": float(r.mean()), "median_r": float(np.median(r)), "total_r": float(r.sum()),
        "profit_factor": float(wins.sum() / -losses.sum()) if losses.sum() < 0 else None,
        "t_stat": float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))) if len(r) > 2 else None,
        "return": float(eq[-1] - 1), "cagr": float(eq[-1] ** (1 / years) - 1) if years > 0.5 else None,
        "max_dd": float((eq / np.maximum.accumulate(eq) - 1).min()),
        "best5_share": float(np.sort(r)[-5:].sum() / r.sum()) if r.sum() > 0 else None,
        "longest_losing_streak": int(losing.groupby((pd.Series(r) > 0).cumsum()).sum().max()),
        "median_hold_days": float(t["hours_held"].median() / 24),
        "longs": int((t["side"] == "long").sum()), "shorts": int((t["side"] == "short").sum()),
        "avg_r_long": float(t.loc[t.side == "long", "r_multiple"].mean()) if (t.side == "long").any() else None,
        "avg_r_short": float(t.loc[t.side == "short", "r_multiple"].mean()) if (t.side == "short").any() else None,
    }


def by_period(t, risk=0.005):
    return {k: summary(t[(t.entry_time >= a) & (t.entry_time < b)], risk) for k, (a, b, _) in PERIODS.items()}


def by_year(t, risk=0.005):
    out = {}
    for y, g in t.groupby(t.entry_time.dt.year):
        r = g.sort_values("exit_time").r_multiple.to_numpy()
        out[int(y)] = {"trades": int(len(r)), "win_rate": float((r > 0).mean()), "avg_r": float(r.mean()),
                       "return": float(np.prod(1 + risk * r) - 1)}
    return out


def run_all():
    OUT.mkdir(exist_ok=True)
    m1 = load()
    final, original = run(m1, FINAL), run(m1, ORIGINAL)
    final.to_csv(OUT / "final_trades.csv", index=False)
    res = {
        "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(FINAL).items()},
        "data": {"first": str(m1.index.min()), "last": str(m1.index.max()), "rows": int(len(m1))},
        "periods": {k: v[2] for k, v in PERIODS.items()},
        "final": {"by_period": by_period(final), "by_year": by_year(final), "all": summary(final),
                  "exit_reasons": final.exit_reason.value_counts().to_dict(),
                  "open_at_end": int((final.exit_reason == "end of data").sum())},
        "original": {"by_period": by_period(original), "by_year": by_year(original)},
        "risk_1pct": by_period(final, risk=0.01),
        "costs": {},
    }
    for c in [0.0, 1.5, 3.0]:
        t = run(m1, replace(FINAL, cost_bps_per_side=c))
        res["costs"][str(c)] = {k: {"avg_r": v["avg_r"], "return": v["return"], "win_rate": v["win_rate"]}
                                for k, v in by_period(t).items()}
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    return res, final


if __name__ == "__main__":
    import warnings; warnings.filterwarnings("ignore")
    res, _ = run_all()
    for k, v in res["final"]["by_period"].items():
        print(k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items() if a in
                  ["trades", "win_rate", "avg_r", "return", "max_dd", "t_stat", "profit_factor", "best5_share"]})
    print("years", {y: (v["trades"], round(v["win_rate"], 2), round(v["return"], 3)) for y, v in res["final"]["by_year"].items()})
    print("costs", {c: {k: round(v["avg_r"], 2) for k, v in d.items()} for c, d in res["costs"].items()})
    print("exits", res["final"]["exit_reasons"])
