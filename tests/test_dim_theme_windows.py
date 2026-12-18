"""Choosing Dim restyles every window, not just the main one (ADR 0039)."""

# ruff: noqa: S101, ARG001

import json
from unittest.mock import MagicMock, patch

import pytest
from oeapp.state import AppContext
from oeapp.ui.dialogs.edit_project import EditProjectDialog
from oeapp.ui.dialogs.log_viewer import LogViewerDialog
from oeapp.ui.dialogs.open_project import OpenProjectDialog
from oeapp.ui.dialogs.remembered_annotations_dialog import (
    RememberedAnnotationsDialog,
)
from oeapp.ui.dialogs.settings import SettingsDialog
from oeapp.ui.main_window import MainWindow
from oeapp.ui.theming import DARK_PALETTE, DIM_PALETTE
from oeapp.ui.token_details_sidebar import TokenDetailsSidebar
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from tests.conftest import create_test_project
from tests.test_full_translation_window import make_full_window


def _window_colour(widget) -> QColor:
    return widget.palette().color(QPalette.ColorRole.Window)


def _stylesheet() -> str:
    return QApplication.instance().styleSheet()


def _pin(widget, owner):
    # The builder object owns the dialog's widgets; keep it alive with them.
    widget._owner = owner
    return widget


def build_main_window(ctx):
    with (
        patch("oeapp.ui.main_window.MigrationService") as mig,
        patch("oeapp.ui.main_window.BackupService"),
    ):
        mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        return MainWindow(app_context=AppContext(session=ctx["db_session"]))


def build_full_translation(ctx):
    return make_full_window(ctx["mock_main_window"])


def build_word_details(ctx):
    return TokenDetailsSidebar(parent=None)


def build_preferences(ctx):
    owner = SettingsDialog(ctx["mock_main_window"])
    owner.build()
    return _pin(owner.dialog, owner)


def build_open_project(ctx):
    ctx["mock_main_window"].load_project = MagicMock()
    owner = OpenProjectDialog(ctx["mock_main_window"])
    owner.build()
    return _pin(owner.dialog, owner)


def build_edit_project(ctx):
    project = create_test_project(ctx["db_session"], name="Test")
    owner = EditProjectDialog(ctx["mock_main_window"], project)
    owner.build()
    return _pin(owner.dialog, owner)


def build_remembered(ctx):
    return RememberedAnnotationsDialog(None)


def build_logs(ctx):
    log_dir = ctx["tmp_path"] / "logs"
    log_dir.mkdir()
    log_path = log_dir / "aenglisc_toolkit.log.json"
    log_path.write_text(
        json.dumps({"timestamp": "2026-01-01T10:00:00Z", "level": "info", "event": "x"})
        + "\n"
    )
    ctx["monkeypatch"].setattr(
        "oeapp.ui.dialogs.log_viewer.get_log_file_path", lambda: log_path
    )
    return LogViewerDialog()


#: ``(id, builder)``: windows read ``palette.window``, dialogs ``palette.dialog``.
WINDOWS = [
    ("main_window", build_main_window),
    ("full_translation_window", build_full_translation),
    ("word_details_panel", build_word_details),
]
DIALOGS = [
    ("preferences", build_preferences),
    ("open_project", build_open_project),
    ("edit_project", build_edit_project),
    ("remembered_annotations", build_remembered),
    ("logs", build_logs),
]
SURFACES = [(name, make, False) for name, make in WINDOWS] + [
    (name, make, True) for name, make in DIALOGS
]


@pytest.fixture
def ctx(db_session, mock_main_window, tmp_path, monkeypatch) -> dict:
    """Collaborators the surface builders draw on."""
    return {
        "db_session": db_session,
        "mock_main_window": mock_main_window,
        "tmp_path": tmp_path,
        "monkeypatch": monkeypatch,
    }


@pytest.mark.usefixtures("qapp")
@pytest.mark.parametrize(
    ("make", "is_dialog"),
    [pytest.param(m, d, id=n) for n, m, d in SURFACES],
)
def test_window_uses_dim_window_colour(make, is_dialog, qtbot, use_theme, ctx):
    dark_expected = DARK_PALETTE.dialog if is_dialog else DARK_PALETTE.window
    dim_expected = DIM_PALETTE.dialog if is_dialog else DIM_PALETTE.window
    use_theme("dark")
    surface = make(ctx)
    qtbot.addWidget(surface)
    surface.show()
    # Control: under dark the same surface is not Dim, so the Dim assertions
    # below cannot pass vacuously.
    assert _window_colour(surface) == QColor(dark_expected)
    assert DIM_PALETTE.card not in _stylesheet()

    use_theme("dim")

    assert _window_colour(surface) == QColor(dim_expected)
    assert _window_colour(surface) != QColor(dark_expected)
    assert DIM_PALETTE.card in _stylesheet()
