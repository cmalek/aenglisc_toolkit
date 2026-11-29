"""Tests for WindowStateStore, which persists window geometry and splitter."""

from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QByteArray, QRect, QSettings, Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter

from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.window_state_store import (
    GEOMETRY_KEY,
    SPLITTER_KEY,
    WindowStateStore,
)

BIG = ScreenFit(QRect(0, 0, 3000, 2000))


def _close(a, b):
    # QSplitter restores proportionally, so rounding may move a size by 1px.
    return all(abs(x - y) <= 2 for x, y in zip(a, b, strict=True))


def _parts():
    window = QMainWindow()
    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.addWidget(QLabel("a"))
    splitter.addWidget(QLabel("b"))
    window.setCentralWidget(splitter)
    return window, splitter


def _store(window, splitter, settings=None, defaults=None):
    return WindowStateStore(
        window, splitter, settings or QSettings(), defaults or (lambda: None)
    )


@pytest.fixture(autouse=True)
def big_screen():
    with patch.object(ScreenFit, "for_widget", return_value=BIG):
        yield


def test_round_trip_restores_size(qapp):
    window, splitter = _parts()
    window.resize(640, 420)
    _store(window, splitter).save()
    other, other_splitter = _parts()
    other.resize(500, 400)
    _store(other, other_splitter).restore()
    assert (other.width(), other.height()) == (640, 420)


def test_round_trip_restores_splitter(qapp):
    window, splitter = _parts()
    window.resize(800, 400)
    window.show()
    qapp.processEvents()
    splitter.setSizes([300, 200])
    _store(window, splitter).save()
    other, other_splitter = _parts()
    other.resize(800, 400)
    other.show()
    qapp.processEvents()
    _store(other, other_splitter).restore()
    assert _close(other_splitter.sizes(), splitter.sizes())


def test_restore_with_nothing_saved_keeps_defaults(qapp):
    window, splitter = _parts()
    window.resize(500, 400)
    _store(window, splitter).restore()
    assert (window.width(), window.height()) == (500, 400)


def test_wrong_typed_value_is_ignored(qapp):
    window, splitter = _parts()
    window.resize(500, 400)
    settings = QSettings()
    settings.setValue(GEOMETRY_KEY, "garbage")
    _store(window, splitter, settings).restore()
    assert (window.width(), window.height()) == (500, 400)


def test_corrupt_bytes_are_ignored(qapp):
    window, splitter = _parts()
    window.resize(500, 400)
    settings = QSettings()
    settings.setValue(GEOMETRY_KEY, QByteArray(b"junk"))
    _store(window, splitter, settings).restore()
    assert (window.width(), window.height()) == (500, 400)


def test_bad_geometry_does_not_block_splitter(qapp):
    window, splitter = _parts()
    window.resize(800, 400)
    window.show()
    qapp.processEvents()
    splitter.setSizes([300, 200])
    settings = QSettings()
    _store(window, splitter, settings).save()
    settings.setValue(GEOMETRY_KEY, "garbage")
    other, other_splitter = _parts()
    other.resize(800, 400)
    other.show()
    qapp.processEvents()
    _store(other, other_splitter, settings).restore()
    assert _close(other_splitter.sizes(), splitter.sizes())


def test_restore_clamps_to_small_screen(qapp):
    window, splitter = _parts()
    window.resize(1200, 700)
    _store(window, splitter).save()
    other, other_splitter = _parts()
    small = ScreenFit(QRect(0, 0, 800, 600))
    with patch.object(ScreenFit, "for_widget", return_value=small):
        _store(other, other_splitter).restore()
    assert QRect(0, 0, 800, 600).contains(other.frameGeometry())


def test_save_failure_never_raises(qapp):
    window, splitter = _parts()
    settings = MagicMock()
    settings.setValue.side_effect = RuntimeError("read-only")
    with patch("oeapp.ui.window_state_store.logger") as logger:
        _store(window, splitter, settings).save()
    assert logger.warning.called or logger.exception.called


def test_reset_removes_keys_and_applies_defaults(qapp):
    window, splitter = _parts()
    settings = QSettings()
    defaults = MagicMock()
    store = _store(window, splitter, settings, defaults)
    store.save()
    assert settings.contains(GEOMETRY_KEY)
    store.reset()
    assert not settings.contains(GEOMETRY_KEY)
    assert not settings.contains(SPLITTER_KEY)
    defaults.assert_called_once_with()


def test_reset_leaves_maximized_state(qapp):
    window, splitter = _parts()
    window.setWindowState(Qt.WindowState.WindowMaximized)
    _store(window, splitter).reset()
    assert not window.isMaximized()


def _like_main_window(splitter):
    # MainWindow: content column has a minimum width; the sidebar does not stretch.
    splitter.widget(0).setMinimumWidth(100)
    splitter.widget(1).setMinimumWidth(50)
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(1, 0)


def test_splitter_state_from_wider_window_is_scaled_down(qapp):
    wide, wide_splitter = _parts()
    _like_main_window(wide_splitter)
    wide.resize(790, 400)
    wide.show()
    qapp.processEvents()
    wide_splitter.setSizes([490, 300])
    _store(wide, wide_splitter).save()
    # Qt rejects geometry saved on a much wider screen; the splitter remains.
    QSettings().remove(GEOMETRY_KEY)
    narrow, narrow_splitter = _parts()
    _like_main_window(narrow_splitter)
    narrow.resize(500, 400)
    _store(narrow, narrow_splitter).restore()
    narrow.show()
    qapp.processEvents()
    sizes = narrow_splitter.sizes()
    assert sum(sizes) <= 500
    assert sizes[1] < 250  # the sidebar keeps its share, not its pixels


def test_save_logs_when_settings_report_an_error(qapp):
    window, splitter = _parts()
    settings = MagicMock()
    settings.status.return_value = QSettings.Status.AccessError
    with patch("oeapp.ui.window_state_store.logger") as logger:
        _store(window, splitter, settings).save()
    assert logger.warning.called


def test_reset_syncs_settings(qapp):
    window, splitter = _parts()
    settings = MagicMock()
    _store(window, splitter, settings).reset()
    settings.sync.assert_called_once_with()
