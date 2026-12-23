"""Forward-test the NIFTY option setups (6, 9 and 12) on each day's data. Setups 1-5 and 7 were removed on
23 Dec 2026 (their code is in the git history).

Run from the dashboard (Backtest tab) or by hand on combined option CSVs (same columns as the
Data explorer / Full_data export: timestamp, symbol, strike, type, open, high, low, close, oi,
delta, underlying_spot, ...). Each run replaces that day's rows in the journal.

    python analysis/setups_backtest.py Full_data_2026-11-02.csv [more.csv ...]

Setup 6 - support/resistance + day trend + PCR (own rules, see run_sr):
  Levels : support = biggest PE-OI strike below spot (within 500), previous day's low and close, first
           15-min low, day's low so far; resistance = the same on the call / high side.
  Event  : on each 5-min spot candle 09:30-14:25: bounce (touches support, closes 5+ above it, green) or
           breakout (closes 5+ above a resistance it was below) -> CE; rejection / breakdown -> PE.
  Filter : spot on the trade's side of the day's open, PCR since the open moved at least 0.05 the trade's way,
           spot within 30 pts of the level at the signal, and at least 40 pts of room to the next level.
  Expiry : the nearest one at least 2 days away. So on Monday and Tuesday of an expiry week (Tuesday expiry) it
           trades next week's expiry, and levels / PCR come from that chain. Needs the next expiry collected
           (config: options.NIFTY.expiries: 2); without it those days are skipped.
  Trade  : ITM option (delta 0.55-0.75, closest to 0.62). Bought at the signal candle's close (the price
           the signal recommends) on the next 1-min candle; every signal counts as bought (the executor
           handles the real fill). One position at a time, max 3 trades a day.
  Exit   : spot 15 pts back through the level, the option down 30, the option target premium (opt_target), or
           14:45. The target counts as hit when spot's 1-min high (CE) / low (PE) comes within 5 pts of the next
           level; once spot has been within 20 pts of it, exit if it falls 10 pts from its best since entry.

Setup 9 - round level crossed on high volume (own rules, see run_round):
  Signal : a 5-min spot candle (from 09:15) closes above a round 100 level after the previous candle closed
           below it -> CE; closes below one after the previous closed above it -> PE. Bars closing 09:30-14:45.
  Volume : the level's own option (25800 CE when spot crosses up through 25,800; 25800 PE when it crosses
           down) traded at least 4x its usual volume on that candle: the candle's 5-min volume vs the
           average 1-min volume of the 30 minutes before it, x 5.
  Trade  : the option 200 pts in the money (25600 CE / 26000 PE), same expiry rule as setup 6 (nearest
           expiry >= 2 days away: next week's on Monday and Tuesday). Bought at the signal candle's close.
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
SR6_SETUP = "6_sr_filtered_next_expiry"
SR9_SETUP = "9_round_level_volume"
SR12_SETUP = "12_engulfing_round_level"
ALL_SETUPS = [SR6_SETUP, SR9_SETUP, SR12_SETUP]
SR_FOUND_UNTIL = pd.Timestamp("2026-11-11").date()     # setup 6 was found on data up to this day
R9_FOUND_UNTIL = pd.Timestamp("2026-12-10").date()     # setup 9 was found on data up to this day
# setup 9 (run_round)
R9_STEP, R9_TF, R9_VOL_MULT, R9_VOL_LOOKBACK, R9_ITM = 100, 5, 4.0, 30, 200
R9_STOP_PCT, R9_BE_TRIGGER_PCT, R9_BE_PLUS, R9_TARGET_PCT = 5.0, 10.0, 2.0, 40.0
# setup 12 (run_engulf); minutes are counted from 09:15
E12_FOUND_UNTIL = pd.Timestamp("2026-12-22").date()    # setup 12 was found on data up to this day
E12_BODY, E12_FIRST_BODY, E12_LEVEL_STEP, E12_MIN_ITM = (30, 70), 5, 50, 80
E12_ROOM_DAY, E12_ROOM_100, E12_TRAIL = 20, 30, 10.0
E12_LAST_SIGNAL, E12_LAST_MINUTE = 315, 360             # no signal after 14:30; out on the 15:15 candle
E12_SAFETY_SL_PCT = 30.0                                # live only: the stop the executor holds at Zerodha
SR6_MIN_DTE, SR6_MIN_PCR, SR6_MAX_DIST = 2, 0.05, 30
# setup 6's exit (2026-11-17): target hit when spot's 1-min high/low comes within SR_NEAR_TARGET pts of it;
# once spot is within SR_NEAR_ZONE pts of the target, exit if it falls SR_NEAR_TRAIL pts from its best
SR_NEAR_TARGET, SR_NEAR_ZONE, SR_NEAR_TRAIL = 5, 20, 10
SR_TP_DELTA_MULT = 1.5        # option target premium = signal close + 1.5 x delta x spot points (opt_target)
NEEDED = ["timestamp", "symbol", "strike", "type", "high", "low", "close", "oi", "delta", "underlying_spot"]


def journal_path() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from analysis.data import data_root
    return data_root() / "BACKTEST" / "setups_journal.csv"


def load_csvs(paths) -> pd.DataFrame:
    return pd.concat([pd.read_csv(p, encoding="utf-8-sig", parse_dates=["timestamp"]) for p in paths])


def prepare(d: pd.DataFrame) -> pd.DataFrame:
    """Clean 1-min option rows and add the day, the time of day and |delta|."""
    missing = [c for c in NEEDED if c not in d]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    d = d[NEEDED].copy()
    d["timestamp"] = pd.to_datetime(d.timestamp)
    d = d[d.oi.notna() & d.close.notna()].drop_duplicates(["timestamp", "symbol"])
    d["day"] = d.timestamp.dt.normalize()
    d["tod"] = d.timestamp - d.day
    d = d.sort_values(["symbol", "timestamp"]).reset_index(drop=True)
    d["adelta"] = d.delta.abs()
    return d


# ---------------------------------------------------------------- setup 6: support/resistance + trend + PCR
SR_TOUCH, SR_PIERCE, SR_CONFIRM = 15, 25, 5     # pts: how close counts as a touch, max pierce, close beyond level
SR_WALL_RANGE, SR_ROOM = 500, 40
SR_SPOT_STOP, SR_OPT_STOP, SR_MAX_PER_DAY = 15, 30.0, 3
SR_DELTA = (0.55, 0.75, 0.62)
SUP_LEVELS = ["oi_sup", "pdl", "pdc", "orl", "dlo_prev"]
RES_LEVELS = ["oi_res", "pdh", "pdc", "orh", "dhi_prev"]
EXPIRY_RE = re.compile(r"^[A-Z]+(\d{2}[A-Z]{3}\d{2})")


_INDEX_CACHE = {}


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


def prev_day_levels(days, d: pd.DataFrame, index_dir=None) -> pd.DataFrame:
    """Previous trading day's spot high/low/close for each day, from the INDEX files when given (skipping
    frozen holiday files), else from the option data's own underlying_spot."""
    daily = None
    if index_dir and Path(index_dir).exists() and len(days):
        lo, hi = pd.Timestamp(min(days)) - pd.Timedelta(days=20), pd.Timestamp(max(days))
        f = index_days(index_dir, [x.date() for x in pd.date_range(lo, hi)], ["timestamp", "high", "low", "close"])
        if len(f):
            f = f.drop_duplicates("timestamp")
            f = f[f.timestamp.dt.time < pd.Timestamp("15:30").time()]
            g = f.groupby(f.timestamp.dt.normalize())
            daily = g.agg(h=("high", "max"), l=("low", "min"), c=("close", "last"))[g.close.nunique() > 5]
    if daily is None or daily.empty:
        s = d.groupby("timestamp").underlying_spot.first()
        s = s[s.index.time < pd.Timestamp("15:30").time()]
        g = s.groupby(s.index.normalize())
        daily = pd.DataFrame({"h": g.max(), "l": g.min(), "c": g.last()})[g.nunique() > 5]
    out = {}
    for day in days:
        before = daily[daily.index < day]
        out[day] = before.iloc[-1].values if len(before) else (np.nan,) * 3
    return pd.DataFrame.from_dict(out, orient="index", columns=["pdh", "pdl", "pdc"])


