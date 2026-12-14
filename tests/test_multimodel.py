"""Multi-model board: blend, league table and the written brief."""
from __future__ import annotations

import numpy as np
import pandas as pd

from wxsignals import multimodel
from wxsignals.export import desk


def _fc(models: dict[str, float], days: int = 5) -> pd.DataFrame:
    """Archive rows where each model's error is a constant offset."""
    t = pd.date_range("2026-11-01", periods=48 * days, freq="30min", tz="UTC")
    rows = []
    for m, off in models.items():
        for tgt in ("wind", "demand"):
            y = 10_000 + 1_000 * np.sin(np.arange(len(t)) / 7)
            rows.append(pd.DataFrame({
                "model": m, "issue_time": t.floor("D"), "valid_time": t, "lead_day": 1,
                "hh": t.hour * 2 + t.minute // 30, "src": "archive", "target": tgt, "y": y,
                "raw": y + off, "bias": y + off / 2, "t2m_pop": 5.0}))
    return pd.concat(rows, ignore_index=True)


def test_blend_is_the_mean_and_needs_most_models():
    fc = _fc({"a": 100.0, "b": 300.0, "c": -100.0})
    b = multimodel.blend(fc, 3)
    w = b[b["target"] == "wind"]
    assert np.allclose(w["raw"] - w["y"], 100.0)
    assert set(b["model"]) == {"blend"}
    assert multimodel.blend(fc[fc["model"] == "a"], 3).empty


def test_league_ranks_models_on_shared_half_hours():
    fc = _fc({"a": 100.0, "b": 300.0})
    # Model b is missing the last day: those half hours must not count for model a either.
    last = fc["valid_time"] >= pd.Timestamp("2026-11-05", tz="UTC")
    fc = fc[~((fc["model"] == "b") & last)]
    lg = multimodel.league(fc, pd.Timestamp("2026-11-06", tz="UTC"), windows=(30,))
    w = lg[lg["target"] == "wind"].set_index("model")
    assert w.loc["a", "n"] == w.loc["b", "n"] == 48 * 4
    assert np.isclose(w.loc["a", "mae_raw"], 100) and np.isclose(w.loc["b", "mae_bias"], 150)
    assert np.isclose(w.loc["b", "bias_mean"], 300)


def test_brief_states_level_change_and_agreement():
    labels = {"a": "A", "b": "B", "blend": "Blend"}
    days = []
    for i, (net, wind_a, wind_b) in enumerate([(25_000, 9_000, 9_500), (31_000, 4_000, 9_000)]):
        days.append({
            "day": f"2026-12-{15 + i}", "wind_spread": abs(wind_a - wind_b),
            "wind_outlier": "a", "wind_outlier_side": "low",
            "by_model": {
                "a": {"net": net, "wind": wind_a}, "b": {"net": net, "wind": wind_b},
                "blend": {"net": net, "net_peak": net + 5_000, "wind": (wind_a + wind_b) / 2,
                          "demand": net + 6_000, "t2m": 3.0 - i, "d_net": 2_000 * i,
                          "d_wind": -1_500 * i, "d_demand": 500 * i}}})
    out = desk.brief(days, labels, [], pd.Timestamp("2026-12-14T09:00Z"))
    text = {x["tag"]: x["text"] for x in out}
    assert "Wed 16" in text["Level"] and "31.0 GW" in text["Level"]
    assert "+2.0 GW" in text["Change"] and "−1.5 GW" in text["Change"]
    assert "agree on wind to Tue 15" in text["Agreement"]
    assert "A the low outlier" in text["Agreement"]
    assert "Coldest day is Wed 16" in text["Temperature"]
    assert "Form" not in text  # no league rows given


def test_brief_says_so_when_there_is_no_earlier_snapshot():
    cell = {"net": 1.0, "net_peak": 2.0, "wind": 1.0}
    days = [{"day": "2026-12-15", "by_model": {"blend": cell}}]
    out = desk.brief(days, {"blend": "Blend"}, [], None)
    assert "No earlier snapshot" in next(x["text"] for x in out if x["tag"] == "Change")
