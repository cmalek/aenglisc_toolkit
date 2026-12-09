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
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest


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
    token = editing.sentence.tokens[0]
    with patch.object(
        window.token_actions._actions, "propagate_token_annotation"
    ) as propagate:
        window.token_actions._run(lambda: propagate(token))
    propagate.assert_not_called()
    window.token_actions._run(lambda: propagate(token))  # still editing: blocked
    propagate.assert_not_called()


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


def test_double_click_in_the_editor_gives_feedback_without_counting(window, editing):
    with patch.object(SentenceCardController, "open_token_modal") as opened:
        editing.oe_text_edit.annotate_token(QPoint(5, 5))
    opened.assert_not_called()
    assert _status(window) == window.EDITING_TEXT
    assert editing.findChild(EditOutlineFlash).is_flashing
    assert window.edit_guard.attempts == 0


def test_third_consecutive_block_shows_the_notice_once(window, editing, notice):
    guard = window.edit_guard
    guard.blocked("a")
    guard.blocked("b")
    notice.assert_not_called()
    guard.blocked("c")
    notice.assert_called_once()
    assert guard.attempts == 0
    guard.blocked("d")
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


def test_counter_resets_after_a_successful_guarded_action(window, card, notice):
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
