"""Tests for the Preferences dialog building blocks."""

import re
from pathlib import Path

import pytest
from oeapp.ui.dialogs.preferences_widgets import SettingRow, section_label
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    StyleSheetRenderer,
    ThemeAssets,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout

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
