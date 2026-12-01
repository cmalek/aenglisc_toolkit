"""Unit tests for project search behavior."""

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.ui.main_window import MainWindow
from oeapp.ui.search_controller import SearchController
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QPushButton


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
        commit=False,
        session=session,
    )
    s1.text_modern = "The king rode."

    s2 = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph1.id,
        display_order=2,
        text_oe="Þæt scip seglode.",
        commit=False,
        session=session,
    )
    s2.text_modern = "The ship sailed."

    s3 = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraph2.id,
        display_order=3,
        text_oe="Se helm wearð.",
        commit=False,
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
        commit=False,
        session=session,
    )
    Note.create(
        sentence_id=s3.id,
        note_text_md="Navigator note: helm marker",
        note_type="sentence",
        commit=False,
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
        commit=False,
        session=session,
    )
    first.text_modern = "The king rode."
    for i in range(40):
        sentence = Sentence.create(
            project_id=project.id,
            paragraph_id=paragraphs[1].id,
            display_order=2 + i,
            text_oe=f"Se hund {i} rad.",
            commit=False,
            session=session,
        )
        sentence.text_modern = "Needle row" if i == 39 else f"Row {i}"
    other = Sentence.create(
        project_id=project.id,
        paragraph_id=paragraphs[2].id,
        display_order=42,
        text_oe="Se helm wearð.",
        commit=False,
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
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Needle")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: (
            window.chapter_combo.currentData() == many_sentence_project.chapters[1].id
        )
    )
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000
    )
    assert window.main_column.verticalScrollBar().value() > 0


def test_show_result_scroll_survives_section_reload(
    qtbot, window, many_sentence_project
):
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Needle")
    result = window.search_controller.search_results[0]
    assert window.search_controller._show_result(result) is not None
    window.project_ui.load_section(window.section_combo.currentData())
    qtbot.waitUntil(
        lambda: _card_fully_visible(
            window, window.project_ui.find_sentence_card(result.sentence_id)
        ),
        timeout=3000,
    )
    assert window.main_column.verticalScrollBar().value() > 0


def test_show_result_does_not_move_focus(qtbot, window, many_sentence_project):
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Needle")
    window.search_input.setFocus()
    window.search_controller._show_result(window.search_controller.search_results[0])
    assert window.focusWidget() is window.search_input


def _activate(qtbot, window) -> None:
    """Make ``window`` the active window (call after project fixtures load)."""
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow, timeout=2000)


def _type_remote_match(window) -> None:
    """Type a query whose first match is in another chapter; require it armed."""
    window.search_scope_combo.setCurrentText("ModE text")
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
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setFocus()
    window.search_input.setText("Needle")
    qtbot.waitUntil(
        lambda: (
            window.chapter_combo.currentData() == many_sentence_project.chapters[1].id
        )
    )
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000
    )
    assert window.focusWidget() is window.search_input


def test_typing_scrolls_same_section_match_into_view(
    qtbot, window, many_sentence_project
):
    window.chapter_combo.setCurrentIndex(1)
    _activate(qtbot, window)  # a section load deactivates the offscreen window
    window.main_column.verticalScrollBar().setValue(0)
    window.search_scope_combo.setCurrentText("ModE text")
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
    window.search_scope_combo.setCurrentText("OE Text")
    window.search_input.setText("Helm showed")
    window.search_scope_combo.setCurrentText("ModE text")
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[1].id
    )


def test_fast_typing_reveals_once(qtbot, window, search_project, show_spy):
    _activate(qtbot, window)
    window.search_scope_combo.setCurrentText("ModE text")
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
    window.chapter_combo.setCurrentIndex(1)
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
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setFocus()
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[1].id
    )


def test_emptying_box_returns_view_without_taking_focus(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_input.setText("")
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[0].id
    )
    assert (
        window.section_combo.currentData() == search_project.chapters[0].sections[0].id
    )
    assert window.focusWidget() is window.search_input
    assert controller._search_origin is None


def test_next_query_after_restore_captures_real_origin(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    window.search_input.setText("")
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[0].id
    )
    window.search_scope_combo.setCurrentText("OE Text")
    window.search_input.setText("cyning")
    assert controller._search_origin[0] == search_project.chapters[0].id


def test_emptying_box_does_not_navigate_when_no_reveal_moved_the_view(
    qtbot, window, search_project, monkeypatch
):
    _activate(qtbot, window)
    window.search_scope_combo.setCurrentText("OE Text")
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
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Needle")
    qtbot.waitUntil(
        lambda: (
            window.chapter_combo.currentData() == many_sentence_project.chapters[1].id
        )
    )
    window.chapter_combo.setCurrentIndex(2)
    window.search_input.setText("")
    _settle(qtbot)
    assert window.chapter_combo.currentData() == many_sentence_project.chapters[2].id


