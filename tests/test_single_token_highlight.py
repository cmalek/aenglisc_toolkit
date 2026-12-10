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


def _shift_click_token(card, order):
    QTest.mouseClick(
        card.oe_text_edit.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ShiftModifier,
        pos=_token_pos(card, order),
    )


def _range(card):
    return card.oe_text_edit.current_range()


def test_a_note_span_is_two_shift_clicks_and_ignores_a_selected_token(
    loaded_window, qtbot
):
    card = loaded_window.sentence_cards[0]
    _click_token(card, 0)
    qtbot.wait(150)
    assert _sidebar_word(loaded_window) is not None
    _shift_click_token(card, 1)
    qtbot.wait(50)
    # The first Shift+click starts a fresh span: the clicked token is not part
    # of a range yet, token 0 is not its start, and the panel is empty.
    assert _range(card) is None
    assert _sidebar_word(loaded_window) is None
    assert card.oe_text_edit.selected_tokens is not None
    assert card.oe_text_edit.selected_tokens[0].order_index == 1
    _shift_click_token(card, 2)
    qtbot.wait(50)
    assert _range(card) == (1, 2)
    assert _sidebar_word(loaded_window) is None


def test_the_note_dialog_gets_the_whole_span(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _click_token(card, 0)
    _shift_click_token(card, 1)
    _shift_click_token(card, 2)
    qtbot.wait(50)
    with patch("oeapp.ui.sentence_card.NoteDialog") as dialog:
        card._on_add_note_clicked()
    kwargs = dialog.call_args.kwargs
    tokens = card.oe_text_edit.tokens_by_index
    assert kwargs["start_token_id"] == tokens[1].id
    assert kwargs["end_token_id"] == tokens[2].id


def test_a_third_shift_click_starts_a_new_span(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _shift_click_token(card, 0)
    _shift_click_token(card, 1)
    assert _range(card) == (0, 1)
    _shift_click_token(card, 2)
    assert _range(card) is None
    assert card.oe_text_edit.selected_tokens[0].order_index == 2


def test_a_plain_click_ends_a_pending_note_span(loaded_window, qtbot):
    card = loaded_window.sentence_cards[0]
    _shift_click_token(card, 0)
    _click_token(card, 1)
    qtbot.wait(150)
    _shift_click_token(card, 2)
    qtbot.wait(50)
    assert _range(card) is None  # a new span started; token 1 was not its start


def test_a_one_token_note_highlights_as_a_span_not_the_selection_ring(
    loaded_window, qtbot
):
    from oeapp.ui.highlighting import SELECTION_STYLE, SPAN_STYLE
    from oeapp.ui.highlight_layers import HighlightLayer

    card = loaded_window.sentence_cards[0]
    edit = card.oe_text_edit
    token = edit.tokens_by_index[1]
    edit.highlight_span_by_token_ids(token.id, token.id)
    entries = edit.highlight_layers._entries[HighlightLayer.SPAN]
    assert entries
    assert all(e.style is SPAN_STYLE for e in entries)
    assert all(e.style is not SELECTION_STYLE for e in entries)
