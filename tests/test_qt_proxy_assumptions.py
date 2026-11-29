"""Pin the QSortFilterProxyModel behaviours that ADR 0019 relies on."""
# ruff: noqa: S101, ARG005

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QItemSelectionModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtWidgets import QTableView

if TYPE_CHECKING:
    from collections.abc import Callable

USER = Qt.ItemDataRole.UserRole


class _Model(QAbstractTableModel):
    """Throwaway model: rows are lists of strings, a callable supplies roles."""

    def __init__(
        self,
        rows: list[list[str]],
        role_fn: Callable[[int, int, int], Any] | None = None,
    ) -> None:
        super().__init__()
        self.rows = rows
        self.role_fn = role_fn

    def rowCount(self, parent: QModelIndex | None = None) -> int:  # noqa: N802
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:  # noqa: N802
        return 0 if parent is not None and parent.isValid() else len(self.rows[0])

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.rows[index.row()][index.column()]
        if self.role_fn is not None:
            return self.role_fn(index.row(), index.column(), role)
        return None


def _column(proxy: QSortFilterProxyModel, col: int = 0) -> list[str]:
    return [proxy.index(r, col).data() for r in range(proxy.rowCount())]


def _proxy(model: _Model) -> QSortFilterProxyModel:
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(model)
    return proxy


def test_scalar_sort_roles_order_rows() -> None:
    rows = [["c"], ["a"], ["b"]]
    for fn in (
        lambda r, c, role: ord(rows[r][c]),
        lambda r, c, role: f"{ord(rows[r][c]):07d}",
    ):
        proxy = _proxy(_Model(rows, fn))
        proxy.setSortRole(USER)
        proxy.sort(0, Qt.SortOrder.AscendingOrder)
        assert _column(proxy) == ["a", "b", "c"]


def test_tuple_sort_role_is_not_reliable() -> None:
    rows = [["c"], ["a"], ["b"]]
    proxy = _proxy(_Model(rows, lambda r, c, role: (ord(rows[r][c]),)))
    proxy.setSortRole(USER)
    proxy.sort(0, Qt.SortOrder.AscendingOrder)
    # If Qt ever orders tuples, this fails: simplify the design then.
    assert _column(proxy) != ["a", "b", "c"]


def test_tie_order_depends_on_sort_history() -> None:
    """
    Tied rows are not ordered reliably: the result depends on prior sorts.

    This is why LogFilterProxy.lessThan breaks ties on the source row.
    """
    rows = [["a", "x"], ["a", "y"]]
    fresh = _proxy(_Model(rows))
    fresh.sort(0, Qt.SortOrder.DescendingOrder)
    assert _column(fresh, 1) == ["y", "x"]  # probed: direct descending

    history = _proxy(_Model(rows))
    history.sort(0, Qt.SortOrder.AscendingOrder)
    assert _column(history, 1) == ["x", "y"]
    history.sort(0, Qt.SortOrder.DescendingOrder)
    assert _column(history, 1) == ["x", "y"]  # probed: ties keep ascending order


def test_filter_role_is_tested_per_column() -> None:
    rows = [["a", "b"], ["a", "c"], ["x", "y"]]
    model = _Model(rows, lambda r, c, role: rows[r][c].lower())
    proxy = _proxy(model)
    proxy.setFilterKeyColumn(-1)
    proxy.setFilterRole(USER + 1)
    proxy.setFilterFixedString("b")
    assert _column(proxy) == ["a"]  # only row 0, via column 1
    proxy.setFilterFixedString("ab")  # spans two columns: no match
    assert proxy.rowCount() == 0


def test_sort_indicator_survives_reset(qtbot: Any) -> None:
    model = _Model([["a"], ["c"], ["b"]])
    proxy = _proxy(model)
    view = QTableView()
    qtbot.addWidget(view)
    view.setModel(proxy)
    view.setSortingEnabled(True)
    view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    model.beginResetModel()
    model.rows = [["d"], ["a"], ["e"]]
    model.endResetModel()
    assert view.horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
    assert _column(proxy) == ["e", "d", "a"]


def test_insert_and_remove_rows_keep_selection(qtbot: Any) -> None:
    model = _Model([["a"], ["b"], ["c"]])
    proxy = _proxy(model)
    view = QTableView()
    qtbot.addWidget(view)
    view.setModel(proxy)
    view.selectionModel().select(
        proxy.index(1, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect
    )
    assert proxy.mapToSource(proxy.index(1, 0)).row() == 1  # "b"
    model.beginInsertRows(QModelIndex(), 3, 3)
    model.rows.append(["d"])
    model.endInsertRows()
    model.beginRemoveRows(QModelIndex(), 0, 0)
    del model.rows[0]
    model.endRemoveRows()
    selected = view.selectionModel().selectedRows()
    assert len(selected) == 1
    assert selected[0].data() == "b"
    assert selected[0].row() == 0  # shifted up by the removal
