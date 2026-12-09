"""Tests for the Highlight menu button."""

import pytest
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_control import HighlightControl
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtGui import QColor


def test_menu_lists_the_four_modes_in_order(qtbot):
    control = HighlightControl()
    qtbot.addWidget(control)
    assert [a.text() for a in control.menu().actions()] == [
        "None",
        "Part of speech",
        "Case",
        "Number",
    ]
    assert control.text().startswith("Highlight")


def test_choosing_an_action_emits_the_mode(qtbot):
    control = HighlightControl()
    qtbot.addWidget(control)
    with qtbot.waitSignal(control.mode_selected) as blocker:
        control.menu().actions()[2].trigger()
    assert blocker.args == [HighlightMode.CASE]
    assert control.mode is HighlightMode.CASE


def test_set_mode_checks_without_emitting(qtbot):
    control = HighlightControl()
    qtbot.addWidget(control)
    with qtbot.assertNotEmitted(control.mode_selected):
        control.set_mode(HighlightMode.NUMBER)
    assert [a.isChecked() for a in control.menu().actions()] == [
        False,
        False,
        False,
        True,
    ]


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    """Leave the application on the dark theme after each test."""
    yield
    apply_theme("dark")


@pytest.mark.parametrize(
    ("theme", "palette"), [("light", LIGHT_PALETTE), ("dark", DARK_PALETTE)]
)
def test_highlight_matches_the_mark_as_pill_in_both_themes(
    make_card, qtbot, theme, palette
):
    apply_theme(theme)
    card = make_card()
    qtbot.addWidget(card)
    card.show()
    pill = card.header.pill_button
    control = card.highlight_control
    assert control.property("variant") == pill.property("variant") == "pill"

    def edge(widget):
        image = widget.grab().toImage()
        return image.pixelColor(2, image.height() // 2)

    assert edge(control) == edge(pill) == QColor(palette.chip)
