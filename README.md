# wxsignals

Weather forecasts to GB electricity fundamentals signals: forecast, backtest, live log.
Proof of concept. **Research and educational use only. Not investment advice.** No real orders.

See [PLAN.md](PLAN.md) for the design and its limits, and [CLAUDE.md](CLAUDE.md) for how to run it.

```bash
make setup      # venv + site dependencies
make backfill   # history since 2024-03 into data/ (about 20 minutes, resumable)
make test
```

## Data and attribution

- **ECMWF open data** (IFS, AIFS), CC-BY-4.0. Contains modified ECMWF data. <https://www.ecmwf.int/en/forecasts/datasets/open-data>
- **Elexon BMRS.** Contains BMRS data © Elexon Limited copyright and database right.
- **Sheffield Solar PV_Live** for GB solar outturn. <https://www.solar.sheffield.ac.uk/pvlive/>
- **Open-Meteo** archived ECMWF IFS forecasts (CC-BY-4.0). Its free API is for non-commercial use only and must be replaced before any paid use.
- ERA5 (Copernicus Climate Change Service) is planned for climatology only.
