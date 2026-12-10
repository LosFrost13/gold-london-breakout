"""
Research engine for the gold strategies tested in this project. The final strategy is the
London-session breakout (family="session_breakout", session="london"); the other families are
kept so every result in the research log can be reproduced.

All strategies: signals on completed bars, orders filled on later 1-minute bars.

Timing (no look-ahead):
  * the daily trend used during a day comes from the previous completed daily candle;
  * a 1H signal is evaluated on the bar's close; the order fills at the next 1H open;
  * a 3-candle swing point is only usable after the candle that confirms it has closed;
  * trailing stops are recomputed on each 1H close and apply from the next minute.
Within a minute, a stop is assumed to fill before a target (conservative). A gap through a
stop fills at the gap price.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Params:
    family: str = "pullback"          # "pullback" | "asia_breakout" | "pdh_breakout" | "pd_sweep" | "htf_bar_breakout"
    entry_tf: str = "15min"           # htf_bar_breakout: entry timeframe
    session: str = "asia"             # session setups: reference range "asia" | "london" | "ny"
    bias_tf: str = "4h"               # htf_bar_breakout: bias / level timeframe
    # Higher timeframe
    trend_ema: int = 50               # daily close vs its 50 EMA decides long/short
    # Entry timeframe (1H)
    rsi_len: int = 14
    pullback_rsi: float = 40.0        # long: RSI dipped below 40 (short: above 60) ...
    pullback_lookback: int = 12       # ... within the last 12 hours
    atr_len: int = 14
    session_utc: tuple = (7, 20)      # signals only on 1H bars closing in London / New York
    stop_buffer_atr: float = 0.25     # stop goes this far beyond the pullback extreme
    min_risk_atr: float = 0.75
    max_risk_atr: float = 3.0
    # Exits
    exit_mode: str = "trail"          # "fixed" | "trail" | "partial"
    target_r: float = 2.0             # fixed target, or where half is taken in "partial"
    be_at_r: float = 1.0              # move stop to entry after +1R ("trail" / "partial")
    trail_atr: float = 3.0            # then trail at highest high since entry - 3 x ATR(1H) ...
    trail_r: float = None             # ... or, if set, trail this many initial-risk distances behind
    step_r: float = None              # ... or, if set, ratchet the stop in steps of step_r (no candle-close trail)
    be_lock_r: float = 0.0            # at the breakeven trigger, move the stop to entry + this many R
    partial_frac: float = 0.5         # fraction closed at target_r in "partial" mode
    trend_slope_bars: int = 0         # if > 0, the daily EMA must also be rising (falling) vs this many days ago
    risk_atr_col: str = "atr"         # ATR used for the min/max stop-distance check ("atr" 1H, "atr_d" daily)
    pyramid: bool = False             # add a new unit on a fresh signal once all open units are at breakeven
    overlap: bool = False             # take every signal as its own trade, up to max_units open at once
    trend_filter: bool = True         # pdh_breakout: only trade breakouts in the daily trend direction
    max_units: int = 2
    # Account and costs
    risk_pct: float = 0.01
    start_equity: float = 100_000.0
    cost_bps_per_side: float = 1.5    # spread + slippage, basis points of price
    financing_pa: float = 0.04        # overnight swap on notional, per year
    max_leverage: float = 10.0


# ----------------------------------------------------------------------------- indicators

def resample(m1, rule, offset=None):
    return m1.resample(rule, offset=offset, label="left", closed="left").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()


def atr(df, n):
    prev = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def build_hourly(m1, p):
    """1H bars with everything the strategy needs, all known at each bar's close."""
    h1 = resample(m1, "1h")
    h1["atr"] = atr(h1, p.atr_len)
    h1["rsi"] = rsi(h1["Close"], p.rsi_len)

    # Daily trend. Gold's trading day ends 22:00 UTC (5pm New York).
    d1 = resample(m1, "24h", offset="22h")
    d1["trend"] = np.sign(d1["Close"] - d1["Close"].ewm(span=p.trend_ema, adjust=False).mean())
    d1["trend"] = d1["trend"].where(np.arange(len(d1)) >= p.trend_ema, 0)    # warm-up
    known_from = d1.index + pd.Timedelta(days=1)                              # after the day closes
    h1["trend"] = pd.Series(d1["trend"].to_numpy(), index=known_from).reindex(
        h1.index + pd.Timedelta(hours=1), method="ffill").to_numpy()          # at 1H bar close
    h1["trend"] = h1["trend"].fillna(0)
    d1["atr_d"] = atr(d1, p.atr_len)
    for col in ["High", "Low", "atr_d"]:                                      # previous completed day
        h1[{"High": "pdh", "Low": "pdl", "atr_d": "atr_d"}[col]] = pd.Series(
            d1[col].to_numpy(), index=known_from).reindex(h1.index + pd.Timedelta(hours=1), method="ffill").to_numpy()

    # Asian range of the current trading day (22:00-07:00 UTC), usable from 07:00 UTC.
    tday = (h1.index + pd.Timedelta(hours=2)).normalize()
    asia = (h1.index.hour >= 22) | (h1.index.hour < 7)
    a_hi = h1["High"].where(asia).groupby(tday).max()
    a_lo = h1["Low"].where(asia).groupby(tday).min()
    after = (h1.index.hour >= 7) & (h1.index.hour < 22)
    h1["asia_high"] = np.where(after, a_hi.reindex(tday).to_numpy(), np.nan)
    h1["asia_low"] = np.where(after, a_lo.reindex(tday).to_numpy(), np.nan)
    h1["tday"] = tday

    # 3-candle swing points, usable from the bar after the confirming candle.
    hi, lo = h1["High"].to_numpy(), h1["Low"].to_numpy()
    sh = np.r_[False, (hi[1:-1] > hi[:-2]) & (hi[1:-1] > hi[2:]), False]
    sl = np.r_[False, (lo[1:-1] < lo[:-2]) & (lo[1:-1] < lo[2:]), False]
    last_sh = pd.Series(np.where(sh, hi, np.nan), index=h1.index).ffill().shift(1)   # swing at i-1 known at close i
    last_sl = pd.Series(np.where(sl, lo, np.nan), index=h1.index).ffill().shift(1)
    sh_age = pd.Series(np.where(sh, np.arange(len(h1)), np.nan), index=h1.index).ffill().shift(1)
    sl_age = pd.Series(np.where(sl, np.arange(len(h1)), np.nan), index=h1.index).ffill().shift(1)
    h1["last_sh"], h1["last_sl"] = last_sh, last_sl
    h1["sh_bars_ago"] = np.arange(len(h1)) - sh_age
    h1["sl_bars_ago"] = np.arange(len(h1)) - sl_age

    n = p.pullback_lookback
    h1["rsi_min"] = h1["rsi"].rolling(n).min()
    h1["rsi_max"] = h1["rsi"].rolling(n).max()
    h1["low_n"] = h1["Low"].rolling(n).min()
    h1["high_n"] = h1["High"].rolling(n).max()
    return h1


