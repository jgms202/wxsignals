"""Signal backtest on the walk-forward forecasts.

    python -m wxsignals.backtest.walkforward             # development period only
    python -m wxsignals.backtest.walkforward --heldout   # ONE-TIME held-out evaluation

The forecasts are already walk-forward (models refit monthly on earlier data), and
the strategy has no fitted parameters, so the backtest is a single pass. The
held-out run refuses to run twice: it writes reports/heldout.json with the date and
git SHA, and that file is the record quoted in BACKTEST.md.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .. import config, store
from ..models import dataset
from ..signals import definitions as sig
from . import metrics, strategy

log = logging.getLogger("backtest")
SEASON = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
          6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}
# Lead day at which each signal is traded in the paper strategy (chosen before results).
TRADE_LEAD = {"surprise": 1, "surprise_wind": 1, "revision": 1, "tightness": 1}


def build_frame() -> pd.DataFrame:
    """Signals joined to the market target. Prices are outcomes, never inputs."""
    fc = store.read_table("forecasts", "target in ('net', 'wind')")
    o = dataset.outturn()
    w = sig.compute_all(fc, o)
    mid = store.read_table("mid_price")[["valid_time", "mid_price", "mid_volume"]]
    sp = store.read_table("system_price")[["valid_time", "system_price"]]
    w = w.merge(mid, on="valid_time", how="left").merge(sp, on="valid_time", how="left")
    # MID is undefined where nothing traded (price 0, volume 0).
    w.loc[w["mid_volume"] <= 0, "mid_price"] = np.nan
    w["spread"] = w["system_price"] - w["mid_price"]
    return w


def _scales(cfg: dict[str, Any]) -> dict[str, float]:
    s = float(cfg["strategy"]["signal_scale_mw"])
    return {"surprise": s, "surprise_wind": s, "revision": s, "tightness": 1.0}


def _signal_for_trading(w: pd.DataFrame, name: str) -> pd.Series:
    # Tightness is a percentile: centre it so 0.5 = flat, 0 or 1 = full position.
    return (w[name] - 0.5) * 2 if name == "tightness" else w[name]


def evaluate(w: pd.DataFrame, cfg: dict[str, Any], wind_terciles: list[float]) -> dict[str, Any]:
    st = cfg["strategy"]
    scales = _scales(cfg)
    res: dict[str, Any] = {"signals": {}}
    w = w.copy()
    w["day"] = w["valid_time"].dt.floor("D")
    for name in sig.SIGNALS:
        w[f"{name}_t"] = _signal_for_trading(w, name)
        r: dict[str, Any] = {"units": sig.UNITS[name], "by_lead": []}
        # 1 and 2: association by lead day, on daily means (half hours within a day are
        # strongly autocorrelated, so days are the honest sample size).
        for lead, g in w.groupby("lead_day"):
            d = g.groupby("day")[[f"{name}_t", "spread"]].mean()
            a = metrics.association(d[f"{name}_t"], d["spread"])
            hh = metrics.association(g[f"{name}_t"], g["spread"])
            if a.get("n", 0) >= 30:
                r["by_lead"].append({"lead_day": int(lead), **a,
                                     "pearson_half_hourly": hh.get("pearson"),
                                     "n_half_hours": hh.get("n")})
        # 3: paper strategy at the trade lead.
        g = w[w["lead_day"] == TRADE_LEAD[name]]
        stats_, dly, base = strategy.summarise(
            g, f"{name}_t", scales[name], st["position_limit_mw"], st["cost_gbp_per_mwh"],
            st["n_shuffles"])
        r["strategy"] = stats_
        r["equity"] = {"day": [d.strftime("%Y-%m-%d") for d in dly.index],
                       "cum_pnl": np.round(dly.cumsum().to_numpy(), 0).tolist()}
        if len(np.asarray(base["days"])) == len(dly):
            r["equity"].update({k: np.round(np.asarray(base[k]), 0).tolist()
                                for k in ("p05", "p50", "p95")})
        # 4: robustness splits.
        splits: dict[str, Any] = {"season": {}, "year": {}, "wind_regime": {}}
        pnl = strategy.run(g, f"{name}_t", scales[name], st["position_limit_mw"],
                           st["cost_gbp_per_mwh"])
        pnl = pnl.join(g[["wind_q50"]])
        pnl["season"] = pnl["valid_time"].dt.month.map(SEASON)
        pnl["year"] = pnl["valid_time"].dt.year.astype(str)
        pnl["wind_regime"] = pd.cut(pnl["wind_q50"], [-np.inf, *wind_terciles, np.inf],
                                    labels=["low wind", "mid wind", "high wind"]).astype(str)
        for k in splits:
            for v, h in pnl.groupby(k):
                if v == "nan":
                    continue
                splits[k][str(v)] = metrics.pnl_stats(strategy.daily(h))
        r["splits"] = splits
        res["signals"][name] = r
    res["period"] = {"from": w["issue_time"].min().strftime("%Y-%m-%d"),
                     "to": w["issue_time"].max().strftime("%Y-%m-%d"),
                     "days": int(w["day"].nunique())}
    return res


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=config.ROOT,
                                       text=True).strip()
    except Exception:
        return "unknown"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--heldout", action="store_true",
                    help="evaluate the held-out period (allowed once)")
    a = ap.parse_args()
    cfg = config.load()
    held = pd.Timestamp(cfg["heldout_start"], tz="UTC")
    rep = Path(config.ROOT / "reports")
    rep.mkdir(exist_ok=True)
    w = build_frame()
    dev = w[w["issue_time"] < held]
    # Wind regime boundaries come from the development period only.
    terc = [float(x) for x in dev.loc[dev["lead_day"] == 1, "wind_q50"].quantile([1 / 3, 2 / 3])]
    if a.heldout:
        target = rep / "heldout.json"
        if target.exists():
            raise SystemExit("Held-out period was already evaluated (reports/heldout.json). "
                             "It is evaluated once only; see BACKTEST.md.")
        res = evaluate(w[w["issue_time"] >= held], cfg, terc)
        res["first_run"] = {"utc": datetime.now(UTC).isoformat(timespec="seconds"),
                            "git_sha": _git_sha()}
    else:
        target = rep / "backtest.json"
        res = evaluate(dev, cfg, terc)
    res["wind_terciles_mw"] = terc
    res["config"] = cfg["strategy"]
    target.write_text(json.dumps(res, indent=1, default=float))
    for name, r in res["signals"].items():
        s = r["strategy"]
        lead1: dict[str, Any] = next((x for x in r["by_lead"] if x["lead_day"] == 1), {})
        log.info("%-14s lead1 r=%s hit=%s | pnl=%s sharpe=%s p=%s", name,
                 f"{lead1.get('pearson', float('nan')):+.3f}",
                 f"{lead1.get('hit_rate', float('nan')):.3f}",
                 f"{s.get('total_gbp', float('nan')):,.0f}",
                 f"{s.get('sharpe', float('nan')):.2f}", s.get("shuffle_p_value"))
    log.info("wrote %s", target)


if __name__ == "__main__":
    main()
