# MarketDataAgent

Collects Indian F&O market data from **Angel One SmartAPI** every minute, Mon–Fri, 09:15–15:40 IST.

**How (default `collection.mode: stream`):** one WebSocket connection streams live ticks (price, day volume,
OI, total buy/sell qty, best-5 depth) for every tracked instrument. The agent builds each 1-min candle itself
and writes it a few seconds after the minute closes, so every minute is complete and current. Greeks come from
the REST greeks API once a minute. At 15:40 the REST candle API replaces the day's candles with the
exchange's official ones where Angel One allows it (it limits candle calls to ~10–15/min).

## What is collected

| Instrument | Data |
|---|---|
| NIFTY / BANKNIFTY / SENSEX spot | 1-min & 5-min OHLC, LTP (default config: NIFTY only, strikes in multiples of 100) |
| Nearest index future | OHLC, volume, OI, total buy/sell qty |
| INDIA VIX | OHLC |
| Crude oil (nearest MCX CRUDEOIL future) | OHLC, volume, OI |
| Index options (range set in `config.yaml`) | OHLC, volume, OI, IV, delta, gamma, theta, vega, total bid/ask qty, top-5 depth orders & qty, best bid/ask, underlying spot |

Greeks come from Angel One's option-greeks API. When that API has no data (e.g. SENSEX/BFO), they are computed locally with Black-Scholes (`greeks_source` column = `api` / `local`).

## Output layout

```
Data/
  NIFTY/
    INDEX/NIFTY_INDEX_2026-10-23_1min.csv     <- spot + futures (volume/OI), one file per day
    INDEX/NIFTY_INDEX_2026-10-23_5min.csv
    2026-10-28/                               <- option expiry
      NIFTY28OCT2625000CE_1min.csv            <- one pair per contract, grows daily until expiry
      NIFTY28OCT2625000CE_5min.csv
  BANKNIFTY/...   SENSEX/...
  INDIAVIX/INDIAVIX_2026-10-23_1min.csv
  CRUDEOIL/CRUDEOIL_2026-10-23_1min.csv
```

Timestamps are candle **start** times in IST. 5-min files are built from the 1-min candles (O=first, H=max, L=min, C=last, volume=sum; OI, greeks and bids = value at the end of the bucket).
Snapshot columns (OI, greeks, bids, depth) are captured live a few seconds after each minute closes, so they are only filled for minutes the agent was running.

## Setup

```bash
python -m pip install -r requirements.txt
```

1. Create a SmartAPI app at https://smartapi.angelbroking.com/ and enable TOTP.
2. Copy `.env.example` to `.env` and fill in the API key, client code, PIN and TOTP secret.
3. Adjust `config.yaml` (expiries, strikes each side of ATM, holidays, ...).

## Running

```bash
python run_agent.py
```
Runs today's session: logs in at 09:10, collects every minute until 15:40, does a final candle backfill, exits.

| Command | Purpose |
|---|---|
| `python run_agent.py --daemon` | keep running across days |
| `python run_agent.py --check` | test login, quotes and candles once (OK/FAIL) |
| `python run_agent.py --once` | one cycle right now (ignores market hours) |
| `python run_agent.py --once --mock` | offline test with generated data, no credentials |
| `python fetch_history.py` | download all past NIFTY spot candles Angel One has (see below) |

### Past index history

`fetch_history.py` downloads as much NIFTY spot history as Angel One serves, to study patterns
and levels: daily, 15-min, 5-min and 1-min candles into `Data/NIFTY/HISTORY/NIFTY_<1day|15min|5min|1min>.csv`.
Re-running fetches only what is missing (newer candles, then older ones until Angel One has none), and it saves
after every request, so it can be stopped and resumed. It refuses to run in market hours (it would share the
~10-15 candle requests/min with the live collector) unless `--force`. Expired option contracts can't be
downloaded, because Angel One only serves live tokens.

```bash
.venv/bin/python fetch_history.py                         # all intervals
.venv/bin/python fetch_history.py --intervals ONE_DAY     # only daily candles
```

### Automatic start (Ubuntu 24.04 server)

