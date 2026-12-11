"""Tests for the Preferences dialog building blocks."""

import re
from pathlib import Path

import pytest
from oeapp.ui.dialogs.preferences_widgets import (
    SegmentedControl,
    SettingRow,
    Stepper,
    section_label,
)
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    StyleSheetRenderer,
    ThemeAssets,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDialog,
    QPushButton,
    QVBoxLayout,
)

TEMPLATE = Path("oeapp/themes/default.qss")


def test_section_label_is_uppercase_styled(qtbot):
    label = section_label("Appearance")
    qtbot.addWidget(label)
    assert label.text() == "Appearance"
    assert label.objectName() == "prefs_section"
    assert label.font().capitalization() == QFont.Capitalization.AllUppercase


def test_setting_row_contents(qtbot):
    control = QCheckBox("on")
    row = SettingRow("Theme", "Pick one", control)
    qtbot.addWidget(row)
    row.show()
    assert row.objectName() == "setting_row"
    assert row.label.text() == "Theme"
    assert row.help_label.text() == "Pick one"
    assert row.help_label.objectName() == "setting_help"
    assert row.help_label.wordWrap()
    assert row.control is control
    assert row.layout().indexOf(control) >= 0
    assert row.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    row.set_help("x")
    assert row.help_label.text() == "x"


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_row_divider_paints(qapp, qtbot, tmp_path, palette):
    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(palette)
    old = qapp.styleSheet()
    qapp.setStyleSheet(css)
    try:
        dialog = QDialog()
        dialog.setObjectName("preferences_dialog")
        lay = QVBoxLayout(dialog)
        lay.setContentsMargins(0, 0, 0, 0)
        row = SettingRow("Theme", "Pick one", QCheckBox("on"))
        lay.addWidget(row)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        image = row.grab().toImage()
    finally:
        qapp.setStyleSheet(old)
    x, bottom = image.width() // 2, image.height() - 1
    assert QColor(image.pixel(x, bottom)).name() == QColor(palette.divider).name()
    assert QColor(image.pixel(x, bottom - 1)).name() != QColor(palette.divider).name()


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_preferences_block_has_no_font_rules(tmp_path, palette):
    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(palette)
    assert "preferences_dialog" in css
    blocks = re.findall(r"[^{}]*preferences_dialog[^{}]*\{[^}]*\}", css)
    assert blocks
    assert not re.search(r"\bfont(-[a-z]+)?\s*:", "".join(blocks))


OPTIONS = [("a", "Alpha"), ("b", "Beta"), ("c", "Gamma")]


def test_segmented_control_basics(qtbot):
    seg = SegmentedControl(OPTIONS)
    qtbot.addWidget(seg)
    seg.show()
    assert seg.objectName() == "segmented_control"
    assert list(seg.buttons) == ["a", "b", "c"]
    for value, label in OPTIONS:
        button = seg.buttons[value]
        assert button.focusPolicy() != Qt.FocusPolicy.NoFocus
        assert button.autoDefault() is False
        assert button.isCheckable()
        assert button.accessibleName() == label
        assert button.objectName() == "segment_button"
        assert button.property("variant") == "segment"
        assert button.height() == 30
    seg.set_value("b")
    assert seg.value() == "b"
    assert seg.buttons["b"].isChecked()


def test_segmented_control_signals(qtbot):
    seg = SegmentedControl(OPTIONS)
    qtbot.addWidget(seg)
    seg.show()
    seg.set_value("a")
    with qtbot.waitSignal(seg.value_changed) as blocker:
        qtbot.mouseClick(seg.buttons["b"], Qt.MouseButton.LeftButton)
    assert blocker.args == ["b"]
    assert not seg.buttons["a"].isChecked()
    assert seg.value() == "b"
    seen = []
    seg.value_changed.connect(seen.append)
    seg.set_value("b")
    seg.set_value("nope")
    assert seen == []
    assert seg.value() == "b"
    seg.set_value("c")
    assert seen == ["c"]


def test_stepper_clicks_and_clamps(qtbot):
    step = Stepper(1, 3)
    qtbot.addWidget(step)
    step.show()
    assert step.objectName() == "stepper"
    assert step.spin.objectName() == "stepper_spin"
    assert step.spin.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons
    assert step.minus.accessibleName() == "Decrease"
    assert step.plus.accessibleName() == "Increase"
    assert step.minus.text() == "\u2212"
    assert step.height() == 36
    step.set_value(2)
    qtbot.mouseClick(step.plus, Qt.MouseButton.LeftButton)
    assert step.value() == 3
    qtbot.mouseClick(step.plus, Qt.MouseButton.LeftButton)
    assert step.value() == 3
    for _ in range(4):
        qtbot.mouseClick(step.minus, Qt.MouseButton.LeftButton)
    assert step.value() == 1


