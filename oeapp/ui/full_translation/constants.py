"""Pinned layout, timing and typography constants for the Full Translation table."""

from typing import Final

#: Width in pixels of the paragraph-number gutter column.
GUTTER_WIDTH_PX: Final[int] = 44

#: Gap in pixels between content columns.
COLUMN_GAP_PX: Final[int] = 32

#: Fixed block line height of every stanza line, in pixels.
VERSE_LINE_HEIGHT_PX: Final[int] = 29

#: Fixed block line height of prose blocks, equal to the verse height so both
#: columns share one pitch.
PROSE_LINE_HEIGHT_PX: Final[int] = VERSE_LINE_HEIGHT_PX

#: Pixel size of the Old English column font (Junicode).
OE_FONT_PX: Final[int] = 23

#: Pixel size of the Modern English column font (Inter); chosen for the
#: closest x-height to Junicode at 23 px.
ME_FONT_PX: Final[int] = 18

#: Minimum run of spaces that counts as a caesura.
CAESURA_MIN_RUN: Final[int] = 3

#: Width of a caesura gap, in ems.
CAESURA_EM: Final[float] = 1.25

#: Indent, in ems, of a b-verse written without its a-verse.
B_ONLY_INDENT_EM: Final[float] = 8.0

#: Vertical gap between rows in pixels (6 above, 6 below each row).
ROW_GAP_PX: Final[int] = 12

#: Debounce delay in milliseconds before relaying out after a resize.
RELAYOUT_DELAY_MS: Final[int] = 150

#: Debounce delay in milliseconds for the search field.
SEARCH_DEBOUNCE_MS: Final[int] = 200

#: Toolbar height in pixels (equal to ``MainToolbar.HEIGHT``).
TOOLBAR_HEIGHT_PX: Final[int] = 56

#: Default details dock width in pixels (equal to ``MainWindow.SIDEBAR_WIDTH``).
SIDEBAR_WIDTH: Final[int] = 350

#: Height in pixels of the collapsed Notes bar.
NOTES_BAR_HEIGHT_PX: Final[int] = 44

#: Maximum height in pixels of the expanded Notes section, bar included.
NOTES_FOOTER_MAX_HEIGHT_PX: Final[int] = 160

#: Duration in milliseconds of the Notes expand and collapse animation.
NOTES_ANIMATION_MS: Final[int] = 150

#: First-paint budget in seconds (ADR 0030 D6).
FIRST_PAINT_BUDGET_S: Final[float] = 1.0

#: Relayout budget in seconds (ADR 0030 D6).
RELAYOUT_BUDGET_S: Final[float] = 0.3
