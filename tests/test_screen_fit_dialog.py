"""Tests for ``ScreenFit.dialog_size``."""

from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QRect, QSize


def test_dialog_size_caps_to_ninety_percent_of_available_height() -> None:
    fit = ScreenFit(QRect(0, 0, 1280, 700))
    assert fit.dialog_size(QSize(560, 760)) == QSize(560, 630)


def test_dialog_size_honours_ceiling_width_and_leaves_small_dialogs_alone() -> None:
    fit = ScreenFit(QRect(0, 0, 1920, 1080))
    assert fit.dialog_size(QSize(1000, 500), ceiling_width=820) == QSize(820, 500)
    assert fit.dialog_size(QSize(400, 300)) == QSize(400, 300)


def test_dialog_size_never_exceeds_the_screen_on_tiny_displays() -> None:
    fit = ScreenFit(QRect(0, 0, 400, 300))
    size = fit.dialog_size(QSize(2000, 2000), ceiling_width=1500)
    assert size.width() <= int(400 * ScreenFit.DEFAULT_FRACTION)
    assert size.height() <= int(300 * ScreenFit.DEFAULT_FRACTION)
    assert size == QSize(360, 270)


def test_dialog_size_ceiling_none_is_ignored() -> None:
    fit = ScreenFit(QRect(0, 0, 1920, 1080))
    assert fit.dialog_size(QSize(1000, 500), ceiling_width=None) == QSize(1000, 500)
