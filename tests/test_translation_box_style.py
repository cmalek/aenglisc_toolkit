"""Modern English editor is plain when unselected and an inset box when selected."""

import re

import pytest
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme


def _rules(qss, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", qss)
    return m.group(1) if m else ""


def test_selected_property_tracks_selection(make_card):
    card = make_card()
    card.show()
    assert card.translation_edit.objectName() == "translation-edit"
    assert card.translation_edit.property("selected") is None
    card.selection.select(card)
    assert card.translation_edit.property("selected") == "true"
    card.selection.clear()
    assert card.translation_edit.property("selected") is None


@pytest.mark.parametrize(
    ("name", "palette"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_both_states_share_padding_and_only_selected_shows_border(qapp, name, palette):
    apply_theme(name)
    qss = qapp.styleSheet()
    plain = _rules(qss, "QTextEdit#translation-edit")
    boxed = _rules(qss, 'QTextEdit#translation-edit[selected="true"]')
    pad = re.search(r"padding:[^;]+;", plain)
    assert pad
    assert pad.group(0) in boxed
    assert "transparent" in plain
    assert palette.divider in boxed


def test_selecting_paints_a_border_and_keeps_the_caret_position(make_card, qapp):
    apply_theme("dark")
    card = make_card()
    card.resize(700, 500)
    card.show()
    edit = card.translation_edit
    card.set_translation_text("x")
    caret = edit.cursorRect().topLeft()
    plain = edit.grab().toImage().pixelColor(0, edit.height() // 2)
    card.selection.select(card)
    assert edit.grab().toImage().pixelColor(0, edit.height() // 2) != plain
    assert edit.cursorRect().topLeft() == caret


def test_no_inline_stylesheet_on_the_editor(make_card):
    assert make_card().translation_edit.styleSheet() == ""


@pytest.mark.parametrize("name", ["dark", "light"])
@pytest.mark.parametrize("selected", [False, True])
def test_focus_border_differs_from_unfocused(make_card, qapp, name, selected):
    apply_theme(name)
    card = make_card()
    card.resize(700, 500)
    card.show()
    if selected:
        card.selection.select(card)
    edit = card.translation_edit
    card.setFocus()
    edit.clearFocus()
    unfocused = edit.grab().toImage().pixelColor(0, edit.height() // 2)
    edit.setFocus()
    qapp.processEvents()
    if not edit.hasFocus():
        pytest.skip("offscreen platform did not grant focus")
    focused = edit.grab().toImage().pixelColor(0, edit.height() // 2)
    assert focused != unfocused


@pytest.mark.parametrize("name", ["dark", "light"])
def test_focus_and_hover_rules_exist_for_both_states(qapp, name):
    apply_theme(name)
    qss = qapp.styleSheet()
    for sel in ("", '[selected="true"]'):
        assert "$" not in qss
        assert _rules(qss, f"QTextEdit#translation-edit{sel}:focus")
        assert _rules(qss, f"QTextEdit#translation-edit{sel}:hover")
