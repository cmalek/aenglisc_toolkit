"""Verse and flash backgrounds come from the app stylesheet (ADR 0027 D9).

The verse color itself is the card surface, as for prose (ADR 0029 amendment).
"""

import inspect

import oeapp.ui.sentence_card as module
import pytest
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtGui import QColor


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    """Leave the application on the dark theme after each test."""
    yield
    apply_theme("dark")


def _px(card):
    """Return the card colour at a plain-background point right of the header."""
    return card.grab().toImage().pixelColor(card.width() - 40, 4)


def test_flash_is_a_property_not_an_inline_style(make_card, qtbot):
    card = make_card()
    card.show()
    card.flash_added()
    assert card.property("flash") == "true"
    assert card.styleSheet() == ""
    card.flash_added()
    card.flash_added()
    qtbot.waitUntil(lambda: card.property("flash") is None, timeout=2000)


def test_card_module_reads_no_theme_setting_and_sets_no_stylesheet():
    src = inspect.getsource(module)
    assert "QSettings" not in src
    assert "setStyleSheet" not in src
    assert "THEME_DARK_LIGHTNESS" not in src


def test_verse_property_set_for_verse(make_verse_card):
    assert make_verse_card().property("verse") == "true"


def test_verse_property_unset_for_prose(make_card):
    assert make_card().property("verse") is None


def test_verse_background_is_a_theme_color_that_follows_the_theme(
    make_verse_card,
):
    apply_theme("dark")
    card = make_verse_card()
    card.resize(400, 200)
    card.show()
    assert _px(card) == QColor(DARK_PALETTE.card)
    apply_theme("light")
    assert _px(card) == QColor(LIGHT_PALETTE.card)


def test_flash_wins_over_verse_and_restores(make_verse_card, qtbot):
    apply_theme("dark")
    card = make_verse_card()
    card.resize(400, 200)
    card.show()
    verse = _px(card)
    card.flash_added()
    assert _px(card) != verse
    qtbot.waitUntil(lambda: _px(card) == verse, timeout=2000)


def test_prose_card_is_card_surface_a_step_off_the_window(make_card):
    card = make_card()
    card.resize(400, 200)
    card.show()
    for name, pal in (("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)):
        apply_theme(name)
        assert _px(card) == QColor(pal.card)
        assert _px(card) != QColor(pal.window)


def test_verse_card_is_a_step_off_the_window_like_prose(make_verse_card):
    verse = make_verse_card()
    verse.resize(400, 200)
    verse.show()
    for name, pal in (("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)):
        apply_theme(name)
        assert _px(verse) == QColor(pal.card)
        assert _px(verse) != QColor(pal.window)
        assert _px(verse) != QColor(pal.toolbar)
