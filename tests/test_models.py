from __future__ import annotations

import numpy as np
import pandas as pd

from wxsignals.backtest import metrics, strategy
from wxsignals.models.postprocess import QuantileMap, emos_fit, rolling_linear_bias
from wxsignals.models.solar import SolarEfficiency
from wxsignals.models.wind import FleetPowerCurve
from wxsignals.signals import definitions as sig


def test_power_curve_is_monotone_and_recovers_shape():
    rng = np.random.default_rng(0)
    a, b = rng.uniform(0, 25, 4000), rng.uniform(0, 20, 4000)
    y = 9000 * np.clip(a / 13, 0, 1) ** 3 + 6000 * np.clip(b / 11, 0, 1) ** 3
    pc = FleetPowerCurve().fit(pd.Series(a), pd.Series(b), pd.Series(y + rng.normal(0, 200, 4000)))
    grid = pd.Series(np.linspace(0, 25, 50))
    p = pc.predict(grid, pd.Series(np.full(50, 8.0)))
    assert (np.diff(p) >= -1e-6).all()
    assert abs(pc.predict(pd.Series([13.0]), pd.Series([11.0]))[0] - 15000) < 1200


def test_solar_efficiency():
    n = 48 * 60
    hh = pd.Series(np.tile(np.arange(48), 60))
    month = pd.Series(np.full(n, 6))
    ghi = pd.Series(np.clip(800 * np.sin((hh - 10) / 28 * np.pi), 0, None))
    cap = pd.Series(np.full(n, 18000.0))
    y = ghi / 1000 * cap * 0.7
    m = SolarEfficiency().fit(ghi, cap, month, hh, y)
    p = m.predict(ghi, cap, month, hh)
    assert np.allclose(p[ghi > 50], y[ghi > 50], rtol=0.02)


def _daily_frame(n_days: int, lead: int, bias: float) -> pd.DataFrame:
    t = pd.date_range("2025-01-01", periods=n_days, freq="D", tz="UTC")
    rng = np.random.default_rng(1)
    y = 30000 + rng.normal(0, 500, n_days)
    return pd.DataFrame({"valid_time": t, "lead_day": lead, "hh": 0, "y": y, "raw": y + bias})


def test_rolling_bias_removes_bias_and_is_causal():
    df = _daily_frame(120, lead=2, bias=1500.0)
    c = rolling_linear_bias(df, "raw", "y", window_days=30, min_days=10)
    assert abs((c - df["y"]).iloc[40:].mean()) < 200
    # Causality: changing an outcome must not change corrections on or before day + lead - 1.
    df2 = df.copy()
    df2.loc[60, "y"] += 50000
    c2 = rolling_linear_bias(df2, "raw", "y", window_days=30, min_days=10)
    assert np.allclose(c.iloc[:62], c2.iloc[:62])
    assert not np.allclose(c.iloc[62:70], c2.iloc[62:70])


def test_quantile_map_and_emos():
    rng = np.random.default_rng(2)
    obs = rng.gamma(2.0, 2000, 5000)
    f = obs * 0.8 + 300
    q = QuantileMap().fit(pd.Series(f), pd.Series(obs)).transform(pd.Series(f))
    assert abs(q.mean() - obs.mean()) < 60
    mean = rng.normal(0, 3, 3000)
    spread = rng.uniform(0.5, 2, 3000)
    y = 1.0 + mean + rng.normal(0, 1, 3000) * spread * 1.5
    a, b, c, d = emos_fit(mean, spread, y)
    assert abs(a - 1) < 0.2 and abs(b - 1) < 0.1 and d > 1.2


def test_metrics_and_strategy():
    assert metrics.wilson(50, 100)[0] < 0.5 < metrics.wilson(50, 100)[1]
    assert metrics.max_drawdown(np.array([1.0, 3.0, 2.0, 0.5, 4.0])) == 2.5
    t = pd.date_range("2025-01-01", periods=48 * 40, freq="30min", tz="UTC")
    rng = np.random.default_rng(3)
    s = pd.Series(rng.normal(0, 1000, len(t)))
    df = pd.DataFrame({"valid_time": t, "sig": s, "spread": s / 100 + rng.normal(0, 5, len(t))})
    st, dly, base = strategy.summarise(df, "sig", 2000, 10, 1.0, 200)
    assert st["total_gbp"] > st["shuffle_total_p95"] and st["shuffle_p_value"] < 0.05
    noise = df.assign(sig=rng.normal(0, 1000, len(t)))
    st0, _, _ = strategy.summarise(noise, "sig", 2000, 10, 1.0, 200)
    assert st0["shuffle_p_value"] > 0.01  # no skill should not look significant
    assert strategy.positions(pd.Series([1e9, -1e9]), 2000, 10).tolist() == [10, -10]


def test_revision_uses_previous_issue_only():
    v = pd.Timestamp("2025-03-10T12:00Z")
    w = pd.DataFrame({
        "issue_time": [pd.Timestamp("2025-03-10T00:00Z"), pd.Timestamp("2025-03-09T00:00Z")],
        "valid_time": [v, v], "lead_day": [1, 2], "net_q50": [30000.0, 29000.0]})
    r = sig.revision(w)
    assert r.iloc[0] == 1000.0 and np.isnan(r.iloc[1])
