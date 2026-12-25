"""Forward-test the NIFTY option setups (9, 12, 13, 14 and 15) on each day's data. Setups 1-7 were removed on
23 Dec 2026 (their code is in the git history).

Run from the dashboard (Backtest tab) or by hand on combined option CSVs (same columns as the
Data explorer / Full_data export: timestamp, symbol, strike, type, open, high, low, close, oi,
delta, underlying_spot, ...). Each run replaces that day's rows in the journal.

    python analysis/setups_backtest.py Full_data_2026-11-02.csv [more.csv ...]

Setup 9 - round level crossed on high volume (own rules, see run_round):
  Signal : a 5-min spot candle (from 09:15) closes above a round 100 level after the previous candle closed
           below it -> CE; closes below one after the previous closed above it -> PE. Bars closing 09:30-14:45.
  Volume : the level's own option (25800 CE when spot crosses up through 25,800; 25800 PE when it crosses
           down) traded at least 4x its usual volume on that candle: the candle's 5-min volume vs the
           average 1-min volume of the 30 minutes before it, x 5.
  Trade  : the option 200 pts in the money (25600 CE / 26000 PE), from the nearest expiry at least 2 days
           away (so next week's on Monday and Tuesday). Bought at the signal candle's close.
  Exit   : option -5% (stop); once the option has been +10% the stop moves to entry + 2 (from the next
           minute); option +40% (target); 14:45. One position at a time.
  Found on 3 years of data (Nov 2023 - Nov 2026): 108 trades, +981 pts after costs, profit factor 2.0,
  positive in 2024, 2025 and 2026. Live forward test from 11 Dec 2026.

Setup 12 - 15-min engulfing candle at a round level (own rules, see run_engulf):
  Signal : on 15-min spot candles closing 09:44-14:29: an engulfing candle of the opposite colour that opens at or
           beyond the previous close and closes beyond the previous open (bullish -> CE, bearish -> PE).
  Filter : engulfing body 30-70 pts, previous body >= 5, no wick of the engulfing candle bigger than its body, its
           high-low range touches a multiple of 50; the candle before the pattern has its low above the pattern's low
           (CE) / high below the pattern's high (PE); the close is >= 20 pts from the day's high (CE) / low (PE)
           so far and >= 30 pts before the next multiple of 100 in the trade's direction.
  Trade  : next calendar week's expiry, nearest multiple-of-100 strike at least 80 pts in the money, bought at the
           signal candle's close. One position at a time.
  Exit   : spot below the engulfing candle's low (CE) / above its high (PE); at every 15-min close the stop moves to
           option close - 10, only once that is above entry and never down; 15:15. No target.
           Live, the executor also holds a safety stop 30% below entry (without one it would set its own 5%, which
           ruins this setup) and squares off at 15:10. No backtest trade ever reached the 30%.
  Found on data up to 22 Dec 2026 (Nov 2023 - 19 Nov 2026: 109 trades, +1,106 pts after costs, profit factor 2.0).
  Needs the INDEX files (spot high/low), so it doesn't run on uploaded CSVs.

Setup 13 - 15-min morning / evening star with a doji (own rules, see run_star):
  Signal : three 15-min spot candles in a row, the third closing 09:59-14:59. The first has a body >= 20 pts; the
           middle one is a doji (body <= 15% of its high-low range and <= 30% of the first body); the third has the
           opposite colour to the first, closes at or past the middle of the first body, and its bigger wick is at
           most half its own body. Red-doji-green = morning star -> CE, green-doji-red = evening star -> PE.
  Trade  : next calendar week's expiry, nearest multiple-of-100 strike at least 80 pts in the money, bought at the
           third candle's close. One position at a time.
  Exit   : spot below the doji's low (CE) / above its high (PE); once the option has been +15 pts the stop is the
           buy price (from the next minute); 60 minutes after the signal; 15:15. No target, no trail.
           Live, the executor also holds a safety stop 30% below entry (the deepest backtest dip was 26%) and
           squares off at 15:10.
  Found on data up to 22 Dec 2026 (Nov 2023 - Dec 2026: 128 trades, +1,389 pts before costs, profit factor 2.5).
  Needs the INDEX files, like setup 12.

Setup 14 - 15-min sideways range, broken by 12:30 (own rules, see run_range):
  Signal : six 15-min spot candles of the same day in a row stay inside a band not wider than 1.96 x ATR(14) of the
           15-min candles, with at least 2 highs in its top 20% and 2 lows in its bottom 20%. The next candle closes
           more than 0.1 ATR beyond the band, with a body of at least half its high-low range, no later than 12:30
           (closes 11:00-12:30). Up -> CE, down -> PE. Not within 6 candles of an earlier breakout to the same side.
  Filter : no trade when the previous trading day's high-low range was above 1.6% of the spot price.
  Trade  : next calendar week's expiry, nearest multiple-of-100 strike at least 80 pts in the money, bought at the
           breakout candle's close. One position at a time.
  Exit   : option -10% (stop); once the option has been +20% the stop is the buy price; option +40% (target); 15:15.
           Live, the executor squares off at 15:10.
  Found on data up to 22 Dec 2026 (Nov 2023 - Dec 2026: 162 trades, +2,199 pts before costs, profit factor 2.2).
  Needs the INDEX files, also of the days before (for the ATR).

Setup 15 - 9 / 26 EMA cross on 5-min candles, a scalp (own rules, see run_ema):
  Signal : a 5-min spot candle closing 09:20-15:00 on which EMA 9 crosses EMA 26 (of the closes, carried on over the
           days), with a body above 20 pts in the cross direction. Up -> CE, down -> PE.
  Filter : all three: (1) the market isn't fast already: ATR(14) of the 5-min candles before the signal at most 13.8%
           of the average high-low range of the last 10 trading days; (2) the day's opening gap isn't more than 20 pts
           (at NIFTY 25,000) against the trade; (3) PCR moved the trade's way in the last 15 minutes: the log change is
           above 0.013 for a CE, below -0.013 for a PE (OI of the nearest expiry, 100-strikes within 1,000 pts of spot,
           only contracts that have OI at both times: a strike added during the day must not look like a jump).
  Trade  : next calendar week's expiry, the multiple-of-100 strike closest to the money with a delta above 0.66, bought
           at the signal candle's close. One position at a time.
  Exit   : option -3% (stop); option +18% (target); 15:15. Live, the executor squares off at 15:10.
  Found on data up to 22 Dec 2026 (Nov 2023 - Dec 2026: 156 trades, +1,877 pts before costs, profit factor 2.9).
  Needs the INDEX files, also of the 10 trading days before, and the options' oi and delta.

Days and expiries: the input can hold several expiries; each setup picks its own per day.
"""
import re
import argparse
import sys
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

