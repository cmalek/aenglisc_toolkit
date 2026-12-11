"""Full translation window: Old English and Modern English as one reading table."""

import shutil
import subprocess
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QProgressDialog,
    QVBoxLayout,
    QWidget,
)

from oeapp.services.date_humanizer import DateHumanizer
from oeapp.services.export_pdf import FullTranslationPDFExporter
from oeapp.services.note_numbering import NoteNumbering
from oeapp.services.pdf_engine import PDFEngineError, tectonic_compile_command
from oeapp.ui.dialogs.project_info import ProjectInfoDialog
from oeapp.ui.full_translation.chapter_stack import ChapterStack
from oeapp.ui.full_translation.constants import NOTES_IN_VIEW_DELAY_MS
from oeapp.ui.full_translation.details_dock import FullTranslationDetailsDock
from oeapp.ui.full_translation.document_header import DocumentHeader
from oeapp.ui.full_translation.fonts import ColumnFonts
from oeapp.ui.full_translation.notes_footer import NotesFooter
from oeapp.ui.full_translation.notes_section import NotesSection
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.search_hits import SearchHits
from oeapp.ui.full_translation.toolbar import FullTranslationToolbar
from oeapp.ui.full_translation.view_mode import ViewMode
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.pdf_export_job import PdfExportJob
from oeapp.ui.screen_fit import ScreenFit

if TYPE_CHECKING:
    from oeapp.models import Note
    from oeapp.models.project import Project
    from oeapp.models.token import Token
    from oeapp.ui.full_translation.search_hits import Hit
    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.theming import Palette

#: Preferred size of a first-run window, before it is fitted to the screen.
DEFAULT_SIZE: tuple[int, int] = (1200, 800)
#: How long a search wrap message stays in the status bar, in milliseconds.
STATUS_MESSAGE_MS: int = 3000


