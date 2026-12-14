from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def fake_get() -> Callable[[str], Callable[..., Any]]:
    """Return a stand-in for http.get_json that serves a saved fixture and records calls."""
    def make(name: str) -> Callable[..., Any]:
        payload = json.loads((FIX / name).read_text())
        calls: list[tuple[str, dict[str, Any]]] = []

        def get(url: str, params: dict[str, Any] | None = None, **_: Any) -> Any:
            calls.append((url, params or {}))
            return payload
        get.calls = calls  # type: ignore[attr-defined]
        return get
    return make