def signals(h1, p):
    return {"pullback": sig_pullback, "asia_breakout": sig_asia_breakout,
            "pdh_breakout": sig_pdh_breakout, "pd_sweep": sig_pd_sweep}[p.family](h1, p)


def _first_per_day(mask, tday):
    """Keep only the first True of each trading day."""
    return mask & (mask.astype(int).groupby(tday).cumsum() == 1)


def _close_hour(h1):
    return (h1.index + pd.Timedelta(hours=1)).hour


def _pack(h1, long_sig, short_sig, long_stop, short_stop):
    out = pd.DataFrame(index=h1.index)
    out["side"] = np.where(long_sig, 1, np.where(short_sig, -1, 0))
    out["stop"] = np.where(long_sig, long_stop, np.where(short_sig, short_stop, np.nan))
    return out


def sig_asia_breakout(h1, p):
    """
    London breakout of the Asian range, with the daily trend.
    Long: daily trend up; a 1H bar closing between 08:00 and 12:00 UTC closes above the Asian high
    (previous close at or below it); first breakout of the day. Stop: Asian low - 0.25 ATR.
    """
    c, pc = h1["Close"], h1["Close"].shift()
    ch = _close_hour(h1)
    window = (ch >= 8) & (ch <= 12)
    up = (h1["trend"] > 0) & window & (c > h1["asia_high"]) & (pc <= h1["asia_high"])
    dn = (h1["trend"] < 0) & window & (c < h1["asia_low"]) & (pc >= h1["asia_low"])
    up, dn = _first_per_day(up, h1["tday"]), _first_per_day(dn, h1["tday"])
    return _pack(h1, up, dn, h1["asia_low"] - p.stop_buffer_atr * h1["atr"],
                 h1["asia_high"] + p.stop_buffer_atr * h1["atr"])


