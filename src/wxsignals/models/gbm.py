"""Gradient boosting backend. Default is scikit-learn's histogram GBM (a LightGBM-style
algorithm with no native dependency, so results are the same on macOS and in CI).
Set `gbm_backend: lightgbm` in config.yaml to use LightGBM instead.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .. import config


def make(quantile: float | None = None, **kw: Any) -> Any:
    backend = config.load().get("gbm_backend", "sklearn")
    if backend == "lightgbm":
        import lightgbm as lgb

        lp: dict[str, Any] = dict(n_estimators=300, learning_rate=0.06, num_leaves=31,
                 subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
        lp.update(kw)
        if quantile is not None:
            return lgb.LGBMRegressor(objective="quantile", alpha=quantile, **lp)
        return lgb.LGBMRegressor(**lp)
    p: dict[str, Any] = dict(max_iter=250, learning_rate=0.07, max_leaf_nodes=31,
             min_samples_leaf=40, l2_regularization=1.0, random_state=0)
    p.update(kw)
    if quantile is not None:
        return HistGradientBoostingRegressor(loss="quantile", quantile=quantile, **p)
    return HistGradientBoostingRegressor(**p)


def fit_predict(model: Any, xtr: pd.DataFrame, ytr: pd.Series, xte: pd.DataFrame) -> np.ndarray:
    model.fit(xtr.to_numpy(dtype=float), ytr.to_numpy(dtype=float))
    return np.asarray(model.predict(xte.to_numpy(dtype=float)))
