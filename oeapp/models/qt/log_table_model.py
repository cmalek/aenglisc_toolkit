"""Table model and filter proxy for the log viewer."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Final

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
)

from oeapp.models.log_entry import MAX_LOG_ROWS, LogEntry

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


class LogTableModel(QAbstractTableModel):
    """
    Table model for displaying log entries in file (chronological) order.

    Filtering and ordering are done by :class:`LogFilterProxy`.

    Args:
        parent: Parent.

    """

    #: A list of the column names.
    COLUMNS: Final[list[str]] = ["Timestamp", "Level", "Message", "Logger"]
    #: A dictionary of the column names to their indexes.
    COLUMN_INDEXES: Final[dict[str, int]] = {
        val: index for index, val in enumerate(COLUMNS)
    }
    #: Role giving the :class:`LogEntry` of a row, for any column.
    ENTRY_ROLE: Final = Qt.ItemDataRole.UserRole

    def __init__(self, parent: Any = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        #: Log entries, oldest first.
        self._entries: list[LogEntry] = []
        #: Display local time.
        self._display_local_time = False
        #: Max entries kept.
        self._max_lines = MAX_LOG_ROWS
        #: The serial number given to the next entry.
        self._next_serial = 0

    @property
    def display_local_time(self) -> bool:
        """
        Whether timestamps are shown in local time.

        Returns:
            ``True`` when local time is shown.

        """
        return self._display_local_time

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Get the number of rows in the model.

        Args:
            parent: The parent index.

        Returns:
            The number of log entries.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self._entries)

    def columnCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Get the number of columns in the model.

        Args:
            parent: The parent index.

        Returns:
            The number of columns.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self.COLUMNS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Get the header data for the given section.

        Args:
            section: The section index.
            orientation: The orientation of the header.
            role: The role of the header.

        Returns:
            The column title for horizontal display headers, right alignment
            for the Logger title (its cells are right-aligned), else ``None``.

        """
        if orientation != Qt.Orientation.Horizontal or not (
            0 <= section < len(self.COLUMNS)
        ):
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if section == self.COLUMN_INDEXES["Logger"]:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            return None
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if section == self.COLUMN_INDEXES["Timestamp"]:
            zone = "local" if self._display_local_time else "UTC"
            return f"Timestamp ({zone}) ▾"
        return self.COLUMNS[section]

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return display text or the entry for a cell.

        Args:
            index: Index.
            role: Role.

        Returns:
            Cell text, the :class:`LogEntry` for ``ENTRY_ROLE``, or ``None``.

        """
        if not index.isValid() or not (0 <= index.row() < len(self._entries)):
            return None
        entry = self._entries[index.row()]
        if role == self.ENTRY_ROLE:
            return entry
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        cells = (
            entry.timestamp_text(self._display_local_time),
            entry.level_text,
            entry.display_text,
            entry.logger or "",
        )
        return cells[index.column()] if index.column() < len(cells) else None

    def _to_entries(
        self, logs: Iterable[Mapping[str, Any] | LogEntry]
    ) -> list[LogEntry]:
        """
        Turn records into entries, numbering the new ones.

        Args:
            logs: Records or ready entries.

        Returns:
            The entries, in order.

        """
        entries: list[LogEntry] = []
        for log in logs:
            if isinstance(log, LogEntry):
                entries.append(log)
                continue
            entries.append(LogEntry.from_record(log, self._next_serial))
            self._next_serial += 1
        return entries

    def set_logs(self, logs: Iterable[Mapping[str, Any] | LogEntry]) -> None:
        """
        Replace all log entries.

        Args:
            logs: The new records, oldest first.

        """
        entries = self._to_entries(logs)
        self.beginResetModel()
        self._entries = entries[-self._max_lines :]
        self.endResetModel()

    def add_log(self, log: Mapping[str, Any] | LogEntry) -> None:
        """
        Append one log entry, keeping the line limit.

        Args:
            log: The new record.

        """
        self.add_logs([log])

    def add_logs(self, logs: Iterable[Mapping[str, Any] | LogEntry]) -> None:
        """
        Append log entries without resetting the model, keeping the limit.

        Oldest rows beyond the limit are removed first (``beginRemoveRows``),
        then the new rows are inserted once (``beginInsertRows``), so views keep
        their selection.

        Args:
            logs: The new records, oldest first.

        """
        entries = self._to_entries(logs)[-self._max_lines :]
        if not entries:
            return
        overflow = min(
            len(self._entries) + len(entries) - self._max_lines, len(self._entries)
        )
        if overflow > 0:
            self.beginRemoveRows(QModelIndex(), 0, overflow - 1)
            del self._entries[:overflow]
            self.endRemoveRows()
        first = len(self._entries)
        self.beginInsertRows(QModelIndex(), first, first + len(entries) - 1)
        self._entries.extend(entries)
        self.endInsertRows()

    def set_display_local_time(self, local: bool) -> None:
        """
        Toggle timestamp display between UTC and local time.

        Args:
            local: Whether to show local time.

        """
        self._display_local_time = local
        if self._entries:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._entries) - 1, len(self.COLUMNS) - 1),
            )
        column = self.COLUMN_INDEXES["Timestamp"]
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, column, column)

    def get_log_at(self, source_row: int) -> LogEntry | None:
        """
        Get the entry at a source row.

        Args:
            source_row: The row in this (source) model.

        Returns:
            The entry, or ``None`` when out of range.

        """
        if 0 <= source_row < len(self._entries):
            return self._entries[source_row]
        return None


class LogFilterProxy(QSortFilterProxyModel):
    """
    Filter log rows by minimum level and text; newest source row first.

    Args:
        parent: Parent.

    """

    def __init__(self, parent: Any = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        #: Lower-cased filter text.
        self._text = ""
        #: Minimum level rank (0 shows everything).
        self._min_rank = 0
        self.sort(0, Qt.SortOrder.DescendingOrder)

    @staticmethod
    def _rank(level: str) -> int:
        """
        Return the numeric rank of a level name.

        Args:
            level: Level name in any case.

        Returns:
            The standard ``logging`` value; ``0`` for unknown names.

        """
        return logging.getLevelNamesMapping().get(level.upper(), 0)

    def set_filter(self, text: str, level: str) -> None:
        """
        Set both filters and re-evaluate rows once.

        Args:
            text: Case-insensitive substring of the entry's search text.
            level: Minimum level name, for example ``"WARNING"``.

        """
        self.beginFilterChange()
        self._text = text.lower()
        self._min_rank = self._rank(level)
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(  # noqa: N802
        self,
        source_row: int,
        source_parent: QModelIndex | QPersistentModelIndex,  # noqa: ARG002
    ) -> bool:
        """
        Accept a row that meets the level threshold and contains the text.

        Entries with no known level always pass the level threshold.

        Args:
            source_row: Row in the source model.
            source_parent: Parent index in the source model.

        Returns:
            Whether the row is shown.

        """
        source = self.sourceModel()
        if not isinstance(source, LogTableModel):
            return True
        entry = source.get_log_at(source_row)
        if entry is None:
            return False
        rank = entry.rank()
        if rank is not None and rank < self._min_rank:
            return False
        return self._text in entry.search_text

    def lessThan(  # noqa: N802
        self,
        left: QModelIndex | QPersistentModelIndex,
        right: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Order rows by source row, so descending is newest first.

        Args:
            left: Left source index.
            right: Right source index.

        Returns:
            Whether ``left`` sorts before ``right``.

        """
        return left.row() < right.row()
