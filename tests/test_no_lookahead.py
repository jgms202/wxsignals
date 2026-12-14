"""The hard constraint: no input may be published after the forecast that uses it."""
from __future__ import annotations

import pandas as pd
import pytest

from wxsignals import pit, store
from wxsignals.features import nwp


def _frame() -> pd.DataFrame:
    return pd.DataFrame({
        "issue_time": pd.to_datetime(["2025-01-02T00:00Z", "2025-01-02T00:00Z"]),
        "valid_time": pd.to_datetime(["2025-01-02T10:00Z", "2025-01-02T11:00Z"]),
    })


def test_clean_frame_passes():
    df = _frame()
    df["available_at_nwp"] = df["valid_time"] - pd.Timedelta(days=1)
    pit.assert_point_in_time(df)


def test_poisoned_frame_fails():
    df = _frame()
    df["available_at_nwp"] = df["valid_time"] - pd.Timedelta(days=1)
    df.loc[1, "available_at_nwp"] = pd.Timestamp("2025-01-02T00:30Z")  # 30 min too late
    with pytest.raises(pit.LookaheadError):
        pit.assert_point_in_time(df)


def test_frame_without_availability_fails():
    with pytest.raises(pit.LookaheadError):
        pit.assert_point_in_time(_frame())


def test_join_blanks_late_values():
    left = _frame()
    right = pd.DataFrame({
        "valid_time": left["valid_time"],
        "x": [1.0, 2.0],
        "available_at": pd.to_datetime(["2025-01-01T23:00Z", "2025-01-02T03:00Z"]),
    })
    out = pit.join_available(left, right, "valid_time", "x")
    assert out["x"].tolist()[0] == 1.0 and pd.isna(out["x"].iloc[1])
    pit.assert_point_in_time(out)


def test_issue_time_rule():
    df = pd.DataFrame({
        "valid_time": pd.to_datetime(["2025-01-05T00:00Z", "2025-01-05T23:00Z"] * 2),
        "lead_day": [1, 1, 7, 7],
    })
    out = nwp.add_issue_times(df)
    assert out["issue_time"].tolist()[:2] == [pd.Timestamp("2025-01-05T00:00Z")] * 2
    assert out["issue_time"].tolist()[2:] == [pd.Timestamp("2024-12-30T00:00Z")] * 2
    pit.assert_point_in_time(out[out["lead_day"] > 0])


def test_real_feature_store_is_point_in_time():
    """Scan the real store when it exists (after `make backfill`)."""
    try:
        df = store.read_table("nwp_features", "lead_day > 0")
    except FileNotFoundError:
        pytest.skip("no backfill yet")
    pit.assert_point_in_time(df)
    for name in ("neso_demand_forecast", "neso_wind_forecast"):
        f = store.read_table(name).rename(columns={"asof": "issue_time"})
        pit.assert_point_in_time(f)
