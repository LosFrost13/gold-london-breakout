"""Builds gold_london_breakout.ipynb. Run:  python build_notebook.py && jupyter nbconvert --execute --inplace gold_london_breakout.ipynb"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Gold London-Session Breakout: an Intraday/Short-Swing Backtest (2021 – Oct 2026)

**Author:** Harshit Vijay · Python (pandas, numpy, matplotlib) · 1-minute XAU/USD data

**Timeline:** Strategy research: 20 May – 23 July 2026 · Final backtest and report: November 2026 (data to 23 October 2026)

**Question.** Can a fully rules-based gold strategy, built from the setups I used as a discretionary prop-firm trader (trend bias, session ranges, liquidity, trailing stops), make money after costs, and does it hold up on data it has never seen?

**Answer in one line.** Strong in the period it was selected on (2023–25: 62% win rate, +0.62R per trade, +88% at 0.5% risk), much weaker on unseen data (Apr–Oct 2026: 54% win rate, +0.12R per trade, +2.1%). The gap is the cost of trying more than 50 variants on the same data, and the report says so.

**Files:** `strategy.py` (engine, all strategy families) · `analysis.py` (final rules, runs, statistics) · `figures.py` · `research_log.py` · `verify_trades.py` (independent trade check) · `prepare_data.py` (data build)
""")

code("""
import json, warnings
import pandas as pd
warnings.filterwarnings("ignore")
pd.set_option("display.width", 200); pd.set_option("display.max_colwidth", 120)

import analysis as an, figures, research_log
from IPython.display import Image, display
""")

md("""
## 1. Data
1-minute XAU/USD bars from HistData.com (free), January 2021 – 23 October 2026. HistData timestamps are fixed UTC−5 and are converted to UTC. To rebuild the dataset, download the yearly/monthly `HISTDATA_COM_MT_XAUUSD_M1_*.zip` files, unzip them into one folder and run `python prepare_data.py <folder> XAUUSD`.

All signals are computed on higher-timeframe candles (15-minute and daily), but every order, stop and exit is simulated on the 1-minute bars, so intraday order of highs and lows is respected.
""")
code("""
m1 = an.load()
print(f"{len(m1):,} one-minute bars, {m1.index.min()} to {m1.index.max()} UTC")
m1.groupby(m1.index.year).size().rename("bars per year").to_frame().T
""")

md("""
## 2. The final strategy (frozen)
| Element | Rule |
|---|---|
| Trend bias | Daily candle (22:00–22:00 UTC). Last completed daily close above its 50 EMA: longs only; below: shorts only |
| Range | High and low of 08:00–11:00 **London time** (daylight saving handled) |
| Trigger | First 15-minute close above the range high (long) or below the range low (short), with the previous 15m close still inside; candle must close between 11:00 and 14:00 London time; one per day per direction |
| Entry | Market order at the next 15-minute open; spread + slippage of 1.5 basis points per side |
| Stop | 1 × daily ATR(14) from the signal close; skipped if the fill leaves the stop outside 0.5–1.5 daily ATR |
| Breakeven | At +1R the stop moves to entry **+0.1R** |
| Trail | After that, the stop trails 1.5R behind the best price since entry; no target, no time limit |
| Size | 0.5% of equity at risk per trade; up to 3 trades open at once (max 1.5% open risk); 10× leverage cap |
| Financing | 4% a year on notional while a trade is open |
""")
code("""
{k: v for k, v in an.FINAL.__dict__.items() if k in ["family", "session", "trend_ema", "entry_tf", "be_at_r", "be_lock_r",
 "trail_r", "risk_pct", "max_units", "cost_bps_per_side", "financing_pa"]}
""")

md("""
## 3. How the strategy was found (gold only)
Every step below was tested on gold. Each decision used results that had already been looked at, so by the end the 2021–Mar 2026 data is heavily "used". Only April–October 2026 was kept back and run once (step 10).
""")
code("""
print(f"Variants tried on gold over the project: {research_log.VARIANTS_TRIED}")
research_log.table()
""")

md("## 4. Run the final strategy")
code("""
res, trades = an.run_all()          # writes results/results.json and results/final_trades.csv
labels = {"early": "Mar 2021–Dec 2022", "selection": "2023–2025 (selected here)", "q1_2026": "Jan–Mar 2026 (seen)",
          "holdout": "Apr–Oct 2026 (UNSEEN)"}
def fmt(d):
    pct = lambda v: f"{v:.1%}" if v is not None else "–"
    num = lambda v: f"{v:.2f}" if v is not None else "–"
    return {"Trades": d["trades"], "Win rate": pct(d["win_rate"]), "Avg win (R)": num(d["avg_win_r"]),
            "Avg loss (R)": num(d["avg_loss_r"]), "Avg per trade (R)": num(d["avg_r"]), "Profit factor": num(d["profit_factor"]),
            "t-stat": num(d["t_stat"]), "Return": pct(d["return"]), "Max drawdown": pct(d["max_dd"]),
            "Longs / shorts": f'{d["longs"]} / {d["shorts"]}', "Median hold (days)": num(d["median_hold_days"])}
pd.DataFrame({labels[k]: fmt(v) for k, v in res["final"]["by_period"].items()})
""")

