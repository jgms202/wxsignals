"""Signal definitions. All signals are in "net demand" sign: positive = the system is
tighter than the reference (more demand or less wind), which should lift prices.

Each signal row is keyed by (issue_time, valid_time, lead_day) and uses only the
forecast issued at `issue_time` and data published before it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SIGNALS = ["surprise", "surprise_wind", "revision", "tightness"]
UNITS = {"surprise": "MW", "surprise_wind": "MW", "revision": "MW", "tightness": "percentile"}


def wide(fc: pd.DataFrame) -> pd.DataFrame:
    """One row per (issue_time, valid_time, lead_day) with net and wind forecasts side by side."""
    key = ["issue_time", "valid_time", "lead_day"]
    net = fc[fc["target"] == "net"].set_index(key)
    wind = fc[fc["target"] == "wind"].set_index(key)
    w = pd.DataFrame({
        "net_q50": net["q50"], "net_q10": net["q10"], "net_q90": net["q90"],
        "net_neso": net["neso"], "net_clim": net["climatology"], "net_y": net["y"],
        "wind_q50": wind["q50"].reindex(net.index), "wind_neso": wind["neso"].reindex(net.index),
    }).reset_index()
    return w


BASELINE_DAYS = 30


def raw_gap(w: pd.DataFrame, kind: str) -> pd.Series:
    """Our forecast minus NESO's, in net-demand sign, before the baseline is removed."""
    if kind == "surprise":
        return w["net_q50"] - w["net_neso"]
    return w["wind_neso"] - w["wind_q50"]


def trailing_baseline(w: pd.DataFrame, gap: pd.Series, days: int = BASELINE_DAYS) -> pd.Series:
    """Mean gap over the previous `days` issue days, per lead day.

    NESO's wind forecast sits well above metered wind outturn on average (about 1.5 GW in
    late 2026; it appears not to include curtailment), so the raw gap has a standing
    offset that says nothing about tomorrow. The baseline uses only gaps from EARLIER
    issue times. A gap is a difference of two forecasts, both known when issued, so no
    outcome is involved.
    """
    d = pd.DataFrame({"lead_day": w["lead_day"], "day": w["issue_time"].dt.floor("D"),
                      "gap": gap})
    daily = d.groupby(["lead_day", "day"])["gap"].mean().unstack("lead_day").sort_index()
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"))
    base = daily.rolling(days, min_periods=10).mean().shift(1)  # strictly earlier days
    long = base.stack(future_stack=True).rename("base").rename_axis(["day", "lead_day"])
    return d.join(long, on=["day", "lead_day"])["base"]


def surprise(w: pd.DataFrame, baseline: pd.Series | None = None) -> pd.Series:
    """Our net demand forecast minus NESO's (national demand forecast minus wind forecast),
    both as they stood at the issue time, minus the trailing 30-day mean of that gap. MW.
    Exists only where NESO publishes both (its half-hourly demand forecast reaches about
    28 h ahead)."""
    gap = raw_gap(w, "surprise")
    return gap - (trailing_baseline(w, gap) if baseline is None else baseline)


def surprise_wind(w: pd.DataFrame, baseline: pd.Series | None = None) -> pd.Series:
    """NESO's wind forecast minus ours (positive = we see less wind = tighter), minus the
    trailing 30-day mean of that gap. MW. NESO's wind forecast reaches about 3 days."""
    gap = raw_gap(w, "surprise_wind")
    return gap - (trailing_baseline(w, gap) if baseline is None else baseline)


def live_baseline(archive: pd.DataFrame, kind: str, issue_time: pd.Timestamp,
                  days: int = BASELINE_DAYS) -> dict[int, float]:
    """Baseline per lead day for a live run, from archive gaps issued in the last `days`
    days before `issue_time`."""
    a = archive[(archive["issue_time"] < issue_time.floor("D"))
                & (archive["issue_time"] >= issue_time.floor("D") - pd.Timedelta(days=days))]
    gap = raw_gap(a, kind)
    return {int(k): float(v) for k, v in gap.groupby(a["lead_day"]).mean().dropna().items()}


def revision(w: pd.DataFrame) -> pd.Series:
    """Change in our net demand forecast for the same half hour since the previous
    day's issue (lead L now minus lead L + 1 yesterday). MW. Lead days 1 to 6."""
    prev = w[["valid_time", "lead_day", "net_q50"]].copy()
    prev["lead_day"] = prev["lead_day"] - 1  # yesterday's lead L+1 lines up with today's L
    m = w[["valid_time", "lead_day"]].merge(
        prev.rename(columns={"net_q50": "prev"}), on=["valid_time", "lead_day"], how="left")
    return pd.Series(w["net_q50"].to_numpy() - m["prev"].to_numpy(), index=w.index)


def tightness(w: pd.DataFrame, outturn: pd.DataFrame, window_days: int = 45) -> pd.Series:
    """Forecast net demand as a percentile (0 to 1) of net demand outturn for the same
    half hour of day over the same season in earlier data: all outturn published before
    the issue time and within +/- `window_days` of the valid day-of-year.

    With under three years of history this is a short climatology (ERA5 will extend it).
    """
    o = outturn.dropna(subset=["net_mw"]).copy()
    o["hh"] = o["valid_time"].dt.hour * 2 + o["valid_time"].dt.minute // 30
    o["doy"] = o["valid_time"].dt.day_of_year
    out = pd.Series(np.nan, index=w.index, dtype=float)
    hh = w["valid_time"].dt.hour * 2 + w["valid_time"].dt.minute // 30
    by_hh = {h: g for h, g in o.groupby("hh")}
    # Group by (issue day, hh): all rows in a group share the same history cut-off.
    grp = w.assign(hh=hh).groupby([w["issue_time"], hh])
    for (issue, h), g in grp:
        ref = by_hh.get(h)
        if ref is None:
            continue
        ref = ref[ref["avail_net"] <= issue]
        if len(ref) < 60:
            continue
        doy = g["valid_time"].dt.day_of_year.to_numpy()
        rd = ref["doy"].to_numpy()
        rv = ref["net_mw"].to_numpy()
        for i, (ix, v) in enumerate(zip(g.index, g["net_q50"].to_numpy(), strict=True)):
            d = np.abs(rd - doy[i])
            sel = rv[np.minimum(d, 366 - d) <= window_days]
            if len(sel) >= 30 and np.isfinite(v):
                out.loc[ix] = float((sel < v).mean())
    return out


def compute_all(fc: pd.DataFrame, outturn: pd.DataFrame) -> pd.DataFrame:
    w = wide(fc)
    w["surprise"] = surprise(w)
    w["surprise_wind"] = surprise_wind(w)
    w["revision"] = revision(w)
    w["tightness"] = tightness(w, outturn)
    return w