def test_stale_reveal_state_does_not_undo_a_manual_section_change(
    qtbot, window, many_sentence_project
):
    chapters = many_sentence_project.chapters
    window.search_scope_combo.setCurrentText("ModE text")
    _activate(qtbot, window)
    window.search_input.setText("Needle")
    qtbot.waitUntil(lambda: window.chapter_combo.currentData() == chapters[1].id)
    _activate(qtbot, window)
    window.search_input.setText("king")
    qtbot.waitUntil(lambda: window.chapter_combo.currentData() == chapters[0].id)
    window.search_input.setText("")
    window.search_input.setText("king")
    _settle(qtbot)
    window.chapter_combo.setCurrentIndex(1)
    window.search_input.setText("")
    _settle(qtbot)
    assert window.chapter_combo.currentData() == chapters[1].id


def test_enter_after_reveal_is_not_undone_by_emptying_the_box(
    qtbot, window, search_project
):
    _reveal_into_chapter_two(qtbot, window, search_project)
    qtbot.keyClick(window.search_input, Qt.Key.Key_Return)
    window.search_input.setText("")
    _settle(qtbot)
    assert window.chapter_combo.currentData() == search_project.chapters[1].id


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
                commit=False,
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
    window.search_scope_combo.setCurrentText("ModE text")
    origin_card = window.sentence_cards[0]
    origin_card.translation_edit.setFocus()
    _activate(qtbot, window)
    window.search_input.setFocus()
    window.search_input.setText("Needle")
    sections = two_long_sections_project.chapters[0].sections
    qtbot.waitUntil(lambda: window.section_combo.currentData() == sections[1].id)
    qtbot.waitUntil(
        lambda: window.main_column.verticalScrollBar().value() > 0, timeout=3000
    )
    if exit_via == "escape":
        qtbot.keyClick(window.search_input, Qt.Key.Key_Escape)
    elif exit_via == "clear_button":
        qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    else:
        window.search_input.setText("")
    qtbot.waitUntil(lambda: window.section_combo.currentData() == sections[0].id)
    qtbot.waitUntil(
        lambda: _card_fully_visible(window, window.sentence_cards[0]), timeout=3000
    )


def test_clear_button_clears_reveal_state(qtbot, window, search_project):
    controller = window.search_controller
    _reveal_into_chapter_two(qtbot, window, search_project)
    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[0].id
    )
    assert controller._revealed_section_id is None


def test_enter_focuses_current_match(qtbot, window, search_project):
    controller = window.search_controller
    window.search_scope_combo.setCurrentText("All")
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
    assert isinstance(window.search_clear_button, QPushButton)
    assert isinstance(window.search_scope_combo, QComboBox)


def test_search_oe_uses_normalized_token_and_root_matching(
    qtbot, window, search_project
):
    """OE search should normalize the term and match token/root normalized fields."""
    window.search_scope_combo.setCurrentText("OE Text")
    window.search_input.setText("CY-N")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    assert "1 /" in window.search_counter_label.text()
    first_card = window.sentence_cards[0]
    assert len(first_card.oe_text_edit.extraSelections()) > 0


def test_mode_scope_only_searches_modern_english(qtbot, window, search_project):
    """ModE scope should not include normalized OE matches."""
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("cyning")
    qtbot.waitUntil(lambda: window.search_counter_label.text() == "0 / 0")

    assert window.search_counter_label.text() == "0 / 0"


def test_notes_scope_combines_notes_and_normalized_oe(qtbot, window, search_project):
    """Notes scope should include note text and normalized OE matches."""
    window.search_scope_combo.setCurrentText("Notes")
    window.search_input.setText("cyn")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    current, total = [
        int(part.strip()) for part in window.search_counter_label.text().split("/")
    ]
    assert current == 1
    assert total >= 2


def test_all_scope_combines_oe_mode_and_notes(qtbot, window, search_project):
    """All scope should combine all matching channels."""
    window.search_scope_combo.setCurrentText("All")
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
    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")

    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[1].id
    )

    assert window.chapter_combo.currentData() == search_project.chapters[1].id
    assert (
        window.section_combo.currentData() == search_project.chapters[1].sections[0].id
    )
    target_card = window.sentence_cards[0]
    assert target_card.sentence.display_order == 3
    assert window.focusWidget() == target_card.translation_edit


def test_clear_restores_origin_mode_focus(qtbot, window, search_project):
    """Clear should exit search mode and return focus to origin ModE textbox."""
    origin_card = window.sentence_cards[0]
    origin_card.translation_edit.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() == origin_card.translation_edit)

    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[1].id
    )

    qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[0].id
    )

    assert window.chapter_combo.currentData() == search_project.chapters[0].id
    assert (
        window.section_combo.currentData() == search_project.chapters[0].sections[0].id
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

    window.search_scope_combo.setCurrentText("ModE text")
    window.search_input.setText("Helm showed")
    qtbot.waitUntil(lambda: window.search_counter_label.text() != "0 / 0")
    window.search_controller.focus_first_match()
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[1].id
    )

    window.search_input.setFocus()
    qtbot.keyClick(window.search_input, Qt.Key.Key_Escape)
    qtbot.waitUntil(
        lambda: window.chapter_combo.currentData() == search_project.chapters[0].id
    )

    assert window.chapter_combo.currentData() == search_project.chapters[0].id
    assert (
        window.section_combo.currentData() == search_project.chapters[0].sections[0].id
    )
    restored_card = window.sentence_cards[0]
    assert restored_card.sentence.display_order == 1
    assert window.focusWidget() == restored_card.translation_edit
