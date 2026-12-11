"""Tests for MainToolbar and its place in the main window."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from oeapp.state import AppContext
from oeapp.ui.breadcrumb_bar import BreadcrumbBar
from oeapp.ui.main_toolbar import MainToolbar
from oeapp.ui.main_window import MainWindow
from oeapp.ui.search_field import SearchField
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QPushButton


@pytest.fixture
def window(qapp, db_session):
    with (
        patch("oeapp.ui.main_window.MigrationService") as mig,
        patch("oeapp.ui.main_window.BackupService"),
    ):
        mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        win = MainWindow(app_context=AppContext(session=db_session))
        yield win
        win.close()
        win.deleteLater()
        qapp.processEvents()


def _set_project(window: MainWindow, chapter: str, section: str, name: str) -> None:
    node: Any = SimpleNamespace(
        id=1,
        display_title=chapter,
        sections=[SimpleNamespace(id=11, display_title=section)],
    )
    other: Any = SimpleNamespace(
        id=2,
        display_title="Other",
        sections=[SimpleNamespace(id=21, display_title="S")],
    )
    window.navigator.set_project([node, other])
    window.navigator.show(1, 11)
    window.breadcrumb.set_project_name(name)


def _long_project(window: MainWindow) -> None:
    _set_project(window, "C" * 200, "S" * 200, "P" * 200)


def test_toolbar_is_one_56px_row_with_all_controls(window):
    window.show()
    assert isinstance(window.toolbar, MainToolbar)
    assert window.toolbar.height() == 56
    assert not hasattr(window, "navigation_toolbar")
    assert window.toolbar.findChildren(BreadcrumbBar)
    assert window.toolbar.findChildren(SearchField)
    button = window.toolbar.full_translation_button
    assert isinstance(button, QPushButton)
    assert button.text() == "Full translation"
    assert button.property("variant") == "secondary"


def test_layout_order_is_breadcrumb_search_button(window, qtbot):
    window.resize(1280, 720)
    window.show()
    qtbot.wait(50)
    bar = window.toolbar
    assert (
        window.breadcrumb.geometry().right()
        < window.search_field.geometry().left()
        <= window.search_field.geometry().right()
        < bar.full_translation_button.geometry().left()
    )


def test_full_translation_button_opens_the_same_window_as_the_menu(window):
    menu = window.main_menu.view_menu_obj
    with patch.object(type(menu), "_show_full_translation") as handler:
        window.toolbar.full_translation_button.click()
    handler.assert_called_once_with()


def _assert_header_fits(window):
    bar, field = window.toolbar, window.search_field
    assert field.width() == SearchField.MAX_WIDTH
    assert field.line_edit.width() >= 200  # 262 in the 430 px box
    assert all(
        w.geometry().right() <= bar.width()
        for w in (window.breadcrumb, field, bar.full_translation_button)
    )


def test_fits_at_1280_with_the_details_dock_open(window, qtbot):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    qtbot.wait(50)
    assert window.token_details_dock.isVisible()
    assert window.width() == 1280
    assert window.minimumSizeHint().width() <= 1280
    _assert_header_fits(window)


def test_long_titles_never_raise_the_window_minimum_above_1280(window, qtbot):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    qtbot.wait(50)
    _set_project(window, "Chapter 1", "Lines 1-100", "The Battle of Maldon")
    qtbot.wait(50)
    short_minimum = window.minimumSizeHint().width()
    _long_project(window)
    qtbot.wait(50)
    assert window.width() == 1280
    assert window.minimumSizeHint().width() <= 1280
    assert abs(window.minimumSizeHint().width() - short_minimum) <= 2
    assert window.toolbar.minimumSizeHint().width() <= 1280
    assert "…" in window.breadcrumb.chapter_button.text()
    assert "…" in window.breadcrumb.section_button.text()
    _assert_header_fits(window)


def test_nothing_in_the_toolbar_is_disabled_by_edit_mode(window):
    """Controls stay enabled so the edit guard can answer them."""
    window.show()
    window.update_search_ui_state(True)
    try:
        assert window.search_field.isEnabled()
        assert window.breadcrumb.isEnabled()
        assert window.toolbar.full_translation_button.isEnabled()
        assert window.toolbar.isEnabled()
    finally:
        window.update_search_ui_state(False)
    assert window.search_field.isEnabled()


def test_toolbar_height_does_not_grow_with_font_scaling(window, qtbot):
    window.show()
    big = window.font()
    big.setPointSizeF(big.pointSizeF() * 1.5)
    window.setFont(big)
    qtbot.wait(50)
    assert window.toolbar.height() == 56
    assert window.toolbar.maximumHeight() == 56


def test_header_spans_the_full_window_above_cards_and_dock(window, qtbot):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    qtbot.wait(50)
    host = window.header_toolbar
    assert window.toolBarArea(host) == Qt.ToolBarArea.TopToolBarArea
    assert host.widgetForAction(host.actions()[0]) is window.toolbar
    assert host.objectName() == "main_header"
    assert not host.isMovable()
    assert host.width() == window.width()
    assert window.toolbar.width() >= host.width() - 8
    assert window.toolbar.height() == 56
    bottom = host.mapTo(window, host.rect().bottomLeft()).y()
    dock_top = window.token_details_dock.mapTo(window, QPoint(0, 0)).y()
    cards_top = window.centralWidget().mapTo(window, QPoint(0, 0)).y()
    assert dock_top >= bottom
    assert cards_top >= bottom


def test_header_survives_dock_detach_close_and_reopen(window, qtbot):
    window.show()
    dock = window.token_details_dock
    dock.setFloating(True)
    qtbot.wait(20)
    dock.setFloating(False)
    dock.close()
    assert window.toolbar.isVisible()
    dock.show()
    qtbot.wait(20)
    assert window.toolbar.isVisible()
    assert window.toolbar.width() >= window.width() - 8


def test_search_is_capped_and_the_breadcrumb_shows_a_normal_title_in_full(
    window, qtbot
):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    chapter: Any = SimpleNamespace(
        id=1,
        display_title="Chapter 1",
        sections=[SimpleNamespace(id=11, display_title="Lines 1-100")],
    )
    other: Any = SimpleNamespace(
        id=2,
        display_title="Other",
        sections=[SimpleNamespace(id=21, display_title="S")],
    )
    window.navigator.set_project([chapter, other])
    window.navigator.show(1, 11)
    window.breadcrumb.set_project_name("The Battle of Maldon")
    qtbot.wait(50)
    assert window.search_field.width() == SearchField.MAX_WIDTH
    assert window.search_field.width() <= 0.6 * 774 + 1  # was 774 wide at 1280
    assert window.breadcrumb.chapter_button.text() == "Chapter 1 ▾"
    assert window.breadcrumb.project_label.text() == "The Battle of Maldon"
    assert "…" not in window.breadcrumb.section_button.text()


def test_header_is_not_in_the_dock_popup_menu(window):
    window.show()
    menu = window.createPopupMenu()
    shown = [a for a in menu.actions() if a.isVisible()]
    assert window.header_toolbar.toggleViewAction() not in shown
    assert all(a.text() for a in shown if not a.isSeparator())
    assert any(a.text() == "Word Details" for a in shown)


def test_a_saved_state_with_the_header_hidden_restores_visible(
    window, qapp, qtbot, db_session
):
    """Build a second window from a saved state that has the header hidden."""
    window.show()
    window.header_toolbar.hide()
    saved = window.saveState()
    context = AppContext(session=db_session)
    context.settings.setValue("window/state", saved)
    with (
        patch("oeapp.ui.main_window.MigrationService") as mig,
        patch("oeapp.ui.main_window.BackupService"),
    ):
        mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        rebuilt = MainWindow(app_context=context)
    try:
        rebuilt.show()
        qtbot.wait(20)
        assert rebuilt.header_toolbar.isVisible()
        assert rebuilt.toolbar.isVisible()
    finally:
        context.settings.remove("window/state")
        rebuilt.close()
        rebuilt.deleteLater()


def test_reset_layout_brings_a_hidden_header_back(window, qtbot):
    window.show()
    window.header_toolbar.hide()
    window.apply_default_layout()
    qtbot.wait(20)
    assert window.header_toolbar.isVisible()


def test_search_sits_right_of_the_breadcrumb_and_the_button_is_far_right(window, qtbot):
    window.resize(1280, 720)
    window.show()
    qtbot.wait(50)
    bar = window.toolbar
    search = window.search_field
    gap = search.geometry().left() - window.breadcrumb.geometry().right()
    assert 0 <= gap <= 20  # immediately beside the breadcrumb
    assert bar.width() - bar.full_translation_button.geometry().right() <= 20
    assert (
        bar.full_translation_button.geometry().left() - search.geometry().right() > 100
    )


def test_search_box_is_430_by_34_and_centred_with_breathing_room(window, qtbot):
    window.resize(1280, 720)
    window.show()
    qtbot.wait(50)
    field = window.search_field
    assert field.width() == SearchField.MAX_WIDTH == 430
    assert field.height() == SearchField.HEIGHT == 34
    top = field.geometry().top()
    bottom = window.toolbar.height() - 1 - field.geometry().bottom()
    assert top >= 10
    assert abs(top - bottom) <= 1
    for part in (
        field.scope_button,
        field.line_edit,
        field.counter_label,
        field.clear_button,
    ):
        assert field.rect().contains(part.geometry())
