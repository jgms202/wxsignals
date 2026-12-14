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
