"""Session memory for inline highlighting, keyed by sentence id (ADR 0028)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal

from oeapp.ui.highlight_categories import HighlightMode

if TYPE_CHECKING:
    from collections.abc import Iterable


class HighlightStore(QObject):
    """
    Remember each sentence's highlight mode and hidden categories.

    State lives for the session only and is never persisted.

    Args:
        parent: Optional parent QObject.

    """

    #: Emitted after :meth:`clear_all` empties the state.
    cleared = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Initialise empty session state.

        Args:
            parent: Optional parent QObject.

        """
        super().__init__(parent)
        #: Active mode per sentence id.
        self._modes: dict[int, HighlightMode] = {}
        #: Hidden category keys per ``(sentence id, mode)``.
        self._hidden: dict[tuple[int, HighlightMode], frozenset[str]] = {}

    def mode(self, sentence_id: int) -> HighlightMode:
        """
        Return the mode for a sentence.

        Args:
            sentence_id: The sentence id.

        Returns:
            The stored mode, or ``HighlightMode.NONE``.

        """
        return self._modes.get(sentence_id, HighlightMode.NONE)

    def set_mode(self, sentence_id: int, mode: HighlightMode) -> None:
        """
        Store the mode for a sentence.

        Args:
            sentence_id: The sentence id.
            mode: The mode to remember.

        """
        self._modes[sentence_id] = mode

    def hidden(self, sentence_id: int, mode: HighlightMode) -> frozenset[str]:
        """
        Return the hidden categories for a sentence and mode.

        Args:
            sentence_id: The sentence id.
            mode: The highlight mode.

        Returns:
            The hidden category keys, empty by default.

        """
        return self._hidden.get((sentence_id, mode), frozenset())

    def set_hidden(
        self, sentence_id: int, mode: HighlightMode, hidden: Iterable[str]
    ) -> None:
        """
        Store the hidden categories for a sentence and mode.

        Args:
            sentence_id: The sentence id.
            mode: The highlight mode.
            hidden: Category keys to hide.

        """
        self._hidden[(sentence_id, mode)] = frozenset(hidden)

    def clear_all(self) -> None:
        """
        Forget all state.

        Side Effects:
            Emits :attr:`cleared`.
        """
        self._modes.clear()
        self._hidden.clear()
        self.cleared.emit()
