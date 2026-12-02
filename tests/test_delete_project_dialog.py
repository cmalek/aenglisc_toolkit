"""Tests for ``DeleteProjectDialog`` (shared list, destructive selection safety)."""
# ruff: noqa: ARG001, S101, PLR2004

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, call, patch

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.dialogs.delete_project import DeleteProjectDialog
from oeapp.ui.dialogs.new_project import NewProjectDialog
from oeapp.ui.dialogs.open_project import OpenProjectDialog
from oeapp.ui.dialogs.project_list_panel import ProjectListPanel
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton

from tests.conftest import create_test_project

if TYPE_CHECKING:
    from collections.abc import Callable

EMPTY_TEXT = "No projects to delete."


def _at(month: int, day: int) -> datetime:
    """Return a naive UTC moment in 2026, as the database stores it."""
    # The database columns are naive UTC, so a naive datetime is what we want.
    return datetime(2026, month, day, 9)  # noqa: DTZ001


def _make(db_session: Any, names: list[str]) -> dict[str, int]:
    """Create projects, first name newest by ``updated_at``; return ``{name: id}``."""
    ids: dict[str, int] = {}
    for offset, name in enumerate(names):
        project = create_test_project(db_session, name=name)
        project.updated_at = _at(3, 28 - offset)
        project.created_at = _at(1, 1 + offset)
        project.save()
        ids[name] = project.id
    db_session.commit()
    return ids


def _select(dialog: DeleteProjectDialog, name: str) -> int:
    """Select the visible row showing ``name``; return and verify its id."""
    proxy = dialog.panel.proxy
    for row in range(proxy.rowCount()):
        if proxy.index(row, 0).data() == name:
            dialog.panel.table.selectRow(row)
            selected = dialog.panel.selected_project_id()
            assert selected is not None
            assert Project.get(selected, session=get_runtime_session()).name == name
            return selected
    pytest.fail(f"{name!r} not visible")


def _remaining(db_session: Any) -> set[str]:
    """Return the names of the projects still in the database."""
    return {project.name for project in Project.list(session=db_session)}


@pytest.fixture
def build(qtbot: Any, mock_main_window: Any) -> Callable[[], DeleteProjectDialog]:
    """Return a builder for a built (not shown) Delete Project dialog."""

    def _build() -> DeleteProjectDialog:
        dialog = DeleteProjectDialog(mock_main_window)
        dialog.build()
        qtbot.addWidget(dialog.dialog)
        return dialog

    return _build


def test_builds_with_panel_and_title(db_session, build) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    assert dialog.dialog.windowTitle() == "Delete Project"
    assert isinstance(dialog.panel, ProjectListPanel)

    dialog.panel.filter_edit.setText("alpha")

    # Destructive dialog: typing a filter never selects a project.
    assert dialog.panel.visible_count() == 1
    assert dialog.panel.selected_project_id() is None


def test_buttons_disabled_until_selection(db_session, build) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    assert not dialog.export_delete_button.isEnabled()
    assert not dialog.delete_button.isEnabled()

    dialog.panel.table.selectRow(0)
    assert dialog.export_delete_button.isEnabled()
    assert dialog.delete_button.isEnabled()

    dialog.panel.filter_edit.setText("zzz")
    assert not dialog.export_delete_button.isEnabled()
    assert not dialog.delete_button.isEnabled()


def test_get_selected_project_returns_visible_selection(db_session, build) -> None:
    ids = _make(db_session, ["Cedric Homily", "Aelfric Homily", "Wulfstan Sermon"])
    dialog = build()
    dialog.panel.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    dialog.panel.filter_edit.setText("homily")
    assert dialog.panel.visible_count() == 2
    dialog.panel.table.selectRow(1)
    shown = dialog.panel.proxy.index(1, 0).data()
    assert shown == "Aelfric Homily"

    project = dialog._get_selected_project()

    assert project is not None
    assert project.id == ids[shown]


