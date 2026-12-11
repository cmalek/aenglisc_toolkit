"""Tests for ``OpenProjectDialog`` (shared project list, selection policy, accept)."""
# ruff: noqa: ARG001, S101, PLR2004

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import oeapp
import pytest
from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.dialogs.open_project import OpenProjectDialog
from oeapp.ui.dialogs.open_project_list import OpenProjectPicker, SortMode
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton

from tests.conftest import create_test_project

if TYPE_CHECKING:
    from collections.abc import Callable

EMPTY_TEXT = "No projects yet. Use New project to create one."
NO_MATCH = "No projects match"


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
        get_runtime_session().commit()  # setup: models flush, the test commits
        ids[name] = project.id
    return ids


def _select(dialog: OpenProjectDialog, name: str) -> None:
    """Select the visible row showing ``name`` and verify the selection took."""
    proxy = dialog.panel.proxy
    for row in range(proxy.rowCount()):
        if proxy.index(row, 0).data() == name:
            dialog.panel.select_row(row)
            selected = dialog.panel.selected_project_id()
            assert selected is not None
            assert Project.get(selected, session=get_runtime_session()).name == name
            return
    pytest.fail(f"{name!r} not visible")


@pytest.fixture
def window(mock_main_window: Any) -> Any:
    """Return the mock main window with ``load_project`` replaced by a mock."""
    mock_main_window.load_project = MagicMock()
    return mock_main_window


@pytest.fixture
def build(qtbot: Any, window: Any) -> Callable[[], OpenProjectDialog]:
    """Return a builder for a built (not shown) Open Project dialog."""

    def _build() -> OpenProjectDialog:
        dialog = OpenProjectDialog(window)
        dialog.build()
        qtbot.addWidget(dialog.dialog)
        return dialog

    return _build


@pytest.fixture
def patch_build(
    monkeypatch: pytest.MonkeyPatch,
    qtbot: Any,
) -> Callable[[QDialogButtonBox.StandardButton], dict[str, bool]]:
    """
    Return a patcher that makes ``build`` select row 0 and click a button.

    The patcher returns a state dict whose ``"safety_fired"`` flag turns true
    only if the safety timer (not the click) ended the dialog.

    The click is queued on the event loop so ``execute()`` is the real
    ``exec()`` path; a parented single-shot timer rejects the dialog so a
    regression cannot hang the run.
    """

    def _patch(which: QDialogButtonBox.StandardButton) -> dict[str, bool]:
        state = {"safety_fired": False}
        original = OpenProjectDialog.build

        def patched(self: OpenProjectDialog) -> None:
            original(self)
            qtbot.addWidget(self.dialog)
            self.panel.select_row(0)
            button = self.button_box.button(which)
            QTimer.singleShot(0, button.click)
            safety = QTimer(self.dialog)
            safety.setSingleShot(True)
            safety.timeout.connect(lambda: state.update(safety_fired=True))
            safety.timeout.connect(self.dialog.reject)
            safety.start(5000)

        monkeypatch.setattr(OpenProjectDialog, "build", patched)
        return state

    return _patch


def test_builds_with_panel_and_title(db_session, build) -> None:
    dialog = build()
    assert dialog.dialog.windowTitle() == "Open Project"
    assert isinstance(dialog.panel, OpenProjectPicker)


def test_most_recent_project_is_selected_by_default(db_session, build) -> None:
    ids = _make(db_session, ["Newest", "Older"])
    dialog = build()
    assert dialog.ok_button.isEnabled()
    assert dialog.panel.selected_project_id() == ids["Newest"]


def test_ok_disabled_with_nothing_selected(db_session, build) -> None:
    _make(db_session, ["Alpha"])
    dialog = build()
    dialog.panel.filter_edit.setText("zzz")
    assert not dialog.ok_button.isEnabled()
    assert dialog.panel.selected_project_id() is None
    dialog.panel.filter_edit.clear()
    assert dialog.ok_button.isEnabled()


def test_partial_filter_selects_visible_top_match(db_session, build) -> None:
    ids = _make(db_session, ["Alpha", "Beta", "Gamma"])
    dialog = build()
    _select(dialog, "Alpha")
    dialog.panel.filter_edit.setText("bet")
    assert dialog.ok_button.isEnabled()
    assert dialog.panel.selected_project_id() == ids["Beta"]


