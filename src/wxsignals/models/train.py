"""Walk-forward training and forecasting (milestone 2).

    python -m wxsignals.models.train

For each test month M (forecasts ISSUED in M):
  phase A  fit the weather-to-power models on outcomes published before M, using
           best-estimate weather (lead 0); apply them to the archived forecasts
           issued in M  -> `raw`.
  phase B  fit quantile models on the out-of-sample `raw` forecasts of earlier
           months (so the spread reflects real forecast error) -> q10..q90.
Rolling bias correction and quantile mapping are also scored, as separate stages.
Writes the `forecasts` table.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from .. import config, store
from . import dataset, gbm
from .postprocess import QuantileMap, recent_error, rolling_linear_bias
from .solar import SolarEfficiency
from .wind import FleetPowerCurve

log = logging.getLogger("train")
QS = [0.1, 0.25, 0.5, 0.75, 0.9]
QCOLS = [f"q{int(q * 100)}" for q in QS]
CAL = ["hh", "dow", "is_holiday", "is_weekend", "is_xmas_week", "is_bst", "doy_sin", "doy_cos"]
DEMAND_X = ["t2m_pop", "hdd", "cdd", "cloud_pop", "ghi_solar", "ws100_on", "trend", *CAL]
# Final stage: quantiles of the error left after bias correction. Features describe the
# situation (lead, time of day, level, recent errors) but cannot identify a date, and the
# trees are small with large leaves. An earlier version with date-like features and deep
# trees memorised outcomes (each half hour appears once per lead) and was badly overconfident.
FINAL_COMMON = ["lead_day", "hh", "bias", "err1", "err7", "is_weekend", "is_holiday"]
FINAL_X = {
    "demand": [*FINAL_COMMON, "t2m_pop", "is_xmas_week"],
    "wind": [*FINAL_COMMON, "ws100_off", "ws100_on"],
    "solar": [*FINAL_COMMON, "ghi_solar", "cloud_pop"],
    "net": [*FINAL_COMMON, "t2m_pop", "ws100_off", "ws100_on"],
}
FINAL_PARAMS = dict(max_iter=120, learning_rate=0.06, max_leaf_nodes=12, min_samples_leaf=400,
                    l2_regularization=1.0, early_stopping=False)
MIN_TRAIN_DAYS_A = 110
MIN_OOS_DAYS_B = 110
MAX_ROWS_B = 150_000


def _an(cols: list[str]) -> list[str]:
    """Column names of the best-estimate (lead 0) version of weather features."""
    wx = set(dataset.WEATHER) | {"hdd", "cdd"}
    return [f"{c}_an" if c in wx else c for c in cols]


def phase_a(df: pd.DataFrame, months: list[pd.Timestamp]) -> pd.DataFrame:
    """Raw forecasts, climatology and quantile-mapped raw for every test month."""
    df = df.copy()
    for c in ("raw_demand", "raw_wind", "raw_solar", "clim_demand", "clim_wind", "clim_solar",
              "clim_net"):
        df[c] = np.nan
    # One row per valid_time; *_an columns are lead-0 weather. With several weather models
    # in `df` the outcome and truth columns repeat, so keep the first (the main model).
    truth = df[df["lead_day"] == 1].drop_duplicates("valid_time")
    key = dataset.clim_key(df)
    for m in months:
        nxt = m + pd.offsets.MonthBegin(1)
        te = (df["issue_time"] >= m) & (df["issue_time"] < nxt)
        if not te.any():
            continue
        tr = truth[truth["valid_time"] < m]
        if tr["valid_time"].dt.floor("D").nunique() < MIN_TRAIN_DAYS_A:
            continue
        # Demand: gradient boosting on weather + calendar (no lags: this is the "raw" stage).
        d = tr[(tr["avail_demand"] <= m) & tr["y_demand"].notna()].dropna(subset=_an(["t2m_pop"]))
        df.loc[te, "raw_demand"] = gbm.fit_predict(
            gbm.make(), d[_an(DEMAND_X)], d["y_demand"], df.loc[te, DEMAND_X])
        # Wind: fleet power curve on the last 365 days.
        w = tr[(tr["avail_wind"] <= m) & tr["y_wind"].notna()
               & (tr["valid_time"] >= m - pd.Timedelta(days=365))].dropna(
            subset=["ws100_off_an", "ws100_on_an"])
        pc = FleetPowerCurve().fit(w["ws100_off_an"], w["ws100_on_an"], w["y_wind"])
        ok = te & df["ws100_off"].notna() & df["ws100_on"].notna()
        df.loc[ok, "raw_wind"] = pc.predict(df.loc[ok, "ws100_off"], df.loc[ok, "ws100_on"])
        # Solar: efficiency table on the last 365 days; capacity as known at issue time.
        s = tr[(tr["avail_solar"] <= m) & tr["y_solar"].notna()
               & (tr["valid_time"] >= m - pd.Timedelta(days=365))]
        se = SolarEfficiency().fit(s["ghi_solar_an"], s["solar_capacity_mwp"], s["month"],
                                   s["hh"], s["y_solar"])
        df.loc[te, "raw_solar"] = se.predict(
            df.loc[te, "ghi_solar"], df.loc[te, "solar_cap_lag"], df.loc[te, "month"],
            df.loc[te, "hh"])
        # Climatology: mean by (month, half hour, weekend) over all earlier data.
        for tgt in ("demand", "wind", "solar", "net"):
            c = tr[tr[f"avail_{tgt}"] <= m]
            means = c.groupby(dataset.clim_key(c))[f"y_{tgt}"].mean()
            fallback = c.groupby("hh")[f"y_{tgt}"].mean()
            v = key[te].map(means)
            df.loc[te, f"clim_{tgt}"] = v.fillna(df.loc[te, "hh"].map(fallback))
        log.info("phase A %s: %d rows", m.strftime("%Y-%m"), int(te.sum()))
    df["raw_net"] = df["raw_demand"] - df["raw_wind"]
    return df


def phase_b(df: pd.DataFrame, months: list[pd.Timestamp]) -> pd.DataFrame:
    """Long frame of forecasts per target with all post-processing stages.

    `df` must hold phase A output for all earlier months (the training input);
    quantile models are fitted only for the months listed."""
    out = []
    rng = np.random.default_rng(0)
    for tgt in ("demand", "wind", "solar", "net"):
        f = df.copy()
        f["raw"] = f[f"raw_{tgt}"]
        f["y"] = f[f"y_{tgt}"]
        f["bias"] = rolling_linear_bias(f, "raw", "y")
        f["err1"] = recent_error(f, "bias", "y", 1)
        f["err7"] = recent_error(f, "bias", "y", 7)
        f["resid"] = f["y"] - f["bias"]
        f["qm"] = np.nan
        for c in QCOLS:
            f[c] = np.nan
        have_raw = f["raw"].notna()
        for m in months:
            nxt = m + pd.offsets.MonthBegin(1)
            te = have_raw & (f["issue_time"] >= m) & (f["issue_time"] < nxt)
            tr = have_raw & (f[f"avail_{tgt}"] <= m) & f["y"].notna() & (f["valid_time"] < m)
            if not te.any() or f.loc[tr, "valid_time"].dt.floor("D").nunique() < MIN_OOS_DAYS_B:
                continue
            f.loc[te, "qm"] = QuantileMap().fit(f.loc[tr, "raw"], f.loc[tr, "y"]).transform(
                f.loc[te, "raw"])
            idx = f.index[tr]
            if len(idx) > MAX_ROWS_B:
                idx = rng.choice(idx, MAX_ROWS_B, replace=False)
            xtr, ytr, xte = f.loc[idx, FINAL_X[tgt]], f.loc[idx, "resid"], f.loc[te, FINAL_X[tgt]]
            res = np.column_stack([gbm.fit_predict(gbm.make(q, **FINAL_PARAMS), xtr, ytr, xte)
                                   for q in QS])
            pred = f.loc[te, "bias"].to_numpy()[:, None] + np.sort(res, axis=1)
            if tgt in ("wind", "solar"):
                pred = np.clip(pred, 0, None)
            f.loc[te, QCOLS] = pred
            log.info("phase B %s %s: train %d, test %d", tgt, m.strftime("%Y-%m"), len(idx),
                     int(te.sum()))
        neso = {"demand": "neso_demand_mw", "wind": "neso_wind_mw", "net": "neso_net_mw"}.get(tgt)
        keep = ["issue_time", "valid_time", "lead_day", "hh", "src", "y", "raw", "bias", "qm"]
        o = f.loc[f["q50"].notna(), [*keep, *QCOLS]].copy()
        o["target"] = tgt
        o["persistence"] = f.loc[o.index, f"{tgt}_lag"]
        o["climatology"] = f.loc[o.index, f"clim_{tgt}"]
        o["neso"] = f.loc[o.index, neso] if neso else np.nan
        o["ws100_off"] = f.loc[o.index, "ws100_off"]
        out.append(o)
    res = pd.concat(out, ignore_index=True)
    res["model_version"] = config.load()["model_version"]
    return res


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = config.load()
    df = dataset.build(cfg["lead_days"])
    log.info("dataset: %d rows, %s to %s", len(df), df["valid_time"].min(), df["valid_time"].max())
    months = list(pd.date_range(df["issue_time"].min().floor("D").replace(day=1),
                                df["issue_time"].max(), freq="MS"))
    a = phase_a(df, months)
    fc = phase_b(a, months)
    store.write_table("forecasts", fc, "valid_time")
    log.info("forecasts: %d rows, %s to %s", len(fc), fc["valid_time"].min(),
             fc["valid_time"].max())


if __name__ == "__main__":
    main()
