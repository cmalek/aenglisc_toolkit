"""Tests for the qtscreenshotter ``bootstrap`` command."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image
from qtscreenshotter.bootstrap import Bootstrapper
from qtscreenshotter.cli import main
from qtscreenshotter.shotlist import ShotList

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

_STATIC = "doc/source/_static"


def _png(root: Path, name: str, size: tuple[int, int], dpi: float | None) -> None:
    path = root / _STATIC / name
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", size, "white")
    if dpi is None:
        image.save(path)
    else:
        image.save(path, dpi=(dpi, dpi))


def _build(root: Path) -> ShotList:
    text = Bootstrapper(root).build()
    toml = root / "out.toml"
    toml.write_text(text, encoding="utf-8")
    return ShotList.load(toml)


def test_retina_is_halved(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png", (800, 600), 143.9926)
    shot = _build(tmp_path).get("a")
    assert (shot.width, shot.height) == (400, 300)
    assert shot.file == "screenshot-a.png"
    assert not shot.needs_review


def test_non_retina_keeps_pixels_and_needs_review(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-odd.png", (601, 730), 72.009)
    _png(tmp_path, "screenshot-ninety.png", (500, 400), 96.012)
    shots = _build(tmp_path)
    odd = shots.get("odd")
    assert (odd.width, odd.height) == (601, 730)
    assert odd.needs_review
    ninety = shots.get("ninety")
    assert (ninety.width, ninety.height) == (500, 400)
    assert ninety.needs_review


def test_no_dpi_needs_review(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-nodpi.png", (320, 200), None)
    shot = _build(tmp_path).get("nodpi")
    assert (shot.width, shot.height) == (320, 200)
    assert shot.needs_review


def test_kinds_and_theme(tmp_path: Path) -> None:
    for name in ("pdf-glossary", "heading-pdf", "themes", "light", "dark"):
        _png(tmp_path, f"screenshot-{name}.png", (800, 600), 143.9926)
    shots = _build(tmp_path)
    assert shots.get("pdf-glossary").kind == "manual"
    assert shots.get("heading-pdf").kind == "manual"
    themes = shots.get("themes")
    assert themes.kind == "composite"
    assert themes.inputs == ("light", "dark")
    assert shots.get("dark").theme == "dark"
    assert shots.get("light").theme == "light"
    assert shots.get("light").scene is None


def test_ignores_other_images(tmp_path: Path) -> None:
    _png(tmp_path, "logo.png", (10, 10), 143.9926)
    assert _build(tmp_path).shots == ()


def test_cli_writes_and_refuses_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _png(tmp_path, "screenshot-a.png", (800, 600), 143.9926)
    args = ["--repo", str(tmp_path), "bootstrap"]
    assert main(args) == 0
    target = tmp_path / "doc/screenshots.toml"
    assert ShotList.load(target).get("a").width in {400}
    target.write_text("# mine\n", encoding="utf-8")
    assert main(args) == 1
    assert target.read_text(encoding="utf-8") == "# mine\n"
    assert "already exists" in capsys.readouterr().err
