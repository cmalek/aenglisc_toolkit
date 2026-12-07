"""Tests for SentenceSelection (ADR 0027)."""

import pytest
import shiboken6
from oeapp.ui.sentence_selection import SentenceSelection
from PySide6.QtWidgets import QWidget


@pytest.fixture
def sel():
    return SentenceSelection()


@pytest.fixture
def cards(qtbot):
    made = [QWidget(), QWidget()]
    for w in made:
        qtbot.addWidget(w)
    return made


def test_select_sets_current_and_emits_once(sel, cards, qtbot):
    a, _ = cards
    with qtbot.waitSignal(sel.changed, timeout=100):
        sel.select(a)
    assert sel.current is a and sel.is_selected(a)
    with qtbot.assertNotEmitted(sel.changed):
        sel.select(a)


def test_select_other_replaces(sel, cards):
    a, b = cards
    sel.select(a)
    sel.select(b)
    assert sel.current is b and not sel.is_selected(a)


def test_clear_drops_selection(sel, cards):
    a, _ = cards
    sel.select(a)
    sel.clear()
    assert sel.current is None and not sel.is_selected(a)


def test_pin_survives_select_other_and_clear(sel, cards):
    a, b = cards
    sel.pin(a)
    sel.select(b)
    assert sel.current is a and sel.is_selected(a) and sel.is_selected(b)
    sel.clear()
    assert sel.current is a and sel.is_selected(a)
    sel.unpin(a)
    assert sel.current is None


def test_unpin_falls_back_to_last_selected(sel, cards):
    a, b = cards
    sel.pin(a)
    sel.select(b)
    sel.unpin(a)
    assert sel.current is b
    sel.unpin(a)  # unknown card: no error


def test_reset_drops_pins(sel, cards):
    a, _ = cards
    sel.pin(a)
    sel.reset()
    assert sel.current is None


def test_destroyed_card_is_dropped(sel):
    w = QWidget()
    sel.pin(w)
    sel.select(w)
    shiboken6.delete(w)
    assert sel.current is None
    sel.select(QWidget())  # must not raise RuntimeError


def test_changed_emits_on_pin_unpin_and_reset(sel, cards, qtbot):
    a, b = cards
    with qtbot.waitSignal(sel.changed, timeout=100):
        sel.pin(a)
    sel.select(b)
    with qtbot.waitSignal(sel.changed, timeout=100):
        sel.unpin(a)  # current moves from the pin back to the selection
    sel.pin(a)
    with qtbot.waitSignal(sel.changed, timeout=100):
        sel.reset()


def test_changed_silent_on_noop_clear_and_unknown_unpin(sel, cards, qtbot):
    a, _ = cards
    with qtbot.assertNotEmitted(sel.changed):
        sel.clear()
        sel.unpin(a)