class FullTranslationWindow(ThemedWidgetMixin, QMainWindow):
    """
    Window that reads a whole project as chapter tables (ADR 0030).

    From top to bottom: the toolbar (search, view modes, Notes, Word details,
    Export PDF), the pinned document header, the chapter stack (the one
    scrollbar) and the collapsible Notes section. Word details open in a dock
    on the right. The window only reads the project; nothing in it edits it.

    Args:
        project: The project to show.
        main_window: The main window, which a double-click navigates.

    """

    def __init__(self, project: "Project", main_window: "MainWindow"):
        """
        Build the window and show the project's first chapters.

        Args:
            project: The project to show.
            main_window: The main window.

        """
        super().__init__(main_window)
        #: Project.
        self.project = project
        #: Main window.
        self.main_window = main_window
        self.setWindowTitle(f"Full Translation - {project.name}")
        self.setGeometry(ScreenFit.for_widget(self).default_geometry(*DEFAULT_SIZE))
        #: Project notes, numbered across the whole project.
        self.project_notes: list[tuple[int, Note]] = []
        #: The columns the table shows.
        self.view_mode: ViewMode = ViewMode.SIDE_BY_SIDE
        #: The selected token, sentence or note, shared by every chapter.
        self.selection: ReadingSelection = ReadingSelection(self)
        #: The non-modal Project info dialog, once opened.
        self.project_info_dialog: ProjectInfoDialog | None = None
        #: The search result currently painted, if any.
        self._marked_hit: Hit | None = None
        #: Moves the Notes bar to the notes in view once scrolling settles.
        self._notes_timer = QTimer(self)
        self._notes_timer.setSingleShot(True)
        self._notes_timer.setInterval(NOTES_IN_VIEW_DELAY_MS)
        self._notes_timer.timeout.connect(self._update_notes_in_view)
        #: In-flight PDF compile.
        self._pdf_job: PdfExportJob | None = None
        #: Work directory for the in-flight PDF compile.
        self._pdf_work_dir: Path | None = None
        #: Destination for the in-flight PDF compile.
        self._pdf_output_path: Path | None = None
        #: Exporter that built the in-flight PDF.
        self._pdf_exporter: FullTranslationPDFExporter | None = None
        #: Progress dialog for the in-flight PDF compile.
        self._pdf_dialog: QProgressDialog | None = None
        self._collect_project_notes()
        self.build()

    def _collect_project_notes(self) -> None:
        """
        Collect all notes from all sentences in the project and number them.
        """
        self.project_notes.clear()
        self.project_notes.extend(NoteNumbering(self.project).numbered)

    def build(self) -> None:
        """
        Build the full translation window.
        """
        central = QWidget()
        self.setCentralWidget(central)
        #: Stacks the toolbar, header, chapters and Notes section.
        self.window_layout = QVBoxLayout(central)
        self.window_layout.setContentsMargins(0, 0, 0, 0)
        self.window_layout.setSpacing(0)
        self._build_toolbar()
        self._build_header()
        self._build_content()
        self._build_footer()
        self._build_dock()
        self._connect_signals()
        self.header.set_row_kinds(
            row.kind for slot in self.chapter_stack.chapters for row in slot.rows.rows
        )
        self._sync_header_inset()

    def _build_toolbar(self) -> None:
        """
        Build the toolbar.
        """
        #: Search, view modes, Notes, Word details and Export PDF.
        self.toolbar = FullTranslationToolbar()
        self.toolbar.set_note_count(len(self.project_notes))
        self.window_layout.addWidget(self.toolbar, 0)

    def _build_header(self) -> None:
        """
        Build the pinned header above the chapters.
        """
        #: Title, source line, Project info button and column strip.
        self.header = DocumentHeader(
            self.project.name, self.project.source, self.project.translator
        )
        self.window_layout.addWidget(self.header, 0)

    def _build_content(self) -> None:
        """
        Build the chapter stack, which owns the window's one scrollbar.
        """
        #: Every chapter as a table, in one scroll area.
        self.chapter_stack = ChapterStack(
            self.project,
            NoteNumbering(self.project),
            ColumnFonts.old_english(),
            ColumnFonts.modern_english(),
            self.selection,
        )
        self.window_layout.addWidget(self.chapter_stack, 1)

    def _build_footer(self) -> None:
        """
        Build the notes list and the collapsible section around it.
        """
        #: The notes' rows.
        self.notes_footer = NotesFooter(self.project_notes)
        #: The Notes bar and its list; hidden without sentence notes.
        self.notes_section = NotesSection(self.notes_footer)
        self.window_layout.addWidget(self.notes_section, 0)
        self.toolbar.notes_btn.setAccessibleName(self.notes_section.accessible_label())
        self.toolbar.notes_btn.setEnabled(bool(self.project_notes))
        self.toolbar.set_notes_checked(self.notes_section.is_expanded())
        #: The search results over the chapters and the notes.
        self.search_hits = SearchHits(self.chapter_stack, self.notes_footer, self)

    def _build_dock(self) -> None:
        """
        Build the Word details dock, closed until a token is selected.
        """
        #: Word details, read-only.
        self.details_dock = FullTranslationDetailsDock(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.details_dock)
        self.details_dock.set_default_width()
        self.details_dock.hide()
        #: The dock's sidebar.
        self.token_details_sidebar = self.details_dock.sidebar

    def _connect_signals(self) -> None:
        """
        Connect the toolbar, the chapters, the Notes section and the dock.
        """
        toolbar, stack = self.toolbar, self.chapter_stack
        toolbar.search_changed.connect(self._on_search_changed)
        toolbar.step_requested.connect(self._on_step)
        toolbar.mode_changed.connect(self.set_view_mode)
        toolbar.notes_toggled.connect(self.notes_section.set_expanded)
        toolbar.details_toggled.connect(self.details_dock.setVisible)
        toolbar.export_requested.connect(self._export_pdf)
        self.notes_section.expanded_changed.connect(toolbar.set_notes_checked)
        self.notes_section.note_clicked.connect(self._on_note_row_clicked)
        self.header.info_requested.connect(self._show_project_info)
        stack.token_selected.connect(self._on_token_selected)
        stack.token_deselected.connect(self.details_dock.show_empty)
        stack.note_clicked.connect(self._on_note_clicked)
        stack.sentence_activated.connect(self._navigate_to_main_sentence)
        self.selection.changed.connect(self._sync_note_selection)
        self.details_dock.visibilityChanged.connect(self._sync_details_button)
        self.search_hits.changed.connect(self._on_hits_changed)
        self.search_hits.progress.connect(self._refresh_counter)
        bar = stack.verticalScrollBar()
        bar.valueChanged.connect(lambda _value: self._notes_timer.start())
        bar.rangeChanged.connect(self._on_range_changed)

    # ------------------------------------------------------------
    # View mode
    # ------------------------------------------------------------

    def set_view_mode(self, mode: ViewMode) -> None:
        """
        Show the table in another view mode.

        Args:
            mode: The columns to show.

        Side Effects:
            Rebuilds the built chapters, keeping the top sentence, the
            selection and the search.

        """
        self.view_mode = mode
        self.toolbar.set_mode(mode)
        self.header.set_mode(mode)
        self.chapter_stack.set_mode(mode)
        if self.search_hits.pattern:
            self._refresh_search_in_place()
        self._notes_timer.start()

    # ------------------------------------------------------------
    # Search
    # ------------------------------------------------------------

    def _on_search_changed(self, text: str) -> None:
        """
        Search the chapters and the notes for a new query.

        Args:
            text: The query; empty clears the search.

        Side Effects:
            Marks every match, makes the first one current and scrolls to it.

        """
        self.search_hits.set_pattern(text)
        self.chapter_stack.set_search_pattern(text)
        self._marked_hit = None
        self._show_current_hit()
        self._refresh_counter()

    def _refresh_search_in_place(self) -> None:
        """
        Repaint the search after a view-mode switch without moving the view.

        Side Effects:
            Re-runs the search, makes the hit nearest to (at or after) the top
            sentence current and marks it; nothing scrolls.
        """
        hits, stack = self.search_hits, self.chapter_stack
        top = stack.top_sentence_id()
        rank = stack.sentence_rank(top) if top is not None else None
        # Signals stay quiet so the first result is never scrolled to.
        with QSignalBlocker(hits):
            hits.set_pattern(hits.pattern)
            hits.select_nearest(stack.sentence_rank, rank or 0)
        stack.set_search_pattern(hits.pattern)
        self._show_current_hit(scroll=False)
        self._refresh_counter()

    def _on_step(self, direction: int) -> None:
        """
        Move to the next or previous match.

        Args:
            direction: ``1`` for next, ``-1`` for previous.

        Side Effects:
            Scrolls to the match; a wrap says so in the status bar.

        """
        _hit, message = self.search_hits.step(direction)
        self._show_current_hit()
        self._refresh_counter()
        if message:
            self.statusBar().showMessage(message, STATUS_MESSAGE_MS)

    def _on_hits_changed(self) -> None:
        """
        Follow a scan that found more results.

        Side Effects:
            Marks the first result when it arrives after the typing started.
        """
        if self._marked_hit is None and self.search_hits.current() is not None:
            self._show_current_hit()
        self._refresh_counter()

    def _refresh_counter(self) -> None:
        """
        Show the result counter, or that a scan is under way.
        """
        hits = self.search_hits
        searching = hits.is_searching and hits.count == 0
        self.toolbar.set_counter_text(
            "Searching…" if searching else hits.counter_text()
        )

    def _show_current_hit(self, *, scroll: bool = True) -> None:
        """
        Paint the current result and bring it into view.

        Keyword Args:
            scroll: Whether to move the view to the result.

        Side Effects:
            Marks a text result in its chapter and scrolls to it; a note
            result expands the Notes section and scrolls its row into view.
            Without ``scroll`` the marks are painted and the view stays.

        """
        hits = self.search_hits
        hit = hits.current()
        self._marked_hit = hit
        current_note = hit.note_number if hit is not None else None
        self.notes_footer.highlight_search(hits.pattern, current_note)
        if hit is None or hit.kind == "note":
            self.chapter_stack.set_current_hit(None)
            if current_note is not None and scroll:
                self.notes_section.set_expanded(True)
                self.notes_footer.ensure_note_visible(current_note)
            return
        self.chapter_stack.set_current_hit(hit.chapter_index, (hit.start, hit.end))
        if scroll:
            self.chapter_stack.scroll_to_sentence(hit.sentence_id)

    # ------------------------------------------------------------
    # Selection, notes and the dock
    # ------------------------------------------------------------

    def _on_token_selected(self, token: "Token") -> None:
        """
        Show a selected token's details, opening the dock if it is closed.

        Args:
            token: The selected token.

        """
        self.details_dock.open_for_token(token)
        self._sync_details_button()

    def _sync_note_selection(self) -> None:
        """
        Make the notes list show the selected note, or none.

        Side Effects:
            Selects one row of the list, or clears it.
        """
        self.notes_footer.clear_selection()
        number = self.selection.note_number
        if number is not None:
            self.notes_footer.set_note_selected(number, True)  # noqa: FBT003

    def _on_note_clicked(self, number: int) -> None:
        """
        Show a note whose pill was clicked in the text.

        Args:
            number: The note number.

        Side Effects:
            Expands the Notes section and scrolls the note's row into view.

        """
        self.notes_section.reveal_note(number)

    def _on_note_row_clicked(self, number: int) -> None:
        """
        Select a note whose row was clicked, or clear it on a second click.

        Args:
            number: The note number.

        Side Effects:
            Changes the selection and scrolls the note's sentence into view.

        """
        if self.selection.note_number == number:
            self.selection.select_note(None)
            return
        self.selection.select_note(number)
        note = next((n for num, n in self.project_notes if num == number), None)
        if note is not None:
            self.chapter_stack.scroll_to_sentence(note.sentence_id)

    def _sync_details_button(self, _visible: bool = False) -> None:
        """
        Make the Word details button show whether the dock is open.

        Args:
            _visible: The dock's new visibility (unused; the dock is asked).

        """
        self.toolbar.set_details_checked(not self.details_dock.isHidden())

    def _update_notes_in_view(self) -> None:
        """
        Tell the Notes bar which notes belong to the sentences in view.

        Side Effects:
            Updates the bar's pills and text.
        """
        if not self.project_notes:
            return
        visible = set(self.chapter_stack.visible_sentence_ids())
        in_view = [
            (n, note) for n, note in self.project_notes if note.sentence_id in visible
        ]
        first = in_view[0][1].note_text_md if in_view else ""
        self.notes_section.set_notes_in_view(
            [number for number, _note in in_view], first, len(self.project_notes)
        )

    # ------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------

    def _on_range_changed(self, _low: int, _high: int) -> None:
        """
        Follow the content growing: align the header, refresh the notes in view.

        Args:
            _low: New minimum of the scrollbar (unused).
            _high: New maximum of the scrollbar (unused).

        """
        self._sync_header_inset()
        self._notes_timer.start()

    def _sync_header_inset(self) -> None:
        """
        Keep the header's column labels over the chapters' columns.

        Side Effects:
            Gives the header the room the stack's scrollbar and the editors'
            style padding take.
        """
        self.header.set_insets(*self.chapter_stack.content_insets())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-align the header's columns with the chapters.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        self._sync_header_inset()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Align the header and fill the Notes bar once the layout has its size.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        self._sync_header_inset()
        self._notes_timer.start()

    def on_theme_changed(self, palette: "Palette") -> None:
        """
        Repaint after a theme switch; every part follows the theme itself.

        Args:
            palette: The new palette.

        """
        super().on_theme_changed(palette)
        self._sync_header_inset()

    def _show_project_info(self) -> None:
        """
        Event handler for :attr:`header.info_requested`: open Project info.

        Side Effects:
            Opens the non-modal dialog, or raises the one already open.
        """
        self.project_info_dialog = ProjectInfoDialog.open_for(
            self.project_info_dialog, self.project, DateHumanizer(), self
        )

    def _navigate_to_main_sentence(self, sentence_id: int) -> None:
        """
        Event handler for :attr:`chapter_stack.sentence_activated`: Scroll main
        window to sentence and focus.

        Args:
            sentence_id: ID of the sentence to navigate to

        """
        for card in self.main_window.sentence_cards:
            if card.sentence.id == sentence_id:
                self.main_window.ensure_visible(card)
                self.main_window.project_ui.selection.select(card)
                card.focus_token_by_id(None)
                break

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """
        Stop pending timers and an in-flight PDF compile when the window closes.

        Args:
            event: Close event.

        """
        self.search_hits.cancel()
        self._notes_timer.stop()
        self.chapter_stack.stop_pending()
        self.toolbar.cancel_pending_search()
        job = self._pdf_job
        if job is not None:
            with suppress(RuntimeError):
                job.finished.disconnect(self._on_pdf_finished)
            job.cancel()
            job.wait_until_finished()
            self._pdf_job = None
        self._discard_pdf_work_dir()
        super().closeEvent(event)

    def _export_pdf(self) -> None:
        """
        Event handler for :attr:`export_btn.clicked` signal: Export to PDF.
        """
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Side-by-Side",
            f"{self.project.name}_side_by_side.pdf",
            "PDF Files (*.pdf)",
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".pdf"):
            file_path += ".pdf"
        output_path = Path(file_path)
        exporter = FullTranslationPDFExporter()
        prepared = exporter.prepare_side_by_side_tex(self.project.id, output_path)
        if prepared is None:
            self._show_pdf_failure(exporter)
            return
        work_dir, tex_path = prepared
        try:
            command = tectonic_compile_command(tex_path, work_dir)
        except PDFEngineError as exc:
            exporter.finalize_side_by_side_pdf(
                self.project.id,
                output_path,
                work_dir,
                None,
                engine_error=str(exc),
            )
            shutil.rmtree(work_dir, ignore_errors=True)
            self._show_pdf_failure(exporter)
            return
        self._start_pdf_process(exporter, output_path, work_dir, command)

    def _start_pdf_process(
        self,
        exporter: FullTranslationPDFExporter,
        output_path: Path,
        work_dir: Path,
        command: list[str],
    ) -> None:
        """
        Show progress and start Tectonic.

        Args:
            exporter: Exporter that wrote the LaTeX.
            output_path: Destination PDF.
            work_dir: Directory Tectonic writes into.
            command: Absolute program path plus arguments.

        """
        self._pdf_exporter = exporter
        self._pdf_output_path = output_path
        self._pdf_work_dir = work_dir
        self._pdf_job = PdfExportJob(self)
        self._pdf_dialog = QProgressDialog("Compiling PDF…", "Cancel", 0, 0, self)
        self._pdf_dialog.setWindowTitle("Export PDF")
        self._pdf_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._pdf_dialog.setMinimumDuration(0)
        self._pdf_dialog.setAutoClose(False)
        self._pdf_dialog.setAutoReset(False)
        self._pdf_job.status_text.connect(self._on_pdf_status)
        self._pdf_job.finished.connect(self._on_pdf_finished)
        self._pdf_dialog.canceled.connect(self._pdf_job.cancel)
        self.toolbar.export_btn.setEnabled(False)
        self._pdf_job.start(command[0], command[1:])
        self._pdf_dialog.show()

    @Slot(str)
    def _on_pdf_status(self, text: str) -> None:
        """
        Show the latest Tectonic line on the progress dialog.

        Args:
            text: One line of compiler output.

        """
        if self._pdf_dialog is not None:
            self._pdf_dialog.setLabelText(text)

    @Slot(bool, int, str, str)
    def _on_pdf_finished(
        self, cancelled: bool, code: int, stdout: str, stderr: str
    ) -> None:
        """
        Copy the PDF into place, or show the compile error.

        Args:
            cancelled: Whether the user stopped the compile.
            code: Process exit code. ``-1`` means the program did not start.
            stdout: Text Tectonic wrote to stdout.
            stderr: Text Tectonic wrote to stderr.

        """
        if self._pdf_dialog is not None:
            self._pdf_dialog.hide()
        work_dir = self._pdf_work_dir
        exporter = self._pdf_exporter
        output_path = self._pdf_output_path
        self._pdf_job = None
        self._pdf_dialog = None
        self.toolbar.export_btn.setEnabled(True)
        try:
            if work_dir is None or exporter is None or output_path is None:
                return
            if cancelled:
                self.main_window.messages.show_message("PDF export cancelled")
                return
            if self._accept_pdf(exporter, output_path, work_dir, code, stdout, stderr):
                self._open_exported_pdf(output_path)
            else:
                self._show_pdf_failure(exporter)
        finally:
            self._discard_pdf_work_dir()

    def _accept_pdf(  # noqa: PLR0913, PLR0917
        self,
        exporter: FullTranslationPDFExporter,
        output_path: Path,
        work_dir: Path,
        code: int,
        stdout: str,
        stderr: str,
    ) -> bool:
        """
        Turn a finished process into a PDF file.

        Args:
            exporter: Exporter that wrote the LaTeX.
            output_path: Destination PDF.
            work_dir: Directory Tectonic wrote into.
            code: Process exit code.
            stdout: Text Tectonic wrote to stdout.
            stderr: Text Tectonic wrote to stderr.

        Returns:
            ``True`` when ``output_path`` holds the PDF.

        """
        if code < 0:
            return exporter.finalize_side_by_side_pdf(
                self.project.id,
                output_path,
                work_dir,
                None,
                engine_error=stderr or "Failed to start the PDF engine.",
            )
        result = subprocess.CompletedProcess(
            args=[], returncode=code, stdout=stdout, stderr=stderr
        )
        return exporter.finalize_side_by_side_pdf(
            self.project.id, output_path, work_dir, result
        )

    def _open_exported_pdf(self, output_path: Path) -> None:
        """
        Tell the user the export worked and open the file.

        Args:
            output_path: PDF that was written.

        """
        self.main_window.messages.show_message("Exported successfully")
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(output_path.resolve()))):
            self.main_window.messages.show_warning(
                (
                    "The PDF was exported, but it could not be opened "
                    f"automatically.\n\n{output_path}"
                ),
                title="Open Exported PDF Failed",
            )

    def _show_pdf_failure(self, exporter: FullTranslationPDFExporter) -> None:
        """
        Show the exporter's last error.

        Args:
            exporter: Exporter that failed.

        """
        detail = exporter.last_error or "Unknown export error."
        self.main_window.messages.show_error(
            f"Export failed.\n\n{detail}",
            title="PDF Export Failed",
        )

    def _discard_pdf_work_dir(self) -> None:
        """Delete the temporary LaTeX directory, if this export still has one."""
        work_dir = self._pdf_work_dir
        self._pdf_work_dir = None
        if work_dir is not None:
            shutil.rmtree(work_dir, ignore_errors=True)
