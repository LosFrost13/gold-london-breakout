"""Builds the PDF report. Every number comes from results/results.json (written by analysis.run_all)."""
import json
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

import research_log

HERE = Path(__file__).parent
R = json.loads((HERE / "results" / "results.json").read_text())
P, Y, O = R["final"]["by_period"], R["final"]["by_year"], R["original"]["by_period"]
S, H, E, Q = P["selection"], P["holdout"], P["early"], P["q1_2026"]

import pandas as pd
T = pd.read_csv(HERE / "results" / "final_trades.csv", parse_dates=["entry_time", "exit_time"])
STOP_USD = (T.entry - T.initial_stop).abs()
STOP_MED = STOP_USD.median()
STOP_YR = STOP_USD.groupby(T.entry_time.dt.year).median()
COST_R = (2 * R["params"]["cost_bps_per_side"] / 1e4 * T.entry / STOP_USD).mean()
FIN_R = T.financing_r.mean()
FULL_LOSS_SHARE = (T.r_multiple < -0.8).mean()
SCRATCH_R = T.r_multiple[(T.r_multiple > 0) & (T.r_multiple < 0.2)].median()
SHRINK = 1 - H["avg_r"] / S["avg_r"]
KEYS = ["early", "selection", "q1_2026", "holdout"]
WR_LIFT = [R["final"]["by_period"][k]["win_rate"] - R["original"]["by_period"][k]["win_rate"] for k in KEYS]
COST_DROP = [R["costs"]["1.5"][k]["avg_r"] - R["costs"]["3.0"][k]["avg_r"] for k in KEYS]

pct = lambda v, d=1: (f"{v * 100:+.{d}f}%" if v is not None else "–").replace("-", "−")
pctu = lambda v, d=0: (f"{v * 100:.{d}f}%" if v is not None else "–").replace("-", "−")
rr = lambda v: (f"{v:+.2f}R" if v is not None else "–").replace("-", "−")
num = lambda v, d=2: (f"{v:.{d}f}" if v is not None else "–").replace("-", "−")

FD = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("Sans", FD + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Sans-Bold", FD + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Sans-Italic", FD + "DejaVuSans-Oblique.ttf"))
registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-Italic", boldItalic="Sans-Bold")

INK, MUTED, RULE = colors.HexColor("#1a1a19"), colors.HexColor("#5f5e5a"), colors.HexColor("#d6d5d0")
ACCENT, TINT, WARM = colors.HexColor("#2a78d6"), colors.HexColor("#eef3fb"), colors.HexColor("#fdf0e8")
body = ParagraphStyle("body", fontName="Sans", fontSize=9, leading=13, textColor=INK, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.2, textColor=MUTED, spaceAfter=3)
h1 = ParagraphStyle("h1", fontName="Sans-Bold", fontSize=16, leading=20.5, textColor=INK, spaceAfter=3)
sub = ParagraphStyle("sub", parent=body, fontSize=10, leading=13.5, textColor=MUTED, spaceAfter=2)
h2 = ParagraphStyle("h2", fontName="Sans-Bold", fontSize=11.5, leading=15, textColor=INK, spaceBefore=9, spaceAfter=4, keepWithNext=1)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=11, bulletIndent=0, spaceAfter=2.5)
cell = ParagraphStyle("cell", fontName="Sans", fontSize=7.8, leading=10.2, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Sans-Bold")
W = A4[0] - 36 * mm


def table(rows, widths, first_col_bold=True, highlight=(), warm=()):
    data = [[Paragraph(str(c), cellb if i == 0 or (first_col_bold and j == 0) else cell) for j, c in enumerate(row)]
            for i, row in enumerate(rows)]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    st = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("LINEBELOW", (0, 0), (-1, 0), 0.9, INK)]
    st += [("BACKGROUND", (c, 0), (c, -1), TINT) for c in highlight]
    st += [("BACKGROUND", (c, 0), (c, -1), WARM) for c in warm]
    t.setStyle(TableStyle(st))
    return t


def fig(name, width):
    w, h = PILImage.open(HERE / "figures" / f"{name}.png").size
    return Image(str(HERE / "figures" / f"{name}.png"), width=width, height=width * h / w)


def bullets(items):
    return [Paragraph(x, bullet, bulletText="•") for x in items]