def test_hidden_selection_is_replaced_by_top_match_not_neighbour(
    db_session, build
) -> None:
    ids = _make(db_session, ["Alpha Homily", "Beta", "Gamma Homily"])
    dialog = build()
    _select(dialog, "Beta")
    assert dialog.ok_button.isEnabled()

    dialog.panel.filter_edit.setText("homily")

    # Beta is hidden; the policy picks the top visible match, never a neighbour
    # Qt happened to choose.
    assert dialog.panel.selected_project_id() == ids["Alpha Homily"]


def test_opens_clicked_project_from_filtered_sorted_view(
    db_session, build, window
) -> None:
    ids = _make(db_session, ["Cedric Homily", "Aelfric Homily", "Wulfstan Sermon"])
    dialog = build()
    dialog.panel.sort_actions[SortMode.NAME].trigger()
    dialog.panel.filter_edit.setText("homily")
    assert dialog.panel.visible_count() == 2
    dialog.panel.select_row(1)
    shown = dialog.panel.proxy.index(1, 0).data()
    assert shown == "Cedric Homily"

    dialog.open_project()

    window.load_project.assert_called_once()
    assert window.load_project.call_args.args[0].id == ids[shown]
    window.setWindowTitle.assert_called_once_with(f"Ænglisc Toolkit - {shown}")


def test_enter_opens_top_match_once(db_session, build, window) -> None:
    ids = _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    dialog.dialog.show()
    QTest.keyClicks(dialog.panel.filter_edit, "beta")
    QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Return)

    window.load_project.assert_called_once()
    assert window.load_project.call_args.args[0].id == ids["Beta"]


def test_filter_has_initial_focus(db_session, build) -> None:
    dialog = build()
    dialog.dialog.show()
    assert dialog.dialog.focusWidget() is dialog.panel.filter_edit


def test_enter_with_no_match_opens_nothing(db_session, build, window) -> None:
    _make(db_session, ["Alpha", "Beta"])
    dialog = build()
    dialog.dialog.show()
    dialog.panel.filter_edit.setText("zzz")
    QTest.keyClick(dialog.panel.filter_edit, Qt.Key.Key_Return)
    dialog.open_project()
    window.load_project.assert_not_called()


def test_up_down_move_selection_from_the_search_field(db_session, build) -> None:
    ids = _make(db_session, ["Alpha", "Beta", "Gamma"])
    dialog = build()
    dialog.dialog.show()
    edit = dialog.panel.filter_edit
    assert dialog.panel.selected_project_id() == ids["Alpha"]
    QTest.keyClick(edit, Qt.Key.Key_Down)
    assert dialog.panel.selected_project_id() == ids["Beta"]
    QTest.keyClick(edit, Qt.Key.Key_Down)
    QTest.keyClick(edit, Qt.Key.Key_Down)  # clamps at the last row
    assert dialog.panel.selected_project_id() == ids["Gamma"]
    QTest.keyClick(edit, Qt.Key.Key_Up)
    assert dialog.panel.selected_project_id() == ids["Beta"]


def test_double_click_opens(db_session, build, window) -> None:
    ids = _make(db_session, ["Alpha"])
    dialog = build()
    dialog.panel.view.doubleClicked.emit(dialog.panel.proxy.index(0, 0))
    assert window.load_project.call_args.args[0].id == ids["Alpha"]


@pytest.mark.parametrize(
    ("query", "name"),
    [("aelfric", "Ælfric Homily"), ("seo", "Sēo Cwen"), ("CWEN", "Sēo Cwen")],
)
def test_search_folds_diacritics_and_case(db_session, build, query, name) -> None:
    _make(db_session, [name, "Other"])
    dialog = build()
    dialog.panel.filter_edit.setText(query)
    assert dialog.panel.visible_count() == 1
    assert dialog.panel.proxy.index(0, 0).data() == name


def test_no_match_shows_quiet_message(db_session, build) -> None:
    _make(db_session, ["Alpha"])
    dialog = build()
    dialog.dialog.show()
    dialog.panel.filter_edit.setText("zzz")
    assert dialog.panel.empty_label.isVisible()
    assert dialog.panel.empty_label.text() == NO_MATCH
    assert not dialog.panel.view.isVisible()


def test_missing_project_warns(db_session, build, window) -> None:
    ids = _make(db_session, ["Alpha"])
    dialog = build()
    dialog.panel.select_row(0)
    project = Project.get(ids["Alpha"], session=db_session)
    assert project is not None
    project.delete()
    get_runtime_session().commit()  # setup: models flush, the test commits

    dialog.open_project()

    window.messages.show_warning.assert_called_once_with("Project not found", "Warning")
    window.load_project.assert_not_called()


