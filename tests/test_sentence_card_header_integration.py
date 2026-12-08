"""SentenceCard drives its SentenceCardHeader from selection state."""

from unittest.mock import MagicMock

from oeapp.ui.sentence_actions import SentenceAction as A
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox


def test_unselected_card_header_is_quiet(make_card):
    card = make_card()
    card.show()
    h = card.header
    assert h.reference_label.isVisibleTo(card)
    assert not h.edit_oe_button.isVisibleTo(card)
    assert not h.more_button.isVisibleTo(card)


def test_selecting_reveals_actions_and_mark_as(make_card, qtbot):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1)
    card.show()
    card.selection.select(card)
    assert card.header.more_button.isVisibleTo(card)
    assert card.header.pill_button.text() == "Mark as ▾"
    card.selection.clear()
    assert not card.header.pill_button.isVisibleTo(card)  # no role, unselected


def test_first_sentence_without_menu_has_no_pill_even_selected(make_card, monkeypatch):
    # The project's first sentence is normally offered a chapter heading.
    monkeypatch.setattr("oeapp.ui.sentence_card_menus.allowed_role", lambda _s: None)
    card = make_card()
    card.show()
    card.selection.select(card)
    assert card.action_enabled(A.MARK_AS) is False
    assert not card.header.pill_button.isVisibleTo(card)


def test_header_click_on_label_selects_via_workspace(loaded_window, qtbot):
    card = loaded_window.sentence_cards[1]
    QTest.mouseClick(card.header.reference_label, Qt.MouseButton.LeftButton)
    assert loaded_window.project_ui.selection.current is card


def test_edit_mode_pins_and_swaps_buttons(loaded_window):
    a, b = loaded_window.sentence_cards[:2]
    sel = loaded_window.project_ui.selection
    a.perform_action(A.EDIT_OE)
    assert a.header.save_oe_button.isVisibleTo(a)
    assert a.header.pill_button.isVisibleTo(a) or not a.action_enabled(A.MARK_AS)
    sel.select(b)
    assert sel.current is a
    assert a.header.save_oe_button.isVisibleTo(a)
    a.perform_action(A.CANCEL_EDIT)
    assert sel.current is b
    assert not a.header.save_oe_button.isVisibleTo(a)


def test_cancel_edit_leaves_add_note_disabled(make_card):
    card = make_card()
    card.selection.select(card)
    card.perform_action(A.EDIT_OE)
    card.perform_action(A.CANCEL_EDIT)
    assert not card.header.add_note_button.isEnabled()


def test_selecting_does_not_shift_card_content(make_card):
    card = make_card()
    card.resize(700, 500)
    card.show()
    y0 = card.translation_edit.y()
    card.selection.select(card)
    assert card.translation_edit.y() == y0
    card.selection.clear()
    assert card.translation_edit.y() == y0


def test_selection_change_does_not_walk_the_hierarchy(make_card):
    card = make_card()
    card.controller.get_hierarchy_position = MagicMock()
    card.selection.select(card)
    card.selection.clear()
    card.controller.get_hierarchy_position.assert_not_called()


def test_delete_from_menu_still_confirms(make_card, monkeypatch):
    card = make_card()
    pushed = MagicMock(return_value=True)
    monkeypatch.setattr(card, "push", pushed)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    card.perform_action(A.DELETE)
    pushed.assert_not_called()


def test_table_open_mark_follows_toggle(make_card):
    card = make_card()
    card.show()
    card.perform_action(A.TOGGLE_TABLE)
    assert card.header.table_open_mark.isVisibleTo(card)
    assert card.header.more_button.menu().actions()  # menu intact
    card.perform_action(A.TOGGLE_TABLE)
    assert not card.header.table_open_mark.isVisibleTo(card)


def test_more_menu_toggle_checkmark_follows_table(make_card):
    card = make_card()
    card.perform_action(A.TOGGLE_TABLE)
    toggle = card._more_builder.actions[A.TOGGLE_TABLE]
    assert toggle.isChecked()
    card.perform_action(A.TOGGLE_TABLE)
    assert not toggle.isChecked()


def test_reloading_many_cards_does_not_crash(qapp, db_session, mock_services):
    """Regression: a QWidgetAction per card segfaulted PySide 6.12 on reload."""
    from oeapp.db import get_runtime_session
    from oeapp.models.project import Project
    from oeapp.state import AppContext
    from oeapp.ui.main_window import MainWindow
    from PySide6.QtCore import QEvent

    session = get_runtime_session()
    project = Project.create(
        text=" ".join(f"Se cyning cōm {i}." for i in range(100)),
        name=f"Reload {id(db_session)}",
        session=session,
    )
    session.commit()
    window = MainWindow(app_context=AppContext(session=db_session))
    window.app_context.current_project_id = project.id
    window.load_project(project)
    window.show()
    try:
        for _ in range(4):
            window.project_ui.load_section(window.navigator.current_section_id)
            QTest.qWait(30)  # let the editors' deferred first render run
            qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            qapp.processEvents()
        assert len(window.sentence_cards) >= 100
    finally:
        window.close()
        window.deleteLater()
        qapp.processEvents()
