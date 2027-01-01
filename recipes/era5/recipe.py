"""ERA5 and ERA5-Land from the GRIB files of the DKRZ data pool (/pool/data/ERA5).

Two stores:

- ``era5`` (E5): single levels on the reduced Gaussian grid N320 (542,080
  points), model levels (137) partly as spherical harmonics T639 (t, u, v, w,
  lnsp, z) and partly on N320 (q, clouds). Finest level 8.
- ``era5-land`` (EL): single levels on the octahedral grid O1280 (6,599,680
  points, land only: sea points are missing). Finest level 10.

Groups:

- ``1hr/point``: analyses (and instantaneous forecast fields such as CAPE). For
  ERA5 also 3D fields on 30 geometric heights above mean sea level (``HEIGHTS``),
  interpolated from the model levels:

  1. spherical harmonics to the N320 points with ducc0 (ECMWF coefficients times
     sqrt(4 pi) times (-1)^m; checked against ``cdo sp2gp,linear``: 1.5e-5 K),
  2. full-level pressure and geometric height from T, q, lnsp and the surface
     geopotential, as in the IFS (alpha = ln 2 at the top level),
  3. linear interpolation in height (pressure: in ln p). Between the lowest
     model level (about 10 m above ground) and the ground the 2 m and 10 m
     fields and the surface pressure close the gap; clouds keep the value of the
     lowest level. Below the ground: NaN.

- ``1hr/mean``: hourly accumulations of the forecasts as rates, stamped at the
  start of the hour (the pool stamps the end).
- ``day/mean``, ``mon/mean``: the pool's own daily and monthly files (1D, 1M),
  made by DKRZ with cdo from the hourly ones: instantaneous fields are the mean
  of 00-23 UTC; accumulated fields are the sum of 01 UTC to 00 UTC of the next
  day, as rates here. ERA5 3D fields: the daily and monthly model-level means
  interpolated to the heights (not the mean of the hourly height fields).
- ``fx/point`` (ERA5): orography and land fraction.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    import numpy as np
    import xarray as xr

POOL = "/pool/data/ERA5"
HOUR = timedelta(hours=1)
G = 9.80665
RD, RV = 287.0597, 461.5250  # IFS gas constants
R_EARTH = 6371229.0  # IFS (geometric height from geopotential)
EPS = RV / RD - 1.0
# geometric heights above mean sea level (m)
HEIGHTS = (
    [10, 50, 100, 200, 300, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000, 3500, 4000]
    + list(range(5000, 16001, 1000))
    + [18000, 20000, 25000]
)
T_MAX = 639  # spectral truncation of the ERA5 model levels


class Var(NamedTuple):
    """An output variable: name, factor, units, standard_name, long_name."""

    name: str
    factor: float
    units: str
    standard_name: str
    long_name: str


class Par(NamedTuple):
    """One pool parameter: level (sf, ml), type (an, fc), number, kind, output."""

    lev: str
    type: str
    par: int
    kind: str  # inst | acc (accumulated: a sum over the step, given as a rate)
    out: Var | None  # None: only needed to derive others


def _v(name: str, factor: float, units: str, std: str, long: str) -> Var:
    return Var(name, factor, units, std, long)


COVER = _v("sftlf", 1, "%", "land_area_fraction", "Part of the cell covered by ERA5-Land land points")

# ERA5 single levels, 1hr/point (and the instantaneous fields of day/mean, mon/mean)
E5_POINT = [
    Par("sf", "an", 134, "inst", _v("ps", 1, "Pa", "surface_air_pressure", "Surface air pressure")),
    Par("sf", "an", 151, "inst", _v("psl", 1, "Pa", "air_pressure_at_mean_sea_level", "Sea level pressure")),
    Par("sf", "an", 167, "inst", _v("tas", 1, "K", "air_temperature", "Near-surface (2 m) air temperature")),
    Par("sf", "an", 168, "inst", _v("tdps", 1, "K", "dew_point_temperature", "2 m dew point temperature")),
    Par("sf", "an", 235, "inst", _v("ts", 1, "K", "surface_temperature", "Skin temperature")),
    Par("sf", "an", 165, "inst", _v("uas", 1, "m s-1", "eastward_wind", "Eastward near-surface (10 m) wind")),
    Par("sf", "an", 166, "inst", _v("vas", 1, "m s-1", "northward_wind", "Northward near-surface (10 m) wind")),
    Par("sf", "an", 502, "inst", _v("ua100m", 1, "m s-1", "eastward_wind", "Eastward wind at 100 m")),
    Par("sf", "an", 503, "inst", _v("va100m", 1, "m s-1", "northward_wind", "Northward wind at 100 m")),
    Par("sf", "an", 164, "inst", _v("clt", 100, "%", "cloud_area_fraction", "Total cloud cover")),
    Par("sf", "an", 137, "inst", _v("prw", 1, "kg m-2", "atmosphere_mass_content_of_water_vapor", "Total column water vapour")),
    Par("sf", "fc", 59, "inst", _v("cape", 1, "J kg-1", "atmosphere_convective_available_potential_energy_wrt_surface", "Convective available potential energy")),
]
# accumulated over the step (1 h, or 1 day in the 1D/1M files); factor applied
# to the sum, then divided by the length of the step
E5_MEAN = [
    Par("sf", "fc", 228, "acc", _v("pr", 1000, "kg m-2 s-1", "precipitation_flux", "Precipitation")),
    Par("sf", "fc", 144, "acc", _v("prsn", 1000, "kg m-2 s-1", "snowfall_flux", "Snowfall flux")),
    Par("sf", "fc", 169, "acc", _v("rsds", 1, "W m-2", "surface_downwelling_shortwave_flux_in_air", "Surface downwelling shortwave radiation")),
    Par("sf", "fc", 175, "acc", _v("rlds", 1, "W m-2", "surface_downwelling_longwave_flux_in_air", "Surface downwelling longwave radiation")),
    Par("sf", "fc", 212, "acc", _v("rsdt", 1, "W m-2", "toa_incoming_shortwave_flux", "TOA incident shortwave radiation")),
    Par("sf", "fc", 178, "acc", None),  # tsr, net SW at TOA: rsut = rsdt - tsr
    Par("sf", "fc", 179, "acc", _v("rlut", -1, "W m-2", "toa_outgoing_longwave_flux", "TOA outgoing longwave radiation")),
    Par("sf", "fc", 147, "acc", _v("hfls", -1, "W m-2", "surface_upward_latent_heat_flux", "Surface upward latent heat flux")),
    Par("sf", "fc", 146, "acc", _v("hfss", -1, "W m-2", "surface_upward_sensible_heat_flux", "Surface upward sensible heat flux")),
    Par("sf", "fc", 182, "acc", _v("evspsbl", -1000, "kg m-2 s-1", "water_evapotranspiration_flux", "Evaporation including sublimation and transpiration")),
    Par("sf", "fc", 180, "acc", _v("tauu", 1, "Pa", "surface_downward_eastward_stress", "Surface downward eastward wind stress")),
    Par("sf", "fc", 181, "acc", _v("tauv", 1, "Pa", "surface_downward_northward_stress", "Surface downward northward wind stress")),
]
E5_FX = [
    Par("sf", "an", 129, "inst", _v("orog", 1 / G, "m", "surface_altitude", "Surface altitude (surface geopotential / g)")),
    Par("sf", "an", 172, "inst", _v("sftlf", 100, "%", "land_area_fraction", "Land-sea mask")),
]
# model levels: the fields the heights need, and those interpolated
E5_ML = {
    130: "t", 131: "u", 132: "v", 133: "q", 135: "w", 152: "lnsp", 129: "z",
    246: "clwc", 247: "ciwc", 248: "cc",
}
OUT_3D = {
    "ta": _v("ta", 1, "K", "air_temperature", "Air temperature"),
    "ua": _v("ua", 1, "m s-1", "eastward_wind", "Eastward wind"),
    "va": _v("va", 1, "m s-1", "northward_wind", "Northward wind"),
    "wa": _v("wa", 1, "m s-1", "upward_air_velocity", "Upward air velocity (from the pressure velocity, hydrostatic)"),
    "hus": _v("hus", 1, "1", "specific_humidity", "Specific humidity"),
    "clw": _v("clw", 1, "1", "mass_fraction_of_cloud_liquid_water_in_air", "Specific cloud liquid water content"),
    "cli": _v("cli", 1, "1", "mass_fraction_of_cloud_ice_in_air", "Specific cloud ice water content"),
    "cl": _v("cl", 100, "%", "cloud_area_fraction_in_atmosphere_layer", "Cloud cover"),
    "pa": _v("pa", 1, "Pa", "air_pressure", "Air pressure"),
}
ORIGINAL_3D = {
    "ta": "t", "ua": "u", "va": "v", "wa": "w (omega), t, q", "hus": "q",
    "clw": "clwc", "cli": "ciwc", "cl": "cc", "pa": "lnsp, model level coefficients",
}

# ERA5-Land: 2 m, 10 m and surface pressure come with the forecasts (type fc)
EL_POINT = [
    Par("sf", "fc", 167, "inst", _v("tas", 1, "K", "air_temperature", "Near-surface (2 m) air temperature")),
    Par("sf", "fc", 168, "inst", _v("tdps", 1, "K", "dew_point_temperature", "2 m dew point temperature")),
    Par("sf", "fc", 134, "inst", _v("ps", 1, "Pa", "surface_air_pressure", "Surface air pressure")),
    Par("sf", "fc", 165, "inst", _v("uas", 1, "m s-1", "eastward_wind", "Eastward near-surface (10 m) wind")),
    Par("sf", "fc", 166, "inst", _v("vas", 1, "m s-1", "northward_wind", "Northward near-surface (10 m) wind")),
    Par("sf", "an", 235, "inst", _v("ts", 1, "K", "surface_temperature", "Skin temperature")),
    Par("sf", "an", 141, "inst", _v("snw", 1000, "kg m-2", "surface_snow_amount", "Snow depth (water equivalent)")),
    *[
        Par("sf", "an", p, "inst", _v(f"swvl{i}", 1, "m3 m-3", "volume_fraction_of_condensed_water_in_soil", f"Volumetric soil water, layer {i} ({d})"))
        for i, (p, d) in enumerate(zip((39, 40, 41, 42), ("0-7 cm", "7-28 cm", "28-100 cm", "100-289 cm")), 1)
    ],
    *[
        Par("sf", "an", p, "inst", _v(f"stl{i}", 1, "K", "soil_temperature", f"Soil temperature, layer {i} ({d})"))
        for i, (p, d) in enumerate(zip((139, 170, 183, 236), ("0-7 cm", "7-28 cm", "28-100 cm", "100-289 cm")), 1)
    ],
]
EL_MEAN = [
    Par("sf", "fc", 228, "acc", _v("pr", 1000, "kg m-2 s-1", "precipitation_flux", "Precipitation")),
    Par("sf", "fc", 147, "acc", _v("hfls", -1, "W m-2", "surface_upward_latent_heat_flux", "Surface upward latent heat flux")),
    Par("sf", "fc", 146, "acc", _v("hfss", -1, "W m-2", "surface_upward_sensible_heat_flux", "Surface upward sensible heat flux")),
    Par("sf", "fc", 8, "acc", _v("mrros", 1000, "kg m-2 s-1", "surface_runoff_flux", "Surface runoff")),
]


class Product(NamedTuple):
    """One pool product: folder, Gaussian N, octahedral, points, 3D or not."""

    prefix: str
    n: int
    octahedral: bool
    points: int
    three_d: bool
    point: list[Par]
    mean: list[Par]

    def path(self, p: Par, tres: str, date: str) -> str:
        """Return the pool file of parameter *p*, resolution 1H/1D/1M/IV, *date*."""
        typeid = "00" if p.type == "an" else "12"
        name = f"{self.prefix}{p.lev}{typeid}_{tres}_{date}_{p.par:03d}.grb"
        return f"{POOL}/{self.prefix}/{p.lev}/{p.type}/{tres}/{p.par:03d}/{name}"


PRODUCTS = {
    "era5": Product("E5", 320, False, 542080, True, E5_POINT, E5_MEAN),
    "era5-land": Product("EL", 1280, True, 6599680, False, EL_POINT, EL_MEAN),
}


def _product(store: dict[str, Any] | None) -> Product:
    return PRODUCTS[(store or {}).get("name", "era5")]


def _ml(par: int) -> Par:
    return Par("ml", "an", par, "inst", None)


def _pars(prod: Product, group: str) -> list[Par]:
    if group == "fx/point":
        return E5_FX if prod.three_d else []
    if group == "1hr/point":
        return prod.point + ([_ml(p) for p in E5_ML] if prod.three_d else [])
    if group == "1hr/mean":
        return prod.mean
    # day/mean, mon/mean: both, with the 3D fields
    return prod.point + prod.mean + ([_ml(p) for p in E5_ML] if prod.three_d else [])


def _days(start: datetime, end: datetime) -> list[datetime]:
    day = datetime(start.year, start.month, start.day)
    out = []
    while day < end:
        out.append(day)
        day += timedelta(days=1)
    return out


def files(
    group: str, start: datetime, end: datetime, store: dict[str, Any] | None = None
) -> list[str]:
    """Pool files for *group* in [start, end), local paths (read in place)."""
    prod = _product(store)
    out: list[str] = []
    for p in _pars(prod, group):
        if group == "fx/point":
            out.append(prod.path(p, "IV", "INVARIANT"))
        elif group in ("1hr/point", "1hr/mean"):
            # 1hr/mean: the hour starting at 23 UTC ends in the next day's file
            last = end + HOUR if group == "1hr/mean" else end
            first = start + HOUR if group == "1hr/mean" else start
            days = _days(first, last)
            if p.lev == "ml" and p.par == 129:
                days = days[:1]  # surface geopotential: constant, one hour is enough
            out += [prod.path(p, "1H", f"{d:%Y-%m-%d}") for d in days]
        elif group == "day/mean":
            months = sorted({(d.year, d.month) for d in _days(start, end)})
            out += [prod.path(p, "1D", f"{y:04d}-{m:02d}") for y, m in months]
        elif group == "mon/mean":
            years = sorted({d.year for d in _days(start, end)})
            out += [prod.path(p, "1M", f"{y:04d}") for y in years]
        else:
            raise ValueError(f"unknown group {group}")
    if group == "1hr/point" and prod.three_d:
        # the runner writes fx/point from the fields without time of another group
        out += [prod.path(p, "IV", "INVARIANT") for p in E5_FX]
    return [f for f in dict.fromkeys(out) if Path(f).exists()]


# --- reading GRIB ---------------------------------------------------------


def _par_of(path: str) -> tuple[str, int]:
    """Return (level, parameter) of a pool file name ``E5sf00_1H_<date>_167.grb``."""
    name = Path(path).name
    return name[2:4], int(name.rsplit("_", 1)[1].split(".")[0])


def _stamp(group: str, kind: str, valid: np.datetime64) -> np.datetime64:
    """Time stamp of a message: start of the hour, day or month for means."""
    import numpy as np

    if group == "1hr/mean" or (group == "1hr/point" and kind == "acc"):
        return valid - np.timedelta64(1, "h")
    if group == "day/mean":
        return valid.astype("datetime64[D]").astype("datetime64[ns]")
    if group == "mon/mean":
        return valid.astype("datetime64[M]").astype("datetime64[ns]")
    return valid


def _messages(path: str) -> Iterator[tuple[np.datetime64, int, Any]]:
    """Yield (valid time, level, handle) for every message of *path*."""
    import eccodes as ec
    import numpy as np

    with open(path, "rb") as f:
        while (h := ec.codes_grib_new_from_file(f)) is not None:
            try:
                # step 0 (analyses, the pool's daily and monthly files): dataDate/dataTime;
                # in the pool's 1D and 1M model-level files one message per step has a
                # wrong validityDate (e.g. 2007-03-23)
                keys = ("dataDate", "dataTime") if ec.codes_get(h, "endStep") == 0 else ("validityDate", "validityTime")
                d, t = (ec.codes_get(h, k) for k in keys)
                valid = np.datetime64(
                    f"{d // 10000:04d}-{d // 100 % 100:02d}-{d % 100:02d}T{t // 100:02d}:{t % 100:02d}", "ns"
                )
                yield valid, int(ec.codes_get(h, "level")), h
            finally:
                ec.codes_release(h)


def _values(h: Any) -> np.ndarray:
    """Grid point values (float32, NaN for missing) or complex spectral coefficients."""
    import eccodes as ec
    import numpy as np

    v = ec.codes_get_values(h)
    if ec.codes_get(h, "gridType") == "sh":
        return v[0::2] + 1j * v[1::2]
    if ec.codes_get(h, "bitmapPresent"):
        v[v == ec.codes_get(h, "missingValue")] = np.nan
    return v.astype("float32")


def _read_2d(path: str, group: str, kind: str, wanted: set[Any]) -> dict[Any, np.ndarray]:
    """Return {time stamp: values} of a single-level file, for the *wanted* stamps."""
    out = {}
    for valid, _, h in _messages(path):
        stamp = _stamp(group, kind, valid)
        if stamp in wanted:
            out[stamp] = _values(h)
    return out


def _pv(path: str) -> tuple[np.ndarray, np.ndarray]:
    """Hybrid coefficients A (Pa) and B of the half levels, from the first message."""
    import eccodes as ec
    import numpy as np

    with open(path, "rb") as f:
        h = ec.codes_grib_new_from_file(f)
        pv = np.asarray(ec.codes_get_array(h, "pv"), dtype="float64")
        ec.codes_release(h)
    n = pv.size // 2
    return pv[:n], pv[n:]


# --- grid ----------------------------------------------------------------


@cache
def _rows(n: int, octahedral: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gaussian latitudes (deg, north to south), points per row, row bounds (sin lat)."""
    import numpy as np

    x, w = np.polynomial.legendre.leggauss(2 * n)
    mu = x[::-1]  # sin(lat), north to south
    edges = 1.0 - np.concatenate([[0.0], np.cumsum(w[::-1])])  # area-preserving bounds
    edges[0], edges[-1] = 1.0, -1.0
    if octahedral:
        half = 20 + 4 * np.arange(n)
        pl = np.concatenate([half, half[::-1]])
    else:
        pl = _pl_from_file(n)
    return np.degrees(np.arcsin(mu)), pl.astype("int64"), edges


