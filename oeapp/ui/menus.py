import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu

from oeapp.db import get_runtime_session
from oeapp.help.topics import HELP_TOPICS
from oeapp.models.project import Project
from oeapp.ui.dialogs import (
    AnnotationPresetManagementDialog,
    AppendTextDialog,
    NewProjectDialog,
    OpenProjectDialog,
    RememberedAnnotationsDialog,
)
from oeapp.ui.dialogs.log_viewer import LogViewerDialog
from oeapp.ui.edit_menu import EditMenu
from oeapp.ui.full_translation_window import FullTranslationWindow
from oeapp.ui.sentence_menu import SentenceMenu

# Import AnnotationPresetManagementDialog lazily when needed to avoid import-time issues

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


def _is_offscreen_qt_platform() -> bool:
    """
    Return True when tests are using Qt's offscreen platform plugin.

    Returns:
        The computed value.

    """
    app = QApplication.instance()
    if app is None:
        return False
    platform_name = getattr(app, "platformName", None)
    if callable(platform_name):
        return str(platform_name()).lower() == "offscreen"
    return False


class MainMenu:
    """
    Main application menu.

    Args:
        main_window: Main window.

    """

    def __init__(self, main_window: "MainWindow") -> None:
        """
        Initialize main menu.

        Args:
            main_window: Main window instance

        """
        #: Main window instance
        self.main_window = main_window
        #: Menu bar
        self.menu = self.main_window.menuBar()
        #: File menu

    def add_menu(self, menu: str) -> QMenu:
        """
        Add a menu to the main menu bar.

        Args:
            menu: title of the menu

        Returns:
            The added menu instance

        """
        return self.menu.addMenu(menu)

    def build(self) -> None:
        """Build the main menu."""
        # Save a reference to the file menu so PreferencesMenu can find it,
        # if needed.
        self.file_menu_obj = FileMenu(self, self.main_window)
        self.file_menu = self.file_menu_obj.file_menu
        self.edit_menu = EditMenu(self, self.main_window)
        self.sentence_menu = SentenceMenu(self, self.main_window)
        self.view_menu_obj = ViewMenu(self, self.main_window)
        self.go_menu = GoMenu(self, self.main_window)
        self.project_menu = ProjectMenu(self, self.main_window)
        self.tools_menu = ToolsMenu(self, self.main_window)
        self.window_menu_obj = WindowMenu(self, self.main_window)
        self.help_menu = HelpMenu(self, self.main_window)
        # This must come after the file menu so we can find the right place for
        # the menu entry based on OS; on macOS, it goes in the application menu,
        # on Windows/Linux, it goes in the File menu.
        self.preferences_menu = PreferencesMenu(self, self.main_window)


class ViewMenu:
    """
    A "View" menu to be added to the main menu bar.

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: Main menu.
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Populate the view menu with the following actions:

        - Word Details (the dock's own toggle, Ctrl+Shift+D)
        - Clear Highlighting
        - Reset Layout
        """
        #: The View menu.
        self.view_menu = self.main_menu.add_menu("&View")

        #: Shows or hides the token details dock; Qt keeps its check state
        #: in sync with closing, floating and re-docking.
        self.details_action = self.main_window.token_details_dock.toggleViewAction()
        self.details_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        self.view_menu.addAction(self.details_action)
        self.view_menu.addSeparator()

        #: Returns every sentence to no highlighting. Bound lazily: the
        #: workspace does not exist yet when the menu is built.
        self.clear_highlighting_action = QAction("Clear &Highlighting", self.view_menu)
        self.clear_highlighting_action.triggered.connect(
            lambda: self.main_window.project_ui.clear_highlighting()  # noqa: PLW0108
        )
        self.view_menu.addAction(self.clear_highlighting_action)

        #: Restores the default window size and dock layout.
        self.reset_layout_action = QAction("&Reset Layout", self.view_menu)
        self.reset_layout_action.triggered.connect(self._reset_layout)
        self.view_menu.addAction(self.reset_layout_action)

    def _reset_layout(self) -> None:
        """
        Event handler for Reset Layout: forget the saved window layout.
        """
        self.main_window.window_state.reset()


