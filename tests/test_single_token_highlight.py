"""Exactly one token is highlighted app-wide; a cancelled dialog leaks none."""

from unittest.mock import patch

import pytest
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.sentence_actions import SentenceAction
from oeapp.ui.theming import apply_theme
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel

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


@pytest.mark.parametrize("how", ["cancel", "apply", "close"])
def test_every_way_of_closing_the_real_dialog_ends_the_highlight(
    loaded_window, qtbot, how
):
    """Cancel, Apply and the window's close control all clear token and sidebar."""
    card = loaded_window.sentence_cards[0]
    card.show()

    def close_dialog():
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, AnnotationModal)
        {"cancel": modal.cancel_button.click, "apply": modal.apply_button.click}.get(
            how, modal.close
        )()

    pos = _token_pos(card, 1)
    view = card.oe_text_edit.viewport()
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=pos)
    QTimer.singleShot(300, close_dialog)
    QTest.mouseDClick(view, Qt.MouseButton.LeftButton, pos=pos)
    qtbot.wait(400)
    assert _highlighted(loaded_window) == []
    assert card.oe_text_edit.current_token_index() is None
    assert _sidebar_word(loaded_window) is None
    # The double-click also selects the word natively, painted in the
    # selection color; it must not outlive the dialog either.
    assert not card.oe_text_edit.textCursor().hasSelection()


def test_annotating_several_tokens_leaves_no_word_painted_anywhere(
    loaded_window, qtbot
):
    cards = loaded_window.sentence_cards
    for card, order in ((cards[0], 1), (cards[1], 0), (cards[2], 1)):
        card.show()
        QTimer.singleShot(
            200, lambda: QApplication.activeModalWidget().cancel_button.click()
        )
        QTest.mouseDClick(
            card.oe_text_edit.viewport(),
            Qt.MouseButton.LeftButton,
            pos=_token_pos(card, order),
        )
        qtbot.wait(300)
    assert all(not c.oe_text_edit.textCursor().hasSelection() for c in cards)
    assert _highlighted(loaded_window) == []


def test_applying_with_the_dialog_mocked_also_ends_the_highlight(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _double_click_token(card, 1, QDialog.DialogCode.Accepted)
    qtbot.wait(200)
    assert _highlighted(loaded_window) == []
    assert _sidebar_word(loaded_window) is None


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
    second.perform_action(SentenceAction.CANCEL_EDIT)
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


def test_clicking_inside_the_card_that_holds_the_selection_keeps_it(
    loaded_window, qtbot
):
    first = loaded_window.sentence_cards[0]
    _click_token(first, 1)
    qtbot.wait(150)
    word = _sidebar_word(loaded_window)
    assert word is not None
    for target in (first.translation_edit, first.header.reference_label):
        QTest.mouseClick(target, Qt.MouseButton.LeftButton)
        qtbot.wait(50)
        assert _highlighted(loaded_window) == [first]
        assert first.oe_text_edit.current_token_index() == 1
        assert _sidebar_word(loaded_window) == word


def _ctrl_click_token(card, order):
    QTest.mouseClick(
        card.oe_text_edit.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        pos=_token_pos(card, order),
    )


def test_an_idiom_range_selection_is_cleared_by_a_click_in_another_card(
    loaded_window, qtbot
):
    first, second = loaded_window.sentence_cards[:2]
    _ctrl_click_token(first, 0)
    _ctrl_click_token(first, 1)
    qtbot.wait(150)
    assert first.oe_text_edit.selector.selected_token_range == (0, 1)
    assert _highlighted(loaded_window) == [first]
    QTest.mouseClick(second.header.reference_label, Qt.MouseButton.LeftButton)
    qtbot.wait(50)
    assert first.oe_text_edit.selector.selected_token_range is None
    assert _highlighted(loaded_window) == []


def test_has_selection_counts_a_range_without_a_single_index(loaded_window):
    editor = loaded_window.sentence_cards[0].oe_text_edit
    editor.selector.reset_selection()
    assert not editor.has_selection()
    editor.selector.selected_token_range = (0, 1)
    assert editor.selector.selected_token_index is None
    assert editor.has_selection()
