# BARRA2 (BARRA-R2 and BARRA-C2)

The regional reanalysis for Australia of the Bureau of Meteorology, driven by
ERA5, 1979-01 to 2026-01. Two stores:

| Store | Domain | Source grid | HEALPix level |
|---|---|---|---|
| `barra-r2-v1` | AUS-11: Australia, New Zealand, Maritime Continent | 0.11 deg (about 12 km), 646 x 1082 | 9 |
| `barra-c2-v1` | AUST-04: Australia | 0.04 deg (about 4.4 km), 1018 x 1298 | 10 |

Both are regional and sparse (only the level-4 blocks the domain touches).

| Group | Variables |
|---|---|
| `1hr/point` | tas, huss, hurs, ps, psl, uas, vas, sfcWind, ts, prw, clivi, clwvi, zmla; ta, ua, va, hus, zg, wa on pressure levels |
| `1hr/mean` | pr, prc (R2 only), prsn, clt, cll, clm, clh, rsds, rsdsdir, rlds, rsus, rlus, rsdt, rsut, rlut, hfls, hfss, evspsbl, evspsblpot |
| `day/max` | tasmax, sfcWindmax, wsgsmax, prhmax |
| `day/min` | tasmin |
| `fx/point` | orog, sftlf |

Pressure levels: R2 1000, 925, 850, 700, 600, 500, 400, 300, 200 hPa; C2 1000,
975, 950, 925, 900, 850, 800, 750, 700, 600, 500, 400, 300, 200 hPa. Levels below
the ground are NaN in the source and stay NaN.

## Why C2 is at level 10

0.04 deg would suggest level 11 (about 3 km). Level 11 has four times the cells
of level 10, which would make the C2 store about 140 TB instead of about 35 TB.
Level 10 (about 6 km) keeps most of the convection-permitting detail.
`just check` warns about this, because it uses the recipe's one
`resolution_deg` (0.11, from R2) for both stores.

## Getting the source files

Anonymous download from the AWS Open Data mirror
`s3://bom-opendata-climate/BARRA2/output/reanalysis/` (about 9.6 MB/s per
connection; NCI THREDDS gave about 0.5 MB/s). One netCDF file per variable and
month; pressure levels are separate variables (`ta500`, ...). The file list is
read once per store from the bucket and cached. The mirror ends 2026-01; NCI
has later months.

## Known problems

- Hourly means are stamped in the middle of the hour (:30) with `time_bnds`;
  `evspsbl` and `prsn` have no bounds and are stamped at the start of the hour
  by flooring.
- BARRA-R2 `prsn` has no `cell_methods` from 1993-09 to 2001; the files are
  stamped at :30 and have the same attributes and values as the other months,
  so they are read as 1-hour means.
- BARRA-C2 pressure-level fields say only `pressure: point`: read as
  instantaneous.
- `sftlf` is a fraction in % (15,600 distinct values in R2), not a 0/1 mask:
  remapped conservatively.
- Left out: CAPE/CIN (no `cell_methods`), height-level winds, the ensemble
  BARRA-RE2, convective diagnostics.

## Checked

Mean at the finest level within this share of the spatial std of the source:

| Test | Result |
|---|---|
| R2, 2020-01, all groups (51 GB, 52 min on one node, 89 GB memory) | tas 0.42 %, psl 0.24 %, ta 0.09 %, zg 0.22 %, pr 0.06 %, rsds 0.14 %, tasmax 0.41 %, tasmin 0.40 % |
| C2, 2020-01, all groups (62 GB, 91 min, 178 GB memory) | tas 0.33 %, psl 0.05 %, ta 0.24 %, zg 0.30 %, pr 0.01 %, rsds 0.14 %, tasmax 0.33 %, tasmin 0.24 % |

C2 needs more memory per task than the runner's default estimate:
`RECIPES_MIB_PER_VAR_STEP=11` on 256 GB nodes. `plev` is in Pa (100000 to
20000). Size estimates from the tests: R2 about 29 TB, C2 about 35 TB.

Full run R2, 1979-01 to 2026-01, finalized on 29 Dec 2026: all tasks done
(1hr/point 3225, 1hr/mean 3225, day/max 135, day/min 135). Mean at level 9
within this share of the source std: tas 0.44 %, psl 0.17 %, ta 0.11 %,
zg 0.23 %, pr 0.11 %, rsds 0.10 %, tasmax 0.43 %, tasmin 0.43 %. Over S3
(anonymous, 31 Dec 2026): the tree opens in 12 s, levels 04 to 09 in every
group, 412,752 hourly and 17,198 daily steps with one constant step (no gaps or
duplicates). Size on S3: 27.0 TiB in 4,730,816 objects.

Full run C2, 1979-01 to 2026-01, finalized on 2 Jan 2027: all tasks done
(1hr/point 3225, 1hr/mean 3225, day/max 135, day/min 135). Mean at level 10
within this share of the source std: tas 0.31 %, psl 0.11 %, ta 0.27 %,
zg 0.31 %, pr 0.03 %, rsds 0.04 %, tasmax 0.31 %, tasmin 0.24 %. Over S3
(anonymous, 2 Jan 2027): the tree opens in 11 s, levels 04 to 10 in every
group, 412,752 hourly and 17,198 daily steps with one constant step (no gaps or
duplicates). Size on S3: 32.1 TiB in 7,067,255 objects. `tas` at the finest
level has the same share of NaN cells at the first, a middle and the last step
(C2 17.0 %, R2 10.5 %), so a fixed set of cells, not gaps in time. Which
cells these are was not checked.

Not tested: the months after 2026-01 from NCI; a `bbox` with longitudes above
180 (R2 reaches 207.4) in all catalogue tools.
