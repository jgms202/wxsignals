"""ERA5 via the Copernicus CDS API. Used for long climatology only (see PLAN.md).

Needs CDSAPI_URL and CDSAPI_KEY in the environment (.env locally, Actions secrets in CI).
ERA5 is a reanalysis, not a forecast: never use it as a forecast input in the backtest.
"""
from __future__ import annotations

import os
from pathlib import Path

GB_AREA = [61, -11, 49, 3]  # N, W, S, E


def download_monthly(year: int, month: int, target: Path) -> Path:
    """Download hourly 2t, 100 m wind and ssrd for the GB box for one month (netCDF)."""
    if not os.environ.get("CDSAPI_KEY"):
        raise RuntimeError("CDSAPI_KEY is not set. Add it to .env; see .env.example.")
    import cdsapi

    client = cdsapi.Client(url=os.environ.get("CDSAPI_URL"), key=os.environ["CDSAPI_KEY"])
    client.retrieve(
        "reanalysis-era5-single-levels",
        {"product_type": ["reanalysis"],
         "variable": ["2m_temperature", "100m_u_component_of_wind",
                      "100m_v_component_of_wind", "surface_solar_radiation_downwards"],
         "year": [str(year)], "month": [f"{month:02d}"],
         "day": [f"{d:02d}" for d in range(1, 32)],
         "time": [f"{h:02d}:00" for h in range(24)],
         "area": GB_AREA, "data_format": "netcdf", "download_format": "unarchived"},
        str(target),
    )
    return target