def sig_pdh_breakout(h1, p):
    """
    Previous-day high / low breakout with the daily trend, London/NY hours.
    Long: daily trend up; 1H close above the previous day's high (previous close at or below it);
    first breakout of the day. Stop: 1 x daily ATR below entry.
    """
    c, pc = h1["Close"], h1["Close"].shift()
    ch = _close_hour(h1)
    sess = (ch > p.session_utc[0]) & (ch <= p.session_utc[1])
    t_up = (h1["trend"] > 0) | (not p.trend_filter)
    t_dn = (h1["trend"] < 0) | (not p.trend_filter)
    up = t_up & sess & (c > h1["pdh"]) & (pc <= h1["pdh"])
    dn = t_dn & sess & (c < h1["pdl"]) & (pc >= h1["pdl"])
    up, dn = _first_per_day(up, h1["tday"]), _first_per_day(dn, h1["tday"])
    return _pack(h1, up, dn, c - h1["atr_d"], c + h1["atr_d"])


def sig_pd_sweep(h1, p):
    """
    SMC: sweep of the previous day's low (high) followed by a 1H change of character, with the
    daily trend. Long: daily trend up; during London/NY a 1H bar trades below the previous day's
    low; within the next 6 hours a 1H close breaks above the latest confirmed swing high (and the
    previous close was below it). Stop: lowest low since the sweep - 0.25 ATR. One per day.
    """
    c, pc = h1["Close"], h1["Close"].shift()
    ch = _close_hour(h1)
    sess = (ch > p.session_utc[0]) & (ch <= p.session_utc[1])
    swept_lo = (h1["Low"] < h1["pdl"]) & sess
    swept_hi = (h1["High"] > h1["pdh"]) & sess
    w = 6
    recent_lo = swept_lo.astype(int).rolling(w, min_periods=1).max().astype(bool)
    recent_hi = swept_hi.astype(int).rolling(w, min_periods=1).max().astype(bool)
    up = (h1["trend"] > 0) & sess & recent_lo & (c > h1["last_sh"]) & (pc <= h1["last_sh"])
    dn = (h1["trend"] < 0) & sess & recent_hi & (c < h1["last_sl"]) & (pc >= h1["last_sl"])
    up, dn = _first_per_day(up, h1["tday"]), _first_per_day(dn, h1["tday"])
    low_w, high_w = h1["Low"].rolling(w).min(), h1["High"].rolling(w).max()
    return _pack(h1, up, dn, low_w - p.stop_buffer_atr * h1["atr"], high_w + p.stop_buffer_atr * h1["atr"])


def sig_pullback(h1, p):
    """
    Long at the close of 1H bar i when:
      * the daily trend is up;
      * RSI(14) dipped below 40 within the last 12 hours (a pullback);
      * the close breaks above the latest confirmed 1H swing high, that swing high formed during
        the pullback window, and the previous close was still below it (fresh break of structure);
      * the bar closes during London / New York hours.
    Short is the mirror image. Stop: beyond the pullback extreme plus 0.25 ATR.
    """
    c, prev_c = h1["Close"], h1["Close"].shift()
    close_hour = (h1.index + pd.Timedelta(hours=1)).hour
    in_session = (close_hour > p.session_utc[0]) & (close_hour <= p.session_utc[1])
    n = p.pullback_lookback

    long_sig = ((h1["trend"] > 0) & (h1["rsi_min"] < p.pullback_rsi)
                & (c > h1["last_sh"]) & (prev_c <= h1["last_sh"]) & (h1["sh_bars_ago"] <= n) & in_session)
    short_sig = ((h1["trend"] < 0) & (h1["rsi_max"] > 100 - p.pullback_rsi)
                 & (c < h1["last_sl"]) & (prev_c >= h1["last_sl"]) & (h1["sl_bars_ago"] <= n) & in_session)

    out = pd.DataFrame(index=h1.index)
    out["side"] = np.where(long_sig, 1, np.where(short_sig, -1, 0))
    out["stop"] = np.where(long_sig, h1["low_n"] - p.stop_buffer_atr * h1["atr"],
                           h1["high_n"] + p.stop_buffer_atr * h1["atr"])
    return out


