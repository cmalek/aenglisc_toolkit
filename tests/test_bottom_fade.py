"""Tests for the shared BottomFade."""

from oeapp.ui.bottom_fade import BottomFade
from PySide6.QtCore import QStringListModel
from PySide6.QtWidgets import QListView, QWidget


def _make(qtbot, rows: int):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(300, 200)
    view = QListView(parent)
    view.setModel(QStringListModel([f"row {i}" for i in range(rows)]))
    view.setGeometry(0, 0, 300, 200)
    fade = BottomFade(parent)
    fade.attach(view)
    parent.show()
    qtbot.waitExposed(parent)
    return parent, view, fade


def test_bottom_fade_attach_shows_only_when_scrollable(qtbot):
    _parent, view, fade = _make(qtbot, 3)
    assert not fade.isVisible()

    _parent, view, fade = _make(qtbot, 200)
    bar = view.verticalScrollBar()
    bar.setValue(0)
    assert fade.isVisible()
    geometry = view.geometry()
    assert fade.geometry().left() == geometry.left()
    assert fade.geometry().width() == geometry.width()
    assert fade.geometry().height() == BottomFade.HEIGHT
    assert fade.geometry().bottom() == geometry.bottom()

    bar.setValue(bar.maximum())
    assert not fade.isVisible()

    bar.setValue(0)
    assert fade.isVisible()
    view.hide()
    assert not fade.isVisible()
    view.show()
    assert fade.isVisible()
