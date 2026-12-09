"""Tests for DockTitleBar, the dock title bar that shows it can be detached."""

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QEnterEvent
from PySide6.QtWidgets import QDockWidget, QLabel, QMainWindow

from oeapp.ui.dock_title_bar import DockTitleBar
from oeapp.ui.theming import apply_theme, theme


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
    assert bar.float_button.toolTip() == "Re-attach"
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


def test_title_label_says_word_details_by_default_and_is_configurable(parts):
    _, dock, bar = parts
    assert bar.title_label.text() == "Word details"
    assert bar.title_label.objectName() == "dock_title"
    other = DockTitleBar(dock, title="Other")
    assert other.title_label.text() == "Other"


def test_float_button_text_follows_state(parts):
    _, dock, bar = parts
    assert bar.float_button.text() == "Detach"
    dock.setFloating(True)
    assert bar.float_button.text() == "Re-attach"
    dock.setFloating(False)
    assert bar.float_button.text() == "Detach"


def test_divider_is_painted_with_the_palette_divider_and_follows_theme(parts):
    _, _, bar = parts
    for name in ("dark", "light"):
        apply_theme(name)
        bar.resize(200, 40)
        divider = QColor(theme().current().divider)
        image = bar.grab().toImage()
        assert image.pixelColor(5, bar.height() - 1) == divider
        assert image.pixelColor(5, bar.height() - 3) != divider


def test_hover_tint_still_painted_not_stylesheet(parts):
    _, _, bar = parts
    assert bar.styleSheet() == ""
    idle = bar.grab().toImage().pixelColor(2, 2)
    bar.hovered = True
    assert bar.grab().toImage().pixelColor(2, 2) != idle
    assert bar.styleSheet() == ""


def test_grip_title_float_close_order(parts):
    _, _, bar = parts
    layout = bar.layout()
    order = [layout.itemAt(i).widget() for i in range(layout.count())]
    widgets = [w for w in order if w is not None]
    assert widgets == [
        bar.grip,
        bar.title_label,
        bar.float_button,
        bar.close_button,
    ]
    assert bar.close_button.text() == "✕"
