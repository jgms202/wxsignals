"""Turn one ECMWF open-data run into the same weighted half-hourly features the
backtest uses (see features/nwp.py), so the models see the same quantities live."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..features import nwp
from ..features.solar_geometry import downscale_step_mean
from ..sources import ecmwf

VAR_OF = {"temperature_2m": "t2m_pop", "cloud_cover": "cloud_pop"}


def all_points(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Every configured point once, named `<group>/<name>`."""
    return [{**p, "name": f"{g}/{p['name']}"} for g, pts in cfg["points"].items() for p in pts]


def _interp(s: pd.Series, idx: pd.DatetimeIndex) -> pd.Series:
    u = s.reindex(s.index.union(idx))
    return u.interpolate(method="time", limit_area="inside").reindex(idx)


def features_from_samples(samples: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Half-hourly weighted features per (member, valid_time)."""
    f = ecmwf.to_features(samples)
    out = []
    for member, fm in f.groupby("member"):
        t0, t1 = fm["valid_time"].min(), fm["valid_time"].max()
        idx = pd.date_range(t0, t1, freq="30min")
        cols: dict[str, pd.Series] = {}
        for group, variables in nwp.GROUP_VARIABLE.items():
            pts = cfg["points"][group]
            for var in variables:
                name = nwp.FEATURE_NAME[(group, var)]
                num = pd.Series(0.0, index=idx)
                num3 = pd.Series(0.0, index=idx)
                wsum = 0.0
                for p in pts:
                    g = fm[fm["point"] == f"{group}/{p['name']}"].set_index("valid_time")[var]
                    g = g.dropna().sort_index()
                    if len(g) < 3:
                        continue
                    if var == "shortwave_radiation":
                        s = downscale_step_mean(pd.DatetimeIndex(g.index), g.to_numpy(),
                                                p["lat"], p["lon"]).reindex(idx)
                    else:
                        s = _interp(g, idx)
                    w = float(p["weight"])
                    num = num + w * s
                    if var == "wind_speed_100m":
                        num3 = num3 + w * s.clip(upper=25.0) ** 3
                    wsum += w
                if wsum == 0:
                    raise ValueError(f"no data for {group}/{var}")
                cols[name] = num / wsum
                if var == "wind_speed_100m":
                    cols[name + "_cube"] = (num3 / wsum) ** (1 / 3)
        d = pd.DataFrame(cols)
        d.index.name = "valid_time"
        d = d.reset_index()
        d["member"] = member
        out.append(d)
    res = pd.concat(out, ignore_index=True)
    # Radiation is NaN before the first step end; night values are 0 by construction.
    return res


def live_rows(feat: pd.DataFrame, issue_time: pd.Timestamp) -> pd.DataFrame:
    """Keep future half hours and add lead_day, issue_time and availability.

    lead_day = (delivery day - issue day) + 1, so that the lagged outturn used by the
    models (same half hour `lead_day` days earlier) is always already published.
    """
    d = feat[feat["valid_time"] >= issue_time.ceil("30min")].copy()
    d["lead_day"] = (d["valid_time"].dt.floor("D") - issue_time.floor("D")).dt.days + 1
    d["issue_time"] = issue_time
    d["available_at_nwp"] = issue_time  # the run was downloaded before the forecast was issued
    return d.dropna(subset=["t2m_pop", "ws100_off", "ws100_on"]).reset_index(drop=True)


def sanity(feat: pd.DataFrame) -> list[str]:
    bad = []
    lim = {"t2m_pop": (-25, 42), "ws100_off": (0, 45), "ws100_on": (0, 40),
           "ghi_solar": (0, 1100), "cloud_pop": (0, 100.5)}
    for c, (lo, hi) in lim.items():
        v = feat[c].dropna()
        if len(v) == 0 or v.min() < lo or v.max() > hi:
            bad.append(f"{c} outside [{lo}, {hi}] or empty")
    if np.isnan(feat[["t2m_pop", "ws100_off", "ws100_on"]].to_numpy()).mean() > 0.05:
        bad.append("more than 5% of weather values missing")
    return bad
