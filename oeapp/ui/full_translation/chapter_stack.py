"""One scroll area holding every chapter table of the Full Translation view."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QApplication, QFrame, QScrollArea, QVBoxLayout, QWidget

from oeapp.models.full_translation_rows import RowKind
from oeapp.services.full_translation_rows import FullTranslationRowPlanner
from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder
from oeapp.ui.full_translation.chapter_text_edit import ChapterTextEdit
from oeapp.ui.full_translation.constants import (
    GUTTER_WIDTH_PX,
    MAX_BUILT_CHAPTERS,
    RELAYOUT_DELAY_MS,
    ROW_ESTIMATE_PX,
    SCROLL_BUILD_DELAY_MS,
    SEARCH_CACHE_CHAPTERS,
    SINGLE_COLUMN_ESTIMATE_SCALE,
    STANZA_LINE_ESTIMATE_PX,
)
from oeapp.ui.full_translation.heading_style import HeadingStyle
from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.view_mode import Column, ViewMode

if TYPE_CHECKING:
    from PySide6.QtGui import QFont, QResizeEvent, QShowEvent

    from oeapp.models.full_translation_rows import ChapterRows, TableRow
    from oeapp.models.project import Project
    from oeapp.models.token import Token
    from oeapp.services.note_numbering import NoteNumbering
    from oeapp.ui.full_translation.reading_selection import ReadingSelection

#: Distance below the viewport top at which :meth:`ChapterStack.top_sentence_id`
#: looks for the sentence at the top (inside the first line of a sentence that
#: :meth:`ChapterStack.scroll_to_sentence` placed with its default padding).
TOP_PROBE_PX = 18

#: Most layout passes :meth:`ChapterStack._settle` makes.
SETTLE_PASSES = 4

#: Most passes :meth:`ChapterStack._build_near_viewport` makes; each pass builds
#: the chapters near the viewport and may move others into range when real
#: heights replace estimated ones.
BUILD_PASSES = 4


@dataclass
class ChapterSlot:
    """
    One chapter: its rows and, once built, its document, positions and widget.

    A slot starts unbuilt: ``document``, ``position_map`` and ``widget`` are
    ``None`` and a placeholder of estimated height stands in. Building fills
    all three; the document and map belong to the slot, not to the widget.

    Args:
        rows: The chapter's planned rows.
        document: The chapter's table document, or ``None`` until built.
        position_map: Where tokens, sentences and notes sit in the document,
            or ``None`` until built.
        widget: The chapter's editor, or ``None`` until built.
        placeholder: The stand-in of estimated height, or ``None`` once built.
        row_estimates: The estimated height in pixels of each planned row.
        search_text: Case-folded text of the chapter's sentences, filled by
            the first search.

    """

    #: The chapter's planned rows.
    rows: ChapterRows
    #: The chapter's table document, or ``None`` until built.
    document: QTextDocument | None = None
    #: Where tokens, sentences and notes sit in the document, or ``None``.
    position_map: PositionMap | None = None
    #: The chapter's editor, or ``None``.
    widget: ChapterTextEdit | None = None
    #: The stand-in of estimated height while unbuilt.
    placeholder: QWidget | None = None
    #: The estimated height in pixels of each planned row.
    row_estimates: tuple[int, ...] = ()
    #: Case-folded sentence text used to skip chapters a search cannot match.
    search_text: str | None = None


@dataclass(frozen=True)
class StackHit:
    """
    One search occurrence in the stack.

    Args:
        chapter_index: Index of the chapter in :attr:`ChapterStack.chapters`.
        sentence_id: The sentence holding the occurrence.
        column: The column the occurrence is in.
        start: Start offset in the chapter document.
        end: End offset in the chapter document.

    """

    #: Index of the chapter in the stack.
    chapter_index: int
    #: The sentence holding the occurrence.
    sentence_id: int
    #: The column the occurrence is in.
    column: Column
    #: Start offset in the chapter document.
    start: int
    #: End offset in the chapter document.
    end: int


class ChapterStack(QScrollArea):
    """
    Every chapter of a project as a table, stacked in one scroll area.

    The stack owns the only scrollbar, forwards the chapters' reading signals,
    shares one :class:`ReadingSelection` with every chapter and keeps the
    chapters' last width while a resize burst is under way, so the tables
    relayout once, after :data:`RELAYOUT_DELAY_MS`.

    Args:
        project: The project to show.
        notes: Project-wide note numbering.
        oe_font: Pixel-sized Old English font.
        me_font: Pixel-sized Modern English font.
        selection: The window's reading selection.
        parent: Parent widget.

    """

    #: Most throwaway chapter documents kept for searching unbuilt chapters.
    SEARCH_CACHE_CHAPTERS = SEARCH_CACHE_CHAPTERS

    #: Emitted with the token when a token is selected.
    token_selected = Signal(object)
    #: Emitted when the selected token is deselected.
    token_deselected = Signal()
    #: Emitted with the sentence id when a sentence is selected.
    sentence_clicked = Signal(int)
    #: Emitted when the selected sentence is unselected.
    sentence_unselected = Signal()
    #: Emitted with the note number when a note pill is clicked.
    note_clicked = Signal(int)
    #: Emitted with the token under the pointer, else ``None``.
    token_hovered = Signal(object)
    #: Emitted with the sentence id when a token is double-clicked.
    sentence_activated = Signal(int)

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        project: Project,
        notes: NoteNumbering,
        oe_font: QFont,
        me_font: QFont,
        selection: ReadingSelection,
        parent: QWidget | None = None,
    ) -> None:
        """
        Plan the project and stack a placeholder for every chapter.

        Chapters are built (document, map and editor) when they scroll near
        the viewport, not here.

        Args:
            project: The project to show.
            notes: Project-wide note numbering.
            oe_font: Pixel-sized Old English font.
            me_font: Pixel-sized Modern English font.
            selection: The window's reading selection.
            parent: Parent widget.

        """
        super().__init__(parent)
        #: Writes chapter rows into documents.
        self._builder = ChapterTableBuilder(oe_font, me_font, notes)
        #: The window's reading selection.
        self._selection = selection
        #: Note number to the ids of its first and last token.
        self._note_spans: dict[int, tuple[int, int]] = {
            number: (note.start_token, note.end_token)
            for number, note in notes.numbered
            if note.start_token and note.end_token
        }
        #: The shown view mode.
        self._mode = ViewMode.SIDE_BY_SIDE
        #: Bumped whenever document offsets change; search memos key on it.
        self.search_generation = 0
        #: Least-recently-used throwaway documents of searched unbuilt chapters.
        self._search_cache: OrderedDict[int, tuple[QTextDocument, PositionMap]] = (
            OrderedDict()
        )
        #: The width the chapter widgets currently follow.
        self._applied_width: int | None = None
        #: Chapter index of every sentence, in reading order.
        self._sentence_chapter: dict[int, int] = {}
        #: Every sentence id, in reading order.
        self._sentence_order: list[int] = []
        #: Reading position of every sentence id.
        self._sentence_rank: dict[int, int] = {}
        #: The search text the chapters mark, or ``""``.
        self._search_pattern = ""
        #: Index of the chapter that paints the current search hit, if any.
        self._hit_chapter: int | None = None
        #: The chapters, in order.
        self.chapters: list[ChapterSlot] = []
        #: Builds the chapters a scroll brought near the viewport.
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.setInterval(SCROLL_BUILD_DELAY_MS)
        self._scroll_timer.timeout.connect(self._build_near_viewport)
        #: Runs the relayout once a resize burst is over.
        self._relayout_timer = QTimer(self)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.setInterval(RELAYOUT_DELAY_MS)
        self._relayout_timer.timeout.connect(self.relayout_now)
        #: The widget that holds the chapter editors.
        self._body = QWidget()
        #: The vertical layout of the chapter editors.
        self._column = QVBoxLayout(self._body)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(0)
        # Spare height goes below the chapters, never between or above them.
        self._column.addStretch(1)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Always on, so the viewport width never changes when the content grows.
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setWidget(self._body)
        for rows in FullTranslationRowPlanner(project).plan():
            self._add_chapter(rows)
        self.verticalScrollBar().valueChanged.connect(
            lambda _value: self._scroll_timer.start()
        )

    # ------------------------------------------------------------------
    # Building
    # ------------------------------------------------------------------

    def _add_chapter(self, rows: ChapterRows) -> None:
        """
        Stack an unbuilt chapter, a placeholder of estimated height.

        Args:
            rows: The chapter's planned rows.

        Side Effects:
            Appends a slot and its placeholder and records its sentences.

        """
        index = len(self.chapters)
        estimates = self._estimates(rows)
        placeholder = QWidget(self._body)
        placeholder.setFixedHeight(max(sum(estimates), 1))
        for row in rows.rows:
            for sentence in row.sentences:
                self._sentence_chapter[sentence.id] = index
                self._sentence_rank[sentence.id] = len(self._sentence_order)
                self._sentence_order.append(sentence.id)
        slot = ChapterSlot(rows, placeholder=placeholder, row_estimates=estimates)
        self.chapters.append(slot)
        self._column.insertWidget(index, placeholder)

    def _estimates(self, rows: ChapterRows) -> tuple[int, ...]:
        """
        Estimate every row of a chapter for the shown view mode.

        Args:
            rows: The chapter's planned rows.

        Returns:
            The estimated height in pixels of each row.

        """
        single = len(self._mode.columns) == 1
        return tuple(self._estimate_row(row, single=single) for row in rows.rows)

    @staticmethod
    def _estimate_row(row: TableRow, *, single: bool = False) -> int:
        """
        Estimate a row's height before it is laid out.

        Args:
            row: The planned row.

        Keyword Args:
            single: Whether only one content column is shown.

        Returns:
            The estimated height in pixels.

        """
        base = ROW_ESTIMATE_PX[row.kind]
        if row.kind is RowKind.STANZA:
            lines = max(sentence.text_oe.count("\n") + 1 for sentence in row.sentences)
            base = max(base, STANZA_LINE_ESTIMATE_PX * lines)
        if single:
            base = round(base * SINGLE_COLUMN_ESTIMATE_SCALE[row.kind])
        return base

    def ensure_built(self, index: int) -> ChapterSlot:
        """
        Build a chapter's document, map and editor if it has none.

        Args:
            index: Index of the chapter in :attr:`chapters`.

        Returns:
            The built slot.

        Side Effects:
            Replaces the placeholder with the editor; when it was above the
            viewport the scroll value follows the height change.

        """
        self._build_slots([index])
        return self.chapters[index]

    def _build_slots(self, indices: list[int]) -> None:
        """
        Build the unbuilt chapters among some indices, keeping the view still.

        Args:
            indices: Chapter indices.

        Side Effects:
            Builds the chapters, lays the column out and adds the height change
            of every chapter that sat wholly above the viewport top to the
            scroll value, so the visible text does not move.

        """
        top = self.verticalScrollBar().value()
        above: list[tuple[ChapterSlot, int]] = []
        built = False
        for index in indices:
            slot = self.chapters[index]
            placeholder = slot.placeholder
            if slot.widget is not None or placeholder is None:
                continue
            if placeholder.y() + placeholder.height() <= top:
                above.append((slot, placeholder.height()))
            self._materialize(slot)
            built = True
        if not built:
            return
        self._settle()
        delta = sum(slot.widget.height() - old for slot, old in above if slot.widget)
        if delta:
            self.verticalScrollBar().setValue(top + delta)

    def _materialize(self, slot: ChapterSlot) -> None:
        """
        Build one slot's document and map and swap its placeholder for an editor.

        Args:
            slot: The unbuilt slot.

        Side Effects:
            Fills the slot and replaces the placeholder in the column.

        """
        document = QTextDocument()
        self._builder.build(document, slot.rows, self._mode)
        slot.document = document
        slot.position_map = PositionMap.from_document(document)
        edit = ChapterTextEdit(self._body)
        edit.resize(self._applied_width or self.viewport().width(), edit.height())
        edit.apply_selection(self._selection)
        self._forward_signals(edit)
        self._show_in(edit, slot)
        slot.widget = edit
        placeholder = slot.placeholder
        if placeholder is not None:
            self._column.insertWidget(self._column.indexOf(placeholder), edit)
            self._column.removeWidget(placeholder)
            placeholder.hide()
            placeholder.deleteLater()
        slot.placeholder = None
        edit.show()

    def _build_near_viewport(self) -> None:
        """
        Build every unbuilt chapter within one viewport height of the view.

        Side Effects:
            Builds chapters; bounded by :data:`BUILD_PASSES` because real
            heights replacing estimates can bring more chapters into range.
        """
        self._scroll_timer.stop()
        for _ in range(BUILD_PASSES):
            height = self.viewport().height()
            top = self.verticalScrollBar().value()
            low, high = top - height, top + 2 * height
            wanted = [
                index
                for index, slot in enumerate(self.chapters)
                if slot.placeholder is not None
                and slot.placeholder.y() + slot.placeholder.height() > low
                and slot.placeholder.y() < high
            ]
            if not wanted:
                break
            self._build_slots(wanted)
        self._evict_distant()

    def _evict_distant(self) -> None:
        """
        Drop built chapters beyond :data:`MAX_BUILT_CHAPTERS`, farthest first.

        Side Effects:
            Turns each evicted chapter back into a placeholder of its real
            height, so nothing moves. Chapters within one viewport height of
            the view and the chapter of the current search hit stay built.
        """
        built = [i for i, slot in enumerate(self.chapters) if slot.widget is not None]
        if len(built) <= MAX_BUILT_CHAPTERS:
            return
        height = self.viewport().height()
        top = self.verticalScrollBar().value()
        low, high = top - height, top + 2 * height
        centre = top + height // 2
        far: list[tuple[int, int]] = []
        for index in built:
            widget = self.chapters[index].widget
            if widget is None or index == self._hit_chapter:
                continue
            if widget.y() + widget.height() > low and widget.y() < high:
                continue
            far.append((abs(widget.y() + widget.height() // 2 - centre), index))
        far.sort(reverse=True)
        for _distance, index in far[: len(built) - MAX_BUILT_CHAPTERS]:
            self._evict(index)

    def _evict(self, index: int) -> None:
        """
        Replace a built chapter's editor with a placeholder of its real height.

        Args:
            index: Index of the built chapter.

        Side Effects:
            Deletes the editor and drops the slot's document and map; the
            placeholder's row estimates are scaled to the real height.

        """
        slot = self.chapters[index]
        edit = slot.widget
        if edit is None:
            return
        real = edit.height()
        estimates = slot.row_estimates
        total = sum(estimates) or 1
        slot.row_estimates = tuple(max(round(e * real / total), 1) for e in estimates)
        placeholder = QWidget(self._body)
        placeholder.setFixedHeight(max(real, 1))
        placeholder.resize(edit.width(), max(real, 1))
        self._column.insertWidget(self._column.indexOf(edit), placeholder)
        self._column.removeWidget(edit)
        edit.hide()
        # Give the editor its own empty document first, so it never points at
        # the chapter document this frees.
        edit.setDocument(QTextDocument(edit))
        edit.deleteLater()
        placeholder.show()
        slot.placeholder = placeholder
        slot.widget = None
        slot.document = None
        slot.position_map = None

    def _show_in(self, edit: ChapterTextEdit, slot: ChapterSlot) -> None:
        """
        Show a slot's document in an editor.

        Args:
            edit: The editor.
            slot: The chapter slot.

        """
        tokens: dict[int, Token] = {
            token.id: token
            for row in slot.rows.rows
            for sentence in row.sentences
            for token in sentence.sorted_tokens[0]
            if token.id is not None
        }
        if slot.document is None or slot.position_map is None:
            return
        edit.highlight_layers.set_search_pattern(self._search_pattern or None)
        edit.show_chapter(slot.document, slot.position_map, tokens, self._note_spans)

    def _forward_signals(self, edit: ChapterTextEdit) -> None:
        """
        Re-emit an editor's reading signals from the stack.

        Args:
            edit: The chapter editor.

        """
        edit.token_selected.connect(self.token_selected)
        edit.token_deselected.connect(self.token_deselected)
        edit.sentence_clicked.connect(self.sentence_clicked)
        edit.sentence_unselected.connect(self.sentence_unselected)
        edit.note_clicked.connect(self.note_clicked)
        edit.token_hovered.connect(self.token_hovered)
        edit.sentence_activated.connect(self.sentence_activated)

    def set_mode(self, mode: ViewMode) -> None:
        """
        Rebuild every built chapter for a view mode, keeping the top sentence.

        Args:
            mode: The view mode to show.

        Side Effects:
            Rebuilds every built chapter document and position map and
            scrolls so the sentence that was at the top stays there. Unbuilt
            chapters are stale by construction: they build in the new mode
            when they come near. The selection is the window's and is not
            touched.

        """
        top = self.top_sentence_id()
        self._mode = mode
        self._search_cache.clear()
        self.search_generation += 1
        for slot in self.chapters:
            if slot.document is None:
                self._reestimate(slot)
                continue
            # A fresh document, as _materialize builds: rebuilding the one an
            # editor shows relays the whole table out after every insertion.
            slot.document = QTextDocument()
            self._builder.build(slot.document, slot.rows, mode)
            slot.position_map = PositionMap.from_document(slot.document)
            if slot.widget is not None:
                self._show_in(slot.widget, slot)
                # Fitting the columns may have replaced the editor's map.
                slot.position_map = slot.widget.position_map
        self._settle()
        if top is not None:
            self.scroll_to_sentence(top)

    def _reestimate(self, slot: ChapterSlot) -> None:
        """
        Re-estimate an unbuilt chapter for the shown view mode.

        Args:
            slot: The slot; one with a widget is left alone.

        Side Effects:
            Replaces the slot's row estimates and its placeholder's height.

        """
        if slot.widget is not None or slot.placeholder is None:
            return
        slot.row_estimates = self._estimates(slot.rows)
        slot.placeholder.setFixedHeight(max(sum(slot.row_estimates), 1))

    # ------------------------------------------------------------------
    # Width
    # ------------------------------------------------------------------

    @property
    def relayout_pending(self) -> bool:
        """
        Whether a resize is waiting for its debounced relayout.

        Returns:
            ``True`` while the relayout timer is running.

        """
        return self._relayout_timer.isActive()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Follow the viewport width at once the first time, later after a delay.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        if self._applied_width is None:
            self.relayout_now()
        else:
            self._relayout_timer.start()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Lay the chapters out at the shown width, once the viewport has its size.

        Args:
            event: The show event.

        Side Effects:
            Makes the chapters follow the viewport width at once.

        """
        super().showEvent(event)
        self._applied_width = None
        self.relayout_now()

    def relayout_now(self) -> None:
        """
        Make every built chapter follow the viewport width.

        Side Effects:
            Stops a pending relayout and resizes the chapter column, which
            re-fits every built chapter's columns (placeholders just follow
            the width), builds the chapters now near the viewport; a scrolled
            view keeps its top sentence.
        """
        self._relayout_timer.stop()
        width = self.viewport().width()
        if width == self._applied_width:
            return
        scrolled = self.verticalScrollBar().value() > 0
        top = self.top_sentence_id() if scrolled else None
        self._applied_width = width
        self._body.setFixedWidth(width)
        self._settle()
        self._build_near_viewport()
        if top is not None:
            self.scroll_to_sentence(top)

    def _settle(self) -> None:
        """
        Lay the chapter column out now, so geometry queries are current.

        Side Effects:
            Evaluates every built chapter's layout and the column's geometry.
        """
        # Widths first, so each document lays out at its real width; then the
        # heights those layouts give. Heights can change the columns' fit, so
        # repeat until the column height is stable.
        height = -1
        for _ in range(SETTLE_PASSES):
            self._column.setGeometry(self._body.rect())
            for slot in self.chapters:
                if slot.document is not None:
                    slot.document.size()
            self._column.invalidate()
            self._column.activate()
            new = max(self._column.sizeHint().height(), self.viewport().height())
            self._body.resize(self._body.width(), new)
            if new == height:
                break
            height = new
        self._column.setGeometry(self._body.rect())
        QApplication.sendPostedEvents(self._body, QEvent.Type.LayoutRequest)

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def edit_for_sentence(self, sentence_id: int) -> ChapterTextEdit | None:
        """
        Find the editor that shows a sentence, building its chapter if needed.

        Args:
            sentence_id: The sentence id.

        Returns:
            The chapter's editor, or ``None`` if the sentence is not shown.

        Side Effects:
            Builds the sentence's chapter when it is not built yet.

        """
        index = self._sentence_chapter.get(sentence_id)
        return None if index is None else self.ensure_built(index).widget

    def scroll_to_sentence(self, sentence_id: int, *, padding: int = 8) -> None:
        """
        Scroll so a sentence starts a little below the viewport top.

        Args:
            sentence_id: The sentence id.

        Keyword Args:
            padding: Pixels between the viewport top and the sentence.

        Side Effects:
            Builds the sentence's chapter and, afterwards, the chapters near
            the new view; moves the vertical scrollbar. Chapters built above
            the view keep the target where it is, and the position is set once
            more at the end, so estimated heights replaced by real ones never
            leave the sentence off its place.

        """
        if not self._place_sentence(sentence_id, padding):
            return
        self._build_near_viewport()
        self._place_sentence(sentence_id, padding)

    def _place_sentence(self, sentence_id: int, padding: int) -> bool:
        """
        Put a sentence ``padding`` pixels below the viewport top.

        Args:
            sentence_id: The sentence id.
            padding: Pixels between the viewport top and the sentence.

        Returns:
            Whether the sentence has a position.

        """
        edit = self.edit_for_sentence(sentence_id)
        if edit is None:
            return False
        spans = edit.position_map.sentence_spans(sentence_id)
        if not spans:
            return False
        cursor = QTextCursor(edit.document())
        cursor.setPosition(min(start for start, _end in spans.values()))
        # Cursor rectangles are in viewport coordinates, which a theme may
        # inset from the editor's own.
        point = QPoint(0, edit.cursorRect(cursor).top())
        top = edit.viewport().mapTo(self._body, point).y()
        self.verticalScrollBar().setValue(top - padding)
        return True

    def sentence_rank(self, sentence_id: int) -> int | None:
        """
        Return a sentence's place in reading order.

        Args:
            sentence_id: The sentence id.

        Returns:
            The zero-based reading position, or ``None`` when it is not shown.

        """
        return self._sentence_rank.get(sentence_id)

    def top_sentence_id(self) -> int | None:
        """
        Find the sentence at the top of the viewport.

        Returns:
            The sentence id, or ``None`` when nothing is shown there. Over an
            unbuilt chapter it is the first sentence of the row the estimated
            heights put there.

        """
        return self._sentence_at_probe(self.verticalScrollBar().value() + TOP_PROBE_PX)

    def visible_sentence_ids(self) -> list[int]:
        """
        List the sentences in view, from the top of the viewport to its bottom.

        Returns:
            The ids in reading order; empty when nothing is shown.

        """
        first = self.top_sentence_id()
        bottom = self.verticalScrollBar().value() + self.viewport().height() - 1
        # The very bottom can be margin below the last row, so look upward.
        last = None
        for lift in range(0, 5 * TOP_PROBE_PX, 6):
            last = self._sentence_at_probe(bottom - lift)
            if last is not None:
                break
        if first is None:
            return []
        order = self._sentence_order
        start = order.index(first)
        stop = start
        if last in self._sentence_chapter:
            stop = max(order.index(last), start)
        return order[start : stop + 1]

    def _sentence_at_probe(self, probe: int) -> int | None:
        """
        Find the sentence at a vertical offset of the scrolled content.

        Args:
            probe: Pixels below the top of the content.

        Returns:
            The sentence id, or ``None`` when nothing is there.

        """
        for slot in self.chapters:
            edit = slot.widget
            if edit is None:
                holder = slot.placeholder
                if holder is not None and probe < holder.y() + holder.height():
                    return self._planned_sentence_at(slot, probe - holder.y())
                continue
            if probe >= edit.y() + edit.height():
                continue
            layout = edit.document().documentLayout()
            margin = edit.document().documentMargin()
            inset = edit.viewport().pos()
            for x in (GUTTER_WIDTH_PX + margin + 10, margin + 10):
                point = QPointF(x, max(probe - edit.y() - inset.y(), 0))
                position = layout.hitTest(point, Qt.HitTestAccuracy.FuzzyHit)
                if slot.position_map is None:
                    continue
                found = slot.position_map.sentence_at(position)
                if found is not None:
                    return found
        return None

    @staticmethod
    def _planned_sentence_at(slot: ChapterSlot, offset: int) -> int | None:
        """
        Find the sentence a placeholder offset falls on, from the row plan.

        Args:
            slot: An unbuilt slot.
            offset: Pixels below the placeholder's top.

        Returns:
            The first sentence of the row at that estimated height, if any.

        """
        edge = 0
        for row, height in zip(slot.rows.rows, slot.row_estimates, strict=True):
            edge += height
            if offset < edge:
                return row.sentences[0].id
        return slot.rows.rows[-1].sentences[0].id if slot.rows.rows else None

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def set_search_pattern(self, pattern: str) -> None:
        """
        Mark a search text in every built chapter, now and as others are built.

        Args:
            pattern: Text to mark case-insensitively; empty clears the marks.

        Side Effects:
            Repaints each built chapter's search layer and drops its current
            hit.

        """
        self._search_pattern = pattern
        self._hit_chapter = None
        for slot in self.chapters:
            if slot.widget is not None:
                slot.widget.set_current_hit(None)
                slot.widget.set_search_pattern(pattern or None)

    def content_insets(self) -> tuple[int, int]:
        """
        Measure how far the chapter tables sit in from the stack's edges.

        Returns:
            ``(left, right)`` pixels: a built editor's style padding plus, on
            the right, the stack's scrollbar. ``(0, 0)`` before any chapter is
            built.

        """
        edit = next((s.widget for s in self.chapters if s.widget is not None), None)
        scrollbar = max(self.width() - self.viewport().width(), 0)
        if edit is None:
            return 0, scrollbar
        view = edit.viewport()
        left = view.x()
        return left, scrollbar + max(edit.width() - view.x() - view.width(), 0)

    def set_current_hit(
        self, chapter_index: int | None, span: tuple[int, int] | None = None
    ) -> None:
        """
        Paint the current search hit in one chapter, or none.

        Args:
            chapter_index: Index of the chapter holding the hit, or ``None``.
            span: ``(start, end)`` offsets in that chapter's document.

        Side Effects:
            Clears the previous hit's chapter and builds the new one.

        """
        previous = self._hit_chapter
        if previous is not None and previous != chapter_index:
            widget = self.chapters[previous].widget
            if widget is not None:
                widget.set_current_hit(None)
        self._hit_chapter = chapter_index if span is not None else None
        if chapter_index is not None and span is not None:
            widget = self.ensure_built(chapter_index).widget
            if widget is not None:
                widget.set_current_hit(span)

    def stop_pending(self) -> None:
        """
        Stop the debounce timers, for a window that is closing.

        Side Effects:
            Stops the relayout and the scroll-build timers.

        """
        self._relayout_timer.stop()
        self._scroll_timer.stop()

    def search_ranges(self, pattern: str) -> list[StackHit]:
        """
        Find every occurrence of a pattern in the searchable cell text.

        This searches every chapter in one call; the Full Translation window
        searches chapter by chapter with :meth:`search_chapter` instead.

        Args:
            pattern: Text to match case-insensitively.

        Returns:
            The occurrences in document order, chapter by chapter.

        """
        hits: list[StackHit] = []
        for index in range(len(self.chapters)):
            hits.extend(self.search_chapter(index, pattern))
        return hits

    def search_chapter(self, index: int, pattern: str) -> list[StackHit]:
        """
        Find every occurrence of a pattern in one chapter's cell text.

        A built chapter is searched in place. An unbuilt chapter is skipped
        when its sentence text cannot contain the pattern; otherwise it is
        built into a throwaway document (no widget) kept in a small
        least-recently-used cache, so the offsets and cell tags are exactly
        those an eager build gives and repeated searches do not rebuild.

        Args:
            index: Index of the chapter.
            pattern: Text to match case-insensitively.

        Returns:
            The occurrences in document order.

        """
        if not pattern:
            return []
        slot = self.chapters[index]
        if slot.document is not None and slot.position_map is not None:
            document, position_map = slot.document, slot.position_map
        elif self._may_contain(slot, pattern.casefold().split()):
            document, position_map = self._search_document(index, slot)
        else:
            return []
        return self._hits_in(index, document, position_map, pattern)

    def search_cache_size(self) -> int:
        """
        Return how many throwaway search documents are kept.

        Returns:
            The cache size, never above :attr:`SEARCH_CACHE_CHAPTERS`.

        """
        return len(self._search_cache)

    def _search_document(
        self, index: int, slot: ChapterSlot
    ) -> tuple[QTextDocument, PositionMap]:
        """
        Return the throwaway document of an unbuilt chapter, building on a miss.

        Args:
            index: Index of the chapter.
            slot: The unbuilt slot.

        Returns:
            The cached or newly built document and its position map.

        Side Effects:
            Builds a document on a miss and evicts the least recently used one
            beyond :attr:`SEARCH_CACHE_CHAPTERS`.

        """
        cached = self._search_cache.get(index)
        if cached is not None:
            self._search_cache.move_to_end(index)
            return cached
        document = QTextDocument()
        self._builder.build(document, slot.rows, self._mode)
        entry = (document, PositionMap.from_document(document))
        self._search_cache[index] = entry
        while len(self._search_cache) > SEARCH_CACHE_CHAPTERS:
            self._search_cache.popitem(last=False)
        return entry

    @staticmethod
    def _may_contain(slot: ChapterSlot, needles: list[str]) -> bool:
        """
        Tell whether a chapter's sentence text can hold every word of a pattern.

        The test is a superset of the real search: cell text is each sentence's
        Old English text and the Modern English text the writers render
        (:meth:`HeadingStyle.modern_text`, so ``[...]`` for a blank one), and a
        pattern spanning spaces or lines only needs each of its words to occur.

        Args:
            slot: An unbuilt slot.
            needles: The case-folded words of the pattern.

        Returns:
            ``False`` only when the chapter cannot match.

        """
        if slot.search_text is None:
            slot.search_text = "\n".join(
                f"{sentence.text_oe}\n{HeadingStyle.modern_text(sentence)}"
                for row in slot.rows.rows
                for sentence in row.sentences
            ).casefold()
        return all(needle in slot.search_text for needle in needles)

    @staticmethod
    def _hits_in(
        index: int, document: QTextDocument, position_map: PositionMap, pattern: str
    ) -> list[StackHit]:
        """
        Find a pattern's occurrences in one chapter document.

        Args:
            index: Index of the chapter.
            document: The chapter document.
            position_map: The map read from the document.
            pattern: Text to match case-insensitively.

        Returns:
            The occurrences that lie inside one searchable cell.

        """
        hits: list[StackHit] = []
        cursor = QTextCursor(document)
        while True:
            cursor = document.find(pattern, cursor)
            if cursor.isNull():
                return hits
            start, end = cursor.selectionStart(), cursor.selectionEnd()
            cell = position_map.content_containing(start, end)
            if cell is not None:
                _s, _e, column, sentence_id = cell
                hits.append(StackHit(index, sentence_id, column, start, end))