# ----------------------------------------------------------------------------- lower-timeframe version

def build_ltf(m1, p):
    """
    Entry-timeframe bars (default 15m) with context from the bias timeframe (default 4H), each value
    taken from the last COMPLETED bias bar: trend (close vs its 50 EMA), its high/low, and its ATR.
    """
    b = resample(m1, p.entry_tf)
    b["atr"] = atr(b, p.atr_len)
    hb = resample(m1, p.bias_tf, offset="22h" if p.bias_tf == "24h" else None)   # daily = 22:00 UTC close
    ema_b = hb["Close"].ewm(span=p.trend_ema, adjust=False).mean()
    hb["trend"] = np.sign(hb["Close"] - ema_b)
    if p.trend_slope_bars > 0:                                    # EMA must slope the same way
        hb["trend"] = hb["trend"].where(np.sign(ema_b - ema_b.shift(p.trend_slope_bars)) == hb["trend"], 0)
    hb["trend"] = hb["trend"].where(np.arange(len(hb)) >= p.trend_ema, 0)
    hb["atr_htf"] = atr(hb, p.atr_len)
    known = hb.index + pd.Timedelta(p.bias_tf)                    # bias bar is known once it closes
    at_close = b.index + pd.Timedelta(p.entry_tf)                 # entry bar's close time
    for src, dst in [("trend", "trend"), ("High", "prev_high"), ("Low", "prev_low"), ("atr_htf", "atr_htf")]:
        b[dst] = pd.Series(hb[src].to_numpy(), index=known).reindex(at_close, method="ffill").to_numpy()
    b["level_id"] = pd.Series(np.arange(len(hb)), index=known).reindex(at_close, method="ffill").to_numpy()
    b["trend"] = b["trend"].fillna(0)
    # Asian session range of the current trading day (22:00-07:00 UTC), usable from 07:00 UTC
    tday = (b.index + pd.Timedelta(hours=2)).normalize()
    asia = (b.index.hour >= 22) | (b.index.hour < 7)
    a_hi = b["High"].where(asia).groupby(tday).max()
    a_lo = b["Low"].where(asia).groupby(tday).min()
    after = (b.index.hour >= 7) & (b.index.hour < 22)
    b["asia_high"] = np.where(after, a_hi.reindex(tday).to_numpy(), np.nan)
    b["asia_low"] = np.where(after, a_lo.reindex(tday).to_numpy(), np.nan)
    b["tday"] = tday
    # London (08:00-11:00 London time) and New York (09:30-10:30 New York time) opening ranges;
    # local clocks handle daylight saving. Usable once the range has finished.
    utc = b.index.tz_localize("UTC")
    for name, tz, (r0, r1) in [("london", "Europe/London", (8, 11)), ("ny", "America/New_York", (9.5, 10.5))]:
        loc = utc.tz_convert(tz)
        lh = np.asarray(loc.hour + loc.minute / 60)
        inr = (lh >= r0) & (lh < r1)
        hi = b["High"].where(inr).groupby(tday).max()
        lo = b["Low"].where(inr).groupby(tday).min()
        ok = (lh >= r1) & (b.index.hour < 22)
        b[f"{name}_high"] = np.where(ok, hi.reindex(tday).to_numpy(), np.nan)
        b[f"{name}_low"] = np.where(ok, lo.reindex(tday).to_numpy(), np.nan)
        cl = (utc + pd.Timedelta(p.entry_tf)).tz_convert(tz)
        b[f"{name}_close_hr"] = np.asarray(cl.hour + cl.minute / 60)       # local time of the bar's close
    return b


# Trading windows (by the 15m candle's close) for each reference session:
#   breakout = the few hours right after the range; trap = until the end of the New York session.
SESSION_WINDOWS = {
    "asia":   {"clock": None,       "breakout": (7, 12),     "trap": (7, 20)},       # UTC
    "london": {"clock": "london",   "breakout": (11, 14),    "trap": (11, 21)},      # London time
    "ny":     {"clock": "ny",       "breakout": (10.5, 13),  "trap": (10.5, 16)},    # New York time
}