class GoMenu:
    """
    A "Go" menu that steps between sections and chapters.

    Each action calls the window's section navigator and is enabled only when
    the navigator has somewhere to go. While a sentence is in Old English edit
    mode every action is blocked by the window's edit guard. The chapter
    shortcuts also register the unshifted-symbol alternate because Shift+[
    produces ``{`` on US keyboards.

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: Main menu.
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Populate the go menu with the following actions:

        - Previous Section (Ctrl+[)
        - Next Section (Ctrl+])
        - Previous Chapter (Ctrl+Shift+[)
        - Next Chapter (Ctrl+Shift+])

        Side Effects:
            Adds the menu to the menu bar and follows the navigator's
            ``location_changed`` signal to keep the actions enabled correctly.
        """
        navigator = self.main_window.navigator
        #: The Go menu.
        self.go_menu = self.main_menu.add_menu("&Go")
        #: Steps to the previous section, crossing chapters.
        self.previous_section_action = self._add(
            "Previous Section", ["Ctrl+["], navigator.previous_section
        )
        #: Steps to the next section, crossing chapters.
        self.next_section_action = self._add(
            "Next Section", ["Ctrl+]"], navigator.next_section
        )
        self.go_menu.addSeparator()
        #: Steps to the previous chapter.
        self.previous_chapter_action = self._add(
            "Previous Chapter", ["Ctrl+Shift+[", "Ctrl+{"], navigator.previous_chapter
        )
        #: Steps to the next chapter.
        self.next_chapter_action = self._add(
            "Next Chapter", ["Ctrl+Shift+]", "Ctrl+}"], navigator.next_chapter
        )
        navigator.location_changed.connect(self._sync_enabled)
        self._sync_enabled()

    def _add(self, text: str, keys: list[str], slot: Callable[[], object]) -> QAction:
        """
        Create a menu action bound to a navigator command.

        Args:
            text: Menu text.
            keys: Key sequences; the first is the primary shortcut.
            slot: Navigator command to call when triggered.

        Returns:
            The new action.

        """
        action = QAction(text, self.go_menu)
        action.setShortcuts([QKeySequence(key) for key in keys])
        # The action stays enabled in edit mode so its shortcut reaches the
        # guard, which answers instead of losing the uncommitted edit.
        action.triggered.connect(
            lambda _checked=False: (
                None if self.main_window.edit_guard.blocked(text) else slot()
            )
        )
        self.go_menu.addAction(action)
        return action

    def _sync_enabled(self) -> None:
        """
        Enable each action only when the navigator has a target for it.
        """
        navigator = self.main_window.navigator
        self.previous_section_action.setEnabled(bool(navigator.has_previous_section))
        self.next_section_action.setEnabled(bool(navigator.has_next_section))
        self.previous_chapter_action.setEnabled(bool(navigator.has_previous_chapter))
        self.next_chapter_action.setEnabled(bool(navigator.has_next_chapter))


class WindowMenu:
    """
    A "Window" menu to be added to the main menu bar.

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: Main menu.
        self.main_menu = main_menu
        #: Full window.
        self._full_window: FullTranslationWindow
        #: Log viewer.
        self._log_viewer: LogViewerDialog
        self.populate()

    def populate(self) -> None:
        """
        Populate the window menu with the following actions:

        - Full Translation
        """
        self.window_menu = self.main_menu.add_menu("&Window")

        full_translation_action = QAction("&Full Translation", self.window_menu)
        full_translation_action.setShortcut(QKeySequence("Ctrl+Shift+F"))
        full_translation_action.triggered.connect(self._show_full_translation)
        self.window_menu.addAction(full_translation_action)

        view_logs_action = QAction("&View Logs", self.window_menu)
        view_logs_action.triggered.connect(self._show_log_viewer)
        self.window_menu.addAction(view_logs_action)

    # ------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------

    def _show_full_translation(self) -> None:
        """
        Event handler for full translation menu item: Show the full translation window.
        """
        session = get_runtime_session()
        project_id = self.main_window.app_context.current_project_id
        if not project_id:
            self.main_window.messages.show_warning("No project open")
            return

        project = Project.get(project_id, session=session)
        if not project:
            self.main_window.messages.show_error("Could not load project")
            return

        if not hasattr(self, "_full_window") or not self._full_window.isVisible():
            self._full_window = FullTranslationWindow(project, self.main_window)
            self._full_window.show()
        else:
            self._full_window.raise_()
            self._full_window.activateWindow()

    def _show_log_viewer(self) -> None:
        """
        Event handler for log viewer menu item: Show the log viewer dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        if not hasattr(self, "_log_viewer") or not self._log_viewer.isVisible():
            self._log_viewer = LogViewerDialog(self.main_window)
            self._log_viewer.show()
        else:
            self._log_viewer.raise_()
            self._log_viewer.activateWindow()