def _sr_market(d: pd.DataFrame, index_dir=None) -> pd.DataFrame:
    """Per-minute spot, day open, levels and PCR for setup 6."""
    M = pd.DataFrame({"spot": d.groupby("timestamp").underlying_spot.first()})
    M["day"] = M.index.normalize()
    M = M.join(prev_day_levels(sorted(M.day.unique()), d, index_dir), on="day")
    tod = pd.TimedeltaIndex(M.index - M.day.values)
    g = M.groupby("day")
    M["dopen"] = g.spot.transform("first")
    M["dhi_prev"] = g.spot.transform(lambda s: s.cummax().shift(1))
    M["dlo_prev"] = g.spot.transform(lambda s: s.cummin().shift(1))
    first15 = M[tod < pd.Timedelta("09:30:00")].groupby("day").spot.agg(orh="max", orl="min")
    M = M.join(first15, on="day")
    M.loc[tod < pd.Timedelta("09:30:00"), ["orh", "orl"]] = np.nan
    tot = d.pivot_table(index="timestamp", columns="type", values="oi", aggfunc="sum")
    M["pcr"] = tot.get("PE") / tot.get("CE")
    M["pcr_open"] = M.pcr - M.pcr.groupby(M.day).transform("first")
    oi = d.pivot_table(index="timestamp", columns=["type", "strike"], values="oi")
    pe, ce = oi["PE"], oi["CE"].reindex(columns=oi["PE"].columns)
    spot = M.spot.reindex(oi.index).values[:, None]
    k = pe.columns.values[None, :]
    M["oi_sup"] = pe.where((k <= spot + 50) & (k >= spot - SR_WALL_RANGE)).idxmax(axis=1).reindex(M.index)
    M["oi_res"] = ce.where((k >= spot - 50) & (k <= spot + SR_WALL_RANGE)).idxmax(axis=1).reindex(M.index)
    return M


