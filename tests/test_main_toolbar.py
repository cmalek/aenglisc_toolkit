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


def _long_project(window: MainWindow) -> None:
    long_chapter = "C" * 200
    long_section = "S" * 200
    chapter: Any = SimpleNamespace(
        id=1,
        display_title=long_chapter,
        sections=[SimpleNamespace(id=11, display_title=long_section)],
    )
    window.navigator.set_project([chapter])
    window.navigator.show(1, 11)
    window.breadcrumb.set_project_name("P" * 200)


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
    menu = window.main_menu.window_menu_obj
    with patch.object(type(menu), "_show_full_translation") as handler:
        window.toolbar.full_translation_button.click()
    handler.assert_called_once_with()


def test_fits_at_1280_with_the_details_dock_open(window, qtbot):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    qtbot.wait(50)
    assert window.token_details_dock.isVisible()
    assert window.width() >= 1280 or window.width() == window.minimumWidth()
    bar, field = window.toolbar, window.search_field
    assert field.width() >= SearchField.MIN_WIDTH
    assert bar.sizeHint().width() <= window.centralWidget().width()
    assert all(
        w.geometry().right() <= bar.width()
        for w in (window.breadcrumb, field, bar.full_translation_button)
    )


def test_long_titles_do_not_push_search_below_min_width_at_1280(window, qtbot):
    window.resize(1280, 720)
    window.show()
    window.token_details_dock.show()
    _long_project(window)
    qtbot.wait(50)
    bar, field = window.toolbar, window.search_field
    assert "…" in window.breadcrumb.chapter_button.text()
    assert "…" in window.breadcrumb.section_button.text()
    assert field.width() >= SearchField.MIN_WIDTH
    assert bar.sizeHint().width() <= window.centralWidget().width()
    assert all(
        w.geometry().right() <= bar.width()
        for w in (window.breadcrumb, field, bar.full_translation_button)
    )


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
