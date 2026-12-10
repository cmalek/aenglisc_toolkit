"""Main application window."""

import sys
from collections.abc import Callable
from contextlib import suppress
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

from pydantic import ValidationError
from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QPoint,
    QSettings,
    QSignalBlocker,
    Qt,
    QTimer,
    Slot,
)
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QToolBar,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm.exc import DetachedInstanceError

from oeapp.commands import AnnotateTokenCommand
from oeapp.db import (
    drop_ui_db_idle,
    get_runtime_session,
    on_ui_db_idle,
    run_pragma_optimize,
    ui_db_busy,
)
from oeapp.exc import BackupFailed, MigrationFailed, UnknownDatabaseRevision
from oeapp.help.help_engine import HelpEngineError
from oeapp.models.annotation_json import AnnotationJson
from oeapp.models.idiom import Idiom
from oeapp.models.project import Project
from oeapp.models.remembered_annotation import (
    AmbiguousRememberedSpellingError,
    RememberedAnnotation,
)
from oeapp.services import (
    AnnotationPropagationService,
    AutosaveService,
    BackupService,
    DOCXExporter,
    MigrationService,
    ProjectExporter,
    ProjectImporter,
    ReadingTextExporter,
)
from oeapp.services.backup import LAST_APP_VERSION_KEY
from oeapp.services.logs import get_logger
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.state import AppContext
from oeapp.ui.breadcrumb_bar import BreadcrumbBar
from oeapp.ui.change_failure import (
    SAVE_FAILED_TEXT,
    confirm_quit_with_unsaved,
    dialog_not_saved_text,
)
from oeapp.ui.dialogs import (
    BackupsViewDialog,
    DeleteProjectDialog,
    EditModeNoticeDialog,
    EditProjectDialog,
    ImportProjectDialog,
    MigrationFailureDialog,
    NewProjectDialog,
    OpenProjectDialog,
    RememberedAnnotationsDialog,
    RestoreDialog,
    SettingsDialog,
    UnknownRevisionDialog,
)
from oeapp.ui.dialogs.help_center_dialog import HelpCenterDialog
from oeapp.ui.dock_title_bar import DockTitleBar
from oeapp.ui.edit_mode_guard import EditModeGuard
from oeapp.ui.main_toolbar import MainToolbar
from oeapp.ui.menus import MainMenu
from oeapp.ui.project_workspace import ProjectUI
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.search_controller import SearchController
from oeapp.ui.search_field import SearchField
from oeapp.ui.search_scope import SearchScope
from oeapp.ui.section_navigator import SectionNavigator
from oeapp.ui.sentence_actions import SentenceAction
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.session_task import (
    SessionTaskSignals,
    run_session_task,
    start_session_task,
)
from oeapp.ui.shortcuts import GlobalShortcuts
from oeapp.ui.theming import Palette, theme
from oeapp.ui.token_actions import TokenActionMenu
from oeapp.ui.token_details_sidebar import TokenDetailsSidebar
from oeapp.ui.window_state_store import WindowStateStore
from oeapp.utils import get_logo_pixmap

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent

    from oeapp.models.annotation import Annotation
    from oeapp.models.token import Token


def _export_json(project_id: int, file_path: str) -> None:
    """
    Export one project to JSON on the worker session.

    Args:
        project_id: Project to export.
        file_path: Destination path.

    """
    ProjectExporter().export_project_json(project_id, file_path)


def _import_project(file_path: str) -> tuple[int, bool]:
    """
    Import a project on the worker session.

    Args:
        file_path: JSON file to import.

    Returns:
        The new project's id and whether its name was changed.

    """
    project, renamed = ProjectImporter().import_project_json(file_path)
    return int(project.id), bool(renamed)


def _export_docx(project_id: int, file_path: str) -> bool:
    """
    Export one project to DOCX on the worker session.

    Args:
        project_id: Project to export.
        file_path: Destination path.

    Returns:
        Whether the export wrote the file.

    """
    return DOCXExporter().export(project_id, Path(file_path))


def _write_reading_text(project_id: int, file_path: str, *, translation: bool) -> None:
    """
    Render a reading-text file on the worker session.

    Args:
        project_id: Project to render.
        file_path: Destination path.

    Keyword Args:
        translation: Render the modern-English text when true.

    Raises:
        ValueError: If the project is missing or the file cannot be written.

    """
    session = get_runtime_session()
    project = Project.get(project_id, session=session)
    if project is None:
        msg = "Project not found"
        raise ValueError(msg)
    exporter = ReadingTextExporter()
    if translation:
        text = exporter.render_translation(project)
    else:
        text = exporter.render_old_english(project)
    exporter.write_utf8(Path(file_path), text)


def _create_backup(service: BackupService) -> Path:
    """
    Create a database backup on the worker session.

    Args:
        service: Backup service. The snapshot uses its own SQLite connection.

    Returns:
        The backup file. Callers use :attr:`pathlib.Path.name` in the dialog.

    """
    return service.create_backup()


