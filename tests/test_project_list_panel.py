"""Tests for ``ProjectListPanel`` (filter box, empty state, table over a proxy)."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

from oeapp.db import get_runtime_session

from datetime import datetime
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from oeapp.models.project import Project
from oeapp.ui.dialogs.project_list_panel import ProjectListPanel
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QMessageBox,
    QVBoxLayout,
)

from tests.conftest import create_test_project

if TYPE_CHECKING:
    from collections.abc import Callable

EMPTY_TEXT = "Nothing here yet."
NO_MATCH = "No projects match the filter."


def _at(month: int, day: int, hour: int = 0) -> datetime:
    """Return a naive UTC moment in 2026, as the database stores it."""
    # The database columns are naive UTC, so a naive datetime is what we want.
    return datetime(2026, month, day, hour)  # noqa: DTZ001


#: Three projects: (name, updated_at, created_at). Alpha newest, Gamma oldest.
ABG = [
    ("Alpha", _at(3, 3, 9), _at(1, 2, 9)),
    ("Beta", _at(3, 2, 9), _at(1, 3, 9)),
    ("Gamma", _at(3, 1, 9), _at(1, 1, 9)),
]


def _make(
    db_session: Any, specs: list[tuple[str, datetime, datetime]]
) -> dict[str, int]:
    """Create projects with explicit dates; return ``{name: id}``."""
    ids: dict[str, int] = {}
    for name, updated_at, created_at in specs:
        project = create_test_project(db_session, name=name)
        project.updated_at = updated_at
        project.created_at = created_at
        project.save()
        get_runtime_session().commit()  # setup: models flush, the test commits
        ids[name] = project.id
    return ids


@pytest.fixture
def show(
    qtbot: Any, db_session: Any
) -> Callable[..., tuple[QDialog, ProjectListPanel]]:
    """Return a builder for a shown dialog holding a reloaded panel."""
    assert db_session is not None

    def build(
        *, select_first_match: bool = False, empty_text: str = EMPTY_TEXT
    ) -> tuple[QDialog, ProjectListPanel]:
        dialog = QDialog()
        panel = ProjectListPanel(
            empty_text, select_first_match=select_first_match, parent=dialog
        )
        QVBoxLayout(dialog).addWidget(panel)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        panel.reload()
        return dialog, panel

    return build


def _names(panel: ProjectListPanel) -> list[str]:
    proxy = panel.proxy
    return [proxy.index(r, 0).data() for r in range(proxy.rowCount())]


def _select(panel: ProjectListPanel, name: str) -> None:
    for row in range(panel.proxy.rowCount()):
        if panel.proxy.index(row, 0).data() == name:
            panel.table.selectRow(row)
            return
    pytest.fail(f"{name!r} not visible")


def test_default_order_is_newest_first(db_session, show) -> None:
    _make(db_session, [ABG[1], ABG[2], ABG[0]])
    _, panel = show()
    assert _names(panel) == ["Alpha", "Beta", "Gamma"]


def test_header_sort_by_name_and_created(db_session, show) -> None:
    _make(
        db_session,
        [
            ("Gamma", _at(3, 3), _at(1, 2)),
            ("alpha", _at(3, 2), _at(1, 3)),
            ("Beta", _at(3, 1), _at(1, 1)),
        ],
    )
    _, panel = show()
    panel.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert _names(panel) == ["alpha", "Beta", "Gamma"]
    panel.table.sortByColumn(2, Qt.SortOrder.AscendingOrder)
    assert _names(panel) == ["Beta", "Gamma", "alpha"]


def test_filter_matches_name_case_insensitively(db_session, show) -> None:
    _make(
        db_session,
        [
            ("Alpha Project", _at(3, 3), _at(1, 1)),
            ("Beta Project", _at(3, 2), _at(1, 1)),
        ],
    )
    _, panel = show()
    panel.filter_edit.setText("alp")
    assert _names(panel) == ["Alpha Project"]
    panel.filter_edit.setText("ALP")
    assert _names(panel) == ["Alpha Project"]


def test_filter_folds_old_english(db_session, show) -> None:
    _make(
        db_session,
        [
            ("Ġiefu", _at(3, 3), _at(1, 1)),
            ("Gōd", _at(3, 2), _at(1, 1)),
        ],
    )
    _, panel = show()
    panel.filter_edit.setText("giefu")
    assert _names(panel) == ["Ġiefu"]
    panel.filter_edit.setText("god")
    assert _names(panel) == ["Gōd"]


def test_filter_ignores_date_text(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show()
    panel.filter_edit.setText("2026")
    assert panel.visible_count() == 0
    panel.filter_edit.setText(ABG[0][1].strftime("%b"))
    assert panel.visible_count() == 0


@pytest.mark.parametrize("text", ["(", "*", "["])
def test_filter_text_is_literal(db_session, show, text) -> None:
    _make(db_session, ABG)
    _, panel = show()
    panel.filter_edit.setText(text)
    assert panel.visible_count() == 0


def test_whitespace_filter_shows_all_and_selects_nothing(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=True)
    panel.filter_edit.setText("   ")
    assert panel.visible_count() == 3
    assert panel.selected_project_id() is None


def test_selected_id_follows_sort_and_filter(db_session, show) -> None:
    ids = _make(
        db_session,
        [
            ("Abby", _at(3, 4), _at(1, 1)),
            ("Beta", _at(3, 3), _at(1, 1)),
            ("Alpha", _at(3, 2), _at(1, 1)),
            ("Bob", _at(3, 1), _at(1, 1)),
        ],
    )
    _, panel = show()
    panel.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    panel.filter_edit.setText("b")
    panel.table.selectRow(0)
    shown = panel.proxy.index(0, 0).data()
    assert shown == "Bob"
    assert panel.selected_project_id() == ids[shown]


def test_filter_hiding_selection_clears_it(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=False)
    _select(panel, "Alpha")
    panel.filter_edit.setText("bet")
    assert _names(panel) == ["Beta"]
    assert panel.selected_project_id() is None
    assert panel.table.currentIndex().isValid() is False
    panel.filter_edit.clear()
    assert panel.selected_project_id() is None


def test_filter_keeping_selection_keeps_it(db_session, show) -> None:
    ids = _make(db_session, ABG)
    _, panel = show()
    _select(panel, "Alpha")
    panel.filter_edit.setText("al")
    assert panel.selected_project_id() == ids["Alpha"]


def test_select_first_match_true_selects_top_row(db_session, show) -> None:
    ids = _make(db_session, ABG)
    _, panel = show(select_first_match=True)
    assert panel.selected_project_id() is None
    panel.filter_edit.setText("beta")
    assert panel.selected_project_id() == ids["Beta"]
    panel.filter_edit.clear()
    assert panel.selected_project_id() == ids["Beta"]


def test_hidden_selection_is_replaced_by_top_match_not_qt_neighbour(
    db_session, show
) -> None:
    """Qt would move Bob's selection to Beta (row 1); the policy picks row 0."""
    ids = _make(
        db_session,
        [
            ("Alpha", _at(3, 4), _at(1, 1)),
            ("Bob", _at(3, 3), _at(1, 1)),
            ("Beta", _at(3, 2), _at(1, 1)),
            ("Abe", _at(3, 1), _at(1, 1)),
        ],
    )
    _, panel = show(select_first_match=True)
    _select(panel, "Bob")
    panel.filter_edit.setText("a")
    assert _names(panel) == ["Alpha", "Beta", "Abe"]
    assert panel.selected_project_id() == ids["Alpha"]


