"""
Keep the Logs table still when live rows arrive above a scrolled view.

New entries insert at proxy row 0 (newest first). A user who has scrolled
away from the top would see the content jump down by the inserted rows'
height; the anchor adds that height to the scroll position instead
(ADR 0038 D9).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QModelIndex, QObject, QPersistentModelIndex

if TYPE_CHECKING:
    from PySide6.QtWidgets import QTableView

    from oeapp.models.qt.log_table_model import LogFilterProxy


class ScrollAnchor(QObject):
    """
    Hold the visible rows in place when rows are inserted above them.

    Only inserts that come from the source model (live appends) are
    anchored; rows a filter change brings back are ignored, because the
    dialog scrolls to the top for those. At scroll position 0 nothing is
    done, so new rows appear at the top. Attach after the row height sync,
    so inserted rows already have their measured heights. The anchor is a
    child of the view, so it is destroyed with the view and Qt drops its
    connections then.

    Args:
        view: The table view to keep still.
        proxy: The filter proxy the view shows.

    """

    def __init__(self, view: QTableView, proxy: LogFilterProxy) -> None:
        """
        Store the collaborators; call :meth:`attach` to start anchoring.

        Args:
            view: The table view to keep still.
            proxy: The filter proxy the view shows.

        """
        super().__init__(view)
        #: The table view kept still.
        self._view = view
        #: The filter proxy the view shows.
        self._proxy = proxy
        #: Whether the source model is inserting rows right now.
        self._source_inserting = False
        #: Scroll position captured just before the proxy inserts rows.
        self._captured = 0

    def attach(self) -> None:
        """
        Connect to the source model's and the proxy's insert signals.

        Side Effects:
            Connects slots; run after the row height sync attaches.
        """
        source = self._proxy.sourceModel()
        source.rowsAboutToBeInserted.connect(self._on_source_about_to_insert)
        source.rowsInserted.connect(self._on_source_inserted)
        self._proxy.rowsAboutToBeInserted.connect(self._on_about_to_insert)
        self._proxy.rowsInserted.connect(self._on_inserted)

    def _on_source_about_to_insert(self, *_args: object) -> None:
        """
        Mark that the next proxy inserts come from a live append.

        Args:
            *_args: Ignored signal arguments.

        """
        self._source_inserting = True

    def _on_source_inserted(self, *_args: object) -> None:
        """
        Mark the end of a live append.

        Args:
            *_args: Ignored signal arguments.

        """
        self._source_inserting = False

    def _on_about_to_insert(self, *_args: object) -> None:
        """
        Capture the scroll position before the proxy inserts rows.

        Args:
            *_args: Ignored signal arguments.

        """
        self._captured = self._view.verticalScrollBar().value()

    def _on_inserted(
        self,
        _parent: QModelIndex | QPersistentModelIndex,
        first: int,
        last: int,
    ) -> None:
        """
        Move the scroll position down by the inserted rows' height.

        Args:
            _parent: Parent of the inserted rows (always the root here).
            first: First inserted proxy row.
            last: Last inserted proxy row.

        Side Effects:
            Sets the vertical scroll bar's value. When the scroll range has
            not yet grown to hold it (the view lays out on a deferred timer),
            the view's geometry is updated first, so the value is never
            clamped near the bottom.

        """
        if not self._source_inserting or self._captured <= 0 or first != 0:
            return
        added = sum(self._view.rowHeight(row) for row in range(first, last + 1))
        target = self._captured + added
        bar = self._view.verticalScrollBar()
        if bar.maximum() < target:
            self._view.updateGeometries()
        bar.setValue(target)
