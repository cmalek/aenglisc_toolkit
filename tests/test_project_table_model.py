"""Tests for ProjectTableModel."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from oeapp.models.project import Project
from oeapp.models.qt.project_table_model import ProjectRow, ProjectTableModel
from PySide6.QtCore import QModelIndex, Qt

from tests.conftest import create_test_project

ROLE_ID = ProjectTableModel.ENTRY_ID_ROLE
ROLE_FILTER = ProjectTableModel.FILTER_ROLE
ROLE_SORT = ProjectTableModel.SORT_ROLE


#: 20:04 at +05:00 is 15:04 UTC, the same instant as the naive ``first`` below.
_PLUS_FIVE_AT_1504_UTC = datetime(
    2026, 1, 2, 20, 4, tzinfo=timezone(timedelta(hours=5))
)


def _row(**kw: object) -> ProjectRow:
    values: dict[str, object] = {
        "id": 1,
        "name": "Beowulf",
        "updated_at": datetime(2026, 1, 2, 15, 4),  # noqa: DTZ001
        "created_at": datetime(2025, 12, 31, 9, 5),  # noqa: DTZ001
    }
    values.update(kw)
    return ProjectRow(**values)  # type: ignore[arg-type]


def _model(*rows: ProjectRow) -> ProjectTableModel:
    model = ProjectTableModel()
    model.reload_rows(list(rows))
    return model


def test_headers_and_counts() -> None:
    model = ProjectTableModel()
    headers = [
        model.headerData(c, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
        for c in range(3)
    ]
    assert headers == ["Project Name", "Last Modified", "Created"]
    assert headers == ProjectTableModel.COLUMNS
    assert model.rowCount() == 0
    assert model.columnCount() == 3
    model.reload_rows([_row()])
    assert model.rowCount() == 1
    assert model.rowCount(model.index(0, 0)) == 0
    assert model.columnCount(model.index(0, 0)) == 0
    assert model.rowCount(QModelIndex()) == 1


def test_display_roles() -> None:
    model = _model(_row())
    assert model.index(0, 0).data(Qt.ItemDataRole.DisplayRole) == "Beowulf"
    assert (
        model.index(0, 1).data(Qt.ItemDataRole.DisplayRole) == "Jan 02, 2026 03:04 PM"
    )
    assert (
        model.index(0, 2).data(Qt.ItemDataRole.DisplayRole) == "Dec 31, 2025 09:05 AM"
    )


def test_display_converts_aware_datetimes_to_utc() -> None:
    model = _model(
        _row(
            updated_at=_PLUS_FIVE_AT_1504_UTC,
            # 02:30 on Jan 3 at +05:00 is 21:30 on Jan 2 UTC (date changes too).
            created_at=datetime(2026, 1, 3, 2, 30, tzinfo=timezone(timedelta(hours=5))),
        )
    )
    assert (
        model.index(0, 1).data(Qt.ItemDataRole.DisplayRole) == "Jan 02, 2026 03:04 PM"
    )
    assert (
        model.index(0, 2).data(Qt.ItemDataRole.DisplayRole) == "Jan 02, 2026 09:30 PM"
    )


def test_entry_id_role_on_every_column() -> None:
    model = _model(_row(id=7))
    assert [model.index(0, c).data(ROLE_ID) for c in range(3)] == [7, 7, 7]


def test_data_out_of_range_column_and_unknown_role_are_none() -> None:
    model = _model(_row())
    for role in (Qt.ItemDataRole.DisplayRole, ROLE_ID, ROLE_FILTER, ROLE_SORT):
        assert model.data(model.createIndex(0, 99), role) is None
    assert model.index(0, 0).data(Qt.ItemDataRole.ToolTipRole) is None


def test_filter_role_folds_old_english() -> None:
    model = _model(
        _row(id=1, name="Ġiefu"),
        _row(id=2, name="Gōd"),
        _row(id=3, name="Old-English"),
    )
    assert model.index(0, 0).data(ROLE_FILTER) == "giefu"
    assert model.index(1, 0).data(ROLE_FILTER) == "god"
    assert model.index(2, 0).data(ROLE_FILTER) == "oldenglish"


def test_sort_role_name_and_dates() -> None:
    first = datetime(2026, 1, 2, 15, 4, 0, 0)  # noqa: DTZ001
    model = _model(
        _row(id=1, updated_at=first, created_at=first),
        _row(
            id=2,
            updated_at=first + timedelta(microseconds=1),
            created_at=first + timedelta(microseconds=1),
        ),
        _row(
            id=3,
            updated_at=_PLUS_FIVE_AT_1504_UTC,
            created_at=_PLUS_FIVE_AT_1504_UTC,
        ),
    )
    assert model.index(0, 0).data(ROLE_SORT) == "Beowulf"
    for col in (1, 2):
        naive = model.index(0, col).data(ROLE_SORT)
        later = model.index(1, col).data(ROLE_SORT)
        aware = model.index(2, col).data(ROLE_SORT)
        assert isinstance(naive, int)
        assert later - naive == 1
        assert aware == naive


def test_row_id_bounds() -> None:
    model = _model(_row(id=5), _row(id=9))
    assert model.row_id(0) == 5
    assert model.row_id(1) == 9
    assert model.row_id(-1) is None
    assert model.row_id(2) is None


def test_reload_builds_rows_from_orm(db_session) -> None:
    create_test_project(db_session, name="Alpha")
    create_test_project(db_session, name="Beta")
    projects = Project.list(session=db_session)
    model = ProjectTableModel()
    model.reload(projects)
    assert model.rowCount() == len(projects) == 2
    assert [model.index(r, 0).data() for r in range(2)] == [p.name for p in projects]
    assert [model.row_id(r) for r in range(2)] == [p.id for p in projects]

    seen: list[int] = []
    model.modelReset.connect(lambda: seen.append(1))
    model.reload_rows([])
    assert model.rowCount() == 0
    assert seen == [1]
