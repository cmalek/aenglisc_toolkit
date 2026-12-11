"""Pinned layout, timing and typography constants for the Full Translation table."""

from types import MappingProxyType
from typing import Final

from oeapp.models.full_translation_rows import RowKind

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

#: Debounce delay in milliseconds before the Notes bar follows the scroll position.
NOTES_IN_VIEW_DELAY_MS: Final[int] = 100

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

#: Debounce delay in milliseconds before building the chapters a scroll brought
#: near the viewport.
SCROLL_BUILD_DELAY_MS: Final[int] = 50

#: Estimated height in pixels of one planned row, by kind, used for the
#: placeholder of a chapter that is not built yet. Measured by the T1/T10 gate
#: (``row_px``: about 130 px for prose, 42 px for a single-line stanza).
ROW_ESTIMATE_PX: Final[MappingProxyType[RowKind, int]] = MappingProxyType(
    {RowKind.HEADING: 130, RowKind.PARAGRAPH: 130, RowKind.STANZA: 42}
)

#: Factor applied to a row's estimate when only one content column is shown,
#: by row kind. A single column is twice as wide, so prose wraps to about
#: 0.6 of the lines (T17 measurement: 0.59 on synthetic prose); a stanza
#: line rarely wraps in either mode (Maldon measured 0.84).
SINGLE_COLUMN_ESTIMATE_SCALE: Final[MappingProxyType[RowKind, float]] = (
    MappingProxyType(
        {RowKind.HEADING: 1.0, RowKind.PARAGRAPH: 0.6, RowKind.STANZA: 0.85}
    )
)

#: Estimated height in pixels of each source line of a stanza row (about 177 px
#: for the five-line stanzas of Maldon).
STANZA_LINE_ESTIMATE_PX: Final[int] = 35

#: Most results a search collects before it stops and reports "N+".
MAX_SEARCH_HITS: Final[int] = 500

#: Time in milliseconds one search slice may run before yielding to the event
#: loop (a slice always finishes the chapter it is in).
SEARCH_SLICE_MS: Final[int] = 10

#: Most throwaway chapter documents a stack keeps for searching unbuilt chapters.
SEARCH_CACHE_CHAPTERS: Final[int] = 6

#: Most chapters a stack keeps built (document, map and editor) at once. Built
#: chapters beyond this, farthest from the viewport first, go back to a
#: placeholder of their real height; chapters near the viewport and the one
#: holding the current search hit are never evicted.
MAX_BUILT_CHAPTERS: Final[int] = 12
