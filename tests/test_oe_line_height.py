"""Spike: DOE diacritics at 23 px inside a 30 px fixed line (ADR 0027)."""

import pathlib

import pytest
from PySide6.QtGui import (
    QFont,
    QFontDatabase,
    QFontMetrics,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
)

SAMPLE = "ǣ ǽ ā ē ī ō ū ȳ ġ ċ ƿ þ ð æ Ā Ǣ Ġ Ċ Ƿ Þ Ð Æ ġǣ ċā"
PROSE_PX, PROSE_LINE = 23, 30
VERSE_PX, VERSE_LINE = 21, 27
VERSE_NATURAL = 26
DOE_PATH = pathlib.Path(__file__).resolve().parent.parent / "assets" / "DOE.ttf"


@pytest.fixture(scope="module")
def doe(qapp):
    assert qapp is not None
    fid = QFontDatabase.addApplicationFont(str(DOE_PATH))
    assert fid != -1
    return QFontDatabase.applicationFontFamilies(fid)[0]


def _font(family, px):
    f = QFont(family)
    f.setPixelSize(px)
    return f


def _render_height(family, px, fixed):
    """Return the laid-out height of a two-line document at ``px``."""
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setDefaultFont(_font(family, px))
    doc.setPlainText("ǣ\nġ")
    if fixed:
        cur = QTextCursor(doc)
        cur.select(QTextCursor.SelectionType.Document)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(fixed, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        cur.mergeBlockFormat(fmt)
    return round(doc.size().height())


def test_prose_fixed_line_is_30px_pitch():
    assert round(1.3 * 23) == PROSE_LINE


def test_verse_natural_line_spacing_is_26px(doe):
    # The ADR's "natural 27" was a measurement error; natural is 26 at 21 px.
    assert QFontMetrics(_font(doe, 21)).lineSpacing() == VERSE_NATURAL


def test_diacritics_fit_inside_a_27px_line_at_21px(doe):
    fm = QFontMetrics(_font(doe, 21))
    tallest = max(fm.tightBoundingRect(ch).height() for ch in SAMPLE if ch != " ")
    assert tallest <= VERSE_LINE
    assert fm.ascent() + fm.descent() <= VERSE_LINE


def test_two_line_verse_document_height_is_two_fixed_lines(doe):
    assert _render_height(doe, 21, 27) == 2 * VERSE_LINE


def test_diacritics_fit_inside_a_30px_line_at_23px(doe):
    fm = QFontMetrics(_font(doe, 23))
    tallest = max(fm.tightBoundingRect(ch).height() for ch in SAMPLE if ch != " ")
    assert tallest <= PROSE_LINE
    assert fm.ascent() + fm.descent() <= PROSE_LINE


def test_two_line_document_height_is_two_fixed_lines(doe):
    assert _render_height(doe, 23, 30) == 2 * PROSE_LINE
