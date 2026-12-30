"""The table of datasets in the README, made from the recipes.

``recipes table --write README.md`` replaces the lines between the two markers
below with one row per recipe. Recipes in the old format are left out.
"""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from .recipe import run_options

START = "<!-- recipes table: start (written by `recipes table`, do not edit) -->"
END = "<!-- recipes table: end -->"
HEAD = (
    "| Dataset | Recipe | Kind | Period | Stores | Status |\n|---|---|---|---|---|---|"
)


def _period(recipe: Mapping[str, Any]) -> str:
    """First and last month of all time ranges of the recipe, or ''."""
    starts, ends = [], []
    for store in recipe.get("store", []):
        times = run_options(recipe, store).get("time", {})
        for value in times.values() if isinstance(times, dict) else ():
            if isinstance(value, list) and len(value) == 2:
                starts.append(str(value[0])[:7])
                ends.append(str(value[1])[:7])
    if not starts:
        return ""
    return f"{min(starts)} to {max(ends)}"


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def row(folder: str, recipe: Mapping[str, Any]) -> str:
    """Return one line of the table."""
    shown = recipe.get("display", {})
    title = shown.get("title") or recipe["recipe"]["title"]
    stores = [s for s in recipe.get("store", []) if isinstance(s, dict)]
    kinds = ", ".join(sorted({str(s.get("kind", "")) for s in stores} - {""}))
    cells = [
        f"[{_cell(title)}](recipes/{folder})",
        f"`{folder}`",
        kinds,
        _period(recipe),
        str(len(stores)),
        _cell(recipe["recipe"].get("status", "")),
    ]
    return "| " + " | ".join(cells) + " |"


def table(root: Path, legacy: Collection[str] = ()) -> str:
    """Return the whole table, sorted by recipe folder."""
    lines = [HEAD]
    for path in sorted((root / "recipes").glob("*/recipe.toml")):
        if path.parent.name in legacy:
            continue
        recipe = tomllib.loads(path.read_text("utf-8"))
        lines.append(row(path.parent.name, recipe))
    return "\n".join(lines)


def replace(text: str, new_table: str) -> str:
    """*text* with the table between the markers replaced. Raises ``ValueError``."""
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError(f"needs the two markers once each:\n{START}\n{END}")
    before, rest = text.split(START)
    _, after = rest.split(END)
    return f"{before}{START}\n{new_table}\n{END}{after}"
