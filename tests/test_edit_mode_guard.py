"""Tests for the OE edit-mode guard (ADR 0029 amendment, 2026-12-08)."""

# ruff: noqa: ARG001  (fixtures used for their side effects)

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from oeapp.ui.dialogs import EditModeNoticeDialog
from oeapp.ui.edit_outline_flash import EditOutlineFlash
from oeapp.ui.sentence_card_controller import SentenceCardController
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu


def _chapter(cid: int, section_ids: list[int]) -> Any:
    return SimpleNamespace(
        id=cid,
        display_title=f"Chapter {cid}",
        sections=[
            SimpleNamespace(id=s, display_title=f"Section {s}") for s in section_ids
        ],
    )


@pytest.fixture(autouse=True)
def notice():
    """Never let the notice block a test on a real modal loop."""
    with patch.object(EditModeNoticeDialog, "exec", return_value=0) as shown:
        yield shown


@pytest.fixture
def window(loaded_window):
    """A loaded window whose navigator sits in the middle of two chapters."""
    nav = loaded_window.navigator
    nav.set_project(
        [_chapter(1, [11, 12]), _chapter(2, [21, 22, 23]), _chapter(3, [31])]
    )
    nav.show(2, 22)
    return loaded_window


@pytest.fixture
def card(window):
    return window.sentence_cards[0]


@pytest.fixture
def editing(window, card):
    """Put the first card in OE edit mode the way the card signals do."""
    card.oe_text_edit.in_edit_mode = True
    window.update_search_ui_state(True)  # noqa: FBT003
    yield card
    card.oe_text_edit.in_edit_mode = False
    window.update_search_ui_state(False)  # noqa: FBT003


@pytest.fixture
def moves(window) -> list[str]:
    seen: list[str] = []
    nav = window.navigator
    nav.section_changed.connect(lambda _i: seen.append("section"))
    nav.chapter_changed.connect(lambda _i: seen.append("chapter"))
    nav.location_changed.connect(lambda: seen.append("location"))
    return seen


def _location(window) -> tuple[int | None, int | None]:
    nav = window.navigator
    return nav.current_chapter_id, nav.current_section_id


def _status(window) -> str:
    return window.statusBar().currentMessage()


def test_guard_does_not_block_when_nothing_is_edited(window):
    assert window.edit_guard.blocked("anything") is False
    assert _status(window) != window.EDITING_TEXT


def test_blocked_flashes_the_editing_card_and_shows_the_status_message(window, editing):
    assert window.edit_guard.blocked("test") is True
    overlay = editing.findChild(EditOutlineFlash)
    assert overlay is not None
    assert overlay.is_flashing
    assert _status(window) == window.EDITING_TEXT


def test_flash_draws_no_stylesheet(window, editing):
    before = editing.styleSheet()
    editing.flash_edit_outline()
    assert editing.styleSheet() == before
    assert editing.findChild(EditOutlineFlash).styleSheet() == ""


def test_breadcrumb_arrows_are_enabled_but_blocked(window, editing, moves):
    bar = window.breadcrumb
    assert bar.previous_button.isEnabled()
    assert bar.next_button.isEnabled()
    bar.next_button.click()
    bar.previous_button.click()
    assert _location(window) == (2, 22)
    assert moves == []
    assert window.edit_guard.attempts == 2


def test_breadcrumb_menu_choices_are_blocked(window, editing, moves):
    bar = window.breadcrumb
    bar.section_button.menu().aboutToShow.emit()
    bar.section_button.menu().actions()[2].trigger()
    bar.chapter_button.menu().aboutToShow.emit()
    bar.chapter_button.menu().actions()[2].trigger()
    assert _location(window) == (2, 22)
    assert moves == []


def test_breadcrumb_still_navigates_when_not_editing(window, moves):
    window.breadcrumb.next_button.click()
    assert _location(window) == (2, 23)
    assert "section" in moves


def test_every_go_action_is_enabled_but_blocked(window, editing, moves):
    go = window.main_menu.go_menu
    actions = (
        go.previous_section_action,
        go.next_section_action,
        go.previous_chapter_action,
        go.next_chapter_action,
    )
    for action in actions:
        assert action.isEnabled()
        action.trigger()
    assert _location(window) == (2, 22)
    assert moves == []
    assert _status(window) == window.EDITING_TEXT


