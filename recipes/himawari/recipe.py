"""Himawari-8/9 AHI level-2 products (NOAA) on HEALPix: clouds, rain rate, SST.

Source: NOAA Open Data Dissemination on AWS, buckets noaa-himawari8 and
noaa-himawari9. One store per product, all from the full-disk scan that starts
on the hour (one 10-min scan, stamped HH:00):

- clouds: NOAA Enterprise cloud mask and cloud height (NCCF),
  ``AHI-L2-FLDK-Clouds``, files AHI-CHGT and AHI-CMSK; Himawari-8 until
  2022-12-13 04:00 and as backup 2025-10-11..11-26, else Himawari-9.
- rain: Enterprise rainfall rate (RRQPE v1r1, NCCF), ``AHI-L2-FLDK-RainfallRate``,
  Himawari-8 only. Only pixels with quality flag 0 (good: latitude within
  60 deg, local zenith angle below 70 deg, retrieval coefficients present).
- sst: ACSPO GHRSST L2P sub-skin SST, ``AHI-L2-FLDK-SST``, Himawari-8 only.
  Only quality level 5 (best). From February to June 2020 AWS has only the L2C
  variant (another cloud mask): those hours stay empty.

The files have no usable x/y coordinates: the pixel grid is the JMA 2 km fixed
grid, built here from the CGMS geostationary formulas (checked against the
Latitude/Longitude of the cloud and RRQPE files: < 0.01 deg inside the cut).
Pixels with a view zenith angle of 80 deg or more are left out.
"""

from __future__ import annotations

import json
import os
import threading
import warnings
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import xarray as xr

HTTPS = "https://{bucket}.s3.amazonaws.com/"
SOURCE_GRID = "himawari_ahi_fldk_2km"
MAX_ZENITH = 80.0

# geostationary projection of the 2 km grid (JMA HSD header, CGMS LRIT/HRIT)
LON0 = 140.7
A, B = 6378137.0, 6356752.31414
H = 35785863.0 + A
N = 5500
CFAC = 20466275

# which satellite was operational (from the bucket contents, 2026-12-29)
H9_FROM = datetime(2022, 12, 13, 5)
H8_BACKUP = (datetime(2025, 10, 11, 16), datetime(2025, 11, 26, 5))

CLOUDS = "himawari-ahi-l2-clouds-nccf"
RAIN = "himawari-ahi-l2-rain-nccf"
SST = "himawari-ahi-l2-sst-acspo"

# store -> AWS product folder, markers of the files of one hour, both satellites?
PRODUCT = {
    CLOUDS: ("AHI-L2-FLDK-Clouds", ("AHI-CHGT_", "AHI-CMSK_"), True),
    RAIN: ("AHI-L2-FLDK-RainfallRate", ("RRQPE-AHI-INST_",), False),
    SST: ("AHI-L2-FLDK-SST", ("-L2P_GHRSST-SSTsubskin",), False),
}

