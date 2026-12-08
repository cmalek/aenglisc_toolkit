from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_store import HighlightStore


def test_defaults_are_none_and_nothing_hidden():
    store = HighlightStore()
    assert store.mode(1) is HighlightMode.NONE
    assert store.hidden(1, HighlightMode.CASE) == frozenset()


def test_hidden_is_kept_per_mode_and_per_sentence():
    store = HighlightStore()
    store.set_hidden(1, HighlightMode.CASE, ["dative"])
    store.set_mode(1, HighlightMode.NUMBER)
    store.set_mode(1, HighlightMode.CASE)
    assert store.hidden(1, HighlightMode.CASE) == {"dative"}
    assert store.hidden(2, HighlightMode.CASE) == frozenset()


def test_clear_all_resets_and_signals(qtbot):
    store = HighlightStore()
    store.set_mode(1, HighlightMode.POS)
    store.set_hidden(1, HighlightMode.POS, ["noun"])
    with qtbot.waitSignal(store.cleared):
        store.clear_all()
    assert store.mode(1) is HighlightMode.NONE
    assert store.hidden(1, HighlightMode.POS) == frozenset()
    store.set_mode(2, HighlightMode.CASE)
    assert store.mode(2) is HighlightMode.CASE
