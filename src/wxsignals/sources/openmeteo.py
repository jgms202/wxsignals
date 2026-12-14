"""Open-Meteo Previous Runs API: archived ECMWF IFS forecasts by lead day.

`<var>_previous_dayN` at valid hour T is the value from the forecast available
N days (24 x N hours) before T; N = 0 is the latest run. Lead days 1 to 7 only.
Archive start: 2024-02-04 (temperature), 2024-03-07 (100 m wind, radiation).

Licence: data CC-BY-4.0; the free API is for NON-COMMERCIAL use only.
Replace before any paid launch (see PLAN.md).

Point-in-time rule: we treat a `previous_dayN` value at valid hour T as available
at T - 24 h x N + 8 h (run time plus dissemination and Open-Meteo ingest), which
is later than the true time. `features.nwp` applies the rule.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from .http import get_json

BASE = "https://previous-runs-api.open-meteo.com/v1/forecast"
MAX_LEAD_DAY = 7


def previous_runs(
    points: Sequence[dict[str, Any]],
    variable: str,
    start: date,
    end: date,
    *,
    model: str = "ecmwf_ifs025",
    lead_days: Sequence[int] = tuple(range(0, MAX_LEAD_DAY + 1)),
    chunk_days: int = 92,
    pause_s: float = 0.0,
    cache_dir: Path | None = None,
    get: Callable[..., Any] = get_json,
) -> pd.DataFrame:
    """Long frame: point, valid_time (hourly, UTC), lead_day, value. Wind in m/s."""
    if max(lead_days) > MAX_LEAD_DAY:
        raise ValueError(f"Open-Meteo previous runs has lead days 0 to {MAX_LEAD_DAY} only")
    cols = [variable if n == 0 else f"{variable}_previous_day{n}" for n in lead_days]
    frames = []
    d = start
    while d <= end:
        e = min(end, d + timedelta(days=chunk_days - 1))
        payload = get(
            BASE,
            {"latitude": ",".join(str(p["lat"]) for p in points),
             "longitude": ",".join(str(p["lon"]) for p in points),
             "start_date": d.isoformat(), "end_date": e.isoformat(),
             "hourly": ",".join(cols), "models": model,
             "wind_speed_unit": "ms", "timezone": "GMT"},
            cache_dir=cache_dir,
        )
        if isinstance(payload, dict):
            payload = [payload]
        if len(payload) != len(points):
            raise ValueError("Open-Meteo returned a different number of points than asked")
        for pt, loc in zip(points, payload, strict=True):
            h = loc["hourly"]
            t = pd.to_datetime(h["time"], utc=True)
            for n, c in zip(lead_days, cols, strict=True):
                frames.append(pd.DataFrame(
                    {"point": pt["name"], "valid_time": t, "lead_day": n, "value": h[c]}))
        d = e + timedelta(days=1)
        if pause_s:
            time.sleep(pause_s)
    out = pd.concat(frames, ignore_index=True)
    out["value"] = out["value"].astype(float)
    return out