@cache
def _pl_from_file(n: int) -> np.ndarray:
    import eccodes as ec
    import numpy as np

    path = PRODUCTS["era5"].path(E5_FX[0], "IV", "INVARIANT")
    with open(path, "rb") as f:
        h = ec.codes_grib_new_from_file(f)
        pl = np.asarray(ec.codes_get_array(h, "pl"), dtype="int64")
        if ec.codes_get(h, "N") != n:
            raise ValueError(f"{path}: N {ec.codes_get(h, 'N')}, expected {n}")
        ec.codes_release(h)
    return pl


def _cells(prod: Product) -> dict[str, np.ndarray]:
    """Cell centres and vertices (degrees) of the reduced Gaussian grid, in GRIB order."""
    import numpy as np

    lat, pl, edges = _rows(prod.n, prod.octahedral)
    north, south = np.degrees(np.arcsin(edges[:-1])), np.degrees(np.arcsin(edges[1:]))
    row = np.repeat(np.arange(pl.size), pl)
    j = np.arange(pl.sum()) - np.repeat(np.cumsum(pl) - pl, pl)
    width = 360.0 / pl[row]
    clon = j * width
    west, east = clon - width / 2, clon + width / 2
    lat_n, lat_s = north[row], south[row]
    # counter-clockwise; the polar rows are triangles (the pole is one point)
    vlon = np.stack([west, east, east, west], axis=1)
    vlat = np.stack([lat_s, lat_s, lat_n, lat_n], axis=1)
    top, bottom = row == 0, row == pl.size - 1
    vlon[top, 3], vlat[top, 3] = np.nan, np.nan
    vlon[top, 2] = clon[top]
    vlon[bottom, 1], vlat[bottom, 1] = np.nan, np.nan
    vlon[bottom, 0] = clon[bottom]
    vlat[bottom, 0] = -90.0
    vlon[bottom] = vlon[bottom][:, [0, 2, 3, 1]]
    vlat[bottom] = vlat[bottom][:, [0, 2, 3, 1]]
    area = np.radians(width) * (edges[:-1] - edges[1:])[row]
    if clon.size != prod.points:
        raise ValueError(f"{prod.prefix}: {clon.size} cells, expected {prod.points}")
    return {"clon": clon, "clat": lat[row], "vlon": vlon, "vlat": vlat, "area": area}


