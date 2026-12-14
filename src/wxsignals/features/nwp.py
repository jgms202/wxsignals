"""Turn point forecasts into weighted GB series, keyed by issue and valid time.

Backtest convention (Open-Meteo previous runs):
- `lead_day` L (1 to 7) means the forecast as it stood 24 x L hours before the valid hour.
- A forecast for delivery day D (UTC) at lead L is issued at 00:00 UTC on day D - (L - 1).
  For a valid hour h of day D the input was available at (D - L) + h, which is at or
  before the issue time. So lead day 1 covers hours 0 to 24 after issue.
- `lead_day` 0 is the latest run for that hour ("best estimate of the weather").
  It is available at the valid time and is used only as training truth for past dates.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

GROUP_VARIABLE = {
    "population": ["temperature_2m", "cloud_cover"],
    "wind_offshore": ["wind_speed_100m"],
    "wind_onshore": ["wind_speed_100m"],
    "solar": ["shortwave_radiation"],
}
FEATURE_NAME = {
    ("population", "temperature_2m"): "t2m_pop",
    ("population", "cloud_cover"): "cloud_pop",
    ("wind_offshore", "wind_speed_100m"): "ws100_off",
    ("wind_onshore", "wind_speed_100m"): "ws100_on",
    ("solar", "shortwave_radiation"): "ghi_solar",
}


def weighted_series(long: pd.DataFrame, points: list[dict[str, Any]], name: str) -> pd.DataFrame:
    """Weighted mean over points per (valid_time, lead_day). Weights are renormalised
    over the points that have data, and a row needs at least half the total weight."""
    w = pd.Series({p["name"]: float(p["weight"]) for p in points}, name="w")
    df = long.dropna(subset=["value"]).join(w, on="point")
    df["wv"] = df["w"] * df["value"]
    g = df.groupby(["valid_time", "lead_day"], as_index=False)[["wv", "w"]].sum()
    g = g[g["w"] >= 0.5 * w.sum()]
    g[name] = g["wv"] / g["w"]
    if name.startswith("ws100"):
        df["wv3"] = df["w"] * df["value"].clip(upper=25.0) ** 3
        g3 = df.groupby(["valid_time", "lead_day"], as_index=False)[["wv3", "w"]].sum()
        g3[name + "_cube"] = (g3["wv3"] / g3["w"]) ** (1 / 3)
        g = g.merge(g3[["valid_time", "lead_day", name + "_cube"]], on=["valid_time", "lead_day"])
    return g.drop(columns=["wv", "w"])


def add_issue_times(df: pd.DataFrame) -> pd.DataFrame:
    """Add issue_time and available_at_nwp from valid_time and lead_day (see module doc)."""
    out = df.copy()
    lead = pd.to_timedelta(out["lead_day"], unit="D")
    out["available_at_nwp"] = out["valid_time"] - lead
    day = out["valid_time"].dt.floor("D")
    issue = day - pd.to_timedelta((out["lead_day"] - 1).clip(lower=0), unit="D")
    # lead_day 0 has no issue time before the event: mark it as issued at the valid time.
    out["issue_time"] = issue.where(out["lead_day"] > 0, out["valid_time"])
    return out
