"""Tests for BreadcrumbBar."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from oeapp.ui.breadcrumb_bar import BreadcrumbBar
from oeapp.ui.section_navigator import SectionNavigator
from PySide6.QtGui import QFontMetrics


def _chapter(cid: int, title: str, section_ids: list[int]) -> Any:
    return SimpleNamespace(
        id=cid,
        display_title=title,
        sections=[
            SimpleNamespace(id=s, display_title=f"Section {s}") for s in section_ids
        ],
    )


@pytest.fixture
def nav(qapp) -> SectionNavigator:
    n = SectionNavigator()
    n.set_project(
        [_chapter(1, "Chapter 1", [11, 12]), _chapter(2, "Chapter 2", [21, 22])]
    )
    n.show(1, 11)
    return n


@pytest.fixture
def bar(qtbot, nav) -> BreadcrumbBar:
    b = BreadcrumbBar(nav)
    qtbot.addWidget(b)
    b.set_project_name("Project")
    return b


def test_segments_show_current_titles_and_separators(bar):
    assert bar.project_label.text() == "Project"
    assert bar.chapter_button.text() == "Chapter 1 ▾"
    assert bar.section_button.text() == "Section 11 ▾"
    seps = [
        w.text()
        for w in bar.findChildren(type(bar.project_label), "breadcrumb_separator")
    ]
    assert seps == ["/", "/"]
    assert bar.previous_button.text() == "\u2039"
    assert bar.next_button.text() == "\u203a"
    assert bar.previous_button.toolTip() == "Previous section"
    assert bar.next_button.toolTip() == "Next section"


def test_menus_list_the_same_items_as_the_navigator_and_check_the_current_one(bar, nav):
    bar.chapter_button.menu().aboutToShow.emit()
    actions = bar.chapter_button.menu().actions()
    assert [a.text() for a in actions] == [t for _, t in nav.chapters]
    assert [a.isChecked() for a in actions] == [True, False]
    bar.section_button.menu().aboutToShow.emit()
    actions = bar.section_button.menu().actions()
    assert [a.text() for a in actions] == [t for _, t in nav.sections]
    assert [a.isChecked() for a in actions] == [True, False]


def test_choosing_a_menu_item_selects_through_the_navigator(bar, nav, qtbot):
    bar.section_button.menu().aboutToShow.emit()
    with qtbot.waitSignal(nav.section_changed) as blocker:
        bar.section_button.menu().actions()[1].trigger()
    assert blocker.args == [12]
    bar.chapter_button.menu().aboutToShow.emit()
    with qtbot.waitSignal(nav.chapter_changed) as blocker:
        bar.chapter_button.menu().actions()[1].trigger()
    assert blocker.args == [2]
    assert nav.current_section_id == 21


def test_choosing_the_current_section_or_chapter_changes_nothing(bar, nav):
    nav.show(1, 12)
    emitted: list[str] = []
    nav.section_changed.connect(lambda _i: emitted.append("section"))
    nav.chapter_changed.connect(lambda _i: emitted.append("chapter"))
    nav.location_changed.connect(lambda: emitted.append("location"))
    bar.section_button.menu().aboutToShow.emit()
    bar.section_button.menu().actions()[1].trigger()
    bar.chapter_button.menu().aboutToShow.emit()
    bar.chapter_button.menu().actions()[0].trigger()
    assert emitted == []
    assert nav.current_section_id == 12


def test_segment_buttons_have_accessible_names(bar):
    assert bar.chapter_button.accessibleName() == "Chapter"
    assert bar.section_button.accessibleName() == "Section"


def test_arrows_step_and_disable_at_the_ends(bar, nav):
    assert not bar.previous_button.isEnabled()
    assert bar.next_button.isEnabled()
    bar.next_button.click()
    assert nav.current_section_id == 12
    assert bar.previous_button.isEnabled()
    bar.next_button.click()
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 21)
    bar.next_button.click()
    assert not bar.next_button.isEnabled()
    bar.previous_button.click()
    assert nav.current_section_id == 21


def test_long_titles_elide_within_budget_and_keep_full_text_in_tooltip(bar, nav):
    nav.set_project([_chapter(1, "X" * 200, [11])])
    nav.show(1, 11)
    bar.resize(900, 56)
    bar.show()
    assert bar.chapter_button.width() <= BreadcrumbBar.SEGMENT_MAX_WIDTH + 24
    assert "…" in bar.chapter_button.text()
    assert "X" * 200 in bar.chapter_button.toolTip()
    metrics = QFontMetrics(bar.chapter_button.font())
    arrow = " \u25be"
    shown = bar.chapter_button.text().removesuffix(arrow)
    budget = BreadcrumbBar.SEGMENT_MAX_WIDTH - metrics.horizontalAdvance(arrow)
    assert metrics.horizontalAdvance(shown) <= budget


def test_long_project_name_elides_within_budget_and_keeps_full_name_in_tooltip(bar):
    bar.set_project_name("P" * 200)
    text = bar.project_label.text()
    metrics = QFontMetrics(bar.project_label.font())
    assert "\u2026" in text
    assert metrics.horizontalAdvance(text) <= BreadcrumbBar.PROJECT_MAX_WIDTH
    assert bar.project_label.toolTip() == "P" * 200


def test_updates_on_silent_show(bar, nav):
    nav.show(2, 22)
    assert bar.chapter_button.text() == "Chapter 2 ▾"
    assert bar.section_button.text() == "Section 22 ▾"
    assert not bar.next_button.isEnabled()


def test_no_project_shows_empty_segments_and_disabled_arrows(qtbot, qapp):
    b = BreadcrumbBar(SectionNavigator())
    qtbot.addWidget(b)
    assert b.chapter_button.text().strip() == "▾"
    assert b.section_button.text().strip() == "▾"
    assert not b.previous_button.isEnabled()
    assert not b.next_button.isEnabled()


def test_elision_budgets_were_raised_for_the_narrower_search():
    assert BreadcrumbBar.PROJECT_MAX_WIDTH == 220
    assert BreadcrumbBar.SEGMENT_MAX_WIDTH == 180
