"""Positions of tokens, sentences and notes read from a rendered table (ADR 0030 D4)."""

from __future__ import annotations

from bisect import bisect_right
from typing import TYPE_CHECKING

from oeapp.ui.full_translation.properties import (
    COLUMN_PROPERTY,
    GUTTER_PROPERTY,
    NOTE_ID_PROPERTY,
    SENTENCE_ID_PROPERTY,
    TOKEN_ID_PROPERTY,
)
from oeapp.ui.full_translation.view_mode import Column

if TYPE_CHECKING:
    from PySide6.QtGui import QTextCharFormat, QTextDocument

#: A tagged run: ``(start, end, value)`` in document positions, end exclusive.
_Run = tuple[int, int, int]

#: NBSP, which wraps a note pill's gap text.
_NBSP = chr(0xA0)


class _Intervals:
    """
    Non-overlapping runs with a sorted start list for ``bisect`` lookups.

    Args:
        runs: ``(start, end, value)`` runs; sorted here by start.

    """

    def __init__(self, runs: list[_Run]) -> None:
        """
        Sort the runs and keep their starts.

        Args:
            runs: ``(start, end, value)`` runs.

        """
        #: The runs, sorted by start.
        self.runs: list[_Run] = sorted(runs)
        #: Sorted run starts.
        self._starts: list[int] = [run[0] for run in self.runs]

    def at(self, position: int, *, inclusive_end: bool) -> int | None:
        """
        Find the value of the run holding a position.

        Args:
            position: A document position.

        Keyword Args:
            inclusive_end: Also accept a position just after a run's last
                character when no run starts there.

        Returns:
            The run's value, or ``None``.

        """
        index = bisect_right(self._starts, position) - 1
        if index < 0:
            return None
        start, end, value = self.runs[index]
        if position < end or (inclusive_end and start < position == end):
            return value
        return None


