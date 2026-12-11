"""Tests for the full translation window's Word details dock."""

import pytest
from oeapp.models.idiom import Idiom
from oeapp.ui.dock_title_bar import DockTitleBar
from oeapp.ui.full_translation import constants
from oeapp.ui.full_translation.details_dock import FullTranslationDetailsDock
from oeapp.ui.main_window import MainWindow
from oeapp.ui.token_details_sidebar import TokenDetailsSidebar
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QMainWindow, QPushButton, QWidget

from tests.conftest import create_test_project


@pytest.fixture
def host(qtbot):
    """A bare main window that hosts the dock."""
    window = QMainWindow()
    qtbot.addWidget(window)
    return window


@pytest.fixture
def dock(host):
    """The dock, added on the right of the host."""
    dock = FullTranslationDetailsDock(host)
    host.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    host.show()
    dock.hide()
    return dock


@pytest.fixture
def tokens(db_session):
    """The tokens of a small project's only sentence."""
    project = create_test_project(db_session, name="Dock", text="Se cyning")
    return project.sentences[0].tokens


def test_open_for_token_shows_the_dock_with_its_details(dock, tokens):
    dock.open_for_token(tokens[0])
    assert dock.isVisible()
    assert dock.sidebar._current_token is tokens[0]
    assert dock.sidebar._current_sentence is tokens[0].sentence


def test_closing_the_dock_keeps_it_closed_until_the_next_open_for_token(dock, tokens):
    dock.open_for_token(tokens[0])
    dock.close()
    assert not dock.isVisible()
    dock.sidebar.render_token(tokens[1], tokens[1].sentence)
    assert not dock.isVisible()
    dock.open_for_token(tokens[1])
    assert dock.isVisible()


def test_show_empty_renders_the_empty_state_and_keeps_the_dock(dock, tokens):
    dock.open_for_token(tokens[0])
    dock.show_empty()
    assert dock.isVisible()
    assert dock.sidebar._current_token is None


def test_dock_uses_dock_title_bar_and_allowed_areas(dock):
    assert dock.objectName() == "full_translation_details_dock"
    assert isinstance(dock.titleBarWidget(), DockTitleBar)
    assert isinstance(dock.sidebar, TokenDetailsSidebar)
    assert dock.widget() is dock.sidebar
    assert dock.allowedAreas() == (
        Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
    )
    for feature in (
        QDockWidget.DockWidgetFeature.DockWidgetClosable,
        QDockWidget.DockWidgetFeature.DockWidgetMovable,
        QDockWidget.DockWidgetFeature.DockWidgetFloatable,
    ):
        assert dock.features() & feature
    assert dock.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
    assert dock.accessibleName() == "Word Details"


def test_toggle_view_action_and_visibility_stay_in_sync(dock, tokens):
    action = dock.toggleViewAction()
    assert action.text() == "Word Details"
    assert not action.isChecked()
    dock.open_for_token(tokens[0])
    assert action.isChecked()
    action.trigger()
    assert not dock.isVisible()
    action.trigger()
    assert dock.isVisible()


def test_dock_has_no_annotation_editing_controls(dock, tokens):
    dock.open_for_token(tokens[0])
    assert not dock.sidebar.edit_button.isVisibleTo(dock)
    assert not dock.sidebar.action_row.isVisibleTo(dock)
    labels = [b.text() for b in dock.findChildren(QPushButton) if b.isVisibleTo(dock)]
    assert not any("Edit annotation" in text for text in labels)


def test_open_for_idiom_shows_the_dock(dock, tokens, db_session):
    sentence = tokens[0].sentence
    idiom = Idiom(
        sentence_id=sentence.id,
        start_token_id=tokens[0].id,
        end_token_id=tokens[1].id,
    )
    db_session.add(idiom)
    db_session.flush()
    dock.open_for_idiom(idiom)
    assert dock.isVisible()
    assert dock.sidebar._current_idiom is idiom


def test_set_default_width_resizes_the_dock(qtbot, qapp):
    host = QMainWindow()
    qtbot.addWidget(host)
    host.setCentralWidget(QWidget())
    dock = FullTranslationDetailsDock(host)
    host.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    dock.set_default_width(400)
    host.resize(1000, 600)
    host.show()
    qapp.processEvents()
    assert dock.width() == 400


def test_sidebar_width_matches_the_main_window():
    assert constants.SIDEBAR_WIDTH == MainWindow.SIDEBAR_WIDTH