```bash
git clone <repo-url> MarketDataAgent && cd MarketDataAgent
bash deploy/setup_ubuntu.sh        # venv + systemd timer, creates .env from the template
nano .env                          # fill in Angel One credentials
.venv/bin/python run_agent.py --once   # quick live test
```
A systemd timer starts the agent at 09:05 IST Mon–Fri, even if the server clock is UTC. Data is written to `Data/` in the project folder.

| Command | Purpose |
|---|---|
| `systemctl list-timers marketdataagent.timer` | next scheduled run |
| `systemctl status marketdataagent` | is it running now |
| `journalctl -u marketdataagent -f` | live log (also in `logs/`) |
| `git pull && .venv/bin/pip install -r requirements.txt` | update to the latest code |

### Automatic start (Windows Task Scheduler)

```bash
powershell -ExecutionPolicy Bypass -File install_task.ps1
```
Registers the `MarketDataAgent` task at 09:05 Mon–Fri. The PC must be on (or able to wake) and logged in to the network.

## Analysis dashboard

A web dashboard (`analysis/app.py`, Streamlit + Plotly) for exploring one expiry at a time. Pick the index,
expiry, trading days, 1/5-min candles and strike range in the sidebar. "Auto-refresh when new data arrives" is on by
default in market hours (09:15–15:45 IST, weekdays) and switches off at the close.

| Tab | What it shows |
|---|---|
| Overview | spot candles + futures + max pain, futures OI, put-call ratio, ATM straddle premium |
| PCR | put-call ratio (OI) with spot, PCR change and % change vs previous bar, change-in-OI PCR (PE vs CE OI added since open), PCR % change since open, volume PCR, table + CSV download |
| Open interest | CE / PE OI-change heatmaps (strike x time, spot overlaid), OI by strike at any moment |
| Build-up | long/short build-up, short covering, long unwinding per strike for any window, plus a timeline |
| Volatility & gamma | ATM IV, IV smile now vs earlier, gamma exposure by strike |
| Order flow | call-vs-put bid pressure and whether it leads spot moves (lead/lag correlation) |
| Contract | one strike: candles, volume, OI, IV, delta, bid/ask ratio, CSV download |
| Data explorer | every row in a sortable table: Excel-like column filters, or SQL (DuckDB) over `options` and `index_data`, with example queries and CSV download |
| Backtest | runs the frozen option-buying setups (9, 12, 13 and 14) on chosen days (or uploaded CSVs): trades, scoreboard, daily and cumulative net points; saves results to a forward-test journal |

Each tab has a "How to read this" note.

**Install on the server** (once, after `setup_ubuntu.sh`):
```bash
bash deploy/setup_ui.sh
```
It runs as the `marketdataui` service, listening only on the server itself (127.0.0.1:8501).
To open it, start an SSH tunnel from your PC and browse to http://localhost:8501:
```bash
ssh -L 8501:localhost:8501 root@<server-ip>
```

**Open it from the internet, with a login** (one username + two passwords, both required):
```bash
bash deploy/setup_ui.sh --public
```
It asks for the username and the two passwords (only salted hashes are saved, in `.env`), creates a
self-signed HTTPS certificate, listens on all addresses and opens port 8501 in ufw if ufw is on.
Browse to `https://<server-ip>:8501` (the browser warns once about the certificate: Advanced → Proceed).
If your VPS provider has its own firewall, allow TCP 8501 there too.

* Change the login: `.venv/bin/python analysis/set_dashboard_password.py && sudo systemctl restart marketdataui`
* The login page and browser tab only show "Library Management" (`PUBLIC_NAME` in `analysis/auth.py`); the real
  dashboard appears after login.
* 5 wrong attempts from one IP lock that IP out for 15 minutes.
* You stay logged in for 7 days (`SESSION_DAYS` in `analysis/auth.py`) through page reloads, new tabs,
  dropped connections and dashboard restarts; the browser keeps a signed cookie. **Log out** ends it.
  Changing the passwords logs every browser out.
* In public mode the dashboard refuses to start without a login configured.
* Back to tunnel-only: `bash deploy/setup_ui.sh`

### PCR files

