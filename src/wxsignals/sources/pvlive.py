"""Sheffield Solar PV_Live client: GB solar generation estimate (half-hourly, MW).

`datetime_gmt` is the END of the half hour; we convert to period start.
PV_Live values are estimates and are revised; `updated_gmt` is the last revision,
so it cannot be used as the first-publication time. We assume first availability
one hour after the period ends.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from .http import get_json

BASE = "https://api.pvlive.uk/pvlive/api/v4"


def gb_solar(
    start: date, end: date, *, cache_dir: Path | None = None,
    get: Callable[..., Any] = get_json,
) -> pd.DataFrame:
    frames = []
    d = start
    while d <= end:
        e = min(end, d + timedelta(days=364))
        p = get(
            f"{BASE}/gsp/0",
            {"start": f"{d.isoformat()}T00:30:00Z",
             "end": f"{(e + timedelta(days=1)).isoformat()}T00:00:00Z",
             "extra_fields": "installedcapacity_mwp"},
            cache_dir=cache_dir,
        )
        frames.append(pd.DataFrame(p["data"], columns=p["meta"]))
        d = e + timedelta(days=1)
    df = pd.concat(frames, ignore_index=True)
    end_t = pd.to_datetime(df["datetime_gmt"], utc=True)
    return pd.DataFrame({
        "valid_time": end_t - pd.Timedelta(minutes=30),
        "solar_mw": df["generation_mw"].astype(float),
        "solar_capacity_mwp": df["installedcapacity_mwp"].astype(float),
        "available_at": end_t + pd.Timedelta(hours=1),
    }).drop_duplicates("valid_time").sort_values("valid_time", ignore_index=True)