story = [
    Paragraph("Trading Gold's London Session: A Rules-Based Breakout Backtest", h1),
    Paragraph("Intraday entries, short-swing exits, tested on 1-minute XAU/USD data, 2021 – October 2026", sub),
    Paragraph("Harshit Vijay · Python (pandas, numpy, matplotlib) · code and notebook available on request", small),
    Paragraph("Strategy research: 20 May – 23 July 2026 · Final backtest and report: November 2026 (data to 23 October 2026)", small),
    Spacer(1, 5),
]
findings = [
    f"<b>In the period it was selected on (2023–25)</b> the strategy made {S['trades']} trades with a {pctu(S['win_rate'])} win rate, "
    f"{rr(S['avg_r'])} per trade and {pct(S['return'])} at 0.5% risk per trade, with a maximum drawdown of {pct(S['max_dd'])}.",
    f"<b>On unseen data (April–October 2026)</b> it made {H['trades']} trades with a {pctu(H['win_rate'])} win rate, {rr(H['avg_r'])} per trade "
    f"and {pct(H['return'])}. Still positive, but the edge per trade shrank by about {SHRINK:.0%}.",
    f"<b>Why the gap:</b> {research_log.VARIANTS_TRIED} variants were tried on gold before the final rules were frozen, so the 2023–25 figures "
    "are the best of many. The unseen result is the better estimate of the real edge.",
    f"<b>Where it struggles:</b> choppy markets. 2021 lost {pct(Y['2021']['return'])} and 2021–22 had a {pct(E['max_dd'])} drawdown, beyond a 10% prop-firm limit.",
    f"<b>Costs are not the problem:</b> with stops of one daily ATR (median ${STOP_MED:.0f}), spread and slippage cost about {COST_R:.2f}R per trade.",
]
box = Table([[[Paragraph("<b>Key findings</b>", body)] + bullets(findings)]], colWidths=[W])
box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TINT), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                         ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT)]))
story += [box]

story += [Paragraph("1. Motivation", h2), Paragraph(
    "I passed a two-phase prop-firm evaluation (FundingPips, April 2026) as a discretionary trader: reading trend, session "
    "ranges and liquidity, and trailing stops by hand. Discretionary results cannot be backtested, so this project asks a narrower question: "
    "<i>if those ideas are written as fixed rules and applied mechanically to five years of 1-minute data, with costs, does anything survive, "
    "and does it hold up on data it has never seen?</i>", body)]

story += [Paragraph("2. The final strategy", h2), table([
    ["Element", "Rule"],
    ["Trend bias", "Daily candle (22:00–22:00 UTC). Last completed daily close above its 50 EMA: longs only; below: shorts only"],
    ["Range", "High and low of 08:00–11:00 London time (daylight saving handled)"],
    ["Trigger", "First 15-minute close above the range high (long) or below the low (short), previous 15m close still inside; "
                "candle closes 11:00–14:00 London time; one per day per direction"],
    ["Entry", "Market order at the next 15-minute open; 1.5 basis points spread + slippage per side"],
    ["Stop", "1 × daily ATR(14) from the signal close"],
    ["Management", "At +1R the stop moves to entry +0.1R; then trails 1.5R behind the best price. No target, no time limit"],
    ["Size", "0.5% of equity at risk per trade; up to 3 trades open (max 1.5% at risk); 4% a year financing while open"],
], [27 * mm, W - 27 * mm])]

story += [Paragraph("3. Data and method", h2)]
story += bullets([
    f"<b>Data.</b> {R['data']['rows']:,} one-minute XAU/USD bars from HistData.com, January 2021 to 23 October 2026, converted to UTC.",
    "<b>Execution.</b> Signals use completed 15-minute and daily candles only. Orders, stops and trailing exits are simulated minute by "
    "minute; when a minute touches the stop, the stop fills first, and gaps through a stop fill at the gap price.",
    "<b>Periods.</b> 2021–22 and 2023–25 were used while searching for the strategy, and Q1 2026 was also seen. "
    "<b>April–October 2026 was held back and run once</b> after the rules were frozen.",
    "<b>Statistics.</b> Results in R (multiples of the initial risk), compounded returns at 0.5% risk, maximum drawdown on closed trades, "
    "and a t-statistic on per-trade R.",
    "<b>Verification.</b> An independent script rebuilt the range, trend and ATR from raw data and re-checked 25 trades; all matched.",
])

story += [Paragraph("4. How the strategy was found", h2), Paragraph(
    "The strategy is the end of a long search on gold. Each step below kept what worked and dropped what didn't, using data already seen, "
    "which is exactly why the final in-sample numbers flatter it.", body)]
