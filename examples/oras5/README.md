> Example copy of [recipes/oras5](../../recipes/oras5), with comments in
> `recipe.toml` and `recipe.py`. See [examples/README.md](../README.md).

# ORAS5

The ocean and sea-ice reanalysis of ECMWF (NEMO 3.4 with LIM2 on ORCA025,
about 0.25 deg, 75 depth levels), monthly means 1979-01 to 2018-12, all five
ensemble members. One store per member: `oras5-opa0` to `oras5-opa4`, HEALPix
level 8, groups `mon/mean` and `fx/point`.

| Group | Variables |
|---|---|
| `mon/mean`, 3D (75 depths, 0.5 to 5902 m) | thetao, so, uo, vo |
| `mon/mean`, 2D | tos, sos, zos, hfds, wfo, t20d, somxl010, sohtc300, sohtc700, sohtcbtm, tauuo, tauvo, siconc, sithick, siu, siv |
| `fx/point` | sftof (sea fraction, %), deptho |

Time stamps are the start of the month.

## Source

The netCDF files on Levante from ICDC (University of Hamburg),
`/pool/data/ICDC/ocean_syntheses/oras5/ORCA025` (set `ORAS5_ROOT` elsewhere):
one file per variable, member and month. The CDS has only one member.

## Grid

The tripolar grid is flattened to its T cells: the periodic halo, the land row
at the south and the duplicated half of the north fold are left out. The
corners of a T cell are the four F points around it. 52 land cells near the two
northern grid poles collapse to lines or points (fewer than 3 distinct
corners); they are dropped (no ocean cell among them), leaving 1,466,589 cells.

Wind stress (U/V points) and ice velocity (T points) are along the grid axes in
the files. They are moved to T points and rotated to east/north with the
angles of NEMO's `geo2ocean`. The same rotation applied to the grid-axis
currents reproduces the east/north currents ECMWF ships (rms difference 1e-6
of 0.1 m/s).

## Mean check weighted by the sea fraction

Coastal HEALPix cells that are mostly land carry a full ocean value, so the
plain mean of a level is not comparable with the source mean (tos off by up to
8 % of the std at coarse levels). The recipe sets `check_weight = "sftof"`: the
check weights each cell by its sea fraction, at the finest level and the top
depth.

## Checked

Test, 1979-01 and 1979-02, member opa0: mean at level 8 within this share of
the spatial std of the source: thetao 0.34 %, so 0.13 %, uo 0.07 %, tos 0.34 %,
zos 0.26 %, siconc 0.12 %, tauuo 0.16 %. Land is NaN: 27.9 % of the cells at
depth index 0, 44.8 % at 60, 100 % at 74. Zonal-mean wind stress +0.123 N m-2
at 60 to 40 S. deptho up to 8341 m.

Full run: 480 months per member, 0.155 TB and 102,928 objects per store; all
five finalized with the same check results (thetao/tos 0.34 to 0.35 %, so 0.13 %,
uo 0.06 to 0.08 %, zos 0.26 to 0.27 %, siconc 0.12 %, tauuo 0.16 to 0.17 %), no
empty month.

Memory: one 16-month task needs 80 to 90 GB; the runner's default estimate is
too low (`RECIPES_MIB_PER_VAR_STEP=14`).

Not tested: the vector rotation against an independent east/north product for
wind stress and ice velocity; months after 2018 (ICDC has none).