def test_hidden_selection_is_not_deletable(db_session, build, mock_main_window) -> None:
    ids = _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    _select(dialog, "Alpha")
    assert dialog.delete_button.isEnabled()
    dialog.panel.filter_edit.setText("beta")
    # Qt must not have moved the selection onto the neighbouring row.
    assert dialog.panel.selected_project_id() is None
    assert dialog._get_selected_project() is None
    assert not dialog.delete_button.isEnabled()

    with patch.object(QMessageBox, "exec") as confirm:
        dialog._delete_project()

    confirm.assert_not_called()
    mock_main_window.messages.show_warning.assert_called_once_with(
        "Please select a project to delete.", "Warning"
    )
    assert {project.id for project in Project.list(session=db_session)} == set(
        ids.values()
    )


def test_delete_guards_warn_when_nothing_is_selected(
    db_session, build, mock_main_window
) -> None:
    """The dialog's own guard, not Qt's ignoring of disabled buttons."""
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    assert dialog.panel.selected_project_id() is None

    with patch.object(QMessageBox, "exec") as confirm:
        dialog._delete_project()
        dialog._export_and_delete()

    confirm.assert_not_called()
    mock_main_window.action_service.export_project_json.assert_not_called()
    assert mock_main_window.messages.show_warning.call_args_list == [
        call("Please select a project to delete.", "Warning"),
        call("Please select a project to delete.", "Warning"),
    ]
    assert _remaining(db_session) == {"Alpha", "Beta"}


def test_enter_in_delete_dialog_does_nothing(
    db_session, build, mock_main_window
) -> None:
    """No button is the default, so Enter neither closes nor deletes."""
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    dialog.dialog.show()
    _select(dialog, "Alpha")
    clicked: list[str] = []
    dialog.delete_button.clicked.connect(lambda: clicked.append("delete"))
    dialog.export_delete_button.clicked.connect(lambda: clicked.append("export"))

    with patch.object(
        QMessageBox, "exec", side_effect=AssertionError("confirmation shown")
    ):
        QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Return)
        QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Enter)
        QTest.keyClick(dialog.panel.table, Qt.Key.Key_Return)
        QTest.keyClick(dialog.panel.table, Qt.Key.Key_Enter)

    assert dialog.dialog.isVisible() is True
    assert clicked == []
    mock_main_window.action_service.export_project_json.assert_not_called()
    assert _remaining(db_session) == {"Alpha", "Beta"}


def test_enter_with_no_selection_does_nothing(
    db_session, build, mock_main_window
) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    dialog.dialog.show()
    assert dialog.panel.selected_project_id() is None

    with patch.object(
        QMessageBox, "exec", side_effect=AssertionError("confirmation shown")
    ):
        QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Return)
        QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Enter)
        QTest.keyClick(dialog.panel.table, Qt.Key.Key_Return)
        QTest.keyClick(dialog.panel.table, Qt.Key.Key_Enter)

    assert dialog.dialog.isVisible() is True
    mock_main_window.messages.show_warning.assert_not_called()
    mock_main_window.action_service.export_project_json.assert_not_called()
    assert _remaining(db_session) == {"Alpha", "Beta"}


def test_enter_on_focused_buttons_does_nothing_but_space_clicks(
    db_session, build, mock_main_window
) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    dialog.dialog.show()
    _select(dialog, "Alpha")

    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.No
    ) as confirm:
        for button in (dialog.delete_button, dialog.export_delete_button):
            button.setFocus()
            QTest.keyClick(button, Qt.Key.Key_Return)
            QTest.keyClick(button, Qt.Key.Key_Enter)
        confirm.assert_not_called()
        assert dialog.dialog.isVisible() is True
        mock_main_window.action_service.export_project_json.assert_not_called()

        # Space is the keyboard way to press a focused button: it reaches the
        # confirmation (declined here, so nothing is deleted).
        dialog.delete_button.setFocus()
        QTest.keyClick(dialog.delete_button, Qt.Key.Key_Space)
        confirm.assert_called_once()

    assert _remaining(db_session) == {"Alpha", "Beta"}


def test_no_delete_dialog_button_is_default(db_session, build) -> None:
    dialog = build()
    buttons = dialog.dialog.findChildren(QPushButton)
    assert len(buttons) == 3
    for button in buttons:
        assert button.isDefault() is False
        assert button.autoDefault() is False


