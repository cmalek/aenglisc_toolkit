"""Tests for the qtscreenshotter ``check`` command."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image
from qtscreenshotter.check import ShotListChecker
from qtscreenshotter.cli import main
from qtscreenshotter.shotlist import Shot, ShotList

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

_STATIC = "doc/source/_static"


def _png(root: Path, name: str, size: tuple[int, int] = (2674, 2012)) -> None:
    path = root / _STATIC / name
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size).save(path)


def _doc(root: Path, *names: str) -> None:
    path = root / "doc/source/index.rst"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(f".. image:: /_static/{n}\n" for n in names), encoding="utf-8"
    )


def _shot(shot_id: str = "a", **kw: object) -> Shot:
    kw.setdefault("file", f"screenshot-{shot_id}.png")
    kw.setdefault("width", 1337)
    kw.setdefault("height", 1006)
    kw.setdefault("scene", "s")
    return Shot(id=shot_id, **kw)  # type: ignore[arg-type]


def _codes(root: Path, shots: list[Shot], scenes: frozenset[str]) -> list[str]:
    checker = ShotListChecker(root, ShotList(tuple(shots)), scenes)
    return [f.code for f in checker.run()]


def test_clean_list_has_no_findings(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png")
    _doc(tmp_path, "screenshot-a.png")
    assert _codes(tmp_path, [_shot()], frozenset({"s"})) == []


def test_unregistered_reference(tmp_path: Path) -> None:
    _doc(tmp_path, "screenshot-x.png")
    assert _codes(tmp_path, [], frozenset()) == ["unregistered-reference"]


def test_orphan_file(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-o.png")
    assert _codes(tmp_path, [], frozenset()) == ["orphan-file"]


def test_unreferenced_entry(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png")
    assert _codes(tmp_path, [_shot()], frozenset({"s"})) == ["unreferenced-entry"]


def test_composite_inputs_need_no_reference(tmp_path: Path) -> None:
    for n in ("a", "b", "c"):
        _png(tmp_path, f"screenshot-{n}.png")
    _doc(tmp_path, "screenshot-c.png")
    shots = [
        _shot("a"),
        _shot("b"),
        _shot("c", kind="composite", scene=None, inputs=("a", "b")),
    ]
    assert _codes(tmp_path, shots, frozenset({"s"})) == []


def test_unknown_scene(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png")
    _doc(tmp_path, "screenshot-a.png")
    assert _codes(tmp_path, [_shot()], frozenset()) == ["unknown-scene"]


def test_shot_without_scene_is_not_a_finding(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png")
    _doc(tmp_path, "screenshot-a.png")
    assert _codes(tmp_path, [_shot(scene=None)], frozenset()) == []


def test_missing_image(tmp_path: Path) -> None:
    _doc(tmp_path, "screenshot-a.png")
    assert _codes(tmp_path, [_shot()], frozenset({"s"})) == ["missing-image"]


def test_size_mismatch_uses_2x_and_tolerance(tmp_path: Path) -> None:
    _doc(tmp_path, "screenshot-a.png")
    scenes = frozenset({"s"})
    _png(tmp_path, "screenshot-a.png", (2674, 2012))
    assert _codes(tmp_path, [_shot()], scenes) == []
    _png(tmp_path, "screenshot-a.png", (2677, 2012))
    assert _codes(tmp_path, [_shot()], scenes) == ["size-mismatch"]
    assert _codes(tmp_path, [_shot(size_tolerance=1)], scenes) == ["size-mismatch"]
    assert _codes(tmp_path, [_shot(size_tolerance=2)], scenes) == []
    _png(tmp_path, "screenshot-a.png", (2679, 2012))
    assert _codes(tmp_path, [_shot(size_tolerance=2)], scenes) == ["size-mismatch"]


def test_manual_shots_skip_scene_and_size_checks(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png", (10, 10))
    _doc(tmp_path, "screenshot-a.png")
    shot = _shot(kind="manual", scene="nope", width=None, height=None)
    assert _codes(tmp_path, [shot], frozenset()) == []


def test_cli_check_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "doc").mkdir()
    toml = tmp_path / "doc/screenshots.toml"
    toml.write_text("", encoding="utf-8")
    args = ["--repo", str(tmp_path), "--shotlist", str(toml), "check"]
    assert main(args) == 0
    _doc(tmp_path, "screenshot-x.png")
    assert main(args) == 1
    assert "unregistered-reference" in capsys.readouterr().err
