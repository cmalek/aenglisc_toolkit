import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.chapter import Chapter
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.services.pdf_engine import PDFEngineError
from oeapp.ui.full_translation.chapter_text_edit import ChapterTextEdit
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from oeapp.ui.full_translation_window import FullTranslationWindow
from oeapp.ui.highlight_layers import (
    SPAN_STYLE,
    HighlightLayer,
    HighlightLayers,
)
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.pdf_export_job import PdfExportJob
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    apply_theme,
    contrast_ratio,
    theme,
)
from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QTextCursor
from PySide6.QtWidgets import QScrollBar, QSplitter

#: The settings key the Notes section saves its state under.
NOTES_KEY = "full_translation/notes_expanded"


def make_full_window(mock_main_window, text="First sentence. Second sentence."):
    """Build a FullTranslationWindow over a fresh two-sentence project."""
    QSettings().remove(NOTES_KEY)
    session = get_runtime_session()
    project = Project.create(name="Test Project", text=text, session=session)
    get_runtime_session().commit()  # setup: models flush, the test commits
    return FullTranslationWindow(project, mock_main_window)


@pytest.fixture
def full_window(qapp, db_session, mock_main_window):
    """Fixture to create a FullTranslationWindow instance."""
    return make_full_window(mock_main_window)


def _shown(qtbot, window, size=(1200, 800)):
    """Show a window at a size and let its chapters build."""
    qtbot.addWidget(window)
    window.resize(*size)
    window.show()
    qtbot.wait(60)
    return window


def _add_note(session, sentence, first, last, text):
    """Save a note over tokens ``first``..``last`` (indexes) of a sentence."""
    note = Note(
        sentence_id=sentence.id,
        start_token=sentence.tokens[first].id,
        end_token=sentence.tokens[last].id,
        note_text_md=text,
    )
    note.save()
    get_runtime_session().commit()  # setup: models flush, the test commits
    session.refresh(sentence)
    return note


def _notes_window(
    session, mock_main_window, text="One two three. Four five six.", late_note=False
):
    """Build a window over a project with three notes (one is a one-token note)."""
    QSettings().remove(NOTES_KEY)
    project = Project.create(name="Notes", text=text, session=get_runtime_session())
    get_runtime_session().commit()  # setup: models flush, the test commits
    first, second = project.sentences[0], project.sentences[1]
    _add_note(session, first, 0, 0, "Alpha note")
    _add_note(session, first, 1, 2, "Beta note")
    _add_note(session, second, 0, 0, "Gamma note")
    if late_note:
        _add_note(session, project.sentences[-1], 0, 0, "Late note")
    return FullTranslationWindow(project, mock_main_window)


def _edit(window, sentence):
    """Return the chapter editor that shows a sentence."""
    edit = window.chapter_stack.edit_for_sentence(sentence.id)
    assert edit is not None
    return edit


def _point_at(edit, position, dx=2):
    cursor = QTextCursor(edit.document())
    cursor.setPosition(position)
    rect = edit.cursorRect(cursor)
    return QPoint(rect.left() + dx, rect.center().y())


def _token_point(window, sentence, index):
    token = sentence.sorted_tokens[0][index]
    edit = _edit(window, sentence)
    return token, edit, _point_at(edit, edit.token_to_position[token.id][0])


def _click_token(qtbot, window, sentence, index=0):
    token, edit, point = _token_point(window, sentence, index)
    qtbot.mouseClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
    return token, edit


def _pill_point(edit, number):
    for start, end, label in edit.position_map.badges:
        if edit.position_map.note_at(start) == number:
            box = NoteBadge.pill_rect(edit, start, end, label)
            return box.center().toPoint()
    raise AssertionError(f"no pill for note {number}")


def _stub_async_pdf_export(
    monkeypatch: pytest.MonkeyPatch, *, opened: bool
) -> tuple[str, list[tuple[int, Path]], list[object], list[str]]:
    """Stub the file dialog, LaTeX prepare, and QProcess start."""
    selected_path = "/tmp/test-full-translation.pdf"
    calls: list[tuple[int, Path]] = []
    jobs: list[object] = []
    open_calls: list[str] = []

    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (selected_path, "PDF Files (*.pdf)"),
    )

    def fake_prepare(
        self: object, project_id: int, output_path: Path
    ) -> tuple[Path, Path]:
        calls.append((project_id, output_path))
        return Path("/tmp/pdf-work"), Path("/tmp/pdf-work/full_translation.tex")

    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.FullTranslationPDFExporter.prepare_side_by_side_tex",
        fake_prepare,
    )
    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.tectonic_compile_command",
        lambda tex_path, work_dir: ["/usr/bin/true", str(tex_path)],
    )
    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.FullTranslationPDFExporter.finalize_side_by_side_pdf",
        lambda self, *args, **kwargs: True,
    )

    def fake_start(self: object, program: str, arguments: list[str]) -> None:
        jobs.append(self)

    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.PdfExportJob.start",
        fake_start,
    )
    monkeypatch.setattr(
        "oeapp.ui.full_translation_window.QDesktopServices.openUrl",
        lambda url: open_calls.append(url.toLocalFile()) or opened,
    )
    return selected_path, calls, jobs, open_calls


def test_full_window_receives_theme_changes(
    qapp, db_session, mock_main_window, monkeypatch
):
    """The window joins Theme.changed through ThemedWidgetMixin."""
    seen = []
    # Patch before construction so the connection binds the spy.
    monkeypatch.setattr(
        FullTranslationWindow,
        "on_theme_changed",
        lambda self, palette: seen.append(palette),
    )
    window = make_full_window(mock_main_window)
    try:
        apply_theme("dark")
        apply_theme("light")
        assert seen[-1] is LIGHT_PALETTE
    finally:
        apply_theme("dark")
        window.close()