def sr_events(M: pd.DataFrame) -> pd.DataFrame:
    """Bounce / breakout (CE) and rejection / breakdown (PE) at the close of 5-min spot candles."""
    B = M.groupby(M.index.floor("5min")).agg(o=("spot", "first"), h=("spot", "max"), l=("spot", "min"),
                                             c=("spot", "last"), ts=("spot", lambda s: s.index[-1]))
    B["day"] = B.index.normalize(); B["pc"] = B.groupby("day").c.shift(1)
    btod = B.index - B.day
    B = B[(btod >= pd.Timedelta("09:30:00")) & (btod <= pd.Timedelta("14:25:00"))]
    ev = []
    for _, b in B.iterrows():
        m = M.loc[b.ts]
        for n, L in [(n, m[n]) for n in SUP_LEVELS]:
            if pd.isna(L):
                continue
            if L - SR_PIERCE <= b.l <= L + SR_TOUCH and b.c >= L + SR_CONFIRM and b.c > b.o:
                ev.append((b.ts, "CE", "bounce", n, L))
            if pd.notna(b.pc) and b.pc >= L and b.c <= L - SR_CONFIRM:
                ev.append((b.ts, "PE", "breakdown", n, L))
        for n, L in [(n, m[n]) for n in RES_LEVELS]:
            if pd.isna(L):
                continue
            if L - SR_TOUCH <= b.h <= L + SR_PIERCE and b.c <= L - SR_CONFIRM and b.c < b.o:
                ev.append((b.ts, "PE", "reject", n, L))
            if pd.notna(b.pc) and b.pc <= L and b.c >= L + SR_CONFIRM:
                ev.append((b.ts, "CE", "breakout", n, L))
    E = pd.DataFrame(ev, columns=["ts", "side", "kind", "level", "L"])
    E["ts"] = pd.to_datetime(E.ts)            # keeps the datetime type when there are no events
    E["day"] = E.ts.dt.normalize()
    keep, last = [], {}
    for i, r in E.sort_values("ts", kind="stable").iterrows():     # same level & kind at most once per 30 min
        key = (r.day, r.side, r.kind, r.level)
        if key in last and r.ts - last[key] < pd.Timedelta("30min"):
            continue
        last[key] = r.ts; keep.append(i)
    return E.loc[keep].reset_index(drop=True)


