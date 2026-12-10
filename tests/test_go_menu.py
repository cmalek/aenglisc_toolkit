"""Tests for the Go menu: section and chapter stepping shortcuts."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.chapter import Chapter
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.state import AppContext
from oeapp.ui.main_window import MainWindow
from oeapp.ui.menus import GoMenu
from oeapp.ui.section_navigator import SectionNavigator
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu


@pytest.fixture
def window(qapp, db_session):
    """Show a window with two sections in chapter 1 and an empty chapter 2."""
    with (
        patch("oeapp.ui.main_window.MigrationService") as mock_mig,
        patch("oeapp.ui.main_window.BackupService"),
    ):
        mock_mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        session = get_runtime_session()
        project = Project.create(
            text="Se cyning cōm. Hē wæs gōd.",
            name=f"Go Menu {id(db_session)}",
            session=session,
        )
        section = Section.create(
            chapter_id=project.chapters[0].id, number=2, session=session
        )
        paragraph = Paragraph.create(section_id=section.id, order=1, session=session)
        Sentence.create(
            project_id=project.id,
            display_order=100,
            text_oe="Þā fōr hē.",
            paragraph_id=paragraph.id,
            session=session,
        )
        Chapter.create(project_id=project.id, number=2, session=session)
        session.commit()
        win = MainWindow(app_context=AppContext(session=db_session))
        win.app_context.current_project_id = project.id
        win.load_project(project)
        win.show()
        win.activateWindow()
        qapp.processEvents()
        yield win
        win.close()
        win.deleteLater()
        qapp.processEvents()


@pytest.fixture
def go(window) -> GoMenu:
    """Return the window's Go menu."""
    return window.main_menu.go_menu


def test_go_menu_exists_between_view_and_tools_with_four_actions(window, go):
    titles = [a.text().replace("&", "") for a in window.menuBar().actions()]
    assert titles.index("View") + 1 == titles.index("Go")
    assert titles.index("Go") + 1 == titles.index("Tools")
    texts = [a.text() for a in go.go_menu.actions() if not a.isSeparator()]
    assert texts == [
        "Previous Section",
        "Next Section",
        "Previous Chapter",
        "Next Chapter",
    ]


def test_shortcuts_are_pinned(go):
    assert go.previous_section_action.shortcut() == QKeySequence("Ctrl+[")
    assert go.next_section_action.shortcut() == QKeySequence("Ctrl+]")
    assert go.previous_chapter_action.shortcut() == QKeySequence("Ctrl+Shift+[")
    assert go.next_chapter_action.shortcut() == QKeySequence("Ctrl+Shift+]")
    assert QKeySequence("Ctrl+{") in go.previous_chapter_action.shortcuts()
    assert QKeySequence("Ctrl+}") in go.next_chapter_action.shortcuts()


def test_actions_step_through_the_navigator(window, go):
    nav = window.navigator
    first, second = nav.sections[0][0], nav.sections[1][0]
    assert nav.current_section_id == first
    go.next_section_action.trigger()
    assert nav.current_section_id == second
    go.previous_section_action.trigger()
    assert nav.current_section_id == first
    go.next_chapter_action.trigger()
    assert nav.current_chapter_id == nav.chapters[1][0]
    go.previous_chapter_action.trigger()
    assert nav.current_chapter_id == nav.chapters[0][0]


def test_actions_disable_at_project_ends_and_reenable(window, go):
    nav = window.navigator
    assert not go.previous_section_action.isEnabled()
    assert not go.previous_chapter_action.isEnabled()
    assert go.next_section_action.isEnabled()
    assert go.next_chapter_action.isEnabled()
    nav.select_section(nav.sections[1][0])
    assert go.previous_section_action.isEnabled()
    # The trailing chapter is empty, so there is no section after the last one.
    assert not go.next_section_action.isEnabled()
    nav.select_chapter(nav.chapters[1][0])
    assert not go.next_chapter_action.isEnabled()
    assert go.previous_chapter_action.isEnabled()
    nav.select_chapter(nav.chapters[0][0])
    assert not go.previous_chapter_action.isEnabled()
    assert go.next_chapter_action.isEnabled()


