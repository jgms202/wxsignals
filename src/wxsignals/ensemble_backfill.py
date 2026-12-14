"""Small backfill of the real ECMWF ensemble (wind only) from the AWS open-data mirror.

Purpose: test EMOS on a true ensemble. It is a sample, not part of the main backtest.

Per 00Z run we read 100 m wind (100u, 100v) for the 50 perturbed members at four
steps (36, 84, 132, 180 h: 12 UTC on the next day and every second day after). Each
message is a global field (about 0.9 MB); we fetch it by HTTP byte range from the
`.index` file, sample the wind points, and delete it. About 90 MB per step.

The mirror answers "503 SlowDown" at times, so every request retries with a short
backoff. Finished (run, step) pairs are skipped, so the job can be restarted.

    python -m wxsignals.ensemble_backfill --start 2026-10-01 --end 2026-11-29

Licence: CC-BY-4.0. Contains modified ECMWF data.
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from . import config, store
from .sources import ecmwf

BASE = "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com"
STEPS = [36, 84, 132, 180]
TABLE = "ens_wind"


def _get(url: str, headers: dict[str, str] | None = None, tries: int = 40) -> bytes:
    wait = 2.0
    for _ in range(tries):
        try:
            r = requests.get(url, headers=headers, timeout=120)
            if r.status_code in (200, 206):
                return r.content
            if r.status_code == 404:
                raise FileNotFoundError(url)
        except requests.RequestException:
            pass
        time.sleep(wait)
        wait = min(wait * 1.5, 30.0)
    raise RuntimeError(f"gave up after {tries} tries: {url}")


def fetch_step(run: pd.Timestamp, step: int, points: list[dict[str, Any]]) -> pd.DataFrame:
    stem = f"{BASE}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/enfo/{run:%Y%m%d%H}0000-{step}h-enfo-ef"
    index = [json.loads(x) for x in _get(stem + ".index").decode().splitlines() if x.strip()]
    want = [m for m in index if m.get("param") in ("100u", "100v") and m.get("type") == "pf"]
    # The mirror's files held 50 perturbed members and no control when checked (2026-10).
    if len(want) < 100:
        raise RuntimeError(f"{run} step {step}: expected 100+ messages, found {len(want)}")

    def part(m: dict[str, Any]) -> bytes:
        a, n = int(m["_offset"]), int(m["_length"])
        return _get(stem + ".grib2", {"Range": f"bytes={a}-{a + n - 1}"})

    with ThreadPoolExecutor(6) as pool:
        blobs = list(pool.map(part, want))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "step.grib2"
        f.write_bytes(b"".join(blobs))
        s = ecmwf.sample_grib(f, points)
    return s


def to_table(s: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Weighted offshore and onshore 100 m wind speed per member."""
    w = s.pivot_table(index=["run_time", "step_h", "member", "point"], columns="param",
                      values="value").reset_index()
    w["ws"] = np.hypot(w["100u"], w["100v"])
    out = None
    for group, name in (("wind_offshore", "ws100_off"), ("wind_onshore", "ws100_on")):
        wt = pd.Series({f"{group}/{p['name']}": float(p["weight"]) for p in cfg["points"][group]})
        d = w[w["point"].isin(wt.index)].copy()
        d["w"] = d["point"].map(wt)
        d["wv"] = d["w"] * d["ws"]
        g = d.groupby(["run_time", "step_h", "member"])[["wv", "w"]].sum()
        col = (g["wv"] / g["w"]).rename(name)
        out = col.to_frame() if out is None else out.join(col)
    assert out is not None
    out = out.reset_index()
    out["valid_time"] = out["run_time"] + pd.to_timedelta(out["step_h"], unit="h")
    # Ensemble open data is complete about 8 h after run time.
    out["available_at"] = out["run_time"] + pd.Timedelta(hours=8)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    a = ap.parse_args()
    cfg = config.load()
    points = [{**p, "name": f"{g}/{p['name']}"} for g in ("wind_offshore", "wind_onshore")
              for p in cfg["points"][g]]
    try:
        have = store.read_table(TABLE)[["run_time", "step_h"]].drop_duplicates()
        done = set(zip(have["run_time"], have["step_h"], strict=True))
    except FileNotFoundError:
        done = set()
    def one(job: tuple[pd.Timestamp, int]) -> pd.DataFrame | None:
        run, step = job
        t0 = time.time()
        try:
            out = to_table(fetch_step(run, step, points), cfg)
        except (FileNotFoundError, RuntimeError) as e:
            print(f"{run:%Y-%m-%d} step {step}: SKIPPED ({e})", flush=True)
            return None
        print(f"{run:%Y-%m-%d} step {step}: ok in {time.time() - t0:.0f} s", flush=True)
        return out

    for run in pd.date_range(a.start, a.end, freq="D", tz="UTC"):
        jobs = [(run, step) for step in STEPS if (run, step) not in done]
        with ThreadPoolExecutor(len(STEPS)) as pool:  # steps of one run in parallel
            frames = [f for f in pool.map(one, jobs) if f is not None]
        if frames:
            store.write_table(TABLE, pd.concat(frames, ignore_index=True), "valid_time",
                              key=["run_time", "step_h", "member"])


if __name__ == "__main__":
    main()
