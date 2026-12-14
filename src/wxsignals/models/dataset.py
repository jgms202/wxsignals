"""Build the half-hourly modelling frame: one row per (issue_time, valid_time, lead_day).

Every joined input goes through `pit.join_available`, so a value that was not
published at issue time is blank, and the frame is checked before it is returned.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import pit, store
from ..features.calendar import calendar_features, degree_days

WEATHER = ["t2m_pop", "cloud_pop", "ws100_off", "ws100_on", "ws100_off_cube",
           "ws100_on_cube", "ghi_solar"]
TARGETS = {"demand": "indo_mw", "wind": "wind_mw", "solar": "solar_mw", "net": "net_mw"}


def _half_hourly(nwp: pd.DataFrame) -> pd.DataFrame:
    """Hourly NWP to half-hourly, per lead day.

    Instantaneous fields are interpolated in time. Radiation is a mean over the
    previous hour, so the value stamped H+1 is used for the periods H:00 and H:30.
    Interpolating to H:30 uses the value at H+1. For the last half hour of a
    delivery day that is hour 0 of the next day at the same lead day, which was
    available exactly at this row's issue time (see features/nwp.py), so it is allowed.
    """
    out = []
    for lead, g in nwp.groupby("lead_day"):
        g = g.set_index("valid_time").sort_index()
        idx = pd.date_range(g.index.min(), g.index.max(), freq="30min")
        inst = g[[c for c in WEATHER if c != "ghi_solar"]].reindex(idx).interpolate(
            limit=1, limit_area="inside")
        ghi = g["ghi_solar"].shift(-1, freq="h").reindex(idx).ffill(limit=1)
        h = inst.assign(ghi_solar=ghi, lead_day=lead)
        h.index.name = "valid_time"
        out.append(h.reset_index())
    return pd.concat(out, ignore_index=True)


def outturn() -> pd.DataFrame:
    """Half-hourly outturn with one availability time per target."""
    d = store.read_table("demand_outturn")[["valid_time", "indo_mw", "available_at"]]
    w = store.read_table("wind_outturn")
    s = store.read_table("solar_outturn")[["valid_time", "solar_mw", "solar_capacity_mwp",
                                           "available_at"]]
    o = d.rename(columns={"available_at": "avail_demand"}).merge(
        w.rename(columns={"available_at": "avail_wind"}), on="valid_time", how="outer").merge(
        s.rename(columns={"available_at": "avail_solar"}), on="valid_time", how="outer")
    o["net_mw"] = o["indo_mw"] - o["wind_mw"]
    o["avail_net"] = o[["avail_demand", "avail_wind"]].max(axis=1)
    return o.sort_values("valid_time", ignore_index=True)


def _lagged(o: pd.DataFrame, col: str, avail: str, shift: pd.Timedelta, name: str
            ) -> pd.DataFrame:
    return pd.DataFrame({
        "valid_time": o["valid_time"] + shift, name: o[col],
        "available_at": o[avail],
    }).dropna(subset=[name])


def enrich(df: pd.DataFrame, o: pd.DataFrame, nd: pd.DataFrame, nw: pd.DataFrame,
           truth: pd.DataFrame | None) -> pd.DataFrame:
    """Add lagged outturn, NESO forecasts, outcomes and calendar features to rows that
    already have valid_time, lead_day, issue_time, available_at_nwp and the weather columns.

    Used for both the backtest frame and live rows, so both go through the same joins.
    `nd` / `nw` are NESO demand and wind forecasts with an `issue_time` column (the time
    they were fetched "as of").
    """
    # Lagged outturn, per lead: the same half hour L days earlier and 7 days earlier.
    parts = []
    for lead, g in df.groupby("lead_day"):
        g = g.copy()
        shift = pd.Timedelta(days=int(lead))
        for tgt, col in (("demand", "indo_mw"), ("wind", "wind_mw"), ("solar", "solar_mw"),
                         ("net", "net_mw")):
            lag = _lagged(o, col, f"avail_{tgt}", shift, f"{tgt}_lag")
            g = pit.join_available(g, lag, "valid_time", f"{tgt}_lag")
        cap = _lagged(o, "solar_capacity_mwp", "avail_solar", shift, "solar_cap_lag")
        g = pit.join_available(g, cap, "valid_time", "solar_cap_lag")
        lag7 = _lagged(o, "indo_mw", "avail_demand",
                       pd.Timedelta(days=7 * int(np.ceil(int(lead) / 7))), "demand_lag7")
        g = pit.join_available(g, lag7, "valid_time", "demand_lag7")
        parts.append(g)
    df = pd.concat(parts, ignore_index=True)

    # NESO forecasts as they stood at the issue time.
    df = pit.join_available(df, nd[["issue_time", "valid_time", "neso_demand_mw",
                                    "available_at"]], ["issue_time", "valid_time"], "neso_d")
    nw = nw[["issue_time", "valid_time", "neso_wind_mw", "available_at"]]
    nw30 = nw.assign(valid_time=nw["valid_time"] + pd.Timedelta(minutes=30))  # hourly -> both hh
    df = pit.join_available(df, pd.concat([nw, nw30]).drop_duplicates(
        ["issue_time", "valid_time"]), ["issue_time", "valid_time"], "neso_w")
    df["neso_net_mw"] = df["neso_demand_mw"] - df["neso_wind_mw"]

    pit.assert_point_in_time(df)

    # Outcomes and truth weather: NOT inputs. Columns are prefixed y_/an so they are easy to
    # keep out of feature lists; training code filters rows by `avail_*` <= training cut-off.
    y = o.rename(columns={v: f"y_{k}" for k, v in TARGETS.items()})
    df = df.merge(y, on="valid_time", how="left")
    if truth is not None:
        df = df.merge(truth, on="valid_time", how="left")
    else:
        for c in WEATHER:
            df[f"{c}_an"] = np.nan

    cal = calendar_features(df["valid_time"])
    dd = degree_days(df["t2m_pop"])
    dd_an = degree_days(df["t2m_pop_an"]).add_suffix("_an")
    df = pd.concat([df, cal, dd, dd_an], axis=1)
    df["hh"] = (df["valid_time"].dt.hour * 2 + df["valid_time"].dt.minute // 30).astype(int)
    df["month"] = df["valid_time"].dt.month
    df["trend"] = (df["valid_time"] - pd.Timestamp("2024-01-01", tz="UTC")).dt.days / 365.25
    return df.sort_values(["issue_time", "valid_time"], ignore_index=True)


def neso_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    nd = store.read_table("neso_demand_forecast").rename(columns={"asof": "issue_time"})
    nw = store.read_table("neso_wind_forecast").rename(columns={"asof": "issue_time"})
    return nd, nw


def truth_weather(hh: pd.DataFrame) -> pd.DataFrame:
    """Best-estimate weather (lead 0) by valid_time, columns suffixed `_an`."""
    return hh[hh["lead_day"] == 0].drop(columns="lead_day").rename(
        columns={c: f"{c}_an" for c in WEATHER})


def frame_from(hh: pd.DataFrame, truth: pd.DataFrame, leads: list[int], o: pd.DataFrame,
               nd: pd.DataFrame, nw: pd.DataFrame) -> pd.DataFrame:
    """Backtest rows from half-hourly archived forecasts `hh` (any weather model).
    `truth` is the best-estimate weather used only as training truth."""
    df = hh[hh["lead_day"].isin(leads)].copy()
    day = df["valid_time"].dt.floor("D")
    df["issue_time"] = day - pd.to_timedelta(df["lead_day"] - 1, unit="D")
    # A half-hour value at H:30 also uses hour H+1, available 30 min after (H:30 - 24 L h).
    # For 23:30 that is exactly the issue time.
    df["available_at_nwp"] = df["valid_time"] - pd.to_timedelta(df["lead_day"], unit="D") \
        + pd.to_timedelta((df["valid_time"].dt.minute == 30).astype(int) * 30, unit="min")
    out = enrich(df, o, nd, nw, truth)
    out["src"] = "archive"
    return out


def build(leads: list[int]) -> pd.DataFrame:
    """The backtest frame from the Open-Meteo archive (main model, ECMWF IFS)."""
    hh = _half_hourly(store.read_table("nwp_features"))
    nd, nw = neso_tables()
    return frame_from(hh, truth_weather(hh), leads, outturn(), nd, nw)


def clim_key(df: pd.DataFrame) -> pd.Series:
    return df["month"] * 1000 + df["hh"] * 10 + df["is_weekend"]


def finite(a: pd.Series) -> np.ndarray:
    return np.isfinite(a.to_numpy(dtype=float))