class MainWindow(QMainWindow):
    """
    Main application window.

    The window builds the shell, owns search, and scrolls between sentence
    cards. Menu commands for export, backup, and annotation live on
    :class:`MainWindowActions`.

    Args:
        app_context: App context.

    """

    #: Main window geometry
    MAIN_WINDOW_GEOMETRY: Final[tuple[int, int, int, int]] = (100, 100, 1600, 800)
    #: Sidebar Width
    SIDEBAR_WIDTH: Final[int] = 350
    #: Milliseconds before retrying an autosave failure report while a dialog is open.
    AUTOSAVE_FAILURE_RETRY_MS: Final[int] = 500
    #: Status bar hint shown once when details render into a hidden dock
    HIDDEN_HINT: Final[str] = (
        "Word details are hidden. Show them with View > Word Details."
    )
    #: Status bar text when Edit annotation targets a sentence not loaded.
    NOT_ON_SCREEN_TEXT: Final[str] = "That sentence is not on screen"
    #: Status bar text when the dock asks to edit a sentence in edit mode.
    EDITING_TEXT: Final[str] = "Finish editing the sentence first"
    #: Sidebar Style
    #: Status bar text while a close waits for a background database task.
    CLOSE_WAITING_TEXT: Final[str] = (
        "Finishing a background task. The window will close when it is done."
    )

    def __init__(self, app_context: AppContext | None = None) -> None:
        """
        Initialize the instance.

        Args:
            app_context: App context.

        """
        super().__init__()
        #: Messages
        self.messages = Messages(self)
        #: Backup service
        self.backup_service = BackupService()
        #: Backup check timer
        self.backup_timer: QTimer | None = None
        #: In-flight automatic backup, if one is running.
        self._auto_backup: SessionTaskSignals | None = None

        # Handle migrations with backup/restore on failure
        # Note: session is created after migrations to avoid issues
        self._handle_migrations()
        # Best-effort planner/statistics maintenance after DB is ready.
        with suppress(Exception):
            run_pragma_optimize()

        #: Sentence cards
        self.sentence_cards: list[SentenceCard] = []
        #: Stable application context.
        self.app_context = app_context or AppContext()
        self.app_context.set_main_window(self)
        #: Search state and match navigation.
        self.search_controller = SearchController(self, self.app_context)
        #: Menu commands for export, backup, and annotation.
        self.action_service = MainWindowActions(
            self, self.app_context, self.backup_service
        )
        #: Remember/propagate actions shared by token menus.
        self.token_actions = TokenActionMenu(
            self.action_service, lambda: self.app_context.current_project_id
        )
        #: Whether the window is saving or tearing down to close; a failed
        #: save then asks about quitting instead of showing the warning.
        self._closing = False
        #: One-shot idle callback that closes the window after a background
        #: task, while a close is deferred.
        self._close_when_idle: Callable[[], None] | None = None
        #: Autosave service
        self.autosave_service: AutosaveService | None = AutosaveService(
            self.action_service.autosave
        )
        self.autosave_service.failed.connect(self._on_autosave_failed)

        #: Count of sentence cards in edit mode
        self._edit_mode_count = 0
        #: Non-modal help center dialog.
        self._help_dialog: HelpCenterDialog | None = None
        theme().changed.connect(self._on_theme_changed)
        #: Content layout.
        self.content_layout: QVBoxLayout | None = None
        # Build the main window
        self.build()

        # Setup backup checking
        self._setup_backup_checking()

    def build(self) -> None:
        """
        Build the main window.

        - Setup the main window.
        - Initialize the project UI class.
        - Setup the main menu.
        - Setup global shortcuts.

        """
        self.build_main_window()
        # Create the project UI.  This has to be done after the main window is
        # built because various widgets need to exist in the main window so that
        # the project UI can access them.
        self.project_ui = ProjectUI(self)
        self.main_menu = MainMenu(self)
        self.main_menu.build()
        GlobalShortcuts(self).execute()

    def build_main_window(self) -> None:
        """
        Set up the main window.
        """
        # Create the QApplicaiton
        self.create_application()

        # Content column: the sentence-card scroll area. It is the central
        # widget; the header spans the full window above it and the dock.
        content_column = QWidget()
        self.main_content_layout = QVBoxLayout(content_column)
        self.main_content_layout.setContentsMargins(0, 0, 0, 0)
        self.main_content_layout.setSpacing(0)

        #: Current chapter and section, and stepping between them.
        self.navigator = SectionNavigator(self)
        self.navigator.chapter_changed.connect(self._on_chapter_changed)
        self.navigator.section_changed.connect(self._on_section_changed)

        # Build the single toolbar: breadcrumb, search, Full translation.
        self.toolbar = self.build_toolbar()
        self.header_toolbar = self._add_header_toolbar(self.toolbar)
        # Create the main content area.  This is a scroll area that contains the
        # sentence cards.

        self.main_column = self.build_main_content_area()
        self.content_layout = self.build_main_content(
            self.main_column, self.main_content_layout
        )

        self.setCentralWidget(content_column)

        #: Dock holding the token details sidebar.
        self.token_details_dock = self.build_sidebar_area()
        self.token_details_sidebar = cast(
            "TokenDetailsSidebar", self.token_details_dock.widget()
        )
        self.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea, self.token_details_dock
        )
        #: Whether the hidden-dock hint was shown this session.
        self._hidden_hint_shown = False
        self.token_details_sidebar.rendered.connect(self._on_details_rendered)
        # The minimum depends on whether the dock is docked, floating or
        # hidden, so re-check the screen cap whenever that changes.
        self.token_details_dock.visibilityChanged.connect(self._cap_minimum_size)
        self.token_details_dock.topLevelChanged.connect(self._cap_minimum_size)

        self.show_empty(self.content_layout)

        # Defaults first, then whatever the user saved last time.
        self.apply_default_layout()
        #: Saves and restores the window geometry and dock state.
        self.window_state = WindowStateStore(
            self, self.app_context.settings, self.apply_default_layout
        )
        self.window_state.restore()
        self.header_toolbar.show()  # a saved state must not hide the header
        self._cap_minimum_size()

    def _add_header_toolbar(self, header: MainToolbar) -> QToolBar:
        """
        Place the header in a window-level top toolbar.

        A top toolbar area spans the full window width, so the card stack
        and the details dock both sit beneath it (ADR 0029).

        Args:
            header: The 56 px header row to host.

        Returns:
            QToolBar: The fixed, non-closable toolbar hosting ``header``.

        Side Effects:
            Adds the toolbar to the top toolbar area.

        """
        bar = QToolBar(self)
        bar.setObjectName("main_header")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        # Keep the header out of the dock title bar's popup (it cannot be hidden).
        bar.toggleViewAction().setVisible(False)
        bar.addWidget(header)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
        return bar

    def _on_details_rendered(self) -> None:
        """
        Hint once per session that details rendered into a hidden dock.

        Side Effects:
            Shows a status bar message the first time only.
        """
        if self._hidden_hint_shown or not self.token_details_dock.isHidden():
            return
        self._hidden_hint_shown = True
        self.messages.show_message(self.HIDDEN_HINT, 6000)

    def _cap_minimum_size(self, *_args: object) -> None:
        """
        Keep the window's minimum within the screen's usable area.

        Runs at build time and whenever the dock is shown, hidden, floated
        or re-docked, because Qt's own minimum changes with the dock.

        Args:
            *_args: Ignored; lets Qt signals with a bool argument connect.

        Side Effects:
            Clears any earlier cap, then sets a minimum size only when Qt's
            own minimum is larger than the screen, so the minimum otherwise
            follows the dock.

        """
        self.setMinimumSize(0, 0)
        hint = self.minimumSizeHint()
        bounded = ScreenFit.for_widget(self).bound_minimum(hint)
        if bounded != hint:
            self.setMinimumSize(bounded)

    def apply_default_layout(self) -> None:
        """
        Size the window for first run and put the details dock back on the right.

        The size is ``MAIN_WINDOW_GEOMETRY``'s width and height, capped to
        the screen (see ``ScreenFit.default_geometry``).

        Side Effects:
            Leaves maximized state, moves and resizes the window, and
            re-docks and resizes the details dock. This also recovers a
            dock that was floating, hidden or off screen.
        """
        fit = (
            ScreenFit.for_widget(self)
            if self.isVisible()
            else ScreenFit.for_launch_screen()
        )
        if self.isVisible():
            self.showNormal()
        geometry = fit.default_geometry(*self.MAIN_WINDOW_GEOMETRY[2:])
        self.setGeometry(geometry)
        dock = self.token_details_dock
        self.removeDockWidget(dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        dock.setFloating(False)
        dock.show()
        # Before the window is shown this gives the requested width; right
        # after show() it is ignored until events run (ADR 0018 spike).
        self.resizeDocks([dock], [self.SIDEBAR_WIDTH], Qt.Orientation.Horizontal)
        self.header_toolbar.show()
        self._cap_minimum_size()

    def build_toolbar(self) -> MainToolbar:
        """
        Build the toolbar and wire the search field.

        Returns:
            MainToolbar: The toolbar holding breadcrumb, search and the Full
            translation button.

        """
        #: Blocks navigation and search while a sentence is in OE edit mode.
        self.edit_guard = EditModeGuard(
            lambda: self.sentence_cards,
            lambda text: self.messages.show_message(text),  # noqa: PLW0108
            self._queue_edit_notice,
            self.EDITING_TEXT,
        )
        self.token_actions.blocked = self.edit_guard.blocked
        #: Breadcrumb showing and driving the current chapter and section.
        self.breadcrumb = BreadcrumbBar(self.navigator, blocked=self.edit_guard.blocked)
        #: Search control: scope chip, query box, counter and clear.
        self.search_field = SearchField()
        #: Query box of :attr:`search_field`.
        self.search_input = self.search_field.line_edit
        #: ``position / results`` counter of :attr:`search_field`.
        self.search_counter_label = self.search_field.counter_label
        #: Clear button of :attr:`search_field`.
        self.search_clear_button = self.search_field.clear_button
        self.search_input.textChanged.connect(self._on_search_text_changed)
        # Lambdas look the controller method up per call, so tests can patch it.
        self.search_input.returnPressed.connect(
            lambda: self._search_step("focus_current_match")
        )
        self.search_input.previous_match_requested.connect(
            lambda: self._search_step("prev_match")
        )
        self.search_input.escape_pressed.connect(self._on_clear_search_clicked)
        self.search_input.focus_changed.connect(self._on_search_focus_changed)
        self.search_clear_button.clicked.connect(self._on_clear_search_clicked)
        self.search_field.scope_changed.connect(self._on_search_scope_changed)
        # ``main_menu`` is built after the window, so look it up at click time.
        return MainToolbar(
            self.breadcrumb,
            self.search_field,
            lambda: self.main_menu.view_menu_obj._show_full_translation(),  # noqa: PLW0108
        )

    @property
    def search_scope(self) -> SearchScope:
        """
        Return the scope selected in the search bar.

        Returns:
            The selected search scope.

        """
        return self.search_field.scope

    def set_search_scope(self, scope: SearchScope) -> None:
        """
        Select a scope in the search bar.

        Args:
            scope: The scope to select.

        Side Effects:
            Selects the scope on the search field's chip; a changed scope
            re-runs the search.

        """
        self.search_field.set_scope(scope)

    def _on_search_text_changed(self, text: str) -> None:
        """
        Handle search text change.

        Args:
            text: Text.

        """
        # Clearing the box is harmless; only a query is refused.
        if text and self._refuse_search():
            with QSignalBlocker(self.search_input):
                self.search_input.clear()
            return
        self.search_controller.perform_search(text, self.search_scope)
        if self.search_controller.search_results:
            self.search_controller.schedule_reveal()

    def _refuse_search(self) -> bool:
        """
        Refuse a search while a sentence is being edited.

        Returns:
            ``True`` when a card is in Old English edit mode.

        Side Effects:
            When refused, queues returning focus to the editing card (before
            the guard's feedback, so a notice never leaves focus in the
            search box), then gives the guard's feedback.

        """
        cards = self.edit_guard.editing_cards()
        if cards:
            editor = cards[0].oe_text_edit
            QTimer.singleShot(0, editor, editor.setFocus)
        return self.edit_guard.blocked("search")

    def _search_step(self, name: str) -> None:
        """
        Call a search controller method unless a sentence is being edited.

        Args:
            name: Name of the :class:`SearchController` method, looked up per
                call.

        """
        if not self._refuse_search():
            getattr(self.search_controller, name)()

    def _queue_edit_notice(self) -> None:
        """
        Show the edit-mode notice on the next event-loop turn.

        Deferring lets the focus change that triggered it finish first, so
        closing the notice does not count as a new attempt.

        Side Effects:
            Queues :meth:`_show_edit_notice`, dropped if the window is gone.

        """
        QTimer.singleShot(0, self, self._show_edit_notice)

    def _show_edit_notice(self) -> None:
        """
        Run the edit-mode notice dialog and delete it.

        Side Effects:
            Opens a modal dialog, then schedules it for deletion.

        """
        dialog = EditModeNoticeDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def _on_search_focus_changed(self, focused: bool) -> None:
        """
        Refuse focus in the query box while a sentence is being edited.

        Args:
            focused: Whether the query box gained focus.

        Side Effects:
            See :meth:`_refuse_search`.

        """
        if focused:
            self._refuse_search()

    def _on_search_scope_changed(self, _scope: object = None) -> None:
        """
        Handle search scope change.

        Args:
            _scope: Ignored; the new scope is read from :attr:`search_scope`.

        Side Effects:
            Ends the open Typed Run.

        """
        if self.search_input.text() and self._refuse_search():
            return
        self.app_context.typed_run.end()
        self.search_controller.perform_search(
            self.search_input.text(), self.search_scope
        )
        if self.search_controller.search_results:
            self.search_controller.schedule_reveal()

    def _on_clear_search_clicked(self) -> None:
        """Handle clear search button click."""
        self.search_controller.clear_search(restore_origin_focus=True)

    def _clear_search_without_focus_restore(self) -> None:
        """Clear search state without restoring origin focus."""
        self.search_controller.clear_search(restore_origin_focus=False)

    def focus_search_input(self) -> None:
        """
        Focus the search input, unless a sentence is in Old English edit mode.

        Side Effects:
            Ends the open Typed Run. While a card is edited, gives the edit
            guard's feedback instead.

        """
        if self.edit_guard.blocked("search"):
            return
        self.app_context.typed_run.end()
        self.search_input.setFocus()
        self.search_input.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.search_input.setFocus(Qt.FocusReason.OtherFocusReason)

    def scroll_to_end(self) -> None:
        """
        Scroll to the last sentence card and focus it.

        This is the event handler for the Shift+Down shortcut.
        """
        if self.sentence_cards:
            card = self.sentence_cards[-1]
            self.ensure_visible(card)
            card.oe_text_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            card.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def on_escape_pressed(self) -> None:
        """
        Handle escape key press.

        This is the event handler for the Escape shortcut.
        """
        if self.search_input.text():
            self._on_clear_search_clicked()
            return

        current = self.project_ui.selection.current
        if current is not None and current.oe_text_edit.in_edit_mode:
            current.perform_action(SentenceAction.CANCEL_EDIT)
            return

        for card in self.sentence_cards:
            card.oe_text_edit.unhighlight()

        self.token_details_sidebar.clear_sidebar()
        self.project_ui.selection.clear()

    def scroll_to_start(self) -> None:
        """
        Scroll to the first sentence card and focus it.

        This is the event handler for the Shift+Up shortcut.
        """
        if self.sentence_cards:
            card = self.sentence_cards[0]
            self.ensure_visible(card)
            card.oe_text_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            card.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def _on_chapter_changed(self, chapter_id: int) -> None:
        """
        Handle the user moving to another chapter.

        Args:
            chapter_id: The chapter now current in the navigator.

        Side Effects:
            Ends the open Typed Run and sets the current chapter id. When the
            chapter has no sections, clears the current section id and the
            shown sentence cards.

        """
        self.app_context.typed_run.end()
        self.app_context.current_chapter_id = chapter_id
        if self.navigator.current_section_id is None:
            self.app_context.current_section_id = None
            self.project_ui.show_no_section()

    def _on_section_changed(self, section_id: int) -> None:
        """
        Handle the user moving to another section.

        Args:
            section_id: The section now current in the navigator.

        Side Effects:
            Ends the open Typed Run, shows the section, and focuses its first
            Old English editor.

        """
        self.app_context.typed_run.end()
        self.app_context.current_section_id = section_id
        self.project_ui.load_section(section_id)
        self.focus_section_start()

    def focus_section_start(self) -> None:
        """
        Focus the Old English editor of the first sentence card shown.

        Side Effects:
            On the next event-loop turn, once the new cards are shown, scrolls
            to the first card and moves keyboard focus to it.

        """
        QTimer.singleShot(0, self, self.scroll_to_start)

    def keyPressEvent(self, event: "QKeyEvent") -> None:  # noqa: N802
        """
        Handle global key presses, like Escape to clear search.

        Args:
            event: The key event

        """
        if event.key() == Qt.Key.Key_Escape and self.search_input.text():
            self._on_clear_search_clicked()
            event.accept()
            return
        super().keyPressEvent(event)

    def update_search_ui_state(self, is_editing: bool) -> None:
        """
        Track how many sentence cards are in edit mode.

        Controls are not disabled by edit mode; the edit guard answers them
        (ADR 0029). When the last card leaves edit mode the guard's count of
        blocked attempts resets.

        Args:
            is_editing: Whether any sentence card is in edit mode

        """
        if is_editing:
            self._edit_mode_count += 1
        else:
            self._edit_mode_count = max(0, self._edit_mode_count - 1)

        if self._edit_mode_count == 0:
            self.edit_guard.reset()

    def create_application(self) -> None:
        """
        Build the QApplication window.
        """
        self.setWindowTitle("Ænglisc Toolkit")
        # Set window icon from application icon
        app = QApplication.instance()
        if isinstance(app, QApplication) and not app.windowIcon().isNull():
            self.setWindowIcon(app.windowIcon())

    def show_empty(self, layout: QVBoxLayout) -> None:
        """
        Show the empty state.

        Args:
            layout: Layout.

        """
        # Status bar for autosave status
        self.messages.show_message("Ready")
        welcome_label = QLabel(
            "Welcome to Ænglisc Toolkit\n\nUse File → New Project to get started"
        )
        welcome_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_label.setProperty("role", "welcome")
        welcome_font = welcome_label.font()
        welcome_font.setPointSize(14)
        welcome_label.setFont(welcome_font)
        layout.addWidget(welcome_label)

    def build_main_content_area(self) -> QScrollArea:
        """
        Build the main content area scroll area.  This is where the sentence
        cards are located, and takes up the majority of the main window.

        Returns:
            QScrollArea: The main content area scroll area

        """
        # Left column: scroll area with sentence cards
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        return scroll_area

    def build_main_content(
        self, container: QScrollArea, layout: QVBoxLayout
    ) -> QVBoxLayout:
        """
        Build the main content area layout.  This is where the sentence cards
        are located.

        Args:
            container: The container to add the main content to
            layout: The layout to add the main content to

        Returns:
            QVBoxLayout: The main content area layout

        """
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        container.setWidget(content_widget)
        layout.addWidget(container, stretch=1)
        return content_layout

    def build_sidebar_area(self) -> QDockWidget:
        """
        Build the dock that holds the token details sidebar.

        The sidebar is not pinned to a fixed width, so the user can drag the
        dock edge to trade space with the sentence column. The dock can be
        hidden, floated and moved between the left and right edges.

        Returns:
            QDockWidget: The dock, holding the ``TokenDetailsSidebar``.

        """
        sidebar = TokenDetailsSidebar()
        sidebar.setObjectName("sidebar")
        sidebar.set_token_actions(self.token_actions)
        sidebar.edit_annotation_requested.connect(self._on_edit_annotation_requested)
        # The title bar shows "Word details" with the float and close
        # buttons; the View menu entry and screen readers use the same name.
        dock = QDockWidget(self)
        dock.toggleViewAction().setText("Word Details")
        dock.setAccessibleName("Word Details")
        dock.setTitleBarWidget(DockTitleBar(dock, "Word details"))
        dock.setObjectName("token_details_dock")
        dock.setWidget(sidebar)
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        # A floating dock is a tool window, which macOS hides while another
        # application is active unless told otherwise.
        dock.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, on=True)
        return dock

    def _on_edit_annotation_requested(self, target: "Token | Idiom") -> None:
        """
        Open the annotation modal for what the details dock shows.

        The same modal as double-click or Enter on the token or idiom, opened
        through the loaded card's controller.

        Args:
            target: The ``Token`` or ``Idiom`` shown in the details dock.

        Side Effects:
            Opens the annotation modal. Shows a status message when the
            sentence's card is not loaded (or the target is gone), and the
            edit guard's feedback while any card is in Old English edit mode.

        """
        try:
            sentence_id: int | None = target.sentence_id
        except (InvalidRequestError, DetachedInstanceError):
            sentence_id = None
        card = (
            None
            if sentence_id is None
            else self.project_ui.find_sentence_card(sentence_id)
        )
        if card is None:
            self.messages.show_message(self.NOT_ON_SCREEN_TEXT)
            return
        if self.edit_guard.blocked("edit annotation"):
            return
        if isinstance(target, Idiom):
            card.controller.open_idiom_modal(target)
        else:
            card.controller.open_token_modal(target)

    def closeEvent(self, event) -> None:  # noqa: N802
        """
        Handle window close event.

        Keeps the window layout first. While a background database task runs
        the close waits for it. Unsaved work is saved; if that fails the user
        chooses between keeping working and quitting (ADR 0023 D10).

        Args:
            event: Event.

        """
        # Save first: nothing below may stop the layout from being kept.
        self.window_state.save()
        if ui_db_busy():
            self._close_after_background_task(event)
            return
        if self.autosave_service is not None and self._has_unsaved_work():
            # Ignore first, so nothing that raises below can close the window.
            event.ignore()
            if not self._save_before_close():
                return
            event.accept()
        self._closing = True
        self._tear_down_for_close()
        super().closeEvent(event)

    def _has_unsaved_work(self) -> bool:
        """
        Report whether closing now would lose work.

        Returns:
            ``True`` for a pending or failed autosave, or for new, changed or
            deleted objects on the runtime session.

        """
        if self.autosave_service is not None and self.autosave_service.has_unsaved:
            return True
        session = get_runtime_session()
        return bool(session.new or session.dirty or session.deleted)

    def _close_after_background_task(self, event) -> None:
        """
        Ignore this close and close again once the background task is done.

        A second close while waiting registers nothing new.

        Args:
            event: The close event to ignore.

        Side Effects:
            Shows a status message and registers a one-shot idle callback.

        """
        event.ignore()
        self.messages.show_message(self.CLOSE_WAITING_TEXT, duration=0)
        if self._close_when_idle is not None:
            return

        def close_when_idle() -> None:
            drop_ui_db_idle(close_when_idle)
            self._close_when_idle = None
            with suppress(RuntimeError):
                # The window may already be deleted.
                self.close()

        self._close_when_idle = close_when_idle
        on_ui_db_idle(close_when_idle)

    def _save_before_close(self) -> bool:
        """
        Save unsaved work before closing; ask the user if that fails.

        Side Effects:
            Commits through the autosave service. On failure rolls back the
            runtime session and asks; on "Keep Working" reloads the project
            from the database. ``_closing`` is reset unless the window closes,
            even when a step raises.

        Returns:
            ``True`` if the window should close.

        """
        service = self.autosave_service
        assert service is not None  # noqa: S101
        self._closing = True
        close = False
        try:
            close = service.save_now() or self._ask_after_failed_save()
        finally:
            if not close:
                self._closing = False
        if not close:
            self._show_saved_state(service)
        return close

    def _ask_after_failed_save(self) -> bool:
        """
        Roll back the failed close-time save and ask whether to quit anyway.

        Side Effects:
            Rolls back the runtime session and shows the quit question.

        Returns:
            ``True`` if the user chose to quit without saving.

        """
        get_runtime_session().rollback()
        return confirm_quit_with_unsaved(self)

    def _show_saved_state(self, service: AutosaveService) -> None:
        """
        Rebuild the screen from the database after the user kept working.

        A failing rebuild is logged; the window stays open regardless.

        Args:
            service: The autosave service whose failed state to clear.

        Side Effects:
            Reloads the project and clears the service's failed state.

        """
        try:
            self.reload_project()
        except Exception:  # noqa: BLE001
            get_logger(__name__).exception("close.reload_failed")
        finally:
            service.acknowledge_failure()

    def discard_unsaved_work(self) -> None:
        """
        Drop unsaved work so the next close neither saves nor asks.

        Used after a restore has overwritten the database file: nothing held
        in memory may be written into the restored copy.

        Side Effects:
            Cancels the autosave service, rolls back the runtime session and
            removes every object from it.

        """
        if self.autosave_service is not None:
            self.autosave_service.cancel()
        session = get_runtime_session()
        session.rollback()
        session.expunge_all()

    def _tear_down_for_close(self) -> None:
        """
        Stop the window's timers and services once it has decided to close.

        Side Effects:
            Cancels the search reveal, stops the backup timer, drops the
            autosave service and any deferred-close callback, and runs a
            best-effort ``PRAGMA optimize``.

        """
        self.search_controller.cancel_reveal()
        if self._close_when_idle is not None:
            drop_ui_db_idle(self._close_when_idle)
            self._close_when_idle = None
        # Stop backup timer
        if self.backup_timer:
            self.backup_timer.stop()
            self.backup_timer.deleteLater()
            self.backup_timer = None
        # Stop autosave service
        if self.autosave_service:
            self.autosave_service.cancel()
            self.autosave_service = None
        # Keep this non-blocking on shutdown.
        with suppress(Exception):
            run_pragma_optimize()

    @Slot(object)
    def _on_autosave_failed(self, error: object) -> None:
        """
        Report a failed autosave and show what is saved (ADR 0023 D10).

        A failure while closing is handled by :meth:`closeEvent` instead.

        Args:
            error: The exception the save raised.

        Side Effects:
            Rolls back the runtime session, reloads the project and shows the
            warning, then clears the autosave service's failed state. While a
            modal dialog is open it waits and tries again.

        """
        if self._closing:
            return
        if QApplication.activeModalWidget() is not None:
            # A dialog is open: reloading now would rebuild the cards behind it
            # and roll back what it is editing. The failed state stays set, so
            # nothing is lost by waiting until the dialog closes.
            QTimer.singleShot(
                self.AUTOSAVE_FAILURE_RETRY_MS, lambda: self._on_autosave_failed(error)
            )
            return
        get_runtime_session().rollback()
        self.app_context.failure_reporter.report(
            error=error if isinstance(error, BaseException) else None,
            action="Saving the project",
            text=SAVE_FAILED_TEXT,
        )
        if self.autosave_service is not None:
            self.autosave_service.acknowledge_failure()

    def reload_main_window(self) -> None:
        """
        Repaint the main window.
        """
        self.main_column.update()
        self.update()

    def clear_selected_tokens(self) -> None:
        """
        Clear the selected tokens from all sentence cards.
        """
        for card in self.sentence_cards:
            card.reset_selected_token()

    def _handle_migrations(self) -> None:
        """
        Handle database migrations with automatic backup and restore on failure.
        """
        settings = QSettings()
        migration_service = MigrationService()
        try:
            result = migration_service.migrate()
        except UnknownDatabaseRevision as e:
            UnknownRevisionDialog(self, e).execute()
            sys.exit(1)
        except MigrationFailed as e:
            dialog = MigrationFailureDialog(
                self,
                e.error,
                e.backup_app_version,
                restored=e.restored,
                backup_path=e.backup_path,
                database_path=e.database_path,
            )
            if e.restored:
                settings.setValue(
                    "migration/last_working_version",
                    e.backup_migration_version,
                )
            dialog.execute()
            sys.exit(1)

        if result.migration_version:
            settings.setValue(
                "migration/last_working_version",
                result.migration_version,
            )
        if result.app_version:
            settings.setValue(
                LAST_APP_VERSION_KEY,
                result.app_version,
            )

    def _setup_backup_checking(self) -> None:
        """Setup periodic backup checking."""
        # Check every 5 minutes if backup is needed
        self.backup_timer = QTimer(self)
        self.backup_timer.timeout.connect(self._check_backup)
        self.backup_timer.start(5 * 60 * 1000)  # 5 minutes in milliseconds

        # Also check on startup
        self._check_backup()

    def _check_backup(self) -> None:
        """Check if backup is needed and create one if so."""
        if (
            ui_db_busy()
            or self._auto_backup is not None
            or not self.backup_service.should_backup()
        ):
            return
        self.messages.show_message("Backing up…", duration=10000)
        self._auto_backup = start_session_task(
            self,
            partial(_create_backup, self.backup_service),
            self._on_auto_backup_ok,
            self._on_auto_backup_failed,
        )

    @Slot(object)
    def _on_auto_backup_ok(self, backup_path: object) -> None:
        """
        Report a finished automatic backup.

        Args:
            backup_path: Path of the backup file.

        """
        self._auto_backup = None
        if backup_path:
            self.messages.show_message("Backup created", duration=2000)

    @Slot(object)
    def _on_auto_backup_failed(self, exc: object) -> None:
        """
        Report an automatic backup that failed.

        Args:
            exc: Exception raised while backing up.

        """
        self._auto_backup = None
        self.messages.show_error(f"Failed to create backup.\n{exc}")

    def _show_startup_dialog(self) -> None:
        """
        Show the appropriate startup dialog based on whether projects exist.

        - If there are no projects in the database, show NewProjectDialog.
        - If there are projects, show OpenProjectDialog.
        """
        session = get_runtime_session()
        # Check if there are any projects in the database
        if bool(Project.first(session=session)) and self.app_context.session:
            # Projects exist, show OpenProjectDialog
            OpenProjectDialog(self).execute()
        else:
            # No projects exist, show NewProjectDialog
            NewProjectDialog(self).execute()

    def ensure_visible(self, widget: QWidget) -> None:
        """
        Ensure a widget is visible.

        Args:
            widget: Widget to ensure visible

        """
        content_widget = self.main_column.widget()
        if content_widget is None:
            return

        # Apply pending layout requests so the scroll range is current.
        QCoreApplication.sendPostedEvents(content_widget, QEvent.Type.LayoutRequest)
        viewport_height = self.main_column.viewport().height()
        scrollbar = self.main_column.verticalScrollBar()
        if viewport_height <= 0:
            self.main_column.ensureWidgetVisible(widget)
            return

        widget_top = widget.mapTo(content_widget, QPoint(0, 0)).y()
        widget_bottom = widget_top + widget.height()
        viewport_top = scrollbar.value()
        viewport_bottom = viewport_top + viewport_height
        top_padding = 8

        # Prefer full-card visibility when the card fits in the viewport.
        if widget.height() <= viewport_height:
            if widget_top < viewport_top or widget_bottom > viewport_bottom:
                target = max(
                    scrollbar.minimum(),
                    min(widget_top - top_padding, scrollbar.maximum()),
                )
                scrollbar.setValue(target)
            return

        # Fallback for very tall cards: keep the top of the card visible.
        if widget_top < viewport_top or widget_top > viewport_bottom:
            target = max(
                scrollbar.minimum(),
                min(widget_top - top_padding, scrollbar.maximum()),
            )
            scrollbar.setValue(target)

    def show_help(self, topic: str | None = None) -> None:
        """
        Show help dialog.

        Args:
            topic: Optional topic to display initially

        """
        if self._help_dialog and self._help_dialog.isVisible():
            self._help_dialog.show_topic(topic)
            self._help_dialog.raise_()
            self._help_dialog.activateWindow()
            return

        try:
            self._help_dialog = HelpCenterDialog(topic=topic, parent=self)
        except (FileNotFoundError, HelpEngineError) as error:
            self.messages.show_error(str(error), title="Help Unavailable")
            return

        self._help_dialog.show()

    def _on_theme_changed(self, palette: Palette) -> None:  # noqa: ARG002
        """
        Refresh the help center, whose HTML bakes palette colors, on a theme change.

        Args:
            palette: The newly active palette.

        Side Effects:
            Re-renders the open help dialog's stylesheet.

        """
        if self._help_dialog is not None:
            self._help_dialog.refresh_theme()

    def show_settings_dialog(self) -> None:
        """
        Show settings dialog.
        """
        dialog = SettingsDialog(self)
        dialog.execute()
        # Clear search after settings changes as they may affect display/tokenization
        self._clear_search_without_focus_restore()

    def show_restore_dialog(self) -> None:
        """
        Show restore dialog.

        Refused while a sentence is in Old English edit mode: a restore
        reloads the open project and would drop the edit.
        """
        if self.edit_guard.blocked("restore"):
            return
        session = get_runtime_session()
        dialog = RestoreDialog(self)
        dialog.execute()
        # After restore, we may need to reload
        project_id = self.app_context.current_project_id
        if project_id is not None:
            project = Project.get(project_id, session=session)
            if project:
                self.project_ui.load(project)
                self.main_menu.file_menu_obj.update_reading_export_enabled(project)

    def show_backups_dialog(self) -> None:
        """
        Show backups view dialog.
        """
        dialog = BackupsViewDialog(self)
        dialog.execute()

    def save_project(self) -> None:
        """
        Save the current project.
        """
        self.project_ui.save()

    def load_project(self, project: Project) -> None:
        """
        Load the the project.

        Args:
            project: Project to load

        """
        self.project_ui.load(project)
        self.token_details_sidebar.show_empty()
        self.main_menu.file_menu_obj.update_reading_export_enabled(project)

    def reload_project(self, sentence_id: int | None = None) -> None:
        """
        Reload the entire project structure from database.

        This is needed after structural changes like merge/undo merge
        that change the number of sentences.

        Args:
            sentence_id: When set, reopen this sentence's section instead of
                the first section.

        Side Effects:
            Refreshes the Old English/Translation export enablement, since
            reload bypasses :meth:`load_project` (e.g. Append OE text).

        """
        session = get_runtime_session()
        self.project_ui.reload(sentence_id=sentence_id)
        project_id = self.app_context.current_project_id
        if project_id is not None:
            project = Project.get(project_id, session=session)
            if project:
                self.main_menu.file_menu_obj.update_reading_export_enabled(project)

    def refresh_project(self) -> None:
        """
        Refresh all the sentence cards from the database.

        - If the current project ID is not set, do nothing.
        - Reload annotations for all sentence cards.
        """
        self.project_ui.refresh()


