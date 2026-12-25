# Successful Strategies

NIFTY option-buying strategies that made money in our backtests. Last updated: 25 Dec 2026.

| Strategy | Idea | Trades | Win % | 3-year points | Status |
|---|---|---|---|---|---|
| [Setup 9](#setup-9--round-level-break-with-high-volume) | Spot breaks a round 100 on high option volume | 106 | 28% | **+1,010** | Rules locked. In the live code (Telegram + Trade Executor) |
| [Setup 12](#setup-12--15-minute-engulfing-near-a-round-level) | 15-minute engulfing candle at a multiple of 50 | 109 | 69% | **+1,106** | Rules locked. In the live code from 23 Dec 2026 (Telegram + Trade Executor) |
| [Setup 13](#setup-13--15-minute-morning--evening-star-with-a-doji) | 15-minute morning / evening star with a doji | 128 | 40% (28% at zero) | **+1,389** (before costs) | Rules fixed 23 Dec 2026. In the live code (Telegram + Trade Executor) |
| [Setup 14](#setup-14--15-minute-range-broken-by-1230) | 15-minute sideways range broken by 12:30 | 162 | 40% | **+2,199** (before costs) | Rules fixed 25 Dec 2026. In the live code (Telegram + Trade Executor); little proven |
| [Setup 15](#setup-15--9--26-ema-cross-scalp) | 9 / 26 EMA cross on 5-minute candles, a scalp | 156 | 33% | **+1,877** (before costs) | Rules fixed 25 Dec 2026. In the live code (Telegram + Trade Executor); newest and least proven |
| [Both together](#both-setups-together) | One trade at a time | 213 | 49% | **+2,162** | |

**How to read the numbers**
- Period: 20 Nov 2023 to 19 Nov 2026. December 2026 (1-22) is always shown separately.
- Points are option points for one unit, after 2 points of cost per trade. Rupees = points x quantity.
- Backtest buys at the option's price at signal time and assumes the SL fills exactly at its price.
- Times are 1-minute candle times: "09:44" means the candle that ends at 09:45.

---

## Setup 9 – Round level break with high volume

**Idea:** when spot crosses a round 100 level and that level's option trades far more than usual, the move often continues. Most trades lose a little; a few win big.

### Entry
| | CALL | PUT |
|---|---|---|
| Signal (5-minute spot candle) | Closes at or above a multiple of 100, previous close was below it | Closes at or below a multiple of 100, previous close was above it |
| Volume check | CALL at that level: this candle's volume is at least **4x** its average 5-minute volume over the 30 minutes before | Same, using the PUT at that level |
| Buy | CALL 200 points below the level | PUT 200 points above the level |

- **Expiry:** nearest expiry that is at least 2 days away.
- **Time:** signals from about 09:30; in the backtest the last entry was 14:39.
- **Price:** option price at the close of the signal candle. One trade at a time.

### Exit
1. **SL:** 5% below the buying price.
2. **Move SL:** once the option has been up 10%, SL = buying price + 2.
3. **Target:** 40% above the buying price.
4. **Time:** square off at 14:45.

### Example – 15 Dec 2026
At 12:29 spot closed above 25,900 with volume 4.9x normal. Bought 25700 CE (22 Dec expiry) at 353.00, out at 14:45 at 366.80. **Result: +11.8.**

### Results
| 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 19 Nov) | 3 years | Dec 2026 |
|---|---|---|---|---|---|
| -46 | +540 | +252 | +264 | **+1,010** | +12 (1 trade) |

- Average win +65, average loss -13. Best +155, worst -33.
- Worst losing stretch 134 points. Longest losing run: 11 trades in a row.
- How trades ended: 9 hit the target (+1,101), 22 at 14:45 (+855), 23 at buying price + 2 (0), 52 hit the 5% SL (-947).

### Weak points
- About 7 of 10 trades don't win, so long losing runs are normal.
- The profit depends on a few big winners; missing one or two of them changes a year.

---

## Setup 12 – 15-minute engulfing near a round level

**Idea:** an engulfing candle at a round level shows buyers or sellers taking over. Take it only when there is room to move, protect with the candle's low/high, then trail.

### Entry – all of these must be true
| # | Rule | CALL (bullish) | PUT (bearish) |
|---|---|---|---|
| 1 | Engulfing (15-minute spot candles) | Red candle, then a green one that opens at or below the red close and closes above the red open | Green candle, then a red one that opens at or above the green close and closes below the green open |
| 2 | Body size | Engulfing body 30-70 points, first candle's body at least 5 | Same |
| 3 | Wick | Neither wick of the engulfing candle is bigger than its body (first candle not checked) | Same |
| 4 | Round level | Engulfing candle's high-low range touches a multiple of 50 | Same |
| 5 | 1-candle rule | Candle before the pattern has its low above the pattern's low | Candle before the pattern has its high below the pattern's high |
| 6 | Room to the day's extreme | Close is at least 20 points below the day's high so far | Close is at least 20 points above the day's low so far |
| 7 | Room to the next 100 | Close is at least 30 points below the next multiple of 100 | Close is at least 30 points above the next multiple of 100 below |

- Rule 5: "pattern" means both candles together. For an early trade, the candle before can be from the previous day.
- Rule 6: the day's high/low includes the engulfing candle itself.

### What to buy
- **Expiry:** always next calendar week's.
- **Strike:** multiple of 100, nearest one that is at least 80 points ITM.
- **Time:** at the close of the engulfing candle, 09:44 to 14:30. One trade at a time.

### Exit
1. **Main SL (on spot):** exit when spot goes below the engulfing candle's low (CALL) or above its high (PUT).
2. **Trail SL (on the option):** at every 15-minute close, SL = option price - 10, but only once that is above the buying price. It only moves up.
3. **No target.**
4. **Time:** square off at 15:15 (live, the executor does it at 15:10; over 3 years that costs about 15 points).
5. **Live only:** the executor also holds a safety SL 30% below the buying price. No backtest trade ever reached it.

### Example – 10 Dec 2026
Bearish engulfing 10:15-10:29: body 37.7, spot close 25,866.10, candle high 25,920.35, 66 points above the next 100 (25,800). Bought 26000 PE (15 Dec expiry) at 226.70. The trail SL rose to 297.55 and was hit at 14:17. **Result: +68.9.**

### Results
| 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 19 Nov) | 3 years | Dec 2026 |
|---|---|---|---|---|---|
| +57 | +567 | +216 | +267 | **+1,106** | +164 (5 trades, all won) |

- Average win +29, average loss -31. Best +103, worst -68.
- Worst losing stretch 168 points. Longest losing run: 3 trades in a row.
- How trades ended: 72 trail SL in profit (+2,085), 26 candle low/high broken (-941), 9 at 15:15 (-37), 2 trail SL at a small loss (-1).

### Weak points
- Rules were chosen on this same data, one after another. Expect clearly less from new trades.
- 20 of 35 months were positive; April to September 2026 was weak.

### Tested and rejected – don't repeat
| Idea | Result |
|---|---|
| Fixed SL/target (20%/50%, 20%/20%, 7% trail) | Replaced by candle SL + 10-point trail, by choice |
| SL to buying price when a candle closes beyond the pattern | Turned a profit into a loss |
| 2, 3, 4 or 5 candles instead of the 1-candle rule | Fewer trades, lower total |
| Candle before the pattern must be red (CALL) / green (PUT) | +942 fell to +591 |
| n-2 candle's high/low beyond both bodies | +942 fell to +540 |
| OI and volume filters (47 measures) | None reliable |
| Wick limit on the first candle | +1,030 fell to +724 |

---

## Both setups together

One trade at a time, whichever signals first. They overlapped only twice in 3 years.

| | 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 19 Nov) | 3 years | Dec 2026 |
|---|---|---|---|---|---|---|
| Trades | 7 | 86 | 58 | 62 | **213** | 6 |
| Points | +11 | +1,137 | +468 | +546 | **+2,162** | +176 |

- 25 of 37 months positive. Worst month: April 2026 (-153). Worst losing stretch: 189 points.
- At 4 points of cost per trade instead of 2, the 3-year total is +1,736.
- They fit well because Setup 9 wins rarely but big, while Setup 12 wins often but small.

## Before using real money
1. These are backtests, not a promise. Real fills, gaps and slippage will reduce the result.
2. Keep the rules fixed. Compare the first 20-30 live Setup 12 trades with these results.
3. Review if a losing stretch goes well past the worst one above (134 for Setup 9, 168 for Setup 12).

## Where the details are (`Data\BACKTEST\`)
- `setup12_final_trades.csv` – every Setup 12 trade
- `combined_9_12_trades_one_at_a_time.csv` – both setups' trades
- `combined_9_12_monthwise.csv` – month by month
- `setup12_findings.md` – full Setup 12 test history
- Setup 9 code: `analysis/setups_backtest.py` (`run_round`)
- Setup 12 code: `analysis/setups_backtest.py` (`run_engulf`); research copy in `Data\STRATEGIES\setup12_code\`

---

## Setup 13 – 15-minute morning / evening star with a doji

**Idea:** a strong candle, a pause (doji), then a clean candle the other way: the move often turns for about an hour.

### Entry – all of these must be true (15-minute spot candles)
| # | Candle | CALL (morning star) | PUT (evening star) |
|---|---|---|---|
| 1 | First | Red, body at least 20 points | Green, body at least 20 points |
| 2 | Middle (doji) | Body at most 15% of its own high-low range and at most 30% of the first body | Same |
| 3 | Third | Green, closes at or above the middle of the first body | Red, closes at or below the middle of the first body |
| 4 | Third, wicks | Neither wick is bigger than half its own body | Same |

- **Expiry:** always next calendar week's. **Strike:** multiple of 100, nearest one at least 80 points ITM.
- **Time:** at the close of the third candle, 09:59 to 14:59 (10:00 to 15:00 on the clock). One trade at a time.

### Exit
1. **Main SL (on spot):** spot goes below the doji's low (CALL) or above its high (PUT).
2. **Protect:** once the option has been up 15 points, SL = buying price.
3. **Time:** 60 minutes after the signal, or 15:15 (live: the executor squares off at 15:10).
4. **No target, no trail.** Live only: a safety stop 30% below entry; the deepest backtest dip was 26%.

### Results (points before costs, 20 Nov 2023 to 22 Dec 2026)
| 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 22 Dec) | Total |
|---|---|---|---|---|
| +2 | +242 | +680 | +466 | **+1,389** |

- 51 winners, 36 at zero, 41 losers. Average win +45, average loss -23. Profit factor 2.5, worst losing stretch 168 points.

### Weak points
- Rules were chosen on this same data; no new days have been tested yet.
- Without the best 5 trades the total is +556.

### Tested and rejected
Fixed targets, 5-minute candles, trailing SLs, tighter option SLs, leaving early when losing. Details: `Data\BACKTEST\setup13_findings.md`.

---

## Setup 14 – 15-minute range broken by 12:30

**Idea:** after a quiet, sideways morning, a strong candle out of the range often starts the day's move.

### Entry – all of these must be true (15-minute spot candles)
| # | Rule | Detail |
|---|---|---|
| 1 | Sideways range | The 6 candles before the breakout, all of the same day, fit in a band no wider than 1.96 x ATR(14) |
| 2 | Tested | At least 2 of them have their high in the top 20% of the band, and at least 2 their low in the bottom 20% |
| 3 | Breakout | The next candle closes beyond the band by more than 0.1 ATR: up = CALL, down = PUT |
| 4 | Strong candle | Its body is at least half its high-low range |
| 5 | Fresh | No breakout to the same side in the 6 candles before |
| 6 | Time | The breakout candle closes from 11:00 to 12:30 |
| 7 | Not after a big day | No trade when the previous trading day's high-low range was above 1.6% of NIFTY (about 400 points at 25,000) |

- **Expiry:** always next calendar week's. **Strike:** multiple of 100, nearest one at least 80 points ITM.
- **Price:** option price at the close of the breakout candle. One trade at a time.

### Exit
1. **SL:** 10% below the buying price.
2. **Move SL:** once the option has been up 20%, SL = buying price.
3. **Target:** 40% above the buying price.
4. **Time:** 15:15 (live: the executor squares off at 15:10).

### Results (points before costs, 20 Nov 2023 to 22 Dec 2026)
| 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 22 Dec) | Total |
|---|---|---|---|---|
| -35 | +474 | +371 | +1,388 | **+2,199** |

- 27 trades hit the target, 12 came back to the buying price, 76 hit the 10% SL, 47 ended at 15:15.
- Profit factor 2.2, worst losing stretch 321 points. Without rule 7: 181 trades, +1,804, 1.75 and 498.
- One trade at a time with setups 9, 12 and 13: +5,630 points, worst stretch 284 (9, 12 and 13 alone: +3,931 and 183).

### Weak points
- More than half of the profit comes from 2026; 2023 to 2025 together made +810.
- Rule 7 was the best of 617 filters tried and rests on 19 skipped trades; it also held on NIFTY 2015-2023.
- About half of the trades lose. It can hold a position for hours and then blocks the other setups' trades.
- The exit was picked from many tried on the same trades; no new days have been tested yet.

### Tested and rejected
Buying the retest, trailing SLs, a second entry after the SL, managing on 5-minute candles, leaving within 2 hours. Details: `Data\BACKTEST\setup14_range_breakout_findings.md`.

---

## Setup 15 – 9 / 26 EMA cross (scalp)

**Idea:** a strong 5-minute candle that turns the short trend, taken only when the market still has room to move and option sellers agree. Two of three trades lose a little; the winners make 18%.

### Entry – all of these must be true (5-minute spot candles)
| # | Rule | Detail |
|---|---|---|
| 1 | Cross | EMA 9 crosses EMA 26 on this candle: up = CALL, down = PUT (EMAs of the closes, carried on over the days) |
| 2 | Strong candle | Body above 20 points in that direction |
| 3 | Time | The candle closes from 09:20 to 15:00 |
| 4 | Not fast already | ATR(14) before the candle is at most 13.8% of the average daily range of the last 10 trading days |
| 5 | Opening gap | Not more than 20 points (at NIFTY 25,000) against the trade |
| 6 | PCR | OI put-call ratio of the nearest expiry (strikes within 1,000 points) moved the trade's way in 15 minutes: log change above 0.013 for a CALL, below -0.013 for a PUT |

- **Expiry:** always next calendar week's. **Strike:** multiple of 100, closest to the money with a delta above 0.66.
- **Price:** option price at the close of the signal candle. One trade at a time.

### Exit
1. **SL:** 3% below the buying price. 2. **Target:** 18% above it. 3. **Time:** 15:15 (live: the executor squares off at 15:10).

### Results (points before costs, 20 Nov 2023 to 22 Dec 2026)
| 2023 (Nov-Dec) | 2024 | 2025 | 2026 (to 22 Dec) | Total |
|---|---|---|---|---|
| -25 | +377 | +415 | +1,110 | **+1,877** |

- Profit factor 2.9, worst losing stretch 118 points.
- With the server's narrower strikes (within 500 points of spot) the PCR sign gives 167 trades, +1,738, 2.5 and 141.

### Weak points
- More than half of the profit comes from 2026.
- The three signs were picked from many tried on the same trades; shuffled data does as well about 9% of the time.
- The SL is small (about 10 points), so late or worse fills hurt this setup more than the others.

### Tested and rejected
SL 6%, body above 10, starting at 09:25 or 09:30, SL to the buying price, early exits. Details: `Data\BACKTEST\setup15_ema_9_26_findings.md`.

---

## Adding a new strategy
Copy this block and add a row to the table at the top. Add a strategy only when its rules are locked, it is profitable after costs over the 3 years, and no single year carries the whole result.

    ## Setup N – name
    **Idea:**
    ### Entry
    ### What to buy
    ### Exit
    ### Example
    ### Results (each year, 3 years, average win/loss, worst losing stretch)
    ### Weak points
    ### Tested and rejected
