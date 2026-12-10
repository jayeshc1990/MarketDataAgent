"""Forward-test the NIFTY option setups on each day's data. Setups 1-4 are switched off (see ALL_SETUPS);
setups 5, 6, 7 and 9 run.

Run from the dashboard (Backtest tab) or by hand on combined option CSVs (same columns as the
Data explorer / Full_data export: timestamp, symbol, strike, type, open, high, low, close, oi,
delta, underlying_spot, ...). Each run replaces that day's rows in the journal.

    python analysis/setups_backtest.py Full_data_2026-11-02.csv [more.csv ...]

Rules (shared by all setups)
  Entry  : ITM option (|delta| >= 0.55), spot moved >= +10 pts in our direction over the
           last 15 min, and 3-min writer flow in our favour (put OI minus call OI change,
           strikes within +-300 of spot; CE wants > 0, PE wants < 0).
           Signals only 10:00-14:45; contract = the one with delta closest to 0.60.
           Bought on the candle after the signal candle, at that candle's HIGH (worst fill);
           no entry if that candle is 14:45 or later.
  Exit   : checked from the candle after the entry candle: initial stop -15, trailing stop 20
           below the highest high since entry,
           no time exit, forced close at 14:45. One position at a time.
  Setups : 1 no limits | 2 10-min cooldown after exit | 3 cooldown + max 5/day | 4 cooldown + max 3/day

Setup 5 - support/resistance + day trend + PCR (own rules, see run_sr):
  Levels : support = biggest PE-OI strike below spot (within 500), previous day's low and close, first
           15-min low, day's low so far; resistance = the same on the call / high side.
  Event  : on each 5-min spot candle 09:30-14:25: bounce (touches support, closes 5+ above it, green) or
           breakout (closes 5+ above a resistance it was below) -> CE; rejection / breakdown -> PE.
  Filter : spot on the trade's side of the day's open, PCR since the open moved the trade's way, and at
           least 40 pts of room to the next level. Never on the expiry day of the traded expiry.
  Trade  : ITM option (delta 0.55-0.75, closest to 0.62). Bought at the signal candle's close (the price
           the signal recommends) on the next 1-min candle; every signal counts as bought (the executor
           handles the real fill).
           Exit when spot goes 15 pts back through the level, spot reaches the next level, the option
           falls 30, or 14:45. One position at a time, max 3 trades a day.

Setup 6 - setup 5 with fewer losers:
  Same as setup 5, plus: PCR since the open moved at least 0.05 the trade's way, spot is within 30 pts
  of the level at the signal, and the traded expiry is at least 2 days away. So on Monday and Tuesday of
  an expiry week (Tuesday expiry) it trades next week's expiry, and levels / PCR come from that chain.
  Needs the next expiry collected (config: options.NIFTY.expiries: 2); without it those days are skipped.
  Exit (from 2026-11-17): the target counts as hit when spot's 1-min high (CE) / low (PE) comes within 5 pts
  of it; once spot has been within 20 pts of the target, exit if it falls 10 pts from its best since entry.

Setup 7 - setup 6 + multi-day levels (analysis/levels.py):
  Same as setup 6, with more levels, each tested as support and as resistance: daily EMAs 9/21/50/100/200,
  previous week's and month's high/low, and swing zones from a year of daily highs/lows. They also count
  as "next level" for the room filter and the target. Needs daily history (fetch_history.py, else only
  the collector's few INDEX days); it doesn't run on uploaded CSVs.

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

Days and expiries: the input can hold several expiries. Setups 1-5 use each day's nearest expiry (as
collected before 2026-11-12, one expiry); setup 6 uses each day's nearest expiry >= 2 days away.
"""
import re
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import levels as LV  # noqa: E402

ENTRY_START = pd.Timedelta("10:00:00")
FORCED_EXIT = pd.Timedelta("14:45:00")
NEAR_STRIKES = 300
MIN_DELTA, TARGET_DELTA = 0.55, 0.60
SPOT_MOVE_15M = 10
INITIAL_SL, TRAIL = 15.0, 20.0
COST_PTS = 2.0   # brokerage + STT + exchange + GST + stamp + ~1 pt slippage, per round trip
BASELINE_DAYS = {pd.Timestamp(d).date() for d in ("2026-10-28", "2026-10-29", "2026-10-30")}   # rules found here

