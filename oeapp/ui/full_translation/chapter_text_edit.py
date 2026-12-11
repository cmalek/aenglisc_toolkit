"""The interactive text view of one chapter table (ADR 0030 D4)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, ClassVar, cast

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QFrame,
    QSizePolicy,
    QTextEdit,
    QWidget,
)

from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder
from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.properties import COLUMN_PROPERTY, GUTTER_PROPERTY
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.view_mode import Column
from oeapp.ui.highlight_layers import (
    CURRENT_SEARCH_STYLE,
    SELECTION_STYLE,
    SPAN_STYLE,
    HighlightEntry,
    HighlightLayer,
    HighlightStyle,
)
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.oe_text_edit import OldEnglishTextEdit

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QResizeEvent, QWheelEvent

    from oeapp.models.token import Token
    from oeapp.ui.theming import Palette

#: How long a second click on the selected token waits before it deselects.
DESELECT_DELAY_MS = 100


class ChapterTextEdit(OldEnglishTextEdit):
    """
    Read-only editor showing one chapter's table with reading interaction.

    A click on an Old English token selects it (a second click on the selected
    token deselects it), a click on a painted note pill selects the note, a
    click on a Modern English sentence toggles it, and a click on anything
    else deselects. Modifiers are ignored. The editor never gets a sentence
    card or a main window, so the annotation paths of its base class stay
    inert. Its height follows the document so an enclosing scroll area does
    the scrolling.

    Args:
        parent: Parent widget.

    """

    #: The editor composes its highlights through the shared layers.
    uses_highlight_layers: ClassVar[bool] = True

    #: Emitted with the token when the pointer is over a token, else ``None``.
    token_hovered = Signal(object)
    #: Emitted with the sentence id when a token or Modern English sentence is selected.
    sentence_clicked = Signal(int)
    #: Emitted when the selected sentence is unselected.
    sentence_unselected = Signal()
    #: Emitted with the note number when a note pill is clicked.
    note_clicked = Signal(int)
    #: Emitted with the sentence id when an Old English token is double-clicked.
    sentence_activated = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Make the editor read-only, scrollbar-less and frameless.

        Args:
            parent: Parent widget.

        """
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        #: Where tokens, sentences and notes sit in the shown document.
        self.position_map: PositionMap = PositionMap(QTextDocument())
        #: The reading selection this editor reads and updates.
        self.selection: ReadingSelection = ReadingSelection(self)
        #: Whether :attr:`selection` is this editor's own (not the window's).
        self._owns_selection: bool = True
        self.selection.changed.connect(self.recompose_highlights)
        #: Note number to the ids of its first and last token.
        self.note_spans: dict[int, tuple[int, int]] = {}
        #: How the context sentence is tinted (the open point's colour).
        self.context_style: HighlightStyle = HighlightStyle("accent")
        #: The current search hit, painted over everything else.
        self._current_hit: tuple[int, int] | None = None
        #: The shown document, kept alive here.
        self._chapter_document: QTextDocument | None = None
        #: The text width the columns were last fitted to.
        self._fitted_width: float = -1.0
        #: The token last reported by :attr:`token_hovered`.
        self._hovered_id: int | None = None
        #: Deselects a token a moment after its second click.
        self._deselect_timer = QTimer(self)
        self._deselect_timer.setSingleShot(True)
        self._deselect_timer.timeout.connect(self._deselect)

    # ------------------------------------------------------------------
    # Content
    # ------------------------------------------------------------------

    def show_chapter(
        self,
        document: QTextDocument,
        position_map: PositionMap,
        tokens: dict[int, Token],
        note_spans: dict[int, tuple[int, int]] | None = None,
    ) -> None:
        """
        Show a built chapter document.

        Args:
            document: The chapter document built by ``ChapterTableBuilder``.
            position_map: The map read from the document.
            tokens: Token id to token for the chapter's sentences.
            note_spans: Note number to the ids of its first and last token;
                keeps the previous spans when omitted.

        Side Effects:
            Replaces the document, forgets the hover and an own selection
            that no longer belongs to the chapter, reconnects the layout's
            size signal, fits the columns to the width and repaints. A shared
            window selection is left alone.

        """
        previous = self._chapter_document
        if previous is not None:
            previous.documentLayout().documentSizeChanged.disconnect(
                self._on_document_size_changed
            )
        self._chapter_document = document
        self._deselect_timer.stop()
        self.setDocument(document)
        document.documentLayout().documentSizeChanged.connect(
            self._on_document_size_changed
        )
        self.tokens_by_id = dict(tokens)
        self._current_hit = None
        if note_spans is not None:
            self.note_spans = dict(note_spans)
        self._install_map(position_map)
        self._reset_state()
        self._fitted_width = -1.0
        self._refit()
        self.recompose_highlights()

    def _reset_state(self) -> None:
        """
        Forget the hover and an own selection the new chapter does not hold.

        Side Effects:
            May emit :attr:`token_hovered` with ``None`` and clear the
            editor's own selection.
        """
        self._clear_hover()
        selection = self.selection
        if not self._owns_selection:
            return
        stale_token = (
            selection.token_id is not None
            and selection.token_id not in self.tokens_by_id
        )
        stale_sentence = (
            selection.context_sentence_id is not None
            and selection.context_sentence_id not in self.position_map.sentence_ids
        )
        if stale_token or stale_sentence:
            selection.clear()

    def _clear_hover(self) -> None:
        """
        Report that no token is hovered any more.

        Side Effects:
            Emits :attr:`token_hovered` with ``None`` when one was hovered.
        """
        if self._hovered_id is not None:
            self._hovered_id = None
            self.token_hovered.emit(None)

    def apply_selection(self, selection: ReadingSelection) -> None:
        """
        Read the window's selection instead of the editor's own.

        Args:
            selection: The shared reading selection.

        Side Effects:
            Follows the new selection's changes and repaints the highlights.

        """
        if selection is self.selection:
            self.recompose_highlights()
            return
        self.selection.changed.disconnect(self.recompose_highlights)
        self.selection = selection
        self._owns_selection = False
        selection.changed.connect(self.recompose_highlights)
        self.recompose_highlights()

    def set_current_hit(self, hit: tuple[int, int] | None) -> None:
        """
        Paint the current search hit, or none.

        Args:
            hit: ``(start, end)`` document offsets, or ``None``.

        """
        self._current_hit = hit
        self.recompose_highlights()

    def find_pattern_ranges(self, pattern: str) -> list[tuple[int, int]]:
        """
        Find a pattern inside the searchable cell text only.

        Gutter numbers, note-pill gaps and joiner spaces never match, and a
        hit never spans two cells or a note gap.

        Args:
            pattern: Text to match case-insensitively.

        Returns:
            ``(start, end)`` offsets of each hit, in document order.

        """
        holds = self.position_map.content_containing
        return [
            (start, end)
            for start, end in super().find_pattern_ranges(pattern)
            if holds(start, end) is not None
        ]

    def recompose_highlights(self) -> None:
        """
        Write the context tint, the layers and the current hit, in paint order.

        Side Effects:
            Replaces the span layer and the editor's extra selections and
            repaints the viewport.
        """
        self.highlight_layers.set_layer(HighlightLayer.SPAN, self._span_entries())
        layers = self.highlight_layers
        # The translucent context tint is the base; every other layer paints
        # above it.
        selections = self._tint_selections()
        selections.extend(layers.compose())
        if self._current_hit is not None:
            selections.append(
                layers.range_selection(*self._current_hit, CURRENT_SEARCH_STYLE)
            )
        self.decorations.invalidate()
        self.setExtraSelections(selections)
        self.viewport().update()

    def _span_entries(self) -> list[HighlightEntry]:
        """
        Build the span layer from the selection.

        Returns:
            One note-span entry per token of the selected note, then the
            selected token's ring entry.

        """
        selection = self.selection
        entries: list[HighlightEntry] = []
        spans = self.note_spans.get(selection.note_number or -1)
        if spans is not None:
            entries.extend(
                HighlightEntry(token_id, token_id, SPAN_STYLE)
                for token_id in self._note_token_ids(*spans)
            )
        if selection.token_id in self.tokens_by_id:
            token_id = cast("int", selection.token_id)
            entries.append(HighlightEntry(token_id, token_id, SELECTION_STYLE))
        return entries

    def _note_token_ids(self, first_id: int, last_id: int) -> list[int]:
        """
        List the tokens a note covers, in order.

        Args:
            first_id: The note's first token id.
            last_id: The note's last token id.

        Returns:
            The ids of the shown tokens of that sentence between the two.

        """
        first = self.tokens_by_id.get(first_id)
        last = self.tokens_by_id.get(last_id)
        if first is None or last is None:
            return []
        covered = [
            token
            for token in self.tokens_by_id.values()
            if token.sentence_id == first.sentence_id
            and first.order_index <= token.order_index <= last.order_index
        ]
        covered.sort(key=lambda token: token.order_index)
        return [cast("int", token.id) for token in covered]

    def _tint_selections(self) -> list[QTextEdit.ExtraSelection]:
        """
        Tint the context sentence in every column it is shown in.

        Returns:
            One selection per column range of the context sentence.

        """
        sentence_id = self.selection.context_sentence_id
        if sentence_id is None:
            return []
        return [
            self.highlight_layers.range_selection(start, end, self.context_style)
            for start, end in sorted(
                self.position_map.sentence_spans(sentence_id).values()
            )
        ]

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Recolour the baked gutter and Modern English text, then recompose.

        Args:
            palette: The newly active palette.

        Side Effects:
            Changes the foreground of the document's gutter and Modern English
            fragments.

        """
        self._recolor_fragments(GUTTER_PROPERTY, None, QColor(palette.muted))
        self._recolor_fragments(
            COLUMN_PROPERTY, Column.MODERN_ENGLISH.value, QColor(palette.text_modern)
        )
        super().on_theme_changed(palette)
        self.recompose_highlights()

    def _recolor_fragments(
        self, property_id: int, value: object | None, color: QColor
    ) -> None:
        """
        Give every fragment carrying a format property a new foreground colour.

        Args:
            property_id: The character-format property that tags the fragments.
            value: The property value to match, or ``None`` to match any.
            color: The colour to use.

        """
        document = self.document()
        block = document.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                tagged = fragment.charFormat()
                if not tagged.hasProperty(property_id) or (
                    value is not None and tagged.property(property_id) != value
                ):
                    continue
                cursor = QTextCursor(document)
                cursor.setPosition(fragment.position())
                cursor.setPosition(
                    fragment.position() + fragment.length(),
                    QTextCursor.MoveMode.KeepAnchor,
                )
                fmt = fragment.charFormat()
                fmt.setForeground(color)
                cursor.setCharFormat(fmt)
            block = block.next()

    def find_token_at_position(self, position: int) -> int | None:
        """
        Find the token at a document position.

        Args:
            position: A document position.

        Returns:
            The token id, or ``None``.

        """
        return self.position_map.token_at(position)

    def find_sentence_at_position(self, position: int) -> int | None:
        """
        Find the sentence at a document position.

        Args:
            position: A document position.

        Returns:
            The sentence id, or ``None``.

        """
        return self.position_map.sentence_at(position)

    def _install_map(self, position_map: PositionMap) -> None:
        """
        Use a position map for hit tests, search and note pills.

        Args:
            position_map: The map read from the shown document.

        """
        self.position_map = position_map
        self.token_to_position = position_map.token_to_position
        self.note_badges = list(position_map.badges)

    # ------------------------------------------------------------------
    # Size
    # ------------------------------------------------------------------

    def _text_width(self) -> float:
        """
        Return the width the document is laid out at.

        Returns:
            The document's text width, else the viewport width.

        """
        width = self.document().textWidth()
        return width if width > 0 else float(self.viewport().width())

    def _refit(self) -> None:
        """
        Fit the columns to the width and read the positions again.

        Side Effects:
            Changes the table's column constraints, replaces the position
            map when they changed, and resizes the editor.
        """
        width = self._text_width()
        if width == self._fitted_width:
            return
        self._fitted_width = width
        document = self.document()
        before = self._constraints(document)
        ChapterTableBuilder.fit_columns(document, width)
        if self._constraints(document) != before:
            self._install_map(PositionMap.from_document(document))
        self.decorations.invalidate()
        self._sync_height()

    @staticmethod
    def _constraints(document: QTextDocument) -> list[tuple[int, float]]:
        """
        Read the table's column width constraints.

        Args:
            document: The chapter document.

        Returns:
            ``(type, value)`` for each column.

        """
        cursor = QTextCursor(document)
        cursor.setPosition(1)
        table = cursor.currentTable()
        if table is None:
            return []
        return [
            (int(length.type().value), length.rawValue())
            for length in table.format().columnWidthConstraints()
        ]

    def _sync_height(self) -> None:
        """
        Make the editor as tall as its document.
        """
        height = math.ceil(self.document().size().height())
        if height != self.height():
            self.setFixedHeight(height)

    def _on_document_size_changed(self, _size: object) -> None:
        """
        Drop cached decorations and follow the document's height.

        Args:
            _size: The new document size (unused).

        """
        self.decorations.invalidate()
        self._sync_height()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-fit the columns after the base class has laid the text out again.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        self._refit()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        """
        Hand the wheel to the enclosing scroll area.

        A scrollbar-less editor would otherwise swallow the event.

        Args:
            event: The wheel event.

        """
        parent = self.parentWidget()
        while parent is not None and not isinstance(parent, QAbstractScrollArea):
            parent = parent.parentWidget()
        if parent is None:
            event.ignore()
            return
        QApplication.sendEvent(cast("QAbstractScrollArea", parent).viewport(), event)

    # ------------------------------------------------------------------
    # Hit tests
    # ------------------------------------------------------------------

    def _position_at(self, point: QPoint) -> int | None:
        """
        Find the character exactly under a point.

        Args:
            point: A viewport point.

        Returns:
            The document position, or ``None`` over no text.

        """
        layout = self.document().documentLayout()
        position = layout.hitTest(QPointF(point), Qt.HitTestAccuracy.ExactHit)
        return position if position >= 0 else None

    def _pill_at(self, point: QPoint) -> int | None:
        """
        Find the painted note pill under a point.

        Args:
            point: A viewport point.

        Returns:
            The note number, or ``None``.

        """
        for start, end, label in self.position_map.badges:
            box = NoteBadge.pill_rect(self, start, end, label)
            if box is not None and box.contains(QPointF(point)):
                return self.position_map.note_at(start)
        return None

    def _token_at(self, point: QPoint) -> int | None:
        """
        Find the known token under a point.

        Args:
            point: A viewport point.

        Returns:
            The token id, or ``None`` over a gap, a pill or blank space.

        """
        position = self._position_at(point)
        if position is None or self.position_map.note_at(position) is not None:
            return None
        token_id = self.position_map.token_at(position)
        span = self.token_to_position.get(token_id) if token_id is not None else None
        if token_id is None or span is None or not span[0] <= position < span[1]:
            return None
        return token_id if token_id in self.tokens_by_id else None

    # ------------------------------------------------------------------
    # Mouse and keys
    # ------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Select what was clicked; modifiers are ignored.

        Args:
            event: The mouse press event.

        """
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self._click(event.position().toPoint())

    def _click(self, point: QPoint) -> None:
        """
        Route a click to the pill, token, sentence or blank handler.

        Args:
            point: The click's viewport point.

        """
        note = self._pill_at(point)
        if note is not None:
            self._click_note(note)
            return
        token_id = self._token_at(point)
        if token_id is not None:
            self._click_token(token_id)
            return
        position = self._position_at(point)
        in_gap = (
            position is not None and self.position_map.note_at(position) is not None
        )
        sentence = (
            None
            if position is None or in_gap
            else self.position_map.sentence_at(position, Column.MODERN_ENGLISH)
        )
        if sentence is not None:
            self._click_me_sentence(sentence)
        else:
            self._deselect()

    def _click_token(self, token_id: int) -> None:
        """
        Select a token, or deselect it shortly after a second click.

        Args:
            token_id: The clicked token's id.

        """
        if self.selection.token_id == token_id:
            self._deselect_timer.start(DESELECT_DELAY_MS)
            return
        self._deselect_timer.stop()
        token = self.tokens_by_id[token_id]
        self.selection.select_note(None)
        self.selection.select_token(token)
        self.token_selected.emit(token)
        self.sentence_clicked.emit(token.sentence_id)

    def _click_note(self, number: int) -> None:
        """
        Select a note, or clear it when it is already selected.

        Args:
            number: The clicked pill's note number.

        """
        self._deselect_timer.stop()
        if self.selection.note_number == number:
            self.selection.select_note(None)
            return
        self.selection.select_note(number)
        self.note_clicked.emit(number)

    def _click_me_sentence(self, sentence_id: int) -> None:
        """
        Toggle a Modern English sentence.

        Args:
            sentence_id: The clicked sentence's id.

        """
        self._deselect_timer.stop()
        if self.selection.sentence_id == sentence_id:
            self._deselect()
            return
        had_token = self.selection.token_id is not None
        self.selection.select_note(None)
        self.selection.toggle_sentence(sentence_id)
        if had_token:
            self.token_deselected.emit()
        self.sentence_clicked.emit(sentence_id)

    def _deselect(self) -> None:
        """
        Clear the selection and say what was unselected.
        """
        self._deselect_timer.stop()
        had_token = self.selection.token_id is not None
        had_sentence = self.selection.context_sentence_id is not None
        self.selection.clear()
        if had_token:
            self.token_deselected.emit()
        if had_sentence:
            self.sentence_unselected.emit()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Report the token under the pointer when it changes.

        Args:
            event: The mouse move event.

        """
        token_id = self._token_at(event.position().toPoint())
        if token_id != self._hovered_id:
            self._hovered_id = token_id
            self.token_hovered.emit(
                self.tokens_by_id.get(token_id) if token_id is not None else None
            )
        super().mouseMoveEvent(event)

    def viewportEvent(self, event: QEvent) -> bool:  # noqa: N802
        """
        Report no hover when the pointer leaves the viewport.

        Args:
            event: The viewport event.

        Returns:
            Whether the event was handled.

        """
        if event.type() == QEvent.Type.Leave:
            self._clear_hover()
        return super().viewportEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        """
        Report that the pointer left, so no token is hovered.

        Args:
            event: The leave event.

        """
        self._clear_hover()
        super().leaveEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Ask the window to show the token's sentence in the main window.

        Args:
            event: The mouse double-click event.

        """
        token_id = self._token_at(event.position().toPoint())
        if token_id is not None:
            self.sentence_activated.emit(self.tokens_by_id[token_id].sentence_id)
        # Skip the base class, whose double-click opens the annotation dialog.
        super(OldEnglishTextEdit, self).mouseDoubleClickEvent(event)
        cursor = self.textCursor()
        cursor.clearSelection()
        self.setTextCursor(cursor)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Copy the selected text on Ctrl+C; other keys keep Qt's read-only meaning.

        Args:
            event: The key event.

        """
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy()
            event.accept()
            return
        super(OldEnglishTextEdit, self).keyPressEvent(event)
