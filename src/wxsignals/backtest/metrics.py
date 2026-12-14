"""Backtest statistics."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (float(mid - half), float(mid + half))


def association(signal: pd.Series, target: pd.Series) -> dict[str, float]:
    """Pearson, Spearman and directional hit rate (with Wilson 95% interval)."""
    ok = signal.notna() & target.notna()
    s, t = signal[ok].to_numpy(float), target[ok].to_numpy(float)
    n = len(s)
    if n < 30:
        return {"n": n}
    nz = (s != 0) & (t != 0)
    k = int((np.sign(s[nz]) == np.sign(t[nz])).sum())
    lo, hi = wilson(k, int(nz.sum()))
    pr = stats.pearsonr(s, t)
    sr = stats.spearmanr(s, t)
    return {"n": n, "pearson": float(pr.statistic), "pearson_p": float(pr.pvalue),
            "spearman": float(sr.statistic), "spearman_p": float(sr.pvalue),
            "hit_rate": k / max(1, int(nz.sum())), "hit_lo": lo, "hit_hi": hi}


def max_drawdown(cum: np.ndarray) -> float:
    if len(cum) == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return float((peak - cum).max())


def pnl_stats(daily: pd.Series) -> dict[str, float]:
    d = daily.dropna().to_numpy(float)
    if len(d) < 10:
        return {"days": len(d)}
    sd = d.std(ddof=1)
    return {"days": len(d), "total_gbp": float(d.sum()),
            "sharpe": float(d.mean() / sd * np.sqrt(365)) if sd > 0 else 0.0,
            "max_drawdown_gbp": max_drawdown(np.cumsum(d)),
            "day_hit_rate": float((d > 0).mean())}