class FileMenu:
    """
    A "File" menu to be added to the main menu bar with the following actions:

    - New Project...
    - Open Project...
    - Save
    - Export...
    - Filter Annotations...

    Args:
        main_menu: Main menu instance
        main_window: Main window instance

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize file menu.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window instance
        self.main_window = main_window
        #: Main menu instance
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Populate the file menu with the following actions:

        This means adding a "File" menu to the main menu bar, with the following
        actions: with the following actions:

        - New Project...
        - Open Project...
        - Save
        - Export...
        - Filter Annotations...

        """
        # Store reference for preferences menu
        self.file_menu = self.main_menu.add_menu("&File")
        self.main_menu.file_menu = self.file_menu

        new_action = QAction("&New Project...", self.file_menu)
        new_action.setShortcut(QKeySequence("Ctrl+N"))
        new_action.triggered.connect(self._show_new_project_dialog)
        self.file_menu.addAction(new_action)

        open_action = QAction("&Open Project...", self.file_menu)
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self._show_open_project_dialog)
        self.file_menu.addAction(open_action)

        delete_action = QAction("&Delete Project...", self.file_menu)
        delete_action.triggered.connect(self.main_window.action_service.delete_project)
        self.file_menu.addAction(delete_action)

        self.file_menu.addSeparator()

        save_action = QAction("&Save", self.file_menu)
        save_action.setShortcut(QKeySequence("Ctrl+S"))
        save_action.triggered.connect(self.main_window.save_project)
        self.file_menu.addAction(save_action)

        export_action = QAction("&DOCX Export...", self.file_menu)
        export_action.setShortcut(QKeySequence("Ctrl+Shift+E"))
        export_action.triggered.connect(
            self.main_window.action_service.export_project_docx
        )
        self.file_menu.addAction(export_action)

    def _show_new_project_dialog(self) -> None:
        """
        Event handler for New Project: show the new project dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        NewProjectDialog(self.main_window).execute()

    def _show_open_project_dialog(self) -> None:
        """
        Event handler for Open Project: show the open project dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        OpenProjectDialog(self.main_window).execute()


