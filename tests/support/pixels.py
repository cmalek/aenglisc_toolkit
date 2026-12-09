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


def _extreme_text_color(label: QWidget) -> QColor:
    """
    Return the pixel color farthest from the background.

    Thin or italic text is mostly anti-aliased blends, so the most frequent
    pixel color is not the text color; the farthest pixel is.
    """
    image = label.grab().toImage()
    background = QColor(image.pixelColor(0, 0))
    best, best_distance = background, -1
    for x in range(image.width()):
        for y in range(image.height()):
            color = image.pixelColor(x, y)
            distance = (
                abs(color.red() - background.red())
                + abs(color.green() - background.green())
                + abs(color.blue() - background.blue())
            )
            if distance > best_distance:
                best, best_distance = color, distance
    return best
