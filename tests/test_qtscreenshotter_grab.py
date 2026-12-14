"""Tests for the qtscreenshotter screen grabber (ADR 0036, D1)."""
# ruff: noqa: S101

from __future__ import annotations

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage
from qtscreenshotter.worker.grab import GrabError, ScreenGrabber


class FakeScreen:
    """A QScreen stand-in with a fixed ratio and available geometry."""

    def __init__(self, dpr: float = 2.0, available: QRect | None = None) -> None:
        self.dpr = dpr
        self.available = available or QRect(0, 0, 1512, 945)

    def devicePixelRatio(self) -> float:  # noqa: N802
        return self.dpr

    def availableGeometry(self) -> QRect:  # noqa: N802
        return self.available


def noisy_image(rect: QRect) -> QImage:
    """Return a 2x image whose pixels vary strongly."""
    image = QImage(rect.width() * 2, rect.height() * 2, QImage.Format.Format_RGB32)
    for y in range(image.height()):
        for x in range(image.width()):
            image.setPixelColor(x, y, QColor((x * 37) % 256, (y * 53) % 256, 128))
    return image


def flat_image(rect: QRect, *, jitter: bool = False) -> QImage:
    """Return a 2x image of one colour, optionally with a single-level ripple."""
    image = QImage(rect.width() * 2, rect.height() * 2, QImage.Format.Format_RGB32)
    image.fill(QColor(40, 90, 160))
    if jitter:
        for x in range(0, image.width(), 7):
            image.setPixelColor(x, 0, QColor(41, 90, 160))
    return image


def test_grab_returns_image_from_source():
    """A valid grab returns the source image unchanged (no resampling)."""
    rect = QRect(10, 20, 30, 20)
    grabber = ScreenGrabber(FakeScreen(), source=noisy_image)
    image = grabber.grab(rect)
    assert (image.width(), image.height()) == (60, 40)


def test_grab_rejects_non_2x_screen():
    """A 1x screen fails every grab, saying a 2x screen is needed."""
    grabber = ScreenGrabber(FakeScreen(dpr=1.0), source=noisy_image)
    with pytest.raises(GrabError, match="needs a 2x screen"):
        grabber.grab(QRect(0, 0, 10, 10))


def test_grab_rejects_region_larger_than_available_geometry():
    """The message names both the needed and the offered size in points."""
    screen = FakeScreen(available=QRect(0, 25, 1440, 875))
    grabber = ScreenGrabber(screen, source=noisy_image)
    with pytest.raises(GrabError) as exc:
        grabber.grab(QRect(0, 25, 1500, 900))
    assert "1500x900pt" in str(exc.value)
    assert "1440x875pt" in str(exc.value)


def test_grab_rejects_blank_image():
    """A uniform-colour capture fails."""
    grabber = ScreenGrabber(FakeScreen(), source=flat_image)
    with pytest.raises(GrabError):
        grabber.grab(QRect(0, 0, 40, 30))


@pytest.mark.parametrize("jitter", [False, True])
def test_blank_detection_names_screen_recording_permission(jitter):
    """Uniform or near-uniform (stddev < 1.0) images name the permission."""
    grabber = ScreenGrabber(
        FakeScreen(), source=lambda rect: flat_image(rect, jitter=jitter)
    )
    with pytest.raises(GrabError, match="Screen Recording"):
        grabber.grab(QRect(0, 0, 40, 30))
