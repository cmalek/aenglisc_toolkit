"""Pixel-level helpers for asserting how a widget actually renders."""

from collections import Counter

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget


def _pixel(widget: QWidget, x: int, y: int) -> QColor:
    """Return the color of the pixel at ``(x, y)`` in a grab of ``widget``."""
    return widget.grab().toImage().pixelColor(x, y)


def _dominant_text_color(label: QWidget) -> QColor:
    """
    Return the most frequent pixel color that differs from the background.

    The background is taken from the top-left corner pixel.
    """
    image = label.grab().toImage()
    background = image.pixelColor(0, 0).rgb()
    counts: Counter[int] = Counter(
        image.pixel(x, y)
        for x in range(image.width())
        for y in range(image.height())
        if image.pixel(x, y) != background
    )
    return QColor(counts.most_common(1)[0][0])