def _next_level(side, m):
    if side == "CE":
        c = [x for x in [m[n] for n in RES_LEVELS] if pd.notna(x) and x > m.spot + 15]
        return min(c) if c else np.nan
    c = [x for x in [m[n] for n in SUP_LEVELS] if pd.notna(x) and x < m.spot - 15]
    return max(c) if c else np.nan


def opt_target(signal_close, adelta, spot, spot_target, side) -> float:
    """Setup 6's target as an option premium (what the executor gets as `tp`): the signal close plus
    SR_TP_DELTA_MULT x delta x the spot points to where the near-target exit fires. Delta grows as the option
    goes deeper in the money, so plain delta x points is hit long before spot gets there (it cut setup 6 from
    +673.55 to +576.25 on 23 Oct-19 Nov 2026); x1.5 makes it a backstop the spot exits normally beat
    (+666.05). NaN when there is no next level."""
    if spot_target is None or pd.isna(spot_target):
        return np.nan
    k = 1 if side == "CE" else -1
    pts = k * (spot_target - k * SR_NEAR_TARGET - spot)
    return round((signal_close + SR_TP_DELTA_MULT * abs(adelta) * max(pts, 0)) * 20) / 20    # NSE tick 0.05


def _sr_exit(g, e, c0, k, spot_stop, spot_target, tp=np.nan):
    """Setup 6 exit. The target counts as hit when spot's 1-min high (CE) / low (PE) comes within SR_NEAR_TARGET
    of it, and once spot has been within SR_NEAR_ZONE of the target, the spot stop trails SR_NEAR_TRAIL behind
    spot's best since entry. `tp`: the option target premium, sold at `tp` when the option's 1-min high reaches
    it (the executor's GTT target)."""
    stop = c0 - SR_OPT_STOP
    peak = g.underlying_spot.iat[e]
    in_zone = False
    for j in range(e + 1, len(g)):
        if g.tod.iat[j] >= FORCED_EXIT:
            return g.close.iat[j - 1], j - 1, "forced_14:45"
        if g.low.iat[j] <= stop:
            return stop, j, "option_stop"
        if pd.notna(tp) and g.high.iat[j] >= tp:
            return tp, j, "option_target"
        s = g.underlying_spot.iat[j]
        if k * (s - spot_stop) < 0:
            return g.close.iat[j], j, "trail_near_target" if in_zone else "spot_back_through_level"
        best = g.s_hi.iat[j] if k == 1 else g.s_lo.iat[j]
        if pd.notna(spot_target) and k * (spot_target - best) <= SR_NEAR_TARGET:
            return g.close.iat[j], j, "spot_at_next_level"
        peak = s if k * (s - peak) > 0 else peak
        if pd.notna(spot_target) and k * (spot_target - best) <= SR_NEAR_ZONE:
            in_zone = True
        if in_zone and k * (peak - k * SR_NEAR_TRAIL - spot_stop) > 0:
            spot_stop = peak - k * SR_NEAR_TRAIL
    return g.close.iat[-1], len(g) - 1, "data_end_open"


def _spot_hl(index_dir, days=()) -> pd.DataFrame:
    """Spot 1-min high/low of `days` from the collector's INDEX files (empty if there are none)."""
    f = index_days(index_dir, days, ["timestamp", "high", "low"]) if index_dir and Path(index_dir).exists() else None
    if f is None or f.empty:
        return pd.DataFrame(columns=["high", "low"])
    return f.drop_duplicates("timestamp").set_index("timestamp")


