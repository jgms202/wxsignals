"""Clear-sky radiation, used to rebuild the diurnal cycle from 3- or 6-hourly means.

ECMWF open data gives solar radiation accumulated over each step (3 h or 6 h).
A straight line between step means flattens the midday peak. Instead we keep the
clear-sky index (step-mean GHI / step-mean clear-sky GHI) and multiply it by the
clear-sky curve at half-hourly resolution. Haurwitz model: needs only the zenith angle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def cos_zenith(t: pd.DatetimeIndex, lat: float, lon: float) -> np.ndarray:
    doy = t.day_of_year.to_numpy()
    hour = (t.hour + t.minute / 60.0).to_numpy()
    g = 2 * np.pi * (doy - 1) / 365.0
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g))
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                    - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))  # minutes
    ha = np.deg2rad(15.0 * (hour + lon / 15.0 + eot / 60.0 - 12.0))
    la = np.deg2rad(lat)
    return np.sin(la) * np.sin(decl) + np.cos(la) * np.cos(decl) * np.cos(ha)


def clearsky_ghi(t: pd.DatetimeIndex, lat: float, lon: float) -> np.ndarray:
    """Haurwitz clear-sky global horizontal irradiance, W/m2."""
    mu = np.clip(cos_zenith(t, lat, lon), 0.0, None)
    with np.errstate(divide="ignore", over="ignore"):
        ghi = 1098.0 * mu * np.exp(-0.057 / np.where(mu > 0, mu, np.nan))
    return np.nan_to_num(ghi)


def downscale_step_mean(step_end: pd.DatetimeIndex, mean_ghi: np.ndarray, lat: float,
                        lon: float, freq: str = "30min") -> pd.Series:
    """Half-hourly GHI (period-start stamps) from step-mean GHI stamped at step end."""
    start = step_end[0] - (step_end[1] - step_end[0])
    fine = pd.date_range(start, step_end[-1], freq=freq, inclusive="left")
    mid = fine + pd.Timedelta(freq) / 2
    cs = pd.Series(clearsky_ghi(mid, lat, lon), index=fine)
    # Which step each fine period falls in (step k covers (end[k-1], end[k]]).
    k = np.searchsorted(step_end.asi8, fine.asi8, side="right")
    cs_mean = cs.groupby(k).transform("mean")
    kt = pd.Series(mean_ghi, index=range(len(step_end))).reindex(k).to_numpy() / cs_mean.where(
        cs_mean > 5.0).to_numpy()
    out = np.clip(np.nan_to_num(kt, nan=0.0), 0.0, 1.3) * cs.to_numpy()
    out = np.where(np.isfinite(pd.Series(mean_ghi).reindex(k).to_numpy()), out, np.nan)
    return pd.Series(out, index=fine)