SETUPS = {
    "1_no_limits": dict(cooldown=0, max_per_day=None),
    "2_cooldown10": dict(cooldown=10, max_per_day=None),
    "3_cooldown10_max5": dict(cooldown=10, max_per_day=5),
    "4_cooldown10_max3": dict(cooldown=10, max_per_day=3),
}
SR_SETUP = "5_sr_trend_pcr"
SR6_SETUP = "6_sr_filtered_next_expiry"
SR7_SETUP = "7_sr_daily_levels"
SR9_SETUP = "9_round_level_volume"
# Setups 1-4 lost money on every day after 30 Oct 2026, so they are switched off (2026-11-12); their code stays.
# Add their names back here to run them again.
ALL_SETUPS = [SR_SETUP, SR6_SETUP, SR7_SETUP, SR9_SETUP]
SR_FOUND_UNTIL = pd.Timestamp("2026-11-11").date()     # setups 5-7 were found on data up to this day
R9_FOUND_UNTIL = pd.Timestamp("2026-12-10").date()     # setup 9 was found on data up to this day
# setup 9 (run_round)
R9_STEP, R9_TF, R9_VOL_MULT, R9_VOL_LOOKBACK, R9_ITM = 100, 5, 4.0, 30, 200
R9_STOP_PCT, R9_BE_TRIGGER_PCT, R9_BE_PLUS, R9_TARGET_PCT = 5.0, 10.0, 2.0, 40.0
SR6_MIN_DTE, SR6_MIN_PCR, SR6_MAX_DIST = 2, 0.05, 30
# setups 6-7 exit (2026-11-17): target hit when spot's 1-min high/low comes within SR_NEAR_TARGET pts of it;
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
    """Clean 1-min option rows and add the signal inputs; all diffs stay inside one day and one contract."""
    missing = [c for c in NEEDED if c not in d]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    d = d[NEEDED].copy()
    d["timestamp"] = pd.to_datetime(d.timestamp)
    d = d[d.oi.notna() & d.close.notna()].drop_duplicates(["timestamp", "symbol"])
    d["day"] = d.timestamp.dt.normalize()
    d["tod"] = d.timestamp - d.day
    d = d.sort_values(["symbol", "timestamp"]).reset_index(drop=True)
    d["oid3"] = d.groupby(["day", "symbol"]).oi.diff(3)
    near = d[(d.strike - d.underlying_spot).abs() <= NEAR_STRIKES]
    flow = near.pivot_table(index="timestamp", columns="type", values="oid3", aggfunc="sum")
    flow3 = (flow.get("PE", 0) - flow.get("CE", 0)) / 1e6           # + = put writers adding (bullish)
    spot = d.groupby("timestamp").underlying_spot.first()
    spot_r15 = spot.groupby(spot.index.normalize()).diff(15)
    side = np.where(d.type == "CE", 1, -1)
    d["al_flow3"] = side * d.timestamp.map(flow3).values
    d["al_spot_r15"] = side * d.timestamp.map(spot_r15).values
    d["moneyness"] = side * (d.underlying_spot - d.strike)
    d["adelta"] = d.delta.abs()
    return d


def signals(d):
    m = ((d.adelta >= MIN_DELTA) & (d.al_flow3 > 0) & (d.al_spot_r15 > SPOT_MOVE_15M)
         & (d.moneyness.abs() <= 250) & (d.tod >= ENTRY_START) & (d.tod < FORCED_EXIT))
    s = d[m].assign(dd=(d.adelta - TARGET_DELTA).abs())
    return s.sort_values("dd").groupby(["type", "timestamp"]).head(1).sort_values(["timestamp", "dd"])


def run_exit(g, e, c0):
    """Bought at c0 during candle e; the stop is checked from the candle after e."""
    stop = c0 - INITIAL_SL; peak = c0
    for j in range(e + 1, len(g)):
        if g.tod.iat[j] >= FORCED_EXIT:
            return g.close.iat[j - 1], j - 1, "forced_14:45"
        if g.low.iat[j] <= stop:
            return stop, j, "trail" if stop > c0 - INITIAL_SL else "stop_loss"
        peak = max(peak, g.high.iat[j])
        stop = max(stop, peak - TRAIL)
    return g.close.iat[-1], len(g) - 1, "data_end_open"   # file ended before exit: still open


