"""Strategy specification: the complete rulebook, timing, worked example, edge cases and daily routine."""
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, Spacer

from docstyle import (HERE, R, TIMELINE, W, body, bullets, build, callout, code, h1, h2, h3, num, pct, pctu, rr, small, sub,
                      table)

P = R["final"]["by_period"]
S, H = P["selection"], P["holdout"]
story = [
    Paragraph("Gold London-Session Breakout: Strategy Specification", h1),
    Paragraph("The complete, mechanical rulebook used in the backtest, written so it can be traded or re-coded without guesswork", sub),
    Paragraph(f"Harshit Vijay · {TIMELINE}", small), Spacer(1, 5),
    callout("The strategy in five lines", [
        "Trade gold (XAU/USD) only in the direction of the <b>daily trend</b>: last daily close above its 50-day EMA means longs only, below means shorts only.",
        "Mark the <b>London opening range</b>: the high and low from 08:00 to 11:00 London time.",
        "Enter on the <b>first 15-minute close outside that range</b> in the trend direction, between 11:00 and 14:00 London time.",
        "Put the stop <b>one daily ATR</b> away and risk <b>0.5% of equity</b>. At +1R move the stop to <b>+0.1R</b>, then trail it <b>1.5R</b> behind the best price.",
        f"Backtest: 2023–25 {S['trades']} trades, {pctu(S['win_rate'])} win rate, {rr(S['avg_r'])} per trade; unseen Apr–Oct 2026 "
        f"{H['trades']} trades, {pctu(H['win_rate'])} win rate, {rr(H['avg_r'])} per trade.",
    ]),
]

story += [Paragraph("1. Parameters", h2), table([
    ["Parameter", "Value", "Where it came from"],
    ["Instrument", "XAU/USD spot / CFD", "Primary market chosen before testing"],
    ["Trend filter", "Daily close vs 50-day EMA (daily candle 22:00–22:00 UTC)", "From my prop-firm system; 21 EMA tested and rejected"],
    ["Range", "08:00–11:00 London time", "Seven session/level setups compared; London breakout was best"],
    ["Entry window", "15m candles closing after 11:00 and up to 14:00 London time", "The hours straight after the range, before New York's open"],
    ["Signal timeframe", "15-minute candles", "4H/15m and 1H/5m versions tested and rejected"],
    ["Stop", "1 × daily ATR(14) from the signal close", "Kept from the previous-day breakout version"],
    ["Risk filter", "Skip if fill-to-stop is outside 0.5–1.5 daily ATR", "Protects against gapped fills"],
    ["Breakeven", "At +1R, stop to entry +0.1R", "Tested against 0R; same profit, higher win rate"],
    ["Trail", "1.5R behind the best price since entry", "12 exit variants tested; 1.5R full-position trail best in both periods"],
    ["Position size", "0.5% of equity per trade", "User constraint; 1% shown as a sensitivity"],
    ["Max open trades", "3 (max 1.5% of equity at risk)", "One trade at a time skipped about two-thirds of signals"],
    ["Costs used", "1.5 bp per side + 4% a year financing", "Retail CFD estimate; doubled as a stress test"],
], [30 * mm, 62 * mm, W - 92 * mm])]

story += [Paragraph("2. Rules, step by step", h2)]
steps = [
    ("Step 1: Daily bias (once per day)", [
        "The gold trading day runs 22:00–22:00 UTC (5 pm New York). At each daily close, compute the 50-period EMA of daily closes.",
        "If the <b>last completed</b> daily close is above its EMA, only longs are allowed for the whole next day; if below, only shorts.",
        "The bias never changes during the day, and only completed candles are used (no look-ahead).",
    ]),
    ("Step 2: The London range", [
        "Record the highest high and lowest low of all price action from 08:00 to 11:00 <b>London time</b>.",
        "London time moves with daylight saving, so the range is 07:00–10:00 UTC in summer (BST) and 08:00–11:00 UTC in winter (GMT).",
    ]),
    ("Step 3: The trigger", [
        "Long: a 15-minute candle <b>closes</b> above the range high, and the previous 15-minute candle closed at or below it. Wicks do not count.",
        "Short: the mirror image at the range low, on a short-bias day.",
        "The signal candle must close after 11:00 and no later than 14:00 London time. Only the first break of the day is taken.",
    ]),
    ("Step 4: Entry, stop and size", [
        "Enter at market at the open of the next 15-minute candle (in practice, straight after the signal candle closes).",
        "Stop = signal close − 1 daily ATR(14) for a long, + 1 daily ATR for a short. ATR comes from completed daily candles.",
        "If the fill is so far from the signal close that the stop distance is outside 0.5–1.5 daily ATR, skip the trade.",
        "Size = (0.5% × equity) ÷ stop distance. Example: $100,000 equity and a $50 stop gives $500 ÷ $50 = 10 oz.",
        "If three trades are already open, skip the new signal.",
    ]),
    ("Step 5: Managing the trade", [
        "No profit target and no time limit. The stop does all the work.",
        "When price reaches +1R, move the stop to entry +0.1R (locks a small profit that covers costs).",
        "From then on, after every 15-minute close, move the stop to (best price since entry − 1.5R) for a long, (+1.5R) for a short, "
        "but only if that tightens it. The stop never moves backwards.",
        "Trades can be held for days and over weekends. A gap through the stop fills at the gap price.",
    ]),
]
for title, items in steps:
    story += [Paragraph(title, h3)] + bullets(items)

