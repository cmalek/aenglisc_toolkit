"""Scroll the main column to a search match once layout has settled (ADR 0025 D2)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPoint, QTimer

from oeapp.ui.match_locator import MatchLocator

if TYPE_CHECKING:
    from oeapp.models.search_result import SearchResult
    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.sentence_card import SentenceCard

#: One layout read: content height, card top (content coordinates), card height.
Geometry = tuple[int, int, int]


@dataclass
class _RevealRun:
    """
    Mutable state of one reveal: what to show and the layout reads so far.

    Args:
        result: Result whose match is revealed.
        pattern: Search pattern.
        note_ordinal: Index among the matching notes, for a note result.

    """

    #: Result whose match is revealed.
    result: SearchResult
    #: Search pattern.
    pattern: str
    #: Index among the notes matching ``pattern``, for a note result.
    note_ordinal: int = 0
    #: Number of layout reads taken.
    polls: int = 0
    #: Most recent layout read.
    last: Geometry | None = None
    #: Consecutive reads, ending with ``last``, that returned ``last``.
    same_reads: int = 0

    def record(self, geometry: Geometry) -> bool:
        """
        Record one layout read and report whether the run should align now.

        Side Effects:
            Updates ``polls``, ``last`` and ``same_reads``.

        Args:
            geometry: Content height, card top and card height just read.

        Returns:
            True once the geometry has been unchanged for
            ``MatchScroller.SETTLE_STABLE_READS`` consecutive reads, or after
            ``MatchScroller.MAX_POLLS`` reads.

        """
        self.polls += 1
        self.same_reads = self.same_reads + 1 if geometry == self.last else 1
        self.last = geometry
        return (
            self.same_reads >= MatchScroller.SETTLE_STABLE_READS
            or self.polls >= MatchScroller.MAX_POLLS
        )


class MatchScroller:
    """
    Scroll the main column so a search match is in view.

    A freshly loaded section is laid out lazily: a new card first has an
    interim position and size, and the scrollbar range may still belong to the
    previous section. The scroller therefore re-reads the layout every
    ``SETTLE_POLL_MS`` and aligns only once it is stable (ADR 0025 D2).

    Args:
        main_window: Window owning the main column and the sentence cards.

    """

    #: Delay between layout reads while waiting for the layout to settle.
    SETTLE_POLL_MS: Final[int] = 10
    #: Consecutive identical layout reads that count as settled.
    SETTLE_STABLE_READS: Final[int] = 2
    #: Layout reads after which the scroller aligns with what it has.
    MAX_POLLS: Final[int] = 20
    #: Verify-and-correct passes after aligning (used by the in-view check).
    MAX_CORRECTIONS: Final[int] = 3
    #: Space kept above the aligned card or match line.
    PADDING_PX: Final[int] = 8
    #: How long a status-bar message about the reveal stays visible.
    MESSAGE_MS: Final[int] = 2000

    def __init__(self, main_window: MainWindow) -> None:
        """
        Initialize the instance.

        Args:
            main_window: Window owning the main column and the sentence cards.

        """
        #: Window owning the main column and the sentence cards.
        self.main_window = main_window
        #: The pending reveal, or ``None`` when idle.
        self._run: _RevealRun | None = None

    def reveal(self, result: SearchResult, pattern: str, note_ordinal: int = 0) -> None:
        """
        Scroll to ``result``'s match once the layout has settled.

        Any pending reveal is replaced, so its later reads never scroll.

        Side Effects:
            Schedules layout reads on the event loop; later moves the main
            column's scrollbar.

        Args:
            result: Result whose match should come into view.
            pattern: Search pattern.
            note_ordinal: Index among the notes matching ``pattern``.

        """
        run = _RevealRun(result, pattern, note_ordinal)
        self._run = run
        self._schedule(run, 0)

    def cancel(self) -> None:
        """
        Stop the pending reveal, if any.

        Side Effects:
            Its scheduled reads no longer scroll.

        """
        self._run = None

    def _schedule(self, run: _RevealRun, delay_ms: int) -> None:
        """
        Schedule the next layout read of ``run``.

        Args:
            run: Run to poll.
            delay_ms: Delay before the read.

        """
        QTimer.singleShot(delay_ms, self.main_window, lambda: self._poll(run))

    def _poll(self, run: _RevealRun) -> None:
        """
        Read the layout once and align when it has settled.

        The card is looked up by sentence id on every read, because a section
        reload deletes cards. A run that was replaced or cancelled does nothing.

        Side Effects:
            Schedules the next read, or aligns and ends the run.

        Args:
            run: Run being polled.

        """
        if run is not self._run:
            return
        card = self.main_window.project_ui.find_sentence_card(run.result.sentence_id)
        content = self.main_window.main_column.widget()
        if card is None or content is None:
            self._run = None
            return
        top = card.mapTo(content, QPoint(0, 0)).y()
        geometry = (content.height(), top, card.height())
        if not run.record(geometry):
            self._schedule(run, self.SETTLE_POLL_MS)
            return
        self._run = None
        self._align(run, card, top)

    def _align(self, run: _RevealRun, card: SentenceCard, card_top: int) -> None:
        """
        Scroll so the card, or the match in a tall card, is in view.

        A card that fits and is fully visible is left alone; one that fits but
        is not fully visible gets its top aligned; in a card taller than the
        viewport the match's own top is aligned. Both use ``PADDING_PX``.

        Side Effects:
            Sets the main column's scrollbar value.

        Args:
            run: Run being aligned.
            card: Card holding the match.
            card_top: Card top in content coordinates.

        """
        column = self.main_window.main_column
        bar = column.verticalScrollBar()
        viewport_height = column.viewport().height()
        card_height = card.height()
        if card_height <= viewport_height:
            visible_top = bar.value()
            if (
                card_top >= visible_top
                and card_top + card_height <= visible_top + viewport_height
            ):
                return
            target = card_top
        else:
            rect = MatchLocator(card).rect(
                run.result, run.pattern, run.note_ordinal, viewport_height
            )
            target = card_top + (rect.top() if rect is not None else 0)
        target -= self.PADDING_PX
        bar.setValue(max(bar.minimum(), min(target, bar.maximum())))
