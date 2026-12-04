"""Scroll the main column to a search match once layout has settled (ADR 0025 D2)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPoint, QRect, QTimer

from oeapp.models.search_result import SearchResult
from oeapp.ui.match_locator import MatchLocator

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtWidgets import QWidget

    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.sentence_card import SentenceCard

#: One layout read: content height, card top (content coordinates), card
#: height, scrollbar maximum and viewport height.
Geometry = tuple[int, int, int, int, int]


@dataclass
class _RevealRun:
    """
    Mutable state of one reveal: what to show and the layout reads so far.

    Args:
        result: Result whose match is revealed.
        pattern: Search pattern.
        note_ordinal: Index among the notes matching ``pattern``, for a note result.

    """

    #: Result whose match is revealed.
    result: SearchResult
    #: Search pattern.
    pattern: str
    #: Index among the notes matching ``pattern``, for a note result.
    note_ordinal: int = 0
    #: Number of settle reads taken.
    polls: int = 0
    #: Most recent layout read.
    last: Geometry | None = None
    #: Consecutive settle reads, ending with ``last``, that returned ``last``.
    same_reads: int = 0
    #: Number of verify passes taken after aligning.
    verifies: int = 0
    #: Number of corrective scrolls made by the verify passes.
    corrections: int = 0
    #: Reveal the whole card (no match to locate), e.g. restoring the search origin.
    card_only: bool = False

    def record(self, geometry: Geometry) -> bool:
        """
        Record one settle read and report whether the run should align now.

        A read whose scrollbar maximum is not the content height minus the
        viewport height has a stale range, so it never counts as settled.

        Side Effects:
            Updates ``polls``, ``last`` and ``same_reads``.

        Args:
            geometry: Layout just read.

        Returns:
            True once a consistent geometry has been unchanged for
            ``MatchScroller.SETTLE_STABLE_READS`` consecutive reads, or after
            ``MatchScroller.MAX_POLLS`` reads.

        """
        self.polls += 1
        content_height, _top, _height, maximum, viewport_height = geometry
        consistent = maximum == max(0, content_height - viewport_height)
        same = consistent and geometry == self.last
        self.same_reads = self.same_reads + 1 if same else int(consistent)
        self.last = geometry
        return (
            self.same_reads >= MatchScroller.SETTLE_STABLE_READS
            or self.polls >= MatchScroller.MAX_POLLS
        )

    def confirm(self, geometry: Geometry) -> bool:
        """
        Record one verify pass whose match was in view.

        Side Effects:
            Updates ``verifies`` and ``last``.

        Args:
            geometry: Layout just read.

        Returns:
            True when the layout has not moved since the previous read (or
            ``MatchScroller.MAX_POLLS`` verify passes were taken), so the
            reveal is done.

        """
        self.verifies += 1
        unchanged = geometry == self.last
        self.last = geometry
        return unchanged or self.verifies >= MatchScroller.MAX_POLLS


class MatchScroller:
    """
    Scroll the main column so a search match is in view, and keep it there.

    A freshly loaded section is laid out lazily: a new card first has an
    interim position and size, and the scrollbar range may still belong to the
    previous section. The scroller therefore re-reads the layout every
    ``SETTLE_POLL_MS`` and aligns only once it is stable. Then, on later timer
    ticks, it re-measures the match rectangle and corrects the scroll until the
    match is inside the viewport and the layout has stopped moving
    (ADR 0025 D2).

    Args:
        main_window: Window owning the main column and the sentence cards.

    """

    #: Delay between layout reads while waiting for the layout to settle.
    SETTLE_POLL_MS: Final[int] = 10
    #: Consecutive identical layout reads that count as settled.
    SETTLE_STABLE_READS: Final[int] = 2
    #: Layout reads after which the scroller aligns with what it has; also the
    #: bound on verify passes while the layout keeps moving.
    MAX_POLLS: Final[int] = 20
    #: Corrective scrolls before giving up on showing the whole match.
    MAX_CORRECTIONS: Final[int] = 3
    #: Delay before each verify pass, so layout can move after a scroll.
    VERIFY_DELAY_MS: Final[int] = 30
    #: Space kept above the aligned card or match line.
    PADDING_PX: Final[int] = 8
    #: How long a status-bar message about the reveal stays visible.
    MESSAGE_MS: Final[int] = 2000
    #: Status-bar text when the match does not fit in the viewport.
    UNSHOWN_MESSAGE: Final[str] = "Match could not be fully shown"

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

    @property
    def pending(self) -> bool:
        """
        Whether a reveal is still settling, aligning or verifying.

        Returns:
            True while a reveal is in progress.

        """
        return self._run is not None

    def reveal(self, result: SearchResult, pattern: str, note_ordinal: int = 0) -> None:
        """
        Scroll to ``result``'s match once the layout has settled, then verify.

        Any pending reveal is replaced, so its later reads never scroll.

        Side Effects:
            Schedules layout reads on the event loop; later moves the main
            column's scrollbar and may show a status-bar message.

        Args:
            result: Result whose match should come into view.
            pattern: Search pattern.
            note_ordinal: Index among the notes matching ``pattern``.

        """
        run = _RevealRun(result, pattern, note_ordinal)
        self._run = run
        self._schedule(run, 0, self._poll)

    def reveal_sentence(self, sentence_id: int) -> None:
        """
        Scroll a sentence card into view once the layout has settled, then verify.

        Used to return to the sentence the user was working on when a search
        ends; there is no match, so the card rules alone decide the scroll.

        Side Effects:
            Schedules layout reads; later moves the main column's scrollbar.

        Args:
            sentence_id: Sentence whose card should come into view.

        """
        result = SearchResult(0, 0, sentence_id, "mode_text")
        run = _RevealRun(result, "", card_only=True)
        self._run = run
        self._schedule(run, 0, self._poll)

    def cancel(self) -> None:
        """
        Stop the pending reveal, if any.

        Side Effects:
            Its scheduled reads no longer scroll.

        """
        self._run = None

    def _schedule(
        self,
        run: _RevealRun,
        delay_ms: int,
        step: Callable[[_RevealRun], None],
    ) -> None:
        """
        Schedule the next layout read of ``run``.

        Side Effects:
            Starts a single-shot timer owned by the main window.

        Args:
            run: Run to read for.
            delay_ms: Delay before the read.
            step: ``_poll`` or ``_verify``.

        """
        QTimer.singleShot(delay_ms, self.main_window, lambda: step(run))

    def _lookup(self, run: _RevealRun) -> tuple[SentenceCard, QWidget] | None:
        """
        Look the card and content widget up for one read of ``run``.

        The card is looked up by sentence id on every read, because a section
        reload deletes cards. A run that was replaced or cancelled gets nothing.

        Side Effects:
            Ends the run when the card or content widget is gone.

        Args:
            run: Run being read.

        Returns:
            The card and the scroll area's content widget, or ``None``.

        """
        if run is not self._run:
            return None
        card = self.main_window.project_ui.find_sentence_card(run.result.sentence_id)
        content = self.main_window.main_column.widget()
        if card is None or content is None:
            self._run = None
            return None
        return card, content

    def _read(self, card: SentenceCard, content: QWidget) -> Geometry:
        """
        Read the layout that decides where the match is.

        Args:
            card: Card holding the match.
            content: Scroll area's content widget.

        Returns:
            Content height, card top, card height, scrollbar maximum and
            viewport height.

        """
        column = self.main_window.main_column
        top = card.mapTo(content, QPoint(0, 0)).y()
        return (
            content.height(),
            top,
            card.height(),
            column.verticalScrollBar().maximum(),
            column.viewport().height(),
        )

    def _poll(self, run: _RevealRun) -> None:
        """
        Read the layout once; align and start verifying once it has settled.

        Side Effects:
            Schedules the next read, or aligns and schedules the first verify
            pass.

        Args:
            run: Run being polled.

        """
        found = self._lookup(run)
        if found is None:
            return
        card, content = found
        geometry = self._read(card, content)
        if not run.record(geometry):
            self._schedule(run, self.SETTLE_POLL_MS, self._poll)
            return
        self._align(run, card, geometry[1])
        self._schedule(run, self.VERIFY_DELAY_MS, self._verify)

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
        visible_top = column.verticalScrollBar().value()
        viewport_height = column.viewport().height()
        card_height = card.height()
        if card_height <= viewport_height:
            if (
                card_top >= visible_top
                and card_top + card_height <= visible_top + viewport_height
            ):
                return
            target = card_top
        else:
            rect = self._locate(run, card, viewport_height)
            target = card_top + (rect.top() if rect is not None else 0)
        self._scroll_to(target - self.PADDING_PX)

    def _verify(self, run: _RevealRun) -> None:
        """
        Re-measure the match on a later tick and correct the scroll if needed.

        The reveal ends once the match is inside the viewport on a read whose
        layout has not moved since the previous one. Otherwise the match top is
        aligned again (with ``PADDING_PX``, or less when the match only just
        fits), up to ``MAX_CORRECTIONS`` times; after that its top is put at
        the viewport's top edge and, for a located match taller than the
        viewport, ``UNSHOWN_MESSAGE`` is shown.

        Side Effects:
            May set the main column's scrollbar value, schedule another verify
            pass, or show a status-bar message.

        Args:
            run: Run being verified.

        """
        found = self._lookup(run)
        if found is None:
            return
        card, content = found
        geometry = self._read(card, content)
        rect, located = self._target_rect(run, card, geometry)
        viewport_height = geometry[4]
        visible_top = self.main_window.main_column.verticalScrollBar().value()
        if visible_top <= rect.top() and rect.bottom() < visible_top + viewport_height:
            if run.confirm(geometry):
                self._run = None
            else:
                self._schedule(run, self.VERIFY_DELAY_MS, self._verify)
            return
        if run.corrections < self.MAX_CORRECTIONS:
            run.corrections += 1
            run.last = geometry
            # A match that fits gets only the padding that still lets it fit.
            padding = max(0, min(self.PADDING_PX, viewport_height - rect.height()))
            self._scroll_to(rect.top() - padding)
            self._schedule(run, self.VERIFY_DELAY_MS, self._verify)
            return
        self._run = None
        self._scroll_to(rect.top())
        if located and rect.height() > viewport_height:
            self.main_window.statusBar().showMessage(
                self.UNSHOWN_MESSAGE, self.MESSAGE_MS
            )

    def _locate(
        self, run: _RevealRun, card: SentenceCard, viewport_height: int
    ) -> QRect | None:
        """
        Locate the match in the card.

        Args:
            run: Run whose match is located.
            card: Card holding the match.
            viewport_height: Height above which a note is measured by line.

        Returns:
            The match rectangle in card coordinates, or ``None`` when the
            result is stale.

        """
        if run.card_only:
            return None
        return MatchLocator(card).rect(
            run.result, run.pattern, run.note_ordinal, viewport_height
        )

    def _target_rect(
        self, run: _RevealRun, card: SentenceCard, geometry: Geometry
    ) -> tuple[QRect, bool]:
        """
        Choose the rectangle that must end inside the viewport.

        For a stale result (no match in the card) this is the card, cut to the
        viewport height less ``PADDING_PX``, so the card rules are verified.

        Args:
            run: Run being verified.
            card: Card holding the match.
            geometry: Layout just read.

        Returns:
            The rectangle in content coordinates, and whether it is the match.

        """
        _content, card_top, card_height, _maximum, viewport_height = geometry
        rect = self._locate(run, card, viewport_height)
        if rect is not None:
            return rect.translated(0, card_top), True
        visible = max(1, min(card_height, viewport_height - self.PADDING_PX))
        return QRect(0, card_top, card.width(), visible), False

    def _scroll_to(self, target: int) -> None:
        """
        Scroll the main column to ``target``, clamped to the scrollbar range.

        Side Effects:
            Sets the main column's scrollbar value.

        Args:
            target: Wanted scrollbar value.

        """
        bar = self.main_window.main_column.verticalScrollBar()
        bar.setValue(max(bar.minimum(), min(target, bar.maximum())))
