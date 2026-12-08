"""Workspace-owned highlight memory (ADR 0028)."""

from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_store import HighlightStore
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication


def _reload(window):
    ui = window.project_ui
    ui.load_section(window.app_context.current_section_id)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def test_project_ui_owns_one_store_shared_by_every_card(loaded_window):
    store = loaded_window.project_ui.highlight_store
    assert isinstance(store, HighlightStore)
    for card in loaded_window.sentence_cards:
        assert card.sentence_highlighter.store is store


def test_section_reload_keeps_mode_and_hidden_categories(loaded_window):
    ui = loaded_window.project_ui
    old = loaded_window.sentence_cards[0]
    sentence_id = old.sentence.id
    old.highlight_control.menu().actions()[1].trigger()  # Part of speech
    old.sentence_highlighter.set_hidden({"noun"})
    _reload(loaded_window)
    card = ui.find_sentence_card(sentence_id)
    assert card is not None and card is not old
    assert card.highlight_control.mode is HighlightMode.POS
    assert card.sentence_highlighter.mode is HighlightMode.POS
    assert card.sentence_highlighter.hidden == frozenset({"noun"})
    assert card.highlight_legend.isHidden()  # unselected: collapsed
    ui.selection.select(card)
    assert card.highlight_legend.isVisible()
    assert not card.highlight_legend.chips["noun"].isChecked()


def test_clear_after_reload_resets_only_live_cards(loaded_window):
    ui = loaded_window.project_ui
    sentence_id = loaded_window.sentence_cards[0].sentence.id
    loaded_window.sentence_cards[0].highlight_control.menu().actions()[1].trigger()
    _reload(loaded_window)
    card = ui.find_sentence_card(sentence_id)
    ui.selection.select(card)
    assert card.highlight_legend.isVisible()
    ui.clear_highlighting()  # dead cards must not receive ``cleared``
    assert card.highlight_control.mode is HighlightMode.NONE
    assert card.sentence_highlighter.mode is HighlightMode.NONE
    assert card.highlight_legend.isHidden()
    assert ui.highlight_store.receivers("2cleared()") == len(ui.sentence_cards)


def test_clear_highlighting_keeps_the_typed_run(loaded_window):
    """Clear Highlighting does not end a Typed Run (CONTEXT.md)."""
    run = loaded_window.app_context.typed_run
    calls = []
    original = run.end
    run.end = lambda *a, **k: calls.append(1) or original(*a, **k)
    try:
        loaded_window.main_menu.view_menu_obj.clear_highlighting_action.trigger()
    finally:
        run.end = original
    assert calls == []
