from __future__ import annotations

import numpy as np
import pandas as pd

from wxsignals import config
from wxsignals.features.solar_geometry import clearsky_ghi, downscale_step_mean
from wxsignals.live import nwp_live


def test_clearsky_is_zero_at_night_and_peaks_near_noon():
    t = pd.date_range("2026-06-21", periods=48, freq="30min", tz="UTC")
    g = clearsky_ghi(t, 52.0, -1.0)
    assert g[:4].max() == 0 and 700 < g.max() < 1000
    assert 10 <= t[g.argmax()].hour <= 13


def test_downscale_keeps_step_means():
    end = pd.date_range("2026-06-21 03:00", "2026-06-22 00:00", freq="3h", tz="UTC")
    mean = np.array([0, 60, 380, 620, 540, 250, 20, 0], dtype=float)
    d = downscale_step_mean(end, mean, 52.0, -1.0)
    back = d.groupby(np.arange(len(d)) // 6).mean().to_numpy()
    assert np.allclose(back[1:6], mean[1:6], rtol=0.02)
    assert d.max() > mean.max()  # the midday peak is restored


def _samples(cfg: dict) -> pd.DataFrame:
    run = pd.Timestamp("2026-12-14T00:00Z")
    rows = []
    for p in nwp_live.all_points(cfg):
        for step in range(0, 49, 3):
            for prm, v in (("2t", 280.0), ("100u", 6.0), ("100v", 8.0), ("tcc", 0.5),
                           ("ssrd", step * 3600 * 50.0)):
                rows.append((run, step, prm, 0, p["name"], v))
    df = pd.DataFrame(rows, columns=["run_time", "step_h", "param", "member", "point", "value"])
    df["valid_time"] = df["run_time"] + pd.to_timedelta(df["step_h"], unit="h")
    df["available_at"] = run + pd.Timedelta(hours=8)
    df["model"] = "ifs-oper"
    return df


def test_live_features_and_lead_days():
    cfg = config.load()
    feat = nwp_live.features_from_samples(_samples(cfg), cfg)
    assert np.allclose(feat["ws100_off"].dropna(), 10.0)
    assert np.allclose(feat["t2m_pop"].dropna(), 280.0 - 273.15)
    assert not nwp_live.sanity(feat)
    issue = pd.Timestamp("2026-12-14T09:10Z")
    rows = nwp_live.live_rows(feat, issue)
    assert rows["valid_time"].min() == pd.Timestamp("2026-12-14T09:30Z")
    lead = rows.set_index("valid_time")["lead_day"]
    assert lead[pd.Timestamp("2026-12-14T12:00Z")] == 1
    assert lead[pd.Timestamp("2026-12-15T12:00Z")] == 2
    assert (rows["available_at_nwp"] <= rows["issue_time"]).all()


def test_sanity_flags_bad_weather():
    cfg = config.load()
    s = _samples(cfg)
    s.loc[s["param"] == "2t", "value"] = 400.0
    assert nwp_live.sanity(nwp_live.features_from_samples(s, cfg))


def test_a_logged_run_is_not_logged_twice(tmp_path):
    import pandas as pd

    from wxsignals.live.run_forecast import already_logged, write_status

    run = pd.Timestamp("2026-12-14T12:00Z")
    assert not already_logged(tmp_path, run, "ifs")
    write_status(tmp_path, run=run.isoformat(), model="ifs", status="ok")
    assert already_logged(tmp_path, run, "ifs")
    assert not already_logged(tmp_path, run, "aifs-single")
    assert not already_logged(tmp_path, run + pd.Timedelta(hours=12), "ifs")
