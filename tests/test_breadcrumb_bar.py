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
    assert bar.chapter_button.accessibleName() == "Chapter: Chapter 1"
    assert bar.section_button.accessibleName() == "Section: Section 11"


def test_segment_accessible_names_follow_the_location(bar, nav):
    nav.select_section(22)
    assert bar.chapter_button.accessibleName() == "Chapter: Chapter 2"
    assert bar.section_button.accessibleName() == "Section: Section 22"


def test_accessible_names_carry_full_titles_while_the_text_elides(bar, nav):
    nav.set_project([_chapter(1, "X" * 200, [11]), _chapter(2, "Other", [21])])
    nav.show(1, 11)
    bar.set_project_name("P" * 200)
    bar.resize(900, 56)
    bar.show()
    assert "…" in bar.chapter_button.text()
    assert bar.chapter_button.accessibleName() == "Chapter: " + "X" * 200
    assert bar.section_button.accessibleName() == "Section: Section 11"
    assert bar.project_label.text() != "P" * 200
    assert bar.project_label.accessibleName() == "P" * 200


def test_project_label_accessible_name_follows_a_rename(bar):
    assert bar.project_label.accessibleName() == "Project"
    bar.set_project_name("Beowulf")
    assert bar.project_label.accessibleName() == "Beowulf"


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


def _text_width(widget, text):
    return QFontMetrics(widget.font()).horizontalAdvance(text)


def test_long_titles_elide_to_the_width_the_bar_has(bar, nav):
    nav.set_project([_chapter(1, "X" * 200, [11]), _chapter(2, "Other", [21])])
    nav.show(1, 11)
    bar.set_project_name("P" * 200)
    bar.resize(900, 56)
    bar.show()
    assert "…" in bar.chapter_button.text()
    assert "…" in bar.section_button.text() or "…" in bar.project_label.text()
    assert "X" * 200 in bar.chapter_button.toolTip()
    assert bar.project_label.toolTip() == "P" * 200
    last = bar.next_button.geometry().right()
    assert last <= bar.width()
    for part in (bar.project_label, bar.chapter_button, bar.section_button):
        assert part.geometry().right() <= bar.width()


def test_the_bar_elides_further_when_narrowed_and_recovers_when_widened(bar, nav):
    nav.set_project(
        [
            _chapter(1, "A moderately long chapter title", [11]),
            _chapter(2, "Other", [21]),
        ]
    )
    nav.show(1, 11)
    bar.show()
    bar.resize(bar.sizeHint().width() + 40, 56)
    assert bar.chapter_button.text() == "A moderately long chapter title ▾"
    bar.resize(bar.minimumSizeHint().width() + 60, 56)
    narrow = bar.chapter_button.text()
    assert "…" in narrow
    bar.resize(bar.sizeHint().width() + 40, 56)
    assert bar.chapter_button.text() == "A moderately long chapter title ▾"


def test_minimum_size_hint_does_not_depend_on_title_length(bar, nav):
    short = bar.minimumSizeHint().width()
    nav.set_project([_chapter(1, "X" * 300, [11]), _chapter(2, "Other", [21])])
    nav.show(1, 11)
    bar.set_project_name("P" * 300)
    # +-1 px: a tool button's size hint rounds with its text
    assert abs(bar.minimumSizeHint().width() - short) <= 2
    assert bar.sizeHint().width() > 3 * short


def test_size_hint_is_the_natural_width_of_the_full_titles(bar):
    bar.show()
    bar.resize(bar.sizeHint())
    for widget in (bar.project_label, bar.chapter_button, bar.section_button):
        assert "…" not in widget.text()
    bar.set_project_name("A much longer project name than before")
    assert bar.sizeHint().width() > bar.minimumSizeHint().width()


