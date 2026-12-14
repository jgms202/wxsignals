# PLAN: weather-to-energy signals (GB), proof of concept

Status: agreed 2026-12-14 (decisions in section 12).
Endpoints below were probed live on 2026-12-14 unless marked "not checked".

## 1. Summary

- NWP in, GB half-hourly demand / wind / solar / net demand out, for each ECMWF run.
- Post-process against history. Benchmark against persistence, climatology and NESO.
- Three signals (surprise, revision, tightness), tested against MID and system prices.
- Runs on GitHub Actions. Signals are logged to a `data` branch before outcomes exist.
- Static dashboard on GitHub Pages. Research and paper trading only.

## 2. Findings that change the brief (need your decision)

| # | Finding | Effect | Proposed handling |
|---|---|---|---|
| F1 | Open-Meteo Previous Runs API (IFS 0.25) has lead days 1 to 7 only. Day 8+ returns null. | Backtest cannot cover days 8 to 10. | Backtest and skill for leads 1 to 7 days. Live forecasts still go to 10 days. Skill for days 8 to 10 comes only from the live archive as it grows. |
| F2 | The same API starts 2024-02-04 for temperature and 2024-03-07 for 100 m wind and radiation. | History is about 2.75 years, not longer. Meets the "at least 2 years" target. | Backtest window 2024-03-07 to present. Held-out final period: the last 6 months. |
| F3 | No free, light source of historical ensembles. Open-Meteo keeps ensembles for about 3 months. The ECMWF bucket on AWS (`ecmwf-forecasts`, from 2023-01-18) has `enfo`, but one step is a 6.6 GB global file (about 1 MB per member field by byte range). A 2-year GB backfill would be hundreds of GB. | No honest 2-year backtest of ensemble calibration. | Backtest: probabilistic forecast from the deterministic run, with spread learned from past errors by lead time (quantile regression). Live: archive our own GB ensemble subset from day one, and switch to true EMOS on ensemble mean and spread once about 60 days exist. Dashboard labels which method made each band. |
| F4 | NESO benchmarks are short. Half-hourly demand (NDF/TSDF) reaches about D+2. Wind (WINDFOR) reaches about D+3, hourly. Day-ahead wind and solar (DGWS) is D+1. Days 2 to 14 demand (NDFD) is daily peak only. | "Beat NESO" and the surprise signal exist only for leads up to 2 to 3 days. | Surprise signal for D+1 and D+2 only. NESO net demand = NDF minus WINDFOR minus DGWS solar where all exist. Revision and tightness cover all leads. |
| F5 | Open-Meteo Previous Runs gives one value per lead day per valid hour (the forecast made N days earlier), not each 00Z/12Z run. | Backtest issue times are daily, not twice daily. Run-to-run revision in the backtest is day-to-day. | Treat the backtest as one decision per day, with a conservative issue time (see section 5). Live uses real 00Z and 12Z runs. |
| F6 | Solar outturn from PV_Live is an estimate and is revised. Elexon demand (INDO) already has embedded solar and wind netted off. | Target definitions matter. | Demand target = INDO (national demand, as NESO forecasts it). Wind target = Elexon wind outturn (metered, transmission). Solar target = PV_Live GB. Net demand = INDO minus transmission wind. Solar is reported and forecast, but not subtracted again. I will document this clearly; say if you prefer underlying demand (INDO + PV_Live + embedded wind). |

## 3. Data sources (verified)

| Purpose | Source and endpoint | Checked | Publish-time field |
|---|---|---|---|
| Demand outturn | Elexon `/demand/outturn` (INDO, ITSDO) | OK | `publishTime` |
| Wind and solar outturn | Elexon `/generation/actual/per-type/wind-and-solar` (AGWS); fuel-type half-hourly as a cross-check | OK | `publishTime` |
| NESO demand forecast | Elexon `/datasets/NDF`, `/forecast/demand/day-ahead/history` (all vintages) | OK | `publishTime` |
| NESO wind forecast | Elexon `/forecast/generation/wind/history` (WINDFOR) | OK | `publishTime` |
| NESO day-ahead wind and solar | Elexon `/forecast/generation/wind-and-solar/day-ahead` (DGWS) | OK | `publishTime` |
| Prices | Elexon `/balancing/pricing/market-index` (MID, use APXMIDP; N2EXMIDP is zero) and `/balancing/settlement/system-prices/{date}` | OK | MID: period end. System price: `createdDateTime` |
| Solar outturn | Sheffield Solar PV_Live v4 `/gsp/0` | OK | none; assume available 1 h after period, final after 7 days |
| Historical forecasts | Open-Meteo Previous Runs API, `ecmwf_ifs025`, `*_previous_dayN` | OK, see F1, F2, F5 | derived from lead day |
| Live forecasts | ECMWF open data, `ecmwf-opendata` (IFS `oper` + `enfo`, AIFS single + ens), byte-range by param from the `.index` file | bucket and index checked; package not yet run | run time + dissemination delay |
| Training truth | ERA5 via CDS | not checked: needs your CDS key | n/a |
| Weights | REPD (wind and solar sites, capacity, dates), gridded population (GPW or WorldPop, aggregated once to 0.25 degrees and committed as a small file) | not checked | n/a |
| EU prices | ENTSO-E | phase 2, skipped | n/a |