# store -> source variable -> (file, output name, factor, units, standard_name,
# long_name); file: the marker of the file that has it (clouds), else ""
VARS = {
    CLOUDS: {
        "CldTopTemp": ("CHGT", "ctt", 1.0, "K", "",
                       "cloud top temperature (cloudy pixels only)"),
        "CldTopPres": ("CHGT", "ctp", 100.0, "Pa", "air_pressure_at_cloud_top",
                       "cloud top pressure (cloudy pixels only)"),
        "CldTopHght": ("CHGT", "cth", 1.0, "m", "cloud_top_altitude",
                       "cloud top height (cloudy pixels only)"),
        "CldTopEmss": ("CHGT", "cte", 1.0, "1", "",
                       "cloud top emissivity (cloudy pixels only)"),
        "CldOptDpth": ("CHGT", "cod", 1.0, "1",
                       "atmosphere_optical_thickness_due_to_cloud",
                       "cloud optical depth (cloudy pixels only)"),
        "CloudMaskBinary": ("CMSK", "clt", 100.0, "%", "cloud_area_fraction",
                            "cloud fraction (binary cloud mask, cloudy or probably cloudy)"),
        "CloudProbability": ("CMSK", "clprob", 100.0, "%", "",
                             "cloud probability (Bayesian cloud mask)"),
    },
    RAIN: {
        "RRQPE": ("", "pr", 1 / 3600, "kg m-2 s-1", "rainfall_flux",
                  "rainfall rate (instantaneous, good-quality pixels only)"),
    },
    SST: {
        "sea_surface_temperature": ("", "sst", 1.0, "K", "sea_surface_subskin_temperature",
                                    "sub-skin sea surface temperature (best quality, clear sky)"),
        "sses_bias": ("", "sses_bias", 1.0, "K", "",
                      "SSES bias error estimate (best quality pixels)"),
        "sses_standard_deviation": ("", "sses_sd", 1.0, "K", "",
                                    "SSES standard deviation error estimate (best quality pixels)"),
        "dt_analysis": ("", "dt_analysis", 1.0, "K", "",
                        "SST minus the analysis SST (best quality pixels)"),
    },
}  # fmt: skip

_LOCK = threading.Lock()


