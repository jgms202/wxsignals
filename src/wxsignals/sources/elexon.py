"""Elexon Insights Solution (BMRS) client. Free, no key.

Every frame has `valid_time` (period start, UTC) and `available_at` (when the
value was published). Forecast frames are fetched "as of" a time, so they are
point-in-time by construction.

Attribution: Contains BMRS data (c) Elexon Limited copyright and database right.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from .http import get_json

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
Getter = Callable[..., Any]


def _chunks(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    d = start
    while d <= end:
        e = min(end, d + timedelta(days=days - 1))
        yield d, e
        d = e + timedelta(days=1)


def _rows(payload: Any) -> list[dict[str, Any]]:
    rows = payload["data"] if isinstance(payload, dict) else payload
    return list(rows)


def _utc(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, utc=True)


def _z(t: datetime) -> str:
    return pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")


def demand_outturn(
    start: date, end: date, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Initial national demand outturn (INDO) and transmission system demand (ITSDO), MW."""
    out = []
    for a, b in _chunks(start, end, 28):
        p = get(
            f"{BASE}/demand/outturn",
            {"settlementDateFrom": a.isoformat(), "settlementDateTo": b.isoformat(),
             "format": "json"},
            cache_dir=cache_dir,
        )
        out += _rows(p)
    df = pd.DataFrame(out)
    if df.empty:
        return pd.DataFrame(columns=["valid_time", "indo_mw", "itsdo_mw", "available_at"])
    return pd.DataFrame({
        "valid_time": _utc(df["startTime"]),
        "indo_mw": df["initialDemandOutturn"].astype(float),
        "itsdo_mw": df["initialTransmissionSystemDemandOutturn"].astype(float),
        "available_at": _utc(df["publishTime"]),
    }).drop_duplicates("valid_time").sort_values("valid_time", ignore_index=True)


def wind_outturn(
    start: date, end: date, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Transmission-metered wind generation (FUELHH, fuelType WIND), MW."""
    out = []
    for a, b in _chunks(start, end, 7):
        p = get(
            f"{BASE}/datasets/FUELHH",
            {"settlementDateFrom": a.isoformat(), "settlementDateTo": b.isoformat(),
             "fuelType": "WIND", "format": "json"},
            cache_dir=cache_dir,
        )
        out += _rows(p)
    df = pd.DataFrame(out)
    if df.empty:
        return pd.DataFrame(columns=["valid_time", "wind_mw", "available_at"])
    return pd.DataFrame({
        "valid_time": _utc(df["startTime"]),
        "wind_mw": df["generation"].astype(float),
        "available_at": _utc(df["publishTime"]),
    }).drop_duplicates("valid_time").sort_values("valid_time", ignore_index=True)


def neso_demand_forecast_asof(
    asof: datetime, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Latest NESO day-ahead national demand forecast (NDF/TSDF) published at or before `asof`."""
    p = get(f"{BASE}/forecast/demand/day-ahead/history",
            {"publishTime": _z(asof), "format": "json"}, cache_dir=cache_dir)
    df = pd.DataFrame(_rows(p))
    cols = ["valid_time", "neso_demand_mw", "neso_tsd_mw", "available_at", "asof"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame({
        "valid_time": _utc(df["startTime"]),
        "neso_demand_mw": df["nationalDemand"].astype(float),
        "neso_tsd_mw": df["transmissionSystemDemand"].astype(float),
        "available_at": _utc(df["publishTime"]),
    })
    out["asof"] = pd.Timestamp(asof).tz_convert("UTC")
    return out.sort_values("valid_time", ignore_index=True)[cols]


def neso_wind_forecast_asof(
    asof: datetime, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Latest NESO wind generation forecast (WINDFOR, hourly, ~3 days) as of `asof`."""
    p = get(f"{BASE}/forecast/generation/wind/history",
            {"publishTime": _z(asof), "format": "json"}, cache_dir=cache_dir)
    df = pd.DataFrame(_rows(p))
    cols = ["valid_time", "neso_wind_mw", "available_at", "asof"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame({
        "valid_time": _utc(df["startTime"]),
        "neso_wind_mw": df["generation"].astype(float),
        "available_at": _utc(df["publishTime"]),
    })
    out["asof"] = pd.Timestamp(asof).tz_convert("UTC")
    return out.sort_values("valid_time", ignore_index=True)[cols]


def market_index(
    start: date, end: date, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Market Index Data price (APX provider), GBP/MWh. Known at the end of the period."""
    out = []
    for a, b in _chunks(start, end, 7):
        p = get(
            f"{BASE}/balancing/pricing/market-index",
            {"from": f"{a.isoformat()}T00:00Z", "to": f"{b.isoformat()}T23:30Z",
             "dataProviders": "APXMIDP", "format": "json"},
            cache_dir=cache_dir,
        )
        out += _rows(p)
    df = pd.DataFrame(out)
    if df.empty:
        return pd.DataFrame(columns=["valid_time", "mid_price", "mid_volume", "available_at"])
    vt = _utc(df["startTime"])
    return pd.DataFrame({
        "valid_time": vt,
        "mid_price": df["price"].astype(float),
        "mid_volume": df["volume"].astype(float),
        "available_at": vt + pd.Timedelta(minutes=30),
    }).drop_duplicates("valid_time").sort_values("valid_time", ignore_index=True)


def system_prices(
    start: date, end: date, *, cache_dir: Path | None = None, get: Getter = get_json
) -> pd.DataFrame:
    """Imbalance (system) price and net imbalance volume per settlement period."""
    out = []
    for a, _ in _chunks(start, end, 1):
        p = get(f"{BASE}/balancing/settlement/system-prices/{a.isoformat()}",
                {"format": "json"}, cache_dir=cache_dir)
        out += _rows(p)
    df = pd.DataFrame(out)
    cols = ["valid_time", "system_price", "niv_mwh", "available_at"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    vt = _utc(df["startTime"])
    return pd.DataFrame({
        "valid_time": vt,
        "system_price": df["systemSellPrice"].astype(float),
        "niv_mwh": df["netImbalanceVolume"].astype(float),
        # createdDateTime moves with settlement reruns; the first value is out ~30 min after.
        "available_at": vt + pd.Timedelta(minutes=60),
    }).drop_duplicates("valid_time").sort_values("valid_time", ignore_index=True)[cols]
