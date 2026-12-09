"""Tests for the main window's ``SearchField`` and Shift+Enter (ADR 0029 D3)."""

from unittest.mock import patch

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.ui.main_window import MainWindow
from oeapp.ui.search_field import SearchField
from oeapp.ui.search_scope import SearchScope
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

SHIFT = Qt.KeyboardModifier.ShiftModifier
KEYPAD = Qt.KeyboardModifier.KeypadModifier


@pytest.fixture
def window(qtbot, db_session):
    """Create a shown MainWindow bound to the test session."""
    win = MainWindow()
    win.app_context.session = db_session
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    win.activateWindow()
    return win


@pytest.fixture
def kings_project(db_session, window):
    """Six sentences hold ``king`` in their Modern English text."""
    session = window.app_context.session
    project = Project(name="Kings Project")
    session.add(project)
    session.flush()
    chapter = Chapter(project_id=project.id, number=1)
    session.add(chapter)
    session.flush()
    section = Section(chapter_id=chapter.id, number=1)
    session.add(section)
    session.flush()
    paragraph = Paragraph(section_id=section.id, order=1)
    session.add(paragraph)
    session.flush()
    for order in range(1, 7):
        sentence = Sentence.create(
            project_id=project.id,
            paragraph_id=paragraph.id,
            display_order=order,
            text_oe=f"Se cyning {order}.",
            session=session,
        )
        sentence.text_modern = f"The king {order}."
        session.add(sentence)
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


def _key(widget, key, modifiers=Qt.KeyboardModifier.NoModifier):
    """Click ``key`` on ``widget``, then release any latched modifiers."""
    try:
        QTest.keyClick(widget, key, modifiers)
    finally:
        QTest.keyRelease(widget, Qt.Key.Key_Shift)
        QApplication.processEvents()


def _search_mode_e(window, pattern):
    """Search Modern English text for ``pattern`` from the search field."""
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setFocus()
    window.search_input.setText(pattern)
    return window.search_controller


def test_main_window_aliases_the_field_widgets(window):
    field = window.search_field
    assert isinstance(field, SearchField)
    assert window.search_input is field.line_edit
    assert window.search_counter_label is field.counter_label
    assert window.search_clear_button is field.clear_button
    assert not hasattr(window, "search_scope_combo")
    assert field.minimumWidth() >= SearchField.MIN_WIDTH


def test_shift_enter_steps_back_once_and_does_not_focus_current(window, qtbot):
    controller = window.search_controller
    with (
        patch.object(controller, "prev_match") as prev,
        patch.object(controller, "focus_current_match") as focus,
    ):
        _key(window.search_input, Qt.Key.Key_Return, SHIFT)
        _key(window.search_input, Qt.Key.Key_Enter, SHIFT | KEYPAD)
    assert prev.call_count == 2
    assert focus.call_count == 0


def test_plain_enter_focuses_current_match_and_never_steps_back(window):
    controller = window.search_controller
    with (
        patch.object(controller, "prev_match") as prev,
        patch.object(controller, "focus_current_match") as focus,
    ):
        _key(window.search_input, Qt.Key.Key_Return)
        _key(window.search_input, Qt.Key.Key_Enter, KEYPAD)
    assert focus.call_count == 2
    assert prev.call_count == 0


def test_shift_enter_with_no_results_is_a_noop_without_message(window, kings_project):
    _search_mode_e(window, "zzzz")
    window.statusBar().clearMessage()
    _key(window.search_input, Qt.Key.Key_Return, SHIFT)
    assert window.search_counter_label.text() == "0 / 0"
    assert window.statusBar().currentMessage() == ""
    assert window.search_input.text() == "zzzz"


def test_shift_enter_walks_backwards_and_wraps_with_the_wrap_message(
    window, kings_project
):
    _search_mode_e(window, "king")
    assert window.search_counter_label.text() == "1 / 6"
    window.statusBar().clearMessage()
    _key(window.search_input, Qt.Key.Key_Return, SHIFT)
    assert window.search_counter_label.text() == "6 / 6"
    assert window.statusBar().currentMessage() == "Wrapped to last match"
    window.search_input.setFocus()
    _key(window.search_input, Qt.Key.Key_Return, SHIFT)
    assert window.search_counter_label.text() == "5 / 6"


