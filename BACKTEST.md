# Backtest

Reproduce: `make backfill && make train && make backtest` (development period).
The held-out period was run once with `python -m wxsignals.backtest.walkforward --heldout`;
the code refuses to run it again while `reports/heldout.json` exists.

**Research only. Not investment advice. No real orders.**

## Rules

- **Point in time.** Every input has an `available_at`; every forecast an `issue_time`. Rows
  are built by `pit.join_available` and checked by `pit.assert_point_in_time`
  (`tests/test_no_lookahead.py`).
- **Issue time.** A forecast for delivery day D at lead day L is issued at 00:00 UTC on day
  D - (L - 1), using the ECMWF IFS forecast as it stood 24 x L hours before each half hour
  (Open-Meteo previous-runs archive). Lead day 1 is 0 to 24 h after issue.
- **Walk-forward.** Models are refit each month on data published before that month. The final
  calibration stage is trained only on earlier out-of-sample forecasts. No K-fold.
- **Market target.** System (imbalance) price minus Market Index (MID, APX) price for the same
  half hour. Statistics by lead use daily means, so the sample size is days.
- **Paper strategy.** Position = clip(signal / 2000 MW, -1, 1) x 10 MW in that
  spread, set at issue time, lead day 1. Cost 1.0 GBP/MWh. Nothing is fitted to prices.
  Tightness uses (percentile - 0.5) x 2 as the signal.
- **Zero-skill baseline.** 1000 shuffles of whole days of the signal against days of the spread.
  `p` is the share of shuffles with at least the strategy's P&L.
- **Caveat.** MID is an index of trades near delivery, not a price dealable at issue time. This
  tests information, not an executable strategy.

## What was changed during development (before the held-out run)

1. The final quantile stage first used deep trees with date-like features. It memorised
   outcomes (train MAE 1,100 MW, test 1,800 MW for wind) and its 10-90% band covered about
   50%. Replaced by small trees on the error left after bias correction.
2. The raw gap to NESO had a standing offset: NESO's wind forecast ran about 1.5 GW above
   metered wind outturn. The surprise signals now subtract the trailing 30-day mean gap
   (earlier issue times only). Model version 0.2.0.

No change was made after the held-out run.

## Development period: 2024-11-01 to 2026-05-31 (583 days)

