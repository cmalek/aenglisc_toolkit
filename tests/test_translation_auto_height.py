"""The Modern English box is as tall as its text (it was capped at 100 px)."""

import pytest
from oeapp.ui.auto_height_text_edit import AutoHeightTextEdit
from oeapp.ui.theming import apply_theme
from PySide6.QtGui import QFontMetrics

FIVE_LINES = "\n".join(f"Line {i} of the translation" for i in range(1, 6))
SHORT = "Short."


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    yield
    apply_theme("dark")


@pytest.fixture
def card(make_card, qtbot):
    card = make_card()
    card.resize(700, 600)
    card.show()
    qtbot.wait(30)
    return card


def _lines_shown(edit):
    line = QFontMetrics(edit.document().defaultFont()).lineSpacing()
    return edit.viewport().height() / line


def test_the_box_is_an_auto_height_edit(card):
    assert isinstance(card.translation_edit, AutoHeightTextEdit)
    assert card.translation_edit.maximumHeight() != 100


def test_five_line_translation_shows_all_lines_without_a_scrollbar(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text(FIVE_LINES)
    qtbot.wait(30)
    assert _lines_shown(edit) >= 5
    assert not edit.verticalScrollBar().isVisible()
    assert edit.height() > 100


def test_height_shrinks_back_for_short_text(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text(FIVE_LINES)
    qtbot.wait(30)
    tall = edit.height()
    card.set_translation_text(SHORT)
    qtbot.wait(30)
    assert edit.height() < tall
    assert _lines_shown(edit) >= AutoHeightTextEdit.MIN_LINES - 0.01


def test_typing_grows_the_box(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text(SHORT)
    qtbot.wait(30)
    before = edit.height()
    edit.setPlainText(FIVE_LINES)
    qtbot.wait(30)
    assert edit.height() > before


def test_narrowing_the_card_wraps_and_grows_the_box(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text("word " * 40)
    card.resize(900, 600)
    qtbot.wait(30)
    wide = edit.height()
    card.resize(360, 600)
    qtbot.wait(30)
    assert edit.height() > wide


def test_font_change_refits(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text(FIVE_LINES)
    qtbot.wait(30)
    before = edit.height()
    font = edit.font()
    font.setPointSizeF(font.pointSizeF() * 1.5)
    edit.setFont(font)
    qtbot.wait(30)
    assert edit.height() > before


def test_theme_switch_keeps_the_text_fully_visible(card, qtbot):
    card.set_translation_text(FIVE_LINES)
    for name in ("light", "dark"):
        apply_theme(name)
        qtbot.wait(30)
        assert _lines_shown(card.translation_edit) >= 5


def test_very_long_text_is_capped_and_scrolls(card, qtbot):
    edit = card.translation_edit
    card.set_translation_text("\n".join(f"l{i}" for i in range(60)))
    qtbot.wait(30)
    assert _lines_shown(edit) <= AutoHeightTextEdit.MAX_LINES + 0.5
    assert edit.verticalScrollBar().maximum() > 0