def test_shorter_titles_keep_their_text_while_the_longest_elides(bar, nav):
    nav.set_project([_chapter(1, "Short", [11]), _chapter(2, "Other", [21])])
    nav.show(1, 11)
    bar.set_project_name("Q" * 200)
    bar.show()
    bar.resize(560, 56)
    assert bar.chapter_button.text() == "Short ▾"
    assert "…" in bar.project_label.text()
    assert (
        _text_width(bar.project_label, bar.project_label.text())
        > _text_width(bar.project_label, "Q…") * 3
    )


def test_updates_on_silent_show(bar, nav):
    nav.show(2, 22)
    assert bar.chapter_button.text() == "Chapter 2 ▾"
    assert bar.section_button.text() == "Section 22 ▾"
    assert not bar.next_button.isEnabled()


def test_no_project_shows_empty_segments_and_disabled_arrows(qtbot, qapp):
    b = BreadcrumbBar(SectionNavigator())
    qtbot.addWidget(b)
    assert b.chapter_button.isHidden()
    assert b.section_button.text().strip() == "▾"
    assert not b.previous_button.isEnabled()
    assert not b.next_button.isEnabled()


def test_at_the_minimum_width_every_segment_keeps_a_letter(bar, nav):
    nav.set_project([_chapter(1, "X" * 200, [11]), _chapter(2, "Other", [21])])
    nav.show(1, 11)
    bar.set_project_name("P" * 200)
    bar.show()
    bar.resize(bar.minimumSizeHint().width(), 56)
    for widget, letter in (
        (bar.project_label, "P"),
        (bar.chapter_button, "X"),
        (bar.section_button, "S"),
    ):
        # Font metrics decide whether one or two letters fit; one is the floor.
        text = widget.text()
        assert text.startswith(letter) and "…" in text, text


def test_size_hint_is_never_below_the_minimum_with_empty_titles(qtbot, qapp):
    b = BreadcrumbBar(SectionNavigator())
    qtbot.addWidget(b)
    assert b.sizeHint().width() >= b.minimumSizeHint().width()


def test_a_font_change_re_elides_without_a_resize(bar, nav):
    nav.set_project(
        [
            _chapter(1, "A moderately long chapter title", [11]),
            _chapter(2, "Other", [21]),
        ]
    )
    nav.show(1, 11)
    bar.show()
    bar.resize(bar.sizeHint().width() + 40, 56)
    assert "\u2026" not in bar.chapter_button.text()
    width = bar.width()
    # A widget stylesheet beats the app one, so this works under any theme.
    bar.setStyleSheet("QToolButton, QLabel { font-size: 30px; }")
    assert bar.width() == width
    assert "\u2026" in bar.chapter_button.text()


def test_a_single_chapter_hides_the_chapter_segment(qtbot, qapp):
    nav = SectionNavigator()
    nav.set_project([_chapter(1, "Only", [11, 12])])
    nav.show(1, 11)
    b = BreadcrumbBar(nav)
    qtbot.addWidget(b)
    b.set_project_name("Project")
    b.show()
    assert b.chapter_button.isHidden()
    assert b.chapter_separator.isHidden()
    seps = [w for w in b.findChildren(type(b.project_label), "breadcrumb_separator")]
    assert len([w for w in seps if not w.isHidden()]) == 1
    assert b.project_label.text() == "Project"
    assert b.section_button.text() == "Section 11 ▾"


def test_adding_a_second_chapter_restores_the_chapter_segment(qtbot, qapp):
    nav = SectionNavigator()
    nav.set_project([_chapter(1, "Only", [11])])
    nav.show(1, 11)
    b = BreadcrumbBar(nav)
    qtbot.addWidget(b)
    b.show()
    b.resize(800, 56)
    assert b.chapter_button.isHidden()
    nav.set_project([_chapter(1, "Only", [11]), _chapter(2, "Second", [21])])
    nav.show(1, 11)
    assert not b.chapter_button.isHidden()
    assert not b.chapter_separator.isHidden()
    assert b.chapter_button.text() == "Only ▾"
