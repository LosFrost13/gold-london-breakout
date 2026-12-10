# Gold London-Session Breakout: Rules-Based Backtest

A fully objective intraday / short-swing strategy on **XAU/USD**, backtested on **2 million 1-minute bars** (Jan 2021 – 23 Oct 2026). It was developed under prop-firm-style risk rules: 0.5% risk per trade, ATR-based stops, a hard drawdown budget. The test design separates the period the strategy was selected on from an untouched holdout.

Author: Harshit Vijay · Strategy research: 20 May – 23 Jul 2026 · Final backtest and report: Nov 2026

![Equity curve](figures/equity.png)

## Results (0.5% risk per trade, after costs and financing)

| Period | Role | Trades | Win rate | Avg R / trade | Profit factor | t-stat | Return | Max DD |
|---|---|---|---|---|---|---|---|---|
| Mar 2021 – Dec 2022 | Robustness check (seen) | 143 | 53% | −0.07R | 0.86 | −0.66 | −5.0% | −12.4% |
| **2023 – 2025** | **Strategy selected here** | **208** | **62%** | **+0.62R** | **2.61** | **4.52** | **+88.5%** | **−5.1%** |
| Jan – Mar 2026 | Seen during selection | 16 | 56% | +0.15R | 1.33 | 0.46 | +1.2% | −1.6% |
| **Apr – Oct 2026** | **Unseen holdout, run once** | **37** | **54%** | **+0.12R** | **1.25** | **0.53** | **+2.1%** | **−3.5%** |

**How to read this honestly:**
* The edge is strong in the period the rules were chosen on (t = 4.5).
* It is positive but much weaker in the unseen holdout. 37 trades are too few to be statistically significant.
* It lost money in 2021–22.

That pattern is typical of a regime-dependent breakout edge. 2023–25 was a strong, trending gold market, and the strategy was long-biased (183 of 208 trades were longs). Every number comes from `results/results.json`. All 404 trades are listed in `results/final_trades.csv`, and each one can be re-checked against the raw 1-minute data with `verify_trades.py`.

![Yearly results and R distribution](figures/yearly_and_r.png)

## The strategy in one paragraph
The strategy trades breakouts on the 15-minute chart during the London session. A daily-timeframe trend filter (50 EMA) sets the bias and an RSI pullback filter times the entry. Stops get an ATR buffer, and trades whose stop is too tight or too wide relative to ATR are rejected. Exits combine a partial take-profit, break-even protection and an ATR trailing stop. Risk is 0.5% of equity per trade, with transaction costs of 1.5 bps per side and overnight financing at 4% a year included. The complete rulebook, pseudo-code and a worked trade are in [`docs/Gold_London_Breakout_Strategy_Spec.pdf`](docs/Gold_London_Breakout_Strategy_Spec.pdf), and the 5-page research report is in [`docs/Gold_London_Breakout_Report.pdf`](docs/Gold_London_Breakout_Report.pdf).

![Example trades](figures/example_trades.png)

## Research process
* **One market, many hypotheses.** `strategy.py` contains every strategy family tried. `research_log.py` records what was tested on gold and why each idea was kept or dropped.
* **Selection period vs holdout.** The rules were frozen on 2023–25 data, then run once on Apr–Oct 2026.
* **Independent verification.** `verify_trades.py` re-derives entries, stops and exits from the raw 1-minute bars rather than trusting the engine.
* **Sensitivity.** Results at 1% risk and at zero costs are also in `results.json`.

## Reproduce
```bash
pip install -r requirements.txt
# 1. Download HistData.com MetaTrader 1-minute XAUUSD files for 2021-2026 and unzip them into one folder
python prepare_data.py <that folder> XAUUSD      # -> data/xauusd_m1.parquet
python analysis.py                               # statistics -> results/
python figures.py                                # charts -> figures/
python verify_trades.py                          # re-check every trade on raw data
jupyter notebook gold_london_breakout.ipynb      # full executed analysis
```
Raw price data is not included because of HistData.com's licence. `prepare_data.py` rebuilds it.

## Files
| File | Purpose |
|---|---|
| `strategy.py` | Backtest engine and every strategy family tried |
| `analysis.py` | Final frozen rules, runs and statistics → `results/` |
| `figures.py` | Charts in `figures/` |
| `research_log.py` | Log of what was tested and why |
| `verify_trades.py` | Independent re-check of trades against raw 1-minute data |
| `prepare_data.py` | Cleans HistData files into a UTC 1-minute dataset |
| `gold_london_breakout.ipynb` | Executed analysis notebook |
| `make_report.py`, `make_strategy_doc.py`, `build_notebook.py`, `docstyle.py` | Generate the PDFs and the notebook |
| `docs/` | Research report and strategy specification |

*Educational research, not investment advice. Past backtested performance does not guarantee future results.*
