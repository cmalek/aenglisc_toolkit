"""The token table follows the Scriptorium theme (ADR 0029 amendment)."""

import re

import pytest
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

#: QFont resolve-mask bit set once a family has been chosen explicitly.
FAMILIES_RESOLVED = 0x20000
BOTH = [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    yield
    apply_theme("dark")


def _rule(qss, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", qss)
    return m.group(1) if m else ""


@pytest.mark.parametrize(("name", "pal"), BOTH)
def test_rules_exist_and_use_theme_colors(qapp, name, pal):
    apply_theme(name)
    qss = qapp.styleSheet()
    table = _rule(qss, "QTableView#token_table")
    assert pal.input in table
    assert pal.card in table
    header = _rule(qss, "QTableView#token_table QHeaderView::section")
    assert pal.muted in header
    assert pal.divider in header
    assert pal.chip in _rule(qss, "QTableView#token_table::item:hover")
    assert "font" not in qss[qss.index("QTableView#token_table") :].split("QDialog")[0]


def test_header_font_is_uppercase_spaced_and_not_a_style_sheet(make_card):
    card = make_card()
    table = card.token_table.table
    assert table.objectName() == "token_table"
    assert table.styleSheet() == ""
    model = table.model()
    role = Qt.ItemDataRole.FontRole
    font = model.headerData(0, Qt.Orientation.Horizontal, role)
    assert font.capitalization() == QFont.Capitalization.AllUppercase
    assert font.letterSpacing() > 0
    assert font.pointSize() == 11
    assert font.bold()
    assert not font.resolveMask() & FAMILIES_RESOLVED  # the app font's family applies
    assert model.headerData(1, Qt.Orientation.Horizontal, role) == font  # cached


def test_header_font_survives_the_theme_stylesheet(make_card):
    apply_theme("light")
    card = make_card()
    card.show()
    header = card.token_table.table.horizontalHeader()
    assert header.count() > 0
    font = header.model().headerData(
        0, Qt.Orientation.Horizontal, Qt.ItemDataRole.FontRole
    )
    assert font.capitalization() == QFont.Capitalization.AllUppercase


@pytest.mark.parametrize(("name", "pal"), BOTH)
def test_header_and_rows_render_themed_colors(make_card, name, pal):
    apply_theme(name)
    card = make_card()
    card.resize(900, 700)
    card.token_table.show()
    card.show()
    table = card.token_table.table
    assert table.model().rowCount() > 0
    image = table.viewport().grab().toImage()
    row0 = image.pixelColor(2, table.rowViewportPosition(0) + 2)
    row1 = image.pixelColor(2, table.rowViewportPosition(1) + 2)
    assert {row0.name(), row1.name()} == {
        QColor(pal.input).name(),
        QColor(pal.card).name(),
    }


@pytest.mark.parametrize(("name", "pal"), BOTH)
def test_selected_row_paints_the_accent_tint(make_card, name, pal):
    apply_theme(name)
    card = make_card()
    card.resize(900, 700)
    card.show()
    table = card.token_table.table
    table.selectRow(0)
    image = table.viewport().grab().toImage()
    got = image.pixelColor(2, table.rowViewportPosition(0) + 2)
    base, accent = QColor(pal.input), QColor(pal.accent)
    assert got != base
    for g, b, c in zip(
        got.getRgb()[:3], base.getRgb()[:3], accent.getRgb()[:3], strict=True
    ):
        assert min(b, c) <= g <= max(b, c)  # a tint between surface and accent


@pytest.mark.parametrize(("name", "pal"), BOTH)
def test_selected_row_is_as_warm_as_the_accent_not_a_neutral_chip(make_card, name, pal):
    apply_theme(name)
    card = make_card()
    card.resize(900, 700)
    card.show()
    table = card.token_table.table
    table.selectRow(0)
    got = (
        table.viewport()
        .grab()
        .toImage()
        .pixelColor(10, table.rowViewportPosition(0) + 2)
    )
    accent = QColor(pal.accent)
    assert got.red() - got.blue() >= 0.3 * (accent.red() - accent.blue())
