"""Delegate painting every cell of the Logs window table (ADR 0038 D6)."""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import (
    QAbstractProxyModel,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QSize,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QToolTip,
)

from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogTableModel
from oeapp.ui.dialogs.log_message_layout import MIN_ROW_HEIGHT, ROW_PAD_X, ROW_PAD_Y
from oeapp.ui.dialogs.log_row_painters import (
    LevelBadgePainter,
    LoggerPainter,
    MessagePainter,
    RowChrome,
    TimestampPainter,
)
from oeapp.ui.theming import Palette, theme

if TYPE_CHECKING:
    from PySide6.QtGui import QHelpEvent, QPainter

    from oeapp.ui.dialogs.log_message_layout import MessageGeometry
    from oeapp.ui.dialogs.log_row_height_sync import RowHeightSync

#: Timestamp column index.
_TIMESTAMP: Final = LogTableModel.COLUMN_INDEXES["Timestamp"]
#: Level column index.
_LEVEL: Final = LogTableModel.COLUMN_INDEXES["Level"]
#: Message column index.
_MESSAGE: Final = LogTableModel.COLUMN_INDEXES["Message"]
#: Logger column index.
_LOGGER: Final = LogTableModel.COLUMN_INDEXES["Logger"]


def first_baseline(geometry: MessageGeometry) -> float | None:
    """
    Get the first Message line's baseline in the content box.

    Args:
        geometry: A measured Message cell.

    Returns:
        The baseline's y from the content top, or ``None`` when there is no
        laid-out line.

    """
    if not geometry.items or geometry.items[0].layout.lineCount() == 0:
        return None
    first = geometry.items[0]
    return first.y + first.layout.lineAt(0).ascent()


