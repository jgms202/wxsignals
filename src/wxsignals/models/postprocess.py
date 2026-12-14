"""Statistical post-processing. Each function uses only pairs whose outcome was
published before the issue time of the forecast being corrected."""
from __future__ import annotations

import numpy as np
import pandas as pd


def rolling_linear_bias(df: pd.DataFrame, raw: str, obs: str, window_days: int = 45,
                        min_days: int = 14) -> pd.Series:
    """Rolling linear correction obs ~ a + b * raw, per (lead_day, half hour).

    For a forecast of half hour h on day D at lead L, the newest usable pair is the
    same half hour on day D - L (its outcome is out before the 00:00 issue on
    D - L + 1). So within each (lead, hh) group, ordered by day, statistics are
    shifted by L rows before use. Falls back to the raw value where history is short.
    """
    out = pd.Series(np.nan, index=df.index, dtype=float)
    for (lead, _hh), g in df.groupby(["lead_day", "hh"], sort=False):
        g = g.sort_values("valid_time")
        days = g["valid_time"].dt.floor("D")
        full = pd.date_range(days.min(), days.max(), freq="D")
        x = pd.Series(g[raw].to_numpy(float), index=days).reindex(full)
        y = pd.Series(g[obs].to_numpy(float), index=days).reindex(full)
        ok = x.notna() & y.notna()
        xm, ym = x.where(ok), y.where(ok)
        r = dict(window=window_days, min_periods=min_days)
        mx, my = xm.rolling(**r).mean(), ym.rolling(**r).mean()
        cov = (xm * ym).rolling(**r).mean() - mx * my
        var = (xm * xm).rolling(**r).mean() - mx * mx
        b = (cov / var.where(var > 1e-6)).clip(0.5, 1.5).fillna(1.0)
        a = my - b * mx
        a, b = a.shift(int(lead)), b.shift(int(lead))
        corr = (a + b * x).where(a.notna(), x)
        out.loc[g.index] = corr.reindex(days).to_numpy()
    return out


def recent_error(df: pd.DataFrame, fcst: str, obs: str, window_days: int) -> pd.Series:
    """Mean of (obs - forecast) over the last `window_days` usable days, per (lead_day,
    half hour). Same availability rule as `rolling_linear_bias`: shifted by L days.
    window_days = 1 gives the latest known error ("error persistence")."""
    out = pd.Series(np.nan, index=df.index, dtype=float)
    for (lead, _hh), g in df.groupby(["lead_day", "hh"], sort=False):
        g = g.sort_values("valid_time")
        days = g["valid_time"].dt.floor("D")
        full = pd.date_range(days.min(), days.max(), freq="D")
        e = pd.Series((g[obs] - g[fcst]).to_numpy(float), index=days).reindex(full)
        m = e.rolling(window_days, min_periods=max(1, window_days // 2)).mean().shift(int(lead))
        out.loc[g.index] = m.reindex(days).to_numpy()
    return out


class QuantileMap:
    """Empirical quantile mapping from forecast distribution to observed distribution."""

    def __init__(self, n: int = 101) -> None:
        self.q = np.linspace(0, 1, n)

    def fit(self, fcst: pd.Series, obs: pd.Series) -> QuantileMap:
        f, o = np.asarray(fcst, float), np.asarray(obs, float)
        ok = np.isfinite(f) & np.isfinite(o)
        self.fq = np.quantile(f[ok], self.q)
        self.oq = np.quantile(o[ok], self.q)
        return self

    def transform(self, fcst: pd.Series) -> np.ndarray:
        return np.interp(np.asarray(fcst, float), self.fq, self.oq)


def emos_fit(mean: np.ndarray, spread: np.ndarray, obs: np.ndarray) -> np.ndarray:
    """EMOS / non-homogeneous Gaussian regression by minimum CRPS.

    N(a + b * mean, sqrt(c + d * spread^2)). Returns [a, b, c, d]. Used on real
    ensembles (the AWS sample and the live archive), not in the main backtest.
    """
    from scipy.optimize import minimize
    from scipy.stats import norm

    ok = np.isfinite(mean) & np.isfinite(spread) & np.isfinite(obs)
    m, s, y = mean[ok], spread[ok], obs[ok]
    scale = float(np.std(y)) or 1.0

    def crps(p: np.ndarray) -> float:
        mu = p[0] * scale + p[1] * m
        sig = np.sqrt(np.maximum(p[2] ** 2 * scale ** 2 + p[3] ** 2 * s ** 2, 1e-9))
        z = (y - mu) / sig
        return float(np.mean(sig * (z * (2 * norm.cdf(z) - 1) + 2 * norm.pdf(z)
                                    - 1 / np.sqrt(np.pi))))

    res = minimize(crps, x0=np.array([0.0, 1.0, 0.3, 1.0]), method="Nelder-Mead",
                   options={"maxiter": 2000, "xatol": 1e-4, "fatol": 1e-6})
    a, b, c, d = res.x
    return np.array([a * scale, b, (c * scale) ** 2, d ** 2])


def emos_quantiles(params: np.ndarray, mean: np.ndarray, spread: np.ndarray,
                   qs: list[float]) -> np.ndarray:
    from scipy.stats import norm

    mu = params[0] + params[1] * mean
    sig = np.sqrt(np.maximum(params[2] + params[3] * spread ** 2, 1e-9))
    return np.column_stack([mu + sig * norm.ppf(q) for q in qs])
