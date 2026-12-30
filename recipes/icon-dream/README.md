# ICON-DREAM v1

The reanalyses of DWD with ICON, 2010-01 to 2026-11, in one recipe with two
stores:

| Store | Domain | Source grid | HEALPix level |
|---|---|---|---|
| `icon-dream-global-v1` | global | R03B07, 2,949,120 cells, about 13 km | 9 |
| `icon-dream-eu-v1` | Europe (nest of Global) | R03B08, 659,156 cells, about 6.5 km | 10, sparse |

The code is the same for both; a table per store (`DOMAINS` in `recipe.py`)
holds the file prefix, the grid and whether there are 3D fields (Global only).
EU is at level 10, which fits its 0.06 deg grid; `just check` warns about it
because the recipe has one `resolution_deg` (0.12, from Global).

Until 2026-12 the two stores had their own recipes, `icon-dream-global` and
`icon-dream-eu`; the stores did not change.

## ICON-DREAM-Global

The global reanalysis of DWD with ICON on grid R03B07 (2,949,120 cells, about
13 km), 2010-01 to 2026-11, written at HEALPix level 9.

| Group | Variables |
|---|---|
| `1hr/point` | tas, tdps, ps, psl, clt, hussfc, uas, vas, sfcWind; ta, hus, ua, va, pfull, rho, wsp on model levels 111..120; tke on half levels 111..121 |
| `1hr/mean` | pr, rsdsdir, rsdsdif, rsds (= rsdsdir + rsdsdif), evspsbl |
| `day/max` | tasmax, wsgsmax |
| `day/min` | tasmin |
| `fx/point` | orog, sftlf, zg (model levels), zghalf (half levels) |

### Getting the source files

Anonymous download from DWD opendata, one GRIB2 file per variable and month.
Hourly files are 1.1-3.3 GB per variable and month for 2D fields and 20-29 GB for
3D fields; 49.4 TB in all (about 41 TB of it 3D), about 230 GB per month.
DWD answers 503 from about 6 parallel connections, so `download_threads = 2`.
Reading needs `cfgrib` and `eccodes`. The grid file (1.86 GB) is downloaded by
`grid()` and `cell_area()`.

### Known problems

- The hourly file of a month holds valid times from 21-24 UTC of the last day of
  the previous month to 00:00 of the next month; each file is clipped to its
  month.
- `QV_S` is the specific humidity at the ground, not at 2 m: `hussfc`, not
  `huss`.
- `EVAPT` has the GRIB units `kg**-2 s**-1`, a typo for kg m-2 s-1, and is
  negative upward: `evspsbl = -EVAPT`.
- `ASWDIR_S`, `ASWDIFD_S`, `EVAPT` are means since the cycle start; the hourly
  means are de-averaged (exact: the 24 h mean equals the mean of the eight
  0-3 h means).
- The daily extremes come from the hourly files (max/min of the eight 0-3 h
  cycle fields 00..21 UTC), not from the DWD daily files. The DWD daily window
  runs from 21 UTC of the previous day to 23 UTC; 28 % of the cells differ, by up
  to 11 K.
- `TMAX_2M` has spikes: about 100 cells per day more than 5 K above the hourly
  `T_2M` (max 10.7 K). Not yet asked at DWD.
- `VMAX_10M` is the 10 m gust, so `wsgsmax`, not `sfcWindmax`.
- `cell_area` in the grid file says steradian but holds m2 (sum 5.10e14).
- `level_type` is `["2d", "ml"]` for the store and `1hr/point`, `2d` for the
  other groups.

### Checked

Test 2010-01-01..02, all groups (store 60 GB: `1hr/point` 57 GB, `1hr/mean`
2.3 GB, `day/max` 67 MB, `day/min` 39 MB). Global mean within this share of the
spatial std:

| Group | Result |
|---|---|
| `1hr/point` | ta 0.35 %, hus 0.33 %, tke 0.05 %, tas 0.34 %, psl 0.05 %, clt 0.04 % |
| `1hr/mean` | pr 0.04 %, rsds 0.04 %, evspsbl 0.18 % |
| `day/max`, `day/min` | tasmax 0.35 %, wsgsmax 0.09 %, tasmin 0.34 % |

No NaN anywhere. The sum of 24 hourly `TOT_PREC` matches the DWD daily sum (rms
1.6e-4 of the std); global mean 3.22 mm/day. tasmax is on average 0.13 K above
the max of hourly tas, never below; tasmin 0.10 K below the min. zg level means
1089 m (lev 111) to 241 m (lev 120), the same on levels 9, 5 and 0. orog mean
231.2 m, sftlf 28.73 %.

Size estimate for the full record (148,272 hours, from the test, before bit
rounding): `1hr/point` 176 TB, `1hr/mean` 7 TB, daily 0.3 TB.

Not tested: tasks across a month boundary, the full run of `1hr/point`.

## ICON-DREAM-EU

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


### Getting the source files

The same layout as Global: one GRIB2 file per variable and month, plus the
grid file and `invariant/ICON-DREAM-EU_constant_fields.grb` (HSURF, lsm).

### Known problems

The same as for Global (time clipping per month, `hussfc`, `EVAPT` sign and
units, de-averaged means, daily extremes from the hourly files). In addition:


- `lsm` is a fraction (18,011 distinct values), not a 0/1 mask, so `sftlf` is
  remapped conservatively like every other field.
- Coarse levels near the edge of the domain average fewer source cells than
  levels inside; the global-mean check is therefore done on the finest level only.

### Checked

Test 2010-01-15, 31 days, all groups (9.7 GB, 25.5 min on one node, 14 GB
memory). Mean at the finest level within this share of the spatial std of the
source: tas 0.18 %, psl 0.38 %, clt 0.10 %, pr 0.07 %, rsds 0.00 %, evspsbl
0.02 %, tasmax 0.15 %, wsgsmax 0.13 %, tasmin 0.18 %. The same check passed for
the full store after the conversion.

Full store: 148,272 hourly and 6,178 daily steps, 2010-01-01 00:00 to
2026-11-30 23:00, no gaps. 17.5 % of the cells of a level are outside the domain
(NaN). Size estimate from the test: about 2 TB.

Not tested: the exact size of the written store.