def test_go_shortcuts_are_all_guarded(window, editing, moves):
    go = window.main_menu.go_menu
    shortcuts = [
        s
        for a in (go.previous_section_action, go.next_chapter_action)
        for s in a.shortcuts()
    ]
    assert len(shortcuts) == 3  # Ctrl+[, Ctrl+Shift+], Ctrl+}
    window.activateWindow()
    window.setFocus()
    modifiers = Qt.KeyboardModifier.ControlModifier
    try:
        QTest.keyPress(window, Qt.Key.Key_BracketRight, modifiers)
    finally:
        QTest.keyRelease(window, Qt.Key.Key_BracketRight, modifiers)
    assert _location(window) == (2, 22)
    assert moves == []


def test_go_menu_still_navigates_when_not_editing(window, moves):
    window.main_menu.go_menu.next_section_action.trigger()
    assert _location(window) == (2, 23)


def test_dock_edit_annotation_opens_no_modal_and_changes_nothing(window, editing):
    token = editing.sentence.tokens[0]
    before = token.annotation.modern_english_meaning if token.annotation else None
    with (
        patch.object(SentenceCardController, "open_token_modal") as opened,
        patch.object(SentenceCardController, "open_idiom_modal") as idiom,
    ):
        window._on_edit_annotation_requested(token)
    opened.assert_not_called()
    idiom.assert_not_called()
    after = token.annotation.modern_english_meaning if token.annotation else None
    assert after == before
    assert _status(window) == window.EDITING_TEXT


def test_dock_more_menu_actions_are_guarded(window, editing):
    token = SimpleNamespace(
        annotation=SimpleNamespace(
            is_safe_to_auto_fill=lambda: False,
            root_normalized="cyning",
            modern_english_meaning="king",
        )
    )
    menu = QMenu()
    service = window.token_actions._actions
    with (
        patch.object(service, "remember_token_annotation") as remember,
        patch.object(service, "propagate_token_annotation") as propagate,
        patch.object(service, "force_propagate_token_meaning") as force,
    ):
        window.token_actions.populate(menu, token)
        enabled = [a for a in menu.actions() if a.isEnabled()]
        assert len(enabled) >= 3
        for action in enabled:
            action.trigger()
        remember.assert_not_called()
        propagate.assert_not_called()
        force.assert_not_called()
        editing.oe_text_edit.in_edit_mode = False
        enabled[2].trigger()  # no longer editing: the action runs
        propagate.assert_called_once()
        editing.oe_text_edit.in_edit_mode = True
    menu.deleteLater()


def test_token_actions_run_when_not_editing(window):
    ran: list[int] = []
    window.token_actions._run(lambda: ran.append(1))
    assert ran == [1]


def test_find_shortcut_is_blocked_and_search_stays_enabled(window, editing):
    assert window.search_field.isEnabled()
    window.focus_search_input()
    assert not window.search_input.hasFocus()
    assert _status(window) == window.EDITING_TEXT
    assert window.edit_guard.attempts == 1


def test_find_action_still_focuses_search_when_not_editing(window):
    window.focus_search_input()
    assert window.search_input.hasFocus()


def test_focusing_the_search_field_is_refused_and_returns_to_the_card(
    window, editing, qtbot
):
    window.search_input.setFocus(Qt.FocusReason.MouseFocusReason)
    assert window.edit_guard.attempts == 1
    qtbot.waitUntil(lambda: editing.oe_text_edit.hasFocus(), timeout=2000)  # noqa: PLW0108
    assert editing.findChild(EditOutlineFlash).is_flashing


def test_double_click_in_the_editor_is_plain_editing_with_no_feedback(window, editing):
    window.statusBar().clearMessage()
    with patch.object(SentenceCardController, "open_token_modal") as opened:
        editing.oe_text_edit.annotate_token(QPoint(5, 5))
    opened.assert_not_called()
    assert _status(window) == ""
    assert editing.findChild(EditOutlineFlash) is None
    assert window.edit_guard.attempts == 0


def test_third_consecutive_block_shows_the_notice_once(window, editing, notice, qapp):
    guard = window.edit_guard
    guard.blocked("a")
    guard.blocked("b")
    notice.assert_not_called()
    guard.blocked("c")
    qapp.processEvents()  # the notice opens on the next turn
    notice.assert_called_once()
    assert guard.attempts == 0
    guard.blocked("d")
    qapp.processEvents()
    notice.assert_called_once()
    assert guard.attempts == 1


def test_counter_resets_when_edit_mode_ends(window, card):
    guard = window.edit_guard
    card.oe_text_edit.in_edit_mode = True
    window.update_search_ui_state(True)  # noqa: FBT003
    guard.blocked("a")
    guard.blocked("b")
    card.oe_text_edit.in_edit_mode = False
    window.update_search_ui_state(False)  # noqa: FBT003
    assert guard.attempts == 0


