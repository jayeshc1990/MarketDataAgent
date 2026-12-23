"""Backtest setups 6, 9 and 12 one month at a time over all collected/downloaded NIFTY options data and write
day-wise, month-wise and year-wise tables plus every trade.

    python analysis/backtest_report.py                         # all months in <data_dir>/NIFTY
    python analysis/backtest_report.py --from 2025-01 --to 2025-06
    python analysis/backtest_report.py --out Data/BACKTEST/report

Each month is run on its own: only that month's days, from each day's two nearest expiries (setups 6 and 9 trade
next week's expiry on the last days before expiry, setup 12 always). The rules are exactly analysis/setups_backtest.py's.

Spot per day: <data_dir>/NIFTY/INDEX (read only; previous-day levels, spot candles). Trading days = the INDEX day files.

Every run also updates <data_dir>/BACKTEST/monthwise_results.csv (one row per setup and month; a re-run
month replaces its old rows), and <data_dir>/BACKTEST/trades_results.csv (every trade), so results from
separate runs collect in one place.
Output in <out> (default <data_dir>/BACKTEST/report_<first month>_<last month>):
    trades.csv  daywise.csv  monthwise.csv  yearwise.csv  report.md  report.xlsx (all tables, one sheet each)
Points are option points per unit after the 2-point cost (setups_backtest.COST_PTS).
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import data as D                      # noqa: E402
from analysis import setups_backtest as B           # noqa: E402

SETUPS = B.ALL_SETUPS
LABEL = {B.SR6_SETUP: "Setup 6", B.SR9_SETUP: "Setup 9", B.SR12_SETUP: "Setup 12"}
NAME = "NIFTY"


def month_raw(root: Path, expiries: list, days: list) -> pd.DataFrame:
    """1-min option rows of `days` from each day's two nearest expiries."""
    need = set()
    for d in days:
        need.update([e for e in expiries if e >= d.isoformat()][:2])
    parts = []
    for e in sorted(need):
        p = D.load_options(root, NAME, e, "1min")
        if not p.empty:
            parts.append(p[p.date.isin(days)])
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def summarize(t: pd.DataFrame, by) -> pd.DataFrame:
    g = t.groupby(by)
    s = g.agg(trades=("net", "size"), wins=("net", lambda x: int((x > 0).sum())), net=("net", "sum"),
              avg=("net", "mean"), best=("net", "max"), worst=("net", "min"))
    s["losses"] = s.trades - s.wins
    s["win_pct"] = (100 * s.wins / s.trades).round(1)
    gross_win = g.net.apply(lambda x: x[x > 0].sum())
    gross_loss = g.net.apply(lambda x: -x[x < 0].sum())
    s["profit_factor"] = (gross_win / gross_loss.replace(0, np.nan)).round(2)
    return s[["trades", "wins", "losses", "win_pct", "net", "avg", "best", "worst", "profit_factor"]].round(2)


