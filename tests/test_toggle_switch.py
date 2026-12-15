"""Tests for ``ToggleSwitch`` (state, input and sampled pixels)."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

import pytest
from oeapp.ui.theming import apply_theme, theme
from oeapp.ui.toggle_switch import ToggleSwitch
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

pytestmark = pytest.mark.usefixtures("qapp")


def _render(switch: ToggleSwitch) -> QImage:
    switch.resize(switch.sizeHint())
    image = QImage(switch.size(), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    switch.render(image)
    return image


def test_switch_toggles_on_space_and_click_and_label_click(qtbot):
    switch = ToggleSwitch("Live")
    qtbot.addWidget(switch)
    switch.resize(switch.sizeHint())
    switch.show()
    assert not switch.isChecked()
    switch.setFocus()
    QTest.keyClick(switch, Qt.Key.Key_Space)
    assert switch.isChecked()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(10, 9))
    assert not switch.isChecked()
    QTest.mouseClick(
        switch, Qt.MouseButton.LeftButton, pos=QPoint(switch.width() - 4, 9)
    )
    assert switch.isChecked()
    assert switch.accessibleName() == "Live"


@pytest.mark.parametrize("name", ["dark", "light"])
def test_switch_colours_off_and_on(qtbot, name):
    apply_theme(name)
    palette = theme().current()
    switch = ToggleSwitch("Live")
    qtbot.addWidget(switch)
    mid = switch.sizeHint().height() // 2
    off = _render(switch)
    assert off.pixelColor(26, mid) == QColor(palette.input_border)
    assert off.pixelColor(9, mid) == QColor(palette.muted)
    switch.setChecked(True)
    on = _render(switch)
    assert on.pixelColor(5, mid) == QColor(palette.accent)
    assert on.pixelColor(21, mid) == QColor(palette.on_accent)


def test_switch_size_hint_track_is_30x18(qtbot):
    switch = ToggleSwitch("Live")
    qtbot.addWidget(switch)
    text_width = switch.fontMetrics().horizontalAdvance("Live")
    hint = switch.sizeHint()
    assert hint.width() == 30 + 8 + text_width
    assert hint.height() >= 18
