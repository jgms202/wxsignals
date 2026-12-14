# wxsignals: notes for future sessions

GB weather-to-energy signals proof of concept. Design and decisions: `PLAN.md`. Status at the bottom.

## Run

- `make setup`, `make backfill`, `make test`, `make lint`. Python venv in `.venv` (3.12+; CI uses uv + 3.12).
- Data lands in `data/<table>/month=YYYY-MM/part.parquet` (gitignored). Read with `wxsignals.store.read_table`.
- HTTP responses for frozen history are cached in `data/.cache/`, so a rerun is fast.

## Rules that must not be broken

- **No lookahead.** Every input has `available_at`; every forecast has `issue_time`. Build rows with `pit.join_available` and check with `pit.assert_point_in_time`. `tests/test_no_lookahead.py` must pass.
- Backtest convention: lead day L = forecast as it stood 24 x L h before the valid hour; issue time is 00:00 UTC of day D - (L - 1). See `features/nwp.py`.
- Net demand = national demand (INDO) minus transmission wind (FUELHH WIND). Solar is forecast but not subtracted (INDO already nets embedded solar).
- Free data only. Open-Meteo is non-commercial only. Do not publish ENTSO-E or exchange prices.
- The held-out period (from `heldout_start` in `config.yaml`) is evaluated once. Record it in `BACKTEST.md`.
- Signal log is append-only. Never edit past rows.

## Tables

`demand_outturn`, `wind_outturn`, `solar_outturn`, `mid_price`, `system_price`, `neso_demand_forecast` and `neso_wind_forecast` (as of each 00:00 UTC, column `asof`), `nwp_features` (weighted GB series by `valid_time` and `lead_day` 0 to 7), `forecasts` (walk-forward output), `live_forecasts`, `live_signals`, `ens_wind` (ensemble sample, local only).

## Commands

- `make train` (walk-forward forecasts + `reports/skill.*`), `make backtest` (dev period + `BACKTEST.md`), `make forecast`, `make score`, `make export` (JSON for the site), `make site-dev`, `make site-build`.
- Before every push: `.venv/bin/ruff check src tests`, `.venv/bin/mypy src`, `.venv/bin/pytest -q`, `cd site && npx tsc -b`. CI fails on a ruff line over 100 characters.
- Live log: a git worktree of the `data` branch at `databranch/`. Check it with `python -m wxsignals.live.log databranch`.

## Traps found

- macOS `tar` adds `._*` files. Make the store archive with `COPYFILE_DISABLE=1`. `store.read_table` reads only `part.parquet`.
- ECMWF "latest" can mix two runs while one is being published: always pin the run (`ecmwf.latest_run`).
- One set of signals per weather run. `run_forecast` exits early when `status.json` already has that run.
- The AWS mirror answers "503 SlowDown" often. Retry with short waits (`ensemble_backfill._get`). Its ensemble files hold 50 perturbed members, no control.
- The final quantile stage must stay small (see `FINAL_PARAMS`): each half hour appears once per lead, so large trees memorise.
- NESO wind forecast runs about 1.5 GW above FUELHH wind (different definition). Surprise signals are anomalies from the trailing 30-day mean gap.

## Status (2026-12-14)

- Milestones 1 to 3 done. Held-out period evaluated once (see `BACKTEST.md`): no signal has an edge. Do not tune further on it.
- Milestone 4: workflows `forecast` (09:10, 21:10 UTC) and `score` (hourly) run on GitHub. Acceptance needs 3 days unattended, from 2026-12-15.
- Milestone 5: site live at https://jgms202.github.io/wxsignals/ . Lighthouse not run yet.
- Not done: ensemble in the live pipeline, AIFS on the schedule, ERA5 climatology, REPD weights, ENTSO-E prices.
