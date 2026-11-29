"""Tests for WindowStateStore, which persists window geometry and dock state."""

from unittest.mock import MagicMock, patch

import pytest
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.window_state_store import (
    GEOMETRY_KEY,
    LEGACY_SPLITTER_KEY,
    STATE_KEY,
    WindowStateStore,
)
from PySide6.QtCore import QByteArray, QRect, QSettings, Qt
from PySide6.QtWidgets import QDockWidget, QLabel, QMainWindow

BIG = ScreenFit(QRect(0, 0, 3000, 2000))


def _parts():
    window = QMainWindow()
    central = QLabel("content")
    central.setMinimumWidth(100)
    window.setCentralWidget(central)
    dock = QDockWidget("Details", window)
    dock.setObjectName("d")
    inner = QLabel("sidebar")
    inner.setMinimumWidth(50)
    dock.setWidget(inner)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    return window, dock


def _store(window, settings=None, defaults=None):
    return WindowStateStore(window, settings or QSettings(), defaults or (lambda: None))


@pytest.fixture(autouse=True)
def big_screen():
    with patch.object(ScreenFit, "for_widget", return_value=BIG):
        yield


def test_round_trip_restores_size(qapp):
    window, _ = _parts()
    window.resize(640, 420)
    _store(window).save()
    other, _ = _parts()
    other.resize(500, 400)
    _store(other).restore()
    assert (other.width(), other.height()) == (640, 420)


def test_round_trip_restores_dock_visibility(qapp):
    window, dock = _parts()
    window.show()
    qapp.processEvents()
    dock.hide()
    _store(window).save()
    other, other_dock = _parts()
    _store(other).restore()
    assert other_dock.isHidden()


def test_restore_with_nothing_saved_keeps_defaults(qapp):
    window, dock = _parts()
    window.resize(500, 400)
    _store(window).restore()
    assert (window.width(), window.height()) == (500, 400)
    assert not dock.isHidden()


def test_wrong_typed_value_is_ignored(qapp):
    window, _ = _parts()
    window.resize(500, 400)
    settings = QSettings()
    settings.setValue(GEOMETRY_KEY, "garbage")
    _store(window, settings).restore()
    assert (window.width(), window.height()) == (500, 400)


def test_wrong_typed_state_is_ignored(qapp):
    window, dock = _parts()
    settings = QSettings()
    settings.setValue(STATE_KEY, "garbage")
    _store(window, settings).restore()
    assert not dock.isHidden()


def test_corrupt_bytes_are_ignored(qapp):
    window, _ = _parts()
    window.resize(500, 400)
    settings = QSettings()
    settings.setValue(GEOMETRY_KEY, QByteArray(b"junk"))
    _store(window, settings).restore()
    assert (window.width(), window.height()) == (500, 400)


def test_bad_geometry_does_not_block_state(qapp):
    window, dock = _parts()
    window.show()
    qapp.processEvents()
    dock.hide()
    settings = QSettings()
    _store(window, settings).save()
    settings.setValue(GEOMETRY_KEY, "garbage")
    other, other_dock = _parts()
    _store(other, settings).restore()
    assert other_dock.isHidden()


def test_restore_clamps_to_small_screen(qapp):
    window, _ = _parts()
    window.resize(1200, 700)
    _store(window).save()
    other, _ = _parts()
    small = ScreenFit(QRect(0, 0, 800, 600))
    with patch.object(ScreenFit, "for_widget", return_value=small):
        _store(other).restore()
    assert QRect(0, 0, 800, 600).contains(other.frameGeometry())


def test_save_failure_never_raises(qapp):
    window, _ = _parts()
    settings = MagicMock()
    settings.setValue.side_effect = RuntimeError("read-only")
    with patch("oeapp.ui.window_state_store.logger") as logger:
        _store(window, settings).save()
    assert logger.warning.called or logger.exception.called


def test_reset_removes_keys_and_applies_defaults(qapp):
    window, _ = _parts()
    settings = QSettings()
    defaults = MagicMock()
    store = _store(window, settings, defaults)
    store.save()
    assert settings.contains(GEOMETRY_KEY)
    store.reset()
    assert not settings.contains(GEOMETRY_KEY)
    assert not settings.contains(STATE_KEY)
    defaults.assert_called_once_with()


def test_reset_removes_all_keys(qapp):
    window, _ = _parts()
    settings = QSettings()
    store = _store(window, settings)
    store.save()
    settings.setValue(LEGACY_SPLITTER_KEY, QByteArray(b"x"))
    store.reset()
    for key in (GEOMETRY_KEY, STATE_KEY, LEGACY_SPLITTER_KEY):
        assert not settings.contains(key)


def test_reset_leaves_maximized_state(qapp):
    window, _ = _parts()
    window.setWindowState(Qt.WindowState.WindowMaximized)
    _store(window).reset()
    assert not window.isMaximized()


def test_state_saved_on_wider_window_keeps_content_minimum(qapp):
    # Characterization: pins Qt's behaviour from the ADR 0018 spike, not our
    # code, so it passes on first run.
    wide, wide_dock = _parts()
    wide.resize(790, 400)
    wide.show()
    qapp.processEvents()
    wide.resizeDocks([wide_dock], [400], Qt.Orientation.Horizontal)
    qapp.processEvents()
    _store(wide).save()
    # Qt rejects geometry saved on a much wider screen; the state remains.
    QSettings().remove(GEOMETRY_KEY)
    narrow, _ = _parts()
    narrow.resize(500, 400)
    _store(narrow).restore()
    narrow.show()
    qapp.processEvents()
    assert narrow.centralWidget().width() >= 100


def test_save_removes_legacy_splitter_key(qapp):
    window, _ = _parts()
    settings = QSettings()
    settings.setValue(LEGACY_SPLITTER_KEY, QByteArray(b"x"))
    _store(window, settings).save()
    assert not settings.contains(LEGACY_SPLITTER_KEY)


def test_save_logs_when_settings_report_an_error(qapp):
    window, _ = _parts()
    settings = MagicMock()
    settings.status.return_value = QSettings.Status.AccessError
    with patch("oeapp.ui.window_state_store.logger") as logger:
        _store(window, settings).save()
    assert logger.warning.called


def test_reset_syncs_settings(qapp):
    window, _ = _parts()
    settings = MagicMock()
    _store(window, settings).reset()
    settings.sync.assert_called_once_with()
