"""Screen-free checks of the pilot scenes and their Shot List entries."""
# ruff: noqa: S101

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from qtscreenshotter.check import ShotListChecker
from qtscreenshotter.scenes import (
    _cards,
    dialogs,
    get_scene,
    menus,
    scene_names,
    windows,
)
from qtscreenshotter.shotlist import ShotList

#: The repository root.
REPO = Path(__file__).resolve().parent.parent

#: Pilot Shot id -> (scene name, scene function).
PILOTS = {
    "light": ("main_window", windows.main_window),
    "heading-section-menu": ("mark_as_menu", menus.mark_as_menu),
    "heading-refused": ("refused_move_warning", dialogs.refused_move_warning),
}


@pytest.fixture(scope="module")
def shotlist() -> ShotList:
    """The real Shot List."""
    return ShotList.load(REPO / "doc" / "screenshots.toml")


@pytest.mark.parametrize("shot_id", sorted(PILOTS))
def test_pilot_shot_names_its_registered_scene(shotlist, shot_id) -> None:
    name, fn = PILOTS[shot_id]
    shot = shotlist.get(shot_id)
    assert shot.scene == name
    assert get_scene(name) is fn
    expected = (
        "The Institutes of Polity (2)"
        if shot_id == "heading-refused"
        else "Ælfric's Life of St. Edmund"
    )
    assert shot.project == expected
    assert shot.locator is not None
    assert shot.locator.expect


def test_check_reports_no_unknown_scene_for_pilots(shotlist) -> None:
    findings = ShotListChecker(REPO, shotlist, scene_names()).run()
    unknown = [f for f in findings if f.code == "unknown-scene"]
    assert [f for f in unknown if f.shot_id in PILOTS] == []


@pytest.mark.parametrize("module", [windows, menus, dialogs, _cards])
def test_scene_modules_import_oeapp_only_inside_functions(module) -> None:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    names = [a.name for n in top if isinstance(n, ast.Import) for a in n.names] + [
        n.module or "" for n in top if isinstance(n, ast.ImportFrom)
    ]
    assert not [n for n in names if n.startswith("oeapp")]