def max_drawdown(net: pd.Series) -> float:
    eq = net.cumsum()
    return round(float((eq.cummax().clip(lower=0) - eq).max()), 2) if len(eq) else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start", help="first month YYYY-MM")
    ap.add_argument("--to", dest="end", help="last month YYYY-MM")
    ap.add_argument("--out", help="output folder")
    a = ap.parse_args()

    root = D.data_root()
    base = root / NAME
    expiries = sorted(p.name for p in base.glob("20*") if p.is_dir())
    index_dir = base / "INDEX"
    all_days = sorted(pd.Timestamp(f.name.split("_")[2]).date() for f in index_dir.glob(f"{NAME}_INDEX_*_1min.csv"))
    first = (pd.Timestamp(expiries[0]) - pd.Timedelta(days=14)).date()      # option data starts ~2 weeks earlier
    months = sorted({f"{d:%Y-%m}" for d in all_days if first <= d <= pd.Timestamp(expiries[-1]).date()})
    if a.start:
        months = [m for m in months if m >= a.start]
    if a.end:
        months = [m for m in months if m <= a.end]
    out = Path(a.out) if a.out else root / "BACKTEST" / f"report_{months[0]}_{months[-1]}"
    out.mkdir(parents=True, exist_ok=True)

    trades, days_run = [], []
    for m in months:
        t0 = time.time()
        days = [d for d in all_days if f"{d:%Y-%m}" == m]
        raw = month_raw(root, expiries, days)
        if raw.empty:
            print(f"{m}: no option data", flush=True)
            continue
        opt_days = sorted(raw.date.unique())
        t = B.run_setups(raw, index_dir)
        t = t[t.setup.isin(SETUPS)]
        trades.append(t)
        days_run += [(m, d) for d in opt_days]
        s = t.groupby("setup").net.agg(["size", "sum"]) if len(t) else None
        txt = " · ".join(f"{LABEL[k]} {int(r['size'])} trades {r['sum']:+.1f}" for k, r in s.iterrows()) if s is not None else "no trades"
        print(f"{m}: {len(opt_days)} days, {txt}  ({time.time() - t0:.0f}s)", flush=True)

    T = pd.concat([t for t in trades if len(t)], ignore_index=True) if any(len(t) for t in trades) else pd.DataFrame()
    if T.empty:
        sys.exit("no trades")
    T["setup"] = T.setup.map(LABEL)
    T["day"] = pd.to_datetime(T.day)
    T["month"] = T.day.dt.strftime("%Y-%m")
    T["year"] = T.day.dt.year
    T = T.sort_values(["setup", "entry"]).reset_index(drop=True)
    cal = pd.DataFrame(days_run, columns=["month", "day"])
    cal["day"] = pd.to_datetime(cal.day)
    tdays_m = cal.groupby("month").size().rename("trading_days")
    tdays_y = cal.groupby(cal.day.dt.year).size().rename("trading_days")

    daywise = summarize(T, ["setup", "day"]).reset_index()
    daywise["day"] = daywise.day.dt.date
    monthwise = summarize(T, ["setup", "month"]).reset_index().join(tdays_m, on="month")
    monthwise["max_drawdown"] = [max_drawdown(T[(T.setup == r.setup) & (T.month == r.month)].net)
                                 for r in monthwise.itertuples()]
    yearwise = summarize(T, ["setup", "year"]).reset_index().join(tdays_y, on="year")
    yearwise["max_drawdown"] = [max_drawdown(T[(T.setup == r.setup) & (T.year == r.year)].net)
                                for r in yearwise.itertuples()]
    yearwise["positive_months"] = [int((monthwise[(monthwise.setup == r.setup) & monthwise.month.str.startswith(str(r.year))].net > 0).sum())
                                   for r in yearwise.itertuples()]
    yearwise["months"] = [int((monthwise.setup == r.setup).mul(monthwise.month.str.startswith(str(r.year))).sum())
                          for r in yearwise.itertuples()]
    overall = summarize(T, ["setup"]).reset_index()
    overall["max_drawdown"] = [max_drawdown(T[T.setup == s].net) for s in overall.setup]
    overall["trading_days"] = len(cal)
    overall["positive_months"] = [int((monthwise[monthwise.setup == s].net > 0).sum()) for s in overall.setup]
    overall["months"] = [int((monthwise.setup == s).sum()) for s in overall.setup]
    exits = T.pivot_table(index="exit_reason", columns="setup", values="net", aggfunc=["size", "sum"]).round(1)
    exits.columns = [f"{s} {'trades' if a == 'size' else 'net'}" for a, s in exits.columns]

    cols = ["setup", "day", "signal", "entry", "exit", "symbol", "side", "entry_px", "exit_px", "pnl", "net", "mins",
            "exit_reason", "detail", "month", "year"]
    T["day"] = T.day.dt.date
    T[cols].to_csv(out / "trades.csv", index=False)
    daywise.to_csv(out / "daywise.csv", index=False)
    monthwise.to_csv(out / "monthwise.csv", index=False)
    yearwise.to_csv(out / "yearwise.csv", index=False)
    # one running month-wise file for all runs: a month re-run replaces its old rows
    master = root / "BACKTEST" / "monthwise_results.csv"
    new = monthwise.assign(run_on=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"))
    if master.exists():
        old = pd.read_csv(master)
        old = old[~old.set_index(["setup", "month"]).index.isin(new.set_index(["setup", "month"]).index)]
        new = pd.concat([old, new], ignore_index=True)
    new.sort_values(["setup", "month"]).to_csv(master, index=False)
    # and every trade of all runs in one file (a re-run month replaces its trades)
    tmaster = root / "BACKTEST" / "trades_results.csv"
    newt = T[cols]
    if tmaster.exists():
        old = pd.read_csv(tmaster)
        old = old[~old.month.isin(newt.month.unique())]
        newt = pd.concat([old, newt], ignore_index=True)
    newt.sort_values(["setup", "signal"]).to_csv(tmaster, index=False)
    with pd.ExcelWriter(out / "report.xlsx") as x:
        overall.to_excel(x, sheet_name="Overall", index=False)
        yearwise.to_excel(x, sheet_name="Yearwise", index=False)
        monthwise.to_excel(x, sheet_name="Monthwise", index=False)
        daywise.to_excel(x, sheet_name="Daywise", index=False)
        exits.to_excel(x, sheet_name="Exit reasons")
        T[cols].to_excel(x, sheet_name="Trades", index=False)

    def md(df):
        try:
            return df.to_markdown(index=False)
        except ImportError:                  # tabulate not installed
            return "```\n" + df.to_string(index=False) + "\n```"

    lines = [f"# NIFTY setups 6, 9 and 12 — backtest {months[0]} to {months[-1]}", "",
             f"Run one month at a time on {len(cal)} trading days with option data. Points per unit, after "
             f"{B.COST_PTS:g} points cost per trade. Rules: analysis/setups_backtest.py (bought at the signal "
             "close; exits at spot level, near-target / trail, option stop −30, option target premium, 14:45).", "",
             "## Overall", "", md(overall), "", "## Year-wise", "", md(yearwise), "",
             "## Month-wise", "", md(monthwise), "", "## Exit reasons", "", exits.to_string(), "",
             "## Day-wise", "", "See daywise.csv / the Daywise sheet of report.xlsx (one row per setup and day "
             "with trades).", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nwrote {out}")
    print(overall.to_string(index=False))
    print(yearwise.to_string(index=False))


if __name__ == "__main__":
    main()