class TestFullTranslationWindow:
    def test_initialization(self, full_window):
        """The window has the new parts and none of the old ones."""
        assert "Full Translation - Test Project" in full_window.windowTitle()
        assert full_window.chapter_stack is not None
        assert full_window.toolbar is not None
        assert full_window.header is not None
        assert full_window.details_dock is not None
        assert full_window.token_details_sidebar is full_window.details_dock.sidebar
        assert full_window.view_mode is ViewMode.SIDE_BY_SIDE
        for gone in ("oe_edit", "mode_edit", "splitter", "notes_area", "source_banner"):
            assert not hasattr(full_window, gone)

    def test_rendering_sentences(self, full_window):
        """Both columns are in the chapter's one document."""
        stack = full_window.chapter_stack
        text = stack.ensure_built(0).widget.toPlainText()
        assert "First sentence" in text
        assert "Second sentence" in text
        # Initially modern text is blank, shown as a placeholder.
        assert "[...]" in text

    def test_note_collection_and_numbering(self, db_session, mock_main_window):
        """Notes are collected and numbered across sentences, one row each."""
        window = _notes_window(db_session, mock_main_window)
        assert [number for number, _note in window.project_notes] == [1, 2, 3]
        assert sorted(window.notes_footer.note_widgets) == [1, 2, 3]
        assert window.notes_footer.note_widgets[2].note.note_text_md == "Beta note"

    def test_no_notes(self, db_session, mock_main_window):
        """A project without sentence notes has no Notes section to show."""
        window = make_full_window(mock_main_window)
        assert window.project_notes == []
        assert window.notes_section.isHidden()
        assert not window.toolbar.notes_btn.isEnabled()
        assert not window.toolbar.notes_badge.isVisibleTo(window.toolbar)

    def test_footer_initially_hidden_without_sentence_notes(
        self, db_session, mock_main_window
    ):
        """Project notes live in Project info, so the section stays hidden."""
        project = Project.create(
            name="Only Project Notes",
            text="Sentence one.",
            notes="A project note.",
            session=get_runtime_session(),
        )
        get_runtime_session().commit()  # setup: models flush, the test commits
        window = FullTranslationWindow(project, mock_main_window)
        assert window.notes_section.isHidden()
        assert not window.notes_footer.isVisible()

    def test_notes_button_is_left_of_word_details_button(self, full_window):
        """Notes precede Word details in the toolbar."""
        layout = full_window.toolbar.layout()
        notes = layout.indexOf(full_window.toolbar.notes_btn)
        details = layout.indexOf(full_window.toolbar.details_btn)
        assert 0 <= notes < details

    def test_export_button_uses_pdf_label(self, full_window):
        """The Full Translation toolbar export button should target PDF."""
        assert full_window.toolbar.export_btn.text() == "Export PDF"

    def test_export_pdf_invokes_pdf_exporter(self, full_window, monkeypatch):
        """Export action should prepare LaTeX and open the PDF after compile."""
        selected_path, calls, jobs, open_calls = _stub_async_pdf_export(
            monkeypatch, opened=True
        )

        full_window._export_pdf()
        jobs[0].finished.emit(False, 0, "", "")

        assert calls == [(full_window.project.id, Path(selected_path))]
        assert open_calls == [str(Path(selected_path).resolve())]
        full_window.main_window.messages.show_message.assert_called_once()
        full_window.main_window.messages.show_warning.assert_not_called()

    def test_export_pdf_warns_when_auto_open_fails(self, full_window, monkeypatch):
        """Successful export should warn if the PDF cannot be opened automatically."""
        selected_path, _calls, jobs, _open_calls = _stub_async_pdf_export(
            monkeypatch, opened=False
        )

        full_window._export_pdf()
        jobs[0].finished.emit(False, 0, "", "")

        full_window.main_window.messages.show_message.assert_called_once()
        full_window.main_window.messages.show_warning.assert_called_once()
        args, kwargs = full_window.main_window.messages.show_warning.call_args
        assert "could not be opened automatically" in args[0]
        assert selected_path in args[0]
        assert kwargs["title"] == "Open Exported PDF Failed"

    def test_export_pdf_failure_shows_detailed_error(self, full_window, monkeypatch):
        """A missing Tectonic binary should display the engine error."""
        selected_path = "/tmp/test-full-translation.pdf"

        monkeypatch.setattr(
            "oeapp.ui.full_translation_window.QFileDialog.getSaveFileName",
            lambda *args, **kwargs: (selected_path, "PDF Files (*.pdf)"),
        )
        monkeypatch.setattr(
            "oeapp.ui.full_translation_window.FullTranslationPDFExporter.prepare_side_by_side_tex",
            lambda self, project_id, output_path: (
                Path("/tmp/pdf-work"),
                Path("/tmp/pdf-work/full_translation.tex"),
            ),
        )

        def missing_binary(tex_path: Path, work_dir: Path) -> list[str]:
            raise PDFEngineError("Bundled Tectonic binary is missing.")

        monkeypatch.setattr(
            "oeapp.ui.full_translation_window.tectonic_compile_command",
            missing_binary,
        )
        open_url = MagicMock()
        monkeypatch.setattr(
            "oeapp.ui.full_translation_window.QDesktopServices.openUrl",
            open_url,
        )

        full_window._export_pdf()

        full_window.main_window.messages.show_error.assert_called_once()
        open_url.assert_not_called()
        args, kwargs = full_window.main_window.messages.show_error.call_args
        assert "Bundled Tectonic binary is missing." in args[0]
        assert kwargs["title"] == "PDF Export Failed"

    def test_close_stops_the_pdf_process(self, full_window, tmp_path: Path):
        """Closing the window kills Tectonic before the process object is destroyed."""
        job = PdfExportJob(full_window)
        full_window._pdf_job = job
        work = tmp_path / "pdf-work"
        work.mkdir()
        full_window._pdf_work_dir = work
        job.finished.connect(full_window._on_pdf_finished)
        job._process.start(sys.executable, ["-c", "import time; time.sleep(30)"])
        assert job._process.waitForStarted(3000)
        pid = job._process.processId()
        assert pid > 0
        full_window.close()
        assert not work.exists()
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


