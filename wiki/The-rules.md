# The rules

## Published data never changes

You can add new time steps at the end of a dataset. Anything else, a corrected
value, another unit, a filled gap, other chunk sizes, becomes a **new version
next to the old one**.

Why: people cite a dataset and expect the same numbers next year. And parts of
a dataset may move to tape, where a changed file and its tape copy would no
longer agree.

## Names and versions

```
<product>[-<variant>]-<source version>-wp<N>.zarr
gpm-imerg-final-v07b-wp1.zarr
```

There are two version numbers, and they are independent:

| | Comes from | Changes when |
|---|---|---|
| source version (`v07b`) | the provider | the provider releases a new version: a new store, starting at `wp1` |
| `wpN` (Waterpark conversion N) | us | we change anything in data that is already written: `wp2`, `wp3`, ... |

| Change | Same store? |
|---|---|
| new time steps at the end | yes |
| corrected values, units or attributes | no, next `wp` |
| other chunks, compression or groups | no, next `wp` |
| a variable added | no, next `wp` |
| a gap in the middle filled | no, next `wp` |

A store ends at its last real time step. It never has empty steps at the end
"for later": filling them would change published values.

## Where a store goes

The path says what the data is, from general to specific:

```
observations/<realm>/<form>/<platform>/<institute>/<product>/<store>
reanalysis/<realm>/<institute>/<product>/<store>
regional/<realm>/<project>/<domain>/<experiment>/<store>
global/<realm>/<project>/<experiment>/<store>
```

Only lowercase letters, digits and hyphens. The allowed words for realm, form
and platform are in the
[store rules](https://github.com/freva-org/waterpark-recipes/blob/main/docs/store-rules.md).
If nothing fits, say so in the issue: we extend the list rather than pick the
nearest wrong word.

## One recipe per product

All stores of one product (for example ICON-DREAM Global and ICON-DREAM EU, or
the five members of ORAS5) belong into **one recipe** with several stores. The
catalogue shows one text and one picture per product, taken from its recipe;
two recipes for one product would compete for it.

## Licences

We only publish data whose licence allows sharing converted data. The licence,
citation and DOI come from the provider's own pages, never from memory or a
summary. Each recipe records them in `LICENSE-DATA.md`, and every store carries
them in its attributes.