FORCED_EXIT = pd.Timedelta("14:45:00")
COST_PTS = 2.0   # brokerage + STT + exchange + GST + stamp + ~1 pt slippage, per round trip
SR9_SETUP = "9_round_level_volume"
SR12_SETUP = "12_engulfing_round_level"
SR13_SETUP = "13_star_doji"
SR14_SETUP = "14_range_breakout"
SR15_SETUP = "15_ema_cross"
ALL_SETUPS = [SR9_SETUP, SR12_SETUP, SR13_SETUP, SR14_SETUP, SR15_SETUP]
R9_FOUND_UNTIL = pd.Timestamp("2026-12-10").date()     # setup 9 was found on data up to this day
# setup 9 (run_round)
R9_MIN_DTE = 2                                          # nearest expiry at least this many days away
R9_STEP, R9_TF, R9_VOL_MULT, R9_VOL_LOOKBACK, R9_ITM = 100, 5, 4.0, 30, 200
R9_STOP_PCT, R9_BE_TRIGGER_PCT, R9_BE_PLUS, R9_TARGET_PCT = 5.0, 10.0, 2.0, 40.0
# setup 12 (run_engulf); minutes are counted from 09:15
E12_FOUND_UNTIL = pd.Timestamp("2026-12-22").date()    # setup 12 was found on data up to this day
E12_BODY, E12_FIRST_BODY, E12_LEVEL_STEP, E12_MIN_ITM = (30, 70), 5, 50, 80
E12_ROOM_DAY, E12_ROOM_100, E12_TRAIL = 20, 30, 10.0
E12_LAST_SIGNAL, E12_LAST_MINUTE = 315, 360             # no signal after 14:30; out on the 15:15 candle
E12_SAFETY_SL_PCT = 30.0                                # live only: the stop the executor holds at Zerodha
# setup 13 (run_star)
S13_FOUND_UNTIL = pd.Timestamp("2026-12-22").date()    # setup 13 was found on data up to this day
S13_FIRST_BODY, S13_MID_BODY, S13_DOJI, S13_COVER, S13_WICK = 20, 0.30, 0.15, 0.50, 0.50
S13_MIN_ITM, S13_BE_TRIGGER, S13_HOLD = 80, 15.0, 60    # points, points, minutes
S13_LAST_SIGNAL, S13_LAST_MINUTE = 344, 360             # no signal after 15:00; out on the 15:15 candle
S13_SAFETY_SL_PCT = 30.0                                # live only: the stop the executor holds at Zerodha
# setup 14 (run_range)
S14_FOUND_UNTIL = pd.Timestamp("2026-12-22").date()    # setup 14 was found on data up to this day
S14_CANDLES, S14_WIDTH, S14_EDGE, S14_TOUCHES = 6, 0.8 * 6 ** 0.5, 0.2, 2     # the range; width in ATRs
S14_BREAK, S14_BODY, S14_GAP = 0.1, 0.5, 6              # close beyond by (ATRs), body / range, candles between signals
S14_ATR, S14_ATR_DAYS, S14_ATR_MIN_DAYS = 14, 10, 3     # ATR length; earlier days it is warmed up on
S14_MIN_ITM, S14_STOP_PCT, S14_BE_TRIGGER_PCT, S14_TARGET_PCT = 80, 10.0, 20.0, 40.0
S14_MAX_PREV_RANGE_PCT = 1.6                            # no trade the day after a bigger high-low range
S14_LAST_SIGNAL, S14_LAST_MINUTE = 194, 360             # no signal after 12:30; out on the 15:15 candle
# setup 15 (run_ema)
S15_FOUND_UNTIL = pd.Timestamp("2026-12-22").date()    # setup 15 was found on data up to this day
S15_TF, S15_EMA, S15_BODY = 5, (9, 26), 20              # candle minutes, EMA lengths, smallest body (points)
S15_ATR, S15_DAYS, S15_MAX_ATR = 14, 10, 0.138          # ATR length; earlier days needed; ATR / their average range
S15_MAX_GAP_AGAINST = 20                                # opening gap against the trade, points at NIFTY 25,000
S15_PCR_MIN, S15_PCR_BACK, S15_PCR_WIDTH = 0.013, 15, 1000     # log change, minutes back, strikes within (points)
S15_DELTA, S15_STOP_PCT, S15_TARGET_PCT = 0.66, 3.0, 18.0
S15_LAST_SIGNAL, S15_LAST_MINUTE = 344, 360             # no signal after 15:00; out on the 15:15 candle
INDEX_BAD_DAYS = {"2026-10-23"}                         # wrong index prices
INDEX_NO_AUCTION_FROM = "2026-08-03"                    # from this day the index after 15:15 is unusable
NEEDED = ["timestamp", "symbol", "strike", "type", "high", "low", "close", "volume", "underlying_spot"]
EXPIRY_RE = re.compile(r"^[A-Z]+(\d{2}[A-Z]{3}\d{2})")
_INDEX_CACHE = {}


def journal_path() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from analysis.data import data_root
    return data_root() / "BACKTEST" / "setups_journal.csv"


def load_csvs(paths) -> pd.DataFrame:
    return pd.concat([pd.read_csv(p, encoding="utf-8-sig", parse_dates=["timestamp"]) for p in paths])


def index_days(index_dir, days, cols=None) -> pd.DataFrame:
    """The INDEX 1-min files of `days` (dates) concatenated; each file is read once per process (re-read if it
    changed). Reading only the needed days matters: with years of INDEX files a full read took seconds."""
    fr = []
    for day in sorted(set(days)):
        for f in Path(index_dir).glob(f"*_INDEX_{day}_1min.csv"):
            key = (str(f), f.stat().st_mtime, tuple(cols) if cols else None)
            if key not in _INDEX_CACHE:
                _INDEX_CACHE[key] = pd.read_csv(f, usecols=cols, parse_dates=["timestamp"])
            fr.append(_INDEX_CACHE[key])
    return pd.concat(fr, ignore_index=True) if fr else pd.DataFrame()


def _spot_close(d: pd.DataFrame, index_dir=None) -> pd.Series:
    """Spot close per minute: the INDEX files where they have the minute, else the options' underlying_spot."""
    s = d.groupby("timestamp").underlying_spot.first()
    if index_dir and Path(index_dir).exists():
        fr = index_days(index_dir, pd.to_datetime(d.timestamp).dt.date.unique(), ["timestamp", "close"])
        if len(fr):
            i = fr.dropna().drop_duplicates("timestamp").set_index("timestamp").close
            s = i.combine_first(s)
    return s.dropna().sort_index()


