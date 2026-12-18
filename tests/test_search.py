"""Unit tests for project search behavior."""

from unittest.mock import MagicMock, patch

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.search_result import SearchResult
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.ui.main_window import MainWindow
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.search_controller import SearchController, normalized_oe_query
from oeapp.ui.search_scope import SearchScope
from oeapp.ui.theming import (
    apply_theme,
    contrast_ratio,
    set_style_property,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QLineEdit

from tests.support.pixels import _pixel


@pytest.fixture
def window(qtbot, db_session):
    """Create a MainWindow instance for testing."""
    win = MainWindow()
    win.app_context.session = db_session
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    return win


@pytest.fixture
def search_project(db_session, window):
    """Create a multi-section project used by search tests."""
    session = window.app_context.session

    project = Project(name="Search Test Project")
    session.add(project)
    session.flush()

    chapter1 = Chapter(project_id=project.id, number=1)
    chapter2 = Chapter(project_id=project.id, number=2)
    session.add_all([chapter1, chapter2])
    session.flush()

    section1 = Section(chapter_id=chapter1.id, number=1)
    section2 = Section(chapter_id=chapter2.id, number=1)
    session.add_all([section1, section2])
    session.flush()

    paragraph1 = Paragraph(section_id=section1.id, order=1)
    paragraph2 = Paragraph(section_id=section2.id, order=1)
    session.add_all([paragraph1, paragraph2])
    session.flush()

    s1 = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph1.id,
        display_order=1,
        text_oe="Se cyning rad.",
        session=session,
    )
    s1.text_modern = "The king rode."

    s2 = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph1.id,
        display_order=2,
        text_oe="Þæt scip seglode.",
        session=session,
    )
    s2.text_modern = "The ship sailed."

    s3 = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph2.id,
        display_order=3,
        text_oe="Se helm wearð.",
        session=session,
    )
    s3.text_modern = "Helm showed the way."

    session.add_all([s1, s2, s3])
    session.flush()

    for token in s1.tokens:
        if token.surface.lower().startswith("cyning") and token.annotation:
            token.annotation.root = "cyning"
    for token in s2.tokens:
        if token.surface.lower().startswith("scip") and token.annotation:
            token.annotation.root = "scip"

    Note.create(
        sentence_id=s2.id,
        note_text_md="Ship note with cynn references",
        note_type="sentence",
        session=session,
    )
    Note.create(
        sentence_id=s3.id,
        note_text_md="Navigator note: helm marker",
        note_type="sentence",
        session=session,
    )

    session.commit()

    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


@pytest.fixture
def many_sentence_project(db_session, window):
    """Create a project whose chapter 2 section holds 40 sentences."""
    session = window.app_context.session
    project = Project(name="Many Sentence Project")
    session.add(project)
    session.flush()

    chapters = [Chapter(project_id=project.id, number=n) for n in (1, 2, 3)]
    session.add_all(chapters)
    session.flush()
    sections = [Section(chapter_id=c.id, number=1) for c in chapters]
    session.add_all(sections)
    session.flush()
    paragraphs = [Paragraph(section_id=s.id, order=1) for s in sections]
    session.add_all(paragraphs)
    session.flush()

    first = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraphs[0].id,
        display_order=1,
        text_oe="Se cyning rad.",
        session=session,
    )
    first.text_modern = "The king rode."
    for i in range(40):
        sentence = Sentence.create(
            project_id=project.id,
            paragraph_id=paragraphs[1].id,
            display_order=2 + i,
            text_oe=f"Se hund {i} rad.",
            session=session,
        )
        sentence.text_modern = "Needle row" if i == 39 else f"Row {i}"
    other = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraphs[2].id,
        display_order=42,
        text_oe="Se helm wearð.",
        session=session,
    )
    other.text_modern = "Other"
    session.commit()

    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


def _card_fully_visible(window, card) -> bool:
    """Return True once layout has happened and ``card`` is fully in view."""
    content = window.main_column.widget()
    bar = window.main_column.verticalScrollBar()
    top = card.mapTo(content, QPoint(0, 0)).y()
    return (
        bar.maximum() > 0
        and card.height() > 50
        and bar.value() <= top
        and top + card.height() <= bar.value() + window.main_column.viewport().height()
    )


def test_focus_scrolls_remote_match_into_view(qtbot, window, many_sentence_project):
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Needle")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: (
            window.navigator.current_chapter_id == many_sentence_project.chapters[1].id
        )
    )
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000
    )
    assert window.main_column.verticalScrollBar().value() > 0


def test_show_result_scroll_survives_section_reload(
    qtbot, window, many_sentence_project
):
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Needle")
    result = window.search_controller.search_results[0]
    assert window.search_controller._show_result(result) is not None
    window.project_ui.load_section(window.navigator.current_section_id)
    qtbot.waitUntil(
        lambda: _card_fully_visible(
            window, window.project_ui.find_sentence_card(result.sentence_id)
        ),
        timeout=3000,
    )
    assert window.main_column.verticalScrollBar().value() > 0


def test_show_result_does_not_move_focus(qtbot, window, many_sentence_project):
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Needle")
    window.search_input.setFocus()
    window.search_controller._show_result(window.search_controller.search_results[0])
    assert window.focusWidget() is window.search_input


def _activate(qtbot, window) -> None:
    """Make ``window`` the active window (call after project fixtures load)."""
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow, timeout=2000)
    # An already-active window skips waitUntil's event loop; settle the layout.
    qtbot.wait(50)


def _type_remote_match(window) -> None:
    """Type a query whose first match is in another chapter; require it armed."""
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Helm showed")
    assert window.search_controller._reveal_timer.isActive()


