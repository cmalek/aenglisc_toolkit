"""Show the result of an application undo or redo in the main window."""

import weakref
from typing import TYPE_CHECKING, Final

import shiboken6
from PySide6.QtCore import Qt, QTimer

from oeapp.commands import (
    ClearHeadingCommand,
    EditSentenceCommand,
    SetHeadingCommand,
    UndoCommand,
)
from oeapp.db import get_runtime_session
from oeapp.models.sentence import Sentence
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtGui import QUndoCommand
    from PySide6.QtWidgets import QTextEdit

    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.sentence_card import SentenceCard

#: How long a translation editor stays highlighted after an undo, in ms.
BLINK_MS: Final[int] = 550

#: Latest blink number per editor, so an older timer cannot clear a newer blink.
_blink_serial: "weakref.WeakKeyDictionary[QTextEdit, int]" = weakref.WeakKeyDictionary()


def blink_translation(editor: "QTextEdit") -> None:
    """
    Flash a Modern English editor's background, then restore it.

    A blink already in progress is restarted, so the highlight lasts
    :data:`BLINK_MS` after the latest call.

    Args:
        editor: Editor to flash.

    Side Effects:
        Sets the editor's ``blink`` style property and clears it after
        :data:`BLINK_MS`. The text is not touched, so no command is pushed.

    """
    _blink_serial[editor] = serial = _blink_serial.get(editor, 0) + 1
    set_style_property(editor, "blink", "true")
    ref = weakref.ref(editor)

    def clear() -> None:
        target = ref()
        if (
            target is not None
            and shiboken6.isValid(target)
            and _blink_serial.get(target) == serial
        ):
            set_style_property(target, "blink", None)

    QTimer.singleShot(BLINK_MS, clear)


def _heading_sentence_id(command: object) -> int | None:
    """
    Get the sentence a heading mark or clear should keep on screen.

    Args:
        command: The command inside an undo-stack entry.

    Returns:
        That sentence's id, or ``None`` for every other command.

    """
    if not isinstance(command, (SetHeadingCommand, ClearHeadingCommand)):
        return None
    return next(iter(command.locators().sentence_ids), None)


def _scroll_when_laid_out(main_window: "MainWindow", sentence_id: int | None) -> None:
    """
    Scroll a sentence's card into view once the reloaded cards are shown.

    Args:
        main_window: Window whose project workspace holds the cards.
        sentence_id: Sentence to reveal. Nothing is scrolled when this is
            ``None`` or the card is not loaded.

    Side Effects:
        Schedules :meth:`~oeapp.ui.main_window.MainWindow.ensure_visible` on
        the next event-loop turn.

    """
    if sentence_id is None:
        return
    card = main_window.project_ui.find_sentence_card(sentence_id)
    if card is None:
        return
    QTimer.singleShot(0, lambda: main_window.ensure_visible(card))


class UndoPresenter:
    """
    Bring the main window up to date around an undo or redo step.

    A translation edit is shown on its own sentence card. When that card is
    not loaded, its section is loaded and the card scrolled into view before
    the stack moves, and the editor blinks after the text is written. Every
    other step reloads the project when the command needs a full reload, and
    refreshes it otherwise.

    Args:
        main_window: Main window whose sentence cards show the result.

    """

    def __init__(self, main_window: "MainWindow") -> None:
        """
        Initialize the presenter.

        Args:
            main_window: Main window whose sentence cards show the result.

        """
        #: Main window whose sentence cards show the result.
        self.main_window = main_window

    def run_step(
        self, command: "QUndoCommand | None", step: "Callable[[], bool]"
    ) -> None:
        """
        Move the stack with ``step`` and show the result of ``command``.

        Args:
            command: The stack entry that ``step`` will undo or redo.
            step: Moves the stack; returns ``False`` when the step failed.

        Side Effects:
            Calls ``step``, may load another section, and updates the main
            window as described in :meth:`undo_translation` and
            :meth:`show_step`.

        """
        sentence_id = self._translation_sentence_id(command)
        if sentence_id is not None:
            self.undo_translation(sentence_id, step)
        elif step():
            self.show_step(command)

    def undo_translation(self, sentence_id: int, step: "Callable[[], bool]") -> None:
        """
        Undo or redo a translation edit on the sentence it changed.

        Args:
            sentence_id: Sentence whose translation the step changes.
            step: Moves the stack; returns ``False`` when the step failed.

        Side Effects:
            When the sentence's card is not loaded, loads its section and
            scrolls the card into view before calling ``step``. After a
            successful step, writes the translation into the card. When the
            section was just loaded, blinks the translation and focuses the
            card's Old English editor.

        """
        session = get_runtime_session()
        if self._card_for(sentence_id) is not None:
            if step():
                self.apply_translation(sentence_id, blink=False)
            return
        sentence = Sentence.get(sentence_id, session=session)
        card = None
        if sentence is not None:
            card = self.main_window.project_ui.show_section_of(sentence)
        if card is None:
            if step():
                self.main_window.refresh_project()
            return
        self.main_window.ensure_visible(card)
        # The new cards are not laid out yet; scroll again once they are.
        QTimer.singleShot(0, card, lambda: self.main_window.ensure_visible(card))
        if step():
            self.apply_translation(sentence_id, blink=True)
            # Loading the section destroyed the editor that had focus.
            card.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def show_step(self, command: "QUndoCommand | None") -> None:
        """
        Show the result of a stack entry that is not a translation edit.

        Args:
            command: The stack entry that was just undone or redone.

        Side Effects:
            Calls ``reload_project`` or ``refresh_project`` on the main window.
            A heading mark or clear reopens that sentence's section and scrolls
            its card into view.

        """
        inner = command.command if isinstance(command, UndoCommand) else None
        sentence_id = _heading_sentence_id(inner)
        if inner is not None and inner.needs_full_reload:
            self.main_window.reload_project(sentence_id=sentence_id)
            _scroll_when_laid_out(self.main_window, sentence_id)
        else:
            self.main_window.refresh_project()

    def apply_translation(self, sentence_id: int, *, blink: bool) -> None:
        """
        Write the stored translation into that sentence's card editor.

        Args:
            sentence_id: Sentence whose card shows the translation.

        Keyword Args:
            blink: Whether to flash the editor after writing.

        Side Effects:
            Replaces the card's Modern English text without pushing an edit,
            and flashes the editor when ``blink`` is set.

        """
        session = get_runtime_session()
        card = self._card_for(sentence_id)
        sentence = Sentence.get(sentence_id, session=session)
        if card is None or sentence is None:
            return
        card.set_translation_text(sentence.text_modern or "")
        if blink:
            blink_translation(card.translation_edit)

    def _translation_sentence_id(self, command: "QUndoCommand | None") -> int | None:
        """
        Get the sentence a translation edit changes.

        Args:
            command: Stack entry to inspect.

        Returns:
            The sentence id, or ``None`` when ``command`` is not a translation
            edit.

        """
        inner = command.command if isinstance(command, UndoCommand) else None
        if isinstance(inner, EditSentenceCommand) and inner.field == "text_modern":
            return inner.sentence_id
        return None

    def _card_for(self, sentence_id: int) -> "SentenceCard | None":
        """
        Find the loaded card for a sentence.

        Args:
            sentence_id: Sentence to look up.

        Returns:
            The loaded sentence card, or ``None`` when it is not loaded.

        """
        return next(
            (
                card
                for card in self.main_window.sentence_cards
                if card.sentence.id == sentence_id
            ),
            None,
        )
