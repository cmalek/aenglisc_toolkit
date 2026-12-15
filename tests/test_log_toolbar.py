"""Tests for ``LevelMenuButton``, ``LogToolbar`` and ``LogStatusBar``."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

import pytest
from oeapp.ui.dialogs.log_toolbar import LevelMenuButton, LogStatusBar, LogToolbar
from oeapp.ui.theming import theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

pytestmark = pytest.mark.usefixtures("qapp")


def test_level_button_default_is_info_and_emits_on_change(qtbot):
    button = LevelMenuButton()
    qtbot.addWidget(button)
    assert button.level() == "INFO"
    with qtbot.waitSignal(button.level_changed) as blocker:
        button.set_level("error")
    assert blocker.args == ["ERROR"]
    assert button.level() == "ERROR"


def test_level_button_offers_four_options_and_set_level_is_case_insensitive(qtbot):
    button = LevelMenuButton()
    qtbot.addWidget(button)
    actions = button.menu().actions()
    assert [a.text() for a in actions] == [
        "Debug and above",
        "Info and above",
        "Warning and above",
        "Error and above",
    ]
    assert all(a.isCheckable() for a in actions)
    button.set_level("Warning")
    assert button.level() == "WARNING"
    assert [a.text() for a in actions if a.isChecked()] == ["Warning and above"]
    button.set_level("nonsense")
    assert button.level() == "WARNING"


def test_toolbar_filter_changed_emits_text_and_level(qtbot):
    bar = LogToolbar()
    qtbot.addWidget(bar)
    with qtbot.waitSignal(bar.filter_changed) as blocker:
        bar.search_input.setText("boom")
    assert blocker.args == ["boom", "INFO"]
    with qtbot.waitSignal(bar.filter_changed) as blocker:
        bar.level_button.set_level("debug")
    assert blocker.args == ["boom", "DEBUG"]
    assert bar.live_btn.isChecked()
    assert not bar.local_time_btn.isChecked()
    assert bar.export_btn.text() == "Export…"
    assert bar.export_btn.property("variant") == "secondary"


def test_toolbar_placeholder_height_and_max_width(qtbot):
    bar = LogToolbar()
    qtbot.addWidget(bar)
    assert bar.search_input.placeholderText() == "Filter messages…"
    assert bar.search_input.minimumHeight() == 36
    assert bar.search_input.maximumHeight() == 36
    assert bar.search_input.maximumWidth() == 360


def test_toolbar_padding_and_spacing(qtbot):
    bar = LogToolbar()
    qtbot.addWidget(bar)
    margins = bar.layout().contentsMargins()
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
        16,
        12,
        16,
        12,
    )
    assert bar.layout().spacing() == 10


def _dot_present(bar: LogStatusBar) -> bool:
    bar.resize(300, 30)
    image = QImage(bar.size(), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    bar.render(image)
    positive = QColor(theme().current().positive)
    return any(
        image.pixelColor(x, y) == positive for x in range(40) for y in range(5, 25)
    )


def test_status_bar_live_and_paused_text_and_height(qtbot):
    bar = LogStatusBar()
    qtbot.addWidget(bar)
    assert bar.minimumHeight() == 30
    assert bar.maximumHeight() == 30
    bar.set_live(True)
    assert bar.text() == "Live — new entries appear at the top"
    assert _dot_present(bar)
    bar.set_live(False)
    assert bar.text() == "Paused"
    assert not _dot_present(bar)


def test_level_button_paints_full_option_text_and_hint_fits_widest(qtbot):
    button = LevelMenuButton()
    qtbot.addWidget(button)
    assert button.label_text() == "Info and above"
    hint = button.sizeHint().width()
    button.set_level("warning")
    assert button.label_text() == "Warning and above"
    assert button.sizeHint().width() == hint
    widest = button.fontMetrics().horizontalAdvance("Warning and above")
    assert hint >= widest + 60
