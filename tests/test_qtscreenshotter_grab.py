"""Tests for the qtscreenshotter screen grabber (ADR 0036, D1)."""
# ruff: noqa: S101

from __future__ import annotations

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from qtscreenshotter.worker.grab import GrabError, ScreenGrabber, pick_capture_screen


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


def gradient_image(rect: QRect, scale: float = 2.0) -> QImage:
    """Return a ``scale``-sized image painted with a fast diagonal gradient."""
    width, height = round(rect.width() * scale), round(rect.height() * scale)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    gradient = QLinearGradient(0, 0, width, height)
    gradient.setColorAt(0, QColor(0, 0, 0))
    gradient.setColorAt(1, QColor(255, 200, 100))
    painter = QPainter(image)
    painter.fillRect(image.rect(), gradient)
    painter.end()
    return image


def test_grab_accepts_exact_2x_full_window_size():
    """A 1337x1006pt rect with a 2674x2012px image passes at that exact size."""
    screen = FakeScreen(available=QRect(0, 0, 1512, 1100))
    grabber = ScreenGrabber(screen, source=gradient_image)
    image = grabber.grab(QRect(0, 0, 1337, 1006))
    assert (image.width(), image.height()) == (2674, 2012)


def test_grab_rejects_image_not_exactly_2x():
    """A 1x-sized capture fails naming both pixel sizes; nothing is resampled."""
    grabber = ScreenGrabber(
        FakeScreen(), source=lambda rect: gradient_image(rect, scale=1.0)
    )
    with pytest.raises(GrabError) as exc:
        grabber.grab(QRect(0, 0, 40, 30))
    assert "40x30px" in str(exc.value)
    assert "80x60px" in str(exc.value)
    assert "resampled" in str(exc.value)


def test_null_image_reports_screen_recording_not_size():
    """A null capture names the permission rather than a size mismatch."""
    grabber = ScreenGrabber(FakeScreen(), source=lambda _rect: QImage())
    with pytest.raises(GrabError, match="Screen Recording"):
        grabber.grab(QRect(0, 0, 40, 30))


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


def test_pick_capture_screen_keeps_window_screen_when_2x():
    """A window already on a 2x screen stays there."""
    current, other = FakeScreen(2.0), FakeScreen(2.0)
    assert pick_capture_screen([other, current], current, 2.0) is current


def test_pick_capture_screen_moves_to_first_2x_screen():
    """On a desk with a 1x primary monitor the first 2x screen is chosen."""
    primary, retina, side = FakeScreen(1.0), FakeScreen(2.0), FakeScreen(1.0)
    assert pick_capture_screen([primary, retina, side], primary, 2.0) is retina


def test_pick_capture_screen_falls_back_when_no_2x_screen():
    """Without a 2x screen the window's screen is kept (grabs then fail)."""
    primary, side = FakeScreen(1.0), FakeScreen(1.0)
    assert pick_capture_screen([primary, side], primary, 2.0) is primary


def test_grab_refuses_when_something_else_is_in_view(monkeypatch):
    """An obstruction fails the grab instead of capturing another window."""
    monkeypatch.setattr("qtscreenshotter.worker.grab.VISIBLE_WAIT_MS", 40)
    monkeypatch.setattr("qtscreenshotter.worker.grab.VISIBLE_POLL_MS", 10)
    raised: list[int] = []
    grabber = ScreenGrabber(
        FakeScreen(),
        source=noisy_image,
        obstructions=lambda _rect: ["another Space is showing"],
        bring_forward=lambda: raised.append(1),
    )
    with pytest.raises(GrabError, match="another Space is showing"):
        grabber.grab(QRect(0, 0, 30, 20))
    assert raised


def test_grab_proceeds_once_the_window_is_raised(monkeypatch):
    """Raising the window clears the obstruction and the grab goes ahead."""
    monkeypatch.setattr("qtscreenshotter.worker.grab.VISIBLE_POLL_MS", 1)
    state = {"raised": False}
    grabber = ScreenGrabber(
        FakeScreen(),
        source=noisy_image,
        obstructions=lambda _rect: [] if state["raised"] else ["covered"],
        bring_forward=lambda: state.update(raised=True),
    )
    assert not grabber.grab(QRect(0, 0, 30, 20)).isNull()


def test_grab_discards_image_if_obstructed_during_grab():
    """Something moving in mid-grab rejects the possibly polluted image."""
    answers = iter([[], ["covered"]])
    grabber = ScreenGrabber(
        FakeScreen(), source=noisy_image, obstructions=lambda _rect: next(answers)
    )
    with pytest.raises(GrabError, match="covered"):
        grabber.grab(QRect(0, 0, 30, 20))
