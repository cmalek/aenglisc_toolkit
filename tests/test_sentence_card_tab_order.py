"""Tab order across the selected sentence card header."""

from oeapp.ui.sentence_actions import SentenceAction as A
from PySide6.QtCore import Qt


def _walk(card):
    h = card.header
    start = h.pill_button if h.pill_button.isVisibleTo(h) else h.more_button
    chain, w = [], start
    for _ in range(40):
        if w in chain:
            break
        if (
            w.isVisibleTo(h)
            and w.isEnabled()
            and w.parentWidget() is not None
            and h.isAncestorOf(w)
            and (w.focusPolicy() & Qt.FocusPolicy.TabFocus)
        ):
            chain.append(w)
        w = w.nextInFocusChain()
    return chain


def test_selected_header_tab_order(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1)
    card.show()
    card.selection.select(card)
    h = card.header
    assert h.tab_chain() == [
        h.pill_button,
        card.highlight_widget,
        h.edit_oe_button,
        h.more_button,
    ]
    assert [w for w in _walk(card) if w in h.tab_chain()] == h.tab_chain()


def test_editing_header_tab_order(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1)
    card.show()
    card.perform_action(A.EDIT_OE)
    h = card.header
    assert h.tab_chain() == [
        h.pill_button,
        card.highlight_widget,
        h.save_oe_button,
        h.cancel_edit_button,
        h.more_button,
    ]


def test_enabled_add_note_sits_between_edit_and_more(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1)
    card.show()
    card.selection.select(card)
    card.oe_text_edit.selector.range_selection(0)
    h = card.header
    chain = h.tab_chain()
    assert chain.index(h.add_note_button) == chain.index(h.edit_oe_button) + 1


def test_unselected_header_has_no_stops(make_card):
    card = make_card(index=1)
    card.show()
    assert card.header.tab_chain() == []


def test_unselected_role_pill_stays_a_stop(make_card):
    card = make_card(index=0)
    card.show()
    assert card.header.tab_chain() == [card.header.pill_button]
