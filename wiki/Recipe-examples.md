# Recipe examples

Short skeletons to copy from. Each one shows a single idea; real recipes
usually combine a few. The complete versions are in `recipes/` (named below
each example), and every field is explained in the
[recipe format](https://github.com/freva-org/waterpark-recipes/blob/main/docs/recipe-format.md).

## 1. The smallest recipe: one file per day over HTTP

`recipe.py`, after `recipes/cmorph-cdr`:

```python
"""My product v2.1, daily precipitation from <provider>."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import xarray as xr

BASE = "https://data.example.org/my-product/v2.1"


def files(group: str, start: datetime, end: datetime) -> list[str]:
    """One file per day. ``start`` is included, ``end`` is not."""
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    while day < end:
        out.append(f"{BASE}/{day:%Y/%m}/precip_{day:%Y%m%d}.nc")
        day += timedelta(days=1)
    return out


def open_files(paths: list[str], group: str) -> xr.Dataset:
    """``precip`` (mm/day) as ``pr`` in kg m-2 s-1."""
    import numpy as np
    import xarray as xr  # heavy imports inside the function

    raw = xr.open_mfdataset(paths, combine="nested", concat_dim="time")
    pr = (raw["precip"] / np.float32(86400)).astype("float32").rename("pr")
    pr.attrs = {
        "units": "kg m-2 s-1",
        "long_name": "Precipitation",
        "standard_name": "precipitation_flux",
        "original_name": "precip",
    }
    return xr.Dataset({"pr": pr}).transpose("time", "lat", "lon")
```

`recipe.toml`, the part that says how to run it (the rest comes from
`template/`):

```toml
[[store]]
kind = "observations"
realm = "atmos"
form = "gridded"
platform = "satellite"
institute = "example"
product = "my-product"
name = "my-product-v2-1"
wp = 1
groups = ["day/mean"]
finest_level = 8                  # 0.25 deg
published = false

[run]
provider = "Example Agency"
keepbits = { pr = 7 }
check_vars = { "day/mean" = ["pr"] }

[run.time]
"day/mean" = ["2000-01-01", "2024-12-31"]
```

## 2. Time stamps at the end of the interval, and sums instead of rates

Many files stamp an hourly sum at the end of the hour (`01:00` for 00:00 to
01:00). Waterpark wants means, stamped at the start:

```python
def open_files(paths: list[str], group: str) -> xr.Dataset:
    import numpy as np
    import xarray as xr

    raw = xr.open_mfdataset(paths, combine="nested", concat_dim="time")
    # sum over 1 hour in mm -> mean rate in kg m-2 s-1
    pr = (raw["tp"] / np.float32(3600)).astype("float32").rename("pr")
    # 01:00 (end of the hour) -> 00:00 (start of the hour)
    pr = pr.assign_coords(time=pr["time"] - np.timedelta64(1, "h"))
    pr.attrs = {
        "units": "kg m-2 s-1",
        "long_name": "Precipitation",
        "standard_name": "precipitation_flux",
        "original_name": "tp",
    }
    return xr.Dataset({"pr": pr})
```

If `files()` gets `start = 00:00`, it must then return the file stamped
`01:00`: shift there too.

## 3. Missing values and quality flags

```python
sst = raw["sea_surface_temperature"]
good = raw["quality_level"] == 5  # keep only the best quality
sst = sst.where(good).astype("float32")  # everything else becomes NaN
```

Never fill gaps with zeros or with a fill value: NaN is the only "no data".
After `recipes/himawari`.

## 4. A login for downloads

```toml
[run]
auth = "earthdata"                       # reads ~/.netrc on the machine that runs it
download_threads = 4                     # this server dislikes many connections
host_limits = { "gpm1.gesdisc.eosdis.nasa.gov" = 1 }
```

The recipe never holds a password. After `recipes/gpm-imerg`.

## 5. Several stores from one recipe

One product, several runs or domains. Each `[[store]]` gets its own name and
can change `[run]` options; the functions get the store as `store=`:

```toml
[[store]]
name = "my-model-run-a-v1"
# ... the other fields ...
[store.run]
attrs = { source_run = "a" }

[[store]]
name = "my-model-run-b-v1"
[store.run]
attrs = { source_run = "b" }
```

```python
RUNS = {"my-model-run-a-v1": "/data/run_a", "my-model-run-b-v1": "/data/run_b"}


def files(group, start, end, store=None):
    root = RUNS[store["name"]]
    ...
```

After `recipes/nukleus` (one store per driving model) and `recipes/icon-dream`
(global and Europe).

## 6. A slow file listing, kept in a cache

If finding the file names is slow (a catalogue search, one listing per day),
keep the answer in `$RECIPE_CACHE`. The runner sets the folder.

```python
import json
import os
from pathlib import Path


def _listing(day):
    cache = Path(os.environ["RECIPE_CACHE"]) / "listing" / f"{day:%Y%m%d}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    names = _ask_the_server(day)  # your slow call
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(names))
    return names
```

Only cache days that are complete; today's list still grows. After
`recipes/ceres-syn1deg` and `recipes/himawari`.

## 7. Try your functions before anything else

```python
from datetime import datetime
import importlib.util

spec = importlib.util.spec_from_file_location("r", "recipes/my-product/recipe.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

paths = r.files("day/mean", datetime(2010, 1, 1), datetime(2010, 1, 3))
print(paths)  # 2 files, right names?
ds = r.open_files(paths, "day/mean")  # URLs: download them first
print(ds)  # names, units, float32, time stamps
print(float(ds["pr"].mean()) * 86400, "mm/day")  # does the mean make sense?
```

Then `just check` and `just card my-product`.

## 8. Keeping a store up to date yourself (proposal)

> The `recipes run update` command does not exist yet, see
> [Keeping datasets up to date](Keeping-datasets-up-to-date). This shows how the
> scheduled part will look.

`update.sh`, run once a day:

```bash
#!/bin/bash
set -euo pipefail
cd "$HOME/waterpark-recipes"
exec 9> "$HOME/.waterpark-update.lock"
flock -n 9 || exit 0                           # an update is still running

export WATERPARK_ROOT="s3://<your staging folder>"   # from the Waterpark team
export WATERPARK_S3_PROFILE=waterpark-staging       # key in ~/.aws, never in git

if ! uv run --extra run recipes run update recipes/my-product >> update.log 2>&1; then
    tail -50 update.log | mail -s "my-product update failed" you@example.org
fi
```

With Slurm (on Levante, `scrontab -e`):

```text
#SCRON -A <account> -p shared -t 02:00:00
30 4 * * * $HOME/waterpark-recipes/update.sh
```

Without Slurm (`crontab -e`):

```text
30 4 * * * $HOME/waterpark-recipes/update.sh
```
