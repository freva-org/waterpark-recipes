# Himawari-8/9 AHI level-2 products

Level-2 products of NOAA from the full-disk scans of the Japanese geostationary
satellites Himawari-8 and Himawari-9 (140.7 E), hourly, at HEALPix level 10
(about 6 km; the source has 2 km pixels). Each store is sparse: only the
level-4 blocks under the disk are written, levels `level_04` to `level_10`.

| Store | Product | Time | Variables |
|---|---|---|---|
| `himawari-ahi-l2-clouds-nccf` | NOAA Enterprise cloud mask and height (NCCF) | 2021-03-23 to 2026-12-28 | clt, clprob, ctt, ctp, cth, cte, cod |
| `himawari-ahi-l2-rain-nccf` | NOAA Enterprise rainfall rate, RRQPE v1r1 (NCCF) | 2021-04-07 to 2022-12-13 | pr |
| `himawari-ahi-l2-sst-acspo` | NOAA/STAR ACSPO GHRSST L2P sub-skin SST | 2019-12-10 to 2022-12-13 | sst, sses_bias, sses_sd, dt_analysis, sst_frac |

All in group `1hr/point`: the scan that starts on the hour (one 10-min scan,
stamped HH:00), not an hourly mean.

## Why level 10

The 2 km pixels would suggest level 12 (about 1.5 km). Level 12 has 16 times the
cells of level 10, so the cloud store would be about 37 TB instead of about
2.3 TB. Level 10 (about 6 km) was proposed on 2026-12-29 and not objected to; level 11
would be the next step if finer detail is needed.

## Getting the source files

Anonymous download from the NOAA Open Data buckets on AWS, `noaa-himawari8`
and `noaa-himawari9` (us-east-1), one file per product and scan (clouds: two,
AHI-CHGT and AHI-CMSK). The day listings are cached. Whole files are fastest:
26 MB/s for one stream, about 480 MB/s with 8 download threads per process on
vader3; reading single variables by byte range was far slower. Rain and SST
exist only for Himawari-8 on AWS.

## Grid

The files have no usable x/y coordinates (cloud and rain files have full
lat/lon arrays, SST files ni/nj). The recipe builds the JMA 2 km fixed grid from
the CGMS geostationary formulas (lon_0 140.7, sweep y, 5500 x 5500) with pixel
corners from the scan angles, and keeps the 22,430,876 pixels with a view
zenith angle below 80 deg. Against the Latitude/Longitude of the files: within
0.002 deg in latitude and 0.007 deg in longitude (clouds and RRQPE).

## What is masked

- Clouds: cloud top fields (ctt, ctp, cth, cte, cod) only in cloudy pixels; cte
  and cod are 0 in clear pixels in the source and set to NaN there. clt is the
  mean of the binary cloud mask, in %.
- Rain: only quality flag 0 (good). That leaves out latitudes beyond 60 deg,
  local zenith angles above 70 deg and pixels without retrieval coefficients.
  pr = RRQPE / 3600 (mm h-1 to kg m-2 s-1).
- SST: only quality level 5 (best, clear sky). sst_frac is the share of the
  ocean part of a cell with such pixels (100 where quality 5, 0 for other ocean
  pixels, NaN over land), and the other SST fields are means over that part.

## Known problems

- Gaps: 2022-12-13 to 2023-08-15 has no cloud data in either bucket; those
  hours are NaN.
- SST from February to June 2020 is empty: AWS has only the L2C variant then,
  which has another cloud mask (65 % more best-quality pixels than L2P for the
  same scan, 2019-12-15 03:00). It is not mixed into the L2P series.
- Rain: left out are 2025-10-12..15 (four days after a three-year gap) and the
  experimental rain product of 2019-12 to 2021-04 (another algorithm, no
  lat/lon).
- Cloud phase and type (codes) are left out: their meanings are not in the
  files, and coarsening codes needs class fractions.
- Fields that are valid in only part of a cell (cloud top fields, SST) have a
  global mean that is not comparable with the source. The check weights them
  (`check_weight`: by clt, by sst_frac).
- Clouds 2024-11-10 22:00 to 2024-11-11 02:00: clt is almost 0 over the whole
  disk for three hours and about 25 % for two (usually about 70 %). The source
  shows the same: the AHI-CMSK file of 2024-11-10 23:00 is 0.2 % cloudy, the one
  of 18:00 the same day 67.7 %. Only the 23:00 file was checked. The store keeps
  these hours as they are in the source.
- SST coarse levels: their mean differs from level 10 by 16 % of the spatial std
  (median of 40 hours, up to 33 %). A likely cause, not checked: the coarsening
  needs half of the child cells valid, and best-quality SST covers only a small
  part of the disk. Use level 10 for SST statistics.

## Checked

2-day tests at level 10, mean at the finest level within this share of the
spatial std of the source:

| Store | Test | Result |
|---|---|---|
| clouds | 2024-06-15..16 | clt 0.07 %, ctt 0.09 %, cth 0.19 % (weighted by clt) |
| rain | 2022-06-15..16 | pr 0.06 %; 48 of 48 steps; max 47 mm/h; map matches the source |
| sst | 2022-06-15..16 | sst 0.24 % (weighted by sst_frac), sst_frac 0.80 % |

Full run (finished 2 January 2027), checked over S3 with anonymous read.
Hours with data: any valid cell at level_04, over all steps. Level difference:
mean of level_04 against level_10, in % of the level_10 spatial std, for 40
evenly spaced hours with data.

| Store | Steps | Hours with data | Level difference (median, max) |
|---|---|---|---|
| clouds | 50,565 (2021-03-23 03:00 to 2026-12-28 23:00) | 87.8 %; 99.4 % outside the 2022-12 to 2023-08 gap | 0.09 %, 0.35 % |
| rain | 14,765 (2021-04-07 to 2022-12-13) | 98.4 % | 0.27 %, 0.68 % |
| sst | 26,381 (2019-12-10 to 2022-12-13) | 83.6 %; 96.9 % outside Feb to Jun 2020 | 15.7 %, 32.6 % (see known problems) |

Size of the clouds store on S3: 1.775 TiB in 1,818,756 objects (rclone size,
2 January 2027). Rain and SST were not measured.

The runner's own level check (`recipes run finalize`) compares the first time
step only. For rain and SST that step is empty, so its "0.00 %" tested nothing.

Memory: a 64-hour task needs about 43 GB (clouds) and about 30 GB (rain, SST).
The runner's default estimate is too low (`RECIPES_MIB_PER_VAR_STEP=110`).
