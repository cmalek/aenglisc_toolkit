from typing import TYPE_CHECKING, Final

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.change_failure import dialog_not_saved_text

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


class EditProjectDialog:
    """
    Edit project dialog. This gets opened when the user clicks the "Edit Project..."
    menu item from the Project menu.

    This dialog allows the user to edit the project title, source, translator,
    and notes.

    Args:
        main_window: Main window instance
        project: Project instance to edit

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 600
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 500

    def __init__(self, main_window: "MainWindow", project: Project) -> None:
        """
        Initialize edit project dialog.

        Args:
            main_window: Main window.
            project: Project.

        """
        #: Main window.
        self.main_window = main_window
        #: Project.
        self.project = project
        #: App context.
        self.app_context = main_window.app_context

    def build(self) -> None:
        """
        Build the edit project dialog.
        """
        self.dialog = QDialog(self.main_window)
        self.dialog.setWindowTitle("Edit Project")
        self.dialog.setMinimumSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
        self.layout = QVBoxLayout(self.dialog)

        self._add_title_edit()
        self._add_metadata_fields()
        self.layout.addStretch()
        self._add_button_box()

    def _add_title_edit(self) -> None:
        """Add title edit."""
        self.title_edit = QLineEdit(self.dialog)
        self.title_edit.setText(self.project.name)
        self.layout.addWidget(QLabel("Project Title:"))
        self.layout.addWidget(self.title_edit)

    def _add_metadata_fields(self) -> None:
        """Add metadata fields."""
        self.source_edit = QTextEdit(self.dialog)
        self.source_edit.setPlainText(self.project.source or "")
        self.source_edit.setPlaceholderText("Enter bibliographic source...")
        self.source_edit.setMaximumHeight(100)
        self.layout.addWidget(QLabel("Source:"))
        self.layout.addWidget(self.source_edit)

        self.translator_edit = QLineEdit(self.dialog)
        self.translator_edit.setText(self.project.translator or "")
        self.translator_edit.setPlaceholderText("Enter translator name...")
        self.layout.addWidget(QLabel("Translator:"))
        self.layout.addWidget(self.translator_edit)

        self.notes_edit = QTextEdit(self.dialog)
        self.notes_edit.setPlainText(self.project.notes or "")
        self.notes_edit.setPlaceholderText("Enter project notes...")
        self.notes_edit.setMaximumHeight(100)
        self.layout.addWidget(QLabel("Notes:"))
        self.layout.addWidget(self.notes_edit)

    def _add_button_box(self) -> None:
        """Add button box."""
        self.button_box = QDialogButtonBox(self.dialog)
        self.button_box.addButton(QDialogButtonBox.StandardButton.Ok)
        self.button_box.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.save_project)
        self.button_box.rejected.connect(self.dialog.reject)
        self.layout.addWidget(self.button_box)

    def save_project(self) -> None:
        """
        Save project changes.

        This means:

        - Check if the title is empty
        - Check if the title already exists
        - Commit any other pending edits, so they are safe whatever happens next
        - Update the project with the new title, source, translator, and notes
        - Set the window title and breadcrumb to the new project name
        - Show a success message
        - If saving fails, roll the session back and report it; the dialog
          stays open with the user's text

        """
        session = get_runtime_session()
        title = self.title_edit.text().strip()
        if not title:
            self.app_context.show_error("Please enter a project title.")
            return

        source = self.source_edit.toPlainText().strip() or None
        translator = self.translator_edit.text().strip() or None
        notes = self.notes_edit.toPlainText().strip() or None

        # Check if title changed and if new title already exists
        if title != self.project.name and Project.exists(title, session=session):
            self.app_context.show_error(f'Project with title "{title}" already exists.')
            return

        try:
            # Commit other pending edits first, so a failure below rolls back
            # only these details and cannot discard unrelated work.
            session.commit()
            self.project.name = title
            self.project.source = source
            self.project.translator = translator
            self.project.notes = notes
            self.project.save()
            session.commit()
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            self.app_context.failure_reporter.report(
                error=exc,
                action="Edit project",
                text=dialog_not_saved_text("project details"),
                reload=False,
            )
        else:
            self.main_window.setWindowTitle(f"Ænglisc Toolkit - {self.project.name}")
            self.main_window.breadcrumb.set_project_name(self.project.name)
            self.app_context.show_message("Project updated")
            self.dialog.accept()

    def execute(self) -> None:
        """Execute dialog."""
        self.build()
        self.dialog.exec()
