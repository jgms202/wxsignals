"""ENTSO-E Transparency Platform (phase 2, not implemented).

Internal use only: ENTSO-E and power exchange price series must not be republished.
Only derived statistics (correlations, hit rates) may appear on the site.
"""
from __future__ import annotations


def day_ahead_prices(*_: object, **__: object) -> None:
    raise NotImplementedError("ENTSO-E is phase 2. Needs ENTSOE_TOKEN; see PLAN.md.")