def grid(
    group: str,
    sample: xr.Dataset,
    fetch: Callable[[str], str],
    store: dict[str, Any] | None = None,
) -> xr.Dataset:
    """Cell centres and vertices (degrees) of N320 (ERA5) or O1280 (ERA5-Land)."""
    import xarray as xr

    c = _cells(_product(store))
    deg = {"units": "degrees"}
    return xr.Dataset(
        coords={
            "clon": ("cell", c["clon"], {"units": "degrees_east"}),
            "clat": ("cell", c["clat"], {"units": "degrees_north"}),
            "clon_vertices": (("cell", "nv"), c["vlon"], deg),
            "clat_vertices": (("cell", "nv"), c["vlat"], deg),
        }
    )


def cell_area(
    group: str,
    sample: xr.Dataset,
    fetch: Callable[[str], str],
    store: dict[str, Any] | None = None,
) -> xr.DataArray:
    """Exact cell areas (steradian) of the reduced Gaussian grid."""
    import xarray as xr

    return xr.DataArray(_cells(_product(store))["area"], dims="cell")


# --- spectral transform and heights ---------------------------------------


@cache
def _sht_geometry(n: int) -> tuple[Any, ...]:
    import numpy as np

    lat, pl, _ = _rows(n, False)
    theta = np.radians(90.0 - lat)
    ringstart = np.concatenate([[0], np.cumsum(pl)[:-1]]).astype(np.uintp)
    m = np.concatenate([np.full(T_MAX + 1 - mm, mm) for mm in range(T_MAX + 1)])
    scale = np.sqrt(4 * np.pi) * np.where(m % 2 == 0, 1.0, -1.0)
    return theta, pl.astype(np.uintp), np.zeros(pl.size), ringstart, scale