def test_counter_resets_after_a_successful_guarded_action(window, card, notice, qapp):
    guard = window.edit_guard
    card.oe_text_edit.in_edit_mode = True
    guard.blocked("a")
    guard.blocked("b")
    card.oe_text_edit.in_edit_mode = False
    window.breadcrumb.next_button.click()  # allowed: resets
    card.oe_text_edit.in_edit_mode = True
    try:
        guard.blocked("c")
        guard.blocked("d")
        qapp.processEvents()
        notice.assert_not_called()
    finally:
        card.oe_text_edit.in_edit_mode = False


def test_notice_dialog_names_the_real_controls_and_has_one_primary_ok(qapp):
    dialog = EditModeNoticeDialog()
    text = dialog.body.text()
    assert "Old English edit mode" in text
    assert "Save" in text
    assert "Cancel" in text
    assert "Escape" in text
    assert dialog.ok_button.property("variant") == "primary"
    assert dialog.ok_button.text().replace("&", "") == "OK"
    dialog.deleteLater()


def test_loading_a_section_over_an_editing_card_releases_the_edit_count(
    window, editing
):
    assert window._edit_mode_count == 1
    section_id = editing.sentence.paragraph.section_id
    window.project_ui.load_section(section_id)
    assert window._edit_mode_count == 0


def test_typing_in_a_focused_search_box_during_an_edit_is_refused(window, editing):
    window.search_input.setFocus()
    with patch.object(window.search_controller, "perform_search") as run:
        window.search_input.setText("se")
    run.assert_not_called()
    assert window.search_input.text() == ""
    assert _status(window) == window.EDITING_TEXT
    assert editing.findChild(EditOutlineFlash).is_flashing


def test_enter_and_previous_match_in_the_search_box_are_refused(window, editing):
    with (
        patch.object(window.search_controller, "focus_current_match") as current,
        patch.object(window.search_controller, "prev_match") as previous,
    ):
        window.search_input.returnPressed.emit()
        window.search_input.previous_match_requested.emit()
    current.assert_not_called()
    previous.assert_not_called()


def test_changing_the_search_scope_during_an_edit_runs_no_search(window, card):
    window.search_input.setText("se")
    card.oe_text_edit.in_edit_mode = True
    try:
        with patch.object(window.search_controller, "perform_search") as run:
            window._on_search_scope_changed()
        run.assert_not_called()
    finally:
        card.oe_text_edit.in_edit_mode = False


def test_searching_works_again_after_the_edit_ends(window, card):
    with patch.object(window.search_controller, "perform_search") as run:
        window.search_input.setText("se")
    run.assert_called_once()


def test_entering_edit_mode_takes_focus_from_the_search_box(window, card, qapp):
    window.search_input.setFocus()
    assert window.search_input.hasFocus()
    try:
        card._on_edit_oe_clicked()
        qapp.processEvents()
        assert not window.search_input.hasFocus()
        assert card.oe_text_edit.hasFocus()
    finally:
        card.oe_text_edit.in_edit_mode = False
        window.update_search_ui_state(False)  # noqa: FBT003


def test_notice_opened_from_the_focus_handler_waits_for_the_focus_bounce(
    window, editing, notice, qapp
):
    seen: list[bool] = []
    notice.side_effect = lambda *_a: seen.append(editing.oe_text_edit.hasFocus()) or 0
    window.edit_guard.attempts = 2
    window.search_input.setFocus(Qt.FocusReason.MouseFocusReason)
    qapp.processEvents()
    qapp.processEvents()
    assert seen == [True]
    assert window.edit_guard.attempts == 0


def test_repeated_notices_do_not_accumulate_dialogs(window, notice, qapp):
    for _ in range(3):
        window._show_edit_notice()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert window.findChildren(EditModeNoticeDialog) == []


@pytest.fixture
def with_results(window):
    """Pretend a search left two results, so match navigation has somewhere to go."""
    controller = window.search_controller
    controller.search_results = [SimpleNamespace(), SimpleNamespace()]
    controller.current_match_index = 0
    with patch.object(controller, "_announce_wrap") as announce:
        yield announce
    controller.search_results = []


@pytest.mark.parametrize("name", ["next_match", "prev_match", "focus_first_match"])
def test_match_navigation_is_blocked_during_an_edit(
    window, editing, with_results, name
):
    controller = window.search_controller
    controller.current_match_index = 1
    with patch.object(controller, "focus_current_match") as focus:
        getattr(controller, name)()
    assert controller.current_match_index == 1
    with_results.assert_not_called()
    focus.assert_not_called()
    assert _status(window) == window.EDITING_TEXT
    assert window.edit_guard.attempts == 1


