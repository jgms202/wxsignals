"""The desk view: multi-model board, change since the last snapshot, league table
and a short written brief. All of it is derived from `mm_live` and `mm_forecasts`.

The brief is built from fixed sentence templates and the numbers below. No text
model is involved, so every statement can be traced to a number on the page.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .. import config, multimodel, store

MIN_GAP_H = 3.0      # an earlier snapshot must be at least this much older to count
AGREE_GW = 2.0       # wind spread below this (daily mean, GW) counts as agreement
DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _iso(t: Any) -> str | None:
    return None if t is None or pd.isna(t) else pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def _r(v: Any, nd: int = 0) -> float | int | None:
    if v is None or not np.isfinite(v):
        return None
    return int(round(v)) if nd == 0 else round(float(v), nd)


def _day(d: pd.Timestamp) -> str:
    return f"{DOW[d.day_of_week]} {d.day}"


def _gw(v: float, signed: bool = False) -> str:
    s = f"{abs(v) / 1000:.1f}"
    return (("+" if v > 0 else "−" if v < 0 else "") + s) if signed else s


def _daily(snap: pd.DataFrame) -> pd.DataFrame:
    """Daily means per model and target for full delivery days (48 half hours)."""
    d = snap.assign(day=snap["valid_time"].dt.floor("D"))
    g = d.groupby(["model", "target", "day"]).agg(
        mean=("bias", "mean"), peak=("bias", "max"), n=("bias", "count"),
        t2m=("t2m_pop", "mean"), lead_day=("lead_day", "first")).reset_index()
    return g[g["n"] >= 48]


def _league(now: pd.Timestamp) -> list[dict[str, Any]]:
    fc = store.read_table("mm_forecasts").assign(src="archive")
    lg = multimodel.league(fc, now)
    return [{k: (_r(v, 1) if isinstance(v, float) else v) for k, v in r.items()}
            for r in lg.to_dict("records")]


def _best(league: list[dict[str, Any]], target: str, leads: tuple[int, ...], window: int
          ) -> list[tuple[str, float]]:
    """Models ranked by corrected error, averaged over the given leads (blend excluded)."""
    rows = [r for r in league if r["target"] == target and r["window_days"] == window
            and r["lead_day"] in leads and r["model"] != multimodel.BLEND]
    by: dict[str, list[float]] = {}
    for r in rows:
        by.setdefault(r["model"], []).append(r["mae_bias"])
    full = {m: float(np.mean(v)) for m, v in by.items() if len(v) == len(leads)}
    return sorted(full.items(), key=lambda kv: kv[1])


def build(now: pd.Timestamp) -> dict[str, Any] | None:
    cfg = config.load()
    labels: dict[str, str] = {**cfg["multi_model"]["labels"], multimodel.BLEND: "Blend"}
    try:
        live = store.read_table("mm_live")
    except FileNotFoundError:
        return None
    issues = sorted(live["issue_time"].unique())
    issue = issues[-1]
    older = [t for t in issues if (issue - t).total_seconds() / 3600 >= MIN_GAP_H]
    prev_issue = older[-1] if older else None
    snap = live[live["issue_time"] == issue]
    ids = [m for m in labels if m in set(snap["model"])]

    # Hourly series per target and model (MW, bias-corrected).
    series: dict[str, Any] = {}
    for tgt in multimodel.TARGETS:
        s = snap[snap["target"] == tgt].assign(t=lambda x: x["valid_time"].dt.floor("h"))
        w = s.pivot_table(index="t", columns="model", values="bias", aggfunc="mean")
        w = w.reindex(columns=ids)
        only = w.drop(columns=multimodel.BLEND, errors="ignore")
        series[tgt] = {
            "t": [_iso(t) for t in w.index],
            "by_model": {m: [_r(v) for v in w[m]] for m in ids},
            "lo": [_r(v) for v in only.min(axis=1)], "hi": [_r(v) for v in only.max(axis=1)],
        }

    dl = _daily(snap)
    dp = _daily(live[live["issue_time"] == prev_issue]) if prev_issue is not None else None
    days = []
    for day in sorted(dl["day"].unique()):
        row: dict[str, Any] = {"day": pd.Timestamp(day).strftime("%Y-%m-%d"), "by_model": {}}
        for m in ids:
            cell: dict[str, Any] = {}
            for tgt in ("net", "wind", "demand"):
                x = dl[(dl["day"] == day) & (dl["model"] == m) & (dl["target"] == tgt)]
                if x.empty:
                    continue
                cell[tgt] = _r(x["mean"].iloc[0])
                if tgt == "net":
                    cell["net_peak"] = _r(x["peak"].iloc[0])
                    row["lead_day"] = int(x["lead_day"].iloc[0])
                if tgt == "demand":
                    cell["t2m"] = _r(x["t2m"].iloc[0], 1)
                if dp is not None:
                    y = dp[(dp["day"] == day) & (dp["model"] == m) & (dp["target"] == tgt)]
                    if len(y):
                        cell[f"d_{tgt}"] = _r(x["mean"].iloc[0] - y["mean"].iloc[0])
            if cell:
                row["by_model"][m] = cell
        real = {m: c for m, c in row["by_model"].items() if m != multimodel.BLEND and "wind" in c}
        if len(real) >= 2:
            wv = {m: c["wind"] for m, c in real.items()}
            nv = {m: c["net"] for m, c in real.items() if "net" in c}
            row["wind_spread"] = max(wv.values()) - min(wv.values())
            row["net_spread"] = max(nv.values()) - min(nv.values()) if len(nv) >= 2 else None
            med = float(np.median(list(wv.values())))
            out = max(wv, key=lambda m: abs(wv[m] - med))
            row["wind_outlier"] = out
            row["wind_outlier_side"] = "low" if wv[out] < med else "high"
            row["n_models"] = len(real)
        if multimodel.BLEND in row["by_model"]:
            days.append(row)

    league = _league(now)
    return {
        "issue_time": _iso(issue), "prev_issue": _iso(prev_issue),
        "models": [{"id": m, "label": labels[m]} for m in ids],
        "series": series, "daily": days, "league": league,
        "brief": brief(days, labels, league, prev_issue),
    }


def brief(days: list[dict[str, Any]], labels: dict[str, str], league: list[dict[str, Any]],
          prev_issue: pd.Timestamp | None) -> list[dict[str, str]]:
    b = multimodel.BLEND
    out: list[dict[str, str]] = []
    full = [d for d in days if "net" in d["by_model"].get(b, {})]
    if not full:
        return out

    def dn(d: dict[str, Any]) -> str:
        return _day(pd.Timestamp(d["day"]))

    week = full[:7]
    tight = max(week, key=lambda d: d["by_model"][b]["net"])
    slack = min(week, key=lambda d: d["by_model"][b]["net"])
    tb, sb = tight["by_model"][b], slack["by_model"][b]
    out.append({"tag": "Level", "text":
                f"Tightest day in the next week is {dn(tight)}: net demand {_gw(tb['net'])} GW "
                f"mean, {_gw(tb['net_peak'])} GW peak, with wind at {_gw(tb['wind'])} GW. "
                f"Slackest is {dn(slack)} at {_gw(sb['net'])} GW mean "
                f"(wind {_gw(sb['wind'])} GW)."})

    moved = [d for d in full if d["by_model"][b].get("d_net") is not None]
    if moved:
        big = max(moved, key=lambda d: abs(d["by_model"][b]["d_net"]))
        c = big["by_model"][b]
        since = pd.Timestamp(prev_issue).strftime("%a %H:%M UTC") if prev_issue is not None else ""
        if abs(c["d_net"]) < 300:
            text = f"No day moved by more than 0.3 GW since the {since} snapshot."
        else:
            text = (f"Biggest change since {since}: {dn(big)} net demand "
                    f"{_gw(c['d_net'], True)} GW (wind {_gw(c.get('d_wind') or 0, True)} GW, "
                    f"demand {_gw(c.get('d_demand') or 0, True)} GW).")
        out.append({"tag": "Change", "text": text})
    else:
        out.append({"tag": "Change", "text":
                    "No earlier snapshot to compare with yet. Changes appear after the next run."})

    sp = [d for d in full if d.get("wind_spread") is not None]
    if sp:
        agree = 0
        for d in sp:
            if d["wind_spread"] / 1000 >= AGREE_GW:
                break
            agree += 1
        worst = max(sp, key=lambda d: d["wind_spread"])
        vals = [c["wind"] for m, c in worst["by_model"].items() if m != b and "wind" in c]
        first = (f"Models agree on wind to {dn(sp[agree - 1])} (spread under {AGREE_GW:.0f} GW). "
                 if agree else f"Models already differ on wind by {AGREE_GW:.0f} GW or more "
                               f"on {dn(sp[0])}. ")
        out.append({"tag": "Agreement", "text":
                    first + f"Widest split is {dn(worst)}: {_gw(min(vals))} to {_gw(max(vals))} "
                    f"GW, with {labels[worst['wind_outlier']]} the "
                    f"{worst['wind_outlier_side']} outlier."})

    cold = [d for d in week if d["by_model"][b].get("t2m") is not None]
    if cold:
        c = min(cold, key=lambda d: d["by_model"][b]["t2m"])
        w = max(cold, key=lambda d: d["by_model"][b]["t2m"])
        out.append({"tag": "Temperature", "text":
                    f"Coldest day is {dn(c)} at {c['by_model'][b]['t2m']:.1f} °C "
                    f"(population-weighted GB mean), demand {_gw(c['by_model'][b]['demand'])} GW "
                    f"mean. Mildest is {dn(w)} at {w['by_model'][b]['t2m']:.1f} °C."})

    rank = _best(league, "wind", (1, 2, 3), 30)
    if len(rank) >= 2:
        txt = ", ".join(f"{labels[m]} {v:,.0f}" for m, v in rank)
        out.append({"tag": "Form", "text":
                    f"Wind error over the last 30 days, lead days 1 to 3, after bias "
                    f"correction (MW): {txt}. Lower is better."})
    return out
