"""Guard for navigation and search while a sentence is in Old English edit mode."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from oeapp.services.logs import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from oeapp.ui.sentence_card import SentenceCard

#: Module logger.
logger = get_logger(__name__)


class EditModeGuard:
    """
    Blocks paths that would lose an uncommitted Old English edit.

    Controls stay enabled so they can answer. A guarded path calls
    :meth:`blocked` first and stops when it returns ``True``. A block flashes
    the editing card's outline and shows a status message. The third
    consecutive block also shows a notice that explains how to leave edit mode.

    Args:
        cards: Returns the loaded sentence cards.
        show_message: Shows a status-bar message.
        show_notice: Shows the notice dialog.
        message: The status-bar message for a block.

    """

    #: Consecutive blocked attempts that bring up the notice.
    NOTICE_AFTER: Final[int] = 3

    def __init__(
        self,
        cards: Callable[[], Iterable[SentenceCard]],
        show_message: Callable[[str], None],
        show_notice: Callable[[], object],
        message: str,
    ) -> None:
        """
        Store collaborators.

        Args:
            cards: Returns the loaded sentence cards.
            show_message: Shows a status-bar message.
            show_notice: Shows the notice dialog.
            message: The status-bar message for a block.

        """
        #: Returns the loaded sentence cards.
        self._cards = cards
        #: Shows a status-bar message.
        self._show_message = show_message
        #: Shows the notice dialog.
        self._show_notice = show_notice
        #: Status-bar message for a block.
        self._message = message
        #: Consecutive blocked attempts since the last reset.
        self.attempts = 0

    def editing_cards(self) -> list[SentenceCard]:
        """
        Return the cards now in Old English edit mode.

        Returns:
            The editing cards, usually zero or one.

        """
        return [c for c in self._cards() if c.oe_text_edit.in_edit_mode]

    def blocked(self, what: str) -> bool:
        """
        Say whether ``what`` is blocked by an edit in progress, and answer it.

        Args:
            what: Short name of the attempted action, for the log.

        Returns:
            ``True`` when a card is being edited and the action must not run.

        Side Effects:
            When blocked: flashes each editing card, shows the status message,
            and on the third consecutive block shows the notice and
            resets the count. When not blocked: resets the count.

        """
        editing = self.editing_cards()
        if not editing:
            self.reset()
            return False
        logger.debug("edit_mode_guard.blocked", what=what)
        for card in editing:
            card.flash_edit_outline()
        self._show_message(self._message)
        self.attempts += 1
        if self.attempts >= self.NOTICE_AFTER:
            self.reset()
            self._show_notice()
        return True

    def reset(self) -> None:
        """Forget consecutive blocked attempts."""
        self.attempts = 0
