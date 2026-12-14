"""Parquet tables partitioned by month (hive style), read with DuckDB."""
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pandas as pd

from .config import data_dir


def table_path(name: str, root: Path | None = None) -> Path:
    return (root or data_dir()) / name


def write_table(name: str, df: pd.DataFrame, time_col: str, root: Path | None = None) -> Path:
    """Replace the months present in `df`. Other months are left alone."""
    base = table_path(name, root)
    months = df[time_col].dt.tz_convert("UTC").dt.strftime("%Y-%m")
    for month, part in df.groupby(months):
        d = base / f"month={month}"
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        part.to_parquet(d / "part.parquet", index=False)
    return base


def read_table(name: str, where: str | None = None, root: Path | None = None) -> pd.DataFrame:
    base = table_path(name, root)
    if not base.exists():
        raise FileNotFoundError(f"table {name} not found at {base}; run `make backfill`")
    q = f"select * exclude (month) from read_parquet('{base}/*/*.parquet', hive_partitioning=true)"
    if where:
        q += f" where {where}"
    df = duckdb.connect().execute(q).df()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            s = df[c]
            df[c] = (s.dt.tz_localize("UTC") if s.dt.tz is None else s.dt.tz_convert("UTC"))
            df[c] = df[c].astype("datetime64[ns, UTC]")
    return df
