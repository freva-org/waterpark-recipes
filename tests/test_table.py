import shutil
from pathlib import Path

import pytest

from recipe_tools.cli import main
from recipe_tools.table import END, START, replace, table

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "tests" / "example" / "cmorph-cdr"


def repository(tmp_path: Path) -> Path:
    shutil.copytree(EXAMPLE, tmp_path / "recipes" / "cmorph-cdr")
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    return tmp_path


def test_one_row_per_recipe(tmp_path: Path):
    lines = table(repository(tmp_path)).splitlines()
    assert len(lines) == 3
    assert "](recipes/cmorph-cdr)" in lines[2]
    assert "| observations |" in lines[2]


def test_legacy_recipes_are_left_out(tmp_path: Path):
    assert len(table(repository(tmp_path), legacy={"cmorph-cdr"}).splitlines()) == 2


def test_replace_keeps_the_rest():
    text = f"before\n{START}\nold\n{END}\nafter\n"
    assert replace(text, "new") == f"before\n{START}\nnew\n{END}\nafter\n"
    with pytest.raises(ValueError, match="markers"):
        replace("no markers", "new")


def test_write_then_check(tmp_path: Path):
    root = repository(tmp_path)
    readme = root / "README.md"
    readme.write_text(f"# x\n\n{START}\n{END}\n")
    args = ["table", "--root", str(root)]
    assert main([*args, "--check", str(readme)]) == 1
    assert main([*args, "--write", str(readme)]) == 0
    assert main([*args, "--check", str(readme)]) == 0
    assert "cmorph-cdr" in readme.read_text()
