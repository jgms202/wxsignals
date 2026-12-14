"""Multi-model board: the same power models driven by several weather models.

    python -m wxsignals.multimodel [--no-live] [--no-refresh]

For each weather model (IFS, AIFS, GFS, ICON; see `multi_model` in config.yaml):
- weather -> demand, wind, solar, net demand with the phase A models. These are
  trained once per month on best-estimate (IFS lead 0) weather and published
  outcomes, so every weather model goes through exactly the same conversion;
- a rolling linear bias correction per weather model, lead day and half hour.

Tables written:
- `mm_forecasts`: archived forecasts with outcomes (the verification set);
- `mm_live`: one snapshot per run of this module of the latest forecast from each
  model (the board, and the base of the run-to-run change).

Point in time: archive rows follow the lead-day rule in `features/nwp.py`. Live rows
use the latest run Open-Meteo holds when this runs, stamped with the time of the call.
A "blend" row is the plain mean of the bias-corrected models. It is not fitted.

Source: Open-Meteo Previous Runs API. Non-commercial use only.
"""
from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from . import backfill, config, store
from .live import nwp_live
from .models import dataset, train
from .models.postprocess import rolling_linear_bias
from .sources import elexon

log = logging.getLogger("multimodel")
TARGETS = ("demand", "wind", "solar", "net")
MAIN = "ecmwf_ifs025"
BLEND = "blend"
KEEP_DAYS = 100
KEEP = ["model", "issue_time", "valid_time", "lead_day", "hh", "src", "target", "y", "raw",
        "bias", "t2m_pop"]


def models(cfg: dict[str, Any]) -> list[str]:
    return [MAIN, *cfg["multi_model"]["extra"]]


def _archive_frames(cfg: dict[str, Any], o: pd.DataFrame) -> list[pd.DataFrame]:
    """Backtest rows per weather model. The main model keeps all its history because
    the power models are trained on its rows; the others start at `multi_model.start`."""
    leads = list(cfg["lead_days"])
    start = pd.Timestamp(str(cfg["multi_model"]["start"]), tz="UTC")
    nd, nw = dataset.neso_tables()
    hh_main = dataset._half_hourly(store.read_table("nwp_features"))
    truth = dataset.truth_weather(hh_main)
    mm = store.read_table("nwp_mm")
    out = [dataset.frame_from(hh_main, truth, leads, o, nd, nw).assign(model=MAIN)]
    for m in cfg["multi_model"]["extra"]:
        g = mm[mm["model"] == m].drop(columns=["model", "issue_time", "available_at_nwp"])
        # A model with a shorter range has empty long leads: drop those rows.
        g = g.dropna(subset=["t2m_pop", "ws100_off", "ws100_on"])
        hh = dataset._half_hourly(g)
        hh = hh[hh["valid_time"] >= start].dropna(subset=["t2m_pop", "ws100_off", "ws100_on"])
        out.append(dataset.frame_from(hh, truth, leads, o, nd, nw).assign(model=m))
    return out


def _live_frames(cfg: dict[str, Any], o: pd.DataFrame, issue_time: pd.Timestamp
                 ) -> list[pd.DataFrame]:
    """Latest forecast of every model, as rows shaped like the archive rows."""
    asof = issue_time.to_pydatetime()
    nd = elexon.neso_demand_forecast_asof(asof).rename(columns={"asof": "issue_time"})
    nw = elexon.neso_wind_forecast_asof(asof).rename(columns={"asof": "issue_time"})
    d0 = issue_time.date()
    out = []
    for m in models(cfg):
        wx = backfill._nwp(d0, d0 + timedelta(days=int(cfg["live_lead_days"])), model=m,
                           lead_days=(0,), pause_s=3.0)
        wx = wx.drop(columns=["issue_time", "available_at_nwp"]).dropna(
            subset=["t2m_pop", "ws100_off", "ws100_on"])
        if wx.empty:
            log.warning("no live weather for %s", m)
            continue
        bad = nwp_live.sanity(wx)
        if bad:
            log.warning("live weather for %s fails checks (%s): left out", m, "; ".join(bad))
            continue
        hh = dataset._half_hourly(wx).drop(columns="lead_day")
        rows = nwp_live.live_rows(hh, issue_time)
        live = dataset.enrich(rows, o, nd, nw, truth=None)
        live["src"] = "live"
        out.append(live.assign(model=m))
    return out


def _bias(f: pd.DataFrame, max_lead: int) -> pd.Series:
    """Rolling bias per (lead, half hour). Live rows beyond the archived leads borrow
    the correction of the longest archived lead."""
    g = f.assign(lead_day=f["lead_day"].clip(upper=max_lead))
    return rolling_linear_bias(g, "raw", "y")


