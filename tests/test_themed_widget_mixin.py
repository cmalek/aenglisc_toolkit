"""Tests for :class:`oeapp.ui.mixins.ThemedWidgetMixin`."""

import gc
from typing import Any

import pytest
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import LIGHT_PALETTE, apply_theme, theme
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QDialog, QMainWindow, QWidget
from shiboken6 import isValid


class Probe(ThemedWidgetMixin, QWidget):
    """Widget recording the last palette it was handed."""

    seen: Any = None

    def on_theme_changed(self, palette: Any) -> None:
        Probe.seen = palette


class GcProbe(ThemedWidgetMixin, QWidget):
    """Widget counting hook calls per class."""

    calls = 0

    def on_theme_changed(self, palette: Any) -> None:
        GcProbe.calls += 1


def test_widget_repaints_hook_runs_on_change(qapp, qtbot):
    apply_theme("dark")
    w = Probe()
    qtbot.addWidget(w)
    apply_theme("light")
    assert Probe.seen is LIGHT_PALETTE


def test_destroyed_widget_is_not_called(qapp):
    apply_theme("dark")
    w = Probe()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(w)
    apply_theme("light")  # must not raise RuntimeError


def test_gc_collected_widget_is_not_called(qapp):
    apply_theme("dark")
    GcProbe.calls = 0
    w = GcProbe()
    del w
    gc.collect()
    apply_theme("light")
    assert GcProbe.calls == 0


@pytest.mark.parametrize("base", [QWidget, QDialog, QMainWindow])
def test_mixin_works_with_widget_bases(qapp, qtbot, base):
    seen: list[Any] = []

    class Themed(ThemedWidgetMixin, base):  # type: ignore[misc, valid-type]
        def on_theme_changed(self, palette: Any) -> None:
            seen.append(palette)

    apply_theme("dark")
    w = Themed()
    qtbot.addWidget(w)
    apply_theme("light")
    assert seen == [LIGHT_PALETTE]


def test_default_hook_updates_widget(qapp, qtbot):
    class Plain(ThemedWidgetMixin, QWidget):
        pass

    apply_theme("dark")
    w = Plain()
    qtbot.addWidget(w)
    calls: list[int] = []
    w.update = lambda *a: calls.append(1)  # type: ignore[method-assign]
    apply_theme("light")
    assert calls
    assert theme() is not None
