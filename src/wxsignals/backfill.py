"""Backfill all history into the Parquet store. Resumable: HTTP responses are cached.

    python -m wxsignals.backfill [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--only a,b]
"""
from __future__ import annotations

import argparse
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pandas as pd

from . import config, store
from .features import nwp
from .sources import elexon, openmeteo, pvlive

log = logging.getLogger("backfill")
STEPS = ["demand", "wind", "solar", "mid", "sysprice", "neso", "nwp"]  # "mm" is opt-in


def _neso_asof_midnights(start: date, end: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """NESO demand and wind forecasts as they stood at each 00:00 UTC (our issue times)."""
    cache = config.data_dir() / ".cache" / "elexon_asof"
    dem, wnd = [], []
    d = start
    while d <= end:
        asof = datetime(d.year, d.month, d.day, tzinfo=UTC)
        try:
            dem.append(elexon.neso_demand_forecast_asof(asof, cache_dir=cache))
            wnd.append(elexon.neso_wind_forecast_asof(asof, cache_dir=cache))
        except ValueError as e:  # a 4xx for one day must not stop the backfill
            log.warning("NESO as-of %s skipped: %s", d, e)
        d += timedelta(days=1)
    return pd.concat(dem, ignore_index=True), pd.concat(wnd, ignore_index=True)


def cfg_mm() -> dict[str, Any]:
    mm: dict[str, Any] = config.load()["multi_model"]
    return mm


def _nwp(start: date, end: date, model: str | None = None,
         lead_days: tuple[int, ...] = tuple(range(0, 8)), pause_s: float = 7.0) -> pd.DataFrame:
    cfg = config.load()
    model = model or cfg["nwp_model"]
    cache = config.data_dir() / ".cache" / "openmeteo"
    # Only cache chunks that can no longer change (older than the 7-day lead window + margin).
    frozen = date.today() - timedelta(days=10)
    feats: pd.DataFrame | None = None
    for group, variables in nwp.GROUP_VARIABLE.items():
        pts = cfg["points"][group]
        for var in variables:
            name = nwp.FEATURE_NAME[(group, var)]
            log.info("open-meteo %s / %s (%d points)", group, var, len(pts))
            parts = []
            d = start
            while d <= end:
                e = min(end, d + timedelta(days=91))
                parts.append(openmeteo.previous_runs(
                    pts, var, d, e, model=model, pause_s=pause_s, lead_days=lead_days,
                    cache_dir=cache if e < frozen else None))
                d = e + timedelta(days=1)
            ser = nwp.weighted_series(pd.concat(parts, ignore_index=True), pts, name)
            feats = ser if feats is None else feats.merge(
                ser, on=["valid_time", "lead_day"], how="outer")
    assert feats is not None
    return nwp.add_issue_times(feats)


def run(start: date, end: date, only: list[str], upsert: bool = False) -> None:
    cache = config.data_dir() / ".cache" / "elexon"
    pv_cache = config.data_dir() / ".cache" / "pvlive"
    frozen_end = min(end, date.today() - timedelta(days=10))

    def split(fn, name: str, time_col: str = "valid_time") -> None:  # type: ignore[no-untyped-def]
        parts = []
        if start <= frozen_end:
            parts.append(fn(start, frozen_end, cache_dir=cache))
        if frozen_end < end:
            parts.append(fn(max(start, frozen_end + timedelta(days=1)), end))
        df = pd.concat(parts, ignore_index=True)
        store.write_table(name, df, time_col, key=[time_col] if upsert else None)
        log.info("%s: %d rows, %s to %s", name, len(df), df[time_col].min(), df[time_col].max())

    if "demand" in only:
        split(elexon.demand_outturn, "demand_outturn")
    if "wind" in only:
        split(elexon.wind_outturn, "wind_outturn")
    if "mid" in only:
        split(elexon.market_index, "mid_price")
    if "sysprice" in only:
        split(elexon.system_prices, "system_price")
    if "solar" in only:
        df = pvlive.gb_solar(start, end, cache_dir=None if end > frozen_end else pv_cache)
        store.write_table("solar_outturn", df, "valid_time",
                          key=["valid_time"] if upsert else None)
        log.info("solar_outturn: %d rows", len(df))
    if "neso" in only:
        dem, wnd = _neso_asof_midnights(start, end)
        k = ["asof", "valid_time"] if upsert else None
        store.write_table("neso_demand_forecast", dem, "asof", key=k)
        store.write_table("neso_wind_forecast", wnd, "asof", key=k)
        log.info("neso: %d demand rows, %d wind rows", len(dem), len(wnd))
    if "nwp" in only:
        df = _nwp(start, end)
        store.write_table("nwp_features", df, "valid_time",
                          key=["valid_time", "lead_day"] if upsert else None)
        log.info("nwp_features: %d rows", len(df))
    if "mm" in only:
        # Other weather models for the multi-model board (shorter history, see config).
        mm_start = max(start, date.fromisoformat(str(cfg_mm()["start"])))
        for model in cfg_mm()["extra"]:
            df = _nwp(mm_start, end, model=model).assign(model=model)
            store.write_table("nwp_mm", df, "valid_time",
                              key=["model", "valid_time", "lead_day"])
            log.info("nwp_mm %s: %d rows", model, len(df))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=config.load()["backfill"]["start"])
    ap.add_argument("--end", default=(date.today() - timedelta(days=1)).isoformat())
    ap.add_argument("--only", default=",".join(STEPS))
    a = ap.parse_args()
    run(date.fromisoformat(a.start), date.fromisoformat(a.end), a.only.split(","))


if __name__ == "__main__":
    main()