def test_key_event_fires_the_action_with_focus_in_a_text_edit(window):
    nav = window.navigator
    first, second = nav.sections[0][0], nav.sections[1][0]
    card = window.sentence_cards[0]
    card.translation_edit.setFocus()
    QTest.keyClick(
        card.translation_edit,
        Qt.Key.Key_BracketRight,
        Qt.KeyboardModifier.ControlModifier,
    )
    assert nav.current_section_id == second
    nav.select_section(first)
    card = window.sentence_cards[0]
    card.translation_edit.setFocus()
    QTest.keyClick(
        card.translation_edit,
        Qt.Key.Key_BracketRight,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    # QTest leaves Shift latched in the application's modifier state, which
    # would turn later tests' row selections into range selections.
    QTest.keyRelease(card.translation_edit, Qt.Key.Key_Shift)
    assert nav.current_chapter_id == nav.chapters[1][0]


def test_no_shortcut_is_bound_twice_in_the_window(window):
    # Widget-scoped shortcuts (one "A" per sentence card's token table) only
    # fire on their own widget, so they cannot be ambiguous with each other.
    scoped = Qt.ShortcutContext.WidgetShortcut
    keys = [
        s.toString() for a in window.findChildren(QAction) for s in a.shortcuts()
    ] + [
        sc.key().toString()
        for sc in window.findChildren(QShortcut)
        if sc.context() != scoped
    ]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    assert duplicates == []
    # ...but a widget-scoped key must not also be a window key: Qt would find
    # it ambiguous whenever that widget has focus.
    widget_keys = {
        sc.key().toString()
        for sc in window.findChildren(QShortcut)
        if sc.context() == scoped
    }
    assert widget_keys.isdisjoint(keys)


# --- Navigator edges: empty leading/trailing chapters --------------------


def _chapter(cid: int, section_ids: list[int]) -> SimpleNamespace:
    return SimpleNamespace(
        id=cid,
        display_title=f"C{cid}",
        sections=[SimpleNamespace(id=s, display_title=f"S{s}") for s in section_ids],
    )


@pytest.fixture
def edge_go(qapp):  # noqa: ARG001
    """Return ``(navigator, go_menu)`` over empty / full / empty chapters."""
    nav = SectionNavigator()
    nav.set_project([_chapter(1, []), _chapter(2, [21, 22]), _chapter(3, [])])
    bar = QMenu()
    main_menu = SimpleNamespace(add_menu=bar.addMenu)
    menu = GoMenu(main_menu, SimpleNamespace(navigator=nav))
    yield nav, menu
    bar.deleteLater()


def test_empty_leading_and_trailing_chapters_do_not_count_as_section_targets(edge_go):
    nav, menu = edge_go
    nav.select_section(21)
    assert not nav.has_previous_section
    assert not menu.previous_section_action.isEnabled()
    nav.select_section(22)
    assert not nav.has_next_section
    assert not menu.next_section_action.isEnabled()
    assert menu.previous_section_action.isEnabled()


def test_chapter_actions_still_reach_empty_chapters(edge_go):
    nav, menu = edge_go
    nav.select_section(21)
    assert menu.previous_chapter_action.isEnabled()
    assert menu.next_chapter_action.isEnabled()


def test_stepping_from_an_empty_current_chapter(edge_go):
    nav, menu = edge_go
    nav.select_chapter(3)
    assert nav.current_section_id is None
    assert menu.previous_chapter_action.isEnabled()
    assert not menu.next_chapter_action.isEnabled()
    assert nav.previous_section() is True
    assert nav.current_section_id == 22
    nav.select_chapter(1)
    assert nav.current_section_id is None
    assert nav.next_section() is True
    assert nav.current_section_id == 21