`analysis/export_pcr.py` writes the put-call ratio for every expiry to CSV, one row per bar:
```
Data/NIFTY/PCR/2026-11-03/NIFTY_PCR_2026-10-28_1min.csv    <- expiry folder, one file per day
Data/NIFTY/PCR/2026-11-03/NIFTY_PCR_2026-10-28_5min.csv
```
| Column | Meaning |
|---|---|
| `pcr` | put OI ÷ call OI (whole open interest, all tracked strikes) |
| `pcr_prev` | actual PCR at the previous candle |
| `pcr_chg`, `pcr_chg_pct` | PCR change vs `pcr_prev`, absolute and % |
| `ce_oi_chg`, `pe_oi_chg` | OI added since the day's first bar (each strike from when it started being tracked) |
| `chg_oi_pcr` | change-in-OI PCR = `pe_oi_chg` ÷ `ce_oi_chg` |
| `pcr_chg_open`, `pcr_chg_open_pct` | PCR change since the day's first bar, absolute and % |
| `spot`, `ce_oi`, `pe_oi`, `ce_volume`, `pe_volume`, `pcr_volume`, `contracts` | context; a jump in `contracts` means a new strike joined |

It only reads the collected CSVs, so it never affects the collector. Install the timer that runs it every
minute in market hours (and once at 16:05 after the backfill), and build files for data collected so far:
```bash
bash deploy/setup_pcr.sh
```
Run it by hand any time: `.venv/bin/python analysis/export_pcr.py` (add `--all` to rebuild every expiry).

Run it locally against any copy of the data: `MDA_DATA_DIR=/path/to/Data streamlit run analysis/app.py`.

### Backtest of the setups

`analysis/setups_backtest.py` holds the rules (in its docstring) and runs them for the dashboard's Backtest tab:
setups 9, 12, 13 and 14 (1–7 were removed on 23 Dec 2026; their code is in the git history). In the tab, each
chosen day uses its own collected expiries. The collector keeps two expiries (`options.NIFTY.expiries: 2`), because
setup 9 trades next week's expiry on Monday and Tuesday and setups 12, 13 and 14 always do. All buy at the signal candle's close,
and every signal counts as bought: live, a sent BUY is never cancelled, because the executor handles the real fill.

**Setup 9** (round level crossed on high volume, `run_round`): a 5-min spot candle closes across a round 100 level
(above it → CE, below it → PE, bars closing 09:30–14:45) and that level's own option (25800 CE / 25800 PE) traded at
least **4×** its usual volume on that candle (5-min volume vs the 30 minutes before). It buys the option **200 pts in
the money** (25600 CE / 26000 PE) at the signal candle's close, from the nearest expiry at least 2 days away. Exit: option −5%; once the
option has been +10% the stop moves to entry + 2; option +40%; or 14:45. One trade at a time. On 3 years of data
(Nov 2023 – Nov 2026): 106 trades, +1,010 points after costs, profit factor 2.06, positive in 2024, 2025 and 2026.
Settings: `R9_*` in `setups_backtest.py`.

**Setup 12** (15-min engulfing candle at a round level, `run_engulf`): a bullish (→ CE) or bearish (→ PE) engulfing
candle on 15-min spot, closing 09:44–14:29, body 30–70 pts, no wick bigger than its body, touching a multiple of 50.
The candle before the pattern must not reach beyond it, and the close must be ≥ 20 pts from the day's high / low and
≥ 30 pts before the next round 100. It buys **next calendar week's** expiry, nearest strike ≥ 80 pts in the money. Exit:
spot beyond the engulfing candle's low (CE) / high (PE); at each 15-min close the stop rises to option close − 10, only
once that is above entry; or 15:15. On 3 years of data (Nov 2023 – 19 Nov 2026): 109 trades, +1,106 points after costs,
profit factor 2.0. Settings: `E12_*`. It needs the INDEX files, so not uploaded CSVs. Full write-up of the setups:
`docs/SUCCESSFUL_STRATEGIES.md`. `analysis/backtest_report.py` runs setups 9, 12, 13 and 14 month by month over all data
and writes day/month/year tables to `Data/BACKTEST/`.

**Setup 13** (15-min morning / evening star with a doji, `run_star`): three 15-min spot candles, the third closing
09:59–14:59: a body ≥ 20 pts, then a doji (body ≤ 15% of its range and ≤ 30% of the first body), then the opposite colour
closing past the middle of the first body with no wick bigger than half its own body. Morning star → CE, evening star → PE,
**next calendar week's** expiry, nearest strike ≥ 80 pts in the money, bought at the third candle's close. Exit: spot beyond
the doji's low (CE) / high (PE); once the option has been +15 the stop is the buy price; 60 minutes; or 15:15. Nov 2023 –
22 Dec 2026: 128 trades, +1,389 points before costs, profit factor 2.5. Settings: `S13_*`. It needs the INDEX files.