def _window(b, p, kind):
    w = SESSION_WINDOWS[p.session]
    hr = _close_hr(b, p) if w["clock"] is None else b[f"{w['clock']}_close_hr"]
    lo, hi = w[kind]
    return (hr > lo) & (hr <= hi)


def sig_htf_bar_breakout(b, p):
    """
    Same idea as pdh_breakout, scaled down: in the 4H trend direction, go long on the first 15m close
    above the previous completed 4H candle's high (previous 15m close at or below it); short is the
    mirror image. London/NY hours only. Stop: 1 x ATR(4H) from the signal close.
    """
    c, pc = b["Close"], b["Close"].shift()
    ch = (b.index + pd.Timedelta(p.entry_tf))
    hr = ch.hour + ch.minute / 60
    sess = (hr > p.session_utc[0]) & (hr <= p.session_utc[1])
    up = (b["trend"] > 0) & sess & (c > b["prev_high"]) & (pc <= b["prev_high"])
    dn = (b["trend"] < 0) & sess & (c < b["prev_low"]) & (pc >= b["prev_low"])
    up = up & (up.astype(int).groupby(b["level_id"]).cumsum() == 1)      # first break per 4H candle
    dn = dn & (dn.astype(int).groupby(b["level_id"]).cumsum() == 1)
    return _pack(b, up, dn, c - b["atr_htf"], c + b["atr_htf"])


def _close_hr(b, p):
    ch = b.index + pd.Timedelta(p.entry_tf)
    return ch.hour + ch.minute / 60


def _first(mask, key):
    return mask & (mask.astype(int).groupby(key).cumsum() == 1)


def sig_asia_breakout_15m(b, p):
    """
    Session breakout: in the daily trend direction, the first 15m close beyond the Asian-session high
    (long) or low (short) during the London morning (candle closing 07:15-12:00 UTC).
    Stop: 1 x daily ATR from the signal close (same as the previous-day breakout).
    """
    c, pc = b["Close"], b["Close"].shift()
    window = _window(b, p, "breakout")
    rh, rl = b[f"{p.session}_high"], b[f"{p.session}_low"]
    up = (b["trend"] > 0) & window & (c > rh) & (pc <= rh)
    dn = (b["trend"] < 0) & window & (c < rl) & (pc >= rl)
    up, dn = _first(up, b["tday"]), _first(dn, b["tday"])
    return _pack(b, up, dn, c - b["atr_htf"], c + b["atr_htf"])


def sig_asia_trap_15m(b, p):
    """
    Session liquidity trap: in the daily trend direction, London/NY price takes out the Asian low
    (long) or high (short) and a 15m candle closes back inside the range within 1 hour of the sweep:
    either a wick-and-close-back candle, or a close back across the level after a close beyond it.
    Stop: 1 x daily ATR from the signal close (same as the previous-day breakout).
    """
    c, pc = b["Close"], b["Close"].shift()
    sess = _window(b, p, "trap")
    rh, rl = b[f"{p.session}_high"], b[f"{p.session}_low"]
    swept_lo = (b["Low"] < rl) & sess
    swept_hi = (b["High"] > rh) & sess
    recent_lo = swept_lo.astype(int).rolling(4, min_periods=1).max().astype(bool)
    recent_hi = swept_hi.astype(int).rolling(4, min_periods=1).max().astype(bool)
    up = (b["trend"] > 0) & sess & recent_lo & (c > rl) & ((pc <= rl) | swept_lo)
    dn = (b["trend"] < 0) & sess & recent_hi & (c < rh) & ((pc >= rh) | swept_hi)
    up, dn = _first(up, b["tday"]), _first(dn, b["tday"])
    return _pack(b, up, dn, c - b["atr_htf"], c + b["atr_htf"])


# ----------------------------------------------------------------------------- engine

