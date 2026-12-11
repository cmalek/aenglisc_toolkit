"""Incremental, cancellable search results of the Full Translation view."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, Literal

from PySide6.QtCore import QObject, QTimer, Signal

from oeapp.ui.full_translation.constants import MAX_SEARCH_HITS, SEARCH_SLICE_MS
from oeapp.ui.full_translation.view_mode import Column  # noqa: TC001

if TYPE_CHECKING:
    from collections.abc import Callable

    from oeapp.ui.full_translation.chapter_stack import ChapterStack
    from oeapp.ui.full_translation.notes_footer import NotesFooter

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


@dataclass(frozen=True)
class _Memo:
    """
    A finished, uncapped search kept to make the next query cheap.

    Args:
        pattern: The case-folded pattern searched.
        generation: The stack's ``search_generation`` it was searched at.
        chapters: Indexes of the chapters that had text results.
        hits: The complete result list.

    """

    #: The case-folded pattern searched.
    pattern: str
    #: The stack's ``search_generation`` it was searched at.
    generation: int
    #: Indexes of the chapters that had text results.
    chapters: frozenset[int] = field(default_factory=frozenset)
    #: The complete result list.
    hits: tuple[Hit, ...] = ()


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
        #: The last finished, uncapped search.
        self._memo: _Memo | None = None
        #: Chapters worth scanning for the current pattern, or ``None`` for all.
        self._candidates: frozenset[int] | None = None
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
        self._candidates = None
        if pattern and not self._reuse_memo(pattern):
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
        self._scan_for_step(direction)
        if not self._hits:
            return None, None
        size = len(self._hits)
        target = self.current_index + direction
        message: str | None = None
        if 0 <= target < size:
            self.current_index = target
        else:
            self.current_index = 0 if direction > 0 else size - 1
            if size > 1:
                message = WRAPPED_TO_FIRST if direction > 0 else WRAPPED_TO_LAST
        self.changed.emit()
        return self.current(), message

    def select_nearest(self, rank_of: Callable[[int], int | None], top: int) -> None:
        """
        Make the first text result at or after a reading position current.

        Scans on until such a result is found or the scan ends. Falls back to
        the last text result when none lies at or after the position.

        Args:
            rank_of: Maps a sentence id to its reading position.
            top: The reading position to stay near.

        Side Effects:
            Moves :attr:`current_index`, may scan further and emits
            :attr:`changed`.

        """

        def nearest() -> int | None:
            for index, hit in enumerate(self._hits):
                if hit.kind == "text" and (rank_of(hit.sentence_id) or 0) >= top:
                    return index
            return None

        found = nearest()
        while found is None and self.is_searching:
            self._advance_scan()
            found = nearest()
        if found is None:
            text = [i for i, hit in enumerate(self._hits) if hit.kind == "text"]
            found = text[-1] if text else None
        if found is not None:
            self.current_index = found
        self.changed.emit()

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

    def _scan_for_step(self, direction: int) -> None:
        """
        Scan as far as stepping needs.

        Forward needs one result beyond the current one; backward from the
        first result needs the last, so it finishes the scan (or reaches the
        cap).

        Args:
            direction: The step direction.

        Side Effects:
            Runs scan slices synchronously.

        """
        if direction > 0:
            want = self.current_index + 2
            while self.is_searching and len(self._hits) < want:
                self._advance_scan()
        elif self.current_index <= 0:
            while self.is_searching:
                self._advance_scan()

    def _reuse_memo(self, pattern: str) -> bool:
        """
        Use the last finished search to answer or narrow this one.

        Args:
            pattern: The new pattern.

        Returns:
            ``True`` when the results were restored whole (an identical
            pattern); otherwise ``False``, with the candidate chapters set
            when the new pattern extends the old one (every match of it
            holds a match of the old pattern, so other chapters cannot match).

        Side Effects:
            May fill the results and the candidates.

        """
        memo = self._memo
        folded = pattern.casefold()
        if (
            memo is None
            or memo.generation != self._stack.search_generation
            or memo.pattern not in folded
        ):
            return False
        if memo.pattern == folded:
            self._hits = list(memo.hits)
            self._next_chapter = len(self._stack.chapters)
            self._notes_done = True
            self.current_index = 0 if self._hits else -1
            self.progress.emit(self._next_chapter, self._next_chapter)
            return True
        self._candidates = memo.chapters
        return False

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
            if self._candidates is None or self._next_chapter in self._candidates:
                self._add_chapter_hits(self._next_chapter)
            self._next_chapter += 1
            if time.perf_counter() >= deadline:
                break
        if self._next_chapter >= total or self.capped:
            self._add_note_hits()
        if self.current_index < 0 and self._hits:
            self.current_index = 0
        if self._notes_done and not self.capped:
            self._remember()
        self.progress.emit(min(self._next_chapter, total), total)
        if not self._notes_done:
            self._timer.start()

    def _remember(self) -> None:
        """
        Keep the finished search for the next, possibly extended, query.

        Side Effects:
            Replaces the memo.
        """
        if self._next_chapter < len(self._stack.chapters):
            return
        self._memo = _Memo(
            self.pattern.casefold(),
            self._stack.search_generation,
            frozenset(h.chapter_index for h in self._hits if h.kind == "text"),
            tuple(self._hits),
        )

    def _add_chapter_hits(self, index: int) -> None:
        """
        Add one chapter's results: the first occurrence per sentence column.

        Args:
            index: Index of the chapter.

        Side Effects:
            Appends results; sets :attr:`capped` at the cap.

        """
        seen: set[tuple[int, Column | None]] = set()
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
