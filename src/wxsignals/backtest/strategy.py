"""Paper strategy: hold a position in the (system price - MID price) spread.

Position (MW) = clip(signal / scale, -1, 1) x position limit, set at issue time for
each half hour. Positive position = long delivery: buy at the MID price, be cashed
out at the system price. P&L per half hour = position x (system - MID) x 0.5 h,
minus cost x |position| x 0.5 h. Scale, limit and cost are fixed in config.yaml
before any result was seen; nothing here is fitted.

Caveat: MID is a volume-weighted index of trades close to delivery, not a price
that could be dealt at our issue time. This is a test of information, not of an
executable strategy.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .metrics import pnl_stats


def positions(signal: pd.Series, scale: float, limit_mw: float) -> pd.Series:
    return (signal / scale).clip(-1, 1) * limit_mw


def run(df: pd.DataFrame, signal_col: str, scale: float, limit_mw: float, cost: float
        ) -> pd.DataFrame:
    """df needs valid_time, spread and the signal. Returns per-period position and pnl."""
    pos = positions(df[signal_col], scale, limit_mw)
    gross = pos * df["spread"] * 0.5
    costs = cost * pos.abs() * 0.5
    out = pd.DataFrame({"valid_time": df["valid_time"], "position": pos,
                        "pnl": gross - costs, "gross": gross})
    return out[df[signal_col].notna() & df["spread"].notna()]


def daily(pnl: pd.DataFrame) -> pd.Series:
    return pnl.groupby(pnl["valid_time"].dt.floor("D"))["pnl"].sum()


def turnover(pnl: pd.DataFrame, limit_mw: float) -> float:
    """Mean absolute change in position per half hour, as a fraction of the limit."""
    p = pnl.sort_values("valid_time")["position"]
    return float(p.diff().abs().mean() / limit_mw)


def shuffled_baseline(df: pd.DataFrame, signal_col: str, scale: float, limit_mw: float,
                      cost: float, n: int, seed: int = 0) -> dict[str, object]:
    """Zero-skill baseline: permute whole days of the signal against days of the spread.

    Keeps the signal's intraday shape and size distribution, breaks its link to the
    market. Returns the distribution of total P&L and Sharpe, and the daily cumulative
    5/50/95% envelope for the equity chart.
    """
    d = df[df[signal_col].notna() & df["spread"].notna()].copy()
    d["day"] = d["valid_time"].dt.floor("D")
    d["hh"] = d["valid_time"].dt.hour * 2 + d["valid_time"].dt.minute // 30
    sig = d.pivot_table(index="day", columns="hh", values=signal_col)
    spr = d.pivot_table(index="day", columns="hh", values="spread").reindex(sig.index)
    s = sig.to_numpy(float)
    x = spr.to_numpy(float)
    rng = np.random.default_rng(seed)
    totals, sharpes, cums = [], [], []
    for _ in range(n):
        ps = np.clip(s[rng.permutation(len(s))] / scale, -1, 1) * limit_mw
        pnl = np.nansum(ps * x * 0.5 - cost * np.abs(ps) * 0.5, axis=1)
        totals.append(pnl.sum())
        sd = pnl.std(ddof=1)
        sharpes.append(pnl.mean() / sd * np.sqrt(365) if sd > 0 else 0.0)
        cums.append(np.cumsum(pnl))
    c = np.array(cums)
    return {"totals": np.array(totals), "sharpes": np.array(sharpes), "days": sig.index,
            "p05": np.percentile(c, 5, axis=0), "p50": np.percentile(c, 50, axis=0),
            "p95": np.percentile(c, 95, axis=0)}


def summarise(df: pd.DataFrame, signal_col: str, scale: float, limit_mw: float, cost: float,
              n_shuffles: int) -> tuple[dict[str, object], pd.Series, dict[str, object]]:
    pnl = run(df, signal_col, scale, limit_mw, cost)
    dly = daily(pnl)
    st: dict[str, object] = dict(pnl_stats(dly))
    if len(pnl):
        st["turnover"] = turnover(pnl, limit_mw)
        st["gross_gbp"] = float(pnl["gross"].sum())
    base = shuffled_baseline(df, signal_col, scale, limit_mw, cost, n_shuffles)
    if "total_gbp" in st:
        tot = np.asarray(base["totals"])
        st["shuffle_p_value"] = float((tot >= float(st["total_gbp"])).mean())  # type: ignore[arg-type]
        st["shuffle_total_p50"] = float(np.median(tot))
        st["shuffle_total_p95"] = float(np.percentile(tot, 95))
        st["shuffle_sharpe_p95"] = float(np.percentile(np.asarray(base["sharpes"]), 95))
    return st, dly, base