class MainWindowActions:
    """
    Menu commands for export, backup, project editing, and annotation.

    Search lives on :class:`~oeapp.ui.search_controller.SearchController`.
    Sentence scrolling lives on :class:`MainWindow`. Dialogs, undo, and
    status messages stay here.

    Args:
        main_window: Main window instance.
        app_context: Shared application context.
        backup_service: The window's backup service.

    """

    def __init__(
        self,
        main_window: MainWindow,
        app_context: AppContext,
        backup_service: BackupService,
    ) -> None:
        """
        Initialize main window actions.

        Args:
            main_window: Main window instance.
            app_context: Shared application context.
            backup_service: The window's backup service.

        """
        #: Main window instance.
        self.main_window = main_window
        #: The window's backup service.
        self.backup_service = backup_service
        #: Stable app context.
        self.app_context = app_context
        #: Messages
        self.messages = main_window.messages

    def _run_busy(
        self, label: str, work: Callable[[], Any], *, refresh: bool = False
    ) -> Any:
        """
        Run ``work`` off the UI thread while a progress dialog is visible.

        Keyword Args:
            refresh: Expire the UI session afterwards so it reloads commits
                made by ``work``.

        Args:
            label: Progress text.
            work: Callable that uses the worker's database session.

        Returns:
            Whatever ``work`` returned.

        """
        try:
            return run_session_task(self.main_window, label, work)
        finally:
            if refresh:
                get_runtime_session().expire_all()

    @property
    def undo_stack(self) -> QUndoStack:
        """
        Get the project-scoped undo stack.

        Returns:
            The application undo stack.

        """
        return self.app_context.undo_stack

    @property
    def autosave_service(self):
        """
        Get the current autosave service from main window.

        Returns:
            The computed value.

        """
        return self.main_window.autosave_service

    def copy_annotation(self) -> bool:
        """
        Copy the annotation from the currently selected token.

        Returns:
            True if annotation was copied, False otherwise.
            Returns False if no token is selected (allows normal clipboard behavior).

        """
        # Check if a token is selected
        card = self._selected_sentence_card()
        if card is None:
            return False
        current_token_index = card.oe_text_edit.current_token_index()
        if current_token_index is None:
            # No token selected, allow normal clipboard behavior
            return False

        # Get the selected token
        order_index = current_token_index
        token = card.oe_text_edit.get_token(order_index)
        if not token:
            return False

        # Check if token has an annotation
        if not token.annotation:
            self.messages.show_message("No annotation to copy")
            return True  # Return True to indicate we handled the event

        # Extract annotation fields
        annotation = token.annotation
        copied = self._validated_copied_annotation(token, annotation)
        if copied is None:
            return True
        self.app_context.copied_annotation = copied
        self.messages.show_message("Annotation copied")
        return True

    def _validated_copied_annotation(
        self, token: "Token", annotation: "Annotation"
    ) -> AnnotationJson | None:
        """
        Validate a token's annotation payload for the Copied Annotation.

        Args:
            token: Token that owns the annotation (for log context).
            annotation: Annotation being copied.

        Side Effects:
            On failure, logs the payload and shows a status message.

        Returns:
            The validated payload, or ``None`` when validation failed.

        """
        payload = annotation.to_json()
        try:
            return AnnotationJson.model_validate(payload)
        except ValidationError as exc:
            get_logger(self.__class__.__name__).error(
                "annotation.copy.invalid",
                token_id=token.id,
                annotation_id=annotation.id,
                payload=payload,
                errors=exc.errors(include_context=False),
            )
            self.messages.show_message("Cannot copy annotation: invalid data")
            return None

    def _selected_sentence_card(self) -> SentenceCard | None:
        """
        Get the workspace-local selected sentence card.

        Returns:
            Selected sentence card, or ``None`` when no card is selected.

        """
        project_ui = getattr(self.main_window, "project_ui", None)
        if project_ui is None:
            return None
        return project_ui.get_selected_sentence_card()

    def _selected_sentence_id(self) -> int | None:
        """
        Get the id of the selected card's sentence, where a menu action reopens.

        Returns:
            The selected card's sentence id, or ``None`` when no card is
            selected.

        """
        card = self._selected_sentence_card()
        return card.sentence.id if card is not None else None

    def paste_annotation(self) -> bool:
        """
        Paste the copied annotation onto the currently selected token.

        Returns:
            True if annotation was pasted, False otherwise.
            Returns False if no token is selected (allows normal clipboard behavior).

        """
        # Check if a token is selected
        card = self._selected_sentence_card()
        if card is None:
            return False
        selector = card.oe_text_edit.selector
        current_token_index = (
            selector.current_token_index() if selector is not None else None
        )
        if current_token_index is None:
            # No token selected, allow normal clipboard behavior
            return False

        # Check if there's a copied annotation
        copied_annotation = self.app_context.copied_annotation
        if copied_annotation is None:
            self.messages.show_message("No annotation to paste")
            return True  # Return True to indicate we handled the event

        # Get the selected token
        order_index = current_token_index
        token = card.oe_text_edit.get_token(order_index)
        if not token or not token.id:
            return False

        # Capture current annotation state for undo
        before_state: dict[str, Any] = {}
        if token.annotation:
            annotation = token.annotation
            before_state = annotation.to_json()

        command = AnnotateTokenCommand(
            token_id=token.id,
            before=before_state,
            after=copied_annotation.model_dump(exclude={"created_at", "updated_at"}),
        )

        if self.app_context.push_command(command, sentence_id=card.sentence.id):
            # Refresh the token from database to update relationships
            self.app_context.session.refresh(token)

            # Refresh the sentence card
            card.set_tokens()

            # Update sidebar if the pasted token is currently displayed
            self.main_window.token_details_sidebar.render_token(token, card.sentence)

            self.messages.show_message("Annotation pasted")

        return True

    def remember_token_annotation(self, token: "Token", project_id: int | None) -> None:
        """
        Remember one token annotation into global or project scope.

        Args:
            token: Token whose annotation should be remembered.
            project_id: Scope discriminator. ``None`` means global.

        """
        annotation = token.annotation
        if annotation is None or annotation.is_safe_to_auto_fill():
            self.messages.show_warning("Token has no annotation to remember")
            return
        try:
            RememberedAnnotationService().remember_token_annotation(token, project_id)
        except AmbiguousRememberedSpellingError as exc:
            scope_text = "globally" if project_id is None else "for this project"
            self.messages.show_information(
                "These remembered annotations "
                f"{scope_text} conflict, so nothing was saved:\n{exc}\n\n"
                "Delete one of them before remembering this spelling again.",
                title="Ambiguous Remembered Annotation",
            )
            return
        except Exception as exc:  # noqa: BLE001
            self.app_context.failure_reporter.report(
                error=exc,
                action="Remember token annotation",
                text=dialog_not_saved_text("remembered annotation"),
                reload=False,
            )
            return
        scope_text = "globally" if project_id is None else "for project"
        self.messages.show_message(f"Remembered '{token.surface}' {scope_text}")

    def apply_remembered_annotations(self) -> None:
        """
        Apply remembered annotations across the current project.

        """
        project_id = self.app_context.current_project_id
        if project_id is None:
            self.messages.show_warning("No project open")
            return

        plan = RememberedAnnotationService().plan_apply(project_id)
        if plan.applied_count and not self.app_context.push_command(
            plan.command, sentence_id=self._selected_sentence_id()
        ):
            return
        if plan.applied_count:
            self.main_window.refresh_project()
        self.messages.show_information(
            plan.message, title="Apply Remembered Annotations"
        )

    def propagate_token_annotation(self, token: "Token") -> None:
        """
        Propagate one token annotation onto the same partial spelling.

        Args:
            token: Source token for propagation.

        """
        project_id = self.app_context.current_project_id
        if project_id is None:
            self.messages.show_warning("No project open")
            return

        plan = AnnotationPropagationService().plan_surface_propagation(
            project_id, token
        )
        if plan.updated_count > 0 and not self.app_context.push_command(
            plan.command, sentence_id=self._selected_sentence_id()
        ):
            return
        if plan.updated_count > 0:
            self.main_window.refresh_project()
        self.messages.show_information(plan.dialog_message)

    def force_propagate_token_meaning(self, token: "Token") -> None:
        """
        Propagate one token meaning onto the same partial root spelling.

        Args:
            token: Source token for propagation.

        """
        project_id = self.app_context.current_project_id
        if project_id is None:
            self.messages.show_warning("No project open")
            return

        plan = AnnotationPropagationService().plan_meaning_propagation(
            project_id, token
        )
        if plan.updated_count > 0 and not self.app_context.push_command(
            plan.command, sentence_id=self._selected_sentence_id()
        ):
            return
        if plan.updated_count > 0:
            self.main_window.refresh_project()
        self.messages.show_information(plan.dialog_message)

    def show_project_remembered_annotations_dialog(self) -> None:
        """
        Open the project-scoped remembered annotation management dialog.

        """
        project_id = self.app_context.current_project_id
        if project_id is None:
            self.messages.show_warning("No project open")
            return
        dialog = RememberedAnnotationsDialog(project_id, parent=self.main_window)
        dialog.exec()

    def autosave(self) -> None:
        """
        Do an autosave operation.

        - If the current project ID is not set, do nothing.
        - Save the current project.
        - Show a message in the status bar that the project has been saved.

        """
        session = get_runtime_session()
        project_id = self.app_context.current_project_id
        if project_id is None:
            return
        project = Project.get(project_id, session=session)
        if project is None:
            return

        project.save()
        session.commit()
        try:
            self._refresh_reading_export_enablement_for_current_project()
        except RuntimeError:
            # Main window can already be deleted when late timer callbacks run.
            return
        self.messages.show_message("Saved")

    def import_project_json(self) -> None:
        """
        Import project from JSON format.

        Refused while a sentence is in Old English edit mode: the import can
        open the imported project in place of the loaded one.
        """
        if self.main_window.edit_guard.blocked("import"):
            return
        # Get file path from user
        file_path, _ = QFileDialog.getOpenFileName(
            self.main_window,
            "Import Project",
            "",
            "Project Exports (*.json *.json.gz);;JSON Files (*.json);;GZip JSON Files (*.json.gz);;All Files (*)",  # noqa: E501
        )

        # If the user cancels the dialog, do nothing
        if not file_path:
            return

        try:
            project_id, was_renamed = self._run_busy(
                "Importing project…",
                partial(_import_project, file_path),
                refresh=True,
            )
            session = get_runtime_session()
            imported_project = Project.get(project_id, session=session)
            if imported_project is None:
                self.messages.show_error(
                    "An error occurred during import:\nProject not found",
                    title="Import Error",
                )
                return
            ambiguous_spellings = [
                " / ".join(entry.token_text for entry in group)
                for group in RememberedAnnotation.ambiguous_groups_for_scope(
                    imported_project.id, session=session
                )
            ]

            # Show confirmation dialog
            dialog = ImportProjectDialog(
                self.main_window,
                imported_project,
                was_renamed,
                ambiguous_spellings=ambiguous_spellings,
            )
            if dialog.execute():
                # User chose to open the project
                self.main_window.project_ui.load(imported_project)
                self.main_window.main_menu.file_menu_obj.update_reading_export_enabled(
                    imported_project
                )
                self.main_window.setWindowTitle(
                    f"Ænglisc Toolkit - {imported_project.name}"
                )
                self.messages.show_message("Project imported and opened", duration=3000)
            else:
                self.messages.show_message(
                    "Project imported successfully", duration=2000
                )

        except ValueError as e:
            self.messages.show_error(str(e), title="Import Error")
        except Exception as e:  # noqa: BLE001
            self.messages.show_error(
                f"An error occurred during import:\n{e!s}", title="Import Error"
            )

    def _refresh_reading_export_enablement_for_current_project(self) -> None:
        """
        Refresh the Old English/Translation export enablement.

        Always uses the currently open project (never an export target passed
        to a different project's export action, e.g. from
        :class:`~oeapp.ui.dialogs.delete_project.DeleteProjectDialog`).

        Side Effects:
            Updates the Old English/Translation ``QAction`` enabled state on
            the File menu (:class:`~oeapp.ui.menus.FileMenu`). Does nothing
            when no project is open.

        """
        session = get_runtime_session()
        current_project_id = self.app_context.current_project_id
        if current_project_id is None:
            return
        current_project = Project.get(current_project_id, session=session)
        self.main_window.main_menu.file_menu_obj.update_reading_export_enabled(
            current_project
        )

    def export_project_json(
        self,
        project_id: int | bool | None = None,
        parent: QWidget | None = None,
    ) -> bool:
        """
        Export project to JSON format.

        Note that when called as a callback from a dialog, project_id will be a boolean.

        Args:
            project_id: Optional project ID to export. If not provided, uses
                :attr:`oeapp.state.AppContext.current_project_id`.
            parent: Optional parent widget for the file dialog. If not provided,
                uses self.

        Returns:
            True if export was successful, False if canceled or failed

        """
        session = get_runtime_session()
        target_project_id = (
            project_id
            if type(project_id) is int
            else self.app_context.current_project_id
        )
        if not self.app_context.session or target_project_id is None:
            self.messages.show_warning("No project open")
            return False

        self.autosave()

        # Get project name for default filename
        project = Project.get(target_project_id, session=session)
        if project is None:
            self.messages.show_warning("Project not found")
            return False

        self._refresh_reading_export_enablement_for_current_project()

        default_filename = ProjectExporter.sanitize_filename(project.name) + ".json"

        # Get file path from user
        dialog_parent = parent if parent is not None else self.main_window
        file_path, _ = QFileDialog.getSaveFileName(
            dialog_parent,
            "Export Project",
            default_filename,
            "Project Exports (*.json *.json.gz);;JSON Files (*.json);;GZip JSON Files (*.json.gz);;All Files (*)",  # noqa: E501
        )

        # If the user cancels the dialog, do nothing
        if not file_path:
            return False

        try:
            self._run_busy(
                "Exporting project…",
                partial(_export_json, target_project_id, file_path),
            )
        except ValueError as e:
            self.messages.show_error(str(e), title="Export Error")
            return False

        self.messages.show_information(
            f"Project exported successfully to:\n{file_path}",
            title="Export Successful",
        )
        self.messages.show_message("Export completed", duration=3000)
        return True

    def export_old_english_text(self) -> bool:
        """
        Export the current project's Old English reading text to a UTF-8 file.

        Side Effects:
            Autosaves the current project before rendering, so unsaved edits
            are included in the exported file.

        Returns:
            True if export was successful, False if canceled or failed.

        """
        session = get_runtime_session()
        project_id = self.app_context.current_project_id
        if not self.app_context.session or project_id is None:
            self.messages.show_warning("No project open")
            return False

        self.autosave()

        project = Project.get(project_id, session=session)
        if project is None:
            self.messages.show_warning("Project not found")
            return False

        self._refresh_reading_export_enablement_for_current_project()
        if not project.has_sentences():
            self.messages.show_warning("No Old English text to export")
            return False

        default_filename = ProjectExporter.sanitize_filename(project.name) + "-oe.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self.main_window,
            "Export Old English Text",
            default_filename,
            "Text Files (*.txt);;All Files (*)",
        )

        # If the user cancels the dialog, do nothing
        if not file_path:
            return False

        try:
            self._run_busy(
                "Exporting Old English text…",
                partial(_write_reading_text, project_id, file_path, translation=False),
            )
        except ValueError as e:
            self.messages.show_error(str(e), title="Export Error")
            return False

        self.messages.show_information(
            f"Project exported successfully to:\n{file_path}",
            title="Export Successful",
        )
        self.messages.show_message("Export completed", duration=3000)
        return True

    def export_translation_text(self) -> bool:
        """
        Export the current project's translation reading text to a UTF-8 file.

        Side Effects:
            Autosaves the current project before rendering, so unsaved edits
            are included in the exported file.

        Returns:
            True if export was successful, False if canceled or failed.

        """
        session = get_runtime_session()
        project_id = self.app_context.current_project_id
        if not self.app_context.session or project_id is None:
            self.messages.show_warning("No project open")
            return False

        self.autosave()

        project = Project.get(project_id, session=session)
        if project is None:
            self.messages.show_warning("Project not found")
            return False

        self._refresh_reading_export_enablement_for_current_project()
        if not project.has_modern_english_translation():
            self.messages.show_warning("No translation text to export")
            return False

        default_filename = (
            ProjectExporter.sanitize_filename(project.name) + "-translation.txt"
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self.main_window,
            "Export Translation",
            default_filename,
            "Text Files (*.txt);;All Files (*)",
        )

        # If the user cancels the dialog, do nothing
        if not file_path:
            return False

        try:
            self._run_busy(
                "Exporting translation…",
                partial(_write_reading_text, project_id, file_path, translation=True),
            )
        except ValueError as e:
            self.messages.show_error(str(e), title="Export Error")
            return False

        self.messages.show_information(
            f"Project exported successfully to:\n{file_path}",
            title="Export Successful",
        )
        self.messages.show_message("Export completed", duration=3000)
        return True

    def delete_project(self) -> None:
        """
        Delete a project from the database.

        Creates a backup before deletion and opens DeleteProjectDialog.
        Refused while a sentence is in Old English edit mode: deleting the
        open project clears the screen and would drop the edit.
        """
        if self.main_window.edit_guard.blocked("delete project"):
            return
        try:
            backup_path = self._run_busy(
                "Backing up…",
                partial(_create_backup, self.main_window.backup_service),
            )
        except BackupFailed:
            backup_path = ""
        if not backup_path:
            self.messages.show_error(
                "Failed to create backup. Deletion cancelled for safety.",
                title="Backup Failed",
            )
            return

        # Open delete project dialog
        dialog = DeleteProjectDialog(self.main_window)
        dialog.execute()

    def edit_project(self) -> None:
        """
        Edit the current project's metadata.
        """
        session = get_runtime_session()
        project_id = self.app_context.current_project_id
        if project_id is None:
            self.messages.show_warning("No project open")
            return

        project = Project.get(project_id, session=session)
        if project is None:
            self.messages.show_warning("Project not found")
            return

        dialog = EditProjectDialog(self.main_window, project)
        dialog.execute()

    def export_project_docx(self) -> None:
        """
        Export project to DOCX.
        """
        project_id = self.app_context.current_project_id
        if not self.app_context.session or project_id is None:
            self.messages.show_warning("No project open")
            return

        self.autosave()

        # Get file path from user
        file_path, _ = QFileDialog.getSaveFileName(
            self.main_window,
            "Export Project",
            "",
            "Word Documents (*.docx);;All Files (*)",
        )

        # If the user cancels the dialog, do nothing.
        if not file_path:
            return

        # Ensure .docx extension
        if not file_path.endswith(".docx"):
            file_path += ".docx"

        try:
            export_success = self._run_busy(
                "Exporting Word document…",
                partial(_export_docx, project_id, file_path),
            )
        except PermissionError as e:
            self.messages.show_error(
                f"Export failed: Permission denied.\n{e!s}",
                title="Export Error",
            )
            return
        except OSError as e:
            self.messages.show_error(
                f"Export failed: File not found.\n{e!s}",
                title="Export Error",
            )
            return

        if export_success:
            self.messages.show_information(
                f"Project exported successfully to:\n{file_path}",
                title="Export Successful",
            )
            self.messages.show_message("Export completed", duration=3000)
        else:
            self.messages.show_warning(
                "Failed to export project. Check console for details.",
                title="Export Failed",
            )

    def backup_now(self) -> None:
        """
        Create a backup immediately.

        - Create a backup
        - Show a message in the status bar that the backup has been created

        """
        try:
            backup_path = self._run_busy(
                "Backing up…", partial(_create_backup, self.backup_service)
            )
        except BackupFailed as exc:
            self.messages.show_error(f"Failed to create backup.\n{exc}")
            return
        if backup_path:
            self.messages.show_information(
                f"Backup created successfully:\n{backup_path.name}",
                title="Backup Complete",
            )
            self.messages.show_message("Backup created", duration=2000)
        else:
            self.messages.show_error("Failed to create backup.")