**Setup 14** (15-min sideways range broken by 12:30, `run_range`): six 15-min spot candles of the same day inside a band
≤ 1.96 × ATR(14) whose top and bottom are each touched at least twice, then a candle closing > 0.1 ATR beyond it with a body
≥ half its range, 11:00–12:30. No trade when the previous day's high-low range was above 1.6% of spot. Up → CE, down → PE, **next calendar week's** expiry, nearest strike ≥ 80 pts in the money,
bought at that close. Exit: option −10%; once it has been +20% the stop is the buy price; option +40%; or 15:15. Nov 2023 –
22 Dec 2026: 162 trades, +2,199 points before costs, profit factor 2.2. Settings: `S14_*`. It needs the INDEX files,
also of at least 3 earlier days (for the ATR).

**Setup 15** (9 / 26 EMA cross, a scalp, `run_ema`): a 5-min spot candle closing 09:20–15:00 on which EMA 9 crosses EMA 26 with a
body > 20 pts that way, and three signs: ATR(14) ≤ 13.8% of the 10-day average daily range, the opening gap not more than 20 pts
against the trade, and PCR (nearest expiry, OI) moved the trade's way in 15 minutes (log change > 0.013). Up → CE, down → PE,
**next calendar week's** expiry, the strike closest to the money with a delta > 0.66, bought at that close. Exit: option −3%,
option +18%, or 15:15. Nov 2023 – 22 Dec 2026: 156 trades, +1,877 points before costs, profit factor 2.9. Settings: `S15_*`.
It needs the INDEX files, also of the 10 trading days before.

Each run can save its days to `Data/BACKTEST/setups_journal.csv`; re-running a day replaces it. The journal view
hides the days each setup's rules were found on (up to 10 Dec 2026 for 9, 22 Dec 2026 for 12 to 15). The same can be
run by hand on combined option CSVs (Data explorer export format):
```bash
.venv/bin/python analysis/setups_backtest.py Full_data.csv [more.csv ...]   # --no-save, --journal PATH, --index-dir PATH
```

### Telegram BUY / SELL alerts

`analysis/live_signals.py` sends the trades of the setups in `config.yaml` → `signals.setups` (setups 9, 12, 13, 14 and 15) to
Telegram as they happen. Every minute (09:00–15:20 IST,
25 s after the collector writes the minute) it replays today's collected data through the backtest code, so the
alerts are exactly the backtest's trades:

| Alert | When |
|---|---|
| 🟢 BUY | the 5-min candle (setups 12, 13 and 14: 15-min) with a setup signal has closed: contract, setup, level, spot, exit levels. The backtest buys at that candle's close |
| 🔴 SELL | an alerted trade hits its exit (setup 9: option −5%, stop at entry + 2 after +10%, option +40%, 14:45; setup 12: spot through the engulfing candle, trail stop, 15:15; setup 13: spot through the doji, the buy price after +15, 60 minutes, 15:15; setup 14: option −10%, the buy price after +20%, option +40%, 15:15; setup 15: option −3%, option +18%, 15:15), with entry/exit prices and P&L |
| 📋 Summary | once after 15:17 (14:50 with setup 9 alone): the day's alerted trades and total net points |

Install on the server (asks for the bot token, finds your chat id, sends a test message, installs the timer):
```bash
bash deploy/setup_signals.sh
```
Create the bot first: in Telegram message **@BotFather** → `/newbot` → copy the token.
Choose which setups alert in `config.yaml` → `signals.setups`. Sent alerts are remembered in
`Data/SIGNALS/<date>.json` (nothing is sent twice; a failed send is retried next minute); alerts more than
`signals.stale_minutes` old are skipped, e.g. after downtime. Check a past day without sending anything:
`.venv/bin/python analysis/live_signals.py --replay 2026-11-11`. Send a past day's alerts to Telegram, each
marked 🧪 TEST, to see the real messages: `.venv/bin/python analysis/live_signals.py --send-test 2026-11-11 [more days]`
(a few minutes per day). Log: `journalctl -u marketdatasignals -f`.