def test_accept_loads_project_exactly_once(
    db_session, window, qapp, patch_build
) -> None:
    """Regression: ``accepted`` and ``exec()``'s result both used to open."""
    _make(db_session, ["Alpha"])
    patch_build(QDialogButtonBox.StandardButton.Ok)

    OpenProjectDialog(window).execute()

    assert window.load_project.call_count == 1
    assert window.messages.show_message.call_count == 1


def test_cancel_loads_nothing(db_session, window, qapp, patch_build) -> None:
    _make(db_session, ["Alpha"])
    state = patch_build(QDialogButtonBox.StandardButton.Cancel)
    dialog = OpenProjectDialog(window)

    dialog.execute()

    # The Cancel click rejected the dialog; the safety timer did not have to.
    assert not state["safety_fired"]
    assert dialog.dialog.result() == QDialog.DialogCode.Rejected
    window.load_project.assert_not_called()


def test_empty_database_shows_inline_message_no_popup(
    db_session, build, window
) -> None:
    dialog = build()
    window.messages.show_information.assert_not_called()
    assert not dialog.panel.empty_label.isHidden()
    assert dialog.panel.empty_label.text() == EMPTY_TEXT


def test_minimum_size_is_bounded_by_screen(db_session, build) -> None:
    small = ScreenFit(QRect(0, 0, 640, 480))
    with patch.object(ScreenFit, "for_widget", return_value=small):
        dialog = build()
    assert dialog.dialog.minimumWidth() == 620
    assert dialog.dialog.minimumHeight() == 480


def test_empty_list_has_no_fade_and_shows_message(db_session, build) -> None:
    dialog = build()
    dialog.dialog.show()
    assert not dialog.panel.fade.isVisible()


def test_open_button_is_labelled_open_and_primary(db_session, build) -> None:
    dialog = build()
    assert dialog.ok_button.text() == "Open"
    assert dialog.ok_button.property("variant") == "primary"
    cancel = dialog.button_box.button(QDialogButtonBox.StandardButton.Cancel)
    assert cancel.property("variant") == "secondary"


def test_new_project_is_left_and_cancel_open_are_right(db_session, build) -> None:
    dialog = build()
    dialog.dialog.show()
    new_button = next(
        b
        for b in dialog.dialog.findChildren(QPushButton)
        if b.text() == "+ New project"
    )
    cancel = dialog.button_box.button(QDialogButtonBox.StandardButton.Cancel)
    assert new_button.x() < dialog.ok_button.x()
    assert new_button.x() < cancel.x()


def test_columns_remain_sortable_by_name_modified_and_created(
    db_session, build
) -> None:
    ids = _make(db_session, ["Beta", "Alpha", "Gamma"])
    # Month names sort Feb < Jan < Mar as text, so these dates only come out
    # in the expected order if the columns sort by date, not by their text.
    dates = {  # name: (modified, created)
        "Beta": (_at(3, 1), _at(2, 2)),
        "Alpha": (_at(1, 1), _at(3, 2)),
        "Gamma": (_at(2, 1), _at(1, 2)),
    }
    session = get_runtime_session()
    for name, (modified, created) in dates.items():
        project = Project.get(ids[name], session=session)
        project.updated_at, project.created_at = modified, created
        project.save()
        session.commit()
    dialog = build()
    model = dialog.panel.proxy
    expected = {
        SortMode.NAME: ["Alpha", "Beta", "Gamma"],
        SortMode.MODIFIED: ["Beta", "Gamma", "Alpha"],  # newest first
        SortMode.CREATED: ["Alpha", "Beta", "Gamma"],  # newest first
    }

    def names() -> list[str]:
        shown = [model.index(r, 0).data() for r in range(model.rowCount())]
        return [n for n in shown if n in {"Alpha", "Beta", "Gamma"}]

    for mode, order in expected.items():
        dialog.panel.sort_actions[mode].trigger()
        assert names() == order, mode
        assert dialog.panel.header_label.text() == mode.header
    assert dialog.panel.sort_button.text() == "Sorted by created ▾"


def test_restyle_uses_no_widget_stylesheets(db_session, build) -> None:
    dialog = build()
    assert dialog.panel.view.styleSheet() == ""
    assert dialog.dialog.objectName() == "open_project_dialog"


def test_qss_has_the_open_project_rules() -> None:
    text = (Path(oeapp.__file__).parent / "themes" / "default.qss").read_text()
    assert "#open_project_dialog" in text
    assert "#open_footer" in text
