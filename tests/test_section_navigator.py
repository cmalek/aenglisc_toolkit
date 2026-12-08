"""Tests for SectionNavigator."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from oeapp.ui.section_navigator import SectionNavigator


def _chapter(cid: int, title: str, section_ids: list[int]) -> SimpleNamespace:
    return SimpleNamespace(
        id=cid,
        display_title=title,
        sections=[SimpleNamespace(id=s, display_title=f"S{s}") for s in section_ids],
    )


@pytest.fixture
def chapters() -> list[SimpleNamespace]:
    return [
        _chapter(1, "C1", [11, 12]),
        _chapter(2, "C2", [21, 22]),
        _chapter(3, "C3", []),
        _chapter(4, "C4", [41]),
    ]


@pytest.fixture
def signals() -> list[tuple[str, int | None]]:
    return []


@pytest.fixture
def nav(qapp, chapters, signals) -> SectionNavigator:
    n = SectionNavigator()
    n.set_project(chapters)
    n.chapter_changed.connect(lambda c: signals.append(("chapter", c)))
    n.section_changed.connect(lambda s: signals.append(("section", s)))
    return n


def test_next_section_carries_into_next_chapters_first_section(nav, signals):
    nav.select_section(12)
    signals.clear()
    assert nav.next_section() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 21)
    assert signals == [("chapter", 2), ("section", 21)]


def test_previous_section_carries_into_previous_chapters_last_section(nav, signals):
    nav.select_section(21)
    signals.clear()
    assert nav.previous_section() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (1, 12)
    assert signals == [("chapter", 1), ("section", 12)]


def test_next_section_skips_a_chapter_with_no_sections(nav, signals):
    nav.select_section(22)
    signals.clear()
    assert nav.next_section() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (4, 41)
    assert signals == [("chapter", 4), ("section", 41)]
    assert nav.previous_section() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 22)


def test_next_chapter_into_empty_chapter_emits_chapter_only_and_clears_section(
    nav, signals
):
    nav.select_section(21)
    signals.clear()
    assert nav.next_chapter() is True
    assert nav.current_chapter_id == 3
    assert nav.current_section_id is None
    assert signals == [("chapter", 3)]
    assert nav.sections == []


def test_steps_stop_at_project_ends_without_signals_or_wrap(nav, signals):
    nav.select_section(11)
    signals.clear()
    assert nav.previous_section() is False
    assert nav.previous_chapter() is False
    assert not nav.has_previous_section
    assert not nav.has_previous_chapter
    assert signals == []
    nav.select_section(41)
    signals.clear()
    assert nav.next_section() is False
    assert nav.next_chapter() is False
    assert not nav.has_next_section
    assert not nav.has_next_chapter
    assert signals == []


def test_leading_and_trailing_empty_chapters_and_stepping_out_of_one(qapp, signals):
    n = SectionNavigator()
    n.set_project(
        [_chapter(1, "C1", []), _chapter(2, "C2", [21]), _chapter(3, "C3", [])]
    )
    n.chapter_changed.connect(lambda c: signals.append(("chapter", c)))
    n.section_changed.connect(lambda s: signals.append(("section", s)))
    n.select_section(21)
    assert not n.has_previous_section
    assert not n.has_next_section
    assert n.has_previous_chapter
    assert n.has_next_chapter
    n.select_chapter(1)
    assert n.current_section_id is None
    assert n.has_next_section
    assert not n.has_previous_section
    signals.clear()
    assert n.next_section() is True
    assert (n.current_chapter_id, n.current_section_id) == (2, 21)
    assert signals == [("chapter", 2), ("section", 21)]
    n.select_chapter(3)
    assert n.has_previous_section
    assert not n.has_next_section
    assert n.previous_section() is True
    assert (n.current_chapter_id, n.current_section_id) == (2, 21)


def test_one_section_project_has_no_steps_either_way(qapp, signals):
    n = SectionNavigator()
    n.set_project([_chapter(1, "C1", [11])])
    n.select_section(11)
    assert not n.has_previous_section and not n.has_next_section
    assert not n.has_previous_chapter and not n.has_next_chapter
    assert n.next_section() is False
    assert n.previous_section() is False


def test_zero_chapters_every_operation_is_a_noop_and_current_is_none(qapp):
    n = SectionNavigator()
    n.set_project([])
    assert n.current_chapter_id is None and n.current_section_id is None
    assert n.chapters == [] and n.sections == []
    assert n.next_section() is False
    assert n.previous_section() is False
    assert n.next_chapter() is False
    assert n.previous_chapter() is False
    assert n.select_chapter(1) is False
    assert n.select_section(1) is False
    assert n.show(1, 1) is False
    assert not n.has_next_section and not n.has_previous_chapter


def test_next_and_previous_chapter_select_first_section_and_stop_at_ends(nav, signals):
    nav.select_chapter(1)
    signals.clear()
    assert nav.next_chapter() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 21)
    assert signals == [("chapter", 2), ("section", 21)]
    assert nav.previous_chapter() is True
    assert (nav.current_chapter_id, nav.current_section_id) == (1, 11)
    assert nav.previous_chapter() is False
    nav.select_chapter(4)
    assert nav.next_chapter() is False


def test_show_is_silent_but_emits_location_changed(nav, signals):
    seen: list[int] = []
    nav.location_changed.connect(lambda: seen.append(1))
    assert nav.show(2, 22) is True
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 22)
    assert signals == []
    assert seen == [1]


def test_show_unknown_ids_returns_false_and_keeps_state(nav, signals):
    nav.show(2, 22)
    seen: list[int] = []
    nav.location_changed.connect(lambda: seen.append(1))
    assert nav.show(99, 22) is False
    assert nav.show(2, 11) is False
    assert (nav.current_chapter_id, nav.current_section_id) == (2, 22)
    assert signals == [] and seen == []


def test_state_is_current_when_slots_run(nav):
    observed: list[tuple[int | None, int]] = []
    nav.section_changed.connect(lambda s: observed.append((nav.current_section_id, s)))
    nav.select_section(22)
    nav.next_section()
    assert observed
    assert all(current == emitted for current, emitted in observed)


def test_set_project_snapshots_titles_and_clears_selection(qapp, chapters, signals):
    n = SectionNavigator()
    seen: list[int] = []
    n.location_changed.connect(lambda: seen.append(1))
    n.chapter_changed.connect(lambda c: signals.append(("chapter", c)))
    n.set_project(chapters)
    n.select_section(11)
    seen.clear()
    signals.clear()
    n.set_project(chapters)
    assert n.current_chapter_id is None and n.current_section_id is None
    assert seen == [1] and signals == []
    n.select_chapter(1)
    chapters[0].sections[0].display_title = "changed"
    chapters[0].display_title = "changed"
    assert n.sections[0] == (11, "S11")
    assert n.chapters[0] == (1, "C1")


def test_menu_lists_equal_the_old_combo_items(nav, chapters):
    assert nav.chapters == [(c.id, c.display_title) for c in chapters]
    nav.select_chapter(2)
    assert nav.sections == [(21, "S21"), (22, "S22")]