def test_escape_still_closes_delete_dialog(db_session, build) -> None:
    _make(db_session, ["Alpha"])
    dialog = build()
    dialog.dialog.show()
    dialog.panel.filter_edit.setText("alp")
    QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Escape)
    assert dialog.panel.filter_edit.text() == ""
    assert dialog.dialog.isVisible() is True
    QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Escape)
    assert dialog.dialog.isVisible() is False


def test_export_delete_button_shows_ampersand(db_session, build) -> None:
    dialog = build()
    # "&&" is Qt's escape for a literal "&"; a single "&" would make a mnemonic.
    assert dialog.export_delete_button.text() == "Export && Delete"


def test_export_and_delete_on_hidden_selection_never_exports(
    db_session, build, mock_main_window
) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    _select(dialog, "Alpha")
    assert dialog.export_delete_button.isEnabled()
    dialog.panel.filter_edit.setText("zzz")
    assert not dialog.export_delete_button.isEnabled()

    dialog._export_and_delete()

    mock_main_window.action_service.export_project_json.assert_not_called()
    mock_main_window.messages.show_warning.assert_called_once_with(
        "Please select a project to delete.", "Warning"
    )
    assert _remaining(db_session) == {"Alpha", "Beta"}


def test_delete_confirmed_removes_selected_project(db_session, build) -> None:
    _make(db_session, ["Alpha", "Beta", "Gamma"])
    dialog = build()
    _select(dialog, "Beta")

    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
    ) as confirm:
        dialog._delete_project()

    confirm.assert_called_once()
    assert _remaining(db_session) == {"Alpha", "Gamma"}
    assert dialog.dialog.result() == QDialog.DialogCode.Accepted


def test_delete_button_click_deletes_selected_project(db_session, build) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    _select(dialog, "Alpha")
    assert dialog.delete_button.isEnabled()

    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
    ) as confirm:
        dialog.delete_button.click()

    confirm.assert_called_once()
    assert _remaining(db_session) == {"Beta"}


def test_delete_declined_keeps_project(db_session, build) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    _select(dialog, "Beta")

    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.No
    ) as confirm:
        dialog._delete_project()

    confirm.assert_called_once()
    assert _remaining(db_session) == {"Alpha", "Beta"}
    assert dialog.dialog.result() != QDialog.DialogCode.Accepted


def test_export_and_delete_deletes_only_after_successful_export(
    db_session, build, mock_main_window
) -> None:
    ids = _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    _select(dialog, "Alpha")
    mock_main_window.action_service.export_project_json.return_value = False

    with patch.object(QMessageBox, "exec") as confirm:
        dialog._export_and_delete()

    mock_main_window.action_service.export_project_json.assert_called_once_with(
        project_id=ids["Alpha"], parent=dialog.dialog
    )
    confirm.assert_not_called()
    assert _remaining(db_session) == {"Alpha", "Beta"}

    mock_main_window.action_service.export_project_json.return_value = True
    with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes):
        dialog._export_and_delete()

    assert _remaining(db_session) == {"Beta"}


def test_empty_database_shows_inline_message(
    db_session, build, mock_main_window
) -> None:
    dialog = build()
    mock_main_window.messages.show_information.assert_not_called()
    assert not dialog.panel.empty_label.isHidden()
    assert dialog.panel.empty_label.text() == EMPTY_TEXT
    assert not dialog.delete_button.isEnabled()
    assert not dialog.export_delete_button.isEnabled()


def test_filter_hiding_selection_leaves_neighbour_unselected(
    db_session, build, mock_main_window
) -> None:
    """Other rows stay visible, so Qt would select a neighbour if left alone."""
    _make(db_session, ["Alpha", "Beta", "Gamma"])
    dialog = build()
    _select(dialog, "Alpha")
    assert dialog.delete_button.isEnabled()
    assert dialog.export_delete_button.isEnabled()

    dialog.panel.filter_edit.setText("beta")

    assert dialog.panel.visible_count() == 1
    assert dialog.panel.selected_project_id() is None
    assert dialog._get_selected_project() is None
    assert not dialog.delete_button.isEnabled()
    assert not dialog.export_delete_button.isEnabled()
    dialog._export_and_delete()
    mock_main_window.action_service.export_project_json.assert_not_called()
    assert _remaining(db_session) == {"Alpha", "Beta", "Gamma"}


