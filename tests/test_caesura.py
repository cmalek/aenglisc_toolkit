"""Tests for CaesuraSpacer (ADR 0030 D3)."""

import pytest
from oeapp.ui.application import register_fonts
from oeapp.ui.full_translation.caesura import CaesuraSpacer
from oeapp.ui.full_translation.constants import B_ONLY_INDENT_EM, CAESURA_EM
from oeapp.ui.full_translation.fonts import ColumnFonts
from PySide6.QtGui import QFont, QFontInfo, QFontMetricsF, QTextCursor, QTextDocument


@pytest.fixture
def oe_font(qapp) -> QFont:
    register_fonts()
    font = ColumnFonts.old_english()
    assert QFontInfo(font).family() == "Junicode"
    return font


@pytest.fixture
def spacer(oe_font) -> CaesuraSpacer:
    return CaesuraSpacer(oe_font)


def _run_width(font: QFont, fmt, run: int, *, lead: bool = False) -> float:
    doc = QTextDocument()
    doc.setDefaultFont(font)
    cursor = QTextCursor(doc)
    cursor.insertText("ab")
    start = 0 if lead else 2
    if lead:
        cursor.setPosition(0)
    cursor.insertText(" " * run, fmt)
    cursor.insertText("cd", QTextCursor(doc).charFormat())
    doc.setTextWidth(2000)
    doc.size()
    layout = doc.firstBlock().layout()
    assert layout is not None
    line = layout.lineAt(0)
    x_end: float = line.cursorToX(start + run)[0]  # type: ignore[index]
    x_start: float = line.cursorToX(start)[0]  # type: ignore[index]
    return x_end - x_start


def test_split_finds_runs_of_three_or_more_spaces_between_words(spacer):
    assert spacer.split("a   b") == [("a", False), ("   ", True), ("b", False)]
    assert spacer.split("a  b") == [("a  b", False)]


def test_leading_spaces_are_not_a_caesura(spacer):
    assert all(not gap for _, gap in spacer.split("   b"))


@pytest.mark.parametrize("run", [3, 4, 5, 6, 15, 39])
def test_run_total_width_is_1_25_em(oe_font, spacer, run):
    width = _run_width(oe_font, spacer.gap_format(run), run)
    assert abs(width - CAESURA_EM * 23) <= 1.0


def test_short_runs_get_positive_spacing_and_long_runs_negative(oe_font, spacer):
    assert QFontMetricsF(oe_font).horizontalAdvance(" ") == pytest.approx(
        5.578, abs=0.05
    )
    spacing = lambda n: spacer.gap_format(n).fontLetterSpacing()  # noqa: E731
    assert spacing(3) == pytest.approx(4.005, abs=0.05)
    assert spacing(4) == pytest.approx(1.609, abs=0.05)
    assert spacing(5) == pytest.approx(0.172, abs=0.05)
    assert spacing(6) == pytest.approx(-0.786, abs=0.05)


def test_long_runs_get_negative_spacing_and_still_total_1_25_em(oe_font, spacer):
    assert spacer.gap_format(15).fontLetterSpacing() == pytest.approx(-3.66, abs=0.1)
    assert spacer.gap_format(39).fontLetterSpacing() == pytest.approx(-4.84, abs=0.1)
    for run in (15, 39):
        assert abs(_run_width(oe_font, spacer.gap_format(run), run) - 28.75) <= 1.0


def test_spacing_never_makes_a_run_narrower_than_zero(oe_font, spacer):
    assert _run_width(oe_font, spacer.gap_format(400), 400) >= 0


def test_gap_run_that_wraps_keeps_its_characters(oe_font, spacer):
    doc = QTextDocument()
    doc.setDefaultFont(oe_font)
    cursor = QTextCursor(doc)
    cursor.insertText("ab")
    cursor.insertText(" " * 15, spacer.gap_format(15))
    cursor.insertText("cd")
    doc.setTextWidth(10)
    doc.size()
    assert " " * 15 in doc.toPlainText()


def test_leading_run_total_is_b_only_indent(oe_font, spacer):
    width = _run_width(oe_font, spacer.leading_format(5), 5, lead=True)
    assert abs(width - B_ONLY_INDENT_EM * 23) <= 1.0


def test_me_font_gap_uses_its_own_em(qapp):
    register_fonts()
    font = QFont("Inter")
    font.setPixelSize(18)
    fmt = CaesuraSpacer(font).gap_format(5)
    space = QFontMetricsF(font).horizontalAdvance(" ")
    assert fmt.fontLetterSpacing() == pytest.approx((1.25 * 18 - 5 * space) / 5)
