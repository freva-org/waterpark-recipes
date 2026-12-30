# Licence of the source data

- Terms: no named licence. The AWS Open Data registry entry
  (https://registry.opendata.aws/noaa-himawari/, YAML
  https://github.com/awslabs/open-data-registry/blob/main/datasets/noaa-himawari.yaml),
  field License: "Himawari data is produced and managed by JMA. NOAA has rights
  to distribute this data freely and openly to the public. ... NOAA and JMA
  request attribution for the use or dissemination of unaltered data. However,
  it is not permissible to state or imply endorsement by or affiliation with
  NOAA or JMA. If you modify these data, you may not state or imply that it is
  original, unaltered data."
- Read on: 2026-12-29.
- The bucket README (noaa-himawari8, 2021-05-03) has no licence text. The cloud
  and rain files have no licence attribute.
- SST files (GHRSST L2P): `license = "GHRSST protocol describes data use as free
  and open"`, and the acknowledgement "These data were provided by Group for
  High Resolution Sea Surface Temperature (GHRSST) and the National Oceanic and
  Atmospheric Administration (NOAA)." (in `recipe.toml`, `[licence] conditions`).
- JMA's website terms (https://www.jma.go.jp/jma/en/copyright.html, Public Data
  License v1.0) cover JMA web content; they do not say whether they cover the
  Himawari data on AWS. Not used here.
- What it says about sharing converted data: allowed with attribution; the
  stores say that they are changed (remapped to HEALPix, quality masks) in
  `derived_note`, so they are not presented as original data.
- Not found: a JMA statement written for the redistribution of Himawari data.
