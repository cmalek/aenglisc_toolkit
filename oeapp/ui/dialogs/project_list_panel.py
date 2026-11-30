"""Shared project list (filter box, empty state, sortable table) for dialogs."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.models.qt.project_table_model import ProjectTableModel
from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent


class ProjectListPanel(QWidget):
    """
    Filterable, sortable list of projects with an explicit selection policy.

    The panel answers "which project did the user choose?" from the selection
    model's selected rows only, never from the current index. When a filter
    hides the selected project the selection is cleared rather than moved to
    a neighbouring row. With ``select_first_match`` true, a non-blank filter
    that leaves nothing selected selects the top visible row.

    Args:
        empty_text: Label text shown when there are no projects at all.

    Keyword Args:
        select_first_match: Whether a non-blank filter auto-selects the top
            visible row when nothing is selected.
        parent: Optional parent widget.

    """

    #: Label text when projects exist but the filter hides all of them.
    NO_MATCH_TEXT: Final[str] = "No projects match the filter."

    #: Emitted whenever the selected project may have changed.
    selection_changed = Signal()

    def __init__(
        self,
        empty_text: str,
        *,
        select_first_match: bool,
        parent: QWidget | None = None,
    ) -> None:
        """
        Build the filter box, empty-state label and table.

        Args:
            empty_text: Label text shown when there are no projects at all.

        Keyword Args:
            select_first_match: Whether a non-blank filter auto-selects the top
                visible row when nothing is selected.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        #: Label text shown when there are no projects at all.
        self._empty_text = empty_text
        #: Whether a non-blank filter auto-selects the top visible row.
        self._select_first_match = select_first_match
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._build_filter()
        layout.addWidget(self.filter_edit)
        #: Empty-state label, above the table; visible when nothing shows.
        self.empty_label = QLabel(empty_text, self)
        layout.addWidget(self.empty_label)
        self._build_table()
        layout.addWidget(self.table)
        self.setTabOrder(self.filter_edit, self.table)
        self._update_empty_state()

    def _build_filter(self) -> None:
        """Build the filter line edit and connect it to the proxy."""
        #: Filter box; its text is folded and applied to the name column.
        self.filter_edit = QLineEdit(self)
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setPlaceholderText("Search projects...")
        self.filter_edit.setAccessibleName("Filter projects")
        self.filter_edit.textChanged.connect(self._on_filter_changed)

    def _build_table(self) -> None:
        """Build the table view over the filter/sort proxy and the source model."""
        #: Source model holding project row snapshots.
        self.source_model = ProjectTableModel(self)
        #: Stock proxy: custom roles carry the folded filter text and sort scalar.
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.source_model)
        self.proxy.setFilterKeyColumn(0)
        self.proxy.setFilterRole(ProjectTableModel.FILTER_ROLE)
        self.proxy.setSortRole(ProjectTableModel.SORT_ROLE)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

        #: Table view showing the proxy.
        self.table = QTableView(self)
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self.table.selectionModel().selectionChanged.connect(self.selection_changed)

    def reload(self) -> None:
        """
        Reload all projects from the database, leaving nothing selected.

        The model reset clears the table's selection itself, so no explicit
        ``clearSelection`` is needed.

        Side Effects:
            Reads the runtime session, resets the source model, updates the
            empty state and emits ``selection_changed``.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: A database error from
                ``Project.list``. It propagates (the dialogs do not catch it)
                before the model is touched, so the previous rows and
                selection stay as they were.

        """
        self.source_model.reload(Project.list(session=get_runtime_session()))
        self._update_empty_state()
        self.selection_changed.emit()

    def selected_project_id(self) -> int | None:
        """
        Return the id of the selected project.

        Only selected rows count; a current index without a selection (Tab
        into the table, Ctrl+click deselect) is not a choice.

        Returns:
            The selected project's id, or ``None`` when no row is selected.

        """
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.source_model.row_id(self.proxy.mapToSource(rows[0]).row())

    def focus_filter(self) -> None:
        """
        Give the filter box keyboard focus.

        Side Effects:
            Moves keyboard focus.

        """
        self.filter_edit.setFocus()

    def visible_count(self) -> int:
        """
        Return the number of rows the filter lets through.

        Returns:
            The proxy row count.

        """
        return self.proxy.rowCount()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Clear the filter on Esc when it has text; otherwise let the parent act.

        Args:
            event: The key event.

        """
        if event.key() == Qt.Key.Key_Escape and self.filter_edit.text():
            self.filter_edit.clear()
            event.accept()
            return
        event.ignore()

    def _on_filter_changed(self, text: str) -> None:
        """
        Apply the folded filter and enforce the selection policy (ADR 0021 D5).

        Args:
            text: Raw text from the filter box.

        """
        previous = self.selected_project_id()
        self.proxy.setFilterFixedString(normalize_old_english(text) or "")
        if self.selected_project_id() != previous:
            # Qt moved (or, from a bare current index, created) a selection on
            # a neighbour; the user did not choose it.
            self.table.clearSelection()
            self.table.setCurrentIndex(QModelIndex())
        if (
            self._select_first_match
            and text.strip()
            and self.selected_project_id() is None
            and self.proxy.rowCount() > 0
        ):
            self.table.selectRow(0)
        self._update_empty_state()
        self.selection_changed.emit()

    def _update_empty_state(self) -> None:
        """Show the right empty-state label and hide the table when nothing shows."""
        shown = self.proxy.rowCount()
        self.empty_label.setText(
            self._empty_text
            if self.source_model.rowCount() == 0
            else self.NO_MATCH_TEXT
        )
        had_focus = self.table.hasFocus()
        self.empty_label.setVisible(shown == 0)
        self.table.setVisible(shown > 0)
        if had_focus and shown == 0:
            self.focus_filter()
