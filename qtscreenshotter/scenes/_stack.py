"""Join several grabbed images into one Shot image."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter

if TYPE_CHECKING:
    from collections.abc import Sequence


def join_images(
    images: Sequence[QImage], *, vertical: bool = True, gap_px: int = 0
) -> QImage:
    """
    Place images one after another, aligned at the top left.

    The result keeps the inputs' device pixel ratio, so a Shot's declared
    size in points stays half its pixel size. Space the images do not fill is
    transparent.

    Args:
        images: The images, in order. They share one device pixel ratio.

    Keyword Args:
        vertical: Stack top to bottom when true, else left to right.
        gap_px: Space between images, in pixels.

    Returns:
        The joined image.

    """
    ratio = images[0].devicePixelRatio()
    gaps = gap_px * (len(images) - 1)
    if vertical:
        width = max(i.width() for i in images)
        height = sum(i.height() for i in images) + gaps
    else:
        width = sum(i.width() for i in images) + gaps
        height = max(i.height() for i in images)
    out = QImage(width, height, QImage.Format.Format_ARGB32)
    out.fill(Qt.GlobalColor.transparent)
    out.setDevicePixelRatio(1.0)
    painter = QPainter(out)
    offset = QPoint(0, 0)
    for image in images:
        # Drawn as raw pixels: a ratio of 2 would shrink it to its point size.
        raw = image.copy()
        raw.setDevicePixelRatio(1.0)
        painter.drawImage(offset, raw)
        step = image.height() if vertical else image.width()
        offset += QPoint(0, step + gap_px) if vertical else QPoint(step + gap_px, 0)
    painter.end()
    out.setDevicePixelRatio(ratio)
    return out