def backtest(m1, p, start=None, end=None):
    """Returns (trades DataFrame, bars). Each entry (including add-ons) is one trade."""
    LTF = {"htf_bar_breakout": sig_htf_bar_breakout,
           "session_breakout": sig_asia_breakout_15m, "asia_breakout_15m": sig_asia_breakout_15m,
           "session_trap": sig_asia_trap_15m, "asia_trap_15m": sig_asia_trap_15m}
    if p.family in LTF:
        h1 = build_ltf(m1, p)
        sig = LTF[p.family](h1, p)
    else:
        h1 = build_hourly(m1, p)
        sig = signals(h1, p)
    return run_engine(m1, h1, sig, p, start, end)


def run_engine(m1, h1, sig, p, start=None, end=None):
    """Bar-by-bar engine on any entry timeframe; fills and stops checked on 1-minute bars."""
    hours = h1.index
    bar_hours = (hours[1] - hours[0]).total_seconds() / 3600 if len(hours) > 1 else 1.0
    hO, hH, hL, hC, hA = (h1[k].to_numpy() for k in ["Open", "High", "Low", "Close", "atr"])
    hR = h1[p.risk_atr_col].to_numpy()
    sides, stops = sig["side"].to_numpy(), sig["stop"].to_numpy()

    mt = m1.index
    mO, mH, mL = m1["Open"].to_numpy(), m1["High"].to_numpy(), m1["Low"].to_numpy()
    bounds = mt.searchsorted(hours)                   # first minute of each hour
    bounds = np.r_[bounds, len(mt)]

    cost = p.cost_bps_per_side / 10_000
    fin_per_hour = p.financing_pa / (365 * 24) * bar_hours        # financing per entry-timeframe bar
    i0 = hours.searchsorted(pd.Timestamp(start)) if start else 1
    i1 = hours.searchsorted(pd.Timestamp(end)) if end else len(hours)

    equity = p.start_equity
    open_pos, trades = [], []

    def close(pos, frac, price, when, reason):
        nonlocal equity
        s = pos["side"]
        fill = price * (1 - s * cost)
        r = s * (fill - pos["entry"]) / pos["risk_px"] * frac
        pos["r_total"] += r
        pos["remaining"] -= frac
        if pos["remaining"] <= 1e-9:
            pos["r_total"] -= pos["fin_r"]
            equity += pos["r_total"] * pos["risk_cash"]
            trades.append({"side": "long" if s == 1 else "short", "entry_time": pos["entry_time"],
                           "exit_time": when, "entry": pos["entry"], "initial_stop": pos["init_stop"],
                           "exit": price, "r_multiple": pos["r_total"], "exit_reason": reason,
                           "unit": pos["unit"], "partial_taken": pos["partial_done"],
                           "max_favourable_r": pos["mfe_r"], "financing_r": pos["fin_r"],
                           "hours_held": (when - pos["entry_time"]).total_seconds() / 3600,
                           "equity_after": equity})
            return True
        return False

    for i in range(i0, i1):
        # ---- 1) new entry at this hour's open, from the previous hour's signal
        s = sides[i - 1]
        if s != 0:
            same_dir = all(q["side"] == s for q in open_pos)
            protected = all(s * (q["stop"] - q["entry"]) >= 0 for q in open_pos)
            can_add = (not open_pos) or (p.pyramid and same_dir and protected and len(open_pos) < p.max_units) \
                or (p.overlap and len(open_pos) < p.max_units)
            entry_raw = hO[i]
            risk_px = s * (entry_raw - stops[i - 1])
            if can_add and np.isfinite(risk_px) and p.min_risk_atr * hR[i - 1] <= risk_px <= p.max_risk_atr * hR[i - 1]:
                entry = entry_raw * (1 + s * cost)
                risk_px = s * (entry - stops[i - 1])
                risk_cash = equity * p.risk_pct
                units = min(risk_cash / risk_px, equity * p.max_leverage / entry)
                pos = {"side": s, "entry": entry, "entry_time": hours[i], "stop": stops[i - 1],
                       "init_stop": stops[i - 1], "risk_px": risk_px, "risk_cash": units * risk_px,
                       "units": units, "target": entry + s * p.target_r * risk_px,
                       "best": entry, "remaining": 1.0, "r_total": 0.0, "fin_r": 0.0,
                       "partial_done": False, "be_done": False, "mfe_r": 0.0, "unit": len(open_pos) + 1}
                open_pos.append(pos)

        # ---- 2) walk this hour's minutes for every open position
        for pos in list(open_pos):
            s = pos["side"]
            for k in range(bounds[i], bounds[i + 1]):
                o, h, l = mO[k], mH[k], mL[k]
                adverse, favour = (l, h) if s == 1 else (h, l)
                # stop (gap-aware)
                if s * (o - pos["stop"]) <= 0:
                    done = close(pos, pos["remaining"], o, mt[k], "stop" if not pos["be_done"] else "trail")
                    break
                if s * (adverse - pos["stop"]) <= 0:
                    done = close(pos, pos["remaining"], pos["stop"], mt[k], "stop" if not pos["be_done"] else "trail")
                    break
                # target / partial
                if p.exit_mode == "fixed" and s * (favour - pos["target"]) >= 0:
                    close(pos, 1.0, pos["target"], mt[k], "target")
                    break
                if p.exit_mode == "partial" and not pos["partial_done"] and s * (favour - pos["target"]) >= 0:
                    pos["partial_done"] = True
                    close(pos, p.partial_frac, pos["target"], mt[k], "partial")
                # breakeven trigger (applies from next minute)
                pos["mfe_r"] = max(pos["mfe_r"], s * (favour - pos["entry"]) / pos["risk_px"])
                if p.exit_mode != "fixed" and not pos["be_done"] and pos["mfe_r"] >= p.be_at_r:
                    pos["be_done"] = True
                    pos["stop"] = pos["entry"] + s * p.be_lock_r * pos["risk_px"]
                # step trail: every further step_r of profit locks in one more step (applies from next minute)
                if p.step_r is not None and pos["be_done"]:
                    lock_r = (np.floor(pos["mfe_r"] / p.step_r) - 1) * p.step_r
                    lock_px = pos["entry"] + s * lock_r * pos["risk_px"]
                    if lock_r > 0 and s * (lock_px - pos["stop"]) > 0:
                        pos["stop"] = lock_px
            if pos["remaining"] <= 1e-9:
                open_pos.remove(pos)
                continue
            # ---- 3) end of hour: financing and trailing stop update
            pos["fin_r"] += pos["units"] * hC[i] * fin_per_hour / pos["risk_cash"]
            pos["best"] = max(pos["best"], hH[i]) if s == 1 else min(pos["best"], hL[i])
            if p.exit_mode != "fixed" and pos["be_done"] and p.step_r is None:
                dist = p.trail_r * pos["risk_px"] if p.trail_r is not None else p.trail_atr * hA[i]
                trail = pos["best"] - s * dist
                if s * (trail - pos["stop"]) > 0:
                    pos["stop"] = trail

    for pos in open_pos:                                  # close anything still open at the end
        close(pos, pos["remaining"], hC[i1 - 1], hours[i1 - 1] + pd.Timedelta(hours=bar_hours), "end of data")
    return pd.DataFrame(trades), h1


