"""Tests for ``build_app_for_capture``: the headless build used by qtscreenshotter."""
# ruff: noqa: S101, ARG001, ARG005

from __future__ import annotations

import pytest
from oeapp.services.single_instance import SingleInstanceGuard
from oeapp.ui import application
from oeapp.ui.theming import THEME_KEY
from PySide6.QtCore import QSettings, QTimer


@pytest.fixture
def capture_env(tmp_path, monkeypatch, qapp, db_session, mock_services):
    """
    Point every data env var at ``tmp_path`` and reuse the isolated fixtures.

    ``db_session`` and ``mock_services`` (tests/conftest.py) give a temp DB and
    mock migration/backup, and the autouse QSettings fixture pins settings to a
    temp dir; the env vars are pinned here as a second safeguard.
    """
    monkeypatch.setenv("AENGLISC_TOOLKIT_DATA_PATH", str(tmp_path / "data"))
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("AENGLISC_TOOLKIT_CACHE_PATH", str(tmp_path / "cache"))
    windows = []
    yield windows
    for window in windows:
        window.close()
        window.deleteLater()
    qapp.processEvents()


def _build(capture_env, theme="light"):
    app, window = application.build_app_for_capture(theme)
    capture_env.append(window)
    return app, window


def test_capture_build_creates_no_tray_icon(capture_env, monkeypatch):
    def boom(*args, **kwargs):
        msg = "tray icon must not be created"
        raise AssertionError(msg)

    monkeypatch.setattr(application, "QSystemTrayIcon", boom)
    _build(capture_env)


def test_capture_build_takes_no_instance_lock(capture_env, monkeypatch):
    def boom(*args, **kwargs):
        msg = "instance lock must not be taken"
        raise AssertionError(msg)

    monkeypatch.setattr(SingleInstanceGuard, "acquire", boom)
    monkeypatch.setattr(application, "begin_session", boom)
    _build(capture_env)


def test_capture_build_schedules_no_startup_dialog(capture_env, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        QTimer, "singleShot", lambda *a, **k: scheduled.append(a), raising=False
    )
    _, window = _build(capture_env)
    assert not [a for a in scheduled if window._show_startup_dialog in a]


def test_capture_build_applies_requested_theme(capture_env, monkeypatch):
    seen = []
    monkeypatch.setattr(
        application,
        "apply_theme",
        lambda stored: seen.append((stored, QSettings().value(THEME_KEY))) or stored,
    )
    app, window = _build(capture_env, "dark")
    assert seen == [("dark", "dark")]
    assert window.isVisible()
    assert app is application.QApplication.instance()


def test_create_application_still_uses_configure_identity(monkeypatch):
    calls = []

    class StopError(Exception):
        pass

    def fake_identity():
        calls.append("identity")
        raise StopError

    monkeypatch.setattr(application, "configure_identity", fake_identity)
    with pytest.raises(StopError):
        application.create_application()
    assert calls == ["identity"]
