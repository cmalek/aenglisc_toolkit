import pytest
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.sentence_actions import SentenceAction as A

HANDLERS = {
    A.EDIT_OE: "_on_edit_oe_clicked", A.SAVE_OE: "_on_save_oe_clicked",
    A.CANCEL_EDIT: "_on_cancel_edit_clicked", A.ADD_NOTE: "_on_add_note_clicked",
    A.ADD_BEFORE: "_on_add_sentence_before_clicked",
    A.ADD_AFTER: "_on_add_sentence_after_clicked",
    A.MERGE_NEXT: "_on_merge_clicked", A.TOGGLE_TABLE: "_toggle_token_table",
    A.DELETE: "_on_delete_clicked",
}


@pytest.mark.parametrize(("action", "name"), HANDLERS.items())
def test_perform_action_dispatches(make_card, monkeypatch, action, name):
    card = make_card()
    calls = []
    monkeypatch.setattr(card, name, lambda *a: calls.append(name))
    card.perform_action(action)
    assert calls == [name]


def test_edit_mode_swaps_enabled_states(make_card):
    card = make_card()
    assert card.action_enabled(A.EDIT_OE)
    assert not card.action_enabled(A.SAVE_OE)
    assert not card.action_enabled(A.CANCEL_EDIT)
    card.enter_edit_mode()
    assert not card.action_enabled(A.EDIT_OE)
    assert card.action_enabled(A.SAVE_OE) and card.action_enabled(A.CANCEL_EDIT)
    assert not card.action_enabled(A.ADD_NOTE)


def test_add_note_enabled_follows_live_range(make_card, qtbot):
    card = make_card()
    sel = card.oe_text_edit.selector
    assert not card.action_enabled(A.ADD_NOTE)
    sel.range_selection(0); sel.range_selection(1)
    assert card.action_enabled(A.ADD_NOTE)
    card.enter_edit_mode(); card._on_cancel_edit_clicked()  # reset w/o a signal
    assert not card.action_enabled(A.ADD_NOTE)
    sel.token_selection(0)
    assert not card.action_enabled(A.ADD_NOTE)


def test_actions_changed_fires(make_card, qtbot):
    card = make_card()
    with qtbot.waitSignal(card.actions_changed, timeout=100):
        card.enter_edit_mode()
    with qtbot.waitSignal(card.actions_changed, timeout=100):
        card.oe_text_edit.selector.range_selection(0)


def test_toggle_table_flips_hidden_state_without_show(make_card):
    card = make_card()
    assert card.token_table.isHidden()
    card.perform_action(A.TOGGLE_TABLE)
    assert not card.token_table.isHidden()


def test_private_selection_when_none_given(make_card):
    card = make_card()
    card.selection.select(card)
    assert card.selection.is_selected(card)


def _spy_highlighter_reset(card, monkeypatch):
    """Record each card highlighting reset (the control is set back to NONE)."""
    calls = []
    original = card.highlight_control.set_mode
    monkeypatch.setattr(
        card.highlight_control,
        "set_mode",
        lambda mode: (calls.append(mode), original(mode)),
    )
    card.sentence_highlighter.set_mode(HighlightMode.POS)
    return calls


def test_perform_edit_oe_resets_highlighter(make_card, monkeypatch):
    card = make_card()
    calls = _spy_highlighter_reset(card, monkeypatch)
    card.perform_action(A.EDIT_OE)
    assert calls == [HighlightMode.NONE]
    assert card.sentence_highlighter.mode is HighlightMode.NONE


def test_edit_button_resets_highlighter_once(make_card, monkeypatch):
    card = make_card()
    calls = _spy_highlighter_reset(card, monkeypatch)
    card.header.edit_oe_button.click()
    assert calls == [HighlightMode.NONE]
    assert card.sentence_highlighter.mode is HighlightMode.NONE