def run_sr(d: pd.DataFrame, index_dir=None, pending=None) -> pd.DataFrame:
    """Setup 6 trades on prepared 1-min option data (see the module docstring). If `pending` is a list, a signal on
    the data's last minute (its entry candle not formed yet) is appended to it - used by the live alerts."""
    exp = pd.to_datetime(d.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    d = d[exp.values != d.day.values]                       # skip the traded expiry's own expiry day
    if d.empty:
        return pd.DataFrame()
    M = _sr_market(d, index_dir)
    E = sr_events(M)
    hl = _spot_hl(index_dir, [x.date() for x in pd.to_datetime(d.day.unique())])
    px = {}
    for key, g in d.groupby(["day", "symbol"]):
        g = g.reset_index(drop=True)
        # spot's 1-min high/low (from the INDEX files), else its close
        g["s_hi"] = g.timestamp.map(hl.high).fillna(g.underlying_spot).values if len(hl) else g.underlying_spot
        g["s_lo"] = g.timestamp.map(hl.low).fillna(g.underlying_spot).values if len(hl) else g.underlying_spot
        px[key] = g
    lo, hi, tgt = SR_DELTA
    trades, free_at, count = [], pd.Timestamp.min, {}
    for _, r in E.iterrows():
        m = M.loc[r.ts]; k = 1 if r.side == "CE" else -1
        nxt = _next_level(r.side, m)
        room = abs(nxt - m.spot)
        if not (k * (m.spot - m.dopen) > 0 and room >= SR_ROOM):
            continue
        if not k * m.pcr_open >= SR6_MIN_PCR or k * (m.spot - r.L) > SR6_MAX_DIST:
            continue
        if r.ts <= free_at or count.get(r.day, 0) >= SR_MAX_PER_DAY:
            continue
        c = d[(d.timestamp == r.ts) & (d.type == r.side) & d.adelta.between(lo, hi)]
        if c.empty:
            continue
        c = c.iloc[(c.adelta - tgt).abs().argmin()]
        g = px[(r.day, c.symbol)]
        e = int(np.flatnonzero(g.timestamp.values == r.ts.to_datetime64())[0]) + 1
        entry_px = g.close.iat[e - 1]          # the recommended buy: the signal candle's close
        tp = opt_target(entry_px, c.adelta, m.spot, nxt, r.side)
        # live: only once the 5-min candle is complete (its last minute is in), else it can still change
        if (e >= len(g) and pending is not None and r.ts == d.timestamp.max() and r.ts - r.day < FORCED_EXIT
                and (r.ts + pd.Timedelta("1min")).minute % 5 == 0):
            pending.append(dict(day=r.day.date(), signal=r.ts, symbol=c.symbol, side=r.side,
                                signal_close=entry_px, spot=m.spot, spot_stop=r.L - k * SR_SPOT_STOP,
                                spot_target=nxt, sl=entry_px - SR_OPT_STOP, tp=tp,
                                detail=f"{r.kind} @ {r.level} {r.L:.0f}"))
        if e >= len(g) or g.tod.iat[e] >= FORCED_EXIT:
            continue
        exit_px, j, why = _sr_exit(g, e, entry_px, k, r.L - k * SR_SPOT_STOP, nxt, tp)
        free_at = g.timestamp.iat[j]; count[r.day] = count.get(r.day, 0) + 1
        pnl = exit_px - entry_px
        trades.append(dict(day=r.day.date(), signal=r.ts, entry=g.timestamp.iat[e], exit=g.timestamp.iat[j],
                           symbol=c.symbol, side=r.side, entry_px=entry_px, exit_px=round(exit_px, 2), pnl=round(pnl, 2),
                           net=round(pnl - COST_PTS, 2), mins=j - e, exit_reason=why,
                           detail=f"{r.kind} @ {r.level} {r.L:.0f}"))
    return pd.DataFrame(trades)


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
    d = select_chain(raw, SR6_MIN_DTE)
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


def run_engulf(raw: pd.DataFrame, index_dir=None, pending=None, armed=None) -> pd.DataFrame:
    """Setup 12 trades (see the module docstring). Needs the INDEX files (spot high/low), so it gives nothing for
    uploaded CSVs. `pending` (a list) collects a signal on the data's last minute (live alerts). `armed` (a list)
    collects trades still open at the data's end that have a trail stop (live: sent to the executor)."""
    cols = ["timestamp", "strike", "type", "symbol", "close", "high", "low"]
    if any(c not in raw for c in cols) or raw.empty or not index_dir or not Path(index_dir).exists():
        return pd.DataFrame()
    d = raw[cols].copy()
    d["timestamp"] = pd.to_datetime(d.timestamp)
    d = d.dropna(subset=["close", "high", "low"])
    d["day"] = d.timestamp.dt.normalize()
    d["m"] = d.timestamp.dt.hour * 60 + d.timestamp.dt.minute - 555
    d["exp"] = pd.to_datetime(d.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    monday = d.day - pd.to_timedelta(d.day.dt.weekday, unit="D")
    d = d[(d.exp - monday).dt.days.between(7, 13)]                       # next calendar week's expiry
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
    gives setup 6 the previous day's high/low/close; without it they come from the data's own spot.
    `pending` (a list) collects signals on the data's last minute (live alerts);
    `missed` (a list) stays empty (kept for callers): every signal counts as bought at its close.
    `armed` (a list) collects open trades whose stop has moved: setup 9 to entry + 2, setup 12's trail stop.
    `errors` (a list) collects the text of a setup-12 failure, which never stops the other setups."""
    missing = [c for c in NEEDED if c not in raw]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    out, p6 = [], []
    d6 = select_chain(raw, SR6_MIN_DTE)
    if not d6.empty:
        out.append(run_sr(prepare(d6), index_dir, pending=p6).assign(setup=SR6_SETUP))
    p9, a9 = [], []
    out.append(run_round(raw, index_dir, pending=p9, armed=a9).assign(setup=SR9_SETUP))
    if armed is not None:
        armed += [dict(x, setup=SR9_SETUP) for x in a9]
    p12, a12 = [], []
    try:
        out.append(run_engulf(raw, index_dir, pending=p12, armed=a12).assign(setup=SR12_SETUP))
    except Exception as e:      # a problem here must never stop the exits of the other setups' live trades
        p12, a12 = [], []
        if errors is not None:
            errors.append(f"{type(e).__name__}: {e}")
        print("setup 12 failed, the other setups go on:", file=sys.stderr)
        traceback.print_exc()
    if armed is not None:
        armed += [dict(x, setup=SR12_SETUP) for x in a12]
    tag = lambda rows, s: [dict(x, setup=s) for x in rows]
    if pending is not None:
        pending += tag(p6, SR6_SETUP) + tag(p9, SR9_SETUP) + tag(p12, SR12_SETUP)
    out = [t for t in out if len(t)]
    cols = ["setup", "day", "signal", "entry", "exit", "symbol", "side", "entry_px", "exit_px", "pnl", "net", "mins",
            "exit_reason", "detail"]
    return pd.concat(out, ignore_index=True).reindex(columns=cols) if out else pd.DataFrame(columns=cols)


def forward_only(j: pd.DataFrame) -> pd.DataFrame:
    """Journal rows from days after each setup's rule-finding days."""
    if j.empty:
        return j
    found = np.where(j.setup == SR9_SETUP, R9_FOUND_UNTIL,
                     np.where(j.setup == SR12_SETUP, E12_FOUND_UNTIL, SR_FOUND_UNTIL))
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
    """Replace `days` in the journal with `trades` (a day with no trades is simply cleared)."""
    days = {pd.Timestamp(x).date() for x in days}
    j = read_journal(path)
    j = j[~j.day.isin(days)]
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
    ap.add_argument("--index-dir", help="INDEX folder for previous-day levels (default: <data_dir>/NIFTY/INDEX)")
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
