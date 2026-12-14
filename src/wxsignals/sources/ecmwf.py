"""ECMWF open data (IFS and AIFS, deterministic and ensemble) sampled at points.

Uses the `ecmwf-opendata` package, which reads the `.index` file of each step and
downloads only the GRIB messages asked for (HTTP byte ranges). GRIB cannot be
subset in space on the server, so each message is a global 0.25 degree field
(about 0.7 to 1.3 MB). We decode it, keep the values at our points and delete it.

`source="ecmwf"` keeps only the last few days. `source="aws"` is the public mirror
with an archive from 2023-01-18, used for the ensemble backfill.

Licence: CC-BY-4.0. Attribution: "Contains modified ECMWF data".
"""
from __future__ import annotations

import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Typical delay between run time and full availability on the open data portal (hours).
# Used as `available_at` for live runs; the live job also records its real download time.
DISSEMINATION_DELAY_H = {"ifs": 8.0, "aifs-single": 6.5, "aifs-ens": 7.5}
PARAMS = ["2t", "100u", "100v", "ssrd", "tcc"]


def steps_for(model: str, stream: str, max_hours: int = 240) -> list[int]:
    """Steps we fetch: 3-hourly to 144 h then 6-hourly for IFS; 6-hourly for AIFS/ensemble."""
    if model == "ifs" and stream == "oper":
        return [*range(0, 145, 3), *range(150, max_hours + 1, 6)]
    return list(range(0, max_hours + 1, 6))


def sample_grib(path: Path, points: Sequence[dict[str, Any]]) -> pd.DataFrame:
    """Nearest-grid-point values of every message in a GRIB file at each point."""
    import eccodes

    rows = []
    lats = np.array([p["lat"] for p in points], dtype=float)
    lons = np.array([p["lon"] for p in points], dtype=float)
    with open(path, "rb") as f:
        while True:
            gid = eccodes.codes_grib_new_from_file(f)
            if gid is None:
                break
            try:
                ni, nj = eccodes.codes_get(gid, "Ni"), eccodes.codes_get(gid, "Nj")
                lat0 = eccodes.codes_get(gid, "latitudeOfFirstGridPointInDegrees")
                lon0 = eccodes.codes_get(gid, "longitudeOfFirstGridPointInDegrees")
                dx = eccodes.codes_get(gid, "iDirectionIncrementInDegrees")
                dy = eccodes.codes_get(gid, "jDirectionIncrementInDegrees")
                south_first = bool(eccodes.codes_get(gid, "jScansPositively"))
                vals = eccodes.codes_get_values(gid).reshape(nj, ni)
                j = np.rint((lats - lat0) / dy if south_first else (lat0 - lats) / dy)
                i = np.rint(((lons - lon0) % 360.0) / dx) % ni
                v = vals[j.astype(int), i.astype(int)]
                try:
                    member = int(eccodes.codes_get(gid, "perturbationNumber"))
                except Exception:
                    member = 0
                date = eccodes.codes_get(gid, "dataDate")
                time = eccodes.codes_get(gid, "dataTime")
                run = pd.Timestamp(f"{date} {time:04d}", tz="UTC")
                step = int(eccodes.codes_get(gid, "endStep"))
                short = eccodes.codes_get(gid, "shortName")
                for p, x in zip(points, v, strict=True):
                    rows.append((run, step, short, member, p["name"], float(x)))
            finally:
                eccodes.codes_release(gid)
    return pd.DataFrame(rows, columns=["run_time", "step_h", "param", "member", "point", "value"])


def latest_run(model: str, steps: Sequence[int], params: Sequence[str] = PARAMS) -> pd.Timestamp:
    """Newest deterministic run that already has every step we need."""
    from ecmwf.opendata import Client

    client = Client(source="ecmwf", model=model, resol="0p25")
    rt = client.latest(step=list(steps), type="fc", stream="oper", param=list(params))
    return pd.Timestamp(rt, tz="UTC") if pd.Timestamp(rt).tzinfo is None else pd.Timestamp(rt)


def fetch_run(
    points: Sequence[dict[str, Any]],
    *,
    run_time: datetime | None = None,
    model: str = "ifs",
    stream: str = "oper",
    params: Sequence[str] = PARAMS,
    steps: Sequence[int] | None = None,
    source: str = "ecmwf",
    members: Sequence[int] | None = None,
) -> pd.DataFrame:
    """Download one run and return point samples (long frame).

    stream "oper" is the deterministic run (type fc); "enfo" is the ensemble
    (type cf = control as member 0, pf = perturbed members 1 to 50).
    """
    from ecmwf.opendata import Client

    client = Client(source=source, model=model, resol="0p25")
    steps = list(steps) if steps is not None else steps_for(model, stream)
    req: dict[str, Any] = {"stream": stream, "param": list(params)}
    if run_time is None:
        # Pin ONE run for all steps: the newest run that already has every step we need.
        # Without this, a run that is still being published gets mixed with the one before.
        run_time = client.latest(step=steps, type="fc" if stream == "oper" else "cf", **req)
    rt = pd.Timestamp(run_time)
    req["date"] = rt.strftime("%Y%m%d")
    req["time"] = rt.hour
    if stream == "enfo":
        req["type"] = ["cf", "pf"]
        if members is not None:
            req["number"] = [m for m in members if m > 0]
    else:
        req["type"] = "fc"
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        # One step per request keeps the temporary file small (ensemble: ~250 MB per step).
        for s in steps:
            target = Path(tmp) / f"s{s}.grib2"
            client.retrieve(step=s, target=str(target), **req)
            frames.append(sample_grib(target, points))
            target.unlink()
    out = pd.concat(frames, ignore_index=True)
    if out["run_time"].nunique() != 1:
        raise RuntimeError(f"mixed runs in one fetch: {sorted(out['run_time'].unique())}")
    out["valid_time"] = out["run_time"] + pd.to_timedelta(out["step_h"], unit="h")
    delay = DISSEMINATION_DELAY_H.get(model, 8.0)
    out["available_at"] = out["run_time"] + pd.Timedelta(hours=delay)
    out["model"] = f"{model}-{stream}"
    return out


def to_features(samples: pd.DataFrame) -> pd.DataFrame:
    """Convert raw params to the variables the models use, per point.

    2t K -> temperature_2m degC; 100u/100v -> wind_speed_100m m/s;
    ssrd (J/m2 accumulated from step 0) -> shortwave_radiation W/m2 (mean over the step);
    tcc 0-1 -> cloud_cover %.
    """
    key = ["run_time", "model", "member", "point", "step_h", "valid_time", "available_at"]
    w = samples.pivot_table(index=key, columns="param", values="value").reset_index()
    out = w[key].copy()
    if "2t" in w:
        out["temperature_2m"] = w["2t"] - 273.15
    if {"100u", "100v"} <= set(w.columns):
        out["wind_speed_100m"] = np.hypot(w["100u"], w["100v"])
    if "tcc" in w:
        out["cloud_cover"] = w["tcc"] * (100.0 if w["tcc"].max() <= 1.5 else 1.0)
    if "ssrd" in w:
        w = w.sort_values(["run_time", "model", "member", "point", "step_h"])
        g = w.groupby(["run_time", "model", "member", "point"])
        dj = g["ssrd"].diff()
        dt = g["step_h"].diff() * 3600.0
        out.loc[w.index, "shortwave_radiation"] = (dj / dt).clip(lower=0)
    return out
