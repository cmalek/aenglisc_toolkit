"""Pin the Qt selection and Esc behaviours that ADR 0021 relies on."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from PySide6.QtCore import (
    QAbstractTableModel,
    QItemSelectionModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLineEdit,
    QTableView,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent

USER = Qt.ItemDataRole.UserRole
NAMES = ["Alpha", "Beta", "Gamma", "Delta", "Eps"]


class _Model(QAbstractTableModel):
    """Throwaway one-column model; UserRole returns the lower-cased text."""

    def __init__(self, rows: list[str]) -> None:
        super().__init__()
        self.rows = rows

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        return 0 if parent is not None and parent.isValid() else 1

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid():
            return None
        text = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return text
        if role == USER:
            return text.lower()
        return None


class _Rig:
    """A shown table view over a filtering proxy over a `_Model`."""

    def __init__(self) -> None:
        self.model = _Model(list(NAMES))
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterRole(USER)
        self.proxy.setFilterKeyColumn(0)
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def select_text(self, text: str) -> None:
        """Select (and make current) the row showing ``text``."""
        for row in range(self.proxy.rowCount()):
            if self.proxy.index(row, 0).data() == text:
                self.view.selectRow(row)
                return
        pytest.fail(f"{text!r} not visible")

    def selected_texts(self) -> list[str]:
        """Return the display text of every selected row."""
        return [i.data() for i in self.view.selectionModel().selectedRows()]


@pytest.fixture
def rig(qtbot: Any) -> _Rig:
    r = _Rig()
    qtbot.addWidget(r.view)
    r.view.show()
    qtbot.waitExposed(r.view)
    return r


def test_filter_moves_selection_to_neighbour(rig: _Rig) -> None:
    rig.select_text("Beta")
    assert rig.selected_texts() == ["Beta"]
    # Alpha and Gamma stay visible; Qt picks the row that took Beta's place.
    rig.proxy.setFilterRegularExpression("alpha|gamma")
    assert [rig.proxy.index(r, 0).data() for r in range(rig.proxy.rowCount())] == [
        "Alpha",
        "Gamma",
    ]
    selected = rig.view.selectionModel().selectedRows()
    assert len(selected) == 1
    assert rig.proxy.mapToSource(selected[0]).data() == "Gamma"


def test_filter_hiding_every_row_clears_current(rig: _Rig) -> None:
    rig.select_text("Beta")
    rig.proxy.setFilterFixedString("zzz")
    assert rig.proxy.rowCount() == 0
    assert rig.view.selectionModel().currentIndex().isValid() is False
    assert rig.view.selectionModel().selectedRows() == []


def test_tab_focus_gives_current_without_selection(rig: _Rig) -> None:
    sel = rig.view.selectionModel()
    sel.clearSelection()
    sel.setCurrentIndex(
        rig.proxy.index(0, 0), QItemSelectionModel.SelectionFlag.NoUpdate
    )
    assert sel.currentIndex().isValid() is True
    assert sel.selectedRows() == []


def test_ctrl_click_deselect_emits_selection_changed_only(rig: _Rig) -> None:
    rig.select_text("Beta")
    sel = rig.view.selectionModel()
    selection_spy = QSignalSpy(sel.selectionChanged)
    current_spy = QSignalSpy(sel.currentChanged)
    sel.select(
        sel.currentIndex(),
        QItemSelectionModel.SelectionFlag.Deselect
        | QItemSelectionModel.SelectionFlag.Rows,
    )
    assert selection_spy.count() == 1
    assert current_spy.count() == 0
    assert sel.currentIndex().isValid() is True
    assert sel.selectedRows() == []


def test_reset_leaves_current_invalid_without_current_changed(rig: _Rig) -> None:
    rig.select_text("Beta")
    sel = rig.view.selectionModel()
    current_spy = QSignalSpy(sel.currentChanged)
    rig.model.beginResetModel()
    rig.model.endResetModel()
    assert sel.currentIndex().isValid() is False
    assert sel.selectedRows() == []
    assert current_spy.count() == 0


class _EscRecorder(QWidget):
    """Parent widget that records Esc presses reaching its key handler."""

    def __init__(self) -> None:
        super().__init__()
        self.escapes = 0
        self.line_edit = QLineEdit()
        self.rig = _Rig()
        layout = QVBoxLayout(self)
        layout.addWidget(self.line_edit)
        layout.addWidget(self.rig.view)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.escapes += 1
        super().keyPressEvent(event)


def test_escape_reaches_parent_key_handler_from_table_and_box(qtbot: Any) -> None:
    parent = _EscRecorder()
    qtbot.addWidget(parent)
    parent.show()
    QTest.keyClick(parent.rig.view, Qt.Key.Key_Escape)
    assert parent.escapes == 1
    QTest.keyClick(parent.line_edit, Qt.Key.Key_Escape)
    assert parent.escapes == 2


class _FocusPair(QWidget):
    """A line edit above a table view, for real Tab focus-in."""

    def __init__(self) -> None:
        super().__init__()
        self.line_edit = QLineEdit()
        self.rig = _Rig()
        layout = QVBoxLayout(self)
        layout.addWidget(self.line_edit)
        layout.addWidget(self.rig.view)


# Offscreen, hasFocus() is false unless the window is made active this way;
# activateWindow() does not do it. The call is deprecated but functional.
@pytest.mark.filterwarnings("ignore:Function. 'QApplication.setActiveWindow")
def test_real_tab_into_view_gives_current_without_selection(qtbot: Any) -> None:
    pair = _FocusPair()
    qtbot.addWidget(pair)
    pair.show()
    qtbot.waitExposed(pair)
    QApplication.setActiveWindow(pair)
    pair.line_edit.setFocus()
    sel = pair.rig.view.selectionModel()
    assert sel.currentIndex().isValid() is False

    QTest.keyClick(pair.line_edit, Qt.Key.Key_Tab)

    assert pair.rig.view.hasFocus() is True
    assert sel.currentIndex().isValid() is True
    assert sel.selectedRows() == []


def test_real_ctrl_click_deselects_without_changing_current(rig: _Rig) -> None:
    rig.select_text("Beta")
    sel = rig.view.selectionModel()
    current_before = sel.currentIndex()
    selection_spy = QSignalSpy(sel.selectionChanged)
    current_spy = QSignalSpy(sel.currentChanged)

    QTest.mouseClick(
        rig.view.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        rig.view.visualRect(current_before).center(),
    )

    assert sel.selectedRows() == []
    assert sel.currentIndex() == current_before
    assert selection_spy.count() == 1
    assert current_spy.count() == 0
