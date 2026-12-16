"""Tests for joining grabbed images (ADR 0036)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QImage

from qtscreenshotter.scenes._stack import join_images

#: Pixel size of the test images.
SIZE = 10
#: Gap between joined images, in pixels.
GAP = 4


def _solid(color: str, width: int = SIZE, height: int = SIZE) -> QImage:
    """Return a solid image at device pixel ratio 2."""
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor(color))
    image.setDevicePixelRatio(2.0)
    return image


def test_vertical_join_keeps_pixels_and_ratio() -> None:
    """Stacked images keep their pixel size and the device pixel ratio."""
    out = join_images([_solid("red"), _solid("blue")], gap_px=GAP)
    assert (out.width(), out.height()) == (SIZE, 2 * SIZE + GAP)
    assert out.devicePixelRatio() == 2.0
    assert QColor(out.pixel(0, 0)) == QColor("red")
    assert QColor(out.pixel(0, SIZE + GAP)) == QColor("blue")
    assert out.pixelColor(0, SIZE + 1).alpha() == 0


def test_horizontal_join_pads_the_shorter_image() -> None:
    """Side by side images share the taller height; the rest is transparent."""
    out = join_images(
        [_solid("red"), _solid("blue", height=2 * SIZE)], vertical=False, gap_px=GAP
    )
    assert (out.width(), out.height()) == (2 * SIZE + GAP, 2 * SIZE)
    assert out.pixelColor(0, SIZE + 1).alpha() == 0
    assert QColor(out.pixel(SIZE + GAP, SIZE + 1)) == QColor("blue")
