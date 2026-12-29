# ICON-DREAM-EU v1

The European nest of the DWD reanalysis ICON-DREAM, on the ICON grid R03B08
(659,156 cells, about 6.5 km), 2010-01 to 2026-11, written at HEALPix level 10.
The store is regional and sparse: only the level-4 blocks that the domain
touches are written (lat 28.9 to 71.1, lon -24.7 to 63.6), so the levels are
`level_04` to `level_10`.

| Group | Variables |
|---|---|
| `1hr/point` | tas, tdps, ps, psl, clt, hussfc, uas, vas, sfcWind |
| `1hr/mean` | pr, rsdsdir, rsdsdif, rsds (= rsdsdir + rsdsdif), evspsbl |
| `day/max` | tasmax, wsgsmax |
| `day/min` | tasmin |
| `fx/point` | orog, sftlf |

No 3D fields: the model-level fields of the source (about 40 TB of GRIB) are
left out for now.

## Getting the source files

Anonymous download from DWD opendata, same layout as ICON-DREAM-Global: one
GRIB2 file per variable and month, plus the grid file and
`invariant/ICON-DREAM-EU_constant_fields.grb` (HSURF, lsm). Reading needs
`cfgrib` and `eccodes`. `download_threads = 2` (DWD limits parallel connections).

## Known problems

The same as for ICON-DREAM-Global (time clipping per month, `hussfc`,
`EVAPT` sign and units, de-averaged means, daily extremes from the hourly
files); see its README. In addition:

- `lsm` is a fraction (18,011 distinct values), not a 0/1 mask, so `sftlf` is
  remapped conservatively like every other field.
- Coarse levels near the edge of the domain average fewer source cells than
  levels inside; the global-mean check is therefore done on the finest level only.

## Checked

Test 2010-01-15, 31 days, all groups (9.7 GB, 25.5 min on one node, 14 GB
memory). Mean at the finest level within this share of the spatial std of the
source: tas 0.18 %, psl 0.38 %, clt 0.10 %, pr 0.07 %, rsds 0.00 %, evspsbl
0.02 %, tasmax 0.15 %, wsgsmax 0.13 %, tasmin 0.18 %. The same check passed for
the full store after the conversion.

Full store: 148,272 hourly and 6,178 daily steps, 2010-01-01 00:00 to
2026-11-30 23:00, no gaps. 17.5 % of the cells of a level are outside the domain
(NaN). Size estimate from the test: about 2 TB.

Not tested: the exact size of the written store.
