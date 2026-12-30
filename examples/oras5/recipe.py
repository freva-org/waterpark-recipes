"""ORAS5: the ocean and sea-ice reanalysis of ECMWF, five ensemble members.

Monthly means 1979-01 .. 2018-12 on the native tripolar grid ORCA025 (about
0.25 deg, 75 depth levels), one netCDF file per variable, member and month, as
ICDC (University of Hamburg) distributes them. One store per member.

The grid is flattened to a list of T cells: the periodic halo (first and last
column), the land row at the south and the duplicated half of the north fold
are left out. The corners of a T cell are the four F points around it.

Vectors along the grid axes (wind stress on U/V points, ice velocity on T
points) are moved to T points and rotated to east/north with the angles of
NEMO's ``geo2ocean``. Rotating the grid-axis currents this way gives the
east/north currents that ECMWF ships (rms difference 1e-6 of 0.1 m/s).
"""

# Example: the real recipe of recipes/oras5, with comments. A test keeps the
# code identical to recipes/oras5/recipe.py (comments aside).
#
# What this example shows beyond examples/cmorph-cdr:
#   - store=: one recipe, five stores (members); the member comes from the name
#   - times=: read only the time steps the runner asks for
#   - fixed fields (no time dimension) go to the fx/point group
#   - grid() and cell_area() for a grid that is not plain lat/lon (ORCA025)
#   - vectors rotated from the grid axes to east/north
#
# wiki: https://github.com/freva-org/waterpark-recipes/wiki/Recipe-examples
#       https://github.com/freva-org/waterpark-recipes/wiki/The-recipe-toml-file

from __future__ import annotations

import os
import threading
import warnings
from collections.abc import Callable
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import xarray as xr

# Local files, read in place (no download). An environment variable lets
# someone with a copy elsewhere run the recipe without changing it.
ROOT = Path(os.environ.get("ORAS5_ROOT", "/pool/data/ICDC/ocean_syntheses/oras5/ORCA025"))
MESH = "mesh/mesh_mask.nc"
BATHY = "mesh/bathy_meter.nc"
SOURCE_GRID = "orca025_t"
NX, FOLD = 1442, 1019  # columns with halo; the row on the north fold (T pivot)

# One table for all renames: source name -> CMIP name, factor, units and
# standard_name. Keeping this in data, not in code, makes the review easy.
# source name: (grid file suffix, name, factor, units, standard_name, long_name)
SCALAR = {
    "votemper": ("grid_T", "thetao", 1.0, "degC", "sea_water_potential_temperature",
                 "sea water potential temperature"),
    "vosaline": ("grid_T", "so", 1.0, "0.001", "sea_water_salinity", "sea water salinity"),
    "vozocrte": ("grid_T", "uo", 1.0, "m s-1", "eastward_sea_water_velocity",
                 "eastward sea water velocity"),
    "vomecrtn": ("grid_T", "vo", 1.0, "m s-1", "northward_sea_water_velocity",
                 "northward sea water velocity"),
    "sosstsst": ("grid_T", "tos", 1.0, "degC", "sea_surface_temperature",
                 "sea surface temperature"),
    "sosaline": ("grid_T", "sos", 1.0, "0.001", "sea_surface_salinity",
                 "sea surface salinity"),
    "sossheig": ("grid_T", "zos", 1.0, "m", "sea_surface_height_above_geoid",
                 "sea surface height above geoid"),
    "sohefldo": ("grid_T", "hfds", 1.0, "W m-2", "surface_downward_heat_flux_in_sea_water",
                 "net downward heat flux at the sea surface"),
    "sowaflup": ("grid_T", "wfo", -1.0, "kg m-2 s-1", "water_flux_into_sea_water",
                 "net water flux into sea water"),
    "so20chgt": ("grid_T", "t20d", 1.0, "m",
                 "depth_of_isosurface_of_sea_water_potential_temperature",
                 "depth of the 20 degC isotherm"),
    "somxl010": ("grid_T", "somxl010", 1.0, "m",
                 "ocean_mixed_layer_thickness_defined_by_sigma_theta",
                 "mixed layer depth (density criterion 0.01 kg m-3)"),
    "sohtc300": ("grid_T", "sohtc300", 1.0, "J m-2",
                 "integral_wrt_depth_of_sea_water_potential_temperature_expressed_as_heat_content",
                 "ocean heat content of the upper 300 m"),
    "sohtc700": ("grid_T", "sohtc700", 1.0, "J m-2",
                 "integral_wrt_depth_of_sea_water_potential_temperature_expressed_as_heat_content",
                 "ocean heat content of the upper 700 m"),
    "sohtcbtm": ("grid_T", "sohtcbtm", 1.0, "J m-2",
                 "integral_wrt_depth_of_sea_water_potential_temperature_expressed_as_heat_content",
                 "ocean heat content of the full depth"),
    "ileadfra": ("icemod", "siconc", 100.0, "%", "sea_ice_area_fraction",
                 "sea ice area fraction"),
    "iicethic": ("icemod", "sithick", 1.0, "m", "sea_ice_thickness", "sea ice thickness"),
}  # fmt: skip
# pairs along the grid axes: (i source, j source, i point, j point, east, north, attrs)
VECTOR = {
    ("sozotaux", "sometauy"): ("grid_U", "grid_V", "tauuo", "tauvo", "N m-2",
                               "surface_downward_eastward_stress",
                               "surface_downward_northward_stress", "wind stress"),
    ("iicevelu", "iicevelv"): ("icemod", "icemod", "siu", "siv", "m s-1",
                               "eastward_sea_ice_velocity", "northward_sea_ice_velocity",
                               "sea ice velocity"),
}  # fmt: skip
_LOCK = threading.Lock()


