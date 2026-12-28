import shutil
import tomllib
from pathlib import Path

import pytest

from recipe_tools.cli import main
from recipe_tools.drs import root_and_pattern

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "tests" / "example" / "cmorph-cdr"


def repository(tmp_path: Path) -> Path:
    shutil.copytree(EXAMPLE, tmp_path / "recipes" / "cmorph-cdr")
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    return tmp_path


def test_recipe_becomes_a_dataset(tmp_path: Path):
    root, out = repository(tmp_path), tmp_path / "drs"
    assert main(["drs", str(out), "--root", str(root)]) == 0
    config = tomllib.loads((out / "datasets.toml").read_text())
    recipe = tomllib.loads((EXAMPLE / "recipe.toml").read_text())
    dataset = config["cmorph-cdr"]
    assert dataset["root_path"] == (
        "s3://observations/atmos/gridded/satellite/noaa-cpc/cmorph"
    )
    assert dataset["glob_pattern"] == "cmorph-cdr-v1-0-wp*.zarr"
    assert dataset["storage_options"]["anon"] is True
    assert dataset["stac"]["license"] == recipe["licence"]["spdx"]
    assert dataset["stac"]["providers"][0]["name"] == recipe["source"]["institution"]
    assert (out / dataset["stac"]["picture"]).read_bytes() == (
        EXAMPLE / "card.webp"
    ).read_bytes()


def test_texts_fall_back_to_the_recipe(tmp_path: Path):
    root = repository(tmp_path)
    path = root / "recipes/cmorph-cdr/recipe.toml"
    text = path.read_text()
    assert "[display]" not in text
    (root / "recipes/cmorph-cdr/card.webp").unlink()
    assert main(["drs", str(tmp_path / "drs"), "--root", str(root)]) == 0
    recipe = tomllib.loads(text)
    config = tomllib.loads((tmp_path / "drs/datasets.toml").read_text())
    stac = config["cmorph-cdr"]["stac"]
    assert stac["title"] == recipe["recipe"]["title"]
    assert stac["description"] == recipe["source"]["description"]
    assert "picture" not in stac


def test_display_wins_and_a_link_needs_one_doi(tmp_path: Path):
    root = repository(tmp_path)
    path = root / "recipes/cmorph-cdr/recipe.toml"
    text = path.read_text().replace("[source]", '[source]\ndoi = "10.1/a 10.1/b"')
    path.write_text(f'{text}\n[display]\ntitle = "CMORPH"\n')
    assert main(["drs", str(tmp_path / "drs"), "--root", str(root)]) == 0
    config = tomllib.loads((tmp_path / "drs/datasets.toml").read_text())
    assert config["cmorph-cdr"]["stac"]["title"] == "CMORPH"
    assert config["cmorph-cdr"]["stac"]["doi"] == "10.1/a"


def test_retired_recipes_are_left_out(tmp_path: Path):
    root = repository(tmp_path)
    path = root / "recipes/cmorph-cdr/recipe.toml"
    status = tomllib.loads(path.read_text())["recipe"]["status"]
    path.write_text(path.read_text().replace(f'"{status}"', '"retired"', 1))
    assert main(["drs", str(tmp_path / "drs"), "--root", str(root)]) == 0
    assert tomllib.loads((tmp_path / "drs/datasets.toml").read_text()) == {}


def test_all_recipes_can_be_written(tmp_path: Path):
    assert main(["drs", str(tmp_path), "--root", str(ROOT)]) == 0
    config = tomllib.loads((tmp_path / "datasets.toml").read_text())
    assert config["nukleus"]["root_path"].startswith("s3://regional/atmos/cordex")


def test_stores_in_several_folders():
    root, pattern = root_and_pattern(
        ["regional/a/hist/x-wp1.zarr", "regional/a/ssp/x-wp2.zarr"]
    )
    assert (root, pattern) == ("regional/a", "x-wp*.zarr")
    with pytest.raises(ValueError, match="different buckets"):
        root_and_pattern(["global/a/x-wp1.zarr", "regional/a/x-wp1.zarr"])