log_rows = [["#", "Tested on gold", "Result", "Decision"]] + [[s, w, r, d] for s, w, p_, r, d in research_log.LOG]
story += [table(log_rows, [8 * mm, 70 * mm, 55 * mm, W - 133 * mm], first_col_bold=False)]

story += [Paragraph("5. Results", h2)]
cols = [("early", "Mar 2021–Dec 2022"), ("selection", "2023–25 (selected)"), ("q1_2026", "Q1 2026 (seen)"), ("holdout", "Apr–Oct 2026 (unseen)")]
rows = [["", *[c[1] for c in cols]]]
for lab, key, f in [("Trades", "trades", lambda v: str(v)), ("Win rate", "win_rate", pctu), ("Average win", "avg_win_r", rr),
                    ("Average loss", "avg_loss_r", rr), ("Average per trade", "avg_r", rr), ("Profit factor", "profit_factor", num),
                    ("t-statistic", "t_stat", num), ("Return (0.5% risk)", "return", pct), ("Max drawdown", "max_dd", pct),
                    ("Longs / shorts", None, None), ("Median hold", "median_hold_days", lambda v: f"{v:.1f} days")]:
    if key is None:
        rows.append([lab] + [f"{P[k]['longs']} / {P[k]['shorts']}" for k, _ in cols])
    else:
        rows.append([lab] + [f(P[k][key]) for k, _ in cols])
story += [table(rows, [36 * mm] + [(W - 36 * mm) / 4] * 4, highlight=(2,), warm=(4,)), Spacer(1, 6), KeepTogether([fig("equity", W)])]
story += [Paragraph(
    f"The curve is flat-to-down through 2021–22, climbs steadily through gold's 2023–25 bull market, and goes sideways in 2026. "
    f"Three trades were still open on 23 October 2026 and are valued at the last price, which causes the small jump at the end.", body)]

yr_rows = [["", *[str(y) if y != "2026" else "2026 (to 23 Oct)" for y in Y]],
           ["Trades", *[str(v["trades"]) for v in Y.values()]],
           ["Win rate", *[pctu(v["win_rate"]) for v in Y.values()]],
           ["Avg per trade", *[rr(v["avg_r"]) for v in Y.values()]],
           ["Return", *[pct(v["return"]) for v in Y.values()]]]
story += [KeepTogether([fig("yearly_and_r", W), Spacer(1, 3), table(yr_rows, [30 * mm] + [(W - 30 * mm) / 6] * 6)])]
story += [Paragraph(
    f"<b>How it makes money.</b> About {FULL_LOSS_SHARE:.0%} of trades are full −1R stop-outs and a large group closes near +{SCRATCH_R:.2f}R through the breakeven-plus "
    f"stop. The profit comes from a tail of trends that run 2–8R. Direction followed the market: {S['longs']} longs and {S['shorts']} shorts in "
    f"2023–25 while gold rose, {H['longs']} longs and {H['shorts']} shorts in April–October 2026 while it fell.", body)]

story += [Paragraph("6. The unseen test", h2), table([
    ["", "2023–25 (selected)", "Apr–Oct 2026 (unseen)"],
    ["Trades", str(S["trades"]), str(H["trades"])],
    ["Win rate", pctu(S["win_rate"]), pctu(H["win_rate"])],
    ["Average win / loss", f"{rr(S['avg_win_r'])} / {rr(S['avg_loss_r'])}", f"{rr(H['avg_win_r'])} / {rr(H['avg_loss_r'])}"],
    ["Average per trade", rr(S["avg_r"]), rr(H["avg_r"])],
    ["Return / max drawdown", f"{pct(S['return'])} / {pct(S['max_dd'])}", f"{pct(H['return'])} / {pct(H['max_dd'])}"],
    ["t-statistic", num(S["t_stat"]), num(H["t_stat"])],
], [45 * mm, 50 * mm, 50 * mm], warm=(2,)), Spacer(1, 4)]
story += [Paragraph(
    f"The win rate mostly held, but winners shrank from {rr(S['avg_win_r'])} to {rr(H['avg_win_r'])}, so the average per trade fell from "
    f"{rr(S['avg_r'])} to {rr(H['avg_r'])}. With {H['trades']} trades the unseen result is not statistically different from zero, and it sits "
    "about two standard errors below the in-sample figure, which is the usual signature of a strategy picked from many attempts. The market also "
    "changed: after peaking near $5,600 in late January 2026, gold fell in a choppy way from about $4,630 in April to about $4,000 in October, "
    "the kind of market where this strategy has always been weakest.", body)]