def test_n_shift_n_ctrl_g_and_escape_keep_their_meaning(window, kings_project):
    _search_mode_e(window, "king")
    assert window.search_counter_label.text() == "1 / 6"
    window.sentence_cards[0].oe_text_edit.setFocus()
    QApplication.processEvents()

    def target():
        return QApplication.focusWidget() or window

    _key(target(), Qt.Key.Key_N)
    _key(target(), Qt.Key.Key_N)
    assert window.search_counter_label.text() == "3 / 6"
    _key(target(), Qt.Key.Key_N, SHIFT)
    assert window.search_counter_label.text() == "2 / 6"
    _key(target(), Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
    assert window.search_counter_label.text() == "1 / 6"
    _key(target(), Qt.Key.Key_Escape)
    assert window.search_input.text() == ""
    assert window.search_counter_label.text() == "0 / 0"


def test_escape_in_the_search_field_clears_search_exactly_once(window, qtbot):
    with patch.object(window.search_controller, "clear_search") as clear:
        _key(window.search_input, Qt.Key.Key_Escape)
    assert clear.call_count == 1


def test_escape_with_text_in_the_search_field_clears_search_exactly_once(window):
    window.search_input.setFocus()
    window.search_input.setText("king")
    with patch.object(window.search_controller, "clear_search") as clear:
        _key(window.search_input, Qt.Key.Key_Escape)
    assert clear.call_count == 1


def test_typing_n_and_shift_n_in_the_search_field_inserts_text(window, qtbot):
    window.search_input.setFocus()
    controller = window.search_controller
    with (
        patch.object(controller, "next_match") as next_match,
        patch.object(controller, "prev_match") as prev_match,
    ):
        _key(window.search_input, Qt.Key.Key_N)
        QTest.keyClicks(window.search_input, "N", SHIFT)
        QTest.keyRelease(window.search_input, Qt.Key.Key_Shift)
    assert window.search_input.text() == "nN"
    assert next_match.call_count == 0
    assert prev_match.call_count == 0


def test_scope_chip_menu_lists_four_scopes_and_changes_search(window, qtbot):
    actions = window.search_field.scope_button.menu().actions()
    assert [a.text() for a in actions] == [s.label for s in SearchScope]
    assert actions[0].isChecked()
    with patch.object(window.search_controller, "perform_search") as search:
        window.search_field.scope_button.menu().actions()[1].trigger()
    assert window.search_scope is SearchScope.MODERN_ENGLISH_TEXT
    assert "ModE text" in window.search_field.scope_button.text()
    assert actions[1].isChecked()
    assert not actions[0].isChecked()
    search.assert_called_once_with("", SearchScope.MODERN_ENGLISH_TEXT)


def test_set_search_scope_updates_the_chip_and_signals_only_on_change(window):
    with patch.object(window.search_controller, "perform_search") as search:
        window.set_search_scope(SearchScope.NOTES)
        window.set_search_scope(SearchScope.NOTES)
    assert window.search_scope is SearchScope.NOTES
    assert "Notes" in window.search_field.scope_button.text()
    assert search.call_count == 1


def test_scope_change_ends_typed_run_and_reruns_search(window):
    window.search_input.setText("king")
    with (
        patch.object(window.app_context.typed_run, "end") as end,
        patch.object(window.search_controller, "perform_search") as search,
    ):
        window.search_field.scope_button.menu().actions()[3].trigger()
    end.assert_called_once_with()
    search.assert_called_once_with("king", SearchScope.ALL)


def test_edit_mode_keeps_every_search_control_enabled_and_nests(window):
    field = window.search_field
    controls = (
        window.search_input,
        field.scope_button,
        window.search_counter_label,
        window.search_clear_button,
    )
    window.update_search_ui_state(True)  # noqa: FBT003
    window.update_search_ui_state(True)  # noqa: FBT003
    assert all(w.isEnabled() for w in controls)
    window.update_search_ui_state(False)  # noqa: FBT003
    assert window._edit_mode_count == 1
    window.update_search_ui_state(False)  # noqa: FBT003
    assert window._edit_mode_count == 0
    assert all(w.isEnabled() for w in controls)


def test_clear_button_clears_and_counter_text_follows_controller(
    window, kings_project, qtbot
):
    controller = _search_mode_e(window, "king")
    assert window.search_counter_label.text() == "1 / 6"
    controller.next_match()
    controller.next_match()
    controller.next_match()
    assert window.search_counter_label.text() == "4 / 6"
    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    assert window.search_input.text() == ""
    assert window.search_counter_label.text() == "0 / 0"
    assert controller.search_results == []


def test_focus_ring_property_follows_focus(window, qtbot):
    field = window.search_field
    window.search_input.setFocus()
    qtbot.waitUntil(lambda: field.property("focused") == "true")
    window.search_field.scope_button.setFocus()
    qtbot.waitUntil(lambda: field.property("focused") is None)


def test_search_field_is_capped_below_its_old_stretch_width(qtbot):
    field = SearchField()
    qtbot.addWidget(field)
    assert field.maximumWidth() == SearchField.MAX_WIDTH == 430
    assert field.minimumWidth() == SearchField.MIN_WIDTH