class PositionMap:
    """
    Where tokens, sentences and notes sit in a rendered chapter document.

    Built by reading the character-format properties of every fragment, so the
    offsets are the rendered ones (caesura gaps, gutter text and note gaps
    included). Gutter text, note-pill gaps and the joiner spaces between
    sentences are not searchable content.

    Args:
        document: The rendered chapter document.

    """

    def __init__(self, document: QTextDocument) -> None:
        """
        Read the document.

        Args:
            document: The rendered chapter document.

        """
        #: Token id to its ``(start, end)`` positions.
        self.token_to_position: dict[int, tuple[int, int]] = {}
        #: Sentence ids in document order.
        self.sentence_ids: list[int] = []
        #: Each note-pill gap as ``(start, end, label)``, in document order.
        self.badges: list[tuple[int, int, str]] = []
        #: Searchable ranges ``(start, end, column, sentence_id)``.
        self._content: list[tuple[int, int, Column, int]] = []
        #: Start offsets of :attr:`_content`, built on first lookup.
        self._content_starts: list[int] | None = None
        #: Sentence id to its overall span per column.
        self._spans: dict[int, dict[Column, tuple[int, int]]] = {}
        token_runs: list[_Run] = []
        sentence_runs: dict[Column, list[_Run]] = {
            Column.OLD_ENGLISH: [],
            Column.MODERN_ENGLISH: [],
        }
        note_runs: list[_Run] = []
        self._read(document, token_runs, sentence_runs, note_runs)
        #: Token lookup.
        self._tokens = _Intervals(token_runs)
        #: Note-gap lookup (value: the note number).
        self._notes = _Intervals(note_runs)
        #: Sentence lookup per column.
        self._sentence_runs = {
            column: _Intervals(runs) for column, runs in sentence_runs.items()
        }
        #: Sentence lookup over both columns.
        self._all_sentences = _Intervals(
            [run for runs in sentence_runs.values() for run in runs]
        )

    @classmethod
    def from_document(cls, document: QTextDocument) -> PositionMap:
        """
        Read a position map from a rendered document.

        Args:
            document: The rendered chapter document.

        Returns:
            The map.

        """
        return cls(document)

    def sentence_spans(self, sentence_id: int) -> dict[Column, tuple[int, int]]:
        """
        Return where a sentence sits in each column.

        Args:
            sentence_id: The sentence id.

        Returns:
            ``(start, end)`` per column the sentence is rendered in; empty
            for an unknown sentence.

        """
        return dict(self._spans.get(sentence_id, {}))

    def token_at(self, position: int) -> int | None:
        """
        Find the token at a position: the character after, else the one before.

        Args:
            position: A document position.

        Returns:
            The token id, or ``None``.

        """
        return self._tokens.at(position, inclusive_end=True)

    def sentence_at(self, position: int, column: Column | None = None) -> int | None:
        """
        Find the sentence at a position.

        Args:
            position: A document position.
            column: Restrict to one content column, or ``None`` for either.

        Returns:
            The sentence id, or ``None``.

        """
        runs = self._all_sentences if column is None else self._sentence_runs[column]
        return runs.at(position, inclusive_end=True)

    def note_at(self, position: int) -> int | None:
        """
        Find the note whose pill gap holds a position.

        Args:
            position: A document position.

        Returns:
            The note number when ``start <= position < end`` of its gap.

        """
        return self._notes.at(position, inclusive_end=False)

    def content_ranges(self) -> list[tuple[int, int, Column, int]]:
        """
        Return the searchable cell text.

        Returns:
            ``(start, end, column, sentence_id)`` in document order, without
            gutter text, note gaps or joiner spaces.

        """
        return list(self._content)

    def content_containing(
        self, start: int, end: int
    ) -> tuple[int, int, Column, int] | None:
        """
        Find the searchable cell text that wholly holds a range.

        Args:
            start: Start offset of the range.
            end: End offset of the range.

        Returns:
            The ``(start, end, column, sentence_id)`` entry whose text holds
            the range, or ``None`` when it touches gutter text, a note gap or
            a joiner space, or spans two cells.

        """
        if self._content_starts is None:
            self._content_starts = [item[0] for item in self._content]
        at = bisect_right(self._content_starts, start) - 1
        if at >= 0 and end <= self._content[at][1]:
            return self._content[at]
        return None

    def _read(
        self,
        document: QTextDocument,
        token_runs: list[_Run],
        sentence_runs: dict[Column, list[_Run]],
        note_runs: list[_Run],
    ) -> None:
        """
        Walk every fragment and fill the maps and run lists.

        Args:
            document: The rendered chapter document.
            token_runs: Receives token runs.
            sentence_runs: Receives sentence runs per column.
            note_runs: Receives note-gap runs.

        """
        block = document.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                fmt = fragment.charFormat()
                if fmt.hasProperty(GUTTER_PROPERTY):
                    continue
                start = fragment.position()
                end = start + fragment.length()
                self._read_fragment(fmt, (start, end), token_runs, sentence_runs)
                if fmt.hasProperty(NOTE_ID_PROPERTY):
                    number = int(fmt.property(NOTE_ID_PROPERTY))
                    note_runs.append((start, end, number))
                    self.badges.append((start, end, fragment.text().strip(_NBSP)))
            block = block.next()

    def _read_fragment(
        self,
        fmt: QTextCharFormat,
        bounds: tuple[int, int],
        token_runs: list[_Run],
        sentence_runs: dict[Column, list[_Run]],
    ) -> None:
        """
        Record one fragment's token, sentence and content run.

        Args:
            fmt: The fragment's character format.
            bounds: ``(start, end)`` positions of the fragment.
            token_runs: Receives token runs.
            sentence_runs: Receives sentence runs per column.

        """
        start, end = bounds
        if fmt.hasProperty(TOKEN_ID_PROPERTY):
            token_id = int(fmt.property(TOKEN_ID_PROPERTY))
            old = self.token_to_position.get(token_id, (start, end))
            self.token_to_position[token_id] = (min(old[0], start), max(old[1], end))
            token_runs.append((start, end, token_id))
        if not fmt.hasProperty(SENTENCE_ID_PROPERTY) or not fmt.hasProperty(
            COLUMN_PROPERTY
        ):
            return
        sentence_id = int(fmt.property(SENTENCE_ID_PROPERTY))
        column = Column(fmt.property(COLUMN_PROPERTY))
        if sentence_id not in self._spans:
            self.sentence_ids.append(sentence_id)
        spans = self._spans.setdefault(sentence_id, {})
        old = spans.get(column, (start, end))
        spans[column] = (min(old[0], start), max(old[1], end))
        self._append_run(sentence_runs[column], (start, end, sentence_id))
        if not fmt.hasProperty(NOTE_ID_PROPERTY):
            self._append_content((start, end, column, sentence_id))

    @staticmethod
    def _append_run(runs: list[_Run], run: _Run) -> None:
        """
        Append a sentence run, joining it to the previous one when they touch.

        A block break is one position, so runs a position apart (the lines of
        a stanza) are joined too.

        Args:
            runs: The run list.
            run: The new run.

        """
        if runs and runs[-1][2] == run[2] and run[0] - runs[-1][1] <= 1:
            runs[-1] = (runs[-1][0], run[1], run[2])
        else:
            runs.append(run)

    def _append_content(self, item: tuple[int, int, Column, int]) -> None:
        """
        Append a content range, joining it to the previous one when contiguous.

        Args:
            item: ``(start, end, column, sentence_id)``.

        """
        self._content_starts = None
        if self._content:
            last = self._content[-1]
            if last[1] == item[0] and last[2:] == item[2:]:
                self._content[-1] = (last[0], item[1], item[2], item[3])
                return
        self._content.append(item)
