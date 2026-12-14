"""Load config.yaml once."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


@lru_cache
def load(path: str | None = None) -> dict[str, Any]:
    with open(path or ROOT / "config.yaml") as f:
        cfg: dict[str, Any] = yaml.safe_load(f)
    return cfg


def data_dir() -> Path:
    d = ROOT / load()["data_dir"]
    d.mkdir(parents=True, exist_ok=True)
    return d
