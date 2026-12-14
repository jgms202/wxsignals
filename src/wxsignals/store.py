"""Parquet tables partitioned by month (hive style), read with DuckDB."""
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pandas as pd

from .config import data_dir


def table_path(name: str, root: Path | None = None) -> Path:
    return (root or data_dir()) / name


def write_table(name: str, df: pd.DataFrame, time_col: str, root: Path | None = None,
                key: list[str] | None = None) -> Path:
    """Write `df` into its month partitions.

    Without `key`, each month present in `df` is replaced. With `key`, rows are
    merged into the existing month (new rows win on a key clash), so a short
    incremental update does not drop the rest of the month.
    """
    base = table_path(name, root)
    if df.empty:
        return base
    months = df[time_col].dt.tz_convert("UTC").dt.strftime("%Y-%m")
    for month, part in df.groupby(months):
        d = base / f"month={month}"
        f = d / "part.parquet"
        if key and f.exists():
            old = pd.read_parquet(f)
            part = pd.concat([old, part], ignore_index=True).drop_duplicates(key, keep="last")
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        part.sort_values(key or [time_col]).to_parquet(f, index=False)
    return base


def read_table(name: str, where: str | None = None, root: Path | None = None) -> pd.DataFrame:
    base = table_path(name, root)
    if not base.exists():
        raise FileNotFoundError(f"table {name} not found at {base}; run `make backfill`")
    files = f"{base}/*/part.parquet"
    q = f"select * exclude (month) from read_parquet('{files}', hive_partitioning=true)"
    if where:
        q += f" where {where}"
    df = duckdb.connect().execute(q).df()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            s = df[c]
            df[c] = (s.dt.tz_localize("UTC") if s.dt.tz is None else s.dt.tz_convert("UTC"))
            df[c] = df[c].astype("datetime64[ns, UTC]")
    return df