story += [Paragraph("3. The rules as pseudo-code", h2), code("""
every daily close (22:00 UTC):
    bias  = LONG if close > EMA50(daily closes) else SHORT
    atr_d = ATR14(daily candles)

every trading day:
    range_high, range_low = high/low of 08:00-11:00 London time
    for each 15-minute candle closing in (11:00, 14:00] London time:
        if bias == LONG  and close > range_high and prev_close <= range_high: signal = LONG
        if bias == SHORT and close < range_low  and prev_close >= range_low:  signal = SHORT
        take only the first signal of the day, and only if fewer than 3 trades are open

on a signal:
    entry  = next 15m open
    stop   = signal_close -/+ atr_d
    if not 0.5*atr_d <= |entry - stop| <= 1.5*atr_d: skip
    size   = 0.005 * equity / |entry - stop|

while the trade is open (checked every minute):
    if price hits stop: exit at stop (or at the open if it gapped through)
    if profit >= 1R and breakeven not set: stop = entry +/- 0.1R
    after breakeven, at each 15m close: stop = max(stop, best_price - 1.5R)   (mirror for shorts)
""")]

story += [Paragraph("4. Session times in India time", h2), table([
    ["", "Summer (late Mar – late Oct, BST)", "Winter (late Oct – late Mar, GMT)"],
    ["London range 08:00–11:00 London", "07:00–10:00 UTC = 12:30–15:30 IST", "08:00–11:00 UTC = 13:30–16:30 IST"],
    ["Entry window 11:00–14:00 London", "10:00–13:00 UTC = 15:30–18:30 IST", "11:00–14:00 UTC = 16:30–19:30 IST"],
    ["Daily close (bias update)", "22:00 UTC = 03:30 IST", "22:00 UTC = 03:30 IST"],
], [52 * mm, (W - 52 * mm) / 2, (W - 52 * mm) / 2]),
    Paragraph("The UK and US change clocks on different dates for a few weeks each spring and autumn; the backtest follows London's clock for the range and window.", small)]

ex = [
    ["Step", "What happened (long, 6 August 2026, from the unseen period)"],
    ["Bias", "Daily close on 5 Aug (candle ending 22:00 UTC) was 4,246.81, above its 50 EMA of 4,185.59, so longs only. Daily ATR: 96.66"],
    ["Range", "08:00–11:00 London (07:00–10:00 UTC): high 4,278.70, low 4,248.98"],
    ["Trigger", "The 09:45–10:00 UTC candle closed at 4,278.06 (inside); the 10:00–10:15 UTC candle (15:45 IST) closed at 4,279.62 (above)"],
    ["Entry", "Filled at 4,280.52 at 10:15 UTC, including costs"],
    ["Stop and size", "4,279.62 − 96.66 = 4,182.96, so 1R = $97.55 per ounce. At $100k equity: $500 ÷ 97.55 ≈ 5.1 oz"],
    ["Breakeven", "+1R (4,378.07) was reached on 10 Aug; stop moved to entry + 0.1R = 4,290.27"],
    ["Trail", "Best high 4,696.64 on 25 Aug, so the stop rose to 4,696.64 − 146.33 (1.5R) = 4,550.31"],
    ["Exit", "Stopped at 4,550.31 on 28 Aug after 22 days: +2.68R after costs and financing (about +$1,340 per $100k)"],
]
story += [KeepTogether([Paragraph("5. Worked example from the unseen period", h2), table(ex, [24 * mm, W - 24 * mm])])]

story += [Paragraph("6. Edge cases and how the backtest handles them", h2)] + bullets([
    "<b>Stop and +1R inside the same minute:</b> the stop is assumed to fill first (conservative).",
    "<b>Breakeven and trail timing:</b> the +0.1R stop applies from the minute after +1R is touched; the trail updates at 15-minute closes.",
    "<b>Missing data:</b> if a 15-minute candle has no data, the entry fills at the next available open; the risk filter rejects badly gapped fills.",
    "<b>Trend flips while trades are open:</b> existing trades keep their stops; only new entries follow the new bias.",
    "<b>Weekends and holidays:</b> positions are held; Monday gaps fill at the gap price; financing is charged for every hour open.",
    "<b>End of data:</b> trades still open on 23 October 2026 are valued at the last price.",
])

story += [Paragraph("7. Daily routine for trading it by hand", h2), table([
    ["When (IST, summer / winter)", "What to do"],
    ["After 03:30", "Check yesterday's daily close vs the 50 EMA: note today's direction and the current daily ATR"],
    ["15:30 / 16:30", "London range complete: mark the 08:00–11:00 London high and low"],
    ["15:30–18:30 / 16:30–19:30", "Watch 15m closes. First close beyond the range in the trend direction: enter, set stop at 1 ATR, size for 0.5%"],
    ["Any time", "At +1R move the stop to entry +0.1R; after that, trail 1.5R behind the best price at each 15m close"],
    ["Weekly", "Log every trade (entry, stop, R result) and compare with the backtest's averages"],
], [45 * mm, W - 45 * mm])]

story += [Paragraph("8. Risk rules and what to monitor", h2)] + bullets([
    "Never more than three open trades (1.5% of equity at risk). Never move a stop further away.",
    f"Expect long flat or losing stretches: the backtest's longest drawdown was {pct(P['early']['max_dd'])} in 2021–22, and the longest losing streak was {P['early']['longest_losing_streak']} trades ({P['selection']['longest_losing_streak']} in 2023–25 and {P['holdout']['longest_losing_streak']} in the unseen period).",
    "Warning signs worth reviewing (suggested, not backtested): average R over the last 30 trades below zero, or a drawdown past 10%.",
    "The edge is trend-dependent: when gold is choppy and the daily EMA keeps flipping, expect more −1R stop-outs and fewer runners.",
])

build(HERE / "Gold_London_Breakout_Strategy_Spec_Harshit_Vijay.pdf", story,
      "Harshit Vijay · Gold London-session breakout · Strategy specification", "Gold London-Session Breakout: Strategy Specification")
print("written")
