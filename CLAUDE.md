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

`demand_outturn`, `wind_outturn`, `solar_outturn`, `mid_price`, `system_price`, `neso_demand_forecast` and `neso_wind_forecast` (as of each 00:00 UTC, column `asof`), `nwp_features` (weighted GB series by `valid_time` and `lead_day` 0 to 7).

## Status

- Milestone 1 (data layer): clients, tests, backfill done.
- Next: milestone 2 (models and skill).
