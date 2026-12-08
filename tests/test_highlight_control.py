"""Tests for the Highlight menu button."""

from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_control import HighlightControl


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
