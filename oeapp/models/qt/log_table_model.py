"""Table model and filter proxy for the log viewer."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
)

#: Epoch used to turn timestamps into integer microseconds.
_EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=UTC)
#: One microsecond, the unit of the timestamp sort role.
_MICROSECOND: Final[timedelta] = timedelta(microseconds=1)


class LogTableModel(QAbstractTableModel):
    """
    Table model for displaying log entries in file (chronological) order.

    Filtering and ordering are done by :class:`LogFilterProxy` and the view.

    Args:
        parent: Parent.

    """

    #: A list of the column names.
    COLUMNS: Final[list[str]] = ["Timestamp", "Level", "Message"]
    #: A dictionary of the column names to their indexes.
    COLUMN_INDEXES: Final[dict[str, int]] = {
        val: index for index, val in enumerate(COLUMNS)
    }
    #: Timestamp display format, with microseconds.
    TIMESTAMP_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S.%f"
    #: Role giving the integer microsecond sort key of the timestamp column.
    SORT_ROLE: Final = Qt.ItemDataRole.UserRole

    def __init__(self, parent: Any = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        #: Log lines, oldest first.
        self._logs: list[dict[str, Any]] = []
        #: Display local time.
        self._display_local_time = False
        #: Max lines kept.
        self._max_lines = 1000

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Get the number of rows in the model.

        Args:
            parent: The parent index.

        Returns:
            The number of log lines.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self._logs)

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
            The column title for horizontal display headers, else ``None``.

        """
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
        ):
            return self.COLUMNS[section]
        return None

    def format_message(self, log: dict[str, Any]) -> str:
        """
        Format the log message with extra key-value pairs.

        Args:
            log: Log.

        Returns:
            The event text followed by ``key=value`` pairs.

        """
        event = str(log.get("event", ""))
        extra_parts = []
        for key, value in log.items():
            if key not in ("event", "level", "timestamp"):
                extra_parts.append(f"{key}={value}")

        if extra_parts:
            return f"{event} {' '.join(extra_parts)}"
        return event

    def _timestamp_text(self, log: dict[str, Any]) -> Any:
        """
        Format a log's timestamp for display.

        Args:
            log: The log line.

        Returns:
            Text with microseconds, or the raw value when it cannot be parsed.

        """
        ts_str = log.get("timestamp", "")
        try:
            dt = datetime.fromisoformat(ts_str)
        except (ValueError, TypeError):
            return ts_str
        if self._display_local_time:
            dt = dt.astimezone()
        return dt.strftime(self.TIMESTAMP_FORMAT)

    @staticmethod
    def _timestamp_micros(log: dict[str, Any]) -> int:
        """
        Return the timestamp as integer microseconds since the epoch, in UTC.

        Args:
            log: The log line.

        Returns:
            Microseconds; naive timestamps are read as UTC; ``-1`` when the
            timestamp is missing or unparseable (sorts oldest).

        """
        try:
            dt = datetime.fromisoformat(log.get("timestamp", ""))
        except (ValueError, TypeError):
            return -1
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return (dt - _EPOCH) // _MICROSECOND

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return display text or the timestamp sort key for a cell.

        Args:
            index: Index.
            role: Role.

        Returns:
            Cell text, the integer sort key for ``SORT_ROLE`` on column 0, or
            ``None``.

        """
        if not index.isValid() or not (0 <= index.row() < len(self._logs)):
            return None

        log = self._logs[index.row()]
        column = index.column()
        is_display = role == Qt.ItemDataRole.DisplayRole
        is_sort = role == self.SORT_ROLE
        if not (is_display or is_sort):
            return None
        if column == self.COLUMN_INDEXES["Timestamp"]:
            return self._timestamp_micros(log) if is_sort else self._timestamp_text(log)
        if column == self.COLUMN_INDEXES["Level"]:
            return log.get("level", "").upper()
        return self.format_message(log)

    def set_logs(self, logs: list[dict[str, Any]]) -> None:
        """
        Replace all log lines.

        Args:
            logs: The new log lines, oldest first.

        """
        self.beginResetModel()
        self._logs = list(logs[-self._max_lines :])
        self.endResetModel()

    def add_log(self, log: dict[str, Any]) -> None:
        """
        Append one log line, keeping the line limit.

        Args:
            log: The new log line (``timestamp``, ``level``, ``event`` and any
                extra keys, which are appended to the message).

        """
        self.add_logs([log])

    def add_logs(self, logs: list[dict[str, Any]]) -> None:
        """
        Append log lines without resetting the model, keeping the line limit.

        Oldest rows beyond the limit are removed first (``beginRemoveRows``),
        then the new rows are inserted once (``beginInsertRows``), so views keep
        their selection.

        Args:
            logs: The new log lines, oldest first.

        """
        if not logs:
            return
        logs = logs[-self._max_lines :]
        overflow = min(len(self._logs) + len(logs) - self._max_lines, len(self._logs))
        if overflow > 0:
            self.beginRemoveRows(QModelIndex(), 0, overflow - 1)
            del self._logs[:overflow]
            self.endRemoveRows()
        first = len(self._logs)
        self.beginInsertRows(QModelIndex(), first, first + len(logs) - 1)
        self._logs.extend(logs)
        self.endInsertRows()

    def set_display_local_time(self, local: bool) -> None:
        """
        Toggle timestamp display between UTC and local time.

        Args:
            local: Whether to show local time.

        """
        self._display_local_time = local
        if self._logs:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._logs) - 1, len(self.COLUMNS) - 1),
            )

    def get_log_at(self, source_row: int) -> dict[str, Any]:
        """
        Get the log line at a source row.

        Args:
            source_row: The row in this (source) model.

        Returns:
            The log, or an empty dict when out of range.

        """
        if 0 <= source_row < len(self._logs):
            return self._logs[source_row]
        return {}


class LogFilterProxy(QSortFilterProxyModel):
    """
    Filter log rows by minimum level and message text; order by timestamp.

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
        #: Lower-cased message filter text.
        self._text = ""
        #: Minimum level rank (0 shows everything).
        self._min_rank = 0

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
            text: Case-insensitive substring of the formatted message.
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

        Args:
            source_row: Row in the source model.
            source_parent: Parent index in the source model.

        Returns:
            Whether the row is shown.

        """
        source = self.sourceModel()
        if not isinstance(source, LogTableModel):
            return True
        log = source.get_log_at(source_row)
        if self._rank(str(log.get("level", ""))) < self._min_rank:
            return False
        return not self._text or self._text in source.format_message(log).lower()

    def lessThan(  # noqa: N802
        self,
        left: QModelIndex | QPersistentModelIndex,
        right: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Order timestamps by integer microseconds, ties by source row.

        Args:
            left: Left source index.
            right: Right source index.

        Returns:
            Whether ``left`` sorts before ``right``.

        """
        if left.column() != LogTableModel.COLUMN_INDEXES["Timestamp"]:
            return super().lessThan(left, right)
        a = left.data(LogTableModel.SORT_ROLE)
        b = right.data(LogTableModel.SORT_ROLE)
        if a != b:
            return bool(a < b)
        return left.row() < right.row()
