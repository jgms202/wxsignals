from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from wxsignals.sources import elexon, http, openmeteo, pvlive

D = date(2024, 12, 1)


def _check(df: pd.DataFrame, n: int) -> None:
    assert len(df) == n
    assert df["valid_time"].is_monotonic_increasing and df["valid_time"].is_unique
    assert str(df["valid_time"].dt.tz) == "UTC"
    assert df["available_at"].notna().all()


def test_demand_outturn(fake_get):
    df = elexon.demand_outturn(D, D, get=fake_get("elexon_demand_outturn.json"))
    _check(df, 48)
    assert df["indo_mw"].between(15000, 50000).all()
    assert (df["available_at"] > df["valid_time"]).all()


def test_wind_outturn(fake_get):
    df = elexon.wind_outturn(D, D, get=fake_get("elexon_fuelhh_wind.json"))
    _check(df, 48)
    assert df["wind_mw"].between(0, 30000).all()


def test_neso_forecasts_are_published_before_asof(fake_get):
    asof = datetime(2024, 12, 1, tzinfo=UTC)
    dem = elexon.neso_demand_forecast_asof(asof, get=fake_get("elexon_ndf_asof.json"))
    wnd = elexon.neso_wind_forecast_asof(asof, get=fake_get("elexon_windfor_asof.json"))
    for df in (dem, wnd):
        assert len(df) > 20
        assert (df["available_at"] <= pd.Timestamp(asof)).all()
    assert dem["valid_time"].max() >= pd.Timestamp("2024-12-01T23:30Z")


def test_prices(fake_get):
    mid = elexon.market_index(D, D, get=fake_get("elexon_mid.json"))
    sp = elexon.system_prices(D, D, get=fake_get("elexon_system_prices.json"))
    _check(mid, 48)
    _check(sp, 48)
    assert (mid["available_at"] == mid["valid_time"] + pd.Timedelta(minutes=30)).all()


def test_chunking_respects_api_limits(fake_get):
    get = fake_get("elexon_fuelhh_wind.json")
    elexon.wind_outturn(date(2024, 1, 1), date(2024, 1, 20), get=get)
    assert len(get.calls) == 3  # 7-day limit


def test_pvlive_period_start(fake_get):
    df = pvlive.gb_solar(D, D, get=fake_get("pvlive_gsp0.json"))
    _check(df, 48)
    assert df["valid_time"].iloc[0] == pd.Timestamp("2024-12-01T00:00Z")
    night = df[df["valid_time"].dt.hour < 5]
    assert (night["solar_mw"] == 0).all()


def test_openmeteo_previous_runs(fake_get):
    pts = [{"name": "London", "lat": 51.51, "lon": -0.13},
           {"name": "Birmingham", "lat": 52.48, "lon": -1.90}]
    df = openmeteo.previous_runs(pts, "temperature_2m", D, date(2024, 12, 2),
                                 lead_days=(0, 1, 2),
                                 get=fake_get("openmeteo_previous_runs.json"))
    assert len(df) == 2 * 48 * 3
    assert set(df["lead_day"]) == {0, 1, 2}
    assert df["value"].between(-30, 45).all()


def test_openmeteo_rejects_long_leads():
    with pytest.raises(ValueError):
        openmeteo.previous_runs([{"name": "x", "lat": 0, "lon": 0}], "temperature_2m", D, D,
                                lead_days=(8,))


def test_http_cache_and_no_retry_on_4xx(tmp_path, monkeypatch):
    class R:
        def __init__(self, code: int) -> None:
            self.status_code, self.text = code, "x"

        def json(self):
            return {"ok": True}
    n = {"calls": 0}

    def fake(url, params=None, timeout=0):
        n["calls"] += 1
        return R(200)
    monkeypatch.setattr(http._session, "get", fake)
    assert http.get_json("http://a", {"q": 1}, cache_dir=tmp_path) == {"ok": True}
    assert http.get_json("http://a", {"q": 1}, cache_dir=tmp_path) == {"ok": True}
    assert n["calls"] == 1
    monkeypatch.setattr(http._session, "get", lambda *a, **k: R(400))
    with pytest.raises(ValueError):
        http.get_json("http://b")
