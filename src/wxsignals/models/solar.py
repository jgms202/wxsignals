"""Solar: radiation x installed capacity x learned efficiency.

Efficiency is the ratio of outturn to (GHI/1000 x capacity), learned per
(month, half hour) cell from the training window. That one table absorbs panel
tilt, the clear-sky geometry by time of day and season, and system losses.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


class SolarEfficiency:
    def fit(self, ghi: pd.Series, cap: pd.Series, month: pd.Series, hh: pd.Series,
            y: pd.Series) -> SolarEfficiency:
        x = np.asarray(ghi, float) / 1000.0 * np.asarray(cap, float)
        df = pd.DataFrame({"x": x, "y": np.asarray(y, float), "m": np.asarray(month),
                           "h": np.asarray(hh)})
        df = df[np.isfinite(df["x"]) & np.isfinite(df["y"])]
        g = df.groupby(["m", "h"])[["x", "y"]].sum()
        self.eff = (g["y"] / g["x"].where(g["x"] > 1.0)).clip(0, 1.5)
        gh = df.groupby("h")[["x", "y"]].sum()
        self.eff_h = (gh["y"] / gh["x"].where(gh["x"] > 1.0)).clip(0, 1.5)
        return self

    def predict(self, ghi: pd.Series, cap: pd.Series, month: pd.Series, hh: pd.Series
                ) -> np.ndarray:
        x = np.asarray(ghi, float) / 1000.0 * np.asarray(cap, float)
        key = pd.MultiIndex.from_arrays([np.asarray(month), np.asarray(hh)])
        e = self.eff.reindex(key).to_numpy()
        e = np.where(np.isfinite(e), e, self.eff_h.reindex(np.asarray(hh)).to_numpy())
        return np.nan_to_num(x * np.nan_to_num(e), nan=np.nan)