def _settle(qtbot) -> None:
    """Wait past the reveal debounce so a scheduled reveal would have fired."""
    qtbot.wait(SearchController.REVEAL_DELAY_MS + 150)


@pytest.fixture
def show_spy(window, monkeypatch):
    """Record every result passed to ``SearchController._show_result``."""
    calls = []
    controller = window.search_controller
    original = controller._show_result

    def spy(result):
        calls.append(result)
        return original(result)

    monkeypatch.setattr(controller, "_show_result", spy)
    return calls


def test_typing_reveals_remote_first_match_and_keeps_focus(
    qtbot, window, many_sentence_project
):
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setFocus()
    window.search_input.setText("Needle")
    qtbot.waitUntil(
        lambda: (
            window.navigator.current_chapter_id == many_sentence_project.chapters[1].id
        )
    )
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000
    )
    assert window.focusWidget() is window.search_input


def test_typing_scrolls_same_section_match_into_view(
    qtbot, window, many_sentence_project
):
    window.navigator.select_chapter(window.navigator.chapters[1][0])
    _activate(qtbot, window)  # a section load deactivates the offscreen window
    window.main_column.verticalScrollBar().setValue(0)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Needle")
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000
    )


def test_clear_button_cancels_pending_reveal(qtbot, window, search_project):
    _activate(qtbot, window)
    _type_remote_match(window)
    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    assert not window.search_controller._reveal_timer.isActive()


@pytest.mark.parametrize("guard", ["inactive", "modal"])
def test_reveal_guards_skip_when_window_inactive_or_modal_active(
    qtbot, window, search_project, show_spy, monkeypatch, guard
):
    _activate(qtbot, window)
    _type_remote_match(window)
    if guard == "inactive":
        monkeypatch.setattr(window, "isActiveWindow", lambda: False)
    else:
        monkeypatch.setattr(
            QApplication, "activeModalWidget", staticmethod(lambda: window)
        )
    _settle(qtbot)
    assert len(show_spy) == 0


def test_reveal_current_match_ignores_out_of_range_index(
    qtbot, window, search_project, show_spy
):
    controller = window.search_controller
    controller.current_match_index = -1
    controller.reveal_current_match()
    assert len(show_spy) == 0


def test_scope_change_reveals(qtbot, window, search_project):
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.OE_TEXT)
    window.search_input.setText("Helm showed")
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[1].id
    )


