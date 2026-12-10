"""
The sentence actions of the Edit menu: card actions on the current selection.

ADR 0027 D6 gave these actions a top-level Sentence menu; ADR 0029's
2026-12-09 amendment moved them to the end of the Edit menu.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Final

from PySide6.QtGui import QAction, QKeySequence

from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction

if TYPE_CHECKING:
    from PySide6.QtWidgets import QMenu

    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.menus import MainMenu
    from oeapp.ui.sentence_card import SentenceCard

#: Menu entries in display order; ``None`` is a separator.
_LAYOUT: Final[tuple[tuple[SentenceAction, str] | None, ...]] = (
    (SentenceAction.EDIT_OE, "Edit Old English"),
    (SentenceAction.SAVE_OE, "Save OE"),
    (SentenceAction.CANCEL_EDIT, "Cancel Edit"),
    None,
    (SentenceAction.ADD_NOTE, "Add Note"),
    None,
    (SentenceAction.ADD_AFTER, "Add Sentence After"),
    (SentenceAction.ADD_BEFORE, "Add Sentence Before"),
    (SentenceAction.MERGE_NEXT, "Merge with Next"),
    (SentenceAction.TOGGLE_TABLE, "Toggle Token Table"),
    (SentenceAction.MARK_AS, "Mark as…"),
    None,
    (SentenceAction.DELETE, "Delete Sentence"),
)


class SentenceMenu:
    """
    The sentence actions of the Edit menu, acting on the current sentence
    selection.

    The actions are appended to the Edit menu built by
    :class:`~oeapp.ui.edit_menu.EditMenu`, so that menu must exist first.

    Enabled states mirror :meth:`SentenceCard.action_enabled` and every
    action runs through :meth:`SentenceCard.perform_action`, so the menu,
    the header and the keyboard share one set of handlers. Cancel Edit has
    no shortcut of its own (Escape is owned by the global handler).

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: MainWindow) -> None:
        """
        Initialize the instance and add the actions to the Edit menu.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: Main menu.
        self.main_menu = main_menu
        #: The Edit menu widget the sentence actions are added to.
        self.menu: QMenu = main_menu.edit_menu.edit_menu
        #: Menu action per sentence action.
        self.actions: dict[SentenceAction, QAction] = {}
        #: Card whose ``actions_changed`` we are listening to.
        self._watched: SentenceCard | None = None
        self.populate()
        selection = main_window.project_ui.selection
        selection.changed.connect(self._on_selection_changed)
        self._on_selection_changed()

    def populate(self) -> None:
        """
        Add the sentence actions to the end of the Edit menu.

        Side Effects:
            Adds actions and separators to :attr:`menu`.

        """
        for entry in _LAYOUT:
            if entry is None:
                self.menu.addSeparator()
                continue
            action, text = entry
            qa = QAction(text, self.menu)
            qa.setMenuRole(QAction.MenuRole.NoRole)
            key = SENTENCE_SHORTCUTS[action]
            if key:
                qa.setShortcut(QKeySequence(key))
            if action is SentenceAction.TOGGLE_TABLE:
                qa.setCheckable(True)
            qa.triggered.connect(lambda _checked=False, a=action: self._perform(a))
            self.menu.addAction(qa)
            self.actions[action] = qa

    def sync(self) -> None:
        """
        Refresh each action's enabled and checked state from the card.

        Side Effects:
            Updates the menu actions.

        """
        current = self.main_window.project_ui.selection.current
        for action, qa in self.actions.items():
            qa.setEnabled(current is not None and current.action_enabled(action))
        table = self.actions[SentenceAction.TOGGLE_TABLE]
        table.setChecked(current is not None and not current.token_table.isHidden())

    def _perform(self, action: SentenceAction) -> None:
        """
        Run an action on the current card.

        Args:
            action: The action to perform.

        """
        current = self.main_window.project_ui.selection.current
        if current is not None:
            current.perform_action(action)

    def _on_selection_changed(self) -> None:
        """
        Follow the current card's ``actions_changed`` and resync.

        Side Effects:
            Disconnects from the previous card and connects to the new one.

        """
        current = self.main_window.project_ui.selection.current
        if current is not self._watched:
            if self._watched is not None:
                # The previous card may already be deleted.
                with contextlib.suppress(RuntimeError, TypeError):
                    self._watched.actions_changed.disconnect(self.sync)
            self._watched = current
            if current is not None:
                current.actions_changed.connect(self.sync)
        self.sync()