# recipe.toml has one [[store]] per member; the runner passes that table as
# store= to files() and open_files().
def _member(store: dict[str, Any] | None) -> str:
    """``opa0`` .. ``opa4`` from the store name ``oras5-opa0``."""
    assert store is not None
    return str(store["name"]).split("-")[1]


def _months(start: datetime, end: datetime) -> list[str]:
    months, y, m = [], start.year, start.month
    while datetime(y, m, 1) < end:
        months.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def _sources() -> dict[str, str]:
    out = {name: v[0] for name, v in SCALAR.items()}
    for (i, j), v in VECTOR.items():
        out[i], out[j] = v[0], v[1]
    return out


# store= is optional in the signature: the runner passes it if files() takes it.
# wiki: The-recipe-toml-file#7-store-what-ends-up-on-the-hub
def files(
    group: str, start: datetime, end: datetime, store: dict[str, Any] | None = None
) -> list[str]:
    """One file per variable and month; the mesh files with the first month."""
    member = _member(store)
    out = [
        str(ROOT / var / member / f"{var}_ORAS5_1m_{month}_{suffix}_02.nc")
        for month in _months(start, end)
        for var, suffix in _sources().items()
    ]
    return out + [str(ROOT / MESH), str(ROOT / BATHY)]


@cache
def _mesh() -> dict[str, np.ndarray]:
    """Kept cells, rotation angles, corners and areas from the mesh file."""
    import numpy as np
    import xarray as xr

    with _LOCK, xr.open_dataset(ROOT / MESH) as m:
        g = {k: m[k].isel(t=0).values.astype("float64") for k in (
            "glamt", "gphit", "glamv", "gphiv", "glamf", "gphif", "e1t", "e2t")}  # fmt: skip
        g["tmask"] = m["tmask"].isel(t=0).values.astype(bool)
    rad = np.pi / 180
    # cos/sin of the angle of the grid j-axis to north at T points (geo2ocean)
    t = np.tan(np.pi / 4 - g["gphit"] * rad / 2)
    xn, yn = -2 * np.cos(g["glamt"] * rad) * t, -2 * np.sin(g["glamt"] * rad) * t
    tv = np.tan(np.pi / 4 - g["gphiv"] * rad / 2)
    xv, yv = 2 * np.cos(g["glamv"] * rad) * tv, 2 * np.sin(g["glamv"] * rad) * tv
    dx, dy = xv - np.roll(xv, 1, axis=0), yv - np.roll(yv, 1, axis=0)
    nv = np.maximum(np.sqrt((xn**2 + yn**2) * (dx**2 + dy**2)), 1e-14)
    cos, sin = (xn * dx + yn * dy) / nv, (xn * dy - yn * dx) / nv
    # kept T cells: rows 1..FOLD, columns 1..NX-2; on the fold only the first half
    jj, ii = np.meshgrid(np.arange(1, FOLD + 1), np.arange(1, NX - 1), indexing="ij")
    keep = (jj < FOLD) | (ii <= NX // 2)
    j, i = jj[keep], ii[keep]
    corners = [(j - 1, i - 1), (j - 1, i), (j, i), (j, i - 1)]
    lon = np.stack([g["glamf"][c] for c in corners], axis=-1)
    lat = np.stack([g["gphif"][c] for c in corners], axis=-1)
    # near the northern grid poles some land cells collapse to a line (fewer
    # than three distinct corners): conservative remapping cannot use them
    key = np.where(np.abs(lat) >= 90 - 1e-9, 0.0, np.round(lon % 360, 12)) * 1e3
    key = key + np.round(lat, 12)
    distinct = 1 + (np.diff(np.sort(key, axis=-1), axis=-1) != 0).sum(axis=-1)
    flat = distinct < 3
    if g["tmask"][0][j[flat], i[flat]].any():
        raise ValueError("ORCA mesh: degenerate ocean cell")
    j, i, lon, lat = j[~flat], i[~flat], lon[~flat], lat[~flat]
    return {
        "j": j, "i": i, "cos": cos, "sin": sin,
        "clon": g["glamt"][j, i] * rad, "clat": g["gphit"][j, i] * rad,
        "vlon": lon * rad, "vlat": lat * rad,
        "area": g["e1t"][j, i] * g["e2t"][j, i],
        "sea": g["tmask"][0][j, i],
    }  # fmt: skip


def _read(path: str, var: str) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """(time, [depth,] y, x) float32, the month starts, and the depths if 3D."""
    import xarray as xr

    with _LOCK, xr.open_dataset(path) as ds:
        da = ds[var]
        depth = next((ds[d].values for d in da.dims if d.startswith("depth")), None)
        start = ds["time_counter"].values.astype("datetime64[M]").astype("datetime64[ns]")
        return da.values.astype("float32"), start, depth


def _to_t(u: np.ndarray, v: np.ndarray, at_t: bool) -> tuple[np.ndarray, np.ndarray]:
    """U and V point values to T points: mean of the valid neighbours."""
    import numpy as np

    if at_t:
        return u, v
    with warnings.catch_warnings():  # all-land pairs: NaN, as they should be
        warnings.simplefilter("ignore", RuntimeWarning)
        ut = np.nanmean(np.stack([u, np.roll(u, 1, axis=-1)]), axis=0)
        vt = np.nanmean(np.stack([v, np.roll(v, 1, axis=-2)]), axis=0)
    return ut, vt


def _cells(a: np.ndarray) -> np.ndarray:
    g = _mesh()
    return a[..., g["j"], g["i"]]


def _attrs(name: str, units: str, standard: str, long: str, original: str) -> dict[str, str]:
    return {"units": units, "standard_name": standard, "long_name": long,
            "original_name": original, "source_grid": SOURCE_GRID}  # fmt: skip


# times= is the array of time steps the runner needs from these files; use it
# to read less. store= as in files().
def open_files(
    paths: list[str],
    group: str,
    times: np.ndarray | None = None,
    store: dict[str, Any] | None = None,
) -> xr.Dataset:
    """All variables of *paths* on (time, [depth,] cell); fx fields without time."""
    import numpy as np
    import xarray as xr

    by_var: dict[str, list[str]] = {}
    for p in sorted(paths):
        by_var.setdefault(Path(p).name.split("_", 1)[0], []).append(p)
    fields: dict[str, xr.DataArray] = {}
    depth: np.ndarray | None = None

    def series(var: str) -> tuple[np.ndarray, np.ndarray]:
        nonlocal depth
        parts = [_read(p, var) for p in by_var[var]]
        if parts[0][2] is not None:
            depth = parts[0][2]
        return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def put(name: str, data: np.ndarray, start: np.ndarray, attrs: dict[str, str]) -> None:
        dims = ("time", "depth", "cell") if data.ndim == 3 else ("time", "cell")
        da = xr.DataArray(data.astype("float32"), dims=dims, coords={"time": start})
        da.attrs = attrs
        fields[name] = da

    g = _mesh()
    for var, (_, name, factor, units, standard, long) in SCALAR.items():
        if var in by_var:
            data, start = series(var)
            put(name, _cells(data) * factor, start, _attrs(name, units, standard, long, var))
    for (iv, jv), (pi, _, east, north, units, se, sn, long) in VECTOR.items():
        if iv not in by_var:
            continue
        (u, start), (v, _) = series(iv), series(jv)
        u, v = _to_t(u, v, at_t=pi != "grid_U")
        cos, sin = g["cos"], g["sin"]
        e, n = u * cos - v * sin, v * cos + u * sin
        orig = f"{iv}, {jv} (rotated to east/north)"
        put(east, _cells(e), start, _attrs(east, units, se, f"eastward {long}", orig))
        put(north, _cells(n), start, _attrs(north, units, sn, f"northward {long}", orig))
    # Variables with a time dimension go to mon/mean, those without (deptho,
    # sftof below) to fx/point.
    ds = xr.Dataset(fields)
    if times is not None and "time" in ds.dims:
        ds = ds.sel(time=ds["time"].isin(np.asarray(times, dtype="datetime64[ns]")))
    if depth is not None:
        ds = ds.assign_coords(depth=("depth", depth.astype("float64"), {
            "standard_name": "depth", "long_name": "depth of T levels", "units": "m",
            "axis": "Z", "positive": "down"}))  # fmt: skip
    # Fixed fields: sea floor depth, and the sea fraction in % that
    # check_weight = "sftof" in recipe.toml uses for the mean check.
    if any(Path(p).name == "bathy_meter.nc" for p in paths):
        with _LOCK, xr.open_dataset(ROOT / BATHY) as b:
            bathy = b["Bathymetry"].values.astype("float64")
        deptho = np.where(g["sea"], _cells(bathy), np.nan)
        ds["deptho"] = xr.DataArray(deptho.astype("float32"), dims="cell", attrs=_attrs(
            "deptho", "m", "sea_floor_depth_below_geoid", "sea floor depth", "Bathymetry"))
        ds["sftof"] = xr.DataArray((g["sea"] * 100.0).astype("float32"), dims="cell",
            attrs=_attrs("sftof", "%", "sea_area_fraction", "sea area fraction",
                         "tmask (surface level)"))  # fmt: skip
    for name in ds.data_vars:
        ds[name].encoding = {}
    return ds


# Needed because ORCA025 is a curvilinear ocean grid: the runner cannot work
# out the cells from 1-D lat/lon. Return cell centres and corners (dim "cell").
def grid(group: str, sample: xr.Dataset, fetch: Callable[[str], str]) -> xr.Dataset:
    """T cell centres and their four F-point corners (radians), dim ``cell``."""
    import xarray as xr

    g = _mesh()
    return xr.Dataset({
        "clon": ("cell", g["clon"]), "clat": ("cell", g["clat"]),
        "clon_vertices": (("cell", "nv"), g["vlon"]),
        "clat_vertices": (("cell", "nv"), g["vlat"]),
    })  # fmt: skip


# The true area of each source cell, for the area-weighted checks. Without
# this function the runner uses the cosine of the latitude (regular grids).
def cell_area(group: str, sample: xr.Dataset, fetch: Callable[[str], str]) -> xr.DataArray:
    """Areas of the T cells (e1t * e2t) from the mesh file."""
    import xarray as xr

    return xr.DataArray(_mesh()["area"], dims="cell")
