from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import set_style_property

from .new_project import NewProjectDialog
from .open_project_list import OpenProjectPicker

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
    DIALOG_WIDTH: Final[int] = 620
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 560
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
            gives the search field keyboard focus.

        """
        self.dialog = QDialog(self.main_window)
        self.dialog.setObjectName("open_project_dialog")
        self.dialog.setWindowTitle("Open Project")
        self.dialog.setMinimumSize(
            ScreenFit.for_widget(self.main_window).bound_minimum(
                QSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
            )
        )
        self.dialog.resize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
        self.layout = QVBoxLayout(self.dialog)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        #: Search field, sort control and project list.
        self.panel = OpenProjectPicker(self.EMPTY_TEXT, parent=self.dialog)
        self.layout.addWidget(self.panel, 1)
        self.panel.reload()
        self._add_footer()
        # Connect only once the buttons exist: the slot reads ``ok_button``.
        self.panel.selection_changed.connect(self._update_ok_enabled)
        self.panel.open_requested.connect(self.open_project)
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

    def _add_footer(self) -> None:
        """
        Add the footer: New project at the left, Cancel and Open at the right.
        """
        footer = QFrame(self.dialog)
        footer.setObjectName("open_footer")
        row = QHBoxLayout(footer)
        row.setContentsMargins(24, 14, 24, 14)

        #: Text button opening the New Project dialog.
        self.new_button = QPushButton("+ New project", footer)
        font = QFont()
        font.setPointSizeF(13.5)
        # Font first: a later polish by the stylesheet restores the old font.
        self.new_button.setFont(font)
        set_style_property(self.new_button, "variant", "link")
        self.new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_button.setFlat(True)
        self.new_button.clicked.connect(self._open_new_project_dialog)
        row.addWidget(self.new_button)
        row.addStretch()

        self.button_box = QDialogButtonBox(footer)
        #: The Open button; enabled only while a project is selected.
        self.ok_button = self.button_box.addButton(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText("Open")
        set_style_property(self.ok_button, "variant", "primary")
        cancel_button = self.button_box.addButton(
            QDialogButtonBox.StandardButton.Cancel
        )
        set_style_property(cancel_button, "variant", "secondary")
        for button in (self.ok_button, cancel_button):
            button.setFont(font)
        for button in (self.ok_button, cancel_button):
            button.setFixedHeight(36)
            button.setAutoDefault(False)
        self.ok_button.setDefault(False)
        self.button_box.accepted.connect(self.open_project)
        self.button_box.rejected.connect(self.dialog.reject)
        row.addWidget(self.button_box)
        self.layout.addWidget(footer)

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
