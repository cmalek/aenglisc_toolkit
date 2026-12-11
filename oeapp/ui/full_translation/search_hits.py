"""Incremental, cancellable search results of the Full Translation view."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from PySide6.QtCore import QObject, QTimer, Signal

from oeapp.ui.full_translation.constants import MAX_SEARCH_HITS, SEARCH_SLICE_MS

if TYPE_CHECKING:
    from oeapp.ui.full_translation.chapter_stack import ChapterStack
    from oeapp.ui.full_translation.notes_footer import NotesFooter
    from oeapp.ui.full_translation.view_mode import Column

#: Message when stepping forward past the last match (as the main window says).
WRAPPED_TO_FIRST: Final[str] = "Wrapped to first match"

#: Message when stepping back past the first match (as the main window says).
WRAPPED_TO_LAST: Final[str] = "Wrapped to last match"


@dataclass(frozen=True)
class Hit:
    """
    One search result: a sentence column or a footer note holding the pattern.

    ``start`` and ``end`` are the first occurrence, the Current Match; other
    occurrences in the same cell are tinted but are not stops.

    Args:
        kind: ``"text"`` for a table cell, ``"note"`` for a footer note.
        chapter_index: Index of the chapter, or ``-1`` for a note.
        sentence_id: The sentence of a text hit, or ``-1`` for a note.
        column: The column of a text hit, or ``None`` for a note.
        start: Start offset of the first occurrence in the chapter document.
        end: End offset of the first occurrence.
        note_number: The note's number for a note hit, else ``None``.

    """

    #: ``"text"`` for a table cell, ``"note"`` for a footer note.
    kind: Literal["text", "note"]
    #: Index of the chapter, or ``-1`` for a note.
    chapter_index: int
    #: The sentence of a text hit, or ``-1`` for a note.
    sentence_id: int
    #: The column of a text hit, or ``None`` for a note.
    column: Column | None
    #: Start offset of the first occurrence in the chapter document.
    start: int
    #: End offset of the first occurrence.
    end: int
    #: The note's number for a note hit, else ``None``.
    note_number: int | None


class SearchHits(QObject):
    """
    The results of one search over the chapters and the notes, found lazily.

    :meth:`set_pattern` cancels any earlier scan, scans for one slice of
    :data:`SEARCH_SLICE_MS` and, when chapters remain, continues in further
    slices that each yield to the event loop, so a common word over a large
    unbuilt project never freezes the window. The scan stops at
    :data:`MAX_SEARCH_HITS` results (:attr:`capped`) and can be stopped with
    :meth:`cancel`; results found so far stay usable. Results come in
    document order, then footer notes.

    Args:
        stack: The chapter stack to search.
        footer: The notes footer to search.
        parent: Optional parent object.

    """

    #: Emitted with ``(chapters scanned, chapter count)`` after each slice.
    progress = Signal(int, int)
    #: Emitted whenever the result list or the scan state changes.
    changed = Signal()

    def __init__(
        self,
        stack: ChapterStack,
        footer: NotesFooter,
        parent: QObject | None = None,
    ) -> None:
        """
        Create an empty search.

        Args:
            stack: The chapter stack to search.
            footer: The notes footer to search.
            parent: Optional parent object.

        """
        super().__init__(parent)
        #: The chapter stack to search.
        self._stack = stack
        #: The notes footer to search.
        self._footer = footer
        #: The pattern being searched; empty for none.
        self.pattern = ""
        #: The results found so far.
        self._hits: list[Hit] = []
        #: Index of the current result, ``-1`` when none.
        self.current_index = -1
        #: Whether the scan stopped at the result cap.
        self.capped = False
        #: Index of the next chapter to scan.
        self._next_chapter = 0
        #: Whether the notes have been scanned.
        self._notes_done = True
        #: Runs the next slice once the event loop is free.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._run_slice)

    @property
    def count(self) -> int:
        """
        Return the number of results found so far.

        Returns:
            The result count.

        """
        return len(self._hits)

    @property
    def is_searching(self) -> bool:
        """
        Tell whether a scan is still running.

        Returns:
            ``True`` while more slices are scheduled.

        """
        return self._timer.isActive()

    def set_pattern(self, pattern: str) -> int:
        """
        Start a search, cancelling any earlier one.

        Args:
            pattern: Text to find; empty clears the results.

        Returns:
            The results found by the first slice (all of them when the
            project is small); more may follow, see :attr:`is_searching`.

        Side Effects:
            Resets the results, scans one slice and schedules the rest.
            Emits :attr:`changed`.

        """
        self.cancel()
        self.pattern = pattern
        self._hits = []
        self.current_index = -1
        self.capped = False
        self._next_chapter = 0
        self._notes_done = not pattern
        if pattern:
            self._scan(SEARCH_SLICE_MS)
        self.changed.emit()
        return self.count

    def cancel(self) -> None:
        """
        Stop scanning, keeping the results found so far.

        Side Effects:
            Cancels the pending slice.

        """
        self._timer.stop()

    def current(self) -> Hit | None:
        """
        Return the current result.

        Returns:
            The result at :attr:`current_index`, or ``None`` when none.

        """
        if 0 <= self.current_index < len(self._hits):
            return self._hits[self.current_index]
        return None

    def step(self, direction: int) -> tuple[Hit | None, str | None]:
        """
        Move to the next or previous result, wrapping at the ends.

        Stepping forward past the last result found so far scans a little
        further first, so Next never waits for the whole project.

        Args:
            direction: ``1`` for next, ``-1`` for previous.

        Returns:
            The new current result (``None`` when there are none) and a wrap
            message, set only when the step wrapped and there is more than
            one result.

        Side Effects:
            Moves :attr:`current_index`, may scan one slice and emits
            :attr:`changed`.

        """
        if not self._hits:
            return None, None
        if direction > 0 and self.current_index == len(self._hits) - 1:
            self._advance_scan()
        size = len(self._hits)
        target = self.current_index + direction
        message: str | None = None
        if 0 <= target < size:
            self.current_index = target
        elif self.is_searching:
            return self.current(), None
        else:
            self.current_index = 0 if direction > 0 else size - 1
            if size > 1:
                message = WRAPPED_TO_FIRST if direction > 0 else WRAPPED_TO_LAST
        self.changed.emit()
        return self.current(), message

    @staticmethod
    def format_counter(position: int, total: int) -> str:
        """
        Format a result counter exactly as the main window does.

        Args:
            position: One-based position, ``0`` when none.
            total: Number of results.

        Returns:
            For example ``"2 / 7"``.

        """
        return f"{position} / {total}"

    def counter_text(self) -> str:
        """
        Return the counter text.

        Returns:
            ``""`` for an empty pattern, else ``"2 / 7"``; a ``"+"`` follows
            the total while the scan runs or stopped at the cap.

        """
        if not self.pattern:
            return ""
        text = self.format_counter(self.current_index + 1, self.count)
        return text + ("+" if self.capped or self.is_searching else "")

    def _advance_scan(self) -> None:
        """
        Scan one more slice when the scan is unfinished.

        Side Effects:
            Cancels the scheduled slice and runs one now.
        """
        if self.is_searching:
            self._timer.stop()
            self._scan(SEARCH_SLICE_MS)

    def _run_slice(self) -> None:
        """
        Scan one scheduled slice.

        Side Effects:
            Adds results, emits :attr:`progress` and :attr:`changed`.
        """
        self._scan(SEARCH_SLICE_MS)
        self.changed.emit()

    def _scan(self, budget_ms: int) -> None:
        """
        Scan chapters until the budget is spent, then notes when chapters end.

        Args:
            budget_ms: Time to spend before yielding.

        Side Effects:
            Adds results and schedules the next slice when work remains.
            Emits :attr:`progress`.

        """
        deadline = time.perf_counter() + budget_ms / 1000
        total = len(self._stack.chapters)
        while self._next_chapter < total and not self.capped:
            self._add_chapter_hits(self._next_chapter)
            self._next_chapter += 1
            if time.perf_counter() >= deadline:
                break
        if self._next_chapter >= total or self.capped:
            self._add_note_hits()
        if self.current_index < 0 and self._hits:
            self.current_index = 0
        self.progress.emit(min(self._next_chapter, total), total)
        if not self._notes_done:
            self._timer.start()

    def _add_chapter_hits(self, index: int) -> None:
        """
        Add one chapter's results: the first occurrence per sentence column.

        Args:
            index: Index of the chapter.

        Side Effects:
            Appends results; sets :attr:`capped` at the cap.

        """
        seen: set[tuple[int, object]] = set()
        for found in self._stack.search_chapter(index, self.pattern):
            key = (found.sentence_id, found.column)
            if key in seen:
                continue
            seen.add(key)
            if len(self._hits) >= MAX_SEARCH_HITS:
                self.capped = True
                return
            self._hits.append(
                Hit(
                    "text",
                    found.chapter_index,
                    found.sentence_id,
                    found.column,
                    found.start,
                    found.end,
                    None,
                )
            )

    def _add_note_hits(self) -> None:
        """
        Add one result per footer note holding the pattern, once.

        Side Effects:
            Appends results while under the cap; marks the notes done.
        """
        if self._notes_done:
            return
        self._notes_done = True
        for number in self._footer.matching_note_numbers(self.pattern):
            if len(self._hits) >= MAX_SEARCH_HITS:
                self.capped = True
                break
            self._hits.append(Hit("note", -1, -1, None, 0, 0, number))
