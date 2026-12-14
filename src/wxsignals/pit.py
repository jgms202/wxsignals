"""Point-in-time guards. All training and backtest rows go through these."""
from __future__ import annotations

from collections.abc import Sequence

import pandas as pd


class LookaheadError(AssertionError):
    """An input was published after the forecast that uses it was issued."""


def assert_point_in_time(
    df: pd.DataFrame, issue_col: str = "issue_time",
    available_cols: Sequence[str] | None = None,
) -> None:
    """Raise if any `available_at*` column is later than `issue_time` on any row."""
    cols = list(available_cols) if available_cols is not None else [
        c for c in df.columns if c.startswith("available_at")]
    if not cols:
        raise LookaheadError("no available_at columns: cannot prove the frame is point in time")
    for c in cols:
        bad = df[c].notna() & (df[c] > df[issue_col])
        if bad.any():
            row = df.loc[bad].iloc[0]
            raise LookaheadError(
                f"{int(bad.sum())} rows use {c} after {issue_col}; "
                f"first: {c}={row[c]}, {issue_col}={row[issue_col]}")


def join_available(
    left: pd.DataFrame, right: pd.DataFrame, on: str | Sequence[str], suffix: str,
    issue_col: str = "issue_time",
) -> pd.DataFrame:
    """Left-join `right` and blank any value not yet published at `issue_time`.

    `right` must have an `available_at` column. It is kept as `available_at_<suffix>`,
    set to NaT where the value was dropped, so the result passes `assert_point_in_time`.
    """
    if "available_at" not in right.columns:
        raise LookaheadError("right frame has no available_at column")
    keys = [on] if isinstance(on, str) else list(on)
    r = right.rename(columns={"available_at": f"available_at_{suffix}"})
    out = left.merge(r, on=keys, how="left")
    a = f"available_at_{suffix}"
    late = out[a].notna() & (out[a] > out[issue_col])
    value_cols = [c for c in r.columns if c not in keys]
    out.loc[late, value_cols] = pd.NA
    return out