| Signal | P&L (GBP) | Gross (GBP) | Sharpe | Max drawdown | Day hit rate | Turnover | Zero-skill 95% | p | Daily r, lead 1 | Hit rate, lead 1 (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|
| Surprise vs NESO | -144,271 | -58,760 | -1.30 | 152,764 | 0.459 | 0.139 | 15,262 | 0.759 | -0.097 | 0.520 (0.48-0.56) |
| Wind surprise | -64,475 | 11,513 | -1.94 | 77,781 | 0.441 | 0.099 | 19,916 | 0.388 | -0.013 | 0.526 (0.48-0.57) |
| Revision | -91,300 | -31,644 | -2.74 | 94,855 | 0.415 | 0.137 | 9,643 | 0.762 | -0.003 | 0.474 (0.43-0.51) |
| Tightness | -28,951 | 38,904 | -0.33 | 66,056 | 0.423 | 0.043 | 15,613 | 0.249 | +0.020 | 0.478 (0.44-0.52) |

### Where it works and where it fails

- **Surprise vs NESO** (P&L, GBP). Season: DJF -98,284; JJA -6,952; MAM -4,728; SON -34,307. Year: 2024 2,642; 2025 -130,112; 2026 -16,802. Wind regime: high wind -7,570; low wind -90,318; mid wind -46,384.
- **Wind surprise** (P&L, GBP). Season: DJF -15,496; JJA -1,679; MAM -16,317; SON -30,983. Year: 2024 1,682; 2025 -39,686; 2026 -26,471. Wind regime: high wind -15,205; low wind 4,532; mid wind -53,803.
- **Revision** (P&L, GBP). Season: DJF -32,913; JJA -12,180; MAM -18,152; SON -28,055. Year: 2024 -9,785; 2025 -65,970; 2026 -15,545. Wind regime: high wind -26,016; low wind -33,378; mid wind -31,907.
- **Tightness** (P&L, GBP). Season: DJF 20,596; JJA -9,313; MAM -12,517; SON -27,718. Year: 2024 -29,854; 2025 18,990; 2026 -18,087. Wind regime: high wind -39,060; low wind 8,594; mid wind 1,515.

## Held-out period: 2026-06-01 to 2026-12-13 (196 days)

**First and only run: 2026-12-14T21:20:14+00:00, git commit `5f090b68f504a3e7ee2737d522d22290bd15af01`.**

| Signal | P&L (GBP) | Gross (GBP) | Sharpe | Max drawdown | Day hit rate | Turnover | Zero-skill 95% | p | Daily r, lead 1 | Hit rate, lead 1 (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|
| Surprise vs NESO | -111,341 | -82,677 | -6.69 | 117,024 | 0.376 | 0.151 | 5,598 | 1.000 | -0.232 | 0.423 (0.36-0.49) |
| Wind surprise | -85,903 | -59,758 | -5.20 | 87,000 | 0.362 | 0.098 | 6,693 | 0.998 | -0.146 | 0.434 (0.37-0.50) |
| Revision | -21,139 | -2,165 | -1.87 | 22,309 | 0.434 | 0.128 | 6,769 | 0.591 | +0.046 | 0.510 (0.44-0.58) |
| Tightness | 565 | 24,005 | 0.03 | 22,085 | 0.536 | 0.043 | 9,755 | 0.116 | +0.050 | 0.541 (0.47-0.61) |

- **Surprise vs NESO** (P&L, GBP). Season: DJF -12,352; JJA -16,209; SON -82,780. Year: 2026 -111,341. Wind regime: high wind -45,812; low wind -33,210; mid wind -32,319.
- **Wind surprise** (P&L, GBP). Season: DJF -12,383; JJA -11,277; SON -62,243. Year: 2026 -85,903. Wind regime: high wind -28,076; low wind -25,727; mid wind -32,100.
- **Revision** (P&L, GBP). Season: DJF -6,825; JJA -9,239; SON -5,075. Year: 2026 -21,139. Wind regime: high wind -8,724; low wind -2,329; mid wind -10,086.
- **Tightness** (P&L, GBP). Season: DJF -586; JJA -1,499; SON 2,650. Year: 2026 565. Wind regime: high wind -11,673; low wind 10,960; mid wind 1,278.

## Findings

- **No signal shows a usable edge.** After costs every signal loses money in development, and
  three of four lose in the held-out period. Tightness is flat (+565 GBP held out, p = 0.12).
- **The surprise signals have the wrong sign.** When our net demand forecast is above NESO's,
  the system price tends to end *below* the Market Index price: daily r = -0.10 in development
  and -0.23 held out (wind surprise: -0.01 and -0.15). In the held-out period they lose more
  than almost every shuffle (p = 1.00). Flipping the sign now would be fitting to the held-out
  period, so it is not done. It is a hypothesis for the live record to test.
- **Costs dominate.** At 1 GBP/MWh a signal that is always on pays about 240 GBP a day on
  10 MW. Wind surprise and tightness are positive before costs in development (11.5k and 38.9k
  GBP gross) and negative after.
- **The forecasts themselves are useful.** Held-out MAE at lead day 1: wind 949 MW against
  NESO's 1,615 MW; net demand 1,318 against 1,766; demand 801 against 622 (NESO is better at
  demand). See `reports/skill.md` and `reports/skill_heldout.md`. Note NESO's wind forecast
  appears to exclude curtailment, which flatters our wind comparison.
- **Limits.** One market target built from free data; 583 development days and 196 held-out
  days; backtest issue times are daily at 00:00 UTC, unlike the live 00Z and 12Z runs.