class Messages:
    """
    Helper class for showing messages in the main window.

    Args:
        main_window: Main window.

    """

    def __init__(self, main_window: MainWindow) -> None:
        """
        Initialize the instance.

        Args:
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window

    def show_message(self, message: str, duration: int = 2000) -> None:
        """
        Show a message in the status bar.

        Args:
            message: Message to show

        Keyword Args:
            duration: Duration of the message in milliseconds (default: 2000)

        """
        self.main_window.statusBar().showMessage(message, duration)

    def show_warning(self, message: str, title: str = "Warning") -> None:
        """
        Show a warning message.

        Args:
            message: Message to show

        Keyword Args:
            title: Title of the message (default: "Warning")

        """
        QMessageBox.warning(self.main_window, title, message)

    def show_error(self, message: str, title: str = "Error") -> None:
        """
        Show an error message.

        Args:
            message: Message to show

        Keyword Args:
            title: Title of the message (default: "Error")

        """
        QMessageBox.critical(self.main_window, title, message)

    def show_information(self, message: str, title: str = "Information") -> None:
        """
        Show an information message.

        Args:
            message: Message to show

        Keyword Args:
            title: Title of the message (default: "Information")

        """
        msg_box = QMessageBox(
            QMessageBox.Icon.Information,
            title,
            message,
            QMessageBox.StandardButton.Ok,
            self.main_window,
        )
        # Set custom icon
        logo_pixmap = get_logo_pixmap(75)
        if logo_pixmap:
            msg_box.setIconPixmap(logo_pixmap)
        msg_box.exec()
