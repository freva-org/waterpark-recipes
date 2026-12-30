# Examples

Real recipes with comments on every part, to read before writing your own.

| Example | Shows |
|---|---|
| [cmorph-cdr](cmorph-cdr) | the simple case: one store, files over HTTP, a coarser daily group, every table of `recipe.toml` |
| [oras5](oras5) | five stores from one recipe (`store=`), local files, fixed fields, `grid()` and `cell_area()` for an ocean grid, `check_weight`, `keepbits` |

The values and code are the same as in `recipes/cmorph-cdr` and
`recipes/oras5`: only comments are added. `tests/test_examples.py` checks that,
so if a recipe changes, its example has to change too.

These folders are not recipes: `recipes check`, the README table and the
catalogue only look at `recipes/`. Start a new recipe with `just new <name>`.

The explanation of every key is in the wiki:
[The recipe.toml file](https://github.com/freva-org/waterpark-recipes/wiki/The-recipe-toml-file),
and code skeletons in [Recipe examples](https://github.com/freva-org/waterpark-recipes/wiki/Recipe-examples).
