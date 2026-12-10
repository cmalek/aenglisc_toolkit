from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextEdit

from oeapp.ui.highlight_categories import HighlightCategories
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.theming import CategoryKind, theme

if TYPE_CHECKING:
    from oeapp.ui.oe_text_edit import OldEnglishTextEdit


class HighlightLayer(IntEnum):
    """
    The highlight layers of a sentence's Old English text, in paint order.

    A later layer paints on top of an earlier one.
    """

    #: The current highlighting mode (part of speech, case, number, idiom)
    MODE = 0
    #: The selected token, idiom or note span
    SPAN = 1
    #: The current search matches
    SEARCH = 2


class HighlightRole(StrEnum):
    """
    How a highlight style paints its run.
    """

    #: A translucent category tint behind the text
    TINT = "tint"
    #: A ring around the run, drawn by the editor rather than a text fill
    RING = "ring"
    #: A native accent fill for an idiom or note span
    SPAN = "span"


@dataclass(frozen=True)
class HighlightStyle:
    """
    A semantic highlight style, resolved to a colour at compose time.

    Args:
        kind: ``"pos"``, ``"case"`` or ``"number"`` for a palette category
            (the tint of ``Palette.category_color(kind, name)``);
            ``"accent"`` for the tint of the palette accent; or
            ``"constant"`` for a theme-independent colour constant.
        name: Stored annotation code for a category kind (never a display
            name), or the name of an
            :class:`~oeapp.ui.mixins.AnnotationLookupsMixin` colour constant
            for ``"constant"``.

    Keyword Args:
        underline: Whether the run is underlined.
        foreground: Name of an :class:`~oeapp.ui.mixins.AnnotationLookupsMixin`
            colour constant for the text, or ``None`` for the default text
            colour.
        role: How the run is painted (tint, ring or span fill).

    """

    #: Palette category kind, ``"accent"`` or ``"constant"``
    kind: str
    #: Annotation code or colour constant name
    name: str | None = None
    #: Whether the run is underlined
    underline: bool = field(default=False, kw_only=True)
    #: Name of the text colour constant, or ``None`` for the default
    foreground: str | None = field(default=None, kw_only=True)
    #: How the run is painted
    role: HighlightRole = field(default=HighlightRole.TINT, kw_only=True)


@dataclass(frozen=True)
class HighlightEntry:
    """
    One highlighted run of tokens in a layer.

    Args:
        first_token_id: Id of the first token in the run.
        last_token_id: Id of the last token in the run (same as the first for
            a single token).
        style: How to colour the run.
        low_confidence: Whether the annotation is low-confidence; a low
            confidence tint run gets no fill (the editor decorates it).

    """

    #: Id of the first token in the run
    first_token_id: int
    #: Id of the last token in the run
    last_token_id: int
    #: How to colour the run
    style: HighlightStyle
    #: Whether the annotation is low-confidence
    low_confidence: bool = False


@dataclass(frozen=True)
class DecorationRun:
    """
    A resolved MODE or SPAN run, for editor-drawn decorations.

    Args:
        start: Start offset in the document.
        end: End offset in the document.
        style: The run's style.
        low_confidence: Whether the annotation is low-confidence.
        over_current_match: Whether the run overlaps the current search match.
        label: Category display name, or ``""`` for ring and span styles.

    """

    #: Start offset in the document
    start: int
    #: End offset in the document
    end: int
    #: The run's style
    style: HighlightStyle
    #: Whether the annotation is low-confidence
    low_confidence: bool
    #: Whether the run overlaps the current search match
    over_current_match: bool
    #: Category display name, or an empty string
    label: str


#: Style for search matches.
SEARCH_STYLE: HighlightStyle = HighlightStyle(
    "constant", "SEARCH_COLOR", foreground="SEARCH_TEXT_COLOR"
)
#: Style for the current search match.
CURRENT_SEARCH_STYLE: HighlightStyle = HighlightStyle(
    "constant", "CURRENT_SEARCH_COLOR", underline=True, foreground="SEARCH_TEXT_COLOR"
)
#: Style for the single selected token (drawn as a ring).
SELECTION_STYLE: Final = HighlightStyle("accent", role=HighlightRole.RING)
#: Style for an idiom or note span (native accent fill).
SPAN_STYLE: Final = HighlightStyle("accent", role=HighlightRole.SPAN)