@pytest.fixture
def deleting_current(mock_main_window: Any) -> Any:
    """Prepare the mock window for deleting the currently open project."""
    context = mock_main_window.app_context
    mock_main_window.content_layout = MagicMock()
    mock_main_window.content_layout.count.return_value = 0
    mock_main_window.autosave_service = MagicMock()
    # ``reset`` would close the test session; the code under test only needs
    # the calls to happen.
    context.reset = MagicMock()
    context.set_main_window = MagicMock()
    return mock_main_window


def test_deleting_current_project_with_others_left_opens_open_dialog(
    db_session, build, deleting_current
) -> None:
    ids = _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    selected = _select(dialog, "Alpha")
    assert selected == ids["Alpha"]
    deleting_current.app_context.current_project_id = selected

    with (
        patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes),
        patch.object(OpenProjectDialog, "execute") as open_execute,
        patch.object(NewProjectDialog, "execute") as new_execute,
    ):
        dialog._delete_project()

    open_execute.assert_called_once_with()
    new_execute.assert_not_called()
    assert deleting_current.app_context.current_project_id is None
    deleting_current.app_context.reset.assert_called_once_with()
    deleting_current.autosave_service.cancel.assert_called_once_with()
    assert _remaining(db_session) == {"Beta"}


def test_deleting_last_current_project_opens_new_dialog(
    db_session, build, deleting_current
) -> None:
    ids = _make(db_session, ["Alpha"])
    dialog = build()
    selected = _select(dialog, "Alpha")
    assert selected == ids["Alpha"]
    deleting_current.app_context.current_project_id = selected

    with (
        patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes),
        patch.object(OpenProjectDialog, "execute") as open_execute,
        patch.object(NewProjectDialog, "execute") as new_execute,
    ):
        dialog._delete_project()

    new_execute.assert_called_once_with()
    open_execute.assert_not_called()
    assert deleting_current.app_context.current_project_id is None
    assert _remaining(db_session) == set()


def test_minimum_size_is_bounded_by_screen(db_session, build) -> None:
    small = ScreenFit(QRect(0, 0, 640, 480))
    with patch.object(ScreenFit, "for_widget", return_value=small):
        dialog = build()
    assert dialog.dialog.minimumWidth() == 600
    assert dialog.dialog.minimumHeight() == 480


def test_failed_delete_shows_the_shared_message_and_keeps_the_dialog_open(
    db_session, build, mock_main_window, monkeypatch
) -> None:
    """A failed delete reports through the failure reporter (ADR 0023 D9)."""
    from oeapp.ui.change_failure import dialog_not_saved_text  # noqa: PLC0415

    _make(db_session, ["Secret Name", "Beta"])
    dialog = build()
    _select(dialog, "Secret Name")
    session = get_runtime_session()
    leak = "DELETE FROM projects WHERE name = 'Secret Name'"

    def failing_commit() -> None:
        raise RuntimeError(leak)

    shown: list[QMessageBox] = []

    def fake_exec(box: QMessageBox) -> int:
        shown.append(box)
        return QMessageBox.StandardButton.Yes  # confirm, then dismiss

    monkeypatch.setattr(session, "commit", failing_commit)
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    dialog._delete_project()
    monkeypatch.undo()

    failure_boxes = shown[1:]  # the first box is the delete confirmation
    assert len(failure_boxes) == 1
    text = failure_boxes[0].text()
    assert text.startswith(dialog_not_saved_text("project deletion"))
    for box in failure_boxes:
        for shown_text in (box.text(), box.informativeText(), box.detailedText()):
            assert "Secret Name" not in shown_text
            assert "DELETE FROM" not in shown_text
    mock_main_window.messages.show_error.assert_not_called()
    assert dialog.dialog.result() != QDialog.DialogCode.Accepted
    assert _remaining(db_session) == {"Secret Name", "Beta"}
