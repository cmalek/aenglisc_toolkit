"""Tests for the SentenceAction shortcut table."""

from oeapp.ui.menus import FileMenu, MainMenu
from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction
from PySide6.QtGui import QKeySequence

TAKEN = {"Ctrl+N", "Ctrl+O", "Ctrl+S", "Ctrl+Shift+E", "Ctrl+,", "Ctrl+Shift+D",
         "Ctrl+Shift+F", "Ctrl+G", "F1", "Escape", "N", "Shift+N", "A"}


def test_every_action_has_a_table_entry():
    assert set(SENTENCE_SHORTCUTS) == set(SentenceAction)


def test_sentence_shortcuts_avoid_known_collisions():
    keys = [k for k in SENTENCE_SHORTCUTS.values() if k is not None]
    assert len(keys) == len(set(keys))
    assert not set(keys) & TAKEN
    assert all(QKeySequence(k).count() == 1 for k in keys)


def test_pinned_values():
    assert SENTENCE_SHORTCUTS[SentenceAction.EDIT_OE] == "Ctrl+E"
    assert SENTENCE_SHORTCUTS[SentenceAction.SAVE_OE] == "Ctrl+Return"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_NOTE] == "Ctrl+Shift+N"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_AFTER] == "Ctrl+Shift+A"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_BEFORE] == "Ctrl+Alt+A"
    assert SENTENCE_SHORTCUTS[SentenceAction.MERGE_NEXT] == "Ctrl+Shift+M"
    assert SENTENCE_SHORTCUTS[SentenceAction.TOGGLE_TABLE] == "Ctrl+T"
    assert SENTENCE_SHORTCUTS[SentenceAction.MARK_AS] == "Ctrl+Shift+P"
    assert SENTENCE_SHORTCUTS[SentenceAction.CANCEL_EDIT] is None
    assert SENTENCE_SHORTCUTS[SentenceAction.DELETE] is None


def test_export_shortcut_moved(db_session, mock_main_window, qapp):
    file_menu = FileMenu(MainMenu(mock_main_window), mock_main_window)
    export = next(
        a for a in file_menu.export_submenu.actions() if a.text() == "&DOCX..."
    )
    assert export.shortcut() == QKeySequence("Ctrl+Shift+E")
    mock_main_window.close()
