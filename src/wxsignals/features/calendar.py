"""Calendar features in UK local time (demand follows the clock, not UTC)."""
from __future__ import annotations

import holidays
import numpy as np
import pandas as pd


def calendar_features(valid_time: pd.Series) -> pd.DataFrame:
    local = valid_time.dt.tz_convert("Europe/London")
    years = range(int(local.dt.year.min()) - 1, int(local.dt.year.max()) + 2)
    hol = holidays.country_holidays("GB", subdiv="ENG", years=years)
    d = local.dt.date
    is_hol = d.map(lambda x: x in hol)
    hour = local.dt.hour + local.dt.minute / 60.0
    doy = local.dt.day_of_year
    xmas = ((local.dt.month == 12) & (local.dt.day >= 24)) | (
        (local.dt.month == 1) & (local.dt.day <= 2))
    return pd.DataFrame({
        "hour_local": hour,
        "dow": local.dt.dayofweek,
        "is_holiday": is_hol.astype(int),
        "is_weekend": (local.dt.dayofweek >= 5).astype(int),
        "is_xmas_week": xmas.astype(int),
        "is_bst": (local.dt.tz_localize(None) - valid_time.dt.tz_localize(None)
                   > pd.Timedelta(0)).astype(int),
        "doy_sin": np.sin(2 * np.pi * doy / 365.25),
        "doy_cos": np.cos(2 * np.pi * doy / 365.25),
    }, index=valid_time.index)


def degree_days(t2m_c: pd.Series, base_heat: float = 15.5, base_cool: float = 22.0
                ) -> pd.DataFrame:
    """Heating and cooling degree values per period (deg C above/below base)."""
    return pd.DataFrame({
        "hdd": (base_heat - t2m_c).clip(lower=0),
        "cdd": (t2m_c - base_cool).clip(lower=0),
    })
