"""Score matured signals. Runs hourly.

    python -m wxsignals.live.score [--log-dir PATH] [--no-refresh]

Paper rule (fixed before go-live): for each half hour of delivery day D + 1, the
position comes from the FIRST half-hourly signal logged for that period by an IFS 00Z
run (issued on day D). P&L uses the same formula and config as the backtest
(`backtest.strategy`). A signal is scored once, when both prices exist, and the score
is appended to `log/scores/<delivery day>.csv`. Scores are never rewritten.
"""
from __future__ import annotations

import argparse
import csv
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .. import backfill, config, store
from . import log as siglog

log = logging.getLogger("score")
FIELDS = ["signal_id", "signal_name", "delivery_period", "issue_time", "value", "position_mw",
          "mid_price", "system_price", "spread", "pnl_gbp", "scored_at"]


def _trade_value(name: str, v: float) -> float:
    return (v - 0.5) * 2 if name == "tightness" else v


def score(log_dir: Path) -> int:
    cfg = config.load()
    st = cfg["strategy"]
    scale = {"tightness": 1.0}
    rows = [r for r in siglog.read_all(log_dir)
            if r["delivery_period"].endswith("/PT30M") and r["nwp_run"].startswith("ifs/")
            and r["nwp_run"].endswith("T00Z") and not r["supersedes"]]
    if not rows:
        return 0
    df = pd.DataFrame(rows)
    df["valid_time"] = pd.to_datetime(df["delivery_period"].str.split("/").str[0], utc=True)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    # First logged signal per (period, name); it must predate the delivery period.
    df = df.sort_values("created_at").drop_duplicates(["valid_time", "signal_name"])
    df = df[df["created_at"] < df["valid_time"]]

    done: set[str] = set()
    sdir = log_dir / "scores"
    for p in sdir.glob("*.csv"):
        with open(p, newline="") as f:
            done.update(r["signal_id"] for r in csv.DictReader(f))
    df = df[~df["signal_id"].isin(done)]
    if df.empty:
        return 0

    mid = store.read_table("mid_price")[["valid_time", "mid_price", "mid_volume"]]
    sp = store.read_table("system_price")[["valid_time", "system_price"]]
    df = df.merge(mid, on="valid_time", how="left").merge(sp, on="valid_time", how="left")
    df = df[df["mid_price"].notna() & df["system_price"].notna() & (df["mid_volume"] > 0)]
    # Wait a day so the settlement-run system price is in, not just the first estimate.
    df = df[df["valid_time"] < pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)]
    if df.empty:
        return 0
    v = np.array([_trade_value(n, float(x)) for n, x in
                  zip(df["signal_name"], df["value"], strict=True)])
    sc = np.array([scale.get(n, float(st["signal_scale_mw"])) for n in df["signal_name"]])
    pos = np.clip(v / sc, -1, 1) * st["position_limit_mw"]
    spread = (df["system_price"] - df["mid_price"]).to_numpy()
    pnl = pos * spread * 0.5 - st["cost_gbp_per_mwh"] * np.abs(pos) * 0.5
    now = datetime.now(UTC).isoformat(timespec="seconds")
    sdir.mkdir(parents=True, exist_ok=True)
    df = df.assign(position_mw=np.round(pos, 3), spread=np.round(spread, 2),
                   pnl_gbp=np.round(pnl, 2), scored_at=now)
    n = 0
    for day, g in df.groupby(df["valid_time"].dt.strftime("%Y-%m-%d")):
        path = sdir / f"{day}.csv"
        new = not path.exists()
        with open(path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
            if new:
                w.writeheader()
            for r in g.sort_values(["valid_time", "signal_name"]).to_dict("records"):
                w.writerow(r)
                n += 1
    return n


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--log-dir", default=str(config.ROOT / "databranch" / "log"))
    ap.add_argument("--no-refresh", action="store_true")
    a = ap.parse_args()
    if not a.no_refresh:
        today = date.today()
        backfill.run(today - timedelta(days=5), today,
                     ["demand", "wind", "solar", "mid", "sysprice"], upsert=True)
    n = score(Path(a.log_dir))
    log.info("scored %d signals", n)


if __name__ == "__main__":
    main()