def test_select_first_match_false_never_selects(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=False)
    panel.filter_edit.setText("beta")
    assert panel.selected_project_id() is None
    panel.filter_edit.clear()
    assert panel.selected_project_id() is None


def test_tab_focus_and_ctrl_click_do_not_count_as_selected(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show()
    sel = panel.table.selectionModel()
    sel.clearSelection()
    sel.setCurrentIndex(
        panel.proxy.index(0, 0), QItemSelectionModel.SelectionFlag.NoUpdate
    )
    assert sel.currentIndex().isValid() is True
    assert panel.selected_project_id() is None

    _select(panel, "Beta")
    assert panel.selected_project_id() is not None
    spy = QSignalSpy(panel.selection_changed)
    sel.select(
        sel.currentIndex(),
        QItemSelectionModel.SelectionFlag.Deselect
        | QItemSelectionModel.SelectionFlag.Rows,
    )
    assert sel.currentIndex().isValid() is True
    assert panel.selected_project_id() is None
    assert spy.count() >= 1


def _set_current_only(panel: ProjectListPanel, name: str) -> None:
    """Make the row showing ``name`` current without selecting it (Tab-in)."""
    sel = panel.table.selectionModel()
    sel.clearSelection()
    row = _names(panel).index(name)
    sel.setCurrentIndex(
        panel.proxy.index(row, 0), QItemSelectionModel.SelectionFlag.NoUpdate
    )
    assert panel.selected_project_id() is None


def test_filter_hiding_current_row_selects_nothing(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=False)
    _set_current_only(panel, "Alpha")
    panel.filter_edit.setText("am")
    assert _names(panel) == ["Gamma"]
    assert panel.selected_project_id() is None


def test_ctrl_click_deselect_then_filter_selects_nothing(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=False)
    _select(panel, "Alpha")
    sel = panel.table.selectionModel()
    sel.select(
        sel.currentIndex(),
        QItemSelectionModel.SelectionFlag.Deselect
        | QItemSelectionModel.SelectionFlag.Rows,
    )
    assert panel.selected_project_id() is None
    panel.filter_edit.setText("et")
    assert _names(panel) == ["Beta"]
    assert panel.selected_project_id() is None


def test_select_first_match_after_hidden_current_picks_row_zero(
    db_session, show
) -> None:
    ids = _make(
        db_session,
        [
            ("Alpha", _at(3, 4), _at(1, 1)),
            ("Bob", _at(3, 3), _at(1, 1)),
            ("Beta", _at(3, 2), _at(1, 1)),
            ("Abe", _at(3, 1), _at(1, 1)),
        ],
    )
    _, panel = show(select_first_match=True)
    _set_current_only(panel, "Bob")
    panel.filter_edit.setText("a")
    assert _names(panel) == ["Alpha", "Beta", "Abe"]
    assert panel.selected_project_id() == ids["Alpha"]


def test_empty_states(db_session, show) -> None:
    _, panel = show()
    assert panel.visible_count() == 0
    assert panel.empty_label.text() == EMPTY_TEXT
    assert panel.empty_label.isHidden() is False
    assert panel.table.isHidden() is True

    project = create_test_project(db_session, name="Alpha")
    panel.reload()
    assert panel.visible_count() == 1
    assert panel.empty_label.isHidden() is True
    assert panel.table.isHidden() is False

    panel.filter_edit.setText("zzz")
    assert panel.visible_count() == 0
    assert panel.empty_label.text() == NO_MATCH
    assert panel.empty_label.isHidden() is False
    assert panel.table.isHidden() is True
    assert panel.filter_edit.isHidden() is False

    panel.filter_edit.clear()
    assert panel.visible_count() == 1
    assert panel.table.isHidden() is False
    assert panel.empty_label.isHidden() is True

    project.delete()
    get_runtime_session().commit()  # setup: models flush, the test commits
    panel.reload()
    assert panel.visible_count() == 0
    assert panel.empty_label.text() == EMPTY_TEXT
    assert panel.table.isHidden() is True


def test_no_modal_when_empty(db_session, show, monkeypatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        pytest.fail(f"modal shown: {args} {kwargs}")

    monkeypatch.setattr(QMessageBox, "exec", fail)
    monkeypatch.setattr(QMessageBox, "information", fail)
    assert Project.list(session=db_session) == []
    _, panel = show()
    panel.reload()
    assert panel.empty_label.text() == EMPTY_TEXT


def test_escape_clears_filter_first_then_closes(db_session, show) -> None:
    _make(db_session, ABG)
    dialog, panel = show()
    panel.filter_edit.setText("abc")
    QTest.keyClick(panel.filter_edit, Qt.Key.Key_Escape)
    assert panel.filter_edit.text() == ""
    assert dialog.isVisible() is True
    QTest.keyClick(panel.filter_edit, Qt.Key.Key_Escape)
    assert dialog.isVisible() is False


def test_escape_from_table_clears_filter(db_session, show) -> None:
    _make(db_session, ABG)
    dialog, panel = show()
    panel.filter_edit.setText("a")
    assert panel.visible_count() > 0
    QTest.keyClick(panel.table, Qt.Key.Key_Escape)
    assert panel.filter_edit.text() == ""
    assert dialog.isVisible() is True


def test_filter_box_is_first_in_tab_order_and_named(db_session, show) -> None:
    _make(db_session, ABG)
    dialog, panel = show()
    assert panel.filter_edit.accessibleName() == "Filter projects"
    panel.filter_edit.setFocus()
    QTest.keyClick(panel.filter_edit, Qt.Key.Key_Tab)
    assert dialog.focusWidget() is panel.table


def test_panel_configuration(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show()
    assert panel.filter_edit.placeholderText() == "Search projects..."
    assert panel.filter_edit.isClearButtonEnabled() is True
    table = panel.table
    assert table.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    assert table.selectionMode() == QAbstractItemView.SelectionMode.SingleSelection
    assert table.verticalHeader().isVisible() is False
    assert table.isSortingEnabled() is True
    layout = panel.layout()
    assert layout.indexOf(panel.empty_label) < layout.indexOf(table)
    assert ProjectListPanel.NO_MATCH_TEXT == NO_MATCH


#: ``QApplication.setActiveWindow`` emits a deprecation warning; see ``_focus_table``.
_ACTIVE_WINDOW_WARNING = pytest.mark.filterwarnings(
    "ignore:Function. 'QApplication.setActiveWindow"
)


def _focus_table(dialog: QDialog, panel: ProjectListPanel) -> None:
    """Make ``dialog`` the active window and focus the table."""
    # Tried ``dialog.activateWindow()`` + ``qtbot.waitActive(dialog)`` instead:
    # offscreen, waitActive returns but ``hasFocus()`` stays False, so the focus
    # assertions cannot hold. ``setActiveWindow`` (deprecated, but
    # still functional) is the only call found that works here.
    QApplication.setActiveWindow(dialog)
    panel.table.setFocus()
    assert panel.table.hasFocus() is True


@_ACTIVE_WINDOW_WARNING
def test_focus_moves_to_filter_when_table_hides(db_session, show) -> None:
    _make(db_session, ABG)
    dialog, panel = show()
    _focus_table(dialog, panel)
    panel.filter_edit.setText("zzz")
    assert panel.table.isHidden() is True
    assert panel.filter_edit.hasFocus() is True


@_ACTIVE_WINDOW_WARNING
def test_focus_stays_on_table_when_filter_leaves_it_visible(db_session, show) -> None:
    _make(db_session, ABG)
    dialog, panel = show()
    _focus_table(dialog, panel)
    panel.filter_edit.setText("al")
    assert panel.table.isHidden() is False
    assert panel.table.hasFocus() is True


def test_reload_leaves_no_selection(db_session, show) -> None:
    _make(db_session, ABG)
    _, panel = show(select_first_match=True)
    _select(panel, "Beta")
    spy = QSignalSpy(panel.selection_changed)
    panel.reload()
    # The model reset alone clears the selection (``reload`` has no explicit
    # ``clearSelection``); this pins that behaviour.
    assert panel.table.selectionModel().selectedRows() == []
    assert panel.selected_project_id() is None
    assert spy.count() >= 1


def test_reload_failure_propagates_and_keeps_rows_and_selection(
    db_session, show
) -> None:
    ids = _make(db_session, ABG)
    _, panel = show()
    _select(panel, "Beta")

    with (
        patch.object(Project, "list", side_effect=RuntimeError("db gone")),
        pytest.raises(RuntimeError, match="db gone"),
    ):
        panel.reload()

    assert _names(panel) == ["Alpha", "Beta", "Gamma"]
    assert panel.selected_project_id() == ids["Beta"]
