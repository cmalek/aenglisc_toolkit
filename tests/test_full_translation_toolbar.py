"""Tests for the Full Translation toolbar (ADR 0030 D5)."""

import pytest
from oeapp.ui.full_translation.constants import (
    SEARCH_DEBOUNCE_MS,
    SIDEBAR_WIDTH,
    TOOLBAR_HEIGHT_PX,
)
from oeapp.ui.full_translation.toolbar import FullTranslationToolbar
from oeapp.ui.full_translation.view_mode import ViewMode
from oeapp.ui.search_field import SearchLineEdit
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton
from pytestqt.qtbot import QtBot


@pytest.fixture
def bar(qtbot: QtBot) -> FullTranslationToolbar:
    widget = FullTranslationToolbar()
    qtbot.addWidget(widget)
    widget.resize(1100, TOOLBAR_HEIGHT_PX)
    widget.show()
    return widget


def test_toolbar_order_and_labels_at_1280px_do_not_clip(bar, use_theme):
    use_theme("light")
    bar.set_note_count(120)
    assert bar.objectName() == "full_toolbar"
    assert bar.height() == TOOLBAR_HEIGHT_PX
    assert bar.sizeHint().width() <= 1280 - SIDEBAR_WIDTH
    assert bar.minimumSizeHint().width() <= 1280 - SIDEBAR_WIDTH
    xs = [
        w.x()
        for w in (
            bar.search_field,
            bar.mode_switch_buttons[0],
            bar.notes_btn,
            bar.details_btn,
            bar.export_btn,
        )
    ]
    assert xs == sorted(xs)
    assert bar.notes_btn.text() == "Notes"
    assert bar.details_btn.text() == "Word details"
    assert bar.export_btn.text() == "Export PDF"
    assert [b.text() for b in bar.mode_switch_buttons] == [m.label for m in ViewMode]
    assert bar.search_input.placeholderText() == "Search full translation..."
    assert bar.search_input.minimumWidth() == 180
    assert isinstance(bar.search_input, SearchLineEdit)


def test_counter_and_step_buttons_live_inside_the_search_field(bar):
    for widget in (bar.hit_counter, bar.prev_btn, bar.next_btn, bar.search_input):
        assert bar.search_field.isAncestorOf(widget)
    assert bar.search_field.maximumWidth() == 320
    assert bar.search_field.height() == 34
    assert bar.prev_btn.accessibleName() == "Previous match"
    assert bar.next_btn.accessibleName() == "Next match"


def test_export_is_the_primary_button(bar):
    assert bar.export_btn.property("variant") == "primary"
    assert bar.details_btn.property("variant") != "primary"


def test_mode_switch_is_exclusive_and_emits_view_mode(qtbot, bar):
    buttons = bar.mode_switch_buttons
    assert all(b.isCheckable() and b.property("variant") == "segment" for b in buttons)
    assert [b.isChecked() for b in buttons] == [False, True, False]  # side by side
    with qtbot.waitSignal(bar.mode_changed) as blocker:
        buttons[2].click()
    assert blocker.args == [ViewMode.MODERN_ENGLISH]
    assert [b.isChecked() for b in buttons] == [False, False, True]


def test_set_mode_checks_without_emitting(qtbot, bar):
    with qtbot.assertNotEmitted(bar.mode_changed):
        bar.set_mode(ViewMode.OLD_ENGLISH)
    assert bar.mode_switch_buttons[0].isChecked()


def test_enter_and_shift_enter_emit_step_requested(qtbot, bar):
    bar.search_input.setFocus()
    with qtbot.waitSignal(bar.step_requested) as plain:
        qtbot.keyClick(bar.search_input, Qt.Key.Key_Return)
    assert plain.args == [1]
    with qtbot.waitSignal(bar.step_requested) as shifted:
        qtbot.keyClick(
            bar.search_input, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier
        )
    assert shifted.args == [-1]
    with qtbot.waitSignal(bar.step_requested) as nxt:
        bar.next_btn.click()
    assert nxt.args == [1]
    with qtbot.waitSignal(bar.step_requested) as prev:
        bar.prev_btn.click()
    assert prev.args == [-1]


def test_search_changed_is_debounced(qtbot, bar):
    seen = []
    bar.search_changed.connect(seen.append)
    for text in ("g", "ga", "gar"):
        bar.search_input.setText(text)
    assert seen == []
    qtbot.waitUntil(lambda: seen == ["gar"], timeout=SEARCH_DEBOUNCE_MS * 10)
    qtbot.wait(SEARCH_DEBOUNCE_MS * 2)
    assert seen == ["gar"]


def test_escape_clears_the_search_field(qtbot, bar):
    bar.search_input.setText("gar")
    bar.search_input.setFocus()
    qtbot.keyClick(bar.search_input, Qt.Key.Key_Escape)
    assert bar.search_input.text() == ""


def test_notes_button_badge_shows_the_note_count_and_hides_at_zero(bar):
    assert bar.notes_badge.isHidden()
    bar.set_note_count(12)
    assert not bar.notes_badge.isHidden()
    assert bar.notes_badge.text() == "12"
    bar.set_note_count(0)
    assert bar.notes_badge.isHidden()


def test_notes_and_details_buttons_toggle(qtbot, bar):
    assert isinstance(bar.notes_btn, QPushButton)
    assert bar.notes_btn.isCheckable()
    assert bar.details_btn.isCheckable()
    with qtbot.waitSignal(bar.notes_toggled) as notes:
        bar.notes_btn.click()
    assert notes.args == [True]
    with qtbot.waitSignal(bar.details_toggled) as details:
        bar.details_btn.click()
    assert details.args == [True]
    with qtbot.waitSignal(bar.export_requested):
        bar.export_btn.click()


def test_set_notes_checked_does_not_emit(qtbot, bar):
    with qtbot.assertNotEmitted(bar.notes_toggled):
        bar.set_notes_checked(True)
    assert bar.notes_btn.isChecked()


def test_counter_text_is_shown(bar):
    bar.set_counter_text("2 / 7")
    assert bar.hit_counter.text() == "2 / 7"