def _threads() -> int:
    cpus = int(os.environ.get("SLURM_CPUS_ON_NODE") or os.cpu_count() or 1)
    # several write processes share a node: at most 32 threads each
    return int(os.environ.get("ERA5_THREADS") or min(32, cpus))


def _synthesis(coef: np.ndarray, n: int) -> np.ndarray:
    """Spherical harmonics (levels, ncoef) to the reduced Gaussian points (levels, npoints)."""
    import ducc0
    import numpy as np

    theta, nphi, phi0, ringstart, scale = _sht_geometry(n)
    alm = (np.atleast_2d(coef) * scale)[:, None, :].astype("complex128")
    out = ducc0.sht.synthesis(
        alm=alm, theta=theta, lmax=T_MAX, mmax=T_MAX, nphi=nphi, phi0=phi0,
        ringstart=ringstart, spin=0, nthreads=_threads(),
    )
    return np.asarray(out[:, 0, :], dtype="float64")


@cache
def _kernels() -> tuple[Callable[..., Any], Callable[..., Any]]:
    import numba as nb
    import numpy as np

    @nb.njit(parallel=True)  # no cache: the runner imports recipe.py under its own name
    def heights(t, q, zs, sp, a, b):  # type: ignore[no-untyped-def]
        """Geometric height above sea level and pressure of the full levels (IFS)."""
        nlev, ncol = t.shape
        h = np.empty((nlev, ncol))
        p = np.empty((nlev, ncol))
        for c in nb.prange(ncol):
            zh = zs[c]
            ph_lo = a[nlev] + b[nlev] * sp[c]
            for k in range(nlev - 1, -1, -1):
                ph_up = a[k] + b[k] * sp[c]
                tv = t[k, c] * (1.0 + EPS * q[k, c])
                if k == 0:
                    alpha, dlog = np.log(2.0), 0.0
                else:
                    dlog = np.log(ph_lo / ph_up)
                    alpha = 1.0 - ph_up / (ph_lo - ph_up) * dlog
                zf = zh + alpha * RD * tv
                h[k, c] = R_EARTH * zf / (G * R_EARTH - zf)
                p[k, c] = 0.5 * (ph_lo + ph_up)
                zh += RD * tv * dlog
                ph_lo = ph_up
        return h, p

    @nb.njit(parallel=True)  # no cache: the runner imports recipe.py under its own name
    def interpolate(v, h, aux_h, aux_v, ground, target):  # type: ignore[no-untyped-def]
        """Linear in height; below the lowest level towards (aux_h, aux_v), that value
        down to the ground; NaN below the ground and above the top level."""
        nlev, ncol = v.shape
        out = np.empty((target.size, ncol), dtype=np.float32)
        for c in nb.prange(ncol):
            k = nlev - 1
            for j in range(target.size):
                z = target[j]
                if z > h[0, c] or z < ground[c]:
                    out[j, c] = np.nan
                elif z < aux_h[c]:
                    out[j, c] = aux_v[c]
                elif z < h[nlev - 1, c]:
                    w = (z - aux_h[c]) / (h[nlev - 1, c] - aux_h[c])
                    out[j, c] = aux_v[c] + w * (v[nlev - 1, c] - aux_v[c])
                else:
                    while k > 0 and h[k - 1, c] < z:
                        k -= 1
                    if k == 0:
                        out[j, c] = v[0, c]
                    else:
                        w = (z - h[k, c]) / (h[k - 1, c] - h[k, c])
                        out[j, c] = v[k, c] + w * (v[k - 1, c] - v[k, c])
        return out

    return heights, interpolate


