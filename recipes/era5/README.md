# ERA5 and ERA5-Land

The ECMWF reanalyses from the GRIB files of the DKRZ data pool
(`/pool/data/ERA5`, final data `E5` and `EL`), in one recipe with two stores:

| Store | Source grid | HEALPix level | Period |
|---|---|---|---|
| `era5` | reduced Gaussian N320 (542,080 points, about 31 km); model levels partly spectral T639 | 8 | 1940-01 to 2026-09 |
| `era5-land` | octahedral reduced Gaussian O1280 (6,599,680 points, about 9 km), land points only | 10 | 1950-01 to 2026-09 |

ERA5-Land is at level 10 (about 6 km), which fits its 9 km grid; `just check`
warns about it because the recipe has one `resolution_deg` (0.28, from ERA5).

They replace the link stores `era5-wp0` and `era5-land-wp0` (links to the DKRZ
HEALPix copies at DKRZ, remapped on a sphere with grid-doctor 2604,
removed 2026-12-31). The old proof of concept in this folder (`convert.py`,
`slurm.sh`, nearest neighbour with scipy) is gone; see the git history.

## Groups and variables

`era5`:

| Group | Variables |
|---|---|
| `1hr/point` | ps, psl, tas, tdps, huss (from tdps and ps), ts, uas, vas, ua100m, va100m, clt, prw, cape; on 30 heights: ta, ua, va, wa, hus, clw, cli, cl, pa |
| `1hr/mean` | pr, prsn, rsds, rlds, rsdt, rsut (= rsdt - net SW at TOA), rlut, hfls, hfss, evspsbl, tauu, tauv |
| `day/mean`, `mon/mean` | the same, from the pool's daily and monthly files (no huss) |
| `fx/point` | orog, sftlf |

`era5-land`:

| Group | Variables |
|---|---|
| `1hr/point` | tas, tdps, huss, ps, uas, vas, ts, snw, swvl1-4, stl1-4 |
| `1hr/mean` | pr, hfls, hfss, mrros |
| `day/mean`, `mon/mean` | the same, from the daily and monthly files (no huss) |

Signs and units as in CMIP: fluxes positive upward for hfls, hfss, rlut, rsut,
evspsbl (ECMWF: positive downward), precipitation and runoff in kg m-2 s-1,
fractions in %.

## Height levels (ERA5)

Kilometre-scale models are non-hydrostatic and mostly write on heights, so the
3D fields are on 30 geometric heights above mean sea level: 10, 50, 100, 200,
300, 500, 750, 1000, 1250, 1500, 2000 ... 4000 every 500, 5000 ... 16000 every
1000, 18000, 20000 and 25000 m. For every hour:

1. t, u, v, w, lnsp and the surface geopotential are spherical harmonics T639
   in the pool: they are synthesised on the N320 points with ducc0 (ECMWF
   coefficients times sqrt(4 pi) (-1)^m; compared with `cdo sp2gp,linear`:
   at most 1.5e-5 K apart). q and the clouds are on N320 already.
2. Pressure and geometric height of the 137 full levels from T, q, the surface
   pressure and the surface geopotential, as in the IFS (and in earthkit-meteo:
   heights within 6 mm).
3. Linear interpolation in height, in ln p for the pressure. Between the
   lowest model level (about 10 m above the ground) and the ground: towards
   the 2 m (ta, hus) and 10 m (ua, va) values, the surface pressure, w = 0 at
   the ground, and the lowest level's clouds. Below the ground: NaN (about 30 %
   of the cells at 10 m, 8 % at 1000 m).

wa is computed from the pressure velocity with the hydrostatic relation,
-omega / (rho g). ERA5 is a hydrostatic model: the heights are a coordinate for
comparison, not the model's own.

The daily and monthly 3D fields are the pool's daily and monthly model-level
means interpolated to the heights, not the mean of the hourly height fields.

Vertical interpolation, tools compared on one hour (819,200 columns, 137
levels, 30 heights): earthkit-meteo 32-50 s, stratify 20 s (plus the heights),
the numba kernel here 0.3 s on 32 threads, 7.7 s on one; same result within
2.5e-4 K.

## Time stamps

- `1hr/point`: the analysis time (CAPE: the forecast's valid time).
- `1hr/mean`: the pool's hourly accumulations (valid time = end of the hour),
  stamped at the start of the hour, divided by 3600 s. ERA5 starts on
  1940-01-01 06 UTC (the first forecast).
- `day/mean`: the pool's 1D files. Instantaneous fields are the mean of 00-23
  UTC; accumulated fields are the sum of 01 UTC to 00 UTC of the next day (as
  DKRZ made them), divided by 86400 s. Stamped at 00 UTC of the day.
- `mon/mean`: the pool's 1M files (the mean of the daily values), stamped at
  the first of the month.

## Notes

- ERA5.1 (2000-2006, a rerun with a smaller cold bias in the lower
  stratosphere) is not used: the stores are ERA5 throughout. The hourly ERA5.1
  single-level files are on tape at DKRZ.
- ERA5T and ERA5-Land-T (preliminary) are left out: both stores end at
  2026-09-30, the last month of final ERA5 in the pool. Growing the stores is an
  open item.
- ERA5-Land accumulations: DKRZ reprocessed the hourly files of 008, 146, 147,
  228 and 507 to hourly sums (finished 2026-05-19,
  `/pool/data/ERA5/EL/README_ERA5Land_Important.txt`).
- In the pool's 1D and 1M model-level files one message per step has a wrong
  validity date (for example 2007-03-23 in the 1940 monthly file); the recipe
  takes the time of step-0 messages from dataDate/dataTime.
- ERA5-Land's instantaneous tas, tdps, ps, uas and vas come from the forecast
  files, which start at 1950-01-01 01 UTC: at 00 UTC they are NaN.
- The model-level files on N320 are AEC-compressed by DKRZ; eccodes needs AEC
  support (the eccodes wheels have it).

## Running

Needs eccodes, ducc0 and numba besides the `run` extra:

```bash
uv run --extra run --with eccodes --with ducc0 --with numba \
    recipes run convert recipes/era5 --store era5 --target <test store> --start 2026-09-28 --days 2
```

The recipe reads `/pool/data/ERA5` in place, so it runs on DKRZ Levante only.

## Checked

2-day tests (2026-08-01 and 02, all groups, one node each, 31 Dec 2026):

- Global means of the first step at every level within 1 % of the source's
  spatial std: era5 tas, psl 0.30 %, pr <= 0.08 %, rsds 0.09 %, day and mon tas
  <= 0.31 %; era5-land (weighted by sftlf, finest level) tas <= 0.32 %, swvl1
  0.07 %, pr <= 0.04 %.
- 3D fields at level 8, mean of each of the 30 heights against the source: ta,
  ua, va, wa, hus, cl, pa within 0.87 % of the std (worst at 25 km).
- Grid: cell centres equal the GRIB latitudes and longitudes (1e-13 deg), cell
  areas sum to 4 pi; spectral synthesis against `cdo sp2gp,linear` 1.5e-5 K.
- Tree opens with `xr.open_datatree`; chunks 16 x 4**8, keepbits 7, time in
  hours (days) since the first year.
- Size and time: era5 15 GB per 2 days (1hr/point 13.4 GB, most of it the 3D
  fields), a 48-hour task of 1hr/point about 15 min and 226 GB; era5-land
  4.4 GB, about 10 min and 200 GB. Hence 16-step tasks. Full stores estimated
  at about 210 TiB (era5) and 55 TiB (era5-land).

Not checked yet: a whole month, the pool runner on Slurm, reading over S3.
