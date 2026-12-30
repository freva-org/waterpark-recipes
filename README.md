# Waterpark recipes

Recipes that prepare climate datasets for the
[Waterpark](https://waterpark.dkrz.de) data hub: gridded data as HEALPix
pyramids, station and other in-situ data as time series. Each folder in `recipes/`
describes one dataset: where it comes from, under which licence, how to open it,
and where the result goes.

Anyone can add a dataset. You write the recipe and open a pull request. The
Waterpark team reviews it, runs it, and publishes the data. **You do not need
access to our storage.**

## Add a dataset

1. [Open an issue](../../issues/new/choose) before you write code. We tell you
   whether we can host the data.
2. Copy the template: `just new my-dataset`
3. Fill in `recipe.toml` and write the two functions in `recipe.py`.
4. Run `just check` and open a pull request.

[CONTRIBUTING.md](CONTRIBUTING.md) goes through this step by step. The
[wiki](https://github.com/freva-org/waterpark-recipes/wiki) explains it in plain words:

- [every key of recipe.toml](https://github.com/freva-org/waterpark-recipes/wiki/The-recipe-toml-file), with examples
- [code skeletons to copy](https://github.com/freva-org/waterpark-recipes/wiki/Recipe-examples)
- [working with agents](https://github.com/freva-org/waterpark-recipes/wiki/Working-with-agents)

Two real recipes with comments on every part are in [examples/](examples).

## What a recipe looks like

```
recipes/my-dataset/
  recipe.toml       source, licence, name and path of the result
  recipe.py         files(): which source files; open_files(): how to open them
  README.md         known problems, what you checked
  LICENSE-DATA.md   where the provider allows us to share the data
```

A recipe holds only what is special about its dataset. Remapping, the pyramid,
chunking and metadata are the same for every gridded dataset and are done with
[grid-doctor](https://github.com/freva-org/grid-doctor).

## Recipes

The table is made from the recipes after every merge to `main`.

<!-- recipes table: start (written by `recipes table`, do not edit) -->
| Dataset | Recipe | Kind | Period | Stores | Status |
|---|---|---|---|---|---|
| [BARRA2](recipes/barra2) | `barra2` | reanalysis | 1979-01 to 2026-01 | 2 | draft |
| [CERES SYN1deg](recipes/ceres-syn1deg) | `ceres-syn1deg` | observations | 2000-03 to 2026-09 | 1 | draft |
| [CMORPH](recipes/cmorph-cdr) | `cmorph-cdr` | observations | 1998-01 to 2025-12 | 1 | draft |
| [GPM IMERG](recipes/gpm-imerg) | `gpm-imerg` | observations | 1998-01 to 2025-09 | 1 | draft |
| [Himawari](recipes/himawari) | `himawari` | observations | 2019-12 to 2026-12 | 3 | draft |
| [ICON-DREAM](recipes/icon-dream) | `icon-dream` | reanalysis | 2010-01 to 2026-11 | 2 | draft |
| [NUKLEUS](recipes/nukleus) | `nukleus` | regional | 1961-01 to 2100-01 | 34 | draft |
| [ORAS5](recipes/oras5) | `oras5` | reanalysis | 1979-01 to 2018-12 | 5 | draft |
<!-- recipes table: end -->

## The one rule

**Published data never changes.** You can add new time steps to a dataset. For
everything else, a corrected value or another chunk size, we publish a new
version next to the old one (`-wp1`, `-wp2`, ...). See
[docs/store-rules.md](docs/store-rules.md).

## Catalogue

You do not register a dataset anywhere. The crawl in
[freva-org/waterpark](https://github.com/freva-org/waterpark/blob/main/catalogue/README.md) walks the buckets twice a day, finds every
new store and puts it into the Data Browser and the STAC Browser. Which search
facet comes from which field of the recipe is in
[docs/recipe-format.md](docs/recipe-format.md#how-a-recipe-becomes-a-catalogue-entry).

The name, summary and picture on the website come from the recipe: the
[`[display]`](docs/recipe-format.md#display-optional) table and `card.webp`, which
`just card <name>` draws.

### A STAC catalogue from the recipes

`uv run recipes drs drs/` writes all recipes as a [DRS config](https://metadata-crawler.readthedocs.io)
to `drs/`: one dataset for each recipe, with its name, summary, licence and
picture. The [catalogue action](https://github.com/freva-org/waterpark/tree/main/actions/catalogue)
makes a static STAC catalogue from it, together with a dialect that says how to
read the stores. For the stores of Waterpark that is
[`drs-dialect.toml`](https://github.com/freva-org/waterpark/blob/main/catalogue/drs-dialect.toml).
The website of Waterpark does not need this: its own crawl reads the recipes.

## Documentation

| | |
|---|---|
| [Wiki](https://github.com/freva-org/waterpark-recipes/wiki) | the short version for contributors: steps, rules, agents, updates |
| [CONTRIBUTING.md](CONTRIBUTING.md) | from idea to published dataset |
| [docs/recipe-format.md](docs/recipe-format.md) | every field of `recipe.toml`, the two functions |
| [docs/store-rules.md](docs/store-rules.md) | names, versions and layout of the stores |
| [docs/staging.md](docs/staging.md) | how data gets from a recipe to the hub |
| [AGENTS.md](AGENTS.md) | instructions for coding agents |

## Older recipes

These were written before the recipe format and are kept as they are. They are
not good examples to copy: `eerie`, `era5`, `nextgems`, `orcestra`. To bring one up to date, add its `recipe.toml` and take its name off
the `legacy` list in `pyproject.toml`.

## Licence

The code is under the [BSD 3-Clause licence](LICENSE). Each dataset has its own licence,
see `LICENSE-DATA.md` in its folder.
