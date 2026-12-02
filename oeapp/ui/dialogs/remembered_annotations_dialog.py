"""Remembered annotation management dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import object_session

from oeapp.db import get_runtime_session
from oeapp.models import RememberedAnnotation
from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
)
from oeapp.models.remembered_annotation import AmbiguousRememberedSpellingError
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.ui.change_failure import dialog_not_saved_text
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.screen_fit import ScreenFit
from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QShowEvent


class RememberedAnnotationsDialog(QDialog):
    """
    Manage remembered annotations for one scope.

    Args:
        project_id: Project scope to edit, or ``None`` for global entries.
        parent: Parent widget for the dialog.

    """

    #: Default dialog width in pixels.
    DIALOG_WIDTH: Final[int] = 760
    #: Default dialog height in pixels.
    DIALOG_HEIGHT: Final[int] = 420
    #: Empty-state text when the scope has no entries.
    NO_ENTRIES_TEXT: Final[str] = "No remembered annotations in this scope."
    #: Empty-state text when the filter hides every entry.
    NO_MATCH_TEXT: Final[str] = "No entries match the filter."

    def __init__(self, project_id: int | None, parent: QWidget | None = None) -> None:
        """
        Initialize the remembered-annotation management dialog.

        Args:
            project_id: Project scope to edit, or ``None`` for global entries.
            parent: Parent widget for the dialog.

        """
        super().__init__(parent)
        #: Project scope being managed, or ``None`` for global remembered entries.
        self.project_id = project_id
        #: Service used to persist remembered annotation edits.
        self.service = RememberedAnnotationService()
        #: Whether the first-show geometry has been applied.
        self._geometry_applied = False
        self._build()
        self._reload_entries()

    @property
    def title(self) -> str:
        """
        Return the dialog title for the current scope.

        Returns:
            The title string shown in the window chrome.

        """
        if self.project_id is None:
            return "Global Remembered Annotations"
        return "Project Remembered Annotations"

    def _build(self) -> None:
        """Build the remembered annotation management UI."""
        self.setWindowTitle(self.title)
        self.setModal(True)

        layout = QVBoxLayout(self)

        self.filter_edit = QLineEdit(self)
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setPlaceholderText("Filter entries...")
        self.filter_edit.setAccessibleName("Filter remembered annotations")
        self.filter_edit.textChanged.connect(self._on_filter_changed)
        layout.addWidget(self.filter_edit)

        self.empty_label = QLabel(self.NO_ENTRIES_TEXT)
        layout.addWidget(self.empty_label)

        self._build_table()
        layout.addWidget(self.table)

        button_row = QHBoxLayout()
        new_button = QPushButton("New", self)
        new_button.clicked.connect(self._create_new)
        button_row.addWidget(new_button)
        edit_button = QPushButton("Edit", self)
        edit_button.clicked.connect(self._edit_selected)
        button_row.addWidget(edit_button)
        delete_button = QPushButton("Delete", self)
        delete_button.clicked.connect(self._delete_selected)
        button_row.addWidget(delete_button)
        button_row.addStretch()
        close_button = QPushButton("Close", self)
        close_button.clicked.connect(self.accept)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)
        self.setTabOrder(self.filter_edit, self.table)

    def _build_table(self) -> None:
        """Build the table view over the filter/sort proxy and the source model."""
        #: Source model holding row snapshots.
        self.source_model = RememberedAnnotationTableModel(self)
        #: Stock proxy: custom roles carry the folded filter text and sort scalar.
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.source_model)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterRole(RememberedAnnotationTableModel.FILTER_ROLE)
        self.proxy.setSortRole(RememberedAnnotationTableModel.SORT_ROLE)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

        self.table = QTableView(self)
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.doubleClicked.connect(self._edit_selected)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Size the dialog to the screen once, and focus the filter box.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        if not self._geometry_applied:
            self._geometry_applied = True
            self.setGeometry(
                ScreenFit.for_widget(self).default_geometry(
                    self.DIALOG_WIDTH, self.DIALOG_HEIGHT
                )
            )
        self.filter_edit.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Clear the filter on Esc when it has text; otherwise close as usual.

        Args:
            event: The key event.

        """
        if event.key() == Qt.Key.Key_Escape and self.filter_edit.text():
            self.filter_edit.clear()
            return
        super().keyPressEvent(event)

    def _on_filter_changed(self, text: str) -> None:
        """
        Apply the filter text, folded like project search, to the proxy.

        Args:
            text: Raw text from the filter box.

        """
        self.proxy.setFilterFixedString(normalize_old_english(text) or "")
        self._update_empty_state()

    def _update_empty_state(self) -> None:
        """Show the right empty-state label and hide the table when nothing shows."""
        total = self.source_model.rowCount()
        shown = self.proxy.rowCount()
        self.empty_label.setText(
            self.NO_ENTRIES_TEXT if total == 0 else self.NO_MATCH_TEXT
        )
        self.empty_label.setVisible(shown == 0)
        self.table.setVisible(shown > 0)

    def _reload_entries(self) -> None:
        """Reload remembered entries for the current scope into the table."""
        session = get_runtime_session()
        self.source_model.reload(
            RememberedAnnotation.list_for_scope(self.project_id, session=session)
        )
        self._update_empty_state()

    def _selected_entry(self) -> RememberedAnnotation | None:
        """
        Return the currently selected remembered entry.

        Returns:
            The selected remembered annotation, or ``None`` when nothing valid
            is selected.

        """
        session = get_runtime_session()
        index = self.table.currentIndex()
        if not index.isValid():
            return None
        entry_id = self.source_model.row_id(self.proxy.mapToSource(index).row())
        if entry_id is None:
            return None
        return RememberedAnnotation.get(entry_id, session=session)

    def _create_new(self) -> None:
        """Create a new remembered annotation entry."""
        session = get_runtime_session()
        token_text, accepted = QInputDialog.getText(
            self,
            "Remembered Token",
            "Token spelling:",
            text="",
        )
        if not accepted:
            return
        token_text = token_text.strip()
        if not token_text:
            QMessageBox.warning(self, "Invalid Token", "Token text cannot be empty.")
            return
        matches = RememberedAnnotation.matches_in_scope(
            token_text, self.project_id, session=session
        )
        if len(matches) > 1:
            spellings = " / ".join(entry.token_text for entry in matches)
            QMessageBox.warning(
                self,
                "Ambiguous Remembered Annotation",
                "These remembered annotations conflict, so a new one was not created:\n"
                f"{spellings}\n\nDelete one of them first.",
            )
            return
        if len(matches) == 1:
            QMessageBox.information(
                self,
                "Remembered Annotation",
                "A remembered annotation for this spelling already exists in this "
                "scope. Opening it for editing. The saved spelling stays as it is.",
            )
            self._open_editor(matches[0])
            return
        self._open_editor(RememberedAnnotation(token_text=token_text))

    def _edit_selected(self) -> None:
        """Edit the currently selected remembered annotation."""
        entry = self._selected_entry()
        if entry is None:
            return
        self._open_editor(entry)

    def _open_editor(self, entry: RememberedAnnotation) -> None:
        """
        Open the remembered entry editor modal.

        Args:
            entry: Remembered annotation entry to edit and persist on save.

        """
        modal = AnnotationModal(remembered_annotation=entry, parent=self)
        if modal.exec():
            try:
                self.service.save_entry(
                    token_text=entry.token_text,
                    project_id=self.project_id,
                    field_data=entry.annotation_payload(),
                )
            except AmbiguousRememberedSpellingError as exc:
                QMessageBox.warning(
                    self,
                    "Ambiguous Remembered Annotation",
                    (
                        "These remembered annotations conflict, "
                        "so this one was not saved:\n"
                        f"{exc}\n\nDelete one of them first."
                    ),
                )
                return
            self._reload_entries()

    def _delete_selected(self) -> None:
        """
        Delete the currently selected remembered annotation with confirmation.

        Side Effects:
            Deletes and commits the entry. If that fails, rolls the session
            back and reports it without reloading; the entry stays listed.

        Raises:
            Exception: The delete failed and there is no main window to report
                it through.

        """
        entry = self._selected_entry()
        if entry is None:
            return
        confirmed = QMessageBox.question(
            self,
            "Delete Remembered Annotation",
            f"Delete remembered annotation for '{entry.token_text}'?",
        )
        if confirmed != QMessageBox.StandardButton.Yes:
            return
        session = object_session(entry)
        assert session is not None  # noqa: S101
        try:
            entry.delete()
            session.commit()
        except Exception as exc:
            session.rollback()
            app_context = getattr(self.parent(), "app_context", None)
            if app_context is None:
                raise
            app_context.failure_reporter.report(
                error=exc,
                action="Delete remembered annotation",
                text=dialog_not_saved_text("remembered annotation"),
                reload=False,
            )
            return
        self._reload_entries()