# ----------------------------------------------------------------------------- metrics

def stats(trades, p):
    if trades.empty:
        return {"Trades": 0}
    t = trades.sort_values("exit_time")
    r = t["r_multiple"]
    eq = pd.concat([pd.Series([p.start_equity]), t["equity_after"].reset_index(drop=True)])
    months = (t["exit_time"].max() - t["entry_time"].min()).days / 30.44
    wins, losses = r[r > 0], r[r <= 0]
    top5 = r.sort_values(ascending=False).head(5).sum()
    return {
        "Trades": len(r),
        "Trades / month": len(r) / months,
        "Win rate": (r > 0).mean(),
        "Avg win (R)": wins.mean(),
        "Avg loss (R)": losses.mean(),
        "Avg result (R)": r.mean(),
        "Median result (R)": r.median(),
        "t-stat": r.mean() / (r.std() / np.sqrt(len(r))),
        "Profit factor": wins.sum() / -losses.sum() if losses.sum() < 0 else np.nan,
        "Total return": eq.iloc[-1] / p.start_equity - 1,
        "Max drawdown": (eq / eq.cummax() - 1).min(),
        "Longest losing streak": int((r <= 0).astype(int).groupby((r > 0).cumsum()).sum().max()),
        "Share of R from best 5 trades": top5 / r.sum() if r.sum() > 0 else np.nan,
        "Median hold (hours)": t["hours_held"].median(),
    }
