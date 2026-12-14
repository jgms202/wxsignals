"""Live forecast job: one ECMWF run -> forecasts -> signals -> append-only log.

    python -m wxsignals.live.run_forecast [--model ifs|aifs-single] [--log-dir PATH]
                                          [--no-refresh] [--dry-run]

Steps
 1. refresh the store with the last days of outturn, prices and archived forecasts
 2. download the latest run at our points (ECMWF open data)
 3. build live rows through the same joins as the backtest (`dataset.enrich`)
 4. refit this month's models on data published before the month started (walk-forward
    rule) and predict the live rows
 5. compute signals, check them, and append them to the log BEFORE any outcome exists
Any failed check raises: the workflow then opens an issue and the site shows "stale".
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .. import backfill, config, store
from ..models import dataset, train
from ..signals import definitions as sig
from ..sources import ecmwf, elexon
from . import log as siglog
from . import nwp_live

log = logging.getLogger("live")
MAX_RUN_AGE_H = 20.0
LIMITS_MW = {"demand": (12_000, 60_000), "wind": (0, 32_000), "solar": (0, 20_000),
             "net": (-12_000, 58_000)}


class SanityError(RuntimeError):
    """The forecast failed a sanity check. Nothing was logged."""


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=config.ROOT,
                                       text=True).strip()
    except Exception:
        return "unknown"


def refresh_store(days: int = 12) -> None:
    """Pull recent history. Archived forecasts stop yesterday (today's are still changing)."""
    today = date.today()
    start = today - timedelta(days=days)
    backfill.run(start, today, ["demand", "wind", "solar", "mid", "sysprice"], upsert=True)
    backfill.run(start, today - timedelta(days=1), ["neso", "nwp"], upsert=True)


def forecast(samples: pd.DataFrame, issue_time: pd.Timestamp, cfg: dict[str, Any]
             ) -> pd.DataFrame:
    """Forecast rows (long, one per target and half hour) for one deterministic run."""
    feat = nwp_live.features_from_samples(samples[samples["member"] == 0], cfg)
    problems = nwp_live.sanity(feat)
    if problems:
        raise SanityError("; ".join(problems))
    rows = nwp_live.live_rows(feat.drop(columns="member"), issue_time)

    asof = issue_time.to_pydatetime()
    nd = elexon.neso_demand_forecast_asof(asof).rename(columns={"asof": "issue_time"})
    nw = elexon.neso_wind_forecast_asof(asof).rename(columns={"asof": "issue_time"})
    live = dataset.enrich(rows, dataset.outturn(), nd, nw, truth=None)
    live["src"] = "live"

    hist = dataset.build(cfg["lead_days"])
    hist = hist[hist["valid_time"] < issue_time.floor("D")]
    df = pd.concat([hist, live], ignore_index=True)
    months = list(pd.date_range(df["issue_time"].min().floor("D").replace(day=1),
                                issue_time, freq="MS"))
    a = train.phase_a(df, months)
    fc = train.phase_b(a, [months[-1]])
    fc = fc[fc["src"] == "live"].drop(columns=["y"]).reset_index(drop=True)
    if fc.empty:
        raise SanityError("no live forecast rows were produced")
    return fc


def check_forecast(fc: pd.DataFrame, run_time: pd.Timestamp, issue_time: pd.Timestamp) -> None:
    problems = []
    age = (issue_time - run_time).total_seconds() / 3600
    if age > MAX_RUN_AGE_H:
        problems.append(f"NWP run is {age:.0f} h old (limit {MAX_RUN_AGE_H:.0f} h)")
    for tgt, (lo, hi) in LIMITS_MW.items():
        g = fc[fc["target"] == tgt]
        if len(g) < 48 * 5:
            problems.append(f"{tgt}: only {len(g)} half hours")
            continue
        if g["q50"].isna().any() or g["q50"].min() < lo or g["q50"].max() > hi:
            problems.append(f"{tgt}: median outside [{lo}, {hi}] MW or missing")
        if (g["q90"] < g["q10"]).any():
            problems.append(f"{tgt}: quantiles cross")
    if problems:
        raise SanityError("; ".join(problems))


def signals(fc: pd.DataFrame, prev: pd.DataFrame | None, issue_time: pd.Timestamp
            ) -> pd.DataFrame:
    """Half-hourly signals for this run. `prev` is the previous run's forecast (for revision)."""
    w = sig.wide(fc.assign(y=np.nan))
    archive = sig.wide(store.read_table(
        "forecasts", "target in ('net', 'wind') and lead_day <= 3"))
    for kind in ("surprise", "surprise_wind"):
        base = sig.live_baseline(archive, kind, issue_time)
        if not base:
            raise SanityError(f"no baseline for {kind}")
        # A live lead day beyond the archive's NESO horizon uses the nearest lead that has one.
        b = w["lead_day"].map(lambda L, base=base: base.get(int(L), base[max(base)]))
        w[kind] = getattr(sig, kind)(w, baseline=b)
    w["tightness"] = sig.tightness(w, dataset.outturn())
    w["revision"] = np.nan
    if prev is not None and len(prev):
        p = prev[prev["target"] == "net"].set_index("valid_time")["q50"]
        w["revision"] = w["net_q50"].to_numpy() - p.reindex(w["valid_time"]).to_numpy()
    return w


def log_rows(w: pd.DataFrame, issue_time: pd.Timestamp, nwp_run: str, cfg: dict[str, Any]
             ) -> list[dict[str, Any]]:
    """Rows for the append-only log: half-hourly for the next delivery day (the ones the
    paper strategy trades), plus one daily-mean row per delivery day and signal."""
    mv, sha = cfg["model_version"], git_sha()
    it = issue_time.strftime("%Y-%m-%dT%H:%MZ")
    rows: list[dict[str, Any]] = []

    def add(period: str, name: str, value: float, q: dict[str, float]) -> None:
        if not np.isfinite(value):
            return
        rows.append({"signal_id": siglog.signal_id(it, nwp_run, period, name, mv),
                     "model_version": mv, "git_sha": sha, "issue_time": it, "nwp_run": nwp_run,
                     "delivery_period": period, "signal_name": name,
                     "value": round(float(value), 4 if name == "tightness" else 1),
                     "quantiles": q})

    next_day = issue_time.floor("D") + pd.Timedelta(days=1)
    w = w.assign(day=w["valid_time"].dt.floor("D"))
    for _, r in w[w["day"] == next_day].iterrows():
        period = r["valid_time"].strftime("%Y-%m-%dT%H:%MZ") + "/PT30M"
        q = {"net_q10": round(r["net_q10"]), "net_q50": round(r["net_q50"]),
             "net_q90": round(r["net_q90"])}
        for name in sig.SIGNALS:
            add(period, name, r[name], q)
    for day, g in w.groupby("day"):
        if len(g) < 40:  # partial first day
            continue
        q = {"net_q10": round(g["net_q10"].mean()), "net_q50": round(g["net_q50"].mean()),
             "net_q90": round(g["net_q90"].mean())}
        for name in sig.SIGNALS:
            if g[name].notna().sum() >= 40:
                add(day.strftime("%Y-%m-%d") + "/P1D", name, g[name].mean(), q)
    return rows


def already_logged(log_dir: Path, run_time: pd.Timestamp, model: str) -> bool:
    p = log_dir / "status.json"
    if not p.exists():
        return False
    return any(r.get("status") == "ok" and r.get("model") == model
               and pd.Timestamp(r["run"]) == run_time
               for r in json.loads(p.read_text()).get("runs", []))


def write_status(log_dir: Path, **kw: Any) -> None:
    p = log_dir / "status.json"
    st = json.loads(p.read_text()) if p.exists() else {"runs": []}
    same = lambda r: r["run"] == kw["run"] and r["model"] == kw["model"]  # noqa: E731
    st["runs"] = [r for r in st["runs"] if not same(r)]
    st["runs"] = (st["runs"] + [kw])[-12:]
    st["updated"] = datetime.now(UTC).isoformat(timespec="seconds")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=1) + "\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ifs", choices=["ifs", "aifs-single"])
    ap.add_argument("--log-dir", default=str(config.ROOT / "databranch" / "log"))
    ap.add_argument("--no-refresh", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="forecast but do not write the log")
    a = ap.parse_args()
    cfg = config.load()
    log_dir = Path(a.log_dir)
    issue_time = pd.Timestamp.now(tz="UTC").floor("min")
    run_label = "unknown"
    try:
        if not a.no_refresh:
            refresh_store()
        steps = ecmwf.steps_for(a.model, "oper", cfg["live_lead_days"] * 24)
        latest = ecmwf.latest_run(a.model, steps)
        if not a.dry_run and already_logged(log_dir, latest, a.model):
            # One set of signals per weather run. A second pass would add near-copies.
            log.info("run %s/%s is already in the log: nothing to do", a.model, latest)
            return
        samples = ecmwf.fetch_run(nwp_live.all_points(cfg), model=a.model, steps=steps,
                                  run_time=latest)
        run_time = samples["run_time"].iloc[0]
        run_label = f"{a.model}/{run_time:%Y-%m-%dT%HZ}"
        log.info("run %s, %d samples", run_label, len(samples))
        prev = None
        try:
            lf = store.read_table("live_forecasts")
            lf = lf[lf["issue_time"] < issue_time]
            if len(lf):
                prev = lf[lf["issue_time"] == lf["issue_time"].max()]
        except FileNotFoundError:
            pass
        fc = forecast(samples, issue_time, cfg)
        check_forecast(fc, run_time, issue_time)
        fc["nwp_run"] = run_label
        w = signals(fc, prev, issue_time)
        rows = log_rows(w, issue_time, run_label, cfg)
        if not rows:
            raise SanityError("no signals to log")
        if a.dry_run:
            log.info("dry run: %d signal rows not written", len(rows))
        else:
            n = siglog.append(log_dir, rows)
            siglog.write_hashes(log_dir)
            store.write_table("live_forecasts", fc, "valid_time",
                              key=["issue_time", "valid_time", "target"])
            sw = w[["issue_time", "valid_time", "lead_day", *sig.SIGNALS]].assign(nwp_run=run_label)
            store.write_table("live_signals", sw, "valid_time", key=["issue_time", "valid_time"])
            write_status(log_dir, run=run_time.isoformat(), model=a.model, status="ok",
                         issued=issue_time.isoformat(), n_signals=n)
            log.info("logged %d new signal rows", n)
    except Exception as e:
        if not a.dry_run:
            write_status(log_dir, run=run_label, model=a.model, status="failed",
                         issued=issue_time.isoformat(), error=str(e)[:300])
        raise


if __name__ == "__main__":
    main()