class TestReading:
    def test_window_has_one_scrollbar_and_no_splitter(self, qtbot, full_window):
        _shown(qtbot, full_window)
        assert not full_window.findChildren(QSplitter)
        stack = full_window.chapter_stack
        bars = [
            bar
            for bar in full_window.findChildren(QScrollBar)
            if bar.orientation() == Qt.Orientation.Vertical and bar.isVisible()
        ]
        assert bars == [stack.verticalScrollBar()]
        for slot in stack.chapters:
            if slot.widget is not None:
                policy = slot.widget.verticalScrollBarPolicy()
                assert policy == Qt.ScrollBarPolicy.ScrollBarAlwaysOff

    def test_mode_switch_rebuilds_and_keeps_selected_token(self, qtbot, full_window):
        _shown(qtbot, full_window)
        sentence = full_window.project.sentences[0]
        token, edit = _click_token(qtbot, full_window, sentence, 0)
        assert full_window.selection.token_id == token.id
        full_window.toolbar.mode_changed.emit(ViewMode.MODERN_ENGLISH)
        edit = _edit(full_window, sentence)
        assert full_window.view_mode is ViewMode.MODERN_ENGLISH
        assert full_window.toolbar.mode_switch_buttons[2].isChecked()
        assert "First sentence" not in edit.toPlainText()
        assert full_window.header.column_strip.labels[1].isHidden()
        full_window.set_view_mode(ViewMode.SIDE_BY_SIDE)
        edit = _edit(full_window, sentence)
        assert "First sentence" in edit.toPlainText()
        assert full_window.selection.token_id == token.id
        assert edit.decorations.pieces()
        assert full_window.toolbar.mode_switch_buttons[1].isChecked()

    def test_token_selection_tints_context_sentence_and_opens_dock(
        self, qtbot, full_window
    ):
        _shown(qtbot, full_window)
        assert full_window.details_dock.isHidden()
        sentence = full_window.project.sentences[0]
        token, edit = _click_token(qtbot, full_window, sentence, 0)
        assert not full_window.details_dock.isHidden()
        assert full_window.token_details_sidebar._current_token is token
        assert full_window.selection.context_sentence_id == sentence.id
        spans = sorted(edit.position_map.sentence_spans(sentence.id).values())
        painted = {
            (s.cursor.selectionStart(), s.cursor.selectionEnd())
            for s in edit.extraSelections()
        }
        assert set(spans) <= painted
        other = full_window.project.sentences[1]
        other_spans = edit.position_map.sentence_spans(other.id).values()
        assert not painted & set(other_spans)

    def test_double_click_navigates_main_window_to_the_sentence(
        self, qtbot, full_window, mock_main_window
    ):
        _shown(qtbot, full_window)
        sentence = full_window.project.sentences[1]
        card = MagicMock()
        card.sentence.id = sentence.id
        mock_main_window.sentence_cards = [card]
        mock_main_window.ensure_visible = MagicMock()
        _token, edit, point = _token_point(full_window, sentence, 0)
        qtbot.mouseDClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
        mock_main_window.ensure_visible.assert_called_once_with(card)
        assert mock_main_window.project_ui.selection.current is card
        card.focus_token_by_id.assert_called_once_with(None)

    def test_double_click_navigation_leaves_an_edit_in_progress_untouched(
        self, qtbot, full_window, mock_main_window
    ):
        _shown(qtbot, full_window)
        first, second = full_window.project.sentences
        editing = MagicMock()
        editing.sentence.id = first.id
        editing.oe_text_edit.in_edit_mode = True
        target = MagicMock()
        target.sentence.id = second.id
        target.oe_text_edit.in_edit_mode = False
        mock_main_window.sentence_cards = [editing, target]
        mock_main_window.ensure_visible = MagicMock()
        mock_main_window.load_section = MagicMock()
        mock_main_window.navigate_to_sentence = MagicMock()
        _token, edit, point = _token_point(full_window, second, 0)
        qtbot.mouseDClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
        assert mock_main_window.project_ui.selection.current is target
        target.focus_token_by_id.assert_called_once_with(None)
        mock_main_window.load_section.assert_not_called()
        mock_main_window.navigate_to_sentence.assert_not_called()
        assert editing.oe_text_edit.in_edit_mode is True

    def test_double_click_on_a_sentence_without_a_card_does_nothing(
        self, qtbot, full_window, mock_main_window
    ):
        _shown(qtbot, full_window)
        sentence = full_window.project.sentences[0]
        mock_main_window.sentence_cards = []
        mock_main_window.ensure_visible = MagicMock()
        _token, edit, point = _token_point(full_window, sentence, 0)
        qtbot.mouseDClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
        mock_main_window.ensure_visible.assert_not_called()
        assert mock_main_window.project_ui.selection.current is None

    def test_deselecting_keeps_the_dock_open_with_the_empty_state(
        self, qtbot, full_window
    ):
        _shown(qtbot, full_window)
        sentence = full_window.project.sentences[0]
        _token, edit = _click_token(qtbot, full_window, sentence, 0)
        assert not full_window.details_dock.isHidden()
        blank = QPoint(edit.viewport().width() - 3, edit.viewport().height() - 3)
        qtbot.mouseClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=blank)
        assert full_window.selection.token_id is None
        assert not full_window.details_dock.isHidden()
        assert full_window.token_details_sidebar._current_token is None

    def test_closing_the_dock_keeps_it_closed_until_the_next_token_selection(
        self, qtbot, full_window
    ):
        _shown(qtbot, full_window)
        sentence = full_window.project.sentences[0]
        _click_token(qtbot, full_window, sentence, 0)
        full_window.details_dock.close()
        assert full_window.details_dock.isHidden()
        _click_token(qtbot, full_window, sentence, 1)
        assert not full_window.details_dock.isHidden()
        full_window.details_dock.close()
        full_window.selection.clear()
        assert full_window.details_dock.isHidden()

    def test_details_button_and_dock_visibility_stay_in_sync(self, qtbot, full_window):
        _shown(qtbot, full_window)
        button = full_window.toolbar.details_btn
        assert not button.isChecked()
        button.click()
        assert not full_window.details_dock.isHidden()
        assert button.isChecked()
        full_window.details_dock.close()
        assert not button.isChecked()
        button.click()
        assert full_window.details_dock.isVisible()
        button.click()
        assert full_window.details_dock.isHidden()
        assert not button.isChecked()
        _click_token(qtbot, full_window, full_window.project.sentences[0], 0)
        assert button.isChecked()