def _r9_exit(path: pd.DataFrame, entry: float):
    """Setup 9 exit on the option's 1-min candles after entry: -5% stop, moved to entry + 2 once the option has
    been +10% (from the next minute); +40% target; else the last candle (14:44 = the 14:45 square-off)."""
    stop, tgt, moved = entry * (1 - R9_STOP_PCT / 100), entry * (1 + R9_TARGET_PCT / 100), False
    lo, hi = path.low.values, path.high.values
    for j in range(len(path)):
        if lo[j] <= stop:
            return stop, j, "breakeven_stop" if moved else "option_stop_5pct", moved
        if hi[j] >= tgt:
            return tgt, j, "option_target_40pct", moved
        if not moved and hi[j] >= entry * (1 + R9_BE_TRIGGER_PCT / 100):
            stop, moved = entry + R9_BE_PLUS, True
    last = path.index[-1]
    why = "forced_14:45" if last - last.normalize() >= FORCED_EXIT - pd.Timedelta("1min") else "data_end_open"
    return path.close.iat[-1], len(path) - 1, why, moved


def run_round(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 9 trades (see the module docstring). `pending` (a list) collects a signal on the data's last
    minute (live: the alert goes out at the signal candle's close). `armed` (a list) collects trades still open
    at the data's end whose stop has moved to entry + 2 (live: the executor gets that stop as an UPDATE)."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low", "volume", "underlying_spot"]
    if any(c not in raw for c in cols):
        return pd.DataFrame()
    d = select_chain(raw, R9_MIN_DTE)
    if d.empty:
        return pd.DataFrame()
    d = d[cols].copy()
    d["timestamp"] = pd.to_datetime(d.timestamp)
    d = d[d.timestamp.dt.strftime("%H:%M") <= "15:29"]
    d["volume"] = pd.to_numeric(d.volume, errors="coerce").fillna(0)
    spot = _spot_close(d, index_dir)
    ser = {k: g.drop_duplicates("timestamp").set_index("timestamp").sort_index()
           for k, g in d.groupby([d.timestamp.dt.date, "strike", "type"])}
    last_ts = d.timestamp.max()
    trades, free = [], pd.Timestamp.min
    step, tf = R9_STEP, pd.Timedelta(minutes=R9_TF)
    for day, sp in spot.groupby(spot.index.date):
        start = pd.Timestamp(day) + pd.Timedelta("09:15:00")
        sp = sp[sp.index >= start]
        if len(sp) < 2:
            continue
        b = (sp.index - start) // tf
        bc = sp.groupby(b).last()
        bend = sp.index.to_series().groupby(b).max()
        for i in range(1, len(bc)):
            ts, c, p = bend.iat[i], bc.iat[i], bc.iat[i - 1]
            if ts != start + tf * (int(bc.index[i]) + 1) - pd.Timedelta("1min"):
                continue                                   # bar not complete (live: its last minute isn't in)
            tod = ts - ts.normalize()
            if tod < pd.Timedelta("09:30:00") or tod > FORCED_EXIT:
                continue
            up, dn = np.floor(c / step) * step, np.ceil(c / step) * step
            for side, L, crossed in (("CE", up, p < up <= c), ("PE", dn, p > dn >= c)):
                if not crossed or ts <= free:
                    continue
                lvl = ser.get((day, int(L), side))
                if lvl is None or ts not in lvl.index:
                    continue
                v = lvl.volume.loc[ts - tf + pd.Timedelta("1min"): ts].sum()
                avg = lvl.volume.loc[ts - tf - pd.Timedelta(minutes=R9_VOL_LOOKBACK) + pd.Timedelta("1min"):
                                     ts - tf].mean() * R9_TF
                if not (avg > 0) or v / avg < R9_VOL_MULT:
                    continue
                k = int(L - R9_ITM) if side == "CE" else int(L + R9_ITM)
                tr = ser.get((day, k, side))
                if tr is None or ts not in tr.index:
                    continue
                entry = float(tr.close.loc[ts])
                detail = f"cross {'up' if side == 'CE' else 'down'} {L:.0f} · volume {v / avg:.1f}x"
                if pending is not None and ts == last_ts:
                    pending.append(dict(day=day, signal=ts, symbol=tr.symbol.iat[0], side=side, signal_close=entry,
                                        spot=c, spot_stop=None, spot_target=None, sl=entry * (1 - R9_STOP_PCT / 100),
                                        tp=entry * (1 + R9_TARGET_PCT / 100), detail=detail))
                path = tr.loc[ts + pd.Timedelta("1min"): ts.normalize() + FORCED_EXIT - pd.Timedelta("1min")]
                if path.empty:
                    continue
                exit_px, j, why, moved = _r9_exit(path, entry)
                if armed is not None and why == "data_end_open" and moved:
                    armed.append(dict(day=day, signal=ts, symbol=tr.symbol.iat[0], side=side, entry_px=entry,
                                      sl=entry + R9_BE_PLUS))
                free = path.index[j]
                pnl = exit_px - entry
                trades.append(dict(day=day, signal=ts, entry=ts, exit=path.index[j], symbol=tr.symbol.iat[0],
                                   side=side, entry_px=round(entry, 2), exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                                   net=round(pnl - COST_PTS, 2), mins=int((path.index[j] - ts).total_seconds() // 60),
                                   exit_reason=why, detail=detail))
    return pd.DataFrame(trades)


def _candles15(g: pd.DataFrame) -> pd.DataFrame:
    """One day's 1-min spot rows (with `m` = minutes since 09:15) as 15-min candles, index = candle number."""
    return g.sort_values("m").groupby(g.m // 15).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"),
                                                     c=("close", "last"), last=("m", "max"), n=("m", "size"))


def _spot_ohlc(index_dir, day) -> pd.DataFrame:
    """A day's 1-min spot open/high/low/close, 09:15-15:29, from its INDEX file (empty when there is none)."""
    s = index_days(index_dir, [day], ["timestamp", "open", "high", "low", "close"])
    if s.empty:
        return s
    s = s.dropna(subset=["close"]).drop_duplicates("timestamp")
    m = s.timestamp.dt.hour * 60 + s.timestamp.dt.minute - 555
    return s.assign(m=m)[m.between(0, 374)].sort_values("m")


def _engulf_setup(cs: pd.DataFrame, b: int, prev_last) -> dict:
    """The setup-12 trade on the 15-min candle number `b` of `cs` (its candles so far), or None. `prev_last` is
    the previous trading day's last candle (up to 15:14): the candle before the pattern for a 09:44 signal."""
    if b not in cs.index or b - 1 not in cs.index:
        return None
    x, p = cs.loc[b], cs.loc[b - 1]
    before = cs.loc[b - 2] if b - 2 in cs.index else prev_last if b == 1 else None
    if before is None:
        return None
    k = 1 if x.c > x.o else -1                                                     # +1 bullish -> CE, -1 bearish -> PE
    body, pbody = (x.c - x.o) * k, (p.o - p.c) * k
    if not (E12_BODY[0] <= body <= E12_BODY[1] and pbody >= E12_FIRST_BODY         # opposite colours, real bodies
            and (x.o - p.c) * k <= 0 and (x.c - p.o) * k > 0):                     # opens at/beyond, closes beyond
        return None
    if max(x.h - max(x.o, x.c), min(x.o, x.c) - x.l) > body:                       # a wick bigger than the body
        return None
    level = np.floor(x.h / E12_LEVEL_STEP) * E12_LEVEL_STEP                        # touches a multiple of 50
    if level < x.l:
        return None
    day = cs.loc[:b]
    if k > 0:
        ok = before.l > min(x.l, p.l) and day.h.max() - x.c >= E12_ROOM_DAY
        nxt = np.floor(x.c / 100) * 100 + 100
        strike = np.floor((x.c - E12_MIN_ITM) / 100) * 100
    else:
        ok = before.h < max(x.h, p.h) and x.c - day.l.min() >= E12_ROOM_DAY
        nxt = np.ceil(x.c / 100) * 100 - 100
        strike = np.ceil((x.c + E12_MIN_ITM) / 100) * 100
    if not ok or abs(nxt - x.c) < E12_ROOM_100:
        return None
    return dict(side="CE" if k > 0 else "PE", stop=x.l if k > 0 else x.h, strike=int(strike), spot=x.c, level=level)


def _e12_exit(path: pd.DataFrame, spot: pd.DataFrame, entry: float, side: str, stop: float):
    """Setup 12 exit on the option's 1-min candles after entry: the trail stop (at each 15-min close: close - 10,
    only once above entry, never down), spot through the engulfing candle's low / high, else the last candle.
    Returns (exit price, row, reason, last trail stop or None)."""
    sl, ce = None, side == "CE"
    s = spot.set_index("m")[["low", "high"]].reindex(range(375)).ffill()
    lo, hi = s.low.values, s.high.values
    for j, r in enumerate(path.itertuples()):
        if sl is not None and r.low <= sl:
            return min(sl, r.high), j, "trail_stop_15min", sl
        if (lo[r.m] < stop) if ce else (hi[r.m] > stop):
            return r.close, j, "engulfing_candle_broken", sl
        if r.m % 15 == 14 and r.close - E12_TRAIL > entry:
            sl = max(sl or 0, r.close - E12_TRAIL)
    why = "forced_15:15" if path.m.iat[-1] >= E12_LAST_MINUTE else "data_end_open"
    return path.close.iat[-1], len(path) - 1, why, sl


def _next_week_chain(raw: pd.DataFrame) -> pd.DataFrame:
    """The option rows of next calendar week's expiry with `day`, `m` (minutes since 09:15) and `exp`."""
    d = raw[["timestamp", "strike", "type", "symbol", "close", "high", "low"]].copy()
    d["timestamp"] = pd.to_datetime(d.timestamp)
    d = d.dropna(subset=["close", "high", "low"])
    d["day"] = d.timestamp.dt.normalize()
    d["m"] = d.timestamp.dt.hour * 60 + d.timestamp.dt.minute - 555
    d["exp"] = pd.to_datetime(d.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    monday = d.day - pd.to_timedelta(d.day.dt.weekday, unit="D")
    return d[(d.exp - monday).dt.days.between(7, 13)]


def run_engulf(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 12 trades (see the module docstring). Needs the INDEX files (spot high/low), so it gives nothing for
    uploaded CSVs. `pending` (a list) collects a signal on the data's last minute (live alerts). `armed` (a list)
    collects trades still open at the data's end that have a trail stop (live: sent to the executor)."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low"]
    if any(c not in raw for c in cols) or raw.empty or not index_dir or not Path(index_dir).exists():
        return pd.DataFrame()
    d = _next_week_chain(raw)
    last_ts = pd.to_datetime(raw.timestamp).max()
    trades = []
    for day, g in d.groupby("day"):
        g = g[g.exp == g.exp.min()]
        spot = _spot_ohlc(index_dir, day.date())
        if spot.empty:
            continue
        prev_last = None
        for back in range(1, 11):                                        # previous trading day (skip frozen files)
            q = _spot_ohlc(index_dir, (day - pd.Timedelta(days=back)).date())
            if len(q) >= 300 and q.close.nunique() >= 20:
                prev_last = _candles15(q[q.m < 360]).iloc[-1]
                break
        spot = spot[spot.m <= int((min(last_ts, day + pd.Timedelta("15:29:00")) - day).total_seconds() // 60) - 555]
        cs, free = _candles15(spot), -1
        ser = {k: x.drop_duplicates("m").sort_values("m") for k, x in g.groupby(["strike", "type"])}
        for b in cs.index:
            m = int(b) * 15 + 14
            if m > E12_LAST_SIGNAL or m < free or cs["last"].at[b] != m or cs.n.at[b] < 14:
                continue
            s = _engulf_setup(cs.loc[:b], b, prev_last)
            opt = ser.get((s["strike"], s["side"])) if s else None
            if opt is None or m not in opt.m.values:
                continue
            ts, entry = day + pd.Timedelta(minutes=m + 555), float(opt.close[opt.m == m].iat[0])
            bull = s["side"] == "CE"
            detail = (f"{'bullish' if bull else 'bearish'} engulfing {ts - pd.Timedelta('14min'):%H:%M}-{ts:%H:%M} "
                      f"at {s['level']:.0f} · SL: spot {'below' if bull else 'above'} {s['stop']:.2f}")
            if pending is not None and ts == last_ts:
                pending.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"],
                                    signal_close=entry, spot=s["spot"], spot_stop=s["stop"], spot_target=None,
                                    sl=entry * (1 - E12_SAFETY_SL_PCT / 100), tp=None, detail=detail))
            path = opt[(opt.m > m) & (opt.m <= E12_LAST_MINUTE)]
            if path.empty:
                continue
            exit_px, j, why, sl = _e12_exit(path, spot, entry, s["side"], s["stop"])
            if armed is not None and why == "data_end_open" and sl is not None:
                armed.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"], entry_px=entry,
                                  sl=sl))
            free, pnl, out = int(path.m.iat[j]), exit_px - entry, path.timestamp.iat[j]
            trades.append(dict(day=day.date(), signal=ts, entry=ts, exit=out, symbol=opt.symbol.iat[0], side=s["side"],
                               entry_px=round(entry, 2), exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                               net=round(pnl - COST_PTS, 2), mins=int((out - ts).total_seconds() // 60),
                               exit_reason=why, detail=detail))
    return pd.DataFrame(trades)


def _star_setup(cs: pd.DataFrame, b: int) -> dict:
    """The setup-13 trade when the 15-min candles b-2, b-1, b are a star with a doji, or None."""
    if any(i not in cs.index or cs.n.at[i] < 14 for i in (b - 2, b - 1, b)):
        return None
    f, mid, x = cs.loc[b - 2], cs.loc[b - 1], cs.loc[b]
    k = 1 if x.c > x.o else -1                                                     # +1 morning -> CE, -1 evening -> PE
    first, doji, body = (f.o - f.c) * k, abs(mid.c - mid.o), (x.c - x.o) * k
    if not (first >= S13_FIRST_BODY and body > 0 and doji <= S13_MID_BODY * first
            and doji <= S13_DOJI * max(mid.h - mid.l, 0.01)):
        return None
    if (x.c - (f.c + k * S13_COVER * first)) * k < 0:                              # closes past half the first body
        return None
    if max(x.h - max(x.o, x.c), min(x.o, x.c) - x.l) > S13_WICK * body:            # a clean third candle
        return None
    stop = mid.l if k > 0 else mid.h
    if (x.c - stop) * k <= 0:
        return None
    strike = np.floor((x.c - S13_MIN_ITM) / 100) * 100 if k > 0 else np.ceil((x.c + S13_MIN_ITM) / 100) * 100
    return dict(side="CE" if k > 0 else "PE", stop=stop, strike=int(strike), spot=x.c)


def _s13_exit(path: pd.DataFrame, spot: pd.DataFrame, entry: float, side: str, stop: float, m0: int):
    """Setup 13 exit on the option's 1-min candles after entry at minute `m0`: the buy price once the option has been
    +15 (from the next minute), spot through the doji's low / high, 60 minutes, else the last candle.
    Returns (exit price, row, reason, stop moved)."""
    moved, ce = False, side == "CE"
    s = spot.set_index("m")[["low", "high"]].reindex(range(375)).ffill()
    lo, hi = s.low.values, s.high.values
    for j, r in enumerate(path.itertuples()):
        if moved and r.low <= entry:
            return min(entry, r.high), j, "stop_at_buy_price", moved
        if (lo[r.m] < stop) if ce else (hi[r.m] > stop):
            return r.close, j, "doji_broken", moved
        if r.m >= m0 + S13_HOLD:
            return r.close, j, "time_60min", moved
        if r.high >= entry + S13_BE_TRIGGER - 1e-6:
            moved = True
    why = "forced_15:15" if path.m.iat[-1] >= S13_LAST_MINUTE else "data_end_open"
    return path.close.iat[-1], len(path) - 1, why, moved


def run_star(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 13 trades (see the module docstring). Needs the INDEX files, like setup 12. `pending` (a list) collects a
    signal on the data's last minute (live alerts). `armed` (a list) collects trades still open at the data's end
    whose stop has moved to the buy price (live: sent to the executor)."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low"]
    if any(c not in raw for c in cols) or raw.empty or not index_dir or not Path(index_dir).exists():
        return pd.DataFrame()
    d = _next_week_chain(raw)
    last_ts = pd.to_datetime(raw.timestamp).max()
    trades = []
    for day, g in d.groupby("day"):
        g = g[g.exp == g.exp.min()]
        spot = _spot_ohlc(index_dir, day.date())
        if spot.empty:
            continue
        spot = spot[spot.m <= int((min(last_ts, day + pd.Timedelta("15:29:00")) - day).total_seconds() // 60) - 555]
        cs, free = _candles15(spot), -1
        ser = {k: x.drop_duplicates("m").sort_values("m") for k, x in g.groupby(["strike", "type"])}
        for b in cs.index:
            m = int(b) * 15 + 14
            if m > S13_LAST_SIGNAL or m < free or cs["last"].at[b] != m:
                continue
            s = _star_setup(cs, b)
            opt = ser.get((s["strike"], s["side"])) if s else None
            if opt is None or m not in opt.m.values:
                continue
            ts, entry = day + pd.Timedelta(minutes=m + 555), float(opt.close[opt.m == m].iat[0])
            bull = s["side"] == "CE"
            detail = (f"{'morning' if bull else 'evening'} star {ts - pd.Timedelta('44min'):%H:%M}-{ts:%H:%M} "
                      f"· SL: spot {'below' if bull else 'above'} {s['stop']:.2f} (doji)")
            if pending is not None and ts == last_ts:
                pending.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"],
                                    signal_close=entry, spot=s["spot"], spot_stop=s["stop"], spot_target=None,
                                    sl=entry * (1 - S13_SAFETY_SL_PCT / 100), tp=None, detail=detail))
            path = opt[(opt.m > m) & (opt.m <= S13_LAST_MINUTE)]
            if path.empty:
                continue
            exit_px, j, why, moved = _s13_exit(path, spot, entry, s["side"], s["stop"], m)
            if armed is not None and why == "data_end_open" and moved:
                armed.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"], entry_px=entry,
                                  sl=entry))
            free, pnl, out = int(path.m.iat[j]), exit_px - entry, path.timestamp.iat[j]
            trades.append(dict(day=day.date(), signal=ts, entry=ts, exit=out, symbol=opt.symbol.iat[0], side=s["side"],
                               entry_px=round(entry, 2), exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                               net=round(pnl - COST_PTS, 2), mins=int((out - ts).total_seconds() // 60),
                               exit_reason=why, detail=detail))
    return pd.DataFrame(trades)


def _history15(index_dir, day) -> list:
    """The 15-min candles of up to S14_ATR_DAYS trading days before `day`, oldest first."""
    out = []
    for back in range(1, 26):
        d = (day - pd.Timedelta(days=back)).date()
        if str(d) in INDEX_BAD_DAYS:                                      # (weekends can have a special session)
            continue
        q = _spot_ohlc(index_dir, d)
        if len(q) < 300 or q.close.nunique() < 20:                       # none, or a frozen file (holiday)
            continue
        out.append(_candles15(q[q.m < 360] if str(d) >= INDEX_NO_AUCTION_FROM else q))
        if len(out) == S14_ATR_DAYS:
            break
    return out[::-1]


def _atr15(history: list, cs: pd.DataFrame) -> pd.Series:
    """ATR after each 15-min candle of `cs`, carried on from the earlier days in `history`."""
    a = pd.concat([*history, cs])
    prev = a.c.shift().fillna(a.c.iat[0])
    tr = np.maximum(a.h, prev) - np.minimum(a.l, prev)
    return tr.ewm(alpha=1 / S14_ATR, adjust=False).mean().iloc[-len(cs):]


def _range_setup(cs: pd.DataFrame, b: int, atr: float) -> dict:
    """The setup-14 breakout on the 15-min candle number `b` of `cs`, or None. `atr`: the ATR before that candle."""
    box = range(b - S14_CANDLES, b)
    if any(i not in cs.index or cs.n.at[i] < 14 for i in (*box, b)):
        return None
    r, x = cs.loc[list(box)], cs.loc[b]
    top, low = r.h.max(), r.l.min()
    w = top - low
    if x.h <= x.l or w > S14_WIDTH * atr:
        return None
    if (r.h >= top - S14_EDGE * w).sum() < S14_TOUCHES or (r.l <= low + S14_EDGE * w).sum() < S14_TOUCHES:
        return None
    if x.c > top + S14_BREAK * atr:
        k = 1
    elif x.c < low - S14_BREAK * atr:
        k = -1
    else:
        return None
    if (x.c - x.o) * k < S14_BODY * (x.h - x.l):
        return None
    strike = np.floor((x.c - S14_MIN_ITM) / 100) * 100 if k > 0 else np.ceil((x.c + S14_MIN_ITM) / 100) * 100
    return dict(side="CE" if k > 0 else "PE", top=top, low=low, strike=int(strike), spot=x.c)


def _s14_exit(path: pd.DataFrame, entry: float):
    """Setup 14 exit on the option's 1-min candles after entry: -10% stop, moved to the buy price once the option has
    been +20%; +40% target; else the last candle. Returns (exit price, row, reason, stop moved)."""
    stop, tgt, moved = entry * (1 - S14_STOP_PCT / 100), entry * (1 + S14_TARGET_PCT / 100), False
    for j, r in enumerate(path.itertuples()):
        if r.low <= stop:
            return min(stop, r.high), j, "stop_at_buy_price_20pct" if moved else "option_stop_10pct", moved
        if r.high >= tgt:
            return tgt, j, "option_target_40pct", moved
        if not moved and r.high >= entry * (1 + S14_BE_TRIGGER_PCT / 100):
            stop, moved = entry, True
            if r.close <= stop:                                          # came back within the same minute
                return stop, j, "stop_at_buy_price_20pct", moved
    why = "forced_15:15" if path.m.iat[-1] >= S14_LAST_MINUTE else "data_end_open"
    return path.close.iat[-1], len(path) - 1, why, moved


def run_range(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 14 trades (see the module docstring). Needs the INDEX files, also of the days before. `pending` (a list)
    collects a signal on the data's last minute (live alerts). `armed` (a list) collects trades still open at the
    data's end whose stop has moved to the buy price (live: sent to the executor)."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low"]
    if any(c not in raw for c in cols) or raw.empty or not index_dir or not Path(index_dir).exists():
        return pd.DataFrame()
    d = _next_week_chain(raw)
    last_ts = pd.to_datetime(raw.timestamp).max()
    trades = []
    for day, g in d.groupby("day"):
        g = g[g.exp == g.exp.min()]
        spot = _spot_ohlc(index_dir, day.date())
        if spot.empty or str(day.date()) in INDEX_BAD_DAYS:
            continue
        spot = spot[spot.m <= int((min(last_ts, day + pd.Timedelta("15:29:00")) - day).total_seconds() // 60) - 555]
        cs = _candles15(spot)
        if cs.empty or cs.index[-1] < S14_CANDLES:                       # too early in the day for a signal
            continue
        history = _history15(index_dir, day)
        if len(history) < S14_ATR_MIN_DAYS:
            if pending is not None and day == last_ts.normalize():       # live: say so instead of staying silent
                raise RuntimeError(f"only {len(history)} earlier day(s) of INDEX files, the ATR needs "
                                   f"{S14_ATR_MIN_DAYS}")
            continue
        atr, prev_range = _atr15(history, cs), history[-1].h.max() - history[-1].l.min()
        ser = {k: x.drop_duplicates("m").sort_values("m") for k, x in g.groupby(["strike", "type"])}
        free, last = -1, {"CE": -99, "PE": -99}
        for b in cs.index[cs.index >= S14_CANDLES]:
            m = int(b) * 15 + 14
            if m > S14_LAST_SIGNAL or cs["last"].at[b] != m or b - 1 not in cs.index:
                continue
            s = _range_setup(cs, b, atr.at[b - 1])
            if s is None:
                continue
            again, last[s["side"]] = b - last[s["side"]] <= S14_GAP, b
            if prev_range > S14_MAX_PREV_RANGE_PCT / 100 * s["spot"]:    # the day after a big day: too wild for the stop
                continue
            opt = ser.get((s["strike"], s["side"]))
            if again or m < free or opt is None or m not in opt.m.values:
                continue
            ts, entry = day + pd.Timedelta(minutes=m + 555), float(opt.close[opt.m == m].iat[0])
            bull = s["side"] == "CE"
            detail = (f"range {s['low']:.0f}-{s['top']:.0f} "
                      f"({ts - pd.Timedelta(minutes=14 + 15 * S14_CANDLES):%H:%M}-{ts - pd.Timedelta('15min'):%H:%M}) "
                      f"broken {'up' if bull else 'down'}")
            if pending is not None and ts == last_ts:
                pending.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"],
                                    signal_close=entry, spot=s["spot"], spot_stop=None, spot_target=None,
                                    sl=entry * (1 - S14_STOP_PCT / 100), tp=entry * (1 + S14_TARGET_PCT / 100),
                                    detail=detail))
            path = opt[(opt.m > m) & (opt.m <= S14_LAST_MINUTE)]
            if path.empty:
                continue
            exit_px, j, why, moved = _s14_exit(path, entry)
            if armed is not None and why == "data_end_open" and moved:
                armed.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=s["side"], entry_px=entry,
                                  sl=entry))
            free, pnl, out = int(path.m.iat[j]), exit_px - entry, path.timestamp.iat[j]
            trades.append(dict(day=day.date(), signal=ts, entry=ts, exit=out, symbol=opt.symbol.iat[0], side=s["side"],
                               entry_px=round(entry, 2), exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                               net=round(pnl - COST_PTS, 2), mins=int((out - ts).total_seconds() // 60),
                               exit_reason=why, detail=detail))
    return pd.DataFrame(trades)


def _history_days(index_dir, day, count: int) -> list:
    """The 1-min spot rows of up to `count` trading days before `day`, oldest first (bad and frozen days skipped)."""
    out = []
    for back in range(1, 2 * count + 16):
        d = (day - pd.Timedelta(days=back)).date()
        if str(d) in INDEX_BAD_DAYS:
            continue
        q = _spot_ohlc(index_dir, d)
        if len(q) < 300 or q.close.nunique() < 20:                       # none, or a frozen file (holiday)
            continue
        out.append(q[q.m < 360] if str(d) >= INDEX_NO_AUCTION_FROM else q)
        if len(out) == count:
            break
    return out[::-1]


def _candles5(g: pd.DataFrame) -> pd.DataFrame:
    """One day's 1-min spot rows as 5-min candles, index = candle number."""
    return g.groupby(g.m // S15_TF).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"),
                                        last=("m", "max"), n=("m", "size"))


def _ema_crosses(history: list, spot: pd.DataFrame) -> list:
    """Setup 15's EMA crosses of the day that pass the body, time, fast-market and gap rules (`history`: the earlier
    days' 1-min rows). Each is (minute of the candle's close, +1 up / -1 down, spot close, body)."""
    cs = _candles5(spot)
    a = pd.concat([*(_candles5(q) for q in history), cs])
    fast, slow = (a.c.ewm(span=n, adjust=False).mean() for n in S15_EMA)
    prev = a.c.shift().fillna(a.c.iat[0])
    atr = (np.maximum(a.h, prev) - np.minimum(a.l, prev)).ewm(alpha=1 / S15_ATR, adjust=False).mean().values
    side = np.sign(fast - slow).values
    day_range = np.mean([q.high.max() - q.low.min() for q in history])
    gap = cs.o.iat[0] - history[-1].close.iat[-1]
    out = []
    for i, x in enumerate(cs.itertuples(), start=len(a) - len(cs)):
        m, k = int(x.Index) * S15_TF + S15_TF - 1, int(side[i])
        if x.last != m or x.n < S15_TF - 1 or m > S15_LAST_SIGNAL:       # incomplete candle, or too late
            continue
        if k == 0 or side[i - 1] != -k or (x.c - x.o) * k <= S15_BODY:   # no cross, or a small candle
            continue
        if atr[i - 1] > S15_MAX_ATR * day_range or gap * k * 25000 / x.c <= -S15_MAX_GAP_AGAINST:
            continue
        out.append((m, k, float(x.c), float((x.c - x.o) * k)))
    return out


def _pcr_change(near: pd.DataFrame, m: int, spot: float) -> float:
    """Log change of the OI put-call ratio over the last 15 minutes (`near`: the nearest expiry's rows of the day)."""
    q = near[(near.strike - spot).abs() <= S15_PCR_WIDTH]
    now, old = (q[q.m == t].drop_duplicates(["strike", "type"]).set_index(["strike", "type"]).oi.dropna()
                for t in (m, max(m - S15_PCR_BACK, 1)))
    both = now.index.intersection(old.index)
    now, old = (s.loc[both].groupby(level="type").sum().reindex(["CE", "PE"]) for s in (now, old))
    if not (now.min(skipna=False) > 0 and old.min(skipna=False) > 0):
        return np.nan
    return float(np.log(now.PE / now.CE) - np.log(old.PE / old.CE))


def _s15_option(ser: dict, m: int, side: str, spot: float):
    """The option rows of the strike closest to the money with a delta above 0.66 at minute `m`, or None."""
    k = 1 if side == "CE" else -1
    for strike in sorted((s for s, t in ser if t == side and (s - spot) * k <= 100), reverse=side == "CE"):
        x = ser[(strike, side)]
        if (x.delta[x.m == m].abs() > S15_DELTA).any():
            return x
    return None


def _s15_exit(path: pd.DataFrame, entry: float):
    """Setup 15 exit on the option's 1-min candles after entry: -3% stop, +18% target, else the last candle.
    Returns (exit price, row, reason)."""
    stop, tgt = entry * (1 - S15_STOP_PCT / 100), entry * (1 + S15_TARGET_PCT / 100)
    for j, r in enumerate(path.itertuples()):
        if r.low <= stop:
            return min(stop, r.high), j, "option_stop_3pct"
        if r.high >= tgt:
            return tgt, j, "option_target_18pct"
    why = "forced_15:15" if path.m.iat[-1] >= S15_LAST_MINUTE else "data_end_open"
    return path.close.iat[-1], len(path) - 1, why


def run_ema(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 15 trades (see the module docstring). Needs the INDEX files, also of the 10 trading days before.
    `pending` (a list) collects a signal on the data's last minute (live alerts). `armed` is ignored: the stop never
    moves."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low", "oi", "delta"]
    if any(c not in raw for c in cols) or raw.empty or not index_dir or not Path(index_dir).exists():
        return pd.DataFrame()
    raw = raw[raw.strike % 100 == 0].reset_index(drop=True)
    d = _next_week_chain(raw)
    d["delta"] = pd.to_numeric(raw.delta, errors="coerce")               # (same row index)
    stamp = pd.to_datetime(raw.timestamp)
    last_ts, raw_day = stamp.max(), stamp.dt.normalize()
    trades = []
    for day, g in d.groupby("day"):
        g = g[g.exp == g.exp.min()]
        spot = _spot_ohlc(index_dir, day.date())
        if spot.empty or str(day.date()) in INDEX_BAD_DAYS:
            continue
        spot = spot[spot.m <= int((min(last_ts, day + pd.Timedelta("15:29:00")) - day).total_seconds() // 60) - 555]
        if spot.empty or spot.m.iat[-1] < S15_TF - 1:                    # the first candle isn't complete
            continue
        history = _history_days(index_dir, day, S15_DAYS)
        if len(history) < S15_DAYS:
            if pending is not None and day == last_ts.normalize():       # live: say so instead of staying silent
                raise RuntimeError(f"only {len(history)} earlier day(s) of INDEX files, it needs {S15_DAYS}")
            continue
        crosses = _ema_crosses(history, spot)
        if not crosses:
            continue
        near = raw[raw_day == day]
        exp = pd.to_datetime(near.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
        near = near[exp == exp[exp >= day].min()]
        at = pd.to_datetime(near.timestamp)
        near = near.assign(m=at.dt.hour * 60 + at.dt.minute - 555, oi=pd.to_numeric(near.oi, errors="coerce"))
        ser = {k: x.drop_duplicates("m").sort_values("m") for k, x in g.groupby(["strike", "type"])}
        free = -1
        for m, k, px, body in crosses:
            chg, side = _pcr_change(near, m, px), "CE" if k > 0 else "PE"
            if m < free or not chg * k > S15_PCR_MIN:
                continue
            opt = _s15_option(ser, m, side, px)
            if opt is None:
                continue
            ts, entry = day + pd.Timedelta(minutes=m + 555), float(opt.close[opt.m == m].iat[0])
            detail = (f"EMA {S15_EMA[0]} crossed {'above' if k > 0 else 'below'} EMA {S15_EMA[1]} · "
                      f"candle {body:.0f} pts · PCR {np.expm1(chg) * 100:+.1f}% in {m - max(m - S15_PCR_BACK, 1)} min")
            if pending is not None and ts == last_ts:
                pending.append(dict(day=day.date(), signal=ts, symbol=opt.symbol.iat[0], side=side, signal_close=entry,
                                    spot=px, spot_stop=None, spot_target=None, sl=entry * (1 - S15_STOP_PCT / 100),
                                    tp=entry * (1 + S15_TARGET_PCT / 100), detail=detail))
            path = opt[(opt.m > m) & (opt.m <= S15_LAST_MINUTE)]
            if path.empty:
                continue
            exit_px, j, why = _s15_exit(path, entry)
            free, pnl, out = int(path.m.iat[j]), exit_px - entry, path.timestamp.iat[j]
            trades.append(dict(day=day.date(), signal=ts, entry=ts, exit=out, symbol=opt.symbol.iat[0], side=side,
                               entry_px=round(entry, 2), exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                               net=round(pnl - COST_PTS, 2), mins=int((out - ts).total_seconds() // 60),
                               exit_reason=why, detail=detail))
    return pd.DataFrame(trades)


def select_chain(raw: pd.DataFrame, min_dte: int) -> pd.DataFrame:
    """Rows of each day's nearest expiry that is at least `min_dte` days away (expiry read from the symbol)."""
    if raw.empty:
        return raw
    day = pd.to_datetime(raw.timestamp).dt.normalize()
    exp = pd.to_datetime(raw.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    ok = (exp - day).dt.days >= min_dte
    pick = exp[ok].groupby(day[ok]).min()
    return raw[ok & (exp == day.map(pick))]


def run_setups(raw: pd.DataFrame, index_dir=None, pending=None, missed=None, armed=None, errors=None) -> pd.DataFrame:
    """All trades of all setups, one row per trade with a `setup` column. `index_dir` (the INDEX folder)
    gives the spot candles; without it setup 9 uses the data's own spot and setups 12-15 find nothing.
    `pending` (a list) collects signals on the data's last minute (live alerts);
    `missed` (a list) stays empty (kept for callers): every signal counts as bought at its close.
    `armed` (a list) collects open trades whose stop has moved: setup 9 to entry + 2, setup 12's trail stop,
    setups 13 and 14 to entry (setup 15's never moves).
    `errors` (a list) collects (setup, text) of a setup 12-15 failure, which never stops the other setups."""
    missing = [c for c in NEEDED if c not in raw]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    out = []
    p9, a9 = [], []
    out.append(run_round(raw, index_dir, pending=p9, armed=a9).assign(setup=SR9_SETUP))
    tag = lambda rows, s: [dict(x, setup=s) for x in rows]
    if pending is not None:
        pending += tag(p9, SR9_SETUP)
    if armed is not None:
        armed += tag(a9, SR9_SETUP)
    for name, run in ((SR12_SETUP, run_engulf), (SR13_SETUP, run_star), (SR14_SETUP, run_range),
                      (SR15_SETUP, run_ema)):
        p, a = [], []
        try:
            t = run(raw, index_dir, pending=p, armed=a).assign(setup=name)
        except Exception as e:  # a problem here must never stop the exits of the other setups' live trades
            if errors is not None:
                errors.append((name, f"{type(e).__name__}: {e}"))
            print(f"{name} failed, the other setups go on:", file=sys.stderr)
            traceback.print_exc()
            continue
        out.append(t)
        if pending is not None:
            pending += tag(p, name)
        if armed is not None:
            armed += tag(a, name)
    out = [t for t in out if len(t)]
    cols = ["setup", "day", "signal", "entry", "exit", "symbol", "side", "entry_px", "exit_px", "pnl", "net", "mins",
            "exit_reason", "detail"]
    return pd.concat(out, ignore_index=True).reindex(columns=cols) if out else pd.DataFrame(columns=cols)


def forward_only(j: pd.DataFrame) -> pd.DataFrame:
    """Journal rows from days after each setup's rule-finding days."""
    if j.empty:
        return j
    found = np.select([j.setup == SR12_SETUP, j.setup == SR13_SETUP, j.setup == SR14_SETUP,
                       j.setup == SR15_SETUP],
                      [E12_FOUND_UNTIL, S13_FOUND_UNTIL, S14_FOUND_UNTIL, S15_FOUND_UNTIL], R9_FOUND_UNTIL)
    return j[j.day.values > found]


def scoreboard(trades: pd.DataFrame):
    """(totals per setup, net points per day x setup). Setups with no trades still get a row."""
    t = trades[trades.setup.isin(ALL_SETUPS)]           # older journal rows of removed setups are ignored
    t = t.assign(day=pd.to_datetime(t.day).dt.date, win=t.net > 0)
    per_day = t.groupby(["setup", "day"]).net.sum().unstack(0).reindex(columns=ALL_SETUPS).sort_index()
    tot = t.groupby("setup").agg(trades=("net", "size"), win_rate=("win", "mean"), net_per_trade=("net", "mean"),
                                 net_total=("net", "sum"), best=("net", "max"), worst=("net", "min"))
    tot = tot.reindex(ALL_SETUPS)
    tot.insert(0, "days", t.day.nunique())
    tot["trades"] = tot.trades.fillna(0).astype(int)
    tot["net_total"] = tot.net_total.fillna(0)
    tot["losing_days"] = (per_day < 0).sum()
    tot["worst_day"] = per_day.min()
    return tot, per_day


def read_journal(path: Path) -> pd.DataFrame:
    if not Path(path).exists():
        return pd.DataFrame(columns=["setup", "day"])
    j = pd.read_csv(path)
    for c in ("signal", "entry", "exit"):
        if c in j:
            j[c] = pd.to_datetime(j[c])
    j["day"] = pd.to_datetime(j.day).dt.date
    return j


def update_journal(trades: pd.DataFrame, days, path: Path) -> pd.DataFrame:
    """Replace `days` in the journal with `trades` (a day with no trades is simply cleared). Rows of removed
    setups are kept: they can't be computed again."""
    days = {pd.Timestamp(x).date() for x in days}
    j = read_journal(path)
    j = j[~(j.day.isin(days) & j.setup.isin(ALL_SETUPS))]
    j = pd.concat([x for x in (j, trades) if len(x)], ignore_index=True) if len(j) or len(trades) else j
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    j.sort_values(["setup", "entry"]).to_csv(path, index=False)
    return read_journal(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="+", help="combined option CSV(s)")
    ap.add_argument("--journal", help="default: <data_dir>/BACKTEST/setups_journal.csv")
    ap.add_argument("--no-save", action="store_true", help="print only, don't update the journal")
    ap.add_argument("--index-dir", help="INDEX folder for the spot candles (default: <data_dir>/NIFTY/INDEX)")
    a = ap.parse_args()

    raw = load_csvs(a.csv)
    trades = run_setups(raw, a.index_dir or journal_path().parent.parent / "NIFTY" / "INDEX")
    for name in ALL_SETUPS:
        t = trades[trades.setup == name]
        print(f"\n### {name}: {len(t)} trades, net {t.net.sum():+.1f} pts")
        if len(t):
            show = t.assign(signal=t.signal.dt.strftime("%d-%b %H:%M"), entry=t.entry.dt.strftime("%H:%M"),
                            exit=t.exit.dt.strftime("%H:%M"))
            print(show.drop(columns=["setup", "day"]).to_string(index=False))
    if a.no_save:
        return
    path = Path(a.journal) if a.journal else journal_path()
    j = update_journal(trades, pd.to_datetime(raw.timestamp).dt.normalize().unique(), path)
    tot, per_day = scoreboard(j)
    print(f"\n=== Running totals ({path}) ===")
    print(tot.round(2).to_string())
    print("\nNet points per day:")
    print(per_day.round(1).to_string())


if __name__ == "__main__":
    main()