Licences: ECMWF CC-BY-4.0; Elexon BMRS attribution text; PV_Live (attribution to Sheffield Solar, terms to re-check); Open-Meteo CC-BY-4.0 data, API free for non-commercial use only. **Replace Open-Meteo before any paid launch** (options: paid Open-Meteo plan, or our own archive of ECMWF open data from AWS). MID and system prices are Elexon data and may be shown; no power exchange or ENTSO-E series will be published.

ERA5 role: the brief wants it for model training. Because the backtest must use forecasts, I propose to train the weather-to-power models on the lead-day-1 archived forecasts (same model as live, no reanalysis-to-forecast shift), and use ERA5 only for long climatology (tightness percentiles) and as an optional longer training set. This means milestones 1 to 3 do not block on the CDS key.

## 4. Architecture

```
sources/ (clients: retry, disk cache, fixtures)
   -> raw Parquet, partitioned by date, each row with available_at
features/ (weighted GB-mean weather series, calendar)
   -> feature store keyed by (issue_time, valid_time)
models/ (demand, wind, solar, postprocess)  -> forecasts (model_version)
signals/ -> backtest/  (walk-forward, point in time)
live/ (run_forecast, log, score) -> data branch (append-only log + SHA-256)
export/ -> JSON for site/  -> GitHub Pages
```

- **Spatial handling.** Open-Meteo is a point API, so the backtest uses a fixed set of about 40 points: population centres, wind clusters (onshore and offshore from REPD) and solar clusters, each with a weight. Live GRIB fields are sampled at the same points with the same weights, so backtest and live features are the same quantity.
- **Storage.** Parquet + DuckDB. Processed tables are small (half-hourly, GB-level: a few MB per year) and live on the `data` branch. Raw NWP subsets go in a GitHub Release asset per month, not in git.
- **Config.** One `config.yaml`: points and weights, lead times, model choices, costs, limits, held-out dates.
- **Versioning.** `model_version` = semver + hash of config and training cut-off; stored on every forecast and signal with `git_sha`.
- **Python.** 3.12 in CI with `uv`. This Mac has 3.13 and no `uv`; I will use a local venv unless you want `uv` installed.

## 5. No-lookahead rules

- Every stored input has `available_at`. Every forecast row has `issue_time` and `valid_time`.
- A single join function builds training and backtest rows and drops any input with `available_at > issue_time`. A test builds a poisoned frame and must fail the join; another scans the real feature store.
- Backtest issue time. Open-Meteo's `previous_dayN` at valid hour T is the forecast as it stood at T - 24 x N h. So a forecast for delivery day D (UTC) at lead day L is issued at 00:00 UTC on day D - (L - 1) and uses `previous_dayL` for every hour: each input was available at or before the issue time. Lead day 1 covers hours 0 to 24 after issue. Inputs for early hours are up to 24 h older than a real 00:00 decision would have, so the backtest is conservative. (An earlier draft used a 09:00 issue time; that would have let 06Z-run information leak into afternoon hours.)
- NESO vintage used for surprise = latest with `publishTime <= issue_time`.
- Prices: MID for a period is known at period end; system price at `createdDateTime`.
- Walk-forward by month. Models refit monthly on data before month M only. Post-processing uses a rolling window that ends before issue time.
- Held-out final period (last 6 months) is evaluated once, after all choices are frozen. `BACKTEST.md` records the date and git SHA.

## 6. Models

1. **Demand:** LightGBM on weighted temperature, HDD/CDD, wind chill term, radiation, cloud, calendar (hour, weekday, bank holiday, clock change, school-holiday proxy), plus lagged demand available at issue time. Ridge regression as a transparent baseline.
2. **Wind:** isotonic fleet power curve from capacity-weighted 100 m speed to load factor, onshore and offshore separately, times REPD capacity by date. Refit on a rolling 12-month window. Known gap: curtailment (outturn is after curtailment).
3. **Solar:** radiation x PV capacity x learned efficiency by hour and month, with a temperature term.
4. **Net demand:** as defined in F6.
5. **Post-processing:** rolling linear bias by lead day and hour; quantile mapping; quantile regression for 10/50/90% in the backtest; EMOS live once the ensemble archive allows (F3). Each stage is scored separately.
6. **Metrics:** MAE, RMSE, CRPS (from quantiles; pinball loss), PIT, 10 to 90% coverage, by lead day. Baselines: persistence (same half hour, last available day or week), climatology, NESO.