class TestNotes:
    def test_note_pill_click_selects_the_footer_row_and_tints_the_span(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        first = window.project.sentences[0]
        edit = _edit(window, first)
        for number, tokens in ((1, 1), (2, 2)):
            qtbot.mouseClick(
                edit.viewport(),
                Qt.MouseButton.LeftButton,
                pos=_pill_point(edit, number),
            )
            assert window.selection.note_number == number
            assert window.notes_footer.note_widgets[number].is_selected
            assert window.notes_section.is_expanded()
            spans = [e for e in edit._span_entries() if e.style == SPAN_STYLE]
            assert len(spans) == tokens
            other = 2 if number == 1 else 1
            assert not window.notes_footer.note_widgets[other].is_selected
        qtbot.mouseClick(
            edit.viewport(), Qt.MouseButton.LeftButton, pos=_pill_point(edit, 2)
        )
        assert window.selection.note_number is None
        assert not window.notes_footer.note_widgets[2].is_selected
        assert not [e for e in edit._span_entries() if e.style == SPAN_STYLE]

    def test_footer_row_click_selects_and_scrolls_to_the_note(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        window.notes_section.set_expanded(True, animate=False)
        row = window.notes_footer.note_widgets[1]
        row.clicked.emit(1)
        assert window.selection.note_number == 1
        assert row.is_selected
        edit = _edit(window, window.project.sentences[0])
        assert [e for e in edit._span_entries() if e.style == SPAN_STYLE]
        row.clicked.emit(1)
        assert window.selection.note_number is None
        assert not row.is_selected

    def test_selecting_a_token_clears_the_note_selection(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        window.notes_footer.note_widgets[1].clicked.emit(1)
        assert window.selection.note_number == 1
        _click_token(qtbot, window, window.project.sentences[1], 1)
        assert window.selection.note_number is None
        assert not any(r.is_selected for r in window.notes_footer.note_widgets.values())
        edit = _edit(window, window.project.sentences[0])
        assert not [e for e in edit._span_entries() if e.style == SPAN_STYLE]

    def test_notes_toggle_covers_the_notes_section(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        toolbar, section = window.toolbar, window.notes_section
        assert not section.is_expanded()
        assert toolbar.notes_badge.text() == "3"
        assert toolbar.notes_btn.accessibleName() == section.accessible_label()
        assert toolbar.notes_btn.accessibleName() == "Notes, 3 notes"
        toolbar.notes_btn.click()
        assert section.is_expanded()
        assert toolbar.notes_btn.isChecked()
        section.bar.click()
        assert not section.is_expanded()
        assert not toolbar.notes_btn.isChecked()
        section.bar.click()
        assert toolbar.notes_btn.isChecked()
        # The badge is the project's total, not what is in view.
        assert toolbar.notes_badge.text() == "3"

    def test_notes_in_view_follow_the_scroll_position(
        self, qtbot, db_session, mock_main_window
    ):
        text = " ".join(f"Sentence number {i} is here." for i in range(120))
        window = _notes_window(db_session, mock_main_window, text=text, late_note=True)
        _shown(qtbot, window, size=(1200, 600))
        qtbot.wait(250)
        assert window.notes_section.bar.numbers[:2] == [1, 2]
        assert 4 not in window.notes_section.bar.numbers
        bar = window.chapter_stack.verticalScrollBar()
        bar.setValue(bar.maximum())
        qtbot.wait(300)
        assert window.notes_section.bar.numbers == [4]


class TestSearch:
    def test_chapter_search_uses_the_layer_path(self, qtbot, full_window):
        """The chapter editors compose their search through the shared layers."""
        _shown(qtbot, full_window)
        edit = _edit(full_window, full_window.project.sentences[0])
        assert edit.uses_highlight_layers is True
        full_window._on_search_changed("First")
        assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) > 0
        assert any(
            s.format.background().color().alpha() for s in edit.extraSelections()
        )
        full_window._on_search_changed("")
        assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) == 0

    def test_typing_in_the_toolbar_searches_after_the_pause(self, qtbot, full_window):
        _shown(qtbot, full_window)
        full_window.toolbar.search_input.setText("Second")
        qtbot.waitUntil(lambda: full_window.search_hits.pattern == "Second")
        assert full_window.toolbar.hit_counter.text() == "1 / 1"

    def test_search_counter_steps_and_wraps_through_the_window(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(
            qtbot,
            make_full_window(mock_main_window, text="Alpha beta. Alpha gamma. Delta."),
        )
        counter = window.toolbar.hit_counter
        window._on_search_changed("Alpha")
        assert counter.text() == "1 / 2"
        window.toolbar.step_requested.emit(1)
        assert counter.text() == "2 / 2"
        assert window.statusBar().currentMessage() == ""
        window.toolbar.step_requested.emit(1)
        assert counter.text() == "1 / 2"
        assert window.statusBar().currentMessage() == "Wrapped to first match"
        window.toolbar.step_requested.emit(-1)
        assert counter.text() == "2 / 2"
        assert window.statusBar().currentMessage() == "Wrapped to last match"
        edit = _edit(window, window.project.sentences[1])
        assert edit._current_hit is not None
        window._on_search_changed("")
        assert counter.text() == ""
        assert edit._current_hit is None

    def test_search_finds_notes_and_marks_the_current_note(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        window._on_search_changed("Beta")
        assert window.toolbar.hit_counter.text() == "1 / 1"
        assert window.notes_section.is_expanded()
        assert "Beta" in window.notes_footer.note_widgets[2].label.text()
        assert "<span" in window.notes_footer.note_widgets[2].label.text()
        assert "<span" not in window.notes_footer.note_widgets[1].label.text()

    def test_theme_switch_keeps_full_window_selections(
        self, qtbot, full_window, use_theme
    ):
        """A chapter editor's search layer survives a theme switch."""
        _shown(qtbot, full_window)
        full_window._on_search_changed("First")
        edit = _edit(full_window, full_window.project.sentences[0])
        before = edit.highlight_layers.match_count(HighlightLayer.SEARCH)
        assert before > 0
        try:
            use_theme("light")
            assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) == before
            use_theme("dark")
            assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) == before
        finally:
            use_theme("dark")


class TestHeader:
    def test_project_metadata_header(self, db_session, mock_main_window):
        """Source and translator appear in the header, project notes do not."""
        project = Project.create(
            name="Metadata Project",
            text="Sentence one.",
            source="Test Source",
            translator="Test Translator",
            notes="These are some project notes.",
            session=get_runtime_session(),
        )
        get_runtime_session().commit()  # setup: models flush, the test commits
        window = FullTranslationWindow(project, mock_main_window)
        assert window.header.title_label.text() == "Metadata Project"
        assert window.header.meta_label.text() == (
            "Source: Test Source  ·  Translator: Test Translator"
        )
        assert "project notes" not in window.header.meta_label.text()

    def test_header_has_no_meta_line_with_only_notes(
        self, db_session, mock_main_window
    ):
        project = Project.create(
            name="Notes Only Project",
            text="Sentence one.",
            notes="Only notes here.",
            session=get_runtime_session(),
        )
        get_runtime_session().commit()  # setup: models flush, the test commits
        window = FullTranslationWindow(project, mock_main_window)
        assert window.header.meta_label.isHidden()

    def test_header_info_button_opens_the_project_info_dialog_once_and_it_is_non_modal(
        self, qtbot, db_session, mock_main_window
    ):
        project = Project.create(
            name="Dialog Notes Project",
            text="Sentence one.",
            notes="Line one.\nLine two.",
            session=get_runtime_session(),
        )
        get_runtime_session().commit()  # setup: models flush, the test commits
        window = _shown(qtbot, FullTranslationWindow(project, mock_main_window))
        assert window.project_info_dialog is None
        window.header.info_btn.click()
        dialog = window.project_info_dialog
        assert dialog is not None
        assert dialog.isVisible()
        assert dialog.isModal() is False
        assert dialog.windowModality() == Qt.WindowModality.NonModal
        assert dialog.notes_value.toPlainText() == "Line one.\nLine two."
        window.header.info_btn.click()
        assert window.project_info_dialog is dialog
        dialog.close()

    @pytest.mark.parametrize("mode", list(ViewMode), ids=lambda m: m.value)
    def test_header_labels_sit_over_the_real_chapter_columns(
        self, qtbot, full_window, mode
    ):
        """Each label starts where its column's first line of text starts."""
        _shown(qtbot, full_window)
        full_window.set_view_mode(mode)
        edit = _edit(full_window, full_window.project.sentences[0])
        qtbot.wait(60)
        spans = edit.position_map.sentence_spans(full_window.project.sentences[0].id)
        _gutter, old, modern = full_window.header.column_strip.labels
        for column, label in (
            (Column.OLD_ENGLISH, old),
            (Column.MODERN_ENGLISH, modern),
        ):
            if column not in mode.columns:
                assert label.isHidden()
                continue
            cursor = QTextCursor(edit.document())
            cursor.setPosition(spans[column][0])
            text_x = (
                edit.viewport()
                .mapTo(full_window, edit.cursorRect(cursor).topLeft())
                .x()
            )
            label_x = label.mapTo(full_window, QPoint(0, 0)).x()
            assert abs(text_x - label_x) <= 1, (mode, column, text_x, label_x)


class TestLifecycle:
    def test_close_with_pending_resize_timer_leaves_no_timer_running(
        self, qtbot, full_window
    ):
        _shown(qtbot, full_window)
        full_window.resize(1000, 700)
        full_window.toolbar.search_input.setText("First")
        assert full_window.chapter_stack.relayout_pending
        full_window.close()
        assert not full_window.chapter_stack.relayout_pending
        assert not full_window.toolbar._debounce.isActive()
        assert not full_window._notes_timer.isActive()
        assert not full_window.search_hits.is_searching

    def test_window_fits_1280x720_available_geometry(
        self, qtbot, db_session, mock_main_window, monkeypatch
    ):
        available = QRect(0, 0, 1280, 720)
        monkeypatch.setattr(
            ScreenFit, "for_widget", classmethod(lambda cls, widget: cls(available))
        )
        window = make_full_window(mock_main_window)
        qtbot.addWidget(window)
        window.show()
        qtbot.wait(60)
        assert window.minimumSizeHint().width() <= available.width()
        assert window.minimumSizeHint().height() <= available.height()
        assert available.contains(window.geometry())

    def test_default_geometry_comes_from_screen_fit(
        self, db_session, mock_main_window, monkeypatch
    ):
        available = QRect(0, 0, 1280, 720)
        monkeypatch.setattr(
            ScreenFit, "for_widget", classmethod(lambda cls, widget: cls(available))
        )
        window = make_full_window(mock_main_window)
        assert window.geometry() == ScreenFit(available).default_geometry(1200, 800)

    def test_live_theme_switch_reaches_header_footer_and_chapters(
        self, qtbot, db_session, mock_main_window, monkeypatch
    ):
        from oeapp.ui.full_translation.document_header import DocumentHeader
        from oeapp.ui.full_translation.notes_footer import NotesFooter

        seen = []
        for cls in (DocumentHeader, NotesFooter, ChapterTextEdit):
            original = cls.on_theme_changed

            def spy(self, palette, _original=original, _name=cls.__name__):
                seen.append(_name)
                _original(self, palette)

            monkeypatch.setattr(cls, "on_theme_changed", spy)
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        _edit(window, window.project.sentences[0])
        try:
            apply_theme("light")
            assert {"DocumentHeader", "NotesFooter", "ChapterTextEdit"} <= set(seen)
            muted = QColor(LIGHT_PALETTE.muted)
            colour = window.header.meta_label.palette().color(
                window.header.meta_label.foregroundRole()
            )
            assert colour == muted or not window.header.meta_label.isVisible()
        finally:
            apply_theme("dark")


def _verse_project(db_session):
    session = get_runtime_session()
    project = Project(name="Verse Layout")
    project.save()
    chapter1 = Chapter.create(
        project_id=project.id,
        number=1,
        title="Official Chapter",
        title_auto=False,
        session=session,
    )
    section1 = Section.create(
        chapter_id=chapter1.id,
        number=1,
        title="Official Section",
        title_auto=False,
        session=session,
    )
    p1 = Paragraph(section_id=section1.id, order=1)
    p2 = Paragraph(section_id=section1.id, order=2)
    db_session.add_all([p1, p2])
    db_session.flush()
    for order, text, para, start, end in (
        (1, "a1\na2\na3\na4\na5", p1, 1, 5),
        (2, "b1\nb2\nb3\nb4\nb5", p2, 6, 10),
    ):
        Sentence.create(
            project_id=project.id,
            display_order=order,
            text_oe=text,
            paragraph_id=para.id,
            verse_line_start=start,
            verse_line_end=end,
            session=session,
        )
    chapter2 = Chapter.create(
        project_id=project.id,
        number=2,
        title="Auto Chapter ....",
        title_auto=True,
        session=session,
    )
    section2 = Section.create(
        chapter_id=chapter2.id,
        number=1,
        title="Lines 11-15",
        title_auto=True,
        session=session,
    )
    p3 = Paragraph(section_id=section2.id, order=1)
    db_session.add(p3)
    db_session.flush()
    Sentence.create(
        project_id=project.id,
        display_order=3,
        text_oe="prose sentence",
        paragraph_id=p3.id,
        session=session,
    )
    db_session.commit()
    return project


def test_full_translation_hides_auto_titles_and_renders_gapless_verse(
    qtbot, db_session, mock_main_window
):
    """Auto titles are not shown; verse rows are labelled by line and gapless."""
    from oeapp.models.full_translation_rows import RowKind

    project = _verse_project(db_session)
    window = _shown(qtbot, FullTranslationWindow(project, mock_main_window))
    stack = window.chapter_stack
    rows = [row for slot in stack.chapters for row in slot.rows.rows]
    assert [row.kind for row in rows] == [
        RowKind.STANZA,
        RowKind.STANZA,
        RowKind.PARAGRAPH,
    ]
    assert [row.gutter_label for row in rows[:2]] == ["1", "6"]
    text = "\n".join(
        stack.ensure_built(i).widget.toPlainText() for i in range(len(stack.chapters))
    )
    for title in (
        "Official Chapter",
        "Official Section",
        "Auto Chapter ....",
        "Lines 11-15",
    ):
        assert title not in text
    assert "a1" in text
    assert "a5\n5" not in text
    assert "[...]" in text


def _heading_project(session, roles, *, second_chapter_at=None):
    """
    Build a project whose sentence ``i`` has ``roles[i]`` as its heading role.

    Args:
        session: Runtime session.
        roles: One heading role (or ``None``) per sentence, in display order.

    Keyword Args:
        second_chapter_at: Sentence index that opens a second chapter.

    Returns:
        The saved project.

    """
    project = Project(name="Heading Layout")
    project.save()
    chapter = Chapter.create(project_id=project.id, number=1, session=session)
    section = Section.create(chapter_id=chapter.id, number=1, session=session)
    paragraph = Paragraph(section_id=section.id, order=1)
    session.add(paragraph)
    session.flush()
    for index, role in enumerate(roles):
        if index == second_chapter_at:
            chapter = Chapter.create(project_id=project.id, number=2, session=session)
            section = Section.create(chapter_id=chapter.id, number=1, session=session)
            paragraph = Paragraph(section_id=section.id, order=1)
            session.add(paragraph)
            session.flush()
        sentence = Sentence.create(
            project_id=project.id,
            display_order=index + 1,
            text_oe=f"Word{index}" if role is None else f"Head{index}",
            paragraph_id=paragraph.id,
            session=session,
        )
        sentence.heading_role = role
    session.commit()
    return project


def _heading_format(edit, sentence_id):
    """
    Return the block and character format at the start of a sentence's cell.

    Args:
        edit: A chapter editor.
        sentence_id: Sentence to look up.

    Returns:
        ``(block_format, char_format)`` for the first character of its Old
        English cell, read through the position map.

    """
    start, _end = edit.position_map.sentence_spans(sentence_id)[Column.OLD_ENGLISH]
    doc = edit.document()
    cursor = QTextCursor(doc)
    cursor.setPosition(start + 1)
    return doc.findBlock(start).blockFormat(), cursor.charFormat()


class TestHeadingRendering:
    def _window(self, qtbot, project, mock_main_window):
        window = _shown(qtbot, FullTranslationWindow(project, mock_main_window))
        return window.chapter_stack, window

    def test_first_chapter_heading_is_styled(self, qtbot, db_session, mock_main_window):
        project = _heading_project(
            db_session, ["chapter", None, "chapter"], second_chapter_at=2
        )
        stack, _window = self._window(qtbot, project, mock_main_window)
        heading, body, second = project.sentences
        edit = stack.edit_for_sentence(heading.id)
        assert edit.toPlainText().count("Head0") == 1
        assert "[...]" in edit.toPlainText()
        block, char = _heading_format(edit, heading.id)
        assert char.fontCapitalization() == QFont.Capitalization.AllUppercase
        assert char.fontWeight() == QFont.Weight.Bold
        assert block.topMargin() == 4
        assert block.bottomMargin() == 16
        body_block, body_char = _heading_format(edit, body.id)
        assert body_char.fontCapitalization() == QFont.Capitalization.MixedCase
        second_edit = stack.edit_for_sentence(second.id)
        second_block, second_char = _heading_format(second_edit, second.id)
        assert second_char.fontCapitalization() == QFont.Capitalization.AllUppercase
        assert second_block.bottomMargin() == 16
        assert "HEAD0" not in edit.toPlainText()

    def test_later_chapter_heading_in_first_chapter_uses_22(
        self, qtbot, db_session, mock_main_window
    ):
        project = _heading_project(db_session, [None, "chapter", None])
        stack, _window = self._window(qtbot, project, mock_main_window)
        heading = project.sentences[1]
        block, _char = _heading_format(stack.edit_for_sentence(heading.id), heading.id)
        assert block.topMargin() == 22
        assert block.bottomMargin() == 16

    def test_section_and_subsection_styling(self, qtbot, db_session, mock_main_window):
        project = _heading_project(
            db_session, ["chapter", "section", "subsection", None]
        )
        stack, _window = self._window(qtbot, project, mock_main_window)
        _head, section, subsection, _body = project.sentences
        edit = stack.edit_for_sentence(section.id)
        block, char = _heading_format(edit, section.id)
        assert char.fontWeight() == QFont.Weight.Bold
        assert char.fontCapitalization() == QFont.Capitalization.MixedCase
        assert (block.topMargin(), block.bottomMargin()) == (12, 12)
        block, char = _heading_format(edit, subsection.id)
        assert char.fontItalic()
        assert char.fontWeight() != QFont.Weight.Bold
        assert (block.topMargin(), block.bottomMargin()) == (6, 6)

    def test_translated_heading_and_plain_sentence_bodies(
        self, qtbot, db_session, mock_main_window
    ):
        project = _heading_project(db_session, ["chapter", None])
        project.sentences[0].text_modern = "The Beginning"
        project.sentences[1].text_modern = "   "
        db_session.commit()
        stack, _window = self._window(qtbot, project, mock_main_window)
        text = stack.ensure_built(0).widget.toPlainText()
        assert "The Beginning" in text
        assert "Head0" in text
        assert "[...]" in text
        assert text.index("Head0") < text.index("The Beginning")


class TestHighlightColours:
    """Composed layers keep the default text colour and a readable tint."""

    @pytest.fixture(params=["dark", "light"])
    def themed(self, request, qtbot, full_window):
        apply_theme(request.param)
        _shown(qtbot, full_window)
        yield full_window, theme().current()
        apply_theme("dark")

    def test_context_tint_uses_the_accent_tint_and_default_text(self, qtbot, themed):
        window, palette = themed
        sentence = window.project.sentences[0]
        _token, edit = _click_token(qtbot, window, sentence, 0)
        tint = palette.tint(QColor(palette.accent))
        spans = set(edit.position_map.sentence_spans(sentence.id).values())
        tinted = [
            s
            for s in edit.extraSelections()
            if (s.cursor.selectionStart(), s.cursor.selectionEnd()) in spans
        ]
        assert len(tinted) == len(spans)
        for selection in tinted:
            assert selection.format.background().color() == tint
            assert selection.format.foreground().style() == Qt.BrushStyle.NoBrush

    def test_sentence_tint_keeps_text_contrast(self, qtbot, themed):
        window, palette = themed
        edit = _edit(window, window.project.sentences[0])
        base = edit.palette().color(edit.viewport().backgroundRole())
        tint = QColor(palette.tint(QColor(palette.accent)))
        alpha = tint.alphaF()
        mixed = QColor.fromRgbF(
            *(
                tint_c * alpha + base_c * (1 - alpha)
                for tint_c, base_c in zip(
                    (tint.redF(), tint.greenF(), tint.blueF()),
                    (base.redF(), base.greenF(), base.blueF()),
                    strict=True,
                )
            )
        )
        text = QColor(palette.text_primary)
        assert contrast_ratio(mixed, text) >= 4.5

    def test_span_layer_and_ring_come_from_the_layers(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        window.notes_footer.note_widgets[2].clicked.emit(2)
        edit = _edit(window, window.project.sentences[0])
        layers = HighlightLayers(edit)
        entries = [e for e in edit._span_entries() if e.style == SPAN_STYLE]
        assert len(entries) == 2
        layers.set_layer(HighlightLayer.SPAN, entries)
        colour = layers._color(SPAN_STYLE)
        assert any(
            s.format.background().color() == colour for s in edit.extraSelections()
        )
        _click_token(qtbot, window, window.project.sentences[0], 0)
        assert edit.decorations.pieces()


def test_full_window_editor_is_live_after_a_token_selection(qtbot, full_window):
    _shown(qtbot, full_window)
    sentence = full_window.project.sentences[0]
    edit = _edit(full_window, sentence)
    assert edit.uses_highlight_layers is True
    assert edit.decorations.pieces() == []
    _click_token(qtbot, full_window, sentence, 0)
    assert edit.decorations.pieces()
    edit.viewport().repaint()  # must not raise


class TestVisualSystemChrome:
    """Chrome comes from the application sheet, not inline sheets."""

    def test_chrome_has_no_inline_sheets(self, qapp, qtbot, full_window):
        _shown(qtbot, full_window)
        for widget in (
            full_window.toolbar,
            full_window.header,
            full_window.notes_footer,
            full_window.chapter_stack,
        ):
            assert widget.styleSheet() == ""

    def test_banner_and_toolbar_follow_switch(self, qapp, qtbot, full_window):
        window = full_window
        qtbot.addWidget(window)
        try:
            apply_theme("dark")
            window.resize(900, 600)
            window.show()

            def px(widget):
                spot = widget.mapTo(window, QPoint(widget.width() - 3, 2))
                return window.grab().toImage().pixelColor(spot)

            assert px(window.header) == QColor(DARK_PALETTE.toolbar)
            assert px(window.toolbar) == QColor(DARK_PALETTE.toolbar)
            apply_theme("light")
            assert px(window.header) == QColor(LIGHT_PALETTE.toolbar)
            assert px(window.toolbar) == QColor(LIGHT_PALETTE.toolbar)
        finally:
            apply_theme("dark")

    def test_window_does_not_read_theme_setting(self):
        import inspect

        import oeapp.ui.full_translation_window as module

        assert "setStyleSheet" not in inspect.getsource(module)


@pytest.fixture(autouse=True)
def _restore_theme():
    """Leave the app theme as this module found it, whatever a test switched."""
    before = theme().current()
    yield
    apply_theme("dark" if before is DARK_PALETTE else "light")


class TestRealCardNavigation:
    """A double-click navigates with real sentence cards (ADR 0029)."""

    def _cards(self, window, mock_main_window):
        from oeapp.ui.sentence_card import SentenceCard  # noqa: PLC0415
        from PySide6.QtGui import QUndoStack  # noqa: PLC0415

        cards = [
            SentenceCard(
                sentence,
                undo_stack=QUndoStack(),
                main_window=mock_main_window,
            )
            for sentence in window.project.sentences
        ]
        mock_main_window.sentence_cards = cards
        mock_main_window.ensure_visible = MagicMock()
        return cards

    def test_navigation_leaves_another_card_in_edit_mode_untouched(
        self, qtbot, full_window, mock_main_window
    ):
        _shown(qtbot, full_window)
        editing, target = self._cards(full_window, mock_main_window)
        for card in (editing, target):
            qtbot.addWidget(card)
        assert editing.enter_edit_mode()
        assert editing.oe_text_edit.in_edit_mode
        before = editing.oe_text_edit.toPlainText()
        _token, edit, point = _token_point(full_window, target.sentence, 0)
        qtbot.mouseDClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
        mock_main_window.ensure_visible.assert_called_once_with(target)
        assert mock_main_window.project_ui.selection.current is target
        assert editing.oe_text_edit.in_edit_mode
        assert editing.oe_text_edit.toPlainText() == before
        assert not target.oe_text_edit.in_edit_mode


class TestWindowLifecycle:
    """Timers, the Notes button and the Notes animation."""

    def test_closing_stops_the_scroll_build_timer(self, qtbot, full_window):
        _shown(qtbot, full_window)
        stack = full_window.chapter_stack
        stack.verticalScrollBar().valueChanged.emit(0)
        stack._scroll_timer.start()  # noqa: SLF001
        assert stack._scroll_timer.isActive()  # noqa: SLF001
        full_window.close()
        assert not stack._scroll_timer.isActive()  # noqa: SLF001
        assert not stack.relayout_pending

    def test_notes_button_follows_whether_the_project_has_notes(
        self, qtbot, db_session, mock_main_window
    ):
        bare = make_full_window(mock_main_window)
        assert not bare.toolbar.notes_btn.isEnabled()
        with_notes = _notes_window(db_session, mock_main_window)
        assert with_notes.toolbar.notes_btn.isEnabled()

    def test_repeating_set_expanded_during_the_animation_is_a_no_op(
        self, qtbot, db_session, mock_main_window
    ):
        window = _shown(qtbot, _notes_window(db_session, mock_main_window))
        section = window.notes_section
        changes = []
        section.expanded_changed.connect(changes.append)
        section.set_expanded(True)
        assert section._animation.state().name == "Running"  # noqa: SLF001
        start = section._animation.startValue()  # noqa: SLF001
        section.set_expanded(True)
        section.set_expanded(True)
        assert changes == [True]
        assert section._animation.state().name == "Running"  # noqa: SLF001
        assert section._animation.startValue() == start  # noqa: SLF001
        qtbot.waitUntil(
            lambda: section._animation.state().name != "Running",  # noqa: SLF001
            timeout=2000,
        )
        assert section.is_expanded()


class TestHighlightOrdering:
    """The sentence tint, the search hit and the ring stack in a fixed order."""

    def test_tint_then_search_hit_then_ring(self, qtbot, full_window):
        window = _shown(qtbot, full_window)
        palette = theme().current()
        sentence = window.project.sentences[0]
        token, edit = _click_token(qtbot, window, sentence, 0)
        window.chapter_stack.set_search_pattern("First")
        start, end = edit.token_to_position[token.id]
        window.chapter_stack.set_current_hit(0, (start, end))
        tint = palette.tint(QColor(palette.accent))
        selections = edit.extraSelections()
        backgrounds = [s.format.background().color() for s in selections]
        tint_at = backgrounds.index(tint)
        hit_at = max(
            i
            for i, s in enumerate(selections)
            if (s.cursor.selectionStart(), s.cursor.selectionEnd()) == (start, end)
        )
        assert tint_at < hit_at, "search paints over the sentence tint"
        assert edit.decorations.pieces(), "the ring is drawn by the decorations"
        assert not any(
            s.format.background().color() == QColor(palette.accent) for s in selections
        ), "the ring is never a fill"


def _needle_project(db_session, chapters=4, per_chapter=12):
    """Build chapters whose even-numbered sentences contain ``needle``."""
    session = get_runtime_session()
    project = Project(name="Needle Layout")
    project.save()
    order = 0
    for number in range(1, chapters + 1):
        chapter = Chapter.create(project_id=project.id, number=number, session=session)
        section = Section.create(chapter_id=chapter.id, number=1, session=session)
        for index in range(per_chapter):
            paragraph = Paragraph(section_id=section.id, order=index + 1)
            session.add(paragraph)
            session.flush()
            order += 1
            word = "needle" if index % 2 == 0 else "hay"
            Sentence.create(
                project_id=project.id,
                display_order=order,
                text_oe=f"Se cyning {word} c{number}s{index}",
                paragraph_id=paragraph.id,
                session=session,
            )
    session.commit()
    return project


def test_view_mode_switch_keeps_position_and_selects_the_nearest_hit(
    qtbot, db_session, mock_main_window
):
    window = _shown(
        qtbot,
        FullTranslationWindow(_needle_project(db_session), mock_main_window),
        size=(1200, 500),
    )
    window._on_search_changed("needle")
    for _ in range(6):
        window.toolbar.step_requested.emit(1)
    assert window.toolbar.hit_counter.text().startswith("7 / ")
    # Read on to the sentence after hit 7, which is not itself a hit.
    sentences = window.project.sentences
    hit7 = window.search_hits.current().sentence_id
    after = sentences[[s.id for s in sentences].index(hit7) + 1]
    window.chapter_stack.scroll_to_sentence(after.id)
    qtbot.wait(30)
    top = window.chapter_stack.top_sentence_id()
    total = window.search_hits.count

    window.set_view_mode(ViewMode.OLD_ENGLISH)
    qtbot.wait(30)

    assert window.chapter_stack.top_sentence_id() == top
    assert window.search_hits.count == total
    # The nearest hit at or after the top sentence is hit 8; nothing scrolled.
    assert (
        window.search_hits.current().sentence_id
        == sentences[[s.id for s in sentences].index(after.id) + 1].id
    )
    assert window.toolbar.hit_counter.text() == f"8 / {total}"
    assert window._marked_hit is window.search_hits.current()
    edit = window.chapter_stack.edit_for_sentence(window._marked_hit.sentence_id)
    assert edit._current_hit is not None
    assert window.chapter_stack.top_sentence_id() == top