md("### By calendar year")
code("""
pd.DataFrame({y: {"Trades": v["trades"], "Win rate": f'{v["win_rate"]:.0%}', "Avg R": f'{v["avg_r"]:+.2f}',
                  "Return (0.5% risk)": f'{v["return"]:+.1%}'} for y, v in res["final"]["by_year"].items()})
""")

md("## 5. Charts")
code("""
examples = figures.make_all(res)
display(Image("figures/equity.png")); display(Image("figures/yearly_and_r.png")); display(Image("figures/example_trades.png"))
""")
md("""
The right-hand histogram shows how the strategy makes money: about 40% of trades are full −1R losses, a large group closes at about +0.07R (the +0.1R breakeven lock, after costs), and the profit comes from a tail of trades that run 2–8R. The equity curve ends with a small jump because three trades were still open on 23 October 2026 and are valued at the last price.
""")

md("## 6. The unseen test (April – October 2026)")
code("""
h, s = res["final"]["by_period"]["holdout"], res["final"]["by_period"]["selection"]
pd.DataFrame({"2023–25 (selection)": fmt(s), "Apr–Oct 2026 (unseen)": fmt(h)})
""")
md("""
The win rate held (62% → 54%), but the average result per trade fell from +0.62R to +0.12R. With 37 trades the unseen result is not statistically different from zero, and it is about two standard errors below the in-sample figure, which is what over-fitting by repeated selection looks like. Gold also changed character: after peaking near $5,600 in late January 2026 it fell in a choppy way, from about $4,630 at the start of April to about $4,000 by late October, with sharp swings in between. Choppy markets are where this strategy has always been weakest (see 2021–22).
""")

md("## 7. Robustness checks")
code("""
c = res["costs"]
pd.DataFrame({labels[k]: {"Avg R at 1.5 bps (base)": f'{c["1.5"][k]["avg_r"]:+.2f}', "Avg R at 3.0 bps (double)": f'{c["3.0"][k]["avg_r"]:+.2f}',
                          "Return at 1.5 bps": f'{c["1.5"][k]["return"]:+.1%}', "Return at 3.0 bps": f'{c["3.0"][k]["return"]:+.1%}'}
              for k in labels})
""")
code("""
t = trades
cost_r = 2 * an.FINAL.cost_bps_per_side / 1e4 * t.entry / (t.entry - t.initial_stop).abs()
print(f"Average round-trip cost: {cost_r.mean():.3f}R per trade; average financing: {t.financing_r.mean():.3f}R per trade")
print(f"Median stop distance: ${(t.entry - t.initial_stop).abs().median():.0f} (1 daily ATR)")
""")
md("### Breakeven at +0.1R vs exactly 0R (the win-rate change)")
code("""
o, f = res["original"]["by_period"], res["final"]["by_period"]
pd.DataFrame({labels[k]: {"Win rate, BE at 0R": f'{o[k]["win_rate"]:.0%}', "Win rate, BE at +0.1R": f'{f[k]["win_rate"]:.0%}',
                          "Avg R, BE at 0R": f'{o[k]["avg_r"]:+.2f}', "Avg R, BE at +0.1R": f'{f[k]["avg_r"]:+.2f}'} for k in labels})
""")
md("### Same trades at 1% risk per trade")
code("""
pd.DataFrame({labels[k]: {"Return": f'{v["return"]:+.1%}', "Max drawdown": f'{v["max_dd"]:.1%}'} for k, v in res["risk_1pct"].items()})
""")

md("## 8. Independent trade check")
code("""
%run verify_trades.py
""")
md("""
`verify_trades.py` rebuilds the London range, daily EMA and daily ATR from the raw 1-minute data without using the strategy code, and checks 25 trades (20 random, 5 from the unseen period): breakout candle, time window, first break of the day, trend direction, entry price, stop distance and the breakeven lock.
""")

md("""
## 9. Limitations
- **Selection bias.** More than 50 variants were tried on 2021–Mar 2026 gold data. The 2023–25 numbers are the best of many and overstate the edge; the unseen April–October 2026 result (+0.12R per trade) is the better guide, and it is only 37 trades.
- **Regime dependence.** The strategy needs gold to trend. 2021 lost 10% and 2021–22 had a −12.4% drawdown, beyond a 10% prop-firm limit.
- **Concentration.** A minority of 2–8R trades make the profit; missing a few of them removes most of it.
- **Costs and fills.** Spread, slippage and financing are estimates for a retail CFD account. Daily-ATR stops are wide ($23–110), so costs are small (about 0.02R per trade), but real fills around London news can be worse.
- **Data.** One free data vendor (HistData). Equity is measured on closed trades; three trades were still open at the end of the data.
- **Exposure.** Up to three trades can be open at once, so up to 1.5% of equity is at risk at a time.

## 10. Conclusion
A simple, fully mechanical gold strategy (daily trend, London opening range, 15-minute breakout, wide ATR stop, breakeven-plus and a 1.5R trail) produced strong results on the data it was chosen on and a small positive result on data it had never seen. The honest reading: there is probably a modest trend-following edge in gold's London session, much smaller than the in-sample backtest suggests. The next step is forward paper-trading with the rules unchanged.
""")

nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, "gold_london_breakout.ipynb")
print("notebook written")
