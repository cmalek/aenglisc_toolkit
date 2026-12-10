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
