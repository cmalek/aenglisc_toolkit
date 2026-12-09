"""The token table follows the Scriptorium theme (ADR 0029 amendment)."""

import re

import pytest
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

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
    assert font.pixelSize() == 11
    assert font.bold()
    assert font.family() == QApplication.font().family()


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