# --- grid ---------------------------------------------------------------------
def _lonlat(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Scan angles (rad; x east, y north) -> lon, lat (deg); NaN off the disk."""
    import numpy as np

    cx, sx, cy, sy = np.cos(x), np.sin(x), np.cos(y), np.sin(y)
    q = (A / B) ** 2
    a = sx**2 + cx**2 * (cy**2 + q * sy**2)
    b = -2 * H * cx * cy
    with np.errstate(invalid="ignore"):
        rs = (-b - np.sqrt(b**2 - 4 * a * (H**2 - A**2))) / (2 * a)
    s1, s2, s3 = H - rs * cx * cy, rs * sx * cy, rs * sy
    lon = LON0 + np.degrees(np.arctan2(s2, s1))
    lat = np.degrees(np.arctan(q * s3 / np.hypot(s1, s2)))
    return (lon + 180) % 360 - 180, lat


def _zenith(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """View zenith angle (deg), spherical approximation."""
    import numpy as np

    g = np.arccos(np.cos(np.radians(lat)) * np.cos(np.radians(lon - LON0)))
    return np.degrees(np.arctan2(np.sin(g), np.cos(g) - A / H))


@cache
def _geometry() -> dict[str, np.ndarray]:
    """Kept pixels (flat index, row 0 north, column 0 west), centres, corners."""
    import numpy as np

    step = np.radians(2**16 / CFAC)
    k = np.arange(N) - (N - 1) / 2
    lon, lat = _lonlat(*np.meshgrid(k * step, -k * step))
    keep = np.isfinite(lat) & (_zenith(lon, lat) < MAX_ZENITH)
    rows, cols = np.nonzero(keep)
    e = np.arange(N + 1) - N / 2
    vlon, vlat = [], []
    for dr, dc in ((0, 0), (0, 1), (1, 1), (1, 0)):  # NW, NE, SE, SW
        x, y = e[cols + dc] * step, -e[rows + dr] * step
        lo, la = _lonlat(x, y)
        vlon.append(lo)
        vlat.append(la)
    vlon_a, vlat_a = np.stack(vlon, -1), np.stack(vlat, -1)
    if not np.isfinite(vlat_a).all():
        raise ValueError("a corner of a kept pixel is off the disk")
    return {"index": np.flatnonzero(keep), "clon": lon[keep], "clat": lat[keep],
            "vlon": vlon_a, "vlat": vlat_a}  # fmt: skip


def grid(group: str, sample: xr.Dataset, fetch: Callable[[str], str]) -> xr.Dataset:
    """Pixel centres and corners (radians), dim ``cell``."""
    import numpy as np
    import xarray as xr

    g = _geometry()
    r = np.radians
    out = xr.Dataset({
        "clon": ("cell", r(g["clon"])), "clat": ("cell", r(g["clat"])),
        "clon_vertices": (("cell", "nv"), r(g["vlon"])),
        "clat_vertices": (("cell", "nv"), r(g["vlat"])),
    })  # fmt: skip
    for name in out.variables:
        out[name].attrs["units"] = "radian"
    return out


def cell_area(group: str, sample: xr.Dataset, fetch: Callable[[str], str]) -> xr.DataArray:
    """Pixel areas (m2) on the sphere: two triangles of the corners."""
    import numpy as np
    import xarray as xr

    g = _geometry()
    lo, la = np.radians(g["vlon"]), np.radians(g["vlat"])
    p = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)

    def tri(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
        num = np.abs(np.einsum("...i,...i", a, np.cross(b, c)))
        den = 1 + (a * b).sum(-1) + (b * c).sum(-1) + (c * a).sum(-1)
        return 2 * np.arctan2(num, den)

    v = [p[:, k] for k in range(4)]
    area = (tri(v[0], v[1], v[2]) + tri(v[0], v[2], v[3])) * A**2
    return xr.DataArray(area, dims="cell")


# --- files --------------------------------------------------------------------
def _name(store: dict[str, Any] | None) -> str:
    if store is None or store.get("name") not in PRODUCT:
        raise ValueError(f"unknown Himawari store {store and store.get('name')}")
    return str(store["name"])


def _bucket(t: datetime, both: bool) -> str:
    if not both or t < H9_FROM or H8_BACKUP[0] <= t < H8_BACKUP[1]:
        return "noaa-himawari8"
    return "noaa-himawari9"


def _listing(bucket: str, product: str, day: datetime) -> dict[str, list[str]]:
    """Keys of the on-the-hour folders of *day*, cached (past days only)."""
    cache_dir = Path(os.environ.get("RECIPE_CACHE", ".")) / "himawari" / bucket / product
    path = cache_dir / f"{day:%Y%m%d}.json"
    if path.exists():
        return json.loads(path.read_text())
    import s3fs

    fs = s3fs.S3FileSystem(anon=True)
    out: dict[str, list[str]] = {}
    for hour in range(24):
        prefix = f"{bucket}/{product}/{day:%Y/%m/%d}/{hour:02d}00/"
        try:
            out[f"{hour:02d}"] = [k.split("/", 1)[1] for k in fs.ls(prefix)]
        except FileNotFoundError:
            out[f"{hour:02d}"] = []
    if day.date() < (datetime.utcnow() - timedelta(days=2)).date():
        cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
    return out


def files(
    group: str, start: datetime, end: datetime, store: dict[str, Any] | None = None
) -> list[str]:
    """The files of the on-the-hour scan of every hour from *start* to *end*."""
    product, markers, both = PRODUCT[_name(store)]
    out = []
    t = start.replace(minute=0, second=0, microsecond=0)
    while t <= end:
        bucket = _bucket(t, both)
        keys = _listing(bucket, product, t.replace(hour=0))[f"{t:%H}"]
        for marker in markers:
            found = sorted(k for k in keys if marker in k)
            if found:
                out.append(HTTPS.format(bucket=bucket) + found[0])
        t += timedelta(hours=1)
    return out


# --- data ---------------------------------------------------------------------
def _stamp(path: str) -> np.datetime64:
    """Nominal hour from ``..._s<YYYYMMDDHH...>_...`` or ``<YYYYMMDDHH>0000-...``."""
    import numpy as np

    name = Path(path).name
    s = name[:10] if name[0].isdigit() else name.split("_s", 1)[1][:10]
    return np.datetime64(f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[8:10]}:00", "ns")


def _read(path: str, names: list[str]) -> dict[str, np.ndarray]:
    """Kept pixels of *names*, float32, NaN for fill and out-of-range values."""
    import h5py
    import numpy as np

    index = _geometry()["index"]
    out = {}
    with _LOCK, h5py.File(path, "r") as f:
        for name in names:
            v = f[name]
            raw = v[...].reshape(-1)[index]
            fill = v.attrs.get("_FillValue")
            bad = np.zeros(raw.shape, bool) if fill is None else raw == fill[0]
            rng = v.attrs.get("valid_range")
            if rng is None and "valid_min" in v.attrs:
                rng = [v.attrs["valid_min"][0], v.attrs["valid_max"][0]]
            if rng is not None:
                bad |= (raw < rng[0]) | (raw > rng[1])
            scale = float(v.attrs.get("scale_factor", [1.0])[0])
            offset = float(v.attrs.get("add_offset", [0.0])[0])
            data = raw.astype("float32") * scale + offset
            data[bad] = np.nan
            out[name] = data
    return out


def _flags(path: str, name: str) -> np.ndarray:
    """Raw integer field *name* at the kept pixels."""
    import h5py

    with _LOCK, h5py.File(path, "r") as f:
        return f[name][...].reshape(-1)[_geometry()["index"]]


def open_files(
    paths: list[str],
    group: str,
    times: np.ndarray | None = None,
    store: dict[str, Any] | None = None,
) -> xr.Dataset:
    """All variables of *paths* on (time, cell)."""
    import numpy as np
    import xarray as xr

    name = _name(store)
    table = VARS[name]
    stamps = sorted({_stamp(p) for p in paths})
    if times is not None:
        stamps = sorted(set(stamps) | {np.datetime64(t, "ns") for t in times})
    pos = {t: i for i, t in enumerate(stamps)}
    ncell = len(_geometry()["index"])
    arrays = {src: np.full((len(stamps), ncell), np.nan, "float32") for src in table}
    if name == SST:
        arrays["frac"] = np.full((len(stamps), ncell), np.nan, "float32")
    for p in paths:
        i = pos[_stamp(p)]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            if name == CLOUDS:
                kind = Path(p).name.split("_", 1)[0].removeprefix("AHI-")
                names = [src for src, v in table.items() if v[0] == kind]
                for src, values in _read(p, names).items():
                    arrays[src][i] = values * table[src][2]
                continue
            data = _read(p, list(table))
            if name == SST:
                q = _flags(p, "quality_level")
                land = (_flags(p, "l2p_flags") & 2) != 0
                good = q == 5
                ocean = (q >= 0) & ~land
                arrays["frac"][i] = np.where(ocean, np.where(good, 100.0, 0.0), np.nan)
            else:
                good = _flags(p, "DQF") == 0
            for src, values in data.items():
                arrays[src][i] = np.where(good, values * table[src][2], np.nan)
    if name == CLOUDS:
        # emissivity and optical depth are 0 in clear pixels: cloudy pixels
        # only, like the other cloud top fields
        clear = arrays["CloudMaskBinary"] == 0
        for src in ("CldTopEmss", "CldOptDpth"):
            arrays[src][clear] = np.nan
    source = {CLOUDS: "AHI-{kind}", RAIN: "RRQPE", SST: "GHRSST L2P"}[name]
    ds = xr.Dataset(coords={"time": np.array(stamps, "datetime64[ns]")})
    for src, (kind, out, _, units, standard, long) in table.items():
        attrs = {"units": units, "long_name": long,
                 "original_name": f"{src} ({source.format(kind=kind)})",
                 "source_grid": SOURCE_GRID}  # fmt: skip
        if standard:
            attrs["standard_name"] = standard
        ds[out] = xr.DataArray(arrays[src], dims=("time", "cell"), attrs=attrs)
    if name == SST:
        ds["sst_frac"] = xr.DataArray(arrays["frac"], dims=("time", "cell"), attrs={
            "units": "%", "long_name": "fraction of the ocean with a best-quality SST "
            "(quality level 5, clear sky); NaN over land",
            "original_name": "quality_level, l2p_flags (GHRSST L2P)",
            "source_grid": SOURCE_GRID})  # fmt: skip
    if times is not None:
        ds = ds.sel(time=np.asarray(times, dtype="datetime64[ns]"))
    return ds