def forecasts(cfg: dict[str, Any], issue_time: pd.Timestamp | None) -> pd.DataFrame:
    """Long frame (model, target) with raw and bias-corrected forecasts.
    With `issue_time`, live rows (src = "live") are added."""
    o = dataset.outturn()
    frames = _archive_frames(cfg, o)
    if issue_time is not None:
        cut = issue_time.floor("D")
        frames = [f[f["valid_time"] < cut] for f in frames] + _live_frames(cfg, o, issue_time)
    df = pd.concat(frames, ignore_index=True)
    start = pd.Timestamp(str(cfg["multi_model"]["start"]), tz="UTC")
    end = issue_time if issue_time is not None else df["issue_time"].max()
    months = list(pd.date_range(start.replace(day=1), end, freq="MS"))
    a = train.phase_a(df, months)
    out = []
    for m, fm in a[a["raw_demand"].notna() & a["raw_wind"].notna()].groupby("model"):
        max_lead = int(fm.loc[fm["src"] == "archive", "lead_day"].max())
        for tgt in TARGETS:
            f = fm.copy()
            f["raw"], f["y"], f["target"] = f[f"raw_{tgt}"], f[f"y_{tgt}"], tgt
            f = f[f["raw"].notna()]
            f["bias"] = _bias(f, max_lead)
            if tgt in ("wind", "solar"):
                f["bias"] = f["bias"].clip(lower=0)
            out.append(f[KEEP])
        log.info("%s: %d rows", m, len(fm))
    res = pd.concat(out, ignore_index=True)
    return pd.concat([res, blend(res, len(models(cfg)))], ignore_index=True)


def blend(res: pd.DataFrame, n_models: int) -> pd.DataFrame:
    """Plain mean of the models, where at least all but one are present."""
    key = ["issue_time", "valid_time", "lead_day", "hh", "src", "target"]
    g = res.groupby(key, as_index=False).agg(
        y=("y", "first"), raw=("raw", "mean"), bias=("bias", "mean"),
        t2m_pop=("t2m_pop", "mean"), n=("bias", "count"))
    g = g[g["n"] >= max(2, n_models - 1)].drop(columns="n")
    g["model"] = BLEND
    return g[KEEP]


def league(fc: pd.DataFrame, now: pd.Timestamp, windows: tuple[int, ...] = (30, 90)
           ) -> pd.DataFrame:
    """Mean absolute error by window, target, lead day and model, raw and corrected.

    Only half hours that every model forecast at that lead are scored, so the
    models are compared on the same cases."""
    a = fc[(fc["src"] == "archive") & fc["y"].notna()]
    rows = []
    for w in windows:
        g = a[a["valid_time"] >= now - pd.Timedelta(days=w)]
        n_models = g.groupby(["target", "lead_day"])["model"].transform("nunique")
        n_here = g.groupby(["target", "lead_day", "valid_time"])["model"].transform("nunique")
        g = g[n_here == n_models]
        for (tgt, lead, m), x in g.groupby(["target", "lead_day", "model"]):
            rows.append({
                "window_days": w, "target": tgt, "lead_day": int(lead), "model": m,
                "n": int(len(x)),
                "mae_raw": float(np.mean(np.abs(x["y"] - x["raw"]))),
                "mae_bias": float(np.mean(np.abs(x["y"] - x["bias"]))),
                "bias_mean": float(np.mean(x["raw"] - x["y"])),
            })
    return pd.DataFrame(rows)


def run(live: bool = True, refresh: bool = True) -> pd.DataFrame:
    cfg = config.load()
    if refresh:
        today = date.today()
        backfill.run(today - timedelta(days=12), today - timedelta(days=1), ["mm"], upsert=True)
    issue_time = pd.Timestamp.now(tz="UTC").floor("min") if live else None
    fc = forecasts(cfg, issue_time)
    arch = fc[fc["src"] == "archive"].drop(columns=["src", "t2m_pop"])
    # Only the league table reads this table: keep what its longest window needs.
    arch = arch[arch["valid_time"] >= arch["valid_time"].max() - pd.Timedelta(days=KEEP_DAYS)]
    store.write_table("mm_forecasts", arch, "valid_time")
    if issue_time is not None:
        lv = fc[fc["src"] == "live"].drop(columns=["src", "y"])
        if lv["model"].nunique() < 3:  # blend + at least two models
            raise RuntimeError(f"live board has too few models: {sorted(lv['model'].unique())}")
        store.write_table("mm_live", lv, "valid_time",
                          key=["model", "issue_time", "valid_time", "target"])
        log.info("mm_live: %d rows from %s", len(lv), sorted(lv["model"].unique()))
    log.info("mm_forecasts: %d rows", len(arch))
    return fc


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-live", action="store_true")
    ap.add_argument("--no-refresh", action="store_true")
    a = ap.parse_args()
    fc = run(live=not a.no_live, refresh=not a.no_refresh)
    lg = league(fc, pd.Timestamp.now(tz="UTC"))
    with pd.option_context("display.width", 200):
        print(lg[(lg["window_days"] == 90) & lg["lead_day"].isin([1, 3, 5])].pivot_table(
            index=["target", "lead_day"], columns="model", values="mae_bias").round(0))


if __name__ == "__main__":
    main()