def test_match_navigation_works_when_not_editing(window, card, with_results):
    window.search_controller.next_match()
    assert window.search_controller.current_match_index == 1
    with_results.assert_called_once()


def test_typing_n_in_the_editor_still_works_during_an_edit(
    window, editing, with_results
):
    editor = editing.oe_text_edit
    editor.setFocus()
    before = editor.toPlainText()
    with patch.object(window.search_controller, "next_match") as step:
        QTest.keyClick(editor, Qt.Key.Key_N)
        QTest.keyClick(editor, Qt.Key.Key_N, Qt.KeyboardModifier.ShiftModifier)
    step.assert_not_called()
    assert editor.toPlainText().count("n") + editor.toPlainText().count("N") == (
        before.count("n") + before.count("N") + 2
    )
    assert window.edit_guard.attempts == 0


# --- Whole-project loads (ADR 0029 amendment, 2026-12-10) -----------------


def _menu_action(menu, text: str):
    return next(a for a in menu.actions() if a.text() == text)


def _file(window, text: str):
    return _menu_action(window.main_menu.file_menu, text)


def _new(window):
    _file(window, "&New Project...").trigger()


def _open(window):
    _file(window, "&Open Project...").trigger()


def _delete(window):
    _file(window, "&Delete Project...").trigger()


def _import(window):
    _file(window, "&Import...").trigger()


def _restore(window):
    _menu_action(window.main_menu.tools_menu.tools_menu, "&Restore...").trigger()


def _append(window):
    window.main_menu.edit_menu.append_text_action.trigger()


#: (path, what it would open) for every whole-project load or replace path.
PROJECT_LOADS = [
    pytest.param(_new, "oeapp.ui.menus.NewProjectDialog", id="new"),
    pytest.param(_open, "oeapp.ui.menus.OpenProjectDialog", id="open"),
    pytest.param(_delete, "oeapp.ui.main_window.DeleteProjectDialog", id="delete"),
    pytest.param(
        _import, "oeapp.ui.main_window.QFileDialog.getOpenFileName", id="import"
    ),
    pytest.param(_restore, "oeapp.ui.main_window.RestoreDialog", id="restore"),
    pytest.param(_append, "oeapp.ui.edit_menu.AppendTextDialog", id="append"),
]


def _opener(target: str) -> Any:
    """Patch ``target``; the import file dialog answers "cancelled"."""
    if target.endswith("getOpenFileName"):
        return patch(target, return_value=("", ""))
    return patch(target)


@pytest.fixture
def no_backup(window):
    """Let Delete Project reach its dialog without writing a backup."""
    with patch.object(
        type(window.action_service), "_run_busy", return_value="backup.db"
    ):
        yield


@pytest.mark.parametrize(("run", "target"), PROJECT_LOADS)
def test_project_loads_are_refused_during_an_edit(
    window, editing, no_backup, run, target
):
    cards = list(window.sentence_cards)
    with _opener(target) as opened:
        run(window)
    opened.assert_not_called()
    assert window.sentence_cards == cards
    assert editing.oe_text_edit.in_edit_mode
    assert _status(window) == window.EDITING_TEXT
    assert editing.findChild(EditOutlineFlash).is_flashing
    assert window.edit_guard.attempts == 1


@pytest.mark.parametrize(("run", "target"), PROJECT_LOADS)
def test_project_loads_run_when_not_editing(window, no_backup, run, target):
    with _opener(target) as opened:
        run(window)
    opened.assert_called_once()
    assert window.edit_guard.attempts == 0


def test_third_refused_project_load_shows_the_notice(window, editing, notice, qapp):
    with patch("oeapp.ui.menus.OpenProjectDialog") as opened:
        for _ in range(3):
            _open(window)
    qapp.processEvents()
    opened.assert_not_called()
    notice.assert_called_once()


def test_save_still_works_during_an_edit(window, editing):
    with patch.object(window.project_ui, "save") as save:
        _file(window, "&Save").trigger()
    save.assert_called_once()
    assert window.edit_guard.attempts == 0


# --- Undo and Redo during an edit -----------------------------------------


@pytest.fixture
def stacked(window):
    """Put one inert command on the stack so Undo and Redo are enabled."""
    from PySide6.QtGui import QUndoCommand  # noqa: PLC0415

    stack = window.app_context.undo_stack
    stack.push(QUndoCommand("inert"))
    yield stack
    stack.clear()