def test_fast_typing_reveals_once(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    for text in ("H", "He", "Hel", "Helm"):
        window.search_input.setText(text)
    _settle(qtbot)
    assert len(show_spy) == 1


def test_no_match_schedules_nothing(qtbot, window, search_project):
    _activate(qtbot, window)
    window.search_input.setText("zzzz")
    assert not window.search_controller._reveal_timer.isActive()


def test_explicit_focus_cancels_pending_reveal(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    _type_remote_match(window)
    window.search_controller.focus_current_match()
    _settle(qtbot)
    assert len(show_spy) == 1


def test_section_change_cancels_reveal(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    _type_remote_match(window)
    window.navigator.select_chapter(window.navigator.chapters[1][0])
    _activate(qtbot, window)  # keep the active guard out of the way
    _settle(qtbot)
    assert len(show_spy) == 0


def test_reload_cancels_reveal(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    _type_remote_match(window)
    window.project_ui.load(search_project, clear_search=False)
    assert not window.search_controller._reveal_timer.isActive()
    _settle(qtbot)
    assert len(show_spy) == 0


def test_reveal_skipped_when_search_disabled(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    window.search_input.setEnabled(False)
    _type_remote_match(window)
    _settle(qtbot)
    assert len(show_spy) == 0


def test_close_stops_reveal_timer(qtbot, window, search_project):
    _activate(qtbot, window)
    _type_remote_match(window)
    window.close()
    assert not window.search_controller._reveal_timer.isActive()


def _reveal_into_chapter_two(qtbot, window, search_project) -> None:
    """Type a ModE query that reveals a match in chapter 2 and wait for it."""
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setFocus()
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[1].id
    )


def test_emptying_box_returns_view_without_taking_focus(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_input.setText("")
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[0].id
    )
    assert (
        window.navigator.current_section_id == search_project.chapters[0].sections[0].id
    )
    assert window.focusWidget() is window.search_input
    assert controller._search_origin is None


def test_next_query_after_restore_captures_real_origin(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_input.setText("")
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[0].id
    )
    window.set_search_scope(SearchScope.OE_TEXT)
    window.search_input.setText("cyning")
    assert controller._search_origin[0] == search_project.chapters[0].id


def test_emptying_box_does_not_navigate_when_no_reveal_moved_the_view(
    qtbot, window, search_project, monkeypatch
):
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.OE_TEXT)
    window.search_input.setText("cyning")
    _settle(qtbot)
    calls = []
    original = window.project_ui.navigate_to_sentence

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(window.project_ui, "navigate_to_sentence", counted)
    window.search_input.setText("")
    assert calls == []


def test_manual_section_change_after_reveal_is_not_undone(
    qtbot, window, many_sentence_project
):
    _activate(qtbot, window)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Needle")
    qtbot.waitUntil(
        lambda: (
            window.navigator.current_chapter_id == many_sentence_project.chapters[1].id
        )
    )
    window.navigator.select_chapter(window.navigator.chapters[2][0])
    window.search_input.setText("")
    _settle(qtbot)
    assert window.navigator.current_chapter_id == many_sentence_project.chapters[2].id


def test_stale_reveal_state_does_not_undo_a_manual_section_change(
    qtbot, window, many_sentence_project
):
    chapters = many_sentence_project.chapters
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    _activate(qtbot, window)
    window.search_input.setText("Needle")
    qtbot.waitUntil(lambda: window.navigator.current_chapter_id == chapters[1].id)
    _activate(qtbot, window)
    window.search_input.setText("king")
    qtbot.waitUntil(lambda: window.navigator.current_chapter_id == chapters[0].id)
    window.search_input.setText("")
    window.search_input.setText("king")
    _settle(qtbot)
    window.navigator.select_chapter(window.navigator.chapters[1][0])
    window.search_input.setText("")
    _settle(qtbot)
    assert window.navigator.current_chapter_id == chapters[1].id


def test_enter_after_reveal_is_not_undone_by_emptying_the_box(
    qtbot, window, search_project
):
    _reveal_into_chapter_two(qtbot, window, search_project)
    qtbot.keyClick(window.search_input, Qt.Key.Key_Return)
    window.search_input.setText("")
    _settle(qtbot)
    assert window.navigator.current_chapter_id == search_project.chapters[1].id


@pytest.fixture
def two_long_sections_project(db_session, window):
    """Create one chapter with two 40-sentence sections; "Needle row" is in #2."""
    session = window.app_context.session
    project = Project(name="Two Long Sections")
    session.add(project)
    session.flush()
    chapter = Chapter(project_id=project.id, number=1)
    session.add(chapter)
    session.flush()
    sections = [Section(chapter_id=chapter.id, number=n) for n in (1, 2)]
    session.add_all(sections)
    session.flush()
    paragraphs = [Paragraph(section_id=s.id, order=1) for s in sections]
    session.add_all(paragraphs)
    session.flush()
    order = 1
    for sec_index, paragraph in enumerate(paragraphs):
        for i in range(40):
            sentence = Sentence.create(
                project_id=project.id,
                paragraph_id=paragraph.id,
                display_order=order,
                text_oe=f"Se hund {sec_index}{i} rad.",
                session=session,
            )
            is_needle = sec_index == 1 and i == 20
            sentence.text_modern = "Needle row" if is_needle else f"Row {sec_index}-{i}"
            order += 1
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


@pytest.mark.parametrize("exit_via", ["escape", "clear_button", "empty_box"])
def test_leaving_search_scrolls_origin_card_into_view(
    qtbot, window, two_long_sections_project, exit_via
):
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    origin_card = window.sentence_cards[0]
    origin_card.translation_edit.setFocus()
    _activate(qtbot, window)
    window.search_input.setFocus()
    window.search_input.setText("Needle")
    sections = two_long_sections_project.chapters[0].sections
    qtbot.waitUntil(lambda: window.navigator.current_section_id == sections[1].id)
    qtbot.waitUntil(
        lambda: window.main_column.verticalScrollBar().value() > 0, timeout=3000
    )
    if exit_via == "escape":
        qtbot.keyClick(window.search_input, Qt.Key.Key_Escape)
    elif exit_via == "clear_button":
        qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    else:
        window.search_input.setText("")
    qtbot.waitUntil(lambda: window.navigator.current_section_id == sections[0].id)
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[0]), timeout=3000
    )


def test_clear_button_clears_reveal_state(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[0].id
    )
    assert controller._revealed_section_id is None


def test_enter_focuses_current_match(qtbot, window, search_project):
    controller = window.search_controller
    window.set_search_scope(SearchScope.ALL)
    window.search_input.setText("helm")
    controller.next_match()
    assert controller.current_match_index == 1
    qtbot.keyClick(window.search_input, Qt.Key.Key_Return)
    assert controller.current_match_index == 1
    controller.focus_first_match()
    assert controller.current_match_index == 0


def test_project_search_matches_respects_scope_and_order(search_project):
    """Project.search_matches should mirror UI search counts and ordering."""
    oe_matches = search_project.search_matches("CY-N", "OE Text")
    assert oe_matches.total_match_count >= 1
    assert oe_matches.results
    assert oe_matches.results[0].match_kind in {"oe_surface", "oe_root"}

    mode_matches = search_project.search_matches("cyning", "ModE text")
    assert mode_matches.total_match_count == 0
    assert mode_matches.results == []

    notes_matches = search_project.search_matches("cyn", "Notes")
    assert notes_matches.total_match_count >= 2

    all_matches = search_project.search_matches("helm", "All")
    assert all_matches.total_match_count >= 2


def test_search_ui_elements_exist(window):
    """Search toolbar widgets should be present."""
    assert isinstance(window.search_input, QLineEdit)
    assert isinstance(window.search_counter_label, QLabel)
    assert isinstance(window.search_clear_button, QAbstractButton)
    assert isinstance(window.search_scope, SearchScope)


def test_search_oe_uses_normalized_token_and_root_matching(
    qtbot, window, search_project
):
    """OE search should normalize the term and match token/root normalized fields."""
    window.set_search_scope(SearchScope.OE_TEXT)
    window.search_input.setText("CY-N")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    assert "1 /" in window.search_counter_label.text()
    first_card = window.sentence_cards[0]
    assert len(first_card.oe_text_edit.extraSelections()) > 0


def test_mode_scope_only_searches_modern_english(qtbot, window, search_project):
    """ModE scope should not include normalized OE matches."""
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("cyning")
    qtbot.waitUntil(lambda: window.search_counter_label.text() == "0 / 0")

    assert window.search_counter_label.text() == "0 / 0"


def test_notes_scope_combines_notes_and_normalized_oe(qtbot, window, search_project):
    """Notes scope should include note text and normalized OE matches."""
    window.set_search_scope(SearchScope.NOTES)
    window.search_input.setText("cyn")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    current, total = [
        int(part.strip()) for part in window.search_counter_label.text().split("/")
    ]
    assert current == 1
    assert total >= 2


def test_all_scope_combines_oe_mode_and_notes(qtbot, window, search_project):
    """All scope should combine all matching channels."""
    window.set_search_scope(SearchScope.ALL)
    window.search_input.setText("helm")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    current, total = [
        int(part.strip()) for part in window.search_counter_label.text().split("/")
    ]
    assert current == 1
    assert total >= 2


def test_search_navigation_loads_other_chapter_and_focuses_mode_field(
    qtbot, window, search_project
):
    """Navigating to remote ModE match should load chapter/section and focus ModE field."""
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[1].id
    )

    assert window.navigator.current_chapter_id == search_project.chapters[1].id
    assert (
        window.navigator.current_section_id == search_project.chapters[1].sections[0].id
    )
    target_card = window.sentence_cards[0]
    assert target_card.sentence.display_order == 3
    assert window.focusWidget() == target_card.translation_edit


