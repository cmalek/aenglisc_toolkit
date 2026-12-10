"""Tests for the Edit menu's sentence actions, Esc routing and the shortcut audit."""

from types import SimpleNamespace

import pytest
from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS
from oeapp.ui.sentence_actions import SentenceAction as A
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtTest import QTest


def _menu(w):
    return w.main_menu.sentence_menu


def test_actions_live_in_the_edit_menu(loaded_window):
    titles = [a.text().replace("&", "") for a in loaded_window.menuBar().actions()]
    assert "Sentence" not in titles
    edit = loaded_window.main_menu.edit_menu.edit_menu
    assert _menu(loaded_window).menu is edit
    assert edit.objectName() == "edit_menu"
    for qa in _menu(loaded_window).actions.values():
        assert qa in edit.actions()


def test_item_order_and_texts(loaded_window):
    actions = _menu(loaded_window).menu.actions()
    start = actions.index(_menu(loaded_window).actions[A.EDIT_OE])
    assert actions[start - 1].isSeparator()
    texts = ["|" if a.isSeparator() else a.text() for a in actions[start:]]
    assert texts == [
        "Edit Old English", "Save OE", "Cancel Edit", "|", "Add Note", "|",
        "Add Sentence After", "Add Sentence Before", "Merge with Next",
        "Toggle Token Table", "Mark as…", "|", "Delete Sentence",
    ]  # fmt: skip
    for qa in _menu(loaded_window).actions.values():
        assert qa.menuRole() == QAction.MenuRole.NoRole


def test_no_selection_disables_everything(loaded_window):
    loaded_window.project_ui.selection.reset()
    assert all(not a.isEnabled() for a in _menu(loaded_window).actions.values())


def test_enabled_states_mirror_the_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui.selection.select(card)
    for action, qa in _menu(loaded_window).actions.items():
        assert qa.isEnabled() == card.action_enabled(action), action
    card.perform_action(A.EDIT_OE)
    assert _menu(loaded_window).actions[A.SAVE_OE].isEnabled()
    assert not _menu(loaded_window).actions[A.EDIT_OE].isEnabled()


def test_shortcuts_come_from_the_table(loaded_window):
    for action, key in SENTENCE_SHORTCUTS.items():
        qa = _menu(loaded_window).actions[action]
        assert qa.shortcut().toString(QKeySequence.SequenceFormat.PortableText) == (
            key or ""
        )


def test_trigger_acts_on_selection(loaded_window, monkeypatch):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui.selection.select(card)
    seen = []
    monkeypatch.setattr(card, "perform_action", seen.append)
    _menu(loaded_window).actions[A.ADD_AFTER].trigger()
    assert seen == [A.ADD_AFTER]


def test_token_table_action_is_checkable_and_tracks(loaded_window):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    qa = _menu(loaded_window).actions[A.TOGGLE_TABLE]
    assert qa.isCheckable()
    before = qa.isChecked()
    card.perform_action(A.TOGGLE_TABLE)
    assert qa.isChecked() != before


def test_escape_cancels_edit_before_clearing(loaded_window):
    card = loaded_window.sentence_cards[0]
    sel = loaded_window.project_ui.selection
    card.perform_action(A.EDIT_OE)
    loaded_window.on_escape_pressed()
    assert not card.oe_text_edit.in_edit_mode
    assert sel.current is card
    loaded_window.on_escape_pressed()
    assert sel.current is None


def test_save_oe_menu_action_saves(loaded_window):
    card = loaded_window.sentence_cards[0]
    card.perform_action(A.EDIT_OE)
    _menu(loaded_window).actions[A.SAVE_OE].trigger()
    assert not card.oe_text_edit.in_edit_mode


def test_cmd_return_saves_while_editing(loaded_window):
    card = loaded_window.sentence_cards[0]
    card.perform_action(A.EDIT_OE)
    QTest.keyClick(
        card.oe_text_edit,
        Qt.Key.Key_Return,
        Qt.KeyboardModifier.ControlModifier,
    )
    assert not card.oe_text_edit.in_edit_mode


def test_mark_as_noop_when_pill_hidden(loaded_window, monkeypatch):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui.selection.reset()
    assert card.header.pill_button.isHidden()
    opened = []
    monkeypatch.setattr(card.header.pill_button, "showMenu", lambda: opened.append(1))
    card.perform_action(A.MARK_AS)
    assert opened == []


