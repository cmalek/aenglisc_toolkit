"""Read-only Project info dialog for the Full Translation window (Task 13A)."""

from __future__ import annotations

from itertools import pairwise
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import Palette, theme

if TYPE_CHECKING:
    from oeapp.models.project import Project
    from oeapp.services.date_humanizer import DateHumanizer

#: Placeholder for a blank or missing project field.
NOT_SET_TEXT: Final[str] = "Not set"
#: Placeholder for blank project notes.
NO_NOTES_TEXT: Final[str] = "No project notes."
#: Dialog minimum width in pixels (fits a 1280x720 screen).
MIN_WIDTH_PX: Final[int] = 460
#: Dialog minimum height in pixels.
MIN_HEIGHT_PX: Final[int] = 360
#: Text interaction flags that allow selecting and copying.
_SELECTABLE: Final = (
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
)


class ProjectInfoDialog(ThemedWidgetMixin, QDialog):
    """
    Read-only, non-modal summary of a project record.

    The dialog never mutates or commits the project.

    Args:
        project: The project to show.
        humanizer: Words the created and modified moments.
        parent: Optional parent widget.

    """

    def __init__(
        self,
        project: Project,
        humanizer: DateHumanizer,
        parent: QWidget | None = None,
    ) -> None:
        """
        Build the rows and the Close button.

        Args:
            project: The project to show.
            humanizer: Words the created and modified moments.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("project_info_dialog")
        self.setWindowTitle("Project info")
        self.setModal(False)
        self.setMinimumSize(MIN_WIDTH_PX, MIN_HEIGHT_PX)
        #: Labels showing a muted placeholder.
        self._muted_labels: list[QLabel] = []
        #: Whether the notes field shows the muted placeholder.
        self._notes_blank = False
        #: Title value.
        self.title_value = self._value_label("Title", project.name)
        #: Source value.
        self.source_value = self._optional_label("Source", project.source)
        #: Translator value.
        self.translator_value = self._optional_label("Translator", project.translator)
        #: Read-only project notes.
        self.notes_value = self._notes_edit(project.notes)
        #: Created line.
        self.created_value = self._value_label(
            "Created", humanizer.phrase(project.created_at)
        )
        #: Last-modified line.
        self.modified_value = self._value_label(
            "Last modified", humanizer.phrase(project.updated_at)
        )
        #: Close button.
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.close)
        self._build_layout()
        self.on_theme_changed(theme().current())

    @classmethod
    def open_for(
        cls,
        existing: ProjectInfoDialog | None,
        project: Project,
        humanizer: DateHumanizer,
        parent: QWidget | None = None,
    ) -> ProjectInfoDialog:
        """
        Show the dialog, re-raising the existing one if it is still open.

        Args:
            existing: The dialog opened earlier, if any.
            project: The project to show.
            humanizer: Words the moments.
            parent: Optional parent widget for a new dialog.

        Returns:
            The visible dialog.

        Side Effects:
            Shows and raises a dialog; a stale hidden ``existing`` one is
            scheduled for deletion.

        """
        dialog = existing
        if dialog is None or not dialog.isVisible():
            if dialog is not None:
                dialog.deleteLater()
            dialog = cls(project, humanizer, parent)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _value_label(self, name: str, text: str) -> QLabel:
        """
        Make a selectable value label named for assistive tools.

        Args:
            name: The row name, also the accessible name.
            text: The text to show.

        Returns:
            The label.

        """
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(_SELECTABLE)
        label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        label.setAccessibleName(name)
        return label

    def _optional_label(self, name: str, value: str | None) -> QLabel:
        """
        Make a value label that shows a muted placeholder when blank.

        Args:
            name: The row name.
            value: The stored value, possibly None or blank.

        Returns:
            The label.

        """
        blank = value is None or not value.strip()
        label = self._value_label(name, NOT_SET_TEXT if blank else str(value))
        if blank:
            self._muted_labels.append(label)
        return label

    def _notes_edit(self, notes: str | None) -> QPlainTextEdit:
        """
        Make the read-only notes field.

        Args:
            notes: The project notes, possibly None or blank.

        Returns:
            The read-only editor, selectable and scrollable by keyboard.

        """
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setAccessibleName("Project notes")
        edit.setTextInteractionFlags(_SELECTABLE)
        self._notes_blank = notes is None or not notes.strip()
        edit.setPlainText(NO_NOTES_TEXT if self._notes_blank else str(notes))
        return edit

    def _build_layout(self) -> None:
        """Lay out the rows, buddies, tab order, and Close button."""
        form = QFormLayout()
        rows = (
            ("Title", self.title_value),
            ("Source", self.source_value),
            ("Translator", self.translator_value),
            ("Project notes", self.notes_value),
            ("Created", self.created_value),
            ("Last modified", self.modified_value),
        )
        for name, widget in rows:
            label = QLabel(name)
            label.setBuddy(widget)
            form.addRow(label, widget)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.close_btn)
        layout = QVBoxLayout(self)
        layout.addLayout(form, 1)
        layout.addLayout(buttons)
        order = [w for _, w in rows] + [self.close_btn]
        for first, second in pairwise(order):
            QWidget.setTabOrder(first, second)

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Colour the placeholders with the muted role.

        Args:
            palette: The new palette.

        Side Effects:
            Updates the placeholder widgets' palettes.

        """
        muted = QColor(palette.muted)
        for label in self._muted_labels:
            colours = label.palette()
            colours.setColor(QPalette.ColorRole.WindowText, muted)
            label.setPalette(colours)
        if self._notes_blank:
            colours = self.notes_value.palette()
            colours.setColor(QPalette.ColorRole.Text, muted)
            self.notes_value.setPalette(colours)
        super().on_theme_changed(palette)
