"""What the reader has selected in the Full Translation window (ADR 0030 D4)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal

if TYPE_CHECKING:
    from oeapp.models.token import Token


class ReadingSelection(QObject):
    """
    The one selected token, Modern English sentence or note.

    A token selection carries its sentence; a Modern English click selects a
    sentence explicitly and no token. :attr:`changed` fires only when the
    state actually changes.

    Args:
        parent: Parent object.

    """

    #: Emitted when the selection changes.
    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Start with nothing selected.

        Args:
            parent: Parent object.

        """
        super().__init__(parent)
        #: The selected token's id.
        self.token_id: int | None = None
        #: The sentence selected by a Modern English click.
        self.sentence_id: int | None = None
        #: The selected note's number.
        self.note_number: int | None = None
        #: The selected token's sentence.
        self._token_sentence_id: int | None = None

    @property
    def context_sentence_id(self) -> int | None:
        """
        The sentence the selection belongs to.

        Returns:
            The selected token's sentence, else the explicit one.

        """
        if self.token_id is not None:
            return self._token_sentence_id
        return self.sentence_id

    def select_token(self, token: Token) -> None:
        """
        Select a token, dropping an explicit sentence.

        Args:
            token: The token.

        Side Effects:
            Emits :attr:`changed` when the state differs.

        """
        state = (token.id, None, token.sentence_id)
        self._apply(*state)

    def toggle_sentence(self, sentence_id: int) -> None:
        """
        Select a sentence, or unselect it when it is already selected.

        Args:
            sentence_id: The sentence id.

        Side Effects:
            Drops a selected token; emits :attr:`changed`.

        """
        new = None if self.sentence_id == sentence_id else sentence_id
        self._apply(None, new, None)

    def select_note(self, number: int | None) -> None:
        """
        Select a note, or none.

        Args:
            number: The note number, or ``None``.

        Side Effects:
            Emits :attr:`changed` when the state differs.

        """
        if number == self.note_number:
            return
        self.note_number = number
        self.changed.emit()

    def clear(self) -> None:
        """
        Drop every selection.

        Side Effects:
            Emits :attr:`changed` when something was selected.

        """
        was = (self.token_id, self.sentence_id, self.note_number)
        self.token_id = self.sentence_id = self.note_number = None
        self._token_sentence_id = None
        if any(item is not None for item in was):
            self.changed.emit()

    def _apply(
        self, token_id: int | None, sentence_id: int | None, token_sentence: int | None
    ) -> None:
        """
        Set the token and sentence state, emitting when it changed.

        Args:
            token_id: New token id.
            sentence_id: New explicit sentence id.
            token_sentence: The token's sentence id.

        """
        before = (self.token_id, self.sentence_id, self._token_sentence_id)
        self.token_id, self.sentence_id = token_id, sentence_id
        self._token_sentence_id = token_sentence
        if before != (token_id, sentence_id, token_sentence):
            self.changed.emit()
