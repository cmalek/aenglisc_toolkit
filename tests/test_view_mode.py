"""Tests for the Full Translation view modes, fonts and pinned constants."""

from oeapp.ui.full_translation import constants
from oeapp.ui.full_translation.fonts import ColumnFonts
from oeapp.ui.full_translation.view_mode import Column, ViewMode


def test_view_mode_columns_and_labels():
    assert ViewMode.OLD_ENGLISH.columns == (Column.OLD_ENGLISH,)
    assert ViewMode.SIDE_BY_SIDE.columns == (Column.OLD_ENGLISH, Column.MODERN_ENGLISH)
    assert ViewMode.MODERN_ENGLISH.columns == (Column.MODERN_ENGLISH,)
    assert [m.label for m in ViewMode] == [
        "Old English",
        "Side by side",
        "Modern English",
    ]


def test_column_fonts_are_pixel_sized(qapp):
    oe = ColumnFonts.old_english()
    me = ColumnFonts.modern_english()
    assert (oe.pixelSize(), oe.pointSize()) == (23, -1)
    assert (me.pixelSize(), me.pointSize()) == (constants.ME_FONT_PX, -1)
    assert oe.family() == "Junicode"


def test_line_heights_match_across_columns():
    assert constants.PROSE_LINE_HEIGHT_PX == constants.VERSE_LINE_HEIGHT_PX == 29
    assert constants.GUTTER_WIDTH_PX == 44
    assert constants.COLUMN_GAP_PX == 32


import pytest  # noqa: E402


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GUTTER_WIDTH_PX", 44),
        ("COLUMN_GAP_PX", 32),
        ("VERSE_LINE_HEIGHT_PX", 29),
        ("PROSE_LINE_HEIGHT_PX", 29),
        ("OE_FONT_PX", 23),
        ("ME_FONT_PX", 18),
        ("CAESURA_MIN_RUN", 3),
        ("CAESURA_EM", 1.25),
        ("B_ONLY_INDENT_EM", 8.0),
        ("ROW_GAP_PX", 12),
        ("RELAYOUT_DELAY_MS", 150),
        ("SEARCH_DEBOUNCE_MS", 200),
        ("TOOLBAR_HEIGHT_PX", 56),
        ("NOTES_IN_VIEW_DELAY_MS", 100),
        ("SIDEBAR_WIDTH", 350),
        ("NOTES_BAR_HEIGHT_PX", 44),
        ("NOTES_FOOTER_MAX_HEIGHT_PX", 160),
        ("NOTES_ANIMATION_MS", 150),
        ("FIRST_PAINT_BUDGET_S", 1.0),
        ("RELAYOUT_BUDGET_S", 0.3),
        ("SCROLL_BUILD_DELAY_MS", 50),
        ("STANZA_LINE_ESTIMATE_PX", 35),
        ("MAX_SEARCH_HITS", 500),
        ("SEARCH_SLICE_MS", 10),
        ("SEARCH_CACHE_CHAPTERS", 6),
        ("MAX_BUILT_CHAPTERS", 12),
    ],
)
def test_pinned_constants(name, value):
    assert getattr(constants, name) == value


def test_b_only_indent_fits_a_narrow_column():
    """A b-verse indent never exceeds a content column at a 1000 px viewport."""
    column = (1000 - constants.GUTTER_WIDTH_PX - 2 * constants.COLUMN_GAP_PX) / 2
    assert constants.B_ONLY_INDENT_EM * constants.OE_FONT_PX < column / 2
