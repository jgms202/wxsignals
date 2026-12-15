# EMOS test on a real ECMWF ensemble sample (wind, 12 UTC)

Runs 2026-10-01 to 2026-11-29 (60 runs, 50 members). EMOS trains on at least 20 earlier days. CRPS and MAE in MW.

| Lead day | n | CRPS raw ens | CRPS EMOS | CRPS ours | MAE EMOS | MAE ours | 10-90% cover raw | EMOS | ours |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 40 | 853 | 795 | 638 | 1087 | 879 | 0.53 | 0.85 | 0.82 |
| 3 | 38 | 1031 | 1070 | 1045 | 1497 | 1449 | 0.74 | 0.87 | 0.74 |
| 5 | 36 | 1530 | 1621 | 1780 | 2394 | 2539 | 0.72 | 0.86 | 0.78 |
| 7 | 34 | 2143 | 2271 | 2184 | 3387 | 3121 | 0.62 | 0.79 | 0.62 |

Small sample: one hour per day. Read it as an indication, not a result.
