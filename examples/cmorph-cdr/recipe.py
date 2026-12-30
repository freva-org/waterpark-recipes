"""CMORPH CDR v1.0 (bias-adjusted), NOAA NCEI / CPC.

Anonymous AWS mirror of NCEI (same tree and file names as NCEI ``access/``).
30 min on 8 km (0.0728 deg, 60S-60N) goes to ``30min/mean``; the daily files on
0.25 deg go to ``day/mean``.
"""

# Example: the real recipe of recipes/cmorph-cdr, with comments. A test keeps
# the code identical to recipes/cmorph-cdr/recipe.py (comments aside).
#
# A recipe.py has two jobs, and only these two:
#   files()       which source files hold a time range
#   open_files()  open them as one dataset with standard names and units
# Everything after that (new grid, levels, compression, upload) is the same for
# every dataset and is done by the runner.
#
# wiki: https://github.com/freva-org/waterpark-recipes/wiki/Adding-a-dataset
#       https://github.com/freva-org/waterpark-recipes/wiki/Recipe-examples

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

# Heavy modules (xarray, numpy) are imported inside the functions, so that
# `just check` can read this file quickly without them.
if TYPE_CHECKING:
    import xarray as xr

# Settings that are not code go into constants at the top.
BASE = "https://noaa-cdr-precip-cmorph-pds.s3.amazonaws.com/data"
# mm/hr (30 min) and mm/day (daily) to kg m-2 s-1
FACTOR = {"30min/mean": 1 / 3600, "day/mean": 1 / 86400}
# Recorded on every variable as "source_grid".
SOURCE_GRID = {
    "30min/mean": "cmorph_8km_60S-60N",
    "day/mean": "cmorph_0.25deg_60S-60N",
}


def _steps(start: datetime, end: datetime, step: timedelta) -> list[datetime]:
    # Helpers start with "_": the runner only calls files() and open_files().
    first = start.replace(minute=0, second=0, microsecond=0)
    if step == timedelta(days=1):
        first = first.replace(hour=0)
    out = []
    while first < end:  # end is not included
        out.append(first)
        first += step
    return out


def files(group: str, start: datetime, end: datetime) -> list[str]:
    """One file per hour (steps HH:00 and HH:30) or per day."""
    # group is one of [[store]] groups in recipe.toml, e.g. "30min/mean".
    # Return URLs (or local paths), sorted by time. The runner downloads them.
    if group == "30min/mean":
        # One hourly file holds the two half hours HH:00 and HH:30.
        return [
            f"{BASE}/30min/8km/{h:%Y/%m/%d}/CMORPH_V1.0_ADJ_8km-30min_{h:%Y%m%d%H}.nc"
            for h in _steps(start, end, timedelta(hours=1))
        ]
    return [
        f"{BASE}/daily/0.25deg/{d:%Y/%m}/CMORPH_V1.0_ADJ_0.25deg-DLY_00Z_{d:%Y%m%d}.nc"
        for d in _steps(start, end, timedelta(days=1))
    ]


def open_files(paths: list[str], group: str) -> xr.Dataset:
    """``cmorph`` as ``pr`` in kg m-2 s-1, float32, on (time, lat, lon)."""
    # paths are local files: what files() returned, already downloaded.
    import numpy as np
    import xarray as xr

    raw = xr.open_mfdataset(
        paths,
        engine="netcdf4",
        combine="nested",
        concat_dim="time",
        data_vars="minimal",
        coords="minimal",
        compat="override",
        chunks={"time": 1, "lat": -1, "lon": -1},
        decode_timedelta=False,
    )
    # CMIP name and unit: precipitation is a rate in kg m-2 s-1, as float32.
    pr = (raw["cmorph"] * np.float32(FACTOR[group])).astype("float32").rename("pr")
    # These attributes are needed on every variable; original_name keeps the
    # source name, so users can find it in the provider's documentation.
    pr.attrs = {
        "units": "kg m-2 s-1",
        "long_name": "Precipitation",
        "original_name": "cmorph",
        "standard_name": "precipitation_flux",
        "source_grid": SOURCE_GRID[group],
    }
    pr.encoding = {}  # drop the source file's compression settings
    # Bounds are not needed: the runner works out the cells of a regular grid.
    ds = xr.Dataset({"pr": pr}).drop_vars(
        ["lat_bounds", "lon_bounds", "time_bounds"], errors="ignore"
    )
    # CMORPH stamps each step at its start already, as Waterpark wants for means.
    ds = ds.assign_coords(time=ds["time"].values.astype("datetime64[ns]"))
    ds.attrs = {"source_product_version": raw.attrs.get("product_version", "")}
    # A regular grid with 1-D lat and lon: no grid() or cell_area() needed.
    return ds.transpose("time", "lat", "lon")
