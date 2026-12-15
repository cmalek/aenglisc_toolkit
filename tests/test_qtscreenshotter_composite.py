"""Tests for composite building."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image
from qtscreenshotter.composite import CompositeBuilder
from qtscreenshotter.shotlist import Shot, ShotList

if TYPE_CHECKING:
    from pathlib import Path

RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 255)


def test_composite_splits_left_light_right_dark_at_split_fraction(
    tmp_path: Path,
) -> None:
    Image.new("RGBA", (100, 60), RED).save(tmp_path / "light.png")
    Image.new("RGBA", (100, 56), BLUE).save(tmp_path / "dark.png")
    shots = (
        Shot(id="light", file="l.png"),
        Shot(id="dark", file="d.png", theme="dark"),
        Shot(
            id="themes",
            file="t.png",
            kind="composite",
            inputs=("light", "dark"),
            split=0.4,
        ),
    )
    shotlist = ShotList(shots)
    path = CompositeBuilder(shotlist).build(shotlist.get("themes"), tmp_path)
    assert path == tmp_path / "themes.png"
    with Image.open(path) as out:
        assert out.size == (100, 56)
        assert out.getpixel((0, 0)) == RED
        assert out.getpixel((39, 55)) == RED
        assert out.getpixel((40, 0)) == BLUE
        assert out.getpixel((99, 55)) == BLUE


def test_composite_keeps_dpi_tag(tmp_path: Path) -> None:
    for name, colour in (("light", RED), ("dark", BLUE)):
        Image.new("RGBA", (100, 60), colour).save(
            tmp_path / f"{name}.png", dpi=(144, 144)
        )
    shots = (
        Shot(id="light", file="l.png"),
        Shot(id="dark", file="d.png", theme="dark"),
        Shot(id="themes", file="t.png", kind="composite", inputs=("light", "dark")),
    )
    shotlist = ShotList(shots)
    path = CompositeBuilder(shotlist).build(shotlist.get("themes"), tmp_path)
    with Image.open(path) as out:
        assert round(out.info["dpi"][0]) == 144