def test_stepper_range_and_typing(qtbot):
    step = Stepper(1, 25)
    qtbot.addWidget(step)
    step.show()
    seen = []
    step.value_changed.connect(seen.append)
    step.set_value(20)
    step.set_range(1, 10)
    assert step.value() == 10
    step.spin.lineEdit().setText("999")
    step.commit()
    assert step.value() == 10
    step.set_range(1, 25)
    step.spin.lineEdit().setText("999")
    step.commit()
    assert step.value() == 25
    step.spin.selectAll()
    qtbot.keyClicks(step.spin, "12")
    step.commit()
    assert step.value() == 12
    assert seen[-1] == 12


def test_stepper_clamps_typed_text_when_focus_leaves(qtbot):
    """A mouse click on Save moves focus first; Qt would revert the text."""
    host = QDialog()
    layout = QVBoxLayout(host)
    step = Stepper(30, 1440)
    other = QPushButton("Save")
    layout.addWidget(step)
    layout.addWidget(other)
    qtbot.addWidget(host)
    host.show()
    qtbot.waitExposed(host)
    host.activateWindow()
    step.set_value(90)
    step.spin.setFocus()
    qtbot.waitUntil(step.spin.hasFocus)
    step.spin.selectAll()
    qtbot.keyClicks(step.spin.lineEdit(), "5")
    other.setFocus()
    qtbot.waitUntil(lambda: not step.spin.hasFocus())
    assert step.value() == 30


def test_stepper_font_and_keys(qtbot):
    step = Stepper(1, 25)
    qtbot.addWidget(step)
    step.show()
    assert QFont.Tag("tnum") in step.spin.font().featureTags()
    step.set_value(5)
    qtbot.keyClick(step.spin, Qt.Key.Key_Up)
    assert step.value() == 6
    qtbot.keyClick(step.spin, Qt.Key.Key_Down)
    qtbot.keyClick(step.spin, Qt.Key.Key_Down)
    assert step.value() == 4


def test_stepper_focus_property(qtbot):
    step = Stepper(1, 25)
    qtbot.addWidget(step)
    step.show()
    qtbot.waitExposed(step)
    step.activateWindow()
    step.spin.setFocus()
    qtbot.waitUntil(lambda: step.property("focused") == "true")
    step.spin.clearFocus()
    qtbot.waitUntil(lambda: step.property("focused") is None)


def _render(qapp, tmp_path, palette):
    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(palette)
    old = qapp.styleSheet()
    qapp.setStyleSheet(css)
    return old


def _hex(image, x, y):
    return QColor(image.pixel(x, y)).name()


def _dialog_with(qtbot, widget):
    dialog = QDialog()
    dialog.setObjectName("preferences_dialog")
    lay = QVBoxLayout(dialog)
    lay.addWidget(widget)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_checked_segment_is_chip_not_accent(qapp, qtbot, tmp_path, palette):
    old = _render(qapp, tmp_path, palette)
    try:
        seg = SegmentedControl(OPTIONS)
        seg.set_value("b")
        _dialog = _dialog_with(qtbot, seg)
        button = seg.buttons["b"]
        shot = button.grab().toImage()
        centre = _hex(shot, 4, shot.height() // 2)
        frame = seg.grab().toImage()
    finally:
        qapp.setStyleSheet(old)
    assert centre == QColor(palette.chip).name()
    assert centre != QColor(palette.accent).name()
    assert _hex(frame, frame.width() // 2, 3) == QColor(palette.input).name()


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_full_translation_segment_still_accent(qapp, qtbot, tmp_path, palette):
    old = _render(qapp, tmp_path, palette)
    try:
        button = QPushButton("Seg")
        button.setProperty("variant", "segment")
        button.setCheckable(True)
        button.setChecked(True)
        qtbot.addWidget(button)
        button.resize(80, 30)
        button.show()
        qtbot.waitExposed(button)
        shot = button.grab().toImage()
    finally:
        qapp.setStyleSheet(old)
    assert (
        _hex(shot, shot.width() - 6, shot.height() // 2)
        == QColor(palette.accent).name()
    )


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_stepper_border_and_focus(qapp, qtbot, tmp_path, palette):
    old = _render(qapp, tmp_path, palette)
    try:
        step = Stepper(1, 25)
        _dialog = _dialog_with(qtbot, step)
        _dialog.activateWindow()
        mid = step.height() // 2
        before = step.grab().toImage()
        step.spin.setFocus()
        qtbot.waitUntil(lambda: step.property("focused") == "true")
        after = step.grab().toImage()
    finally:
        qapp.setStyleSheet(old)
    assert _hex(before, 0, mid) == QColor(palette.input_border).name()
    assert _hex(after, 0, mid) == QColor(palette.accent).name()


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_stepper_dividers(qapp, qtbot, tmp_path, palette):
    old = _render(qapp, tmp_path, palette)
    try:
        step = Stepper(1, 25)
        _dialog = _dialog_with(qtbot, step)
        image = step.grab().toImage()
        left = step.spin.geometry().left()
        right = step.spin.geometry().right()
        mid = step.height() // 2
    finally:
        qapp.setStyleSheet(old)
    want = QColor(palette.divider).name()
    assert _hex(image, left, mid) == want
    assert _hex(image, right, mid) == want