def test_mark_as_menu_opens_selected_pill(loaded_window, monkeypatch):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    qa = _menu(loaded_window).actions[A.MARK_AS]
    assert qa.isEnabled() == card.action_enabled(A.MARK_AS)
    opened = []
    monkeypatch.setattr(card.header.pill_button, "showMenu", lambda: opened.append(1))
    if qa.isEnabled():
        qa.trigger()
        assert opened == [1]


def test_window_shortcuts_are_unambiguous(loaded_window):
    seen: dict[str, str] = {}
    scoped: list[QShortcut] = []
    for qa in loaded_window.findChildren(QAction):
        for ks in qa.shortcuts():
            if not ks.isEmpty():
                _unique(seen, ks.toString(), qa.text())
    for sc in loaded_window.findChildren(QShortcut):
        if sc.context() == Qt.ShortcutContext.WidgetShortcut:
            scoped.append(sc)  # checked below, per widget
            continue
        _unique(seen, sc.key().toString(), f"QShortcut:{id(sc)}")
    _check_widget_shortcuts(seen, scoped)


def _check_widget_shortcuts(window_keys: dict[str, str], scoped) -> None:
    """
    Check widget-scoped shortcuts against each other and the window keys.

    A widget-scoped shortcut only fires on its own widget, so two token
    tables may both bind "A". But one widget must not bind a key twice, and
    a widget's key must not also be a window key, or Qt finds it ambiguous
    whenever that widget has focus.
    """
    per_widget: dict[int, dict[str, str]] = {}
    for sc in scoped:
        key, who = sc.key().toString(), f"QShortcut:{id(sc)}"
        assert key not in window_keys, (key, who, window_keys.get(key))
        _unique(per_widget.setdefault(id(sc.parent()), {}), key, who)


def test_widget_shortcuts_are_covered(loaded_window):
    loaded_window.sentence_cards[0].perform_action(A.TOGGLE_TABLE)
    scoped = [
        sc
        for sc in loaded_window.findChildren(QShortcut)
        if sc.context() == Qt.ShortcutContext.WidgetShortcut
    ]
    assert "A" in {sc.key().toString() for sc in scoped}
    test_window_shortcuts_are_unambiguous(loaded_window)
    # A window key equal to a token table's "A" must now be caught.
    clash = QAction("Clash", loaded_window)
    clash.setShortcut(QKeySequence("A"))
    loaded_window.addAction(clash)
    try:
        with pytest.raises(AssertionError):
            test_window_shortcuts_are_unambiguous(loaded_window)
    finally:
        loaded_window.removeAction(clash)
        clash.deleteLater()


def test_widget_shortcut_check_rejects_collisions():
    table, other = object(), object()

    def shortcut(key: str, widget: object) -> SimpleNamespace:
        return SimpleNamespace(key=lambda: QKeySequence(key), parent=lambda: widget)

    ok = [shortcut("A", table), shortcut("A", other)]
    _check_widget_shortcuts({"Ctrl+E": "Edit"}, ok)
    with pytest.raises(AssertionError):
        _check_widget_shortcuts({"A": "a window action"}, ok)
    with pytest.raises(AssertionError):
        _check_widget_shortcuts({}, [shortcut("A", table), shortcut("A", table)])


def _unique(seen, key, who):
    assert seen.setdefault(key, who) == who, (key, who, seen[key])


def test_unique_helper_rejects_a_colliding_key():
    seen: dict[str, str] = {}
    _unique(seen, "Ctrl+K", f"QShortcut:{1}")
    with pytest.raises(AssertionError):
        _unique(seen, "Ctrl+K", f"QShortcut:{2}")


def test_mark_as_scrolls_card_into_view_before_opening(loaded_window, monkeypatch):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    if not card.action_enabled(A.MARK_AS):
        pytest.skip("card has no Mark as menu")
    order = []
    monkeypatch.setattr(
        loaded_window, "ensure_visible", lambda w: order.append(("visible", w))
    )
    monkeypatch.setattr(
        card.header.pill_button, "showMenu", lambda: order.append(("menu", None))
    )
    card.perform_action(A.MARK_AS)
    assert order == [("visible", card), ("menu", None)]
