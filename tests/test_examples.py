"""The commented examples stay copies of real recipes, and pass the check."""

import ast
import tomllib
from pathlib import Path

import pytest

from recipe_tools.recipe import check_recipe

ROOT = Path(__file__).parent.parent
EXAMPLES = sorted(p for p in (ROOT / "examples").iterdir() if p.is_dir())


@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda p: p.name)
def test_example_has_the_values_of_the_recipe(folder: Path):
    real = ROOT / "recipes" / folder.name
    assert tomllib.loads((folder / "recipe.toml").read_text()) == tomllib.loads(
        (real / "recipe.toml").read_text()
    )


@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda p: p.name)
def test_example_has_the_code_of_the_recipe(folder: Path):
    real = ROOT / "recipes" / folder.name
    code = ast.dump(ast.parse((folder / "recipe.py").read_text()))
    assert code == ast.dump(ast.parse((real / "recipe.py").read_text()))


@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda p: p.name)
def test_example_passes_the_check(folder: Path):
    assert check_recipe(folder).errors == []


def test_examples_point_to_the_wiki():
    for folder in EXAMPLES:
        assert "wiki" in (folder / "recipe.toml").read_text()
        assert "wiki" in (folder / "recipe.py").read_text()
