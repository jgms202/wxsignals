"""Small HTTP helper: retries with backoff and an optional on-disk cache."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import requests

USER_AGENT = "wxsignals-poc/0.1 (research)"
_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


class SourceError(RuntimeError):
    """A data source failed after retries, or returned something unusable."""


def _cache_path(cache_dir: Path, url: str, params: dict[str, Any] | None) -> Path:
    key = hashlib.sha256((url + json.dumps(params or {}, sort_keys=True)).encode()).hexdigest()
    return cache_dir / f"{key[:32]}.json"


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    cache_dir: Path | None = None,
    retries: int = 5,
    timeout: float = 60.0,
    backoff: float = 2.0,
) -> Any:
    """GET a JSON document. Cache only when the caller knows the answer is immutable."""
    if cache_dir is not None:
        p = _cache_path(cache_dir, url, params)
        if p.exists():
            return json.loads(p.read_text())
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = _session.get(url, params=params, timeout=timeout)
            if r.status_code == 429 or r.status_code >= 500:
                raise SourceError(f"HTTP {r.status_code} from {url}: {r.text[:200]}")
            if r.status_code >= 400:
                # Client errors are not retried: the request itself is wrong.
                raise ValueError(f"HTTP {r.status_code} from {url}: {r.text[:300]}")
            out = r.json()
            if cache_dir is not None:
                cache_dir.mkdir(parents=True, exist_ok=True)
                _cache_path(cache_dir, url, params).write_text(json.dumps(out))
            return out
        except ValueError:
            raise
        except (requests.RequestException, SourceError) as e:
            last = e
            time.sleep(min(60.0, backoff ** (attempt + 1)))
    raise SourceError(f"{url} failed after {retries} tries: {last}")