## 7. Signals and market tests

- Signals as in the brief; surprise limited to D+1 and D+2 (F4).
- Market target: system price minus MID price for the same settlement period (the day-ahead to delivery move we can see with free data). MID is a short-term index, not the day-ahead auction; the N2EX/EPEX day-ahead auction price is not free to republish, so it is not used. This is the main weakness of the market test and will be stated on the site.
- Tests: Pearson and Spearman by lead; hit rate with Wilson interval; paper strategy with position limit, costs from config, against 1,000 shuffled-signal runs; splits by season, year and wind regime.
- I expect weak or no edge in several cells. The dashboard will say so.

## 8. Live pipeline

- `forecast.yml`: cron after dissemination of 00Z and 12Z (IFS open data is released about 7 to 8 h after run time; AIFS earlier; I will confirm current times from the ECMWF page and retry until the index file exists). AIFS first, then IFS overwrites as a new row, never an edit.
- `score.yml`: hourly; pulls outturn and prices, scores matured signals into a separate scores table.
- Log: daily Parquet + CSV on the `data` branch, append-only, one commit per run. A CI check rejects any commit that changes an earlier row. SHA-256 of each day's log is published on the site.
- Failure: sanity checks (ranges, missing steps, stale run) fail the job, open an issue via `gh`, and set a `stale` flag the site reads.
- Cost: a public repo has free Actions minutes. Each forecast run downloads about 4 params x 60 steps by byte range for `oper` (about 250 MB) and more for `enfo` (51 members: about 10 GB if all steps). I will cut `enfo` to 6-hourly steps to day 10 and 3 params (about 3 GB per run, a few minutes). If that is too slow, fall back to Open-Meteo's ensemble API for the live band.

## 9. Dashboard

- Vite + React + TypeScript + Tailwind. **ECharts** for charts: fan charts, brush/zoom, heatmaps and dense tooltips out of the box, canvas rendering for long half-hourly series, and full theme control. Observable Plot is nicer for static figures but weaker for interaction. Charts are lazy-loaded per page to keep Lighthouse above 90.
- **Design direction (your note: distinctive, not a generic template).** Working name "Isobar". A synoptic-chart identity: near-black blue-grey ground, hairline contour motifs, one electric accent (cyan-green), red and green only for down and up. Type: a characterful grotesk for headings, Inter for text, JetBrains Mono tabular figures. Signature elements: a "run clock" showing the last four ECMWF runs and their state, a lead-time ribbon heat strip for every variable, and finding-first chart titles. No card-grid-with-gradient look, no emoji, no stock icons. I will show you a static mock of the Overview page before building the other six.
- Seven pages as in the brief, plus footer disclaimer and attribution.

## 10. Milestones

| # | Milestone | Done when | Est. effort |
|---|---|---|---|
| 1 | Data layer | clients + fixtures + tests; `make backfill` gives 2024-03 to now; no-lookahead test passes | largest; backfill runtime about 1 h (Open-Meteo rate limits) |
| 2 | Models and skill | skill report vs persistence, climatology, NESO by lead day | medium |
| 3 | Signals and backtest | `make backtest` reproduces `BACKTEST.md` | medium |
| 4 | Live pipeline | 3 days unattended with committed log | needs the GitHub repo; 3 calendar days |
| 5 | Dashboard | 7 pages deployed from CI | medium; Overview mock comes early |

I will build the Overview mock during milestone 1 with real Elexon data, so you see the look early.

## 11. Risks

- **Open-Meteo rate limits** (free tier about 10,000 calls a day, weighted by variables and days): backfill is chunked, cached and resumable.
- **Point sampling vs full fields**: about 40 points is coarse for wind. Check sensitivity with 80 points.
- **Wind capacity drift and curtailment**: rolling refit helps; curtailment is not modelled.
- **PV_Live revisions**: store the pull time; score on values at least 7 days old.
- **MID vs day-ahead**: see section 7.
- **Short history**: 2.75 years, one held-out half year. Confidence intervals will be wide.
- **Actions cron jitter**: jobs can start 10 to 30 min late; the log records real `created_at`.
- **Secrets**: none needed for milestones 1 to 3. CDS and ENTSO-E are optional.

## 12. Decisions (Josh, 2026-12-14)

1. Repo: new public repo `jgms202/wxsignals`.
2. F1 to F5 accepted, plus a small real-ensemble backfill (about 3 months) from the AWS mirror to test EMOS. Size check: one member field is 0.7 to 1.3 MB, so the sample must be thin (daily 00Z run, 24-hourly steps to day 7, 2t + 100 m wind) to stay within tens of GB of transfer. Nothing but the point samples is kept on disk.
3. Net demand: NESO-style, national demand (INDO) minus transmission wind.
4. ERA5: climatology only, later, when a CDS key is in `.env`.
5. Dashboard must have its own look, not a generic template (section 9).
