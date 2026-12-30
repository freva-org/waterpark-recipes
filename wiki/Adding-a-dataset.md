# Adding a dataset

A recipe is a folder with four files. You write it, the team runs it. You need
[git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and
[just](https://github.com/casey/just) (without `just`, copy the commands from
the `justfile`). A coding agent can do most of the writing, see
[Working with agents](Working-with-agents).

## The steps

**1. Ask first.** [Open an issue](https://github.com/freva-org/waterpark-recipes/issues/new/choose)
with the dataset, its licence, its size and who will use it. Wait for an answer:
we may not have the space, or someone may already be on it.

**2. Check the licence.** Read the provider's own terms, not a summary elsewhere.
We share the converted data with everyone, so the terms must allow that. Write
the link, the date you read it and what it says into `LICENSE-DATA.md`. Not sure?
Ask in the issue.

**3. Look at real files.** Download one or two source files and open them. Write
down the variables, units, time stamps (start or end of the interval?), missing
values, grid and coverage. Do not guess from the dataset's name.

**4. Write the recipe.**

```bash
just new my-dataset
```

| File | What goes in |
|---|---|
| `recipe.toml` | where the data comes from, licence, citation, and the name and path of the result |
| `recipe.py` | two functions: `files()` says which source files hold a time range, `open_files()` opens them |
| `README.md` | what surprised you about the data, and what you checked |
| `LICENSE-DATA.md` | the licence, with link and date |

`open_files()` returns the data as it is on the source grid, with standard
names and units (for example precipitation as a rate in `kg m-2 s-1`), missing
values as NaN, and the time at the start of each interval for means. Everything
after that (the new grid, the levels, compression, upload) is the same for every
dataset and is not part of your recipe. [Recipe examples](Recipe-examples) has skeletons
to copy.

**5. Try it.** Open a few time steps with your two functions and compare them
with the source: a few values, a mean, the time stamps. Then draw the picture
for the website and look at it:

```bash
just card my-dataset     # writes recipes/my-dataset/card.webp
just check               # finds missing fields and every TODO
```

Is north up, are the coasts in the right place, do the printed values make
sense?

**6. Open a pull request.** The automatic check reads your recipe but does not
run it. Then someone from the team looks at the licence, the names, units and
time stamps, and the code.

**7. Convert and publish.** Either we convert, or you do (see below). A few
days come first, and both of us look at the result. Then everything is converted
and published. The dataset appears
in the [Data Browser and STAC Browser](https://waterpark.dkrz.de) after the
next crawl (twice a day), and in the list in the README after the merge.

## Good to know

- **Never commit** passwords, keys or paths in your home folder. The repository
  is public.
- **Never make up** a licence, citation, DOI or unit. If you cannot find it,
  leave `TODO`: the check fails on every `TODO` until someone fills it in.
- **You can convert it yourself, and keep it up to date?** That is the best
  case: you know when new data is ready. Say so in the issue; we arrange a key
  for one folder in the staging area (not for the hub). You write there, we
  check and publish. See [Keeping datasets up to date](Keeping-datasets-up-to-date)
  and [staging](https://github.com/freva-org/waterpark-recipes/blob/main/docs/staging.md).
- **Examples to copy from:** start from `template/`. Good examples are
  `cmorph-cdr` (simple download), `gpm-imerg` (needs a login), `icon-dream` (an
  unusual grid, two stores from one recipe), `nukleus` (many stores, regional).
  Do not copy `eerie`, `era5`, `nextgems` or `orcestra`: they are older than the
  recipe format.

## Changing a recipe later

| You want to | Do this |
|---|---|
| add new time steps | nothing in the recipe; see [Keeping datasets up to date](Keeping-datasets-up-to-date) |
| fix a published value, unit or attribute | add a new store with the next `wp`; keep the old one |
| use a new version of the source data | add a new store with the new name and `wp = 1` |
| change the code without changing any value | a normal pull request; say that values stay the same |

Why: see [The rules](The-rules).
