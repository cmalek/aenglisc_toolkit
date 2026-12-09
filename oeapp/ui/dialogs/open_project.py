from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import set_style_property

from .new_project import NewProjectDialog
from .project_list_panel import ProjectListPanel

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


class OpenProjectDialog:
    """
    Open project dialog.  This gets opened when the user clicks the "Open Project..."
    menu item from the File menu.

    Args:
        main_window: Main window.

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 600
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 500
    #: Panel text shown when there are no projects at all.
    EMPTY_TEXT: Final[str] = "No projects yet. Use New project to create one."

    def __init__(self, main_window: "MainWindow") -> None:
        """
        Initialize open project dialog.

        Args:
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: App context.
        self.app_context = main_window.app_context

    def build(self) -> None:
        """
        Build the open project dialog.

        Side Effects:
            Creates the dialog and its widgets, loads the project list and
            gives the filter box keyboard focus.

        """
        self.dialog = QDialog(self.main_window)
        self.dialog.setObjectName("open_project_dialog")
        self.dialog.setWindowTitle("Open Project")
        self.dialog.setMinimumSize(
            ScreenFit.for_widget(self.main_window).bound_minimum(
                QSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
            )
        )
        self.layout = QVBoxLayout(self.dialog)
        #: Shared project list: filter box, empty state and sortable table.
        self.panel = ProjectListPanel(
            self.EMPTY_TEXT, select_first_match=True, parent=self.dialog
        )
        self.layout.addWidget(self.panel)
        self.panel.reload()
        self._add_button_box()
        # Connect only once the buttons exist: the slot reads ``ok_button``.
        self.panel.selection_changed.connect(self._update_ok_enabled)
        self._update_ok_enabled()
        self.panel.focus_filter()

    def _update_ok_enabled(self) -> None:
        """
        Enable Open only while a visible project is selected.

        Side Effects:
            Enables or disables the Open button.

        """
        self.ok_button.setEnabled(self.panel.selected_project_id() is not None)

    def _open_new_project_dialog(self) -> None:
        """
        Open the NewProjectDialog and close the OpenProjectDialog.
        """
        self.dialog.reject()  # Close the OpenProjectDialog
        new_project_dialog = NewProjectDialog(self.main_window)
        new_project_dialog.execute()

    def _add_button_box(self) -> None:
        """
        Add the button box to the dialog.  The button box will be used to accept
        or cancel the dialog.
        """
        # Create a horizontal layout for the buttons
        button_layout = QHBoxLayout()

        # Add "New project" button on the left
        new_project_button = QPushButton("New project")
        new_project_button.clicked.connect(self._open_new_project_dialog)
        button_layout.addWidget(new_project_button)

        # Add stretch to push button box to the right
        button_layout.addStretch()

        # Add the standard button box on the right
        self.button_box = QDialogButtonBox(self.dialog)
        #: The Open button; enabled only while a project is selected.
        self.ok_button = self.button_box.addButton(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText("Open")
        set_style_property(self.ok_button, "variant", "primary")
        cancel_button = self.button_box.addButton(
            QDialogButtonBox.StandardButton.Cancel
        )
        set_style_property(cancel_button, "variant", "secondary")
        self.button_box.accepted.connect(self.open_project)
        self.button_box.rejected.connect(self.dialog.reject)
        button_layout.addWidget(self.button_box)

        self.layout.addLayout(button_layout)

    def open_project(self) -> None:
        """
        Open the selected project.

        Does nothing when no visible project is selected.  When the project has
        been deleted since the list was loaded, warns instead of opening.

        Side Effects:
            Loads the project into the main window, sets the window title,
            shows a status message and accepts the dialog.
        """
        project_id = self.panel.selected_project_id()
        if project_id is None:
            return
        project = Project.get(project_id, session=get_runtime_session())
        if project is None:
            self.app_context.show_warning("Project not found")
            return
        self.main_window.load_project(project)
        self.main_window.setWindowTitle(f"Ænglisc Toolkit - {project.name}")
        self.app_context.show_message("Project opened")
        self.dialog.accept()

    def execute(self) -> None:
        """
        Show the dialog modally.

        Opening happens in ``open_project`` through the OK button's
        ``accepted`` signal, never from the result of ``exec()``.
        """
        self.build()
        self.dialog.exec()
