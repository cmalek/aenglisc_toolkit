"""
Keep the Logs table's row heights in step with the wrapped Message cells.

Rows have explicit heights measured with :class:`MessageLayout` so the view
never asks a delegate for size hints (ADR 0038 D7).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QModelIndex, QObject, QPersistentModelIndex, QTimer
from PySide6.QtWidgets import QHeaderView, QTableView

from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogTableModel
from oeapp.ui.dialogs.log_message_layout import (
    MIN_ROW_HEIGHT,
    ROW_PAD_Y,
    MessageGeometry,
    MessageLayout,
)
from oeapp.ui.dialogs.log_row_delegate import LogRowDelegate

if TYPE_CHECKING:
    from oeapp.models.qt.log_table_model import LogFilterProxy


class RowHeightSync(QObject):
    """
    Measure Message cells and set every row's height explicitly.

    Inserted rows are measured synchronously inside ``rowsInserted``, so
    heights exist before the event loop turns. Resets, layout changes and
    Message column resizes re-measure every row once, after a short
    debounce (:attr:`REMEASURE_DELAY_MS`).
    Geometry is cached by ``entry.serial`` for the current width. The
    object is a child of the view, so its connections end with the view.

    Args:
        view: The table view whose rows are sized.
        proxy: The filter proxy the view shows.
        layout: The Message cell layout.
        message_column: The Message column's index.

    """

    #: Cache size above which the cache is emptied.
    MAX_CACHE: int = 2000
    #: Debounce, in milliseconds, before a full re-measure; a live drag-resize
    #: would otherwise re-measure every row on each event-loop turn.
    REMEASURE_DELAY_MS: int = 40

    def __init__(
        self,
        view: QTableView,
        proxy: LogFilterProxy,
        layout: MessageLayout,
        message_column: int = 2,
    ) -> None:
        """
        Store the collaborators; call :meth:`attach` to start syncing.

        Args:
            view: The table view whose rows are sized.
            proxy: The filter proxy the view shows.
            layout: The Message cell layout.
            message_column: The Message column's index.

        """
        super().__init__(view)
        #: The table view whose rows are sized.
        self._view = view
        #: The filter proxy the view shows.
        self._proxy = proxy
        #: The Message cell layout.
        self._layout = layout
        #: The Message column's index.
        self._column = message_column
        #: Cached geometry per entry serial, with the width it was measured at.
        self._cache: dict[int, tuple[int, MessageGeometry]] = {}
        #: Number of layout measurements made, for tests.
        self.measure_count = 0
        #: Single-shot timer that debounces full re-measures.
        self._timer = QTimer(view)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.REMEASURE_DELAY_MS)
        self._timer.timeout.connect(self.remeasure_all)

    def attach(self) -> None:
        """
        Fix the vertical header and connect the measuring signals.

        Side Effects:
            Sets the vertical header to ``Fixed`` and connects slots on the
            proxy and the horizontal header; run before the scroll anchor
            attaches.
        """
        self._view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self._proxy.rowsInserted.connect(self._on_rows_inserted)
        self._proxy.modelReset.connect(self._timer.start)
        self._proxy.layoutChanged.connect(self._timer.start)
        self._view.horizontalHeader().sectionResized.connect(self._on_section_resized)

    def geometry_for(self, entry: LogEntry) -> MessageGeometry:
        """
        Get an entry's Message geometry at the current width.

        Args:
            entry: The log entry.

        Returns:
            The cached geometry, measured first when missing or stale.

        """
        width = self._content_width()
        cached = self._cache.get(entry.serial)
        if cached is not None and cached[0] == width:
            return cached[1]
        if len(self._cache) >= self.MAX_CACHE:
            self._cache.clear()
        geometry = self._layout.measure(entry, width)
        self.measure_count += 1
        self._cache[entry.serial] = (width, geometry)
        return geometry

    def row_height_for(self, entry: LogEntry) -> int:
        """
        Get the row height an entry needs.

        Args:
            entry: The log entry.

        Returns:
            The content height plus vertical padding, at least
            ``MIN_ROW_HEIGHT``.

        """
        height = self.geometry_for(entry).height + 2 * ROW_PAD_Y
        return max(height, MIN_ROW_HEIGHT)

    def remeasure_all(self) -> None:
        """
        Set the height of every proxy row.

        Side Effects:
            Calls ``setRowHeight`` for each row.
        """
        self._apply(0, self._proxy.rowCount() - 1)

    @property
    def layout(self) -> MessageLayout:
        """
        The Message cell layout used to measure.

        Returns:
            The layout, which also answers link hit tests.

        """
        return self._layout

    def clear_cache(self) -> None:
        """Forget every cached geometry."""
        self._cache.clear()

    def _content_width(self) -> int:
        """
        Get the Message cell's content width.

        Returns:
            The column width less the delegate's column gap (half on each
            side), which is the Message box the delegate paints into.

        """
        return self._view.columnWidth(self._column) - LogRowDelegate.GAP

    def _on_section_resized(self, index: int, _old: int, _new: int) -> None:
        """
        Schedule a re-measure when the Message column is resized.

        Args:
            index: The resized column.

        """
        if index == self._column:
            self._timer.start()

    def _on_rows_inserted(
        self,
        _parent: QModelIndex | QPersistentModelIndex,
        first: int,
        last: int,
    ) -> None:
        """
        Measure the rows just inserted.

        Args:
            first: First inserted proxy row.
            last: Last inserted proxy row.

        """
        self._apply(first, last)

    def _apply(self, first: int, last: int) -> None:
        """
        Set the height of proxy rows ``first`` to ``last``.

        Args:
            first: First proxy row.
            last: Last proxy row.

        Side Effects:
            Calls ``setRowHeight`` for each row.

        """
        for row in range(first, last + 1):
            entry = self._proxy.index(row, 0).data(LogTableModel.ENTRY_ROLE)
            if isinstance(entry, LogEntry):
                self._view.setRowHeight(row, self.row_height_for(entry))
