from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.change_failure import dialog_not_saved_text
from oeapp.ui.screen_fit import ScreenFit
from oeapp.utils import get_logo_pixmap

from .new_project import NewProjectDialog
from .open_project import OpenProjectDialog
from .project_list_panel import ProjectListPanel

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


class DeleteProjectDialog:
    """
    Delete project dialog. This gets opened when the user clicks the "Delete
    Project..." menu item from the File menu.

    Args:
        main_window: Main window instance

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 600
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 500
    #: Panel text shown when there are no projects at all.
    EMPTY_TEXT: Final[str] = "No projects to delete."

    def __init__(self, main_window: "MainWindow") -> None:
        """
        Initialize delete project dialog.

        Args:
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: App context.
        self.app_context = main_window.app_context

    def build(self) -> None:
        """
        Build the delete project dialog.

        Side Effects:
            Creates the dialog and its widgets, loads the project list, leaves
            both delete buttons disabled until a project is selected and gives
            the filter box keyboard focus.

        """
        #: The modal dialog.
        self.dialog = QDialog(self.main_window)
        self.dialog.setWindowTitle("Delete Project")
        self.dialog.setMinimumSize(
            ScreenFit.for_widget(self.main_window).bound_minimum(
                QSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
            )
        )
        #: Top-level vertical layout of the dialog.
        self.layout = QVBoxLayout(self.dialog)

        # Add confirmation message
        message_label = QLabel(
            "Select a project to delete. This action cannot be undone.\n"
            "You can export the project before deleting it."
        )
        message_label.setWordWrap(True)
        self.layout.addWidget(message_label)

        #: Shared project list; typing a filter never selects a project here.
        self.panel = ProjectListPanel(
            self.EMPTY_TEXT, select_first_match=False, parent=self.dialog
        )
        self.layout.addWidget(self.panel)
        self.panel.reload()
        self._add_button_box()
        # Connect only once the buttons exist: the slot reads both of them.
        self.panel.selection_changed.connect(self._update_buttons_enabled)
        self._update_buttons_enabled()
        self.panel.focus_filter()

    def _update_buttons_enabled(self) -> None:
        """
        Enable the delete buttons only while a visible project is selected.

        Side Effects:
            Enables or disables the "Export & Delete" and "Delete" buttons.

        """
        has_selection = self.panel.selected_project_id() is not None
        self.export_delete_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _get_selected_project(self) -> Project | None:
        """
        Get the currently selected, visible project.

        Returns:
            Selected Project or None if no visible project is selected

        """
        project_id = self.panel.selected_project_id()
        if project_id is None:
            return None
        return cast(
            "Project",
            Project.get(project_id, session=get_runtime_session()),
        )

    def _export_and_delete(self) -> None:
        """
        Export the selected project and then delete it.
        """
        project = self._get_selected_project()
        if not project:
            self.app_context.show_warning("Please select a project to delete.")
            return

        # Export the project using export_project_json
        export_success = self.main_window.action_service.export_project_json(
            project_id=project.id, parent=self.dialog
        )

        # Only proceed with deletion if export was successful
        if export_success:
            self._delete_project(project)

    def _delete_project(self, project: Project | None = None) -> None:  # noqa: PLR0912
        """
        Delete the selected project.

        Args:
            project: Project to delete. If None, gets selected project.

        """
        session = get_runtime_session()
        if project is None:
            project = self._get_selected_project()

        if not project:
            self.app_context.show_warning("Please select a project to delete.")
            return

        # Confirm deletion
        msg_box = QMessageBox(
            QMessageBox.Icon.Question,
            "Confirm Deletion",
            f'Are you sure you want to delete the project "{project.name}"?\n\n'
            "This action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            self.dialog,
        )
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)
        # Set custom icon
        logo_pixmap = get_logo_pixmap(75)
        if logo_pixmap:
            msg_box.setIconPixmap(logo_pixmap)
        reply = msg_box.exec()

        if reply != QMessageBox.StandardButton.Yes:
            return

        # Check if this is the currently open project
        is_current_project = self.app_context.current_project_id == project.id

        # Delete the project
        try:
            project.delete()
            session.commit()
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            self.app_context.failure_reporter.report(
                error=exc,
                action="Delete project",
                text=dialog_not_saved_text("project deletion"),
                reload=False,
            )
            return

        # If we deleted the current project, clear the UI
        if is_current_project:
            # Clear current project
            self.app_context.current_project_id = None

            # Clear sentence cards
            layout = cast("QVBoxLayout", self.main_window.content_layout)
            for i in reversed(range(layout.count())):
                item = layout.itemAt(i)
                if item is None:
                    continue
                widget = item.widget()
                if widget:
                    widget.setParent(None)

            self.main_window.sentence_cards = []
            if self.main_window.autosave_service:
                self.main_window.autosave_service.cancel()
            self.app_context.reset()
            self.app_context.set_main_window(self.main_window)

            # Reset window title
            self.main_window.setWindowTitle("Ænglisc Toolkit")

            # Show appropriate dialog based on remaining projects
            remaining_projects = Project.list(session=session)
            if not remaining_projects:
                # No projects remaining, show NewProjectDialog
                self.dialog.accept()
                NewProjectDialog(self.main_window).execute()
            else:
                # Projects remain, show OpenProjectDialog
                self.dialog.accept()
                OpenProjectDialog(self.main_window).execute()

            self.app_context.show_message("Project deleted", duration=2000)
        else:
            # Just close the dialog and show success
            self.dialog.accept()
            self.app_context.show_information(
                f'Project "{project.name}" deleted successfully.',
                title="Delete Successful",
            )
            self.app_context.show_message("Project deleted", duration=2000)

    def _add_button_box(self) -> None:
        """
        Add the button row to the dialog with three buttons.

        No button is the dialog's default, so pressing Enter in the filter box
        or the table does nothing (it can never delete or silently close).

        Side Effects:
            Creates the Cancel, "Export & Delete" and "Delete" buttons (both
            delete buttons disabled), connects their signals and adds the row
            to the dialog layout.

        """
        # Create custom button layout
        button_layout = QHBoxLayout()

        # Add "Cancel" button on the left
        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.dialog.reject)
        button_layout.addWidget(cancel_button)

        # Add stretch to push other buttons to the right
        button_layout.addStretch()

        # Add "Export & Delete" button ("&&" is Qt's escape for a literal "&")
        #: Exports the selected project, then deletes it; needs a selection.
        self.export_delete_button = QPushButton("Export && Delete")
        self.export_delete_button.setEnabled(False)  # Disabled until selection
        self.export_delete_button.clicked.connect(self._export_and_delete)
        button_layout.addWidget(self.export_delete_button)

        # Add "Delete" button
        #: Deletes the selected project after confirmation; needs a selection.
        self.delete_button = QPushButton("Delete")
        self.delete_button.setEnabled(False)  # Disabled until selection
        self.delete_button.clicked.connect(lambda: self._delete_project())  # noqa: PLW0108
        button_layout.addWidget(self.delete_button)

        for button in (cancel_button, self.export_delete_button, self.delete_button):
            button.setAutoDefault(False)
            button.setDefault(False)

        self.layout.addLayout(button_layout)

    def execute(self) -> None:
        """
        Execute the delete project dialog.
        """
        self.build()
        self.dialog.exec()
