"""Table model for the project list dialogs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
)

from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from collections.abc import Sequence

    from oeapp.models.project import Project

#: Display format for the date columns (UTC wall time, unlabeled).
DATE_FORMAT: Final[str] = "%b %d, %Y %I:%M %p"

#: Unix epoch as an aware datetime, the origin for sort values.
_EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=UTC)

#: One microsecond, the unit of the date sort values.
_MICROSECOND: Final[timedelta] = timedelta(microseconds=1)


def _as_utc(moment: datetime) -> datetime:
    """
    Return ``moment`` as an aware UTC datetime.

    Args:
        moment: A naive datetime (read as UTC) or an aware one.

    Returns:
        The same instant in UTC.

    """
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


@dataclass(frozen=True)
class ProjectRow:
    """Immutable snapshot of one project for display."""

    #: Database id of the project.
    id: int
    #: Project name.
    name: str
    #: When the project was last modified (naive means UTC, or aware).
    updated_at: datetime
    #: When the project was created (naive means UTC, or aware).
    created_at: datetime

    def short_dates(self, today: datetime | None = None) -> str:
        """
        Return the compact "modified · created" text of a list row.

        Args:
            today: The date to compare years against; defaults to now (UTC).

        Returns:
            For example ``"Dec 05 · created Oct 10"``; each date carries its
            year when that is not the current year.

        """
        year = (today or datetime.now(UTC)).year

        def short(moment: datetime) -> str:
            utc = _as_utc(moment)
            return utc.strftime("%b %d" if utc.year == year else "%b %d, %Y")

        return f"{short(self.updated_at)} · created {short(self.created_at)}"

    def values(self) -> tuple[str, str, str]:
        """
        Return the three column texts in display order.

        Returns:
            Name, last-modified text and created text.

        """
        fmt = DATE_FORMAT
        return (
            self.name,
            _as_utc(self.updated_at).strftime(fmt),
            _as_utc(self.created_at).strftime(fmt),
        )


class ProjectTableModel(QAbstractTableModel):
    """
    Read-only table of projects backed by row snapshots.

    Rows are detached from the ORM so the view never touches the session.

    Args:
        parent: Optional Qt parent.

    """

    #: Column headers.
    COLUMNS: Final[list[str]] = ["Project Name", "Last Modified", "Created"]
    #: Display format for the date columns; alias of the module constant.
    DATE_FORMAT: Final[str] = DATE_FORMAT
    #: Role returning the project's database id.
    ENTRY_ID_ROLE: Final = Qt.ItemDataRole.UserRole
    #: Role returning Old English-folded text of the requested column.
    FILTER_ROLE: Final = Qt.ItemDataRole.UserRole + 1
    #: Role returning a scalar the stock proxy can order.
    SORT_ROLE: Final = Qt.ItemDataRole.UserRole + 2
    #: Role returning the compact "modified · created" text of a row.
    DATES_ROLE: Final = Qt.ItemDataRole.UserRole + 3

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Create an empty model.

        Args:
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        #: Current row snapshots.
        self._rows: list[ProjectRow] = []

    def reload(self, projects: Sequence[Project]) -> None:
        """
        Replace all rows from ORM projects.

        Args:
            projects: Projects in any order; the view sorts.

        """
        self.reload_rows(
            [
                ProjectRow(
                    id=project.id,
                    name=project.name,
                    updated_at=project.updated_at,
                    created_at=project.created_at,
                )
                for project in projects
            ]
        )

    def reload_rows(self, rows: Sequence[ProjectRow]) -> None:
        """
        Replace all rows and reset the model once.

        Args:
            rows: New row snapshots.

        """
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def row_id(self, source_row: int) -> int | None:
        """
        Return the project id for a source row.

        Args:
            source_row: Row in this (source) model.

        Returns:
            The database id, or ``None`` when the row is out of range.

        """
        if 0 <= source_row < len(self._rows):
            return self._rows[source_row].id
        return None

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Return the number of rows.

        Args:
            parent: Parent index; a valid parent has no children.

        Returns:
            Row count.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Return the number of columns.

        Args:
            parent: Parent index; a valid parent has no children.

        Returns:
            Column count.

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
        Return column header text.

        Args:
            section: Column number.
            orientation: Header orientation.
            role: Item data role.

        Returns:
            The header string for horizontal display headers, else ``None``.

        """
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
            and 0 <= section < len(self.COLUMNS)
        ):
            return self.COLUMNS[section]
        return None

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return display, id, filter or sort data for a cell.

        Args:
            index: Cell index.
            role: Item data role.

        Returns:
            The value for ``role``, or ``None``.

        """
        if (
            not index.isValid()
            or not 0 <= index.row() < len(self._rows)
            or not 0 <= index.column() < self.columnCount()
        ):
            return None
        row = self._rows[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return row.values()[column]
        if role == self.ENTRY_ID_ROLE:
            return row.id
        if role == self.FILTER_ROLE:
            return (normalize_old_english(row.name) or "") if column == 0 else None
        if role == self.SORT_ROLE:
            return self._sort_value(row, column)
        return row.short_dates() if role == self.DATES_ROLE else None

    @staticmethod
    def _sort_value(row: ProjectRow, column: int) -> str | int:
        """
        Return the scalar a stock proxy can order for one cell.

        Args:
            row: Row snapshot.
            column: Column number.

        Returns:
            The name for column 0, else integer microseconds since the epoch
            in UTC (a naive datetime is read as UTC).

        """
        if column == 0:
            return row.name
        moment = row.updated_at if column == 1 else row.created_at
        return (_as_utc(moment) - _EPOCH) // _MICROSECOND
