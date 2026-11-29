"""Tests for DockTitleBar, the dock title bar that shows it can be detached."""

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtWidgets import QDockWidget, QLabel, QMainWindow

from oeapp.ui.dock_title_bar import DockTitleBar


@pytest.fixture
def parts(qapp):
    window = QMainWindow()
    window.setCentralWidget(QLabel("content"))
    dock = QDockWidget(window)
    dock.setWidget(QLabel("body"))
    bar = DockTitleBar(dock)
    dock.setTitleBarWidget(bar)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    window.show()
    qapp.processEvents()
    yield window, dock, bar
    window.close()
    window.deleteLater()
    qapp.processEvents()


def test_hover_flag_follows_enter_and_leave(parts):
    _, _, bar = parts
    assert not bar.hovered
    point = QPointF(5, 5)
    bar.enterEvent(QEnterEvent(point, point, point))
    assert bar.hovered
    bar.leaveEvent(QEvent(QEvent.Type.Leave))
    assert not bar.hovered


def test_hover_tint_differs_from_idle(parts):
    _, _, bar = parts
    idle = bar.grab().toImage().pixelColor(2, 2)
    bar.hovered = True
    hovered = bar.grab().toImage().pixelColor(2, 2)
    assert hovered != idle


def test_float_button_toggles_floating(parts):
    _, dock, bar = parts
    bar.float_button.click()
    assert dock.isFloating()
    bar.float_button.click()
    assert not dock.isFloating()


def test_float_button_tooltip_follows_state(parts):
    _, dock, bar = parts
    assert bar.float_button.toolTip() == "Detach"
    dock.setFloating(True)
    assert bar.float_button.toolTip() == "Reattach"
    dock.setFloating(False)
    assert bar.float_button.toolTip() == "Detach"


def test_close_button_hides_dock_and_unchecks_toggle(parts):
    _, dock, bar = parts
    bar.close_button.click()
    assert not dock.isVisible()
    assert not dock.toggleViewAction().isChecked()


def test_tooltip_and_cursor(parts):
    _, _, bar = parts
    assert bar.toolTip() == "Drag to detach, double-click to detach or reattach"
    assert bar.cursor().shape() == Qt.CursorShape.OpenHandCursor