def test_clear_restores_origin_mode_focus(qtbot, window, search_project):
    """Clear should exit search mode and return focus to origin ModE textbox."""
    origin_card = window.sentence_cards[0]
    origin_card.translation_edit.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() == origin_card.translation_edit)

    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[1].id
    )

    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[0].id
    )

    assert window.navigator.current_chapter_id == search_project.chapters[0].id
    assert (
        window.navigator.current_section_id == search_project.chapters[0].sections[0].id
    )
    restored_card = window.sentence_cards[0]
    assert restored_card.sentence.display_order == 1
    assert window.focusWidget() == restored_card.translation_edit


def test_escape_clears_search_and_restores_origin_mode_focus(
    qtbot, window, search_project
):
    """Escape in active search should restore focus to origin ModE textbox."""
    origin_card = window.sentence_cards[0]
    origin_card.translation_edit.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() == origin_card.translation_edit)

    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[1].id
    )

    window.search_input.setFocus()
    qtbot.keyClick(window.search_input, Qt.Key.Key_Escape)
    qtbot.waitUntil(
        lambda: window.navigator.current_chapter_id == search_project.chapters[0].id
    )

    assert window.navigator.current_chapter_id == search_project.chapters[0].id
    assert (
        window.navigator.current_section_id == search_project.chapters[0].sections[0].id
    )
    restored_card = window.sentence_cards[0]
    assert restored_card.sentence.display_order == 1
    assert window.focusWidget() == restored_card.translation_edit


ORANGE_NOTE = "background-color: #ff9632"


@pytest.fixture
def current_project(db_session, window):
    """One sentence matching ``cyning`` in OE, ModE and two notes."""
    session = window.app_context.session
    project = Project(name="Current Match Project")
    session.add(project)
    session.flush()
    chapter = Chapter(project_id=project.id, number=1)
    session.add(chapter)
    session.flush()
    section = Section(chapter_id=chapter.id, number=1)
    session.add(section)
    session.flush()
    paragraph = Paragraph(section_id=section.id, order=1)
    session.add(paragraph)
    session.flush()
    sentences = []
    for order, text in enumerate(("Se cyning rad.", "Se cyning sang."), start=1):
        sentence = Sentence.create(
            project_id=project.id,
            paragraph_id=paragraph.id,
            display_order=order,
            text_oe=text,
            session=session,
        )
        sentence.text_modern = "The cyning rode."
        sentences.append(sentence)
    session.add_all(sentences)
    session.flush()
    for text in ("cyning one", "cyning two"):
        Note.create(
            sentence_id=sentences[0].id,
            note_text_md=text,
            note_type="sentence",
            session=session,
        )
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


def _search(window, pattern, scope):
    """Run a search and return the controller."""
    scope = SearchScope.from_label(scope)
    window.set_search_scope(scope)
    window.search_input.setText(pattern)
    window.search_controller.perform_search(pattern, scope)
    return window.search_controller


def _make_current(window, controller, index):
    """Select result ``index`` and repaint every visible card."""
    controller.current_match_index = index
    pattern = window.search_input.text()
    scope = window.search_scope
    controller._apply_visible_highlights(
        pattern,
        scope,
        controller._normalized_oe_query(pattern, scope),
        controller._search_token_map,
    )


def _index_of(controller, kind, nth=0):
    hits = [i for i, r in enumerate(controller.search_results) if r.match_kind == kind]
    return hits[nth]


def _orange_oe(card):
    selections = card.oe_text_edit.extraSelections()
    return [
        s
        for s in selections
        if s.format.background().color() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
    ]


def _orange_mode(card):
    selections = card.translation_edit.extraSelections()
    return [
        s
        for s in selections
        if s.format.background().color() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
    ]


def _orange_notes(card):
    return [
        label for label in card.notes_panel.note_labels if ORANGE_NOTE in label.text()
    ]


def test_current_result_follows_current_match_index(qtbot, window, current_project):
    controller = _search(window, "cyning", "All")
    assert controller.current_result() is controller.search_results[0]
    controller.current_match_index = 2
    assert controller.current_result() is controller.search_results[2]
    controller.current_match_index = len(controller.search_results)
    assert controller.current_result() is None
    controller.current_match_index = -1
    assert controller.current_result() is None


def test_only_the_current_matchs_card_paints_the_orange_mark(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "ModE text")
    first, second = window.sentence_cards
    _make_current(window, controller, 1)
    assert len(_orange_mode(second)) == 1
    assert _orange_mode(first) == []
    _make_current(window, controller, 0)
    assert len(_orange_mode(first)) == 1
    assert _orange_mode(second) == []