def _geometric(geopotential: np.ndarray) -> np.ndarray:
    return R_EARTH * geopotential / (G * R_EARTH - geopotential)


def _huss(td: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Specific humidity from dew point and pressure (IFS saturation over water)."""
    import numpy as np

    e = 611.21 * np.exp(17.502 * (td - 273.16) / (td - 32.19))
    eps = RD / RV
    return (eps * e / (p - (1 - eps) * e)).astype("float32")


def _three_d(
    ml: dict[str, np.ndarray], surface: dict[str, np.ndarray], zs: np.ndarray, a: Any, b: Any, n: int
) -> dict[str, np.ndarray]:
    """One time step: model levels (+ near-surface fields) to the heights."""
    import numpy as np

    heights, interpolate = _kernels()
    grid = {k: (_synthesis(v, n) if np.iscomplexobj(v) else v.astype("float64")) for k, v in ml.items()}
    sp = np.exp(grid["lnsp"][0])
    t, q = grid["t"], grid["q"]
    h, p = heights(t, q, zs, sp, a, b)
    target = np.asarray(HEIGHTS, dtype="float64")
    hs = _geometric(zs)
    nan = np.full_like(hs, np.nan)

    def near(name: str) -> np.ndarray:
        return surface[name].astype("float64") if name in surface else nan

    hus2 = _huss(near("tdps"), near("ps")).astype("float64") if "tdps" in surface else nan
    rho = p / (RD * t * (1.0 + EPS * q))
    fields = {
        "ta": (t, hs + 2.0, near("tas")),
        "hus": (q, hs + 2.0, hus2),
        "ua": (grid["u"], hs + 10.0, near("uas")),
        "va": (grid["v"], hs + 10.0, near("vas")),
        "wa": (-grid["w"] / (rho * G), hs, np.zeros_like(hs)),
        "clw": (grid["clwc"], hs, grid["clwc"][-1]),
        "cli": (grid["ciwc"], hs, grid["ciwc"][-1]),
        "cl": (grid["cc"] * 100.0, hs, grid["cc"][-1] * 100.0),
        "pa": (np.log(p), hs, np.log(near("ps"))),
    }
    out = {}
    for name, (v, aux_h, aux_v) in fields.items():
        r = interpolate(np.ascontiguousarray(v), h, aux_h, aux_v, hs, target)
        out[name] = np.exp(r).astype("float32") if name == "pa" else r
    return out


# --- open_files ------------------------------------------------------------


def _var(values: np.ndarray, out: Var, original: str, dims: tuple[str, ...], extra: dict[str, Any] | None = None) -> xr.DataArray:
    import xarray as xr

    attrs = {"units": out.units, "long_name": out.long_name, "original_name": original}
    if out.standard_name:
        attrs["standard_name"] = out.standard_name
    return xr.DataArray(values.astype("float32"), dims=dims, attrs={**attrs, **(extra or {})})


def _seconds(group: str) -> float:
    """Length of the step of an accumulated field, in seconds."""
    # day/mean: daily sums; mon/mean: the 1M files hold the mean daily sum
    return 3600.0 if group.startswith("1hr/") else 86400.0


def open_files(
    paths: list[str],
    group: str,
    times: np.ndarray | None = None,
    store: dict[str, Any] | None = None,
) -> xr.Dataset:
    """Return the fields of *group* on (time, [height,] cell), static ones without time."""
    import numpy as np
    import xarray as xr

    prod = _product(store)
    fixed = xr.Dataset(_fixed([p for p in paths if "_IV_" in Path(p).name]))
    if group == "fx/point":
        return fixed
    paths = [p for p in paths if "_IV_" not in Path(p).name]
    pars = {(p.lev, p.par): p for p in _pars(prod, group)}
    by_par: dict[tuple[str, int], list[str]] = {}
    for path in paths:
        by_par.setdefault(_par_of(path), []).append(path)

    stamps = [np.datetime64(t, "ns") for t in (times if times is not None else [])]
    wanted = set(stamps)
    if not wanted:
        raise ValueError("open_files needs the time steps (times)")

    def read(key: tuple[str, int]) -> tuple[tuple[str, int], dict[Any, np.ndarray]]:
        p, got = pars[key], {}
        for path in sorted(by_par[key]):
            got.update(_read_2d(path, group, p.kind, wanted))
        return key, got

    with ThreadPoolExecutor(max_workers=min(16, len(by_par) or 1)) as pool:
        data = dict(pool.map(read, [k for k in by_par if k[0] == "sf"]))

    fields: dict[str, xr.DataArray] = {}
    surface: dict[str, dict[Any, np.ndarray]] = {}
    for key, got in data.items():
        p = pars[key]
        stack = np.full((len(stamps), prod.points), np.nan, dtype="float32")
        for i, s in enumerate(stamps):
            if s in got:
                stack[i] = got[s]
        if p.kind == "acc":
            stack /= np.float32(_seconds(group))
        name = p.out.name if p.out else f"_{p.par}"
        surface[name] = {s: stack[i] for i, s in enumerate(stamps)}
        if p.out:
            fields[name] = _var(stack * np.float32(p.out.factor), p.out, f"{p.par:03d}", ("time", "cell"))
            surface[name] = {s: fields[name].values[i] for i, s in enumerate(stamps)}

    if "_178" in surface and "rsdt" in fields:  # rsut = incoming - net SW at TOA
        net = np.stack([surface["_178"][s] for s in stamps])
        fields["rsut"] = _var(fields["rsdt"].values - net, _v("rsut", 1, "W m-2", "toa_outgoing_shortwave_flux", "TOA outgoing shortwave radiation"), "212 - 178", ("time", "cell"))
    if "tdps" in fields and "ps" in fields and group != "mon/mean" and group != "day/mean":
        fields["huss"] = _var(_huss(fields["tdps"].values, fields["ps"].values), _v("huss", 1, "1", "specific_humidity", "Near-surface (2 m) specific humidity (from the dew point)"), "168, 134", ("time", "cell"))

    ml_keys = [k for k in by_par if k[0] == "ml"]
    if ml_keys:
        fields.update(_open_3d(prod, group, by_par, stamps, surface))

    if group == "1hr/point" and not prod.three_d:
        # ERA5-Land has values on its land points only (the same bitmap in every file):
        # remapped, this is the part of a cell they cover; it weights the check
        cover = np.zeros(prod.points, dtype=bool)
        for da in fields.values():
            cover |= np.isfinite(da.values).any(axis=0)
        fields["sftlf"] = _var(cover * 100.0, COVER, "bitmap", ("cell",), {
            "comment": "100 % on the ERA5-Land grid points that have values, 0 elsewhere; on HEALPix the "
            "fraction of the cell covered by them",
        })

    for name in fields:
        fields[name].attrs["source_grid"] = f"{'O' if prod.octahedral else 'N'}{prod.n}"
    ds = xr.Dataset(fields, coords={"time": ("time", np.array(stamps, dtype="datetime64[ns]"))})
    if "height" in ds.dims:
        ds = ds.assign_coords(height=("height", np.asarray(HEIGHTS, dtype="float32"), {
            "units": "m", "standard_name": "altitude", "long_name": "geometric height above mean sea level",
            "positive": "up", "axis": "Z",
        }))
    return ds.merge(fixed)


def _fixed(paths: list[str]) -> dict[str, xr.DataArray]:
    """The fixed fields (orog, sftlf) of the invariant files, without time."""
    pars = {(p.lev, p.par): p for p in E5_FX}
    out = {}
    for path in paths:
        p = pars[_par_of(path)]
        ((_, v),) = _read_2d(path, "fx/point", "inst", _AnySet()).items()
        assert p.out is not None
        out[p.out.name] = _var(v * p.out.factor, p.out, f"{p.par:03d}", ("cell",))
    return out


class _AnySet(set):  # type: ignore[type-arg]
    """A set that contains everything (for time-invariant files)."""

    def __contains__(self, item: object) -> bool:
        return True


def _ml_steps(path: str, group: str, wanted: Any) -> Iterator[tuple[Any, np.ndarray]]:
    """Yield (time stamp, (levels, n) values or coefficients) of the *wanted* steps, in file order."""
    import numpy as np

    stamp, levels, left = None, [], (None if isinstance(wanted, _AnySet) else len(wanted))
    for valid, level, h in _messages(path):
        s = _stamp(group, "inst", valid)
        if stamp is not None and s != stamp and levels:
            yield stamp, np.stack([v for _, v in sorted(levels, key=lambda x: x[0])])
            levels = []
            if left is not None:
                left -= 1
                if left == 0:
                    return
        stamp = s
        if s in wanted:
            levels.append((level, _values(h)))
    if levels:
        yield stamp, np.stack([v for _, v in sorted(levels, key=lambda x: x[0])])


def _open_3d(
    prod: Product,
    group: str,
    by_par: dict[tuple[str, int], list[str]],
    stamps: list[Any],
    surface: dict[str, dict[Any, np.ndarray]],
) -> dict[str, xr.DataArray]:
    """The 3D fields on the heights; the model-level files are read in step, one time step at a time."""
    import numpy as np

    zs_coef = next(_ml_steps(sorted(by_par[("ml", 129)])[0], group, _AnySet()))[1][0]
    zs = _synthesis(zs_coef, prod.n)[0]
    a, b = _pv(sorted(by_par[("ml", 130)])[0])
    out = {name: np.full((len(stamps), len(HEIGHTS), prod.points), np.nan, dtype="float32") for name in OUT_3D}
    names = {p: E5_ML[p] for p in E5_ML if p != 129}
    by_date: dict[str, dict[str, str]] = {}
    for p, short in names.items():
        for path in by_par.get(("ml", p), []):
            by_date.setdefault(Path(path).name.split("_")[2], {})[short] = path
    index = {s: i for i, s in enumerate(stamps)}
    for date in sorted(by_date):
        if set(by_date[date]) != set(names.values()):
            continue  # a field is missing for this date: its steps stay NaN
        here = {s for s in stamps if s in index}
        steps = {short: _ml_steps(path, group, here) for short, path in by_date[date].items()}
        with ThreadPoolExecutor(max_workers=len(steps)) as pool:
            while True:
                got = dict(zip(steps, pool.map(lambda g: next(g, None), steps.values())))
                if any(v is None for v in got.values()):
                    break
                (s,) = {v[0] for v in got.values()}  # all files must be at the same step
                if s not in index:
                    continue
                ml = {short: v[1] for short, v in got.items()}
                near = {k: surface[k][s] for k in ("tas", "tdps", "ps", "uas", "vas") if k in surface}
                for name, values in _three_d(ml, near, zs, a, b, prod.n).items():
                    out[name][index[s]] = values
    return {name: _var(out[name], OUT_3D[name], ORIGINAL_3D[name], ("time", "height", "cell")) for name in OUT_3D}
