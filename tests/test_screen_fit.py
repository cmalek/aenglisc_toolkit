"""Tests for ScreenFit, which fits window rectangles to a screen's usable area."""

from unittest.mock import patch

from PySide6.QtCore import QRect, QSize
from PySide6.QtGui import QGuiApplication

from oeapp.ui.screen_fit import ScreenFit

LAPTOP = QRect(0, 25, 1440, 875)


class _StubScreen:
    def __init__(self, rect: QRect) -> None:
        self._rect = rect

    def availableGeometry(self) -> QRect:  # noqa: N802
        return self._rect


def test_default_geometry_caps_at_ninety_percent_and_centres():
    assert ScreenFit(LAPTOP).default_geometry(1600, 800) == QRect(72, 69, 1296, 787)


def test_default_geometry_keeps_preferred_size_on_large_screen():
    fit = ScreenFit(QRect(0, 0, 2560, 1415))
    assert fit.default_geometry(1600, 800) == QRect(480, 307, 1600, 800)


def test_clamp_shrinks_and_moves_onto_screen():
    assert ScreenFit(LAPTOP).clamp(QRect(-50, 10, 2000, 1200)) == QRect(
        0, 25, 1440, 875
    )


def test_clamp_moves_overhanging_frame_back():
    assert ScreenFit(LAPTOP).clamp(QRect(1300, 700, 400, 300)) == QRect(
        1040, 600, 400, 300
    )


def test_clamp_leaves_fitting_frame_alone():
    frame = QRect(100, 100, 500, 400)
    assert ScreenFit(LAPTOP).clamp(frame) == frame


def test_bound_minimum_never_exceeds_available():
    assert ScreenFit(LAPTOP).bound_minimum(QSize(1500, 500)) == QSize(1440, 500)


def test_for_launch_screen_without_screens():
    with (
        patch.object(QGuiApplication, "screenAt", return_value=None),
        patch.object(QGuiApplication, "primaryScreen", return_value=None),
    ):
        geometry = ScreenFit.for_launch_screen().default_geometry(1600, 800)
    assert QRect(0, 0, 1920, 1080).contains(geometry)


def test_for_launch_screen_prefers_cursor_screen():
    cursor = _StubScreen(QRect(0, 0, 1000, 700))
    primary = _StubScreen(QRect(0, 0, 3000, 2000))
    with (
        patch.object(QGuiApplication, "screenAt", return_value=cursor),
        patch.object(QGuiApplication, "primaryScreen", return_value=primary),
    ):
        fit = ScreenFit.for_launch_screen()
    assert fit.available == QRect(0, 0, 1000, 700)


def test_for_widget_without_screen_uses_fallback():
    class _NoScreenWidget:
        def screen(self):
            return None

    fit = ScreenFit.for_widget(_NoScreenWidget())
    assert fit.available == QRect(0, 0, 1920, 1080)