def backtest(d, sig, cooldown, max_per_day):
    px = {k: g.reset_index(drop=True) for k, g in d.groupby(["day", "symbol"])}
    trades = []
    for day, gd in sig.groupby("day"):
        free_at, count = pd.Timestamp.min, 0
        for _, r in gd.iterrows():
            if r.timestamp <= free_at or (max_per_day and count >= max_per_day):
                continue
            g = px[(day, r.symbol)]
            e = int(np.flatnonzero(g.timestamp.values == r.timestamp.to_datetime64())[0]) + 1   # entry candle
            if e >= len(g) or g.tod.iat[e] >= FORCED_EXIT:
                continue
            entry_px = g.high.iat[e]          # worst fill: the high of the candle after the signal
            exit_px, j, why = run_exit(g, e, entry_px)
            count += 1
            free_at = g.timestamp.iat[j] + pd.Timedelta(minutes=cooldown)
            pnl = exit_px - entry_px
            trades.append(dict(day=day.date(), signal=r.timestamp, entry=g.timestamp.iat[e], exit=g.timestamp.iat[j],
                               symbol=r.symbol, side=r.type, entry_px=entry_px, exit_px=round(exit_px, 2),
                               pnl=round(pnl, 2), net=round(pnl - COST_PTS, 2), mins=j - e, exit_reason=why))
    return pd.DataFrame(trades)


# ---------------------------------------------------------------- setup 5: support/resistance + trend + PCR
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
    """Per-minute spot, day open, levels and PCR for setup 5."""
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


def sr_events(M: pd.DataFrame, extra=None) -> pd.DataFrame:
    """Bounce / breakout (CE) and rejection / breakdown (PE) at the close of 5-min spot candles.
    `extra` ({day: [(name, level), ...]}) adds multi-day levels, each tested as support and as resistance."""
    extra = extra or {}
    B = M.groupby(M.index.floor("5min")).agg(o=("spot", "first"), h=("spot", "max"), l=("spot", "min"),
                                             c=("spot", "last"), ts=("spot", lambda s: s.index[-1]))
    B["day"] = B.index.normalize(); B["pc"] = B.groupby("day").c.shift(1)
    btod = B.index - B.day
    B = B[(btod >= pd.Timedelta("09:30:00")) & (btod <= pd.Timedelta("14:25:00"))]
    ev = []
    for _, b in B.iterrows():
        m = M.loc[b.ts]
        more = extra.get(b.day, [])
        for n, L in [(n, m[n]) for n in SUP_LEVELS] + more:
            if pd.isna(L):
                continue
            if L - SR_PIERCE <= b.l <= L + SR_TOUCH and b.c >= L + SR_CONFIRM and b.c > b.o:
                ev.append((b.ts, "CE", "bounce", n, L))
            if pd.notna(b.pc) and b.pc >= L and b.c <= L - SR_CONFIRM:
                ev.append((b.ts, "PE", "breakdown", n, L))
        for n, L in [(n, m[n]) for n in RES_LEVELS] + more:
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


def _next_level(side, m, extra=()):
    more = [L for _, L in extra]
    if side == "CE":
        c = [x for x in [m[n] for n in RES_LEVELS] + more if pd.notna(x) and x > m.spot + 15]
        return min(c) if c else np.nan
    c = [x for x in [m[n] for n in SUP_LEVELS] + more if pd.notna(x) and x < m.spot - 15]
    return max(c) if c else np.nan


def opt_target(signal_close, adelta, spot, spot_target, side) -> float:
    """Setups 6-7's target as an option premium (what the executor gets as `tp`): the signal close plus
    SR_TP_DELTA_MULT x delta x the spot points to where the near-target exit fires. Delta grows as the option
    goes deeper in the money, so plain delta x points is hit long before spot gets there (it cut setup 6 from
    +673.55 to +576.25 on 23 Oct-19 Nov 2026); x1.5 makes it a backstop the spot exits normally beat
    (+666.05). NaN when there is no next level."""
    if spot_target is None or pd.isna(spot_target):
        return np.nan
    k = 1 if side == "CE" else -1
    pts = k * (spot_target - k * SR_NEAR_TARGET - spot)
    return round((signal_close + SR_TP_DELTA_MULT * abs(adelta) * max(pts, 0)) * 20) / 20    # NSE tick 0.05