class HighlightLayers:
    """
    Layered highlight state for one Old English text editor.

    Layers hold declarative, token-anchored entries. :meth:`compose` resolves
    them to document offsets through the editor's ``token_to_position`` map and
    to colours through the current palette, so entries survive a document
    rebuild and a live theme switch. The search layer holds either token
    entries or a text pattern, never both.

    Args:
        editor: The editor whose layers this object manages.

    """

    def __init__(self, editor: "OldEnglishTextEdit") -> None:
        """
        Initialize the instance.

        Args:
            editor: The editor whose layers this object manages.

        """
        #: The editor whose layers we manage
        self.editor = editor
        #: Token entries per layer
        self._entries: dict[HighlightLayer, list[HighlightEntry]] = {
            layer: [] for layer in HighlightLayer
        }
        #: Text pattern for the search layer, if the search is a text search
        self._search_pattern: str | None = None
        #: Cached ``(start, end)`` matches of the search pattern
        self._search_ranges: list[tuple[int, int]] | None = None

    def set_layer(self, layer: HighlightLayer, entries: list[HighlightEntry]) -> None:
        """
        Replace a layer's entries.

        Setting the search layer drops any search pattern.

        Args:
            layer: Layer to replace.
            entries: New entries for the layer.

        """
        self._entries[layer] = list(entries)
        if layer is HighlightLayer.SEARCH:
            self._search_pattern = None
            self._search_ranges = None

    def clear_layer(self, layer: HighlightLayer) -> None:
        """
        Remove everything from a layer.

        Args:
            layer: Layer to clear.

        """
        self.set_layer(layer, [])

    def set_search_pattern(self, pattern: str | None) -> None:
        """
        Make the search layer a text search, dropping any token entries.

        Args:
            pattern: Text to match case-insensitively, or ``None`` to clear.

        """
        self._entries[HighlightLayer.SEARCH] = []
        self._search_pattern = pattern or None
        self._search_ranges = None

    def invalidate_search_cache(self) -> None:
        """
        Forget cached search matches; call after the document is rebuilt.
        """
        self._search_ranges = None

    def match_count(self, layer: HighlightLayer) -> int:
        """
        Count the runs a layer currently resolves to.

        Args:
            layer: Layer to count.

        Returns:
            Number of resolvable runs (stale token ids are not counted).

        """
        return len(self._resolve(layer))

    def decoration_runs(self) -> list[DecorationRun]:
        """
        Resolve the MODE and SPAN layers to runs for editor decorations.

        Returns:
            The runs (MODE then SPAN, never SEARCH); empty while the editor is
            editable.

        """
        if self.editor.in_edit_mode:
            return []
        current = [
            (start, end)
            for start, end, entry in self._resolve_entries(HighlightLayer.SEARCH)
            if entry.style == CURRENT_SEARCH_STYLE
        ]
        runs: list[DecorationRun] = []
        for layer in (HighlightLayer.MODE, HighlightLayer.SPAN):
            for start, end, entry in self._resolve_entries(layer):
                style = entry.style
                category = (
                    HighlightCategories.find(style.kind, style.name)
                    if style.role is HighlightRole.TINT
                    else None
                )
                runs.append(
                    DecorationRun(
                        start,
                        end,
                        style,
                        entry.low_confidence,
                        any(
                            start < c_end and c_start < end
                            for c_start, c_end in current
                        ),
                        category.name if category else "",
                    )
                )
        return runs

    def compose(self) -> list[QTextEdit.ExtraSelection]:
        """
        Compose all layers into one ExtraSelection list in paint order.

        Returns:
            The selections, or an empty list while the editor is editable
            (document offsets mean nothing then).

        """
        if self.editor.in_edit_mode:
            return []
        selections: list[QTextEdit.ExtraSelection] = []
        for layer in HighlightLayer:
            selections.extend(
                self._selection(start, end, entry.style)
                for start, end, entry in self._resolve_entries(layer)
                if self._paints_fill(entry)
            )
        return selections

    @staticmethod
    def _paints_fill(entry: HighlightEntry) -> bool:
        """
        Decide whether an entry paints a text fill.

        Args:
            entry: Entry to test.

        Returns:
            ``False`` for ring styles and low-confidence tints.

        """
        if entry.style.role is HighlightRole.RING:
            return False
        return not (entry.style.role is HighlightRole.TINT and entry.low_confidence)

    def _resolve(self, layer: HighlightLayer) -> list[tuple[int, int, HighlightStyle]]:
        """
        Resolve a layer to ``(start, end, style)`` document runs.

        Args:
            layer: Layer to resolve.

        Returns:
            The runs; entries whose token ids are not in the editor's
            ``token_to_position`` map are skipped.

        """
        return [
            (start, end, entry.style)
            for start, end, entry in self._resolve_entries(layer)
        ]

    def _resolve_entries(
        self, layer: HighlightLayer
    ) -> list[tuple[int, int, HighlightEntry]]:
        """
        Resolve a layer to ``(start, end, entry)`` document runs.

        Args:
            layer: Layer to resolve.

        Returns:
            The runs; stale token ids are skipped. A text search pattern
            yields synthetic entries styled ``SEARCH_STYLE``.

        """
        positions = self.editor.token_to_position
        runs: list[tuple[int, int, HighlightEntry]] = []
        for entry in self._entries[layer]:
            first = positions.get(entry.first_token_id)
            last = positions.get(entry.last_token_id)
            if first is None or last is None:
                continue
            runs.append((first[0], last[1], entry))
        if layer is HighlightLayer.SEARCH:
            runs.extend(
                (start, end, HighlightEntry(0, 0, SEARCH_STYLE))
                for start, end in self._pattern_ranges()
            )
        return runs

    def _pattern_ranges(self) -> list[tuple[int, int]]:
        """
        Find the search pattern in the rendered document, caching the result.

        Returns:
            ``(start, end)`` offsets of each match.

        """
        if not self._search_pattern:
            return []
        if self._search_ranges is None:
            self._search_ranges = self.editor.find_pattern_ranges(self._search_pattern)
        return self._search_ranges

    def _color(self, style: HighlightStyle) -> QColor:
        """
        Resolve a style to a colour against the current palette.

        Args:
            style: Style to resolve.

        Returns:
            The colour.

        """
        palette = theme().current()
        if style.kind == "accent":
            return palette.tint(QColor(palette.accent))
        if style.kind == "constant":
            return QColor(getattr(AnnotationLookupsMixin, cast("str", style.name)))
        solid = palette.category_color(
            cast("CategoryKind", style.kind), cast("str", style.name)
        )
        return palette.tint(solid)

    def _foreground(self, style: HighlightStyle) -> QColor | None:
        """
        Resolve a style's text colour.

        Args:
            style: Style to resolve.

        Returns:
            The constant named by the style, or ``None`` for the default text
            colour.

        """
        if style.foreground is not None:
            return QColor(getattr(AnnotationLookupsMixin, style.foreground))
        return None

    def range_selection(
        self, start: int, end: int, style: HighlightStyle
    ) -> QTextEdit.ExtraSelection:
        """
        Build one ExtraSelection for a document range, in the current palette.

        Args:
            start: Start offset in the document.
            end: End offset in the document.
            style: How to colour the run.

        Returns:
            The selection.

        """
        return self._selection(start, end, style)

    def _selection(
        self, start: int, end: int, style: HighlightStyle
    ) -> QTextEdit.ExtraSelection:
        """
        Build one ExtraSelection for a run.

        Args:
            start: Start offset in the document.
            end: End offset in the document.
            style: How to colour the run.

        Returns:
            The selection.

        """
        cursor = QTextCursor(self.editor.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        char_format = QTextCharFormat()
        char_format.setBackground(self._color(style))
        foreground = self._foreground(style)
        if foreground is not None:
            char_format.setForeground(foreground)
        if style.underline:
            char_format.setFontUnderline(True)
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor  # type: ignore[attr-defined]
        selection.format = char_format  # type: ignore[attr-defined]
        return selection
