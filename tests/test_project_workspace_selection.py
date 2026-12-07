"""Workspace-owned sentence selection (ADR 0027)."""

import types
from unittest.mock import MagicMock, patch

from oeapp.ui.full_translation_window import FullTranslationWindow
from oeapp.ui.sentence_actions import SentenceAction
from oeapp.ui.sentence_card import SentenceCard
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication


def _token_event(card):
    token = card.oe_text_edit.tokens[0]
    card.token_selected_for_details.emit(token, card.sentence, card)


def test_token_select_selects_card(loaded_window):
    card = loaded_window.sentence_cards[0]
    card.oe_text_edit.set_selected_token_index(0)
    assert loaded_window.project_ui.selection.current is card


def test_token_deselect_keeps_card_selected(loaded_window):
    ui, card = loaded_window.project_ui, loaded_window.sentence_cards[0]
    card.oe_text_edit.set_selected_token_index(0)
    loaded_window.token_details_sidebar.clear_sidebar = MagicMock()
    card.oe_text_edit.reset_selection()
    _token_event(card)  # the deselect branch: no current token index
    loaded_window.token_details_sidebar.clear_sidebar.assert_called_once()
    assert ui.selection.current is card


def test_copy_with_card_selected_but_no_token_falls_through(loaded_window):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    assert loaded_window.action_service.copy_annotation() is False
    assert loaded_window.action_service.paste_annotation() is False


def test_idiom_select_selects_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    with patch.object(loaded_window.token_details_sidebar, "render_idiom"):
        loaded_window.project_ui._on_idiom_selected_for_details(
            MagicMock(), card.sentence, card
        )
    assert loaded_window.project_ui.selection.current is card


def test_get_selected_sentence_card_reads_selection(loaded_window):
    ui, card = loaded_window.project_ui, loaded_window.sentence_cards[2]
    ui.selection.select(card)
    assert ui.get_selected_sentence_card() is card
    assert not hasattr(ui, "set_selected_sentence_card")


def test_load_section_resets_selection_and_pins(loaded_window):
    ui = loaded_window.project_ui
    old = loaded_window.sentence_cards[0]
    ui.selection.pin(old)
    ui.selection.select(loaded_window.sentence_cards[1])
    ui.load_section(loaded_window.app_context.current_section_id)
    assert ui.selection.current is None
    assert not ui.selection.is_selected(old)


def test_dead_card_does_not_break_selection(loaded_window):
    ui = loaded_window.project_ui
    dead, other = loaded_window.sentence_cards[0], loaded_window.sentence_cards[1]
    ui.selection.pin(dead)
    dead.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    ui.selection.select(other)
    assert ui.selection.current is other


def test_escape_clears_selection(loaded_window):
    ui = loaded_window.project_ui
    ui.selection.select(loaded_window.sentence_cards[0])
    loaded_window.on_escape_pressed()
    assert ui.selection.current is None


def test_focus_and_unfocus_are_gone():
    assert not hasattr(SentenceCard, "focus")
    assert not hasattr(SentenceCard, "unfocus")


def test_full_translation_jump_selects_the_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    fake = types.SimpleNamespace(main_window=loaded_window)
    FullTranslationWindow._navigate_to_main_sentence(fake, card.sentence.id)
    assert loaded_window.project_ui.selection.current is card


def _settle(qapp):
    from PySide6.QtTest import QTest

    QTest.qWait(30)
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def test_mark_paragraph_start_keeps_selection_on_same_sentence(loaded_window, qapp):
    ui = loaded_window.project_ui
    card = loaded_window.sentence_cards[1]
    sid = card.sentence.id
    ui.selection.select(card)
    card._on_split_paragraph_clicked()
    _settle(qapp)
    new = ui.find_sentence_card(sid)
    assert new is not None
    assert ui.selection.current is new
    assert new.action_enabled(SentenceAction.EDIT_OE)
    assert ui.selection.current is not None
    assert not ui.selection._pinned


def test_merge_selects_the_surviving_sentence(loaded_window, qapp):
    ui = loaded_window.project_ui
    card = loaded_window.sentence_cards[0]
    sid = card.sentence.id
    ui.selection.select(card)
    ui._on_sentence_merged(sid)
    _settle(qapp)
    assert ui.selection.current is ui.find_sentence_card(sid)
    assert ui.selection.current is not None


def test_delete_leaves_nothing_selected(loaded_window, qapp):
    ui = loaded_window.project_ui
    card = loaded_window.sentence_cards[1]
    sid = card.sentence.id
    ui.selection.select(card)
    ui._on_sentence_deleted(sid)
    _settle(qapp)
    assert ui.selection.current is None


def test_reload_without_selection_selects_nothing(loaded_window, qapp):
    ui = loaded_window.project_ui
    ui.selection.reset()
    ui.reload()
    _settle(qapp)
    assert ui.selection.current is None


def test_undo_of_structure_restores_selection(loaded_window, qapp):
    ui = loaded_window.project_ui
    card = loaded_window.sentence_cards[1]
    sid = card.sentence.id
    ui.selection.select(card)
    card._on_split_paragraph_clicked()
    _settle(qapp)
    loaded_window.app_context.undo_stack.undo()
    _settle(qapp)
    assert ui.selection.current is ui.find_sentence_card(sid)
    assert ui.selection.current is not None
