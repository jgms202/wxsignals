"""Write the JSON the dashboard reads (site/public/data/*.json).

    python -m wxsignals.export.site [--log-dir PATH] [--out PATH]

Only GB-level derived series go out. Market prices are used for P&L and
correlations and are not exported as series.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .. import config, store
from ..live import log as siglog
from ..models import dataset
from ..signals import definitions as sig
from . import desk

REPO = "jgms202/wxsignals"
FRESH_LIMIT_H = {"demand_outturn": 4, "wind_outturn": 4, "solar_outturn": 8, "mid_price": 8,
                 "system_price": 30}
LABEL = {"demand_outturn": "Demand outturn (Elexon)", "wind_outturn": "Wind outturn (Elexon)",
         "solar_outturn": "Solar outturn (PV_Live)", "mid_price": "Market Index price (Elexon)",
         "system_price": "System price (Elexon)"}
STALE_AFTER_H = 15.0


def _iso(t: Any) -> str | None:
    return None if t is None or pd.isna(t) else pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def _arr(s: pd.Series, nd: int = 0) -> list[float | None]:
    return [None if not np.isfinite(v) else (int(round(v)) if nd == 0 else round(float(v), nd))
            for v in s.to_numpy(dtype=float)]


def _git(args: list[str], cwd: Path) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=cwd, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def meta(log_dir: Path, now: pd.Timestamp) -> dict[str, Any]:
    cfg = config.load()
    fresh = []
    for name, lim in FRESH_LIMIT_H.items():
        try:
            latest = store.read_table(name)["valid_time"].max()
        except FileNotFoundError:
            latest = None
        ok = latest is not None and (now - latest).total_seconds() / 3600 <= lim
        fresh.append({"source": LABEL[name], "latest": _iso(latest), "ok": bool(ok)})
    status: dict[str, Any] = {"runs": []}
    if (log_dir / "status.json").exists():
        status = json.loads((log_dir / "status.json").read_text())
    runs = [{"run": r["run"], "model": r["model"], "status": r["status"],
             "issued": r.get("issued")} for r in status["runs"] if r["run"] != "unknown"]
    ok_runs = [r for r in status["runs"] if r["status"] == "ok"]
    latest_issue = max((r["issued"] for r in ok_runs), default=None)
    reasons = []
    if latest_issue is None:
        reasons.append("No live forecast has run yet")
    elif (now - pd.Timestamp(latest_issue)).total_seconds() / 3600 > STALE_AFTER_H:
        reasons.append(f"Last forecast was issued {_iso(latest_issue)}")
    if status["runs"] and status["runs"][-1]["status"] == "failed":
        reasons.append("The last forecast job failed: " + status["runs"][-1].get("error", "")[:140])
    late = [str(f["source"]) for f in fresh if not f["ok"]]
    if late:
        reasons.append("Late data: " + ", ".join(late))
    rows = siglog.read_all(log_dir) if (log_dir / "signals").exists() else []
    return {"generated_at": _iso(now), "model_version": cfg["model_version"],
            "git_sha": _git(["rev-parse", "HEAD"], config.ROOT) or "unknown", "repo": REPO,
            "stale": bool(reasons), "stale_reasons": reasons,
            "latest_run": ok_runs[-1]["run"] if ok_runs else None, "latest_issue": latest_issue,
            "runs": runs[-4:], "freshness": fresh,
            "go_live": min((r["created_at"] for r in rows), default=None)}


def forecast(now: pd.Timestamp) -> dict[str, Any] | None:
    try:
        lf = store.read_table("live_forecasts")
    except FileNotFoundError:
        return None
    issues = sorted(lf["issue_time"].unique())
    cur = lf[lf["issue_time"] == issues[-1]]
    prev = lf[lf["issue_time"] == issues[-2]] if len(issues) > 1 else None
    o = dataset.outturn()
    recent = o[o["valid_time"] >= now - pd.Timedelta(days=3)]
    targets: dict[str, Any] = {}
    for tgt, col in dataset.TARGETS.items():
        g = cur[cur["target"] == tgt].sort_values("valid_time")
        p = (prev[prev["target"] == tgt].set_index("valid_time")["q50"].reindex(g["valid_time"])
             if prev is not None else pd.Series(np.nan, index=g["valid_time"]))
        targets[tgt] = {
            "t": [_iso(t) for t in g["valid_time"]],
            **{q: _arr(g[q]) for q in ("q10", "q25", "q50", "q75", "q90")},
            "raw": _arr(g["raw"]), "neso": _arr(g["neso"]), "prev": _arr(p),
            "obs_t": [_iso(t) for t in recent["valid_time"]], "obs": _arr(recent[col]),
            "band": "statistical (quantile regression on past forecast errors)",
        }
    try:
        ls = store.read_table("live_signals")
        ls = ls[ls["issue_time"] == issues[-1]]
    except FileNotFoundError:
        ls = pd.DataFrame(columns=["valid_time", *sig.SIGNALS])
    net = cur[cur["target"] == "net"].set_index("valid_time")
    wind = cur[cur["target"] == "wind"].set_index("valid_time")["q50"]
    s = ls.set_index("valid_time").reindex(net.index) if len(ls) else pd.DataFrame(index=net.index)
    daily = []
    for day, g in net.groupby(net.index.floor("D")):
        if len(g) < 40:
            continue
        i = g["q50"].idxmax()
        sd = s.loc[g.index] if len(s.columns) else pd.DataFrame(index=g.index)

        def m(c: str, sd: pd.DataFrame = sd) -> float | None:
            if c not in sd or sd[c].notna().sum() < 24:
                return None
            return round(float(sd[c].mean()), 3 if c == "tightness" else 0)
        daily.append({"day": day.strftime("%Y-%m-%d"), "lead_day": int(g["lead_day"].iloc[0]),
                      "net_mean": round(float(g["q50"].mean())),
                      "net_peak": round(float(g.loc[i, "q50"])),
                      "net_peak_q10": round(float(g.loc[i, "q10"])),
                      "net_peak_q90": round(float(g.loc[i, "q90"])),
                      "wind_mean": round(float(wind.reindex(g.index).mean())),
                      "tightness": m("tightness"), "revision": m("revision"),
                      "surprise": m("surprise"), "surprise_wind": m("surprise_wind"),
                      "backtested": bool(g["lead_day"].iloc[0] <= 7)})
    return {"issue_time": _iso(issues[-1]), "nwp_run": str(cur["nwp_run"].iloc[0]),
            "prev_run": str(prev["nwp_run"].iloc[0]) if prev is not None else None,
            "targets": targets, "daily": daily}


def skill(include_heldout: bool) -> dict[str, Any] | None:
    rep = config.ROOT / "reports" / "skill.json"
    if not rep.exists():
        return None
    out: dict[str, Any] = json.loads(rep.read_text())
    fc = store.read_table("forecasts", "lead_day = 1")
    if not include_heldout:
        fc = fc[fc["issue_time"] < pd.Timestamp(config.load()["heldout_start"], tz="UTC")]
    rolling = {}
    for tgt, g in fc.groupby("target"):
        g = g[g["y"].notna()]
        day = g["valid_time"].dt.floor("D")
        d = pd.DataFrame({k: (g[c] - g["y"]).abs().groupby(day).mean()
                          for k, c in (("final", "q50"), ("raw", "raw"), ("neso", "neso"))})
        r = d.rolling(30, min_periods=20).mean().iloc[::3]
        rolling[str(tgt)] = {"day": [x.strftime("%Y-%m-%d") for x in r.index],
                             **{k: _arr(r[k]) for k in r.columns}}
    out["rolling"] = rolling
    return out


def live(log_dir: Path) -> dict[str, Any]:
    rows = siglog.read_all(log_dir) if (log_dir / "signals").exists() else []
    scores: dict[str, dict[str, str]] = {}
    for p in sorted((log_dir / "scores").glob("*.csv")) if (log_dir / "scores").exists() else []:
        with open(p, newline="") as f:
            scores.update({r["signal_id"]: r for r in csv.DictReader(f)})
    hashes = siglog.write_hashes(log_dir) if rows else {}
    root = log_dir.parent
    pnl_by_day: dict[str, float] = {}
    for r in scores.values():
        d = r["delivery_period"][:10]
        pnl_by_day[d] = pnl_by_day.get(d, 0.0) + float(r["pnl_gbp"])
    days = []
    for day, h in sorted(hashes.items(), reverse=True):
        n = sum(1 for r in rows if r["created_at"].startswith(day))
        commit = _git(["log", "-1", "--format=%H", "--", f"log/signals/{day}.csv"], root)
        days.append({"day": day, "n": n, "sha256": h, "commit": commit or None,
                     "pnl": round(pnl_by_day[day], 2) if day in pnl_by_day else None})
    # Table rows: the daily-mean signals (readable), newest first, with any half-hourly
    # scores for that delivery day and signal summed.
    agg: dict[tuple[str, str], list[float]] = {}
    spread: dict[tuple[str, str], list[float]] = {}
    for r in scores.values():
        k = (r["delivery_period"][:10], r["signal_name"])
        agg.setdefault(k, []).append(float(r["pnl_gbp"]))
        spread.setdefault(k, []).append(float(r["spread"]))
    table = []
    for r in rows:
        if not r["delivery_period"].endswith("/P1D"):
            continue
        k = (r["delivery_period"][:10], r["signal_name"])
        table.append({"signal_id": r["signal_id"], "issue_time": r["issue_time"],
                      "nwp_run": r["nwp_run"], "delivery_period": r["delivery_period"],
                      "signal_name": r["signal_name"], "value": float(r["value"]),
                      "created_at": r["created_at"], "git_sha": r["git_sha"],
                      "model_version": r["model_version"],
                      "outcome": round(float(np.mean(spread[k])), 2) if k in spread else None,
                      "pnl": round(sum(agg[k]), 2) if k in agg else None,
                      "scored_at": None})
    table.sort(key=lambda r: (r["created_at"], r["delivery_period"]), reverse=True)
    sd = sorted(pnl_by_day)
    cum = np.cumsum([pnl_by_day[d] for d in sd]).round(2).tolist()
    pn = np.array([float(r["pnl_gbp"]) for r in scores.values()])
    return {"go_live": min((r["created_at"] for r in rows), default=None),
            "rows": table[:400], "n_total": len(rows), "days": days[:120],
            "cum": {"day": sd, "pnl": cum},
            "summary": {"n_signals": len(rows), "n_scored": len(scores),
                        "hit_rate": float((pn > 0).mean()) if len(pn) else None,
                        "total_gbp": float(pn.sum()) if len(pn) else None}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log-dir", default=str(config.ROOT / "databranch" / "log"))
    ap.add_argument("--out", default=str(config.ROOT / "site" / "public" / "data"))
    a = ap.parse_args()
    out, log_dir = Path(a.out), Path(a.log_dir)
    out.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp(datetime.now(UTC))
    rep = config.ROOT / "reports"
    held = rep / "heldout.json"
    docs = {
        "meta": meta(log_dir, now),
        "forecast": forecast(now),
        "skill": skill(include_heldout=held.exists()),
        "backtest": json.loads((rep / "backtest.json").read_text())
        if (rep / "backtest.json").exists() else None,
        "heldout": json.loads(held.read_text()) if held.exists() else None,
        "live": live(log_dir),
        "desk": desk.build(now),
    }
    for name, doc in docs.items():
        (out / f"{name}.json").write_text(json.dumps(doc, separators=(",", ":"), default=float))
        print(f"{name}.json  {(out / f'{name}.json').stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