def test_current_match_moves_between_fields_of_one_sentence(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "All")
    card = window.sentence_cards[0]
    _make_current(window, controller, _index_of(controller, "oe_surface"))
    assert (len(_orange_oe(card)), len(_orange_mode(card))) == (1, 0)
    assert _orange_notes(card) == []
    _make_current(window, controller, _index_of(controller, "mode_text"))
    assert (len(_orange_oe(card)), len(_orange_mode(card))) == (0, 1)
    assert _orange_notes(card) == []
    _make_current(window, controller, _index_of(controller, "note_text"))
    assert (len(_orange_oe(card)), len(_orange_mode(card))) == (0, 0)
    assert len(_orange_notes(card)) == 1


def test_note_ordinal_counts_earlier_note_results_in_the_same_sentence(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "All")
    notes = [r for r in controller.search_results if r.match_kind == "note_text"]
    assert len(notes) >= 2
    assert controller.current_note_ordinal(notes[0]) == 0
    assert controller.current_note_ordinal(notes[1]) == 1


def test_n_moves_the_orange_between_two_matching_notes_of_one_sentence(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "Notes")
    card = window.sentence_cards[0]
    labels = card.notes_panel.note_labels
    note_hits = [
        i
        for i, r in enumerate(controller.search_results)
        if r.match_kind == "note_text"
    ]
    _make_current(window, controller, note_hits[0])
    assert _orange_notes(card) == [labels[0]]
    _make_current(window, controller, note_hits[1])
    assert _orange_notes(card) == [labels[1]]


def test_reapply_search_after_edit_keeps_the_current_mark(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "ModE text")
    card = window.sentence_cards[0]
    _make_current(window, controller, 0)
    card.translation_edit.setExtraSelections([])
    card.reapply_search()
    assert len(_orange_mode(card)) == 1


def test_note_rebuild_through_real_reapply_search_keeps_the_orange_mark(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "Notes")
    card = window.sentence_cards[0]
    _make_current(window, controller, _index_of(controller, "note_text", 1))
    assert _orange_notes(card) == [card.notes_panel.note_labels[1]]
    card.notes_panel.update_notes()
    assert _orange_notes(card) == [card.notes_panel.note_labels[1]]


def test_note_rebuild_does_not_highlight_notes_outside_the_search_scope(
    qtbot, window, current_project
):
    _search(window, "cyning", "ModE text")
    card = window.sentence_cards[0]
    card.notes_panel.update_notes()
    for label in card.notes_panel.note_labels:
        assert "background-color: yellow" not in label.text()
        assert ORANGE_NOTE not in label.text()


def test_no_current_match_is_painted_without_results(qtbot, window, current_project):
    _search(window, "zzzz", "All")
    for card in window.sentence_cards:
        assert _orange_oe(card) == []
        assert _orange_mode(card) == []
        assert _orange_notes(card) == []


def test_stale_oe_current_result_paints_nothing_and_does_not_raise(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "OE Text")
    card = window.sentence_cards[0]
    stale = controller.search_results[0]
    stale = type(stale)(
        chapter_id=stale.chapter_id,
        section_id=stale.section_id,
        sentence_id=stale.sentence_id,
        match_kind="oe_surface",
        token_id=-1,
    )
    card.highlight_search("cyning", SearchScope.OE_TEXT, None, set(), current=stale)
    assert _orange_oe(card) == []


@pytest.fixture
def stops_project(db_session, window):
    """Six sentences hold ``king`` in ModE; the first holds it three times."""
    session = window.app_context.session
    project = Project(name="Stops Project")
    session.add(project)
    session.flush()
    chapter = Chapter(project_id=project.id, number=1)
    session.add(chapter)
    session.flush()
    section = Section(chapter_id=chapter.id, number=1)
    session.add(section)
    session.flush()
    paragraph = Paragraph(section_id=section.id, order=1)
    session.add(paragraph)
    session.flush()
    texts = ["king king king"] + ["a king here"] * 5
    sentences = []
    for order, text in enumerate(texts, start=1):
        sentence = Sentence.create(
            project_id=project.id,
            paragraph_id=paragraph.id,
            display_order=order,
            text_oe=f"Se cyning {order}.",
            session=session,
        )
        sentence.text_modern = text
        sentences.append(sentence)
    session.add_all(sentences)
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.load_project(db_project)
    return db_project


def test_counter_denominator_counts_results_not_occurrences(
    qtbot, window, stops_project
):
    controller = _search(window, "king", "ModE text")
    assert len(controller.search_results) == 6
    assert window.search_counter_label.text() == "1 / 6"