class ToolsMenu:
    """
    A "Tools" menu to be added to the main menu bar with the following actions:

    - Backup Now
    - Restore...
    - Backups...

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window instance
        self.main_window = main_window
        #: Main menu instance
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Create tools menu.

        This means adding a "Tools" menu to the main menu bar, with the
        following actions: with the following actions:

        - Backup Now
        - Restore...
        - Backups...
        """
        self.tools_menu = self.main_menu.add_menu("&Tools")

        backup_action = QAction("&Backup Now", self.tools_menu)
        backup_action.triggered.connect(self.main_window.action_service.backup_now)
        self.tools_menu.addAction(backup_action)

        restore_action = QAction("&Restore...", self.tools_menu)
        restore_action.triggered.connect(self.main_window.show_restore_dialog)
        self.tools_menu.addAction(restore_action)

        backups_view_action = QAction("&Backups...", self.tools_menu)
        backups_view_action.triggered.connect(self.main_window.show_backups_dialog)
        self.tools_menu.addAction(backups_view_action)

        self.tools_menu.addSeparator()

        pos_presets_action = QAction("POS &Presets...", self.tools_menu)

        # Connect signal using a named function for better debugging
        def show_dialog():
            sys.stderr.flush()
            self._show_pos_presets_dialog()

        pos_presets_action.triggered.connect(show_dialog)
        self.tools_menu.addAction(pos_presets_action)

        self.tools_menu.addSeparator()

        apply_remembered_action = QAction(
            "Apply Remembered Annotations", self.tools_menu
        )
        apply_remembered_action.triggered.connect(
            self.main_window.action_service.apply_remembered_annotations
        )
        self.tools_menu.addAction(apply_remembered_action)

        global_remembered_action = QAction(
            "Global Remembered Annotations...", self.tools_menu
        )
        global_remembered_action.triggered.connect(
            self._show_global_remembered_annotations_dialog
        )
        self.tools_menu.addAction(global_remembered_action)

        project_remembered_action = QAction(
            "Project Remembered Annotations...", self.tools_menu
        )
        project_remembered_action.triggered.connect(
            self._show_project_remembered_annotations_dialog
        )
        self.tools_menu.addAction(project_remembered_action)

    # ------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------

    def _show_pos_presets_dialog(self) -> None:
        """
        Event handler for POS presets management menu item: Show the POS presets
        management dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        dialog = AnnotationPresetManagementDialog()
        dialog.exec()

    def _show_global_remembered_annotations_dialog(self) -> None:
        """
        Open the global remembered annotation management dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        dialog = RememberedAnnotationsDialog(None, parent=self.main_window)
        dialog.exec()

    def _show_project_remembered_annotations_dialog(self) -> None:
        """
        Open the project-scoped remembered annotation management dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        self.main_window.action_service.show_project_remembered_annotations_dialog()


class PreferencesMenu:
    """
    A "Preferences" menu to be added to the main menu bar with the following
    actions:

    - Preferences...

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window instance
        self.main_window = main_window
        #: Main menu instance
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Populate the preferences menu with the following actions:

        - Preferences...

        On macOS, this goes in the application menu.
        On Windows/Linux, this goes in the File menu.

        """
        if sys.platform == "darwin":
            preferences_action = QAction("&Preferences...", self.main_menu.file_menu)
            if not _is_offscreen_qt_platform():
                preferences_action.setMenuRole(QAction.MenuRole.PreferencesRole)
            preferences_action.setShortcut(QKeySequence("Ctrl+,"))
            preferences_action.triggered.connect(self.main_window.show_settings_dialog)
            self.main_menu.file_menu.addAction(preferences_action)
        else:
            # Windows/Linux: Add to File menu
            self.main_menu.file_menu.addSeparator()
            settings_action = QAction("&Settings...", self.main_menu.file_menu)
            settings_action.triggered.connect(self.main_window.show_settings_dialog)
            self.main_menu.file_menu.addAction(settings_action)


class ProjectMenu:
    """
    A "Project" menu to be added to the main menu bar with the following actions:

    - Append OE text...
    - Export (submenu): Project file..., Old English..., Translation...
    - Import...

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        session = get_runtime_session()
        #: Main window instance
        self.main_window = main_window
        #: Main menu instance
        self.main_menu = main_menu
        self.populate()
        project_id = main_window.app_context.current_project_id
        current_project = (
            Project.get(project_id, session=session) if project_id else None
        )
        self.update_reading_export_enabled(current_project)

    def populate(self) -> None:
        """
        Populate the project menu with the following actions:

        This means adding a "Project" menu to the main menu bar, with the
        following actions: with the following actions:

        - Edit Project...
        - Append OE text...
        - Export (submenu): Project file..., Old English..., Translation...
        - Import...
        """
        self.project_menu = self.main_menu.add_menu("&Project")

        edit_action = QAction("&Edit Project...", self.project_menu)
        edit_action.triggered.connect(self.main_window.action_service.edit_project)
        self.project_menu.addAction(edit_action)

        append_action = QAction("Append &OE text...", self.project_menu)
        append_action.triggered.connect(self._show_append_text_dialog)
        self.project_menu.addAction(append_action)

        self.project_menu.addSeparator()

        self._add_export_submenu()

        import_action = QAction("&Import...", self.project_menu)
        import_action.triggered.connect(
            self.main_window.action_service.import_project_json
        )
        self.project_menu.addAction(import_action)

    def _show_append_text_dialog(self) -> None:
        """
        Event handler for Append OE text: show the append text dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.main_window.app_context.typed_run.end()
        AppendTextDialog(self.main_window).execute()

    def _add_export_submenu(self) -> None:
        """
        Add the "Export" submenu with the project file, Old English, and
        translation reading-text export actions.
        """
        #: "Export" submenu holding the project file, Old English, and
        #: translation reading-text export actions.
        self.export_submenu = self.project_menu.addMenu("&Export")

        #: Exports the current project as Project Export JSON (optionally
        #: gzip-compressed).
        self.export_project_file_action = QAction(
            "&Project file...", self.export_submenu
        )
        self.export_project_file_action.triggered.connect(
            self.main_window.action_service.export_project_json
        )
        self.export_submenu.addAction(self.export_project_file_action)

        #: Exports the current project's Old English reading text as UTF-8
        #: ``.txt``. Disabled when the project has no sentences.
        self.export_old_english_action = QAction("&Old English...", self.export_submenu)
        self.export_old_english_action.triggered.connect(
            self.main_window.action_service.export_old_english_text
        )
        self.export_submenu.addAction(self.export_old_english_action)

        #: Exports the current project's translation reading text as UTF-8
        #: ``.txt``. Disabled when the project has no translated sentences.
        self.export_translation_action = QAction("&Translation...", self.export_submenu)
        self.export_translation_action.triggered.connect(
            self.main_window.action_service.export_translation_text
        )
        self.export_submenu.addAction(self.export_translation_action)

    def update_reading_export_enabled(self, project: Project | None) -> None:
        """
        Enable or disable the Old English and Translation export actions.

        The Old English action requires at least one sentence. The
        Translation action additionally requires at least one sentence with
        non-blank ``text_modern``. The Project file export action is always
        enabled (it warns on click when no project is open).

        Args:
            project: Current project, or ``None`` when no project is open.

        """
        has_sentences = bool(project and project.has_sentences())
        self.export_old_english_action.setEnabled(has_sentences)
        self.export_translation_action.setEnabled(
            bool(project and project.has_modern_english_translation())
        )


class HelpMenu:
    """
    A "Help" menu to be added to the main menu bar with the following actions:

    - Help

    Args:
        main_menu: Main menu.
        main_window: Main window.

    """

    def __init__(self, main_menu: MainMenu, main_window: "MainWindow") -> None:
        """
        Initialize the instance.

        Args:
            main_menu: Main menu.
            main_window: Main window.

        """
        #: Main window instance
        self.main_window = main_window
        #: Main menu instance
        self.main_menu = main_menu
        self.populate()

    def populate(self) -> None:
        """
        Adding a "Help" menu to the main menu bar, with the following actions:

        - Help
        """
        self.help_menu = self.main_menu.add_menu("&Help")
        self._add_help_action()
        if sys.platform == "darwin":
            self._add_topic_actions()

    def _add_help_action(self) -> None:
        """
        Add the primary Help Center action.

        Returns:
            None

        """
        help_action = QAction("&Help", self.help_menu)
        if not _is_offscreen_qt_platform():
            help_action.setMenuRole(QAction.MenuRole.NoRole)
        help_action.setShortcut(QKeySequence("F1"))
        help_action.triggered.connect(lambda: self.main_window.show_help())  # noqa: PLW0108
        self.help_menu.addAction(help_action)

    def _add_topic_actions(self) -> None:
        """
        Add per-topic Help actions for macOS native Help menu search.

        Returns:
            None

        """
        self.help_menu.addSeparator()

        def show_help_topic(topic_title: str) -> None:
            self.main_window.show_help(topic=topic_title)

        for topic in HELP_TOPICS:
            topic_action = QAction(topic.title, self.help_menu)
            if not _is_offscreen_qt_platform():
                topic_action.setMenuRole(QAction.MenuRole.NoRole)
            topic_action.triggered.connect(
                lambda _checked=False, topic_title=topic.title: show_help_topic(
                    topic_title
                )
            )
            self.help_menu.addAction(topic_action)
