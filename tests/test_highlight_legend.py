"""Tests for the inline highlight legend (ADR 0028)."""

import pytest
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_legend import HighlightLegend
from PySide6.QtWidgets import QVBoxLayout, QWidget


@pytest.fixture
def legend(qtbot):
    widget = HighlightLegend()
    qtbot.addWidget(widget)
    return widget


@pytest.mark.parametrize(
    ("mode", "names"),
    [
        (
            HighlightMode.CASE,
            ["Nominative", "Accusative", "Genitive", "Dative", "Instrumental"],
        ),
        (HighlightMode.NUMBER, ["Singular", "Dual", "Plural"]),
    ],
)
def test_chips_are_only_the_categories_that_can_occur(legend, mode, names):
    legend.show_mode(mode, [])
    assert [c.text() for c in legend.chips.values()] == names


def test_pos_legend_has_ten_chips_plus_all_none_and_key(legend):
    legend.show_mode(HighlightMode.POS, [])
    assert len(legend.chips) == 10
    assert legend.all_chip.text() == "All"
    assert legend.none_chip.text() == "None"
    assert legend.key_widget.toolTip() == "Annotation confidence below 50"


def test_toggling_a_chip_emits_hidden_and_hollows_it(legend, qtbot):
    legend.show_mode(HighlightMode.CASE, [])
    with qtbot.waitSignal(legend.toggled) as blocker:
        legend.chips["dative"].click()
    assert blocker.args == [frozenset({"dative"})]
    assert legend.chips["dative"].is_hollow
    assert legend.chips["dative"].is_dimmed
    assert not legend.chips["genitive"].is_hollow


def test_all_and_none_chips(legend, qtbot):
    legend.show_mode(HighlightMode.NUMBER, ["plural"])
    assert legend.chips["plural"].is_hollow
    with qtbot.waitSignal(legend.toggled) as blocker:
        legend.none_chip.click()
    assert blocker.args == [frozenset({"singular", "dual", "plural"})]
    assert legend.hidden_keys() == {"singular", "dual", "plural"}
    with qtbot.waitSignal(legend.toggled) as blocker:
        legend.all_chip.click()
    assert blocker.args == [frozenset()]
    assert legend.hidden_keys() == frozenset()


def test_all_none_chips_are_not_checkable_and_have_no_swatch(legend):
    legend.show_mode(HighlightMode.CASE, [])
    assert not legend.all_chip.isCheckable()
    assert not legend.none_chip.isCheckable()


def test_chips_have_tooltip_and_accessible_name(legend):
    legend.show_mode(HighlightMode.CASE, [])
    chip = legend.chips["dative"]
    assert chip.toolTip() == "Dative"
    assert chip.accessibleName() == "Dative"


def test_visibility_follows_mode_and_collapse(legend):
    legend.show_mode(HighlightMode.POS, [])
    assert not legend.isHidden()
    legend.set_collapsed(True)
    assert legend.isHidden()
    legend.set_collapsed(False)
    assert not legend.isHidden()
    legend.show_mode(HighlightMode.NONE, [])
    assert legend.isHidden()


def test_legend_wraps_at_small_widths(legend):
    legend.show_mode(HighlightMode.POS, [])
    assert legend.heightForWidth(420) > legend.heightForWidth(1600)


def test_parent_layout_uses_legend_height_for_width(qtbot):
    host = QWidget()
    qtbot.addWidget(host)
    layout = QVBoxLayout(host)
    legend = HighlightLegend(host)
    layout.addWidget(legend)
    legend.show_mode(HighlightMode.POS, [])
    assert layout.hasHeightForWidth()
    assert layout.heightForWidth(420) > layout.heightForWidth(1600)
