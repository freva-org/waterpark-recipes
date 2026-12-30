# How a dataset is processed

Every gridded dataset goes through the same steps. Your recipe provides the
first two; the program in this repository (`recipes run`, the "runner") does
the rest.

```
 source files ──> open ──> new grid ──> levels ──> compress ──> check ──> publish ──> catalogue
   files()     open_files()   (same for every dataset)                              (automatic)
```

## The steps

| Step | What happens | Why |
|---|---|---|
| **1. Find the files** | `files()` lists the source files for a time range. The runner downloads them, a few at a time, and retries when a server is busy. | Archives are large; only what one piece of work needs is on disk at a time. |
| **2. Open** | `open_files()` turns the files into one dataset with standard names and units. | Every source looks different; after this step they all look the same. |
| **3. New grid** | The data is moved to a HEALPix ([Glossary](Glossary)) grid by area-weighted averaging (conservative remapping). | One grid for all datasets, so they can be compared cell by cell. Cells have equal area everywhere, also at the poles. |
| **4. Levels** | Coarser versions are made by averaging four cells into one, down to 12 cells for the whole globe. A coarse cell needs at least two of its four parts to have a value. | A map of the world needs a coarse level; a city needs the finest. Readers take only what they need. |
| **5. Compress** | Values are rounded to the precision that carries information (at least 7 bits), then compressed. Fixed fields such as the land mask are not rounded. | Often 3 to 4 times smaller, without changing what the data says. |
| **6. Write** | The data is written as Zarr ([Glossary](Glossary)) to object storage (S3), in pieces of 16 time steps. | Many writers can work at the same time, and readers fetch small pieces. |
| **7. Check** | The global mean of each time step is compared with the source (within 1 % of the spatial spread), plus a look at maps, gaps and missing values. | Catches wrong units, flipped maps and lost data before anybody uses it. |
| **8. Publish** | The store gets its final name and is never changed again (see [The rules](The-rules)). | People can cite it and get the same numbers next year. |
| **9. Catalogue** | A crawl finds new stores twice a day and adds them to the Data Browser and the STAC Browser, with the text and picture from your recipe. | Nobody needs to register a dataset by hand. |

## How the work is split

A dataset of many years is cut into **tasks** of a few days each. Tasks do not
depend on each other, so they run in parallel on many computers (Slurm jobs on
Levante). A run can stop at any time: started again, it skips the finished
tasks. At the end, one `finalize` step writes the tree of groups, the
descriptions and the summary that lets a reader open the whole store at once.

## What a reader gets

```
my-dataset-v1-wp1.zarr/
  1hr/mean/level_09 ... level_00      hourly means, finest to coarsest
  day/max/level_09 ... level_00       daily maxima
  fx/point/level_09 ... level_00      fixed fields (land mask, height)
```

One line of Python opens all of it:

```python
import xarray as xr

tree = xr.open_datatree("s3://.../my-dataset-v1-wp1.zarr", engine="zarr", chunks=None)
```

Regional data (a single country or a satellite's view) is stored the same way,
with only the part of the globe that has data.

## Station data

Data measured at fixed places or by moving platforms (stations, ships, balloons)
is not moved to a grid. Its layout is a
[proposal](https://github.com/freva-org/waterpark-recipes/blob/main/docs/store-rules.md#inside-an-in-situ-store),
and the runner cannot write it yet.
