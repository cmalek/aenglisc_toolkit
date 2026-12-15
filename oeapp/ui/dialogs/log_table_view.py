"""The Logs window's table view: copy, hover, cursor and detail requests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import QAbstractItemView, QFrame, QTableView, QWidget

from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogTableModel
from oeapp.ui.dialogs.log_row_delegate import LogRowDelegate

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent


class LogTableView(QTableView):
    """
    Frameless, newest-first table of log entries (ADR 0038 D6, D9, D10).

    The view copies the selected rows as Export lines (``QKeySequence.Copy``),
    reports the hovered row, shows a pointing hand over a detail link and
    asks for an entry's details on a link click, a double-click on a row with
    details, or Enter or Return on the current row with details. A single
    click elsewhere only selects. Link hit tests go through the
    :class:`LogRowDelegate` set as item delegate.

    Args:
        parent: Optional parent widget.

    """

    #: Emitted with a :class:`LogEntry` whose details should be shown.
    detail_requested = Signal(object)
    #: Emitted with the proxy row under the mouse, or ``-1`` when none.
    hover_row_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Create and configure the view.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("log_table")
        self.setShowGrid(False)
        self.setAlternatingRowColors(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWordWrap(False)
        self.setSortingEnabled(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setMouseTracking(True)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setSectionsClickable(False)
        header.setSortIndicatorShown(False)
        header.setHighlightSections(False)
        self.entered.connect(lambda index: self.hover_row_changed.emit(index.row()))
        self.viewportEntered.connect(lambda: self.hover_row_changed.emit(-1))
        self.viewport().installEventFilter(self)

    def selected_entries(self) -> list[LogEntry]:
        """
        Get the selected rows' entries.

        Returns:
            The entries in display order (newest first).

        """
        rows = sorted({index.row() for index in self.selectionModel().selectedRows()})
        return [entry for row in rows if (entry := self._entry_at_row(row))]

    def copy_selected(self) -> None:
        """
        Put the selected rows on the clipboard as Export lines.

        Side Effects:
            Replaces the clipboard text when any row is selected.
        """
        entries = self.selected_entries()
        if entries:
            text = "\n".join(entry.export_line() for entry in entries)
            QGuiApplication.clipboard().setText(text)

    def link_at(self, pos: QPoint) -> str | None:
        """
        Find the detail link under a viewport point.

        Args:
            pos: A point in viewport coordinates.

        Returns:
            The link's detail key, or ``None``.

        """
        delegate = self.itemDelegate()
        index = self.indexAt(pos)
        if not isinstance(delegate, LogRowDelegate) or not index.isValid():
            return None
        return delegate.link_at(index, self.visualRect(index), pos)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Clear the hovered row when the mouse leaves the viewport.

        Args:
            watched: The object the event is for.
            event: The event.

        Returns:
            ``False``, so the event is handled as usual.

        Side Effects:
            Emits :attr:`hover_row_changed` with ``-1`` and resets the cursor.

        """
        if watched is self.viewport() and event.type() == QEvent.Type.Leave:
            self.viewport().unsetCursor()
            self.hover_row_changed.emit(-1)
        return super().eventFilter(watched, event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Show a pointing hand over a detail link.

        Args:
            event: The mouse event.

        Side Effects:
            Sets or clears the viewport's cursor.

        """
        if self.link_at(event.position().toPoint()) is not None:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Select as usual, then ask for the details when a link was clicked.

        Args:
            event: The mouse event.

        Side Effects:
            May emit :attr:`detail_requested`.

        """
        super().mouseReleaseEvent(event)
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and self.link_at(pos):
            self._request(self.indexAt(pos))

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Ask for the details of a double-clicked row that has any.

        A double-click on the link itself is left to the click.

        Args:
            event: The mouse event.

        Side Effects:
            May emit :attr:`detail_requested`.

        """
        super().mouseDoubleClickEvent(event)
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and not self.link_at(pos):
            self._request(self.indexAt(pos))

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Copy on the Copy shortcut; open details on Enter or Return.

        Args:
            event: The key event.

        Side Effects:
            May replace the clipboard text or emit :attr:`detail_requested`.

        """
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selected()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self.currentIndex()
            if self.selectionModel().isRowSelected(current.row(), QModelIndex()):
                self._request(current)
            event.accept()
            return
        super().keyPressEvent(event)

    def _entry_at_row(self, row: int) -> LogEntry | None:
        """
        Get the entry shown in a proxy row.

        Args:
            row: The proxy row.

        Returns:
            The entry, or ``None`` when the row has none.

        """
        model = self.model()
        if model is None:
            return None
        entry = model.index(row, 0).data(LogTableModel.ENTRY_ROLE)
        return entry if isinstance(entry, LogEntry) else None

    def _request(self, index: QModelIndex) -> None:
        """
        Emit :attr:`detail_requested` for a row with details.

        Args:
            index: Any index of the row; invalid indexes are ignored.

        Side Effects:
            Emits :attr:`detail_requested` only when the entry has details.

        """
        if not index.isValid():
            return
        entry = self._entry_at_row(index.row())
        if entry is not None and entry.details:
            self.detail_requested.emit(entry)