story += [KeepTogether([fig("example_trades", W), Paragraph(
    "Example trades on 15-minute candles (entry day only). The shaded box is the 08:00–11:00 London range; the triangle is the entry; dotted lines "
    "are the initial stop (one daily ATR) and the +1R level that triggers the breakeven-plus stop. Exits happen days later.", small)])]

story += [Paragraph("7. Robustness checks", h2)]
c = R["costs"]
story += [table([
    ["", "Mar 2021–Dec 2022", "2023–25", "Q1 2026", "Apr–Oct 2026"],
    ["Avg per trade, base costs (1.5 bp)", *[rr(c["1.5"][k]["avg_r"]) for k, _ in cols]],
    ["Avg per trade, double costs (3 bp)", *[rr(c["3.0"][k]["avg_r"]) for k, _ in cols]],
    ["Win rate, breakeven at 0R", *[pctu(O[k]["win_rate"]) for k, _ in cols]],
    ["Win rate, breakeven at +0.1R (final)", *[pctu(P[k]["win_rate"]) for k, _ in cols]],
    ["Avg per trade, breakeven at 0R", *[rr(O[k]["avg_r"]) for k, _ in cols]],
    ["Return at 1% risk", *[pct(R["risk_1pct"][k]["return"]) for k, _ in cols]],
    ["Max drawdown at 1% risk", *[pct(R["risk_1pct"][k]["max_dd"]) for k, _ in cols]],
], [55 * mm] + [(W - 55 * mm) / 4] * 4, warm=(4,)), Spacer(1, 4)]
story += bullets([
    f"<b>Costs.</b> Doubling spread and slippage lowers the average by only {min(COST_DROP):.2f}–{max(COST_DROP):.2f}R per trade, because a "
    f"one-daily-ATR stop (yearly medians ${STOP_YR.min():.0f}–{STOP_YR.max():.0f}) is large next to a round trip of about $1–1.5. "
    f"Financing on multi-day holds costs about {FIN_R:.2f}R per trade.",
    "<b>Win rate.</b> Moving the breakeven stop to +0.1R instead of exactly 0 turns trades that used to scratch at a tiny loss into small wins. "
    f"It lifts the win rate by {min(WR_LIFT)*100:.0f}–{max(WR_LIFT)*100:.0f} points with almost no change in profit, so the win rate on its own says little about the edge.",
    f"<b>Risk.</b> At 1% risk the 2023–25 return compounds to {pct(R['risk_1pct']['selection']['return'], 0)}, but the 2021–22 drawdown nearly doubles to "
    f"{pct(R['risk_1pct']['early']['max_dd'])}. 0.5% is the prudent setting.",
])

story += [Paragraph("8. Limitations", h2)]
story += bullets([
    f"<b>Selection bias.</b> {research_log.VARIANTS_TRIED.capitalize()} variants were tried on the same 2021–Mar 2026 data. Only {H['trades']} trades are truly out of sample.",
    "<b>Regime dependence.</b> Profitable when gold trends; loses or stalls when it chops (2021, early 2022, 2026).",
    "<b>Concentration.</b> A minority of 2–8R trades makes the profit. Missing a few of them, through slippage or hesitation, removes most of it.",
    "<b>Costs and data.</b> Costs are estimates for a retail CFD account; one free data vendor; equity measured on closed trades.",
    "<b>Exposure.</b> Up to three positions at once means up to 1.5% of equity at risk at a time.",
])

story += [Paragraph("9. Conclusions and next steps", h2)]
story += bullets([
    "<b>A modest edge, not a money machine.</b> A simple mechanical rule set (daily trend, London opening range, 15-minute breakout, wide stop, "
    "breakeven-plus and a 1.5R trail) stayed positive on unseen data, but at a fraction of its in-sample strength.",
    "<b>Discretion versus rules.</b> My prop-firm pass relied on judgment the rules cannot copy, such as skipping weak days and sitting out chop. "
    "The gap between the two is itself the finding: the rules capture the trend-following core, not the filtering.",
    "<b>Next.</b> Forward paper-trading with the rules unchanged, and a pre-registered regime filter (for example, stand aside when the daily "
    "ATR is falling) tested only on new data.",
])


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("Sans", 7.5); canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "Harshit Vijay · Gold London-session breakout backtest")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
    canvas.restoreState()


out = HERE / "Gold_London_Breakout_Report_Harshit_Vijay.pdf"
SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=16 * mm,
                  title="Trading Gold's London Session: A Rules-Based Breakout Backtest", author="Harshit Vijay"
                  ).build(story, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", out)
