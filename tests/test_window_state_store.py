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
