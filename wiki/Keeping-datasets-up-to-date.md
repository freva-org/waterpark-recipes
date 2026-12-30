# Keeping datasets up to date

> **Proposal.** What exists today: the check for appended data
> (`recipes check-append`) and resuming runs. The `update` step, the
> `[run.update]` table and the staging area described below do not exist yet.

Many sources grow: a reanalysis adds a month, a satellite product adds a day, a
geostationary satellite adds a scan every ten minutes. Others are finished
(ORAS5 at ICDC ends in 2018, model runs such as NUKLEUS do not grow). For the
growing ones, new time steps should appear on the hub without anyone starting
a job by hand.

## Today

A store is converted for the time range in `[run.time]` of its recipe. To add
months, someone changes the end of that range and runs the conversion again.
This works, but someone has to remember it, and nothing checks that the new
run only adds.

## The idea: one small update job per dataset

The same steps for every dataset, run on a schedule:

| Step | What it does |
|---|---|
| **1. Where does the store end?** | Read the last time step of each group of the published store. |
| **2. What is new?** | Ask the recipe's `files()` for the time after that end, up to "now minus the provider's delay". Take only complete steps: every variable of a step must be there. |
| **3. Enough to add?** | Wait until there is a whole unit worth adding (for example a whole month). Fewer, larger appends are cheaper and leave fewer half-filled pieces. |
| **4. Write to staging** | Convert only the new steps, into a staging copy that holds the new pieces, the last piece of the old data if it was not full, and the new descriptions. |
| **5. Check** | `recipes check-append <published> <staged>` refuses anything that is not a pure append: changed old values, a filled gap, a new variable, a jump in time. |
| **6. Publish** | Copy the objects on the list from step 5: new pieces first, descriptions last. Readers see the old length until the last file is copied. |
| **7. Tell** | The crawl picks up the new end on its own. The job writes a log line and sends a mail if something failed. |

Every step can be repeated. A job that stops half way is simply started again.

## What a recipe would say

```toml
[run.update]
every = "month"      # how often the source grows: "hour", "day", "month"
delay = "100 days"   # how far the newest source files lag behind today
unit = "month"       # append whole months only
```

`[run.time]` keeps the start; its end then only says where the first
conversion stopped.

## One schedule for all

Instead of one timer per dataset, **one daily job** asks every recipe with a
`[run.update]` table whether it is due, and runs the update for those that are.
On Levante, use Slurm's `scrontab` (cron entries that run as Slurm jobs; plain
`crontab` is not available there):

```text
#SCRON -A <account> -p shared -t 04:00:00 -o <log dir>/update-%j.log
0 3 * * * cd <repository> && uv run --extra run recipes run update --due
```

Why one job: one place to look, one log, and no two updates of the same store
at the same time (the job takes a lock per store). Sources that change every
hour (such as Himawari) can get a second, hourly entry.

## What can go wrong, and what then

| Case | What the job does |
|---|---|
| the provider has not finished the month | skips it, tries again the next day |
| the provider's server refuses or is slow | retries with pauses; reports after the last try |
| a source file is missing in the middle | stops at the gap; a gap is never filled later in place (that needs a new `wp`) |
| the provider corrects old months | not an append: the team decides on a new store with the next `wp` |
| the provider releases a new version | a new store with `wp1`, through a normal pull request |
| `check-append` refuses | nothing is published; the mail says why |
| a store falls behind by more than two update periods | a warning in the daily mail |

## Which datasets grow

| Recipe | Grows? | Unit to append |
|---|---|---|
| `icon-dream` | yes, DWD adds months | month |
| `gpm-imerg` | Final V07B ended 2025-09; the next version is a new store | none |
| `ceres-syn1deg` | yes, NASA adds months | month |
| `cmorph-cdr` | check with NOAA | none yet |
| `barra2` | the AWS mirror ends 2026-01; later months are at NCI | month |
| `himawari` | clouds: every 10 minutes; rain and SST ended in 2022 | day |
| `oras5`, `nukleus` | no | none |

## What is needed to build it

1. `recipes run update <recipe>`: steps 1 to 4, using the parts the runner
   already has (download, convert, resume).
2. The staging area and the publish step
   ([staging](https://github.com/freva-org/waterpark-recipes/blob/main/docs/staging.md)).
3. `--due`: read `[run.update]` and the stores' last time steps.
4. The `scrontab` entry, a service account to run it, and the mail.