def _sr_exit(g, e, c0, k, spot_stop, spot_target, near=False, tp=np.nan):
    """Setup 5 exit. With `near` (setups 6-7): the target counts as hit when spot's 1-min high (CE) / low (PE)
    comes within SR_NEAR_TARGET of it, and once spot has been within SR_NEAR_ZONE of the target, the spot
    stop trails SR_NEAR_TRAIL behind spot's best since entry. `tp` (setups 6-7): the option target premium,
    sold at `tp` when the option's 1-min high reaches it (the executor's GTT target)."""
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
        if not near:
            if pd.notna(spot_target) and k * (s - spot_target) >= 0:
                return g.close.iat[j], j, "spot_at_next_level"
            continue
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


def run_sr(d: pd.DataFrame, index_dir=None, min_pcr=0.0, max_dist=None, pending=None, daily=None,
           near=False, missed=None) -> pd.DataFrame:
    """Setup 5 trades on prepared 1-min option data (see the module docstring). `min_pcr` and `max_dist`
    are setup 6's extra filters; `daily` (daily candles from levels.load_daily) adds setup 7's multi-day
    levels; `near` is setups 6-7's near-target exit (see _sr_exit). If `pending` is a list, a signal on the
    data's last minute (its entry candle not formed yet) is appended to it - used by the live Telegram alerts.
    `missed` is kept for callers and stays empty: every signal counts as bought at its close."""
    exp = pd.to_datetime(d.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    d = d[exp.values != d.day.values]                       # skip the traded expiry's own expiry day
    if d.empty:
        return pd.DataFrame()
    M = _sr_market(d, index_dir)
    extra = {}
    if daily is not None and len(daily):
        for day in M.day.unique():
            lv = LV.levels_for(daily, day)
            extra[day] = list(zip(lv.name, lv.level))
    E = sr_events(M, extra)
    hl = _spot_hl(index_dir, [x.date() for x in pd.to_datetime(d.day.unique())]) if near else None
    px = {}
    for key, g in d.groupby(["day", "symbol"]):
        g = g.reset_index(drop=True)
        if near:     # spot's 1-min high/low (from the INDEX files), else its close
            g["s_hi"] = g.timestamp.map(hl.high).fillna(g.underlying_spot).values if len(hl) else g.underlying_spot
            g["s_lo"] = g.timestamp.map(hl.low).fillna(g.underlying_spot).values if len(hl) else g.underlying_spot
        px[key] = g
    lo, hi, tgt = SR_DELTA
    trades, free_at, count = [], pd.Timestamp.min, {}
    for _, r in E.iterrows():
        m = M.loc[r.ts]; k = 1 if r.side == "CE" else -1
        nxt = _next_level(r.side, m, extra.get(r.day, ()))
        room = abs(nxt - m.spot)
        if not (k * (m.spot - m.dopen) > 0 and k * m.pcr_open > 0 and room >= SR_ROOM):
            continue
        if k * m.pcr_open < min_pcr or (max_dist is not None and k * (m.spot - r.L) > max_dist):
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
        tp = opt_target(entry_px, c.adelta, m.spot, nxt, r.side) if near else np.nan
        # live: only once the 5-min candle is complete (its last minute is in), else it can still change
        if (e >= len(g) and pending is not None and r.ts == d.timestamp.max() and r.ts - r.day < FORCED_EXIT
                and (r.ts + pd.Timedelta("1min")).minute % 5 == 0):
            pending.append(dict(day=r.day.date(), signal=r.ts, symbol=c.symbol, side=r.side,
                                signal_close=entry_px, spot=m.spot, spot_stop=r.L - k * SR_SPOT_STOP,
                                spot_target=nxt, sl=entry_px - SR_OPT_STOP, tp=tp,
                                detail=f"{r.kind} @ {r.level} {r.L:.0f}"))
        if e >= len(g) or g.tod.iat[e] >= FORCED_EXIT:
            continue
        exit_px, j, why = _sr_exit(g, e, entry_px, k, r.L - k * SR_SPOT_STOP, nxt, near, tp)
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


def select_chain(raw: pd.DataFrame, min_dte: int) -> pd.DataFrame:
    """Rows of each day's nearest expiry that is at least `min_dte` days away (expiry read from the symbol)."""
    if raw.empty:
        return raw
    day = pd.to_datetime(raw.timestamp).dt.normalize()
    exp = pd.to_datetime(raw.symbol.str.extract(EXPIRY_RE)[0], format="%d%b%y")
    ok = (exp - day).dt.days >= min_dte
    pick = exp[ok].groupby(day[ok]).min()
    return raw[ok & (exp == day.map(pick))]


def run_setups(raw: pd.DataFrame, index_dir=None, pending=None, missed=None, armed=None) -> pd.DataFrame:
    """All trades of all setups, one row per trade with a `setup` column. `index_dir` (the INDEX folder)
    gives setups 5-6 the previous day's high/low/close; without it they come from the data's own spot.
    `pending` (a list) collects setup 5-7 and 9 signals on the data's last minute (live alerts);
    `missed` (a list) stays empty (kept for callers): every signal counts as bought at its close.
    `armed` (a list) collects open setup-9 trades whose stop has moved to entry + 2 (see run_round)."""
    missing = [c for c in NEEDED if c not in raw]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    d = prepare(select_chain(raw, 0))
    active = {n: cfg for n, cfg in SETUPS.items() if n in ALL_SETUPS}
    sig = signals(d) if active else None
    out = [backtest(d, sig, **cfg).assign(setup=name) for name, cfg in active.items()]
    p5, p6, p7, m5, m6, m7 = [], [], [], [], [], []
    out.append(run_sr(d, index_dir, pending=p5, missed=m5).assign(setup=SR_SETUP))
    d6 = select_chain(raw, SR6_MIN_DTE)
    if not d6.empty:
        d6 = prepare(d6)
        out.append(run_sr(d6, index_dir, SR6_MIN_PCR, SR6_MAX_DIST, pending=p6, near=True, missed=m6)
                   .assign(setup=SR6_SETUP))
        daily = LV.load_daily(index_dir) if index_dir and Path(index_dir).exists() else None
        if SR7_SETUP in ALL_SETUPS and daily is not None and len(daily):
            out.append(run_sr(d6, index_dir, SR6_MIN_PCR, SR6_MAX_DIST, pending=p7, daily=daily, near=True,
                              missed=m7).assign(setup=SR7_SETUP))
    p9, a9 = [], []
    if SR9_SETUP in ALL_SETUPS:
        out.append(run_round(raw, index_dir, pending=p9, armed=a9).assign(setup=SR9_SETUP))
    if armed is not None:
        armed += [dict(x, setup=SR9_SETUP) for x in a9]
    tag = lambda rows, s: [dict(x, setup=s) for x in rows]
    if pending is not None:
        pending += tag(p5, SR_SETUP) + tag(p6, SR6_SETUP) + tag(p7, SR7_SETUP) + tag(p9, SR9_SETUP)
    if missed is not None:
        missed += tag(m5, SR_SETUP) + tag(m6, SR6_SETUP) + tag(m7, SR7_SETUP)
    out = [t for t in out if len(t)]
    cols = ["setup", "day", "signal", "entry", "exit", "symbol", "side", "entry_px", "exit_px", "pnl", "net", "mins",
            "exit_reason", "detail"]
    return pd.concat(out, ignore_index=True).reindex(columns=cols) if out else pd.DataFrame(columns=cols)


def forward_only(j: pd.DataFrame) -> pd.DataFrame:
    """Journal rows from days after each setup's rule-finding days."""
    if j.empty:
        return j
    found = np.where(j.setup.isin([SR_SETUP, SR6_SETUP, SR7_SETUP]), SR_FOUND_UNTIL,
                     np.where(j.setup == SR9_SETUP, R9_FOUND_UNTIL, max(BASELINE_DAYS)))
    return j[j.day.values > found]


def scoreboard(trades: pd.DataFrame):
    """(totals per setup, net points per day x setup). Setups with no trades still get a row."""
    t = trades[trades.setup.isin(ALL_SETUPS)]           # older journal rows of switched-off setups are ignored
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
