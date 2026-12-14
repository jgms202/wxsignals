"""Wind: empirical fleet power curve (isotonic) from weighted 100 m wind speed to outturn.

Fitted on the best-estimate weather (lead 0) over a rolling window, so the curve
follows capacity growth without needing a capacity series. Two curves are fitted in
turn (offshore speed, then the onshore speed on the residual), which is crude but
transparent. Curtailment is not modelled: outturn is after curtailment, so the
curve flattens early at high wind.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression


class FleetPowerCurve:
    def __init__(self, rounds: int = 3) -> None:
        self.rounds = rounds
        self.off = IsotonicRegression(out_of_bounds="clip")
        self.on = IsotonicRegression(out_of_bounds="clip")

    def fit(self, ws_off: pd.Series, ws_on: pd.Series, y: pd.Series) -> FleetPowerCurve:
        a, b, t = (np.asarray(v, dtype=float) for v in (ws_off, ws_on, y))
        on_part = np.zeros_like(t)
        for _ in range(self.rounds):  # backfitting of an additive monotone model
            self.off.fit(a, t - on_part)
            off_part = self.off.predict(a)
            self.on.fit(b, t - off_part)
            on_part = self.on.predict(b)
        return self

    def predict(self, ws_off: pd.Series, ws_on: pd.Series) -> np.ndarray:
        p = self.off.predict(np.asarray(ws_off, dtype=float)) + self.on.predict(
            np.asarray(ws_on, dtype=float))
        return np.clip(p, 0.0, None)
