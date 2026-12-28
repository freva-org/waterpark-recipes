"""Write the recipes as a DRS config of metadata-crawler, for ``recipes drs``.

The catalogue action of freva-org/waterpark (``actions/catalogue``) builds a STAC
catalogue from it: one dataset section for each recipe, with its texts
and its picture in the ``stac`` table.
"""

from __future__ import annotations

import json
import shutil
import tomllib
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from .display import CARD
from .recipe import store_path

CONFIG = "datasets.toml"
HEAD = "# Written by `recipes drs` from the recipes. Do not edit: change the recipe.\n"


def root_and_pattern(paths: Collection[str]) -> tuple[str, str]:
    """Return the folder all stores are in, and a pattern for their names.

    The pattern has every version, so that a new one is found without a change
    here, and leaves out other datasets in the same folder.
    """
    folders = [path.split("/")[:-1] for path in paths]
    common = []
    for parts in zip(*folders, strict=False):
        if len(set(parts)) > 1:
            break
        common.append(parts[0])
    if not common:
        raise ValueError("the stores are in different buckets")
    names = {path.rsplit("/", 1)[1].rsplit("-wp", 1)[0] for path in paths}
    return "/".join(common), "|".join(f"{name}-wp*.zarr" for name in sorted(names))


def stac(recipe: Mapping[str, Any]) -> dict[str, Any]:
    """Return the ``stac`` table: what the catalogue says about a recipe."""
    shown = recipe.get("display", {})
    source = recipe["source"]
    table = {
        "title": shown.get("title") or recipe["recipe"]["title"],
        "description": shown.get("summary") or source["description"],
        "license": recipe["licence"]["spdx"],
        "providers": [{"name": source["institution"], "roles": ["producer"]}],
    }
    # Some recipes name one DOI for each product; a link needs one.
    doi = next(iter(str(source.get("doi", "")).split()), None)
    for key, value in (("docs", shown.get("docs")), ("doi", doi)):
        if value:
            table[key] = value
    return table


def _value(value: object) -> str:
    """Return a value as TOML. Texts, numbers and lists are the same in JSON."""
    if isinstance(value, dict):
        inner = ", ".join(f"{key} = {_value(item)}" for key, item in value.items())
        return f"{{ {inner} }}"
    if isinstance(value, list):
        return f"[{', '.join(_value(item) for item in value)}]"
    return json.dumps(value, ensure_ascii=False)


def _table(name: str, values: Mapping[str, object]) -> str:
    lines = [f"{key} = {_value(value)}" for key, value in values.items()]
    return "\n".join([f"[{name}]", *lines]) + "\n"


def section(recipe: Mapping[str, Any], endpoint: str, drs_format: str) -> str:
    """Return the dataset section of a recipe. Raises ``ValueError``."""
    name = recipe["recipe"]["name"]
    root, pattern = root_and_pattern([store_path(s) for s in recipe["store"]])
    return "\n".join(
        (
            _table(
                name,
                {
                    "root_path": f"s3://{root}",
                    "drs_format": drs_format,
                    "fs_type": "s3",
                    "glob_pattern": pattern,
                },
            ),
            _table(f"{name}.storage_options", {"endpoint_url": endpoint, "anon": True}),
            _table(f"{name}.stac", stac(recipe)),
        )
    )


def write(
    root: Path, out: Path, endpoint: str, drs_format: str, legacy: Collection[str]
) -> list[str]:
    """Write the config and the pictures to *out*. Return the names of the recipes.

    Retired recipes and those in the old format are left out.
    """
    names, sections, pictures = [], [], {}
    for path in sorted((root / "recipes").glob("*/recipe.toml")):
        if path.parent.name in legacy:
            continue
        recipe = tomllib.loads(path.read_text("utf-8"))
        if recipe["recipe"]["status"] == "retired":
            continue
        name = recipe["recipe"]["name"]
        try:
            text = section(recipe, endpoint, drs_format)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        card = path.with_name(CARD)
        if card.is_file():
            pictures[f"{name}{card.suffix}"] = card
            text += f"picture = {_value(f'{name}{card.suffix}')}\n"
        names.append(name)
        sections.append(text)
    out.mkdir(parents=True, exist_ok=True)
    (out / CONFIG).write_text("\n".join([HEAD, *sections]), "utf-8")
    for target, card in pictures.items():
        shutil.copyfile(card, out / target)
    return names