@pytest.mark.parametrize("step", ["undo", "redo"])
def test_app_undo_and_redo_are_refused_when_the_editor_lacks_focus(
    window, editing, stacked, step
):
    if step == "redo":
        stacked.undo()
    index = stacked.index()
    editing.translation_edit.setFocus()
    action = getattr(window.main_menu.edit_menu, f"{step}_action")
    assert action.isEnabled()
    with patch.object(window.app_context, step) as app_step:
        action.trigger()
    app_step.assert_not_called()
    assert stacked.index() == index
    assert _status(window) == window.EDITING_TEXT
    assert window.edit_guard.attempts == 1


@pytest.mark.parametrize("step", ["undo", "redo"])
def test_app_undo_and_redo_run_when_not_editing(window, stacked, step):
    if step == "redo":
        stacked.undo()
    action = getattr(window.main_menu.edit_menu, f"{step}_action")
    with patch.object(window.app_context, step) as app_step:
        action.trigger()
    app_step.assert_called_once()


def test_edit_menu_undo_undoes_typing_in_the_focused_editor(window, editing, stacked):
    from PySide6.QtGui import QUndoCommand  # noqa: PLC0415

    # Two entries, one undone, so the stack enables both Undo and Redo.
    stacked.push(QUndoCommand("inert"))
    stacked.undo()
    editor = editing.oe_text_edit
    editor.setFocus()
    before = editor.toPlainText()
    QTest.keyClicks(editor, "xy")
    assert editor.toPlainText() != before
    edit_menu = window.main_menu.edit_menu
    with patch.object(window.app_context, "undo") as app_undo:
        edit_menu.undo_action.trigger()
    assert editor.toPlainText() == before
    with patch.object(window.app_context, "redo") as app_redo:
        edit_menu.redo_action.trigger()
    assert editor.toPlainText() != before
    app_undo.assert_not_called()
    app_redo.assert_not_called()
    assert stacked.index() == 1
    assert stacked.count() == 2
    assert window.edit_guard.attempts == 0


def test_undo_key_in_the_editor_is_text_undo_not_app_undo(window, editing, stacked):
    editor = editing.oe_text_edit
    window.activateWindow()
    editor.setFocus()
    before = editor.toPlainText()
    QTest.keyClicks(editor, "xy")
    with patch.object(window.app_context, "undo") as app_undo:
        QTest.keySequence(editor, QKeySequence(QKeySequence.StandardKey.Undo))
    app_undo.assert_not_called()
    assert editor.toPlainText() == before
    assert stacked.index() == 1
    assert window.edit_guard.attempts == 0


# --- Annotating another card during an edit -------------------------------


def _token_point(card) -> QPoint:
    editor = card.oe_text_edit
    cursor = editor.textCursor()
    cursor.setPosition(1)
    return editor.cursorRect(cursor).center()


def test_double_click_on_another_card_is_refused(window, editing):
    other = window.sentence_cards[1]
    with (
        patch.object(SentenceCardController, "open_token_modal") as opened,
        patch.object(SentenceCardController, "open_idiom_modal") as idiom,
    ):
        other.oe_text_edit.annotate_token(_token_point(other))
    opened.assert_not_called()
    idiom.assert_not_called()
    assert _status(window) == window.EDITING_TEXT
    assert editing.findChild(EditOutlineFlash).is_flashing
    assert window.edit_guard.attempts == 1
    assert editing.oe_text_edit.in_edit_mode


def test_enter_on_a_selected_token_of_another_card_is_refused(window, editing):
    other = window.sentence_cards[1]
    editor = other.oe_text_edit
    editor.set_selected_token_index(0, emit=False)
    assert editor.current_token_index() is not None
    with patch.object(SentenceCardController, "open_token_modal") as opened:
        QTest.keyClick(editor, Qt.Key.Key_Return)
    opened.assert_not_called()
    assert _status(window) == window.EDITING_TEXT
    assert window.edit_guard.attempts == 1


def test_double_click_on_a_card_opens_the_modal_when_nothing_edits(window):
    other = window.sentence_cards[1]
    with patch.object(SentenceCardController, "open_token_modal") as opened:
        other.oe_text_edit.annotate_token(_token_point(other))
    opened.assert_called_once()
    assert window.edit_guard.attempts == 0


def test_the_editing_card_itself_is_not_refused(window, editing):
    with patch.object(SentenceCardController, "open_token_modal") as opened:
        editing.controller.open_annotation_modal()
    opened.assert_called_once()
    assert window.edit_guard.attempts == 0
