"""BARRA2, the Australian regional reanalysis of the Bureau of Meteorology.

Two stores: BARRA-R2 (AUS-11, 0.11 deg, about 12 km, level 9) and BARRA-C2
(AUST-04, 0.04 deg, about 4.4 km, convection-permitting, level 10). Regular
lat/lon grids, one netCDF file per variable and month, from the anonymous AWS
Open Data mirror ``s3://bom-opendata-climate/BARRA2`` (same tree as NCI project
ob53; NCI THREDDS gives about 0.5 MB/s per connection, AWS about 10 MB/s).

- ``1hr/point``: 2D fields, and ta, ua, va, hus, zg, wa on pressure levels
  (one source file per level, here one ``plev`` dimension).
- ``1hr/mean``: precipitation, radiation, cloud cover, surface fluxes.
- ``day/max``, ``day/min``: the published daily extremes.
- ``fx/point``: orog, sftlf (read with ``1hr/point``).

Means and daily values are stamped at the start of their interval (the source
stamps the middle; ``time_bnds`` gives the start).

The file list of a store (variable, version folder, months) comes from one
listing of the bucket, kept in ``$RECIPE_CACHE``.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import xarray as xr

BUCKET = "bom-opendata-climate"
BASE = f"https://{BUCKET}.s3.ap-southeast-2.amazonaws.com"
PRODUCT = {
    "barra-r2-v1": ("BARRA-R2", "AUS-11", "barra2_aus-11_0.11deg"),
    "barra-c2-v1": ("BARRA-C2", "AUST-04", "barra2_aust-04_0.04deg"),
}
PLEV = {
    "BARRA-R2": [1000, 925, 850, 700, 600, 500, 400, 300, 200],
    "BARRA-C2": [1000, 975, 950, 925, 900, 850, 800, 750, 700, 600, 500, 400, 300, 200],
}
VARS_3D = ["ta", "ua", "va", "hus", "zg", "wa"]
POINT_2D = [
    "tas", "huss", "hurs", "ps", "psl", "uas", "vas", "sfcWind", "ts",
    "prw", "clivi", "clwvi", "zmla",
]  # fmt: skip
MEAN_1H = [
    "pr", "prc", "prsn", "clt", "cll", "clm", "clh", "rsds", "rsdsdir", "rlds",
    "rsus", "rlus", "rsdt", "rsut", "rlut", "hfls", "hfss", "evspsbl", "evspsblpot",
]  # fmt: skip
GROUPS = {
    "1hr/point": ("1hr", POINT_2D),
    "1hr/mean": ("1hr", MEAN_1H),
    "day/max": ("day", ["tasmax", "sfcWindmax", "wsgsmax", "prhmax"]),
    "day/min": ("day", ["tasmin"]),
}
FX = ["orog", "sftlf"]
# BARRA-R2 prsn 1993-09 .. 2001 has no cell_methods; stamped at :30 like the
# other months, which say "time: mean (interval: 1 hour)"
UNMARKED = {("prsn", "1hr/mean"): "time: mean (interval: 1 hour)"}
# the source cell_methods of each group must say this (last "time:" entry)
METHOD = {"1hr/point": "point", "1hr/mean": "mean", "day/max": "maximum",
          "day/min": "minimum"}  # fmt: skip
_LOCK = threading.Lock()


def _product(store: dict[str, Any]) -> tuple[str, str, str]:
    return PRODUCT[store["name"]]


def _prefix(store: dict[str, Any]) -> str:
    product, domain, _ = _product(store)
    return (
        f"BARRA2/output/reanalysis/{domain}/BOM/ERA5/historical/hres/{product}/v1"
    )


def _source_vars(group: str, store: dict[str, Any]) -> list[str]:
    """Source variables (one folder each) of *group*."""
    names = list(GROUPS[group][1])
    if group == "1hr/point":
        product = _product(store)[0]
        names += [f"{v}{p}" for v in VARS_3D for p in PLEV[product]]
    return names


def index(store: dict[str, Any]) -> dict[str, Any]:
    """``{freq: {var: {"version": ..., "files": {YYYYMM or "": name}}}}``.

    Listed once from the bucket (anonymous), newest version folder per variable.
    """
    cache = Path(os.environ.get("RECIPE_CACHE", ".")) / "barra2"
    path = cache / f"{store['name']}.json"
    with _LOCK:
        if path.exists():
            return json.loads(path.read_text())
        import s3fs

        fs = s3fs.S3FileSystem(anon=True, client_kwargs={"region_name": "ap-southeast-2"})
        out: dict[str, Any] = {}
        wanted = {"fx": FX}
        for group, (freq, _) in GROUPS.items():
            wanted.setdefault(freq, []).extend(_source_vars(group, store))
        for freq, names in wanted.items():
            for var in names:
                try:
                    versions = sorted(fs.ls(f"{BUCKET}/{_prefix(store)}/{freq}/{var}"))
                except FileNotFoundError:
                    continue  # not in this product (BARRA-C2 has no prc)
                for version in reversed(versions):
                    names_ = [p.rsplit("/", 1)[1] for p in fs.ls(version)]
                    if names_:
                        break
                else:
                    continue
                files = {
                    ("" if freq == "fx" else n.rsplit("_", 1)[1][:6]): n
                    for n in names_
                    if n.endswith(".nc")
                }
                out.setdefault(freq, {})[var] = {
                    "version": version.rsplit("/", 1)[1],
                    "files": files,
                }
        cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
        return out


def _url(store: dict[str, Any], freq: str, var: str, month: str) -> str | None:
    info = index(store)[freq].get(var)
    if info is None:
        return None
    name = info["files"].get(month)
    if name is None:
        return None
    return f"{BASE}/{_prefix(store)}/{freq}/{var}/{info['version']}/{name}"


def _months(start: datetime, end: datetime) -> list[str]:
    year, month = start.year, start.month
    out = []
    while datetime(year, month, 1) < end:
        out.append(f"{year:04d}{month:02d}")
        year, month = year + month // 12, month % 12 + 1
    return out


def files(
    group: str, start: datetime, end: datetime, store: dict[str, Any]
) -> list[str]:
    """One file per variable (and pressure level) and month; fx with 1hr/point.

    Months missing in the mirror are left out (the runner fills them with NaN).
    """
    freq = GROUPS[group][0]
    out = []
    for var in _source_vars(group, store):
        for month in _months(start, end):
            url = _url(store, freq, var, month)
            if url:
                out.append(url)
    if group == "1hr/point":
        out += [u for u in (_url(store, "fx", v, "") for v in FX) if u]
    return out


def _split(name: str) -> tuple[str, int | None]:
    """``ta850`` -> (``ta``, 850); ``tas`` -> (``tas``, None)."""
    for var in VARS_3D:
        rest = name[len(var) :]
        if name.startswith(var) and rest.isdigit():
            return var, int(rest)
    return name, None


def _open(path: str, times: np.ndarray | None, group: str) -> xr.DataArray:
    """One file as float32 on (time, lat, lon) or (lat, lon), stamped at the start."""
    import numpy as np
    import xarray as xr

    with xr.open_dataset(path, engine="netcdf4", decode_timedelta=False) as ds:
        name = Path(path).name.split("_", 1)[0]
        da = ds[name]
        if "time" in da.dims:
            methods = da.attrs.get("cell_methods", "")
            if not methods and (name, group) in UNMARKED:
                methods = UNMARKED[name, group]
            last = methods.rsplit("time:", 1)[-1] if "time:" in methods else "point"
            # BARRA-C2 pressure levels say only "pressure: point": instantaneous
            if not last.strip().startswith(METHOD[group]):
                raise ValueError(f"{name}: cell_methods {da.attrs.get('cell_methods')!r}")
            if group != "1hr/point":
                if "time_bnds" in ds:
                    start = ds["time_bnds"].values[:, 0].astype("datetime64[ns]")
                else:  # evspsbl, prsn: stamped in the middle (:30) without bounds
                    unit = "h" if group.startswith("1hr") else "D"
                    start = da.indexes["time"].floor(unit).values.astype("datetime64[ns]")
                da = da.assign_coords(time=start)
            else:
                da = da.assign_coords(time=da["time"].values.astype("datetime64[ns]"))
            if times is not None:
                da = da.sel(time=da["time"].isin(times))
        da = da.drop_vars([c for c in da.coords if c not in ("time", "lat", "lon")])
        return da.astype(np.float32).load()


def _attrs(da: xr.DataArray, original: str, source_grid: str) -> dict[str, Any]:
    keep = ("standard_name", "long_name", "units")
    attrs = {k: str(da.attrs[k]).strip() for k in keep if k in da.attrs}
    attrs["original_name"] = original
    attrs["source_grid"] = source_grid
    return attrs


def open_files(
    paths: list[str],
    group: str,
    times: np.ndarray | None = None,
    store: dict[str, Any] | None = None,
) -> xr.Dataset:
    """The variables of *paths*: 2D and pressure-level fields; fx without time."""
    import numpy as np
    import xarray as xr

    assert store is not None
    source_grid = _product(store)[2]
    product = _product(store)[0]
    if times is not None:
        times = np.asarray(times, dtype="datetime64[ns]")
    by_name: dict[str, list[str]] = {}
    for p in paths:
        by_name.setdefault(Path(p).name.split("_", 1)[0], []).append(p)
    fields: dict[str, xr.DataArray] = {}
    levels: dict[str, dict[int, xr.DataArray]] = {}
    for name, var_paths in by_name.items():
        parts = [_open(p, None if name in FX else times, group) for p in sorted(var_paths)]
        parts = [p for p in parts if "time" not in p.dims or p.sizes["time"]]
        if not parts:
            continue
        da = xr.concat(parts, dim="time") if len(parts) > 1 else parts[0]
        var, plev = _split(name)
        if plev is None:
            da.attrs = _attrs(da, name, source_grid)
            fields[name] = da.rename(name)
        else:
            da.attrs = _attrs(da, var, source_grid)
            levels.setdefault(var, {})[plev] = da
    for var, by_level in levels.items():
        wanted = PLEV[product]
        sample = next(iter(by_level.values()))
        stack = [
            by_level[p] if p in by_level else xr.full_like(sample, np.nan)
            for p in wanted
        ]
        da = xr.concat(stack, dim="plev").transpose("time", "plev", "lat", "lon")
        da = da.assign_coords(
            plev=(
                "plev",
                np.array(wanted, dtype="float64") * 100.0,
                {"standard_name": "air_pressure", "long_name": "pressure",
                 "units": "Pa", "axis": "Z", "positive": "down"},
            )
        )  # fmt: skip
        da.attrs = {**sample.attrs, "original_name": f"{var}<hPa> ({var}1000 ...)"}
        fields[var] = da.rename(var)
    ds = xr.Dataset(fields)
    for name in ds.data_vars:
        ds[name].encoding = {}
    return ds.transpose(*[d for d in ("time", "plev", "lat", "lon") if d in ds.dims])