class LogRowDelegate(QStyledItemDelegate):
    """
    Paint every cell of the Logs table from the palette.

    One delegate serves all columns and hands each to a painter
    collaborator. Hover is by row (:meth:`set_hover_row`) because Qt marks
    one cell only. Colours are read at paint time; fonts are built on first
    paint and dropped by :meth:`refresh`. Text in every column sits on the
    first Message line's baseline.

    Args:
        parent: Optional table view, repainted by :meth:`refresh`.
        sync: The row height sync that measures Message cells.

    """

    #: Gap, in pixels, between column contents; half sits in each cell.
    GAP: Final = 14
    #: Width, in pixels, of the selected row's accent bar.
    BAR_WIDTH: Final = RowChrome.BAR_WIDTH
    #: Alpha (0-255) of the selected row's accent fill.
    FILL_ALPHA: Final = RowChrome.FILL_ALPHA
    #: Tooltip shown over a detail link (ADR 0038 D10).
    LINK_TOOLTIP: Final = (
        "Click, double-click the row or press Enter to view the full text"
    )

    def __init__(self, parent: QTableView | None, sync: RowHeightSync) -> None:
        """
        Create the delegate and its painters with no hovered row.

        Args:
            parent: Optional table view.
            sync: The row height sync that measures Message cells.

        """
        super().__init__(parent)
        #: The view repainted by :meth:`refresh`, or ``None``.
        self._view = parent
        #: The row height sync that measures Message cells.
        self._sync = sync
        #: Row (in the proxy) under the mouse, or ``-1``.
        self._hover_row = -1
        #: Painter of row backgrounds, bars and dividers.
        self.chrome = RowChrome()
        #: Painter of the Timestamp column.
        self.timestamp = TimestampPainter()
        #: Painter of the Level column.
        self.badge = LevelBadgePainter()
        #: Painter of the Message column.
        self.message = MessagePainter()
        #: Painter of the Logger column.
        self.logger = LoggerPainter()

    def set_hover_row(self, row: int) -> None:
        """
        Record the hovered row.

        Args:
            row: Proxy row under the mouse; ``-1`` clears it.

        Side Effects:
            Changes what ``paint`` draws; the view must repaint.

        """
        self._hover_row = row

    def refresh(self) -> None:
        """
        Drop the fonts built at paint time and repaint the view.

        Side Effects:
            Resets each painter's font and updates the view's viewport.

        """
        for painter in (self.timestamp, self.badge, self.logger):
            painter.reset()
        if self._view is not None:
            self._view.viewport().update()

    def content_rect(self, column: int, cell_rect: QRect) -> QRect:
        """
        Get the rectangle a column's content may use.

        Args:
            column: Column number.
            cell_rect: The cell rectangle.

        Returns:
            The cell inset ``ROW_PAD_X`` at the row's outer edges, ``GAP / 2``
            at inner column edges and ``ROW_PAD_Y`` top and bottom.

        """
        half = self.GAP // 2
        left = ROW_PAD_X if column == _TIMESTAMP else half
        right = ROW_PAD_X if column == _LOGGER else half
        return cell_rect.adjusted(left, ROW_PAD_Y, -right, -ROW_PAD_Y)

    def level_badge_rect(
        self, cell_rect: QRect, index: QModelIndex | QPersistentModelIndex
    ) -> QRect:
        """
        Get where the Level badge of a row is painted.

        Args:
            cell_rect: The Level cell rectangle.
            index: Any index of the row.

        Returns:
            The badge rectangle, or an empty one when the row has no entry.

        """
        entry = _entry(index)
        if entry is None:
            return QRect()
        rect = self.content_rect(_LEVEL, cell_rect)
        return self.badge.badge_rect(rect, entry, self._baseline(entry, rect))

    def link_at(
        self,
        index: QModelIndex | QPersistentModelIndex,
        cell_rect: QRect,
        point: QPoint,
    ) -> str | None:
        """
        Find the detail link painted under a point.

        Args:
            index: The cell's index in the proxy.
            cell_rect: The cell rectangle, in the same coordinates as
                ``point``.
            point: The point to test.

        Returns:
            The link's detail key, or ``None`` when the cell is not a Message
            cell or no link is under the point.

        """
        entry = _entry(index)
        if index.column() != _MESSAGE or entry is None or not entry.details:
            return None
        content = self.content_rect(_MESSAGE, cell_rect)
        geometry = self._sync.geometry_for(entry)
        return self._sync.layout.hit_link(
            geometry, point.x() - content.left(), point.y() - content.top()
        )

    def sizeHint(  # noqa: N802
        self,
        option: QStyleOptionViewItem,  # noqa: ARG002
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        """
        Return the cell's size.

        Args:
            option: Style option (unused).
            index: Cell index in the proxy.

        Returns:
            Width 0 (the view sets widths); the measured row height for
            Message, ``MIN_ROW_HEIGHT`` for the other columns.

        """
        entry = _entry(index)
        if index.column() == _MESSAGE and entry is not None:
            return QSize(0, self._sync.row_height_for(entry))
        return QSize(0, MIN_ROW_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """
        Paint one cell from the current palette.

        Args:
            painter: Painter to draw with.
            option: Style option carrying rect and state.
            index: Cell index in the proxy.

        """
        palette = theme().current()
        rect = QRect(option.rect)
        painter.save()
        painter.setClipRect(rect)
        self.chrome.paint(
            painter,
            rect,
            palette,
            selected=bool(option.state & QStyle.StateFlag.State_Selected),
            hovered=index.row() == self._hover_row,
            first_column=index.column() == 0,
        )
        entry = _entry(index)
        if entry is not None:
            self._paint_content(painter, rect, index, entry, palette)
        painter.restore()

    def _paint_content(
        self,
        painter: QPainter,
        cell_rect: QRect,
        index: QModelIndex | QPersistentModelIndex,
        entry: LogEntry,
        palette: Palette,
    ) -> None:
        """
        Paint a cell's content with its column's painter.

        Args:
            painter: Painter to draw with.
            cell_rect: The cell rectangle.
            index: Cell index in the proxy.
            entry: The row's log entry.
            palette: Active palette.

        """
        column = index.column()
        rect = self.content_rect(column, cell_rect)
        if column == _MESSAGE:
            geometry = self._sync.geometry_for(entry)
            self.message.paint(painter, rect, entry, palette, geometry)
            return
        baseline = self._baseline(entry, rect)
        if column == _TIMESTAMP:
            local = _display_local_time(index)
            self.timestamp.paint(
                painter, rect, entry, palette, baseline=baseline, local=local
            )
        elif column == _LEVEL:
            self.badge.paint(painter, rect, entry, palette, baseline=baseline)
        elif column == _LOGGER:
            self.logger.paint(painter, rect, entry, palette, baseline=baseline)

    def _baseline(self, entry: LogEntry, rect: QRect) -> float | None:
        """
        Get the first Message line's baseline for a row.

        Args:
            entry: The row's log entry.
            rect: A content rectangle of the row.

        Returns:
            The absolute baseline, or ``None`` to centre text instead.

        """
        offset = first_baseline(self._sync.geometry_for(entry))
        return None if offset is None else rect.top() + offset

    def helpEvent(  # noqa: N802
        self,
        event: QHelpEvent,
        view: QAbstractItemView,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Show the full logger name when it is elided, or the link hint.

        Over a detail link in the Message column the tooltip says how to
        open the full text (ADR 0038 D10).

        Args:
            event: The tooltip help event.
            view: The view asking.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.

        Returns:
            Always ``True`` so the base class never shows its own tooltip.

        Side Effects:
            Shows or hides the global tooltip.

        """
        entry = _entry(index)
        if self.link_at(index, QRect(option.rect), event.pos()) is not None:
            QToolTip.showText(event.globalPos(), self.LINK_TOOLTIP, view)
            return True
        if index.column() == _LOGGER and entry is not None and entry.logger:
            width = self.content_rect(_LOGGER, option.rect).width()
            if self.logger.is_elided(entry, width):
                # Qt auto-detects rich text in tooltips; the span forces rich
                # mode so the escaped logger renders literally.
                tip = f"<span>{html.escape(entry.logger)}</span>"
                QToolTip.showText(event.globalPos(), tip, view)
                return True
        QToolTip.hideText()
        return True


def _entry(index: QModelIndex | QPersistentModelIndex) -> LogEntry | None:
    """
    Get the log entry of an index's row.

    Args:
        index: A cell index.

    Returns:
        The entry, or ``None`` when the index has none.

    """
    entry = index.data(LogTableModel.ENTRY_ROLE)
    return entry if isinstance(entry, LogEntry) else None


def _display_local_time(index: QModelIndex | QPersistentModelIndex) -> bool:
    """
    Whether the index's source model shows local time.

    Args:
        index: A cell index, possibly through proxies.

    Returns:
        The table model's Local time setting; ``False`` for other models.

    """
    model = index.model()
    while isinstance(model, QAbstractProxyModel):
        model = model.sourceModel()
    return isinstance(model, LogTableModel) and model.display_local_time
