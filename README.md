# wxsignals

GB power weather desk: four weather models turned into demand, wind, solar and net demand,
with a daily brief, a verification league table, and an honest test of trading signals.
Proof of concept. **Research and educational use only. Not investment advice.** No real orders.

See [PLAN.md](PLAN.md) for the design and its limits, and [CLAUDE.md](CLAUDE.md) for how to run it.

- Dashboard: <https://jgms202.github.io/wxsignals/>
- Signal log (append-only, with SHA-256 per day): branch [`data`](https://github.com/jgms202/wxsignals/tree/data)
- Backtest record: [BACKTEST.md](BACKTEST.md). Result so far: **no signal beats a zero-skill baseline.**

```bash
make setup      # venv + site dependencies
make backfill   # history since 2024-03 into data/ (about 20 minutes, resumable)
make train      # walk-forward forecasts and skill report
make backtest   # development-period backtest and BACKTEST.md
make forecast   # one live run: forecast, signals, log
make board      # multi-model board: IFS, AIFS, GFS, ICON
make score      # score logged signals whose outcomes are in
make export && make site-dev
make test && make lint
```

Secrets go in `.env` (see `.env.example`) and in GitHub Actions secrets. None is needed today.

## What is simplified

- Weather is sampled at 34 hand-weighted points, not weighted by a capacity register.
- Backtest uncertainty bands are statistical (from past errors), not from the ECMWF ensemble.
- The price target is system price minus the Market Index. It tests information, not a tradable strategy.
- Backtest covers lead days 1 to 7. Days 8 to 10 are shown live but have no measured skill.

## Data and attribution

- **ECMWF open data** (IFS, AIFS), CC-BY-4.0. Contains modified ECMWF data. <https://www.ecmwf.int/en/forecasts/datasets/open-data>
- **Elexon BMRS.** Contains BMRS data © Elexon Limited copyright and database right.
- **Sheffield Solar PV_Live** for GB solar outturn. <https://www.solar.sheffield.ac.uk/pvlive/>
- **Open-Meteo** archived ECMWF IFS forecasts (CC-BY-4.0). Its free API is for non-commercial use only and must be replaced before any paid use.
- ERA5 (Copernicus Climate Change Service) is planned for climatology only.