To send the alerts to several people, create a Telegram group with them and the bot, send a message in it,
and put the group's chat id (negative, from `--find-chat`) in `TELEGRAM_CHAT_ID`.

### Trade Executor (automatic orders)

This agent is the brain; the **Trade Executor** (its own server, `http://162.35.172.36:8000`; it accepts only this server's IP, `74.50.64.172`) places
the orders at Zerodha. The same minute runner sends it signals in the executor's format (SIGNAL_SPEC,
2026-11-18) for the setups in `config.yaml` → `executor.setups` (setups 9, 12, 13, 14 and 15):

| When | Signal |
|---|---|
| a signal's 5-min candle closes | `NEW` `CALL`/`PUT`, contract `NIFTY 25300 CE (17 NOV 2026) @ <signal close>`, Zerodha holds `sl` and `tp` as a GTT. Setup 9: `sl` = −5%, `tp` = +40% of the signal close. Setups 12 and 13: `sl` = −30% (a safety stop no backtest trade reached; without an `sl` the executor would set its own 5%), no `tp`. Setup 14: `sl` = −10%, `tp` = +40%. Setup 15: `sl` = −3%, `tp` = +18%, never moved |
| setup 9's option has been +10% | `UPDATE` with `sl` = signal close + 2 (sent once; Zerodha's GTT then holds the moved stop) |
| setup 12: a 15-min close raises the trail stop | `UPDATE` with `sl` = option close − 10 |
| setup 13's option has been +15, setup 14's +20% | `UPDATE` with `sl` = signal close (sent once) |
| the backtest exits (setup 9: −5%, entry + 2, +40%, 14:45; setup 12: spot through the engulfing candle, the trail stop; setup 13: spot through the doji, 60 minutes; setups 14 and 15: the stop or target. The executor squares 12 to 15 off itself at 15:10) | `SELL` with the trade's `trade_id` (a `409 already closed` after a GTT exit is fine) |
| the buy doesn't fill at the signal close | nothing: a sent `NEW` is never cancelled (the fill is the executor's job) |

- `GET /status` is read before every decision: one trade at a time (a signal while the executor holds a trade
  is skipped), and a trade that ended there (GTT stop, 15:10 square-off, manual exit) is noticed.
- Retries only when the executor doesn't answer (0.5 / 1 / 2 s, same `trade_id`); a lost answer followed by
  `was already used` is resolved from `/status`. Signals older than `executor.stale_minutes` are never sent.
- Every executor event (BUY sent, SELL sent, refused, closed at the executor, executor unreachable) is posted
  to Telegram with a 🤖 Executor prefix. What was sent is kept in `Data/SIGNALS/<date>.json` under `exec`.
- Check the connection with `.venv/bin/python -m market_agent.executor --status`. A `403` means this server's IP isn't
  registered on the executor; no answer means the executor is down or its firewall drops this server. Either way no
  order is sent, and a 🤖 Executor warning goes to Telegram.
- Quantities, accounts and paper/live mode are the executor's settings. The executor buys at the live price,
  so the fill can differ from the backtest's limit at the signal close.
- Check it can reach the executor: `.venv/bin/python -m market_agent.executor --status`.
  Switch off: `executor.enabled: false`.

## Notes / limits

* Volume is in units (contracts x lot size), like OI and bid/ask quantities. Angel One's REST candles report F&O volume in lots; the agent converts them.
* Live candles are built from ticks: a minute with no trades gets a flat candle at the previous close with volume 0. The minute the agent starts in is skipped (only partly seen), and the first candle's volume is blank until the end-of-day backfill.
* `collection.mode: poll` is the old REST-only mode; on this account it only keeps up with ~10–15 candle calls per minute.
* Holidays: weekends are skipped. Exchange holidays are skipped if listed in `config.yaml`, or detected automatically when no index candles appear by 09:25.
* Contracts are picked around the ATM at start-up. With `track_new_atm_strikes: true`, new strikes are added when the index moves.
* If a CSV is open in Excel, it cannot be written to; the agent retries on the next cycle.
* Logs: `logs/agent_YYYY-MM-DD.log`.
