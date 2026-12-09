"""Exactly one token is highlighted app-wide; a cancelled dialog leaks none."""

from unittest.mock import patch

import pytest
from oeapp.ui.theming import apply_theme
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel

EXEC = "oeapp.ui.dialogs.annotation_modal.AnnotationModal.exec"


def _highlighted(window):
    return [
        c
        for c in window.sentence_cards
        if c.oe_text_edit.span_highlighter.is_highlighted
    ]


def _sidebar_word(window):
    label = window.token_details_sidebar.findChild(QLabel, "details_word")
    return label.text() if label is not None else None


def _token_pos(card, order):
    editor = card.oe_text_edit
    start = editor.token_to_position[editor.tokens_by_index[order].id][0]
    cursor = editor.textCursor()
    cursor.setPosition(start + 1)
    return editor.cursorRect(cursor).center()


def _click_token(card, order):
    QTest.mouseClick(
        card.oe_text_edit.viewport(),
        Qt.MouseButton.LeftButton,
        pos=_token_pos(card, order),
    )


def _double_click_token(card, order, result):
    pos = _token_pos(card, order)
    view = card.oe_text_edit.viewport()
    with patch(EXEC, return_value=result):
        QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseDClick(view, Qt.MouseButton.LeftButton, pos=pos)


def test_cancelling_the_dialog_leaves_no_highlight_and_clears_the_sidebar(
    loaded_window, qtbot
):
    card = loaded_window.sentence_cards[0]
    _double_click_token(card, 1, QDialog.DialogCode.Rejected)
    qtbot.wait(200)
    assert _highlighted(loaded_window) == []
    assert card.oe_text_edit.current_token_index() is None
    assert _sidebar_word(loaded_window) is None


def test_applying_keeps_the_selection_highlight_and_sidebar(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _double_click_token(card, 1, QDialog.DialogCode.Accepted)
    qtbot.wait(200)
    assert _highlighted(loaded_window) == [card]
    assert card.oe_text_edit.current_token_index() == 1
    assert _sidebar_word(loaded_window) == card.oe_text_edit.tokens_by_index[1].surface


def test_working_in_another_card_clears_the_old_highlight(loaded_window, qtbot):
    first, second = loaded_window.sentence_cards[:2]
    _click_token(first, 1)
    assert _highlighted(loaded_window) == [first]
    assert _sidebar_word(loaded_window) is not None
    QTest.mouseClick(second.header.reference_label, Qt.MouseButton.LeftButton)
    qtbot.wait(50)
    assert _highlighted(loaded_window) == []
    assert _sidebar_word(loaded_window) is None


def test_only_one_token_is_ever_highlighted(loaded_window, qtbot):
    cards = loaded_window.sentence_cards
    for card, order in ((cards[0], 1), (cards[1], 0), (cards[0], 0), (cards[2], 1)):
        _click_token(card, order)
        qtbot.wait(150)
        assert _highlighted(loaded_window) == [card]


def test_one_highlight_holds_in_edit_mode_and_after_a_reload(loaded_window, qtbot):
    first, second = loaded_window.sentence_cards[:2]
    _click_token(first, 1)
    qtbot.wait(150)
    second.header.edit_oe_button.click()
    qtbot.wait(50)
    assert len(_highlighted(loaded_window)) <= 1
    assert first not in _highlighted(loaded_window)
    second.controller.cancel_edit() if hasattr(
        second.controller, "cancel_edit"
    ) else None
    project = loaded_window.project_ui.sentence_cards[0].sentence.project
    loaded_window.load_project(project)
    qtbot.wait(50)
    assert _highlighted(loaded_window) == []


def test_a_theme_switch_keeps_the_highlight(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _click_token(card, 1)
    qtbot.wait(150)
    try:
        apply_theme("light")
        qtbot.wait(50)
        assert _highlighted(loaded_window) == [card]
        assert card.oe_text_edit.current_token_index() == 1
    finally:
        apply_theme("dark")