def test_last_result_reads_n_of_n_then_wraps_to_one(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    for _ in range(5):
        controller.next_match()
    assert window.search_counter_label.text() == "6 / 6"
    controller.next_match()
    assert window.search_counter_label.text() == "1 / 6"


def test_next_match_from_last_wraps_and_shows_message(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    for _ in range(5):
        controller.next_match()
    window.statusBar().clearMessage()
    controller.next_match()
    assert window.statusBar().currentMessage() == "Wrapped to first match"


def test_prev_match_from_first_wraps_and_shows_message(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    window.statusBar().clearMessage()
    controller.prev_match()
    assert window.search_counter_label.text() == "6 / 6"
    assert window.statusBar().currentMessage() == "Wrapped to last match"


def test_single_result_next_match_shows_no_message(qtbot, window, current_project):
    controller = _search(window, "rad", "OE Text")
    assert len(controller.search_results) == 1
    window.statusBar().clearMessage()
    controller.next_match()
    controller.prev_match()
    assert window.statusBar().currentMessage() == ""


def test_no_results_next_match_does_nothing(qtbot, window, stops_project):
    controller = _search(window, "zzzz", "ModE text")
    window.statusBar().clearMessage()
    controller.next_match()
    controller.prev_match()
    assert window.search_counter_label.text() == "0 / 0"
    assert window.statusBar().currentMessage() == ""


def test_wrap_with_missing_card_shows_no_message(
    qtbot, window, stops_project, monkeypatch
):
    controller = _search(window, "king", "ModE text")
    window.statusBar().clearMessage()
    monkeypatch.setattr(controller, "_show_result", lambda result: None)
    controller.prev_match()
    assert window.statusBar().currentMessage() == ""


def test_next_match_moves_the_orange_mark_to_the_next_card(
    qtbot, window, current_project
):
    controller = _search(window, "cyning", "ModE text")
    cards = window.sentence_cards
    controller.focus_first_match()
    assert len(_orange_mode(cards[0])) == 1
    assert _orange_mode(cards[1]) == []
    controller.next_match()
    assert _orange_mode(cards[0]) == []
    assert len(_orange_mode(cards[1])) == 1


def _refresh(window, controller, **kwargs):
    """Re-run the active search the way a workspace reload does."""
    controller.perform_search(
        window.search_input.text(),
        window.search_scope,
        keep_current=True,
        **kwargs,
    )


def test_reload_keeps_current_match_when_it_still_exists(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    for _ in range(3):
        controller.next_match()
    before = controller.current_result()
    _refresh(window, controller)
    assert controller.current_match_index == 3
    assert controller.current_result() == before
    assert window.search_counter_label.text() == "4 / 6"


def test_reload_uses_the_result_now_at_the_old_index_when_match_is_gone(
    qtbot, window, stops_project
):
    controller = _search(window, "king", "ModE text")
    for _ in range(2):
        controller.next_match()
    gone = controller.current_result()
    sentence = window.app_context.session.get(Sentence, gone.sentence_id)
    sentence.text_modern = "nothing"
    window.app_context.session.commit()
    _refresh(window, controller)
    assert len(controller.search_results) == 5
    assert controller.current_match_index == 2
    assert controller.current_result().sentence_id != gone.sentence_id


def test_reload_past_the_end_selects_the_last_result(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    for _ in range(5):
        controller.next_match()
    sentence = window.app_context.session.get(
        Sentence, controller.current_result().sentence_id
    )
    sentence.text_modern = "nothing"
    window.app_context.session.commit()
    _refresh(window, controller)
    assert len(controller.search_results) == 5
    assert controller.current_match_index == 4


def test_typing_a_new_query_or_changing_scope_starts_at_match_one(
    qtbot, window, stops_project
):
    controller = _search(window, "king", "ModE text")
    for _ in range(3):
        controller.next_match()
    controller.perform_search("king", SearchScope.MODERN_ENGLISH_TEXT)
    assert controller.current_match_index == 0
    for _ in range(3):
        controller.next_match()
    controller.perform_search(
        "a king", SearchScope.MODERN_ENGLISH_TEXT, keep_current=True
    )
    assert controller.current_match_index == 0
    for _ in range(3):
        controller.next_match()
    controller.perform_search("a king", SearchScope.ALL, keep_current=True)
    assert controller.current_match_index == 0


def test_project_switch_resets_to_match_one(qtbot, window, stops_project):
    controller = _search(window, "king", "ModE text")
    for _ in range(3):
        controller.next_match()
    pattern, scope, project_id = controller._last_search_key
    controller._last_search_key = (pattern, scope, project_id + 1000)
    _refresh(window, controller)
    assert controller.current_match_index == 0


def test_workspace_load_of_another_project_resets_to_match_one(
    qtbot, window, stops_project, current_project
):
    controller = _search(window, "king", "ModE text")
    window.load_project(stops_project)
    controller = _search(window, "king", "ModE text")
    for _ in range(3):
        controller.next_match()
    window.project_ui.load(current_project, clear_search=False)
    assert controller.current_match_index == 0


def test_reload_does_not_scroll_or_move_focus(
    qtbot, window, stops_project, monkeypatch
):
    controller = _search(window, "king", "ModE text")
    controller.next_match()
    calls = []
    monkeypatch.setattr(controller, "_show_result", lambda r: calls.append(r))
    monkeypatch.setattr(controller, "focus_current_match", lambda: calls.append(1))
    focus = QApplication.focusWidget()
    _refresh(window, controller)
    assert calls == []
    assert QApplication.focusWidget() is focus


def test_refresh_after_a_project_switch_keeps_the_current_match(
    qtbot, window, stops_project, current_project
):
    controller = _search(window, "cyning", "OE Text")
    window.project_ui.load(stops_project, clear_search=False)
    controller.current_match_index = 1
    window.project_ui.refresh()
    assert controller.current_match_index == 1


@pytest.fixture
def crossing_project(db_session, window):
    """Create three one-section chapters of 40, 8 and 40 noted sentences."""
    session = window.app_context.session
    project = Project(name="Crossing Project")
    session.add(project)
    session.flush()
    chapters = [Chapter(project_id=project.id, number=n) for n in (1, 2, 3)]
    session.add_all(chapters)
    session.flush()
    sections = [Section(chapter_id=c.id, number=1) for c in chapters]
    session.add_all(sections)
    session.flush()
    paragraphs = [Paragraph(section_id=s.id, order=1) for s in sections]
    session.add_all(paragraphs)
    session.flush()
    order = 1
    for paragraph, count in zip(paragraphs, (40, 8, 40), strict=True):
        for _ in range(count):
            sentence = Sentence.create(
                project_id=project.id,
                paragraph_id=paragraph.id,
                display_order=order,
                text_oe=f"Se hund rad ofer þone wudu {order}.",
                session=session,
            )
            sentence.text_modern = (
                f"The dog rode over the wood and the king sat {order}"
            )
            Note.create(
                sentence_id=sentence.id,
                note_text_md=f"Note {order} on the dog and the wood.",
                note_type="sentence",
                session=session,
            )
            order += 1
    session.commit()
    db_project = session.get(Project, project.id)
    assert db_project is not None
    window.resize(1280, 720)
    window.load_project(db_project)
    return db_project


def _wait_until_still(scroller, window) -> None:
    """
    Wait until no reveal is pending and the main column has stopped moving.

    Polls with ``QTest.qWait``, which (unlike ``qtbot.wait``'s nested loop)
    also runs deferred deletes, as the application's own event loop does:
    the cards ``load_section`` removed are really deleted. The layout counts
    as still once the content height, scrollbar range and value read the same
    on 4 consecutive samples 50 ms apart.
    """
    column = window.main_column
    bar = column.verticalScrollBar()
    samples: list[tuple[int, int, int]] = []
    for _ in range(60):
        QTest.qWait(50)
        if scroller.pending:
            samples.clear()
            continue
        samples.append((column.widget().height(), bar.maximum(), bar.value()))
        if len(samples) >= 4 and len(set(samples[-4:])) == 1:
            return
    pytest.fail("the reveal did not finish and settle within 3 s")


def _match_offset_in_viewport(window, result, pattern: str) -> tuple[int, int, int]:
    """
    Measure a ModE or note match independently of the scroller.

    Returns the match's top relative to the viewport top, its height and the
    viewport height. A ModE match is its line in the translation box; a note
    match is its (short) note label.
    """
    card = window.project_ui.find_sentence_card(result.sentence_id)
    assert card is not None
    content = window.main_column.widget()
    if result.match_kind == "note_text":
        label = card.notes_panel.matching_labels(pattern)[0]
        top = label.mapTo(content, QPoint(0, 0)).y()
        height = label.height()
    else:
        box = card.translation_edit
        hit = box.document().find(pattern)
        assert not hit.isNull()
        cursor = QTextCursor(hit)
        cursor.setPosition(hit.selectionStart())
        local = box.cursorRect(cursor)
        top = box.viewport().mapTo(content, local.topLeft()).y()
        height = local.height()
    value = window.main_column.verticalScrollBar().value()
    return top - value, height, window.main_column.viewport().height()


@pytest.mark.parametrize(
    ("scope", "pattern"), [("ModE text", "king"), ("Notes", "dog")]
)
@pytest.mark.parametrize("start", [39, 47, 87])
def test_next_match_across_short_section_ends_with_match_in_viewport(
    qtbot, window, crossing_project, start, scope, pattern
):
    _activate(qtbot, window)
    controller = window.search_controller
    scroller = controller.match_scroller
    window.set_search_scope(SearchScope.from_label(scope))
    window.search_input.setText(pattern)
    assert len(controller.search_results) == 88
    controller.current_match_index = start
    controller.focus_current_match()
    _wait_until_still(scroller, window)
    controller.next_match()
    _wait_until_still(scroller, window)
    result = controller.current_result()
    assert result is controller.search_results[(start + 1) % 88]
    offset, height, viewport_height = _match_offset_in_viewport(window, result, pattern)
    assert 0 <= offset, (offset, viewport_height)
    assert offset + height <= viewport_height, (offset, viewport_height)


@pytest.fixture
def scroll_spies(window, monkeypatch):
    """Record scroller reveals."""
    controller = window.search_controller
    calls: dict[str, list] = {"reveal": []}
    reveal = controller.match_scroller.reveal

    def reveal_spy(result, pattern, note_ordinal=0):
        calls["reveal"].append((result, pattern, note_ordinal))
        return reveal(result, pattern, note_ordinal)

    monkeypatch.setattr(controller.match_scroller, "reveal", reveal_spy)
    return calls


def test_typing_reveal_enter_ctrl_g_and_n_all_use_the_scroller(
    qtbot, window, search_project, scroll_spies
):
    controller = window.search_controller
    window.set_search_scope(SearchScope.ALL)
    window.search_input.setText("helm")
    expected = []
    for action in (
        controller.reveal_current_match,
        controller.focus_current_match,
        controller.focus_first_match,
        controller.next_match,
        controller.prev_match,
    ):
        action()
        result = controller.current_result()
        ordinal = (
            controller.current_note_ordinal(result)
            if result.match_kind == "note_text"
            else 0
        )
        expected.append((result, "helm", ordinal))
    assert scroll_spies["reveal"] == expected


def test_clear_search_and_empty_box_restore_the_origin_through_the_scroller(
    qtbot, window, search_project, scroll_spies, monkeypatch
):
    scroller = window.search_controller.match_scroller
    restores = []
    reveal_sentence = scroller.reveal_sentence
    monkeypatch.setattr(
        scroller,
        "reveal_sentence",
        lambda sid: (restores.append(sid), reveal_sentence(sid)),
    )
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_input.setText("")
    assert len(restores) == 1
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_controller.clear_search(restore_origin_focus=True)
    assert len(restores) == 2


@pytest.mark.parametrize("how", ["clear", "escape", "empty_box"])
@pytest.mark.parametrize("focused", [True, False])
def test_leaving_search_returns_the_origin_sentence_to_view(
    qtbot, window, crossing_project, how, focused
):
    _activate(qtbot, window)
    controller = window.search_controller
    scroller = controller.match_scroller
    origin = window.project_ui.find_sentence_card(
        window.project_ui.sentence_cards[34].sentence.id
    )
    assert origin is not None
    # Scrolling alone must be enough: the sentence in view is the origin even
    # when no card has focus (the section's first card is then the "selected"
    # one, which is what the first fix wrongly returned to).
    if focused:
        origin.focus_translation()
    content = window.main_column.widget()
    window.main_column.verticalScrollBar().setValue(
        origin.mapTo(content, QPoint(0, 0)).y() - 40
    )
    QTest.qWait(100)
    window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)
    window.search_input.setText("king")
    # Cross into another chapter, so the section is reloaded.
    controller.current_match_index = 60
    if how == "empty_box":
        controller.reveal_current_match()
    else:
        controller.focus_current_match()
    _wait_until_still(scroller, window)
    if how == "empty_box":
        window.search_input.setText("")
    else:
        controller.clear_search(restore_origin_focus=True)
    _wait_until_still(scroller, window)
    card = window.project_ui.find_sentence_card(origin.sentence.id)
    assert card is not None

    def top_in_viewport() -> int:
        value = window.main_column.verticalScrollBar().value()
        return card.mapTo(content, QPoint(0, 0)).y() - value

    def in_view() -> bool:
        top = top_in_viewport()
        return (
            0 <= top and top + card.height() <= window.main_column.viewport().height()
        )

    # The origin is restored by a queued callback that can land after the
    # layout reads as still on a slow runner, so poll for the outcome.
    for _ in range(60):
        if in_view():
            break
        QTest.qWait(50)
    top = top_in_viewport()
    assert 0 <= top
    assert top + card.height() <= window.main_column.viewport().height()


def test_failed_navigation_cancels_the_pending_reveal(qtbot, window, search_project):
    controller = window.search_controller
    window.set_search_scope(SearchScope.ALL)
    window.search_input.setText("helm")
    controller.focus_current_match()
    assert controller.match_scroller.pending
    stale = SearchResult(
        chapter_id=-1, section_id=-1, sentence_id=-1, match_kind="mode_text"
    )
    assert controller._show_result(stale) is None
    assert not controller.match_scroller.pending


def _invalid_background(window):
    """Return the search input's rendered background (left padding pixel)."""
    window.show()
    return _pixel(window.search_input, 3, window.search_input.height() // 2)


def test_no_match_marks_search_input_invalid_without_stylesheet(window):
    controller = window.search_controller
    window.search_input.setText("zzzz")
    controller.search_results = []
    controller._update_search_ui()
    assert window.search_input.property("invalid") == "true"
    assert window.search_input.styleSheet() == ""


def test_invalid_clears_on_match_empty_text_and_clear(window):
    controller = window.search_controller
    window.search_input.setText("zzzz")
    controller.search_results = []
    controller._update_search_ui()
    controller.search_results = [MagicMock()]
    controller._update_search_ui()
    assert not window.search_input.property("invalid")
    controller.search_results = []
    controller._update_search_ui()
    assert window.search_input.property("invalid") == "true"
    window.search_input.blockSignals(True)
    window.search_input.clear()
    window.search_input.blockSignals(False)
    controller._update_search_ui()
    assert not window.search_input.property("invalid")
    window.search_input.setText("zzzz")
    controller._update_search_ui()
    assert window.search_input.property("invalid") == "true"
    controller.clear_search()
    assert not window.search_input.property("invalid")
    assert window.search_input.styleSheet() == ""


def _window_pixels(window):
    """Grab the whole window and return (image, search input rect in it)."""
    window.show()
    edit = window.search_input
    top_left = edit.mapTo(window, QPoint(0, 0))
    return window.grab().toImage(), top_left, edit


def _real_background_and_text(window):
    """
    Return the really rendered input background and text pixel colors.

    The background is sampled in the text area, right of the glyphs; the text
    color is the pixel farthest in luminance from that background.
    """
    image, origin, edit = _window_pixels(window)
    y = origin.y() + edit.height() // 2
    bg = image.pixelColor(origin.x() + edit.width() - 40, y)
    best, best_ratio = bg, 1.0
    for yy in range(origin.y() + 4, origin.y() + edit.height() - 4):
        for xx in range(origin.x() + 8, origin.x() + 60):
            px = image.pixelColor(xx, yy)
            ratio = contrast_ratio(bg, px)
            if ratio > best_ratio:
                best, best_ratio = px, ratio
    return bg, best


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_invalid_background_keeps_text_contrast(window, theme):
    """The real rendered invalid background stays AA readable and differs."""
    apply_theme(theme)
    edit = window.search_input
    window.search_controller.search_results = []
    edit.setText("zzzz")
    window.search_controller._update_search_ui()
    set_style_property(edit, "invalid", None)
    normal_bg, _ = _real_background_and_text(window)
    window.search_controller._update_search_ui()
    invalid_bg, text = _real_background_and_text(window)
    assert invalid_bg.getRgb() != normal_bg.getRgb()
    assert contrast_ratio(invalid_bg, text) >= 4.5


def test_invalid_background_follows_theme_switch(window):
    edit = window.search_input
    window.search_controller.search_results = []
    edit.setText("zzzz")
    window.search_controller._update_search_ui()
    apply_theme("dark")
    dark = _invalid_background(window).getRgb()
    apply_theme("light")
    light = _invalid_background(window).getRgb()
    assert dark != light


def test_search_scope_property_follows_the_widget(window):
    window.set_search_scope(SearchScope.NOTES)
    assert window.search_scope is SearchScope.NOTES


def test_models_still_receive_label_strings(window, search_project):
    with patch.object(
        Project, "search_matches", autospec=True, side_effect=Project.search_matches
    ) as spy:
        _search(window, "cyn", "All")
    assert spy.call_args.args[-1] == "All"


def test_normalized_oe_query_by_enum():
    assert normalized_oe_query("Cyning", SearchScope.OE_TEXT) == "cyning"
    assert normalized_oe_query("Cyning", SearchScope.MODERN_ENGLISH_TEXT) is None
