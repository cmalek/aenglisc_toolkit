"""Unit tests for Menus."""

from unittest.mock import MagicMock

import pytest
from oeapp.db import get_runtime_session
from oeapp.help.topics import HELP_TOPICS
from oeapp.ui.menus import (
    FileMenu,
    HelpMenu,
    MainMenu,
    PreferencesMenu,
    ProjectMenu,
    ToolsMenu,
    ViewMenu,
)
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenu


@pytest.fixture(autouse=True)
def _cleanup_mock_window(mock_main_window):
    """Ensure menu test windows are cleaned up between tests."""
    yield
    mock_main_window.close()
    mock_main_window.deleteLater()


def _non_separator_action_texts(menu: QMenu) -> list[str]:
    """
    Return visible action text values, excluding separators.

    Args:
        menu: Menu instance under inspection.

    Returns:
        List of non-empty action text values.

    """
    return [action.text() for action in menu.actions() if not action.isSeparator()]


class TestMainMenu:
    """Test cases for MainMenu."""

    def test_main_menu_initializes(self, db_session, mock_main_window, qapp):
        """Test MainMenu initializes correctly."""
        menu = MainMenu(mock_main_window)

        assert menu.main_window == mock_main_window
        assert menu.menu is not None

    def test_main_menu_adds_menu(self, db_session, mock_main_window, qapp):
        """Test MainMenu adds menu to menu bar."""
        menu = MainMenu(mock_main_window)

        test_menu = menu.add_menu("Test Menu")

        assert isinstance(test_menu, QMenu)
        assert test_menu.title() == "Test Menu"

    def test_main_menu_builds(self, db_session, mock_main_window, qapp):
        """Test MainMenu builds all menus."""
        menu = MainMenu(mock_main_window)

        menu.build()

        # Should have file_menu reference
        assert menu.file_menu is not None


class TestFileMenu:
    """Test cases for FileMenu."""

    def test_file_menu_initializes(self, db_session, mock_main_window, qapp):
        """Test FileMenu initializes correctly."""
        main_menu = MainMenu(mock_main_window)

        file_menu = FileMenu(main_menu, mock_main_window)

        assert file_menu.main_window == mock_main_window
        assert file_menu.main_menu == main_menu
        assert file_menu.file_menu is not None

    def test_file_menu_has_actions(self, db_session, mock_main_window, qapp):
        """Test FileMenu has expected actions."""
        main_menu = MainMenu(mock_main_window)

        file_menu = FileMenu(main_menu, mock_main_window)

        # Check that menu has actions (exact count may vary)
        actions = file_menu.file_menu.actions()
        assert len(actions) > 0


class TestProjectMenu:
    """Test cases for ProjectMenu."""

    def test_project_menu_creates_menu(self, db_session, mock_main_window, qapp):
        """Test ProjectMenu creates menu."""
        main_menu = MainMenu(mock_main_window)

        # ProjectMenu creates menu when instantiated
        project_menu = ProjectMenu(main_menu, mock_main_window)

        # Should not raise error
        assert project_menu is not None

    def test_project_menu_has_edit_project_action(
        self, db_session, mock_main_window, qapp
    ):
        """Test ProjectMenu has Edit Project action."""
        main_menu = MainMenu(mock_main_window)
        project_menu = ProjectMenu(main_menu, mock_main_window)

        actions = project_menu.project_menu.actions()
        texts = [a.text() for a in actions]
        assert "&Edit Project..." in texts

    def test_project_menu_export_submenu_items(
        self, db_session, mock_main_window, qapp
    ):
        """Project menu should expose an Export submenu with three items."""
        main_menu = MainMenu(mock_main_window)
        project_menu = ProjectMenu(main_menu, mock_main_window)
        texts = [
            a.text() for a in project_menu.project_menu.actions() if not a.isSeparator()
        ]
        assert "&Export..." not in texts
        assert "&Export" in texts
        child_texts = [a.text() for a in project_menu.export_submenu.actions()]
        assert child_texts == ["&Project file...", "&Old English...", "&Translation..."]

    def test_reading_export_disabled_without_sentences(
        self, db_session, mock_main_window, qapp
    ):
        """Reading-text export actions should reflect sentence/translation state."""
        session = get_runtime_session()
        from oeapp.models.project import Project

        from tests.conftest import create_test_project

        main_menu = MainMenu(mock_main_window)
        project_menu = ProjectMenu(main_menu, mock_main_window)
        empty = create_test_project(db_session, name="EmptyMenu", text="")
        project_menu.update_reading_export_enabled(empty)
        assert not project_menu.export_old_english_action.isEnabled()
        assert not project_menu.export_translation_action.isEnabled()

        filled = Project.create(name="FilledMenu", text="Hwæt.", session=session)
        project_menu.update_reading_export_enabled(filled)
        assert project_menu.export_old_english_action.isEnabled()
        assert not project_menu.export_translation_action.isEnabled()
        filled.sentences[0].text_modern = "Lo."
        db_session.commit()
        project_menu.update_reading_export_enabled(filled)
        assert project_menu.export_translation_action.isEnabled()


class TestToolsMenu:
    """Test cases for ToolsMenu."""

    def test_tools_menu_creates_menu(self, db_session, mock_main_window, qapp):
        """Test ToolsMenu creates menu."""
        main_menu = MainMenu(mock_main_window)

        # ToolsMenu creates menu when instantiated
        tools_menu = ToolsMenu(main_menu, mock_main_window)

        # Should not raise error
        assert tools_menu is not None


class TestHelpMenu:
    """Test cases for HelpMenu."""

    def test_help_menu_creates_menu(self, db_session, mock_main_window, qapp):
        """Test HelpMenu creates menu."""
        main_menu = MainMenu(mock_main_window)

        # HelpMenu creates menu when instantiated
        help_menu = HelpMenu(main_menu, mock_main_window)

        # Should not raise error
        assert help_menu is not None

    def test_help_menu_adds_topic_actions_on_macos(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """Help menu should include topic actions on macOS."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "darwin")
        main_menu = MainMenu(mock_main_window)
        help_menu = HelpMenu(main_menu, mock_main_window)
        action_texts = _non_separator_action_texts(help_menu.help_menu)

        assert "&Help" in action_texts
        for topic in HELP_TOPICS:
            assert topic.title in action_texts

    def test_help_menu_topic_action_opens_requested_topic(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """Selecting a macOS topic action should open that help topic."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "darwin")
        main_menu = MainMenu(mock_main_window)
        help_menu = HelpMenu(main_menu, mock_main_window)

        topic_action = next(
            action
            for action in help_menu.help_menu.actions()
            if action.text() == "Keybindings"
        )
        topic_action.trigger()

        mock_main_window.show_help.assert_any_call(topic="Keybindings")

    def test_help_menu_does_not_add_topic_actions_off_macos(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """Help menu should not include topic actions on non-macOS platforms."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "win32")
        main_menu = MainMenu(mock_main_window)
        help_menu = HelpMenu(main_menu, mock_main_window)
        action_texts = _non_separator_action_texts(help_menu.help_menu)
        topic_titles = {topic.title for topic in HELP_TOPICS}

        assert "&Help" in action_texts
        assert topic_titles.isdisjoint(action_texts)

    def test_help_topic_actions_use_no_role_on_macos(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """Help topic actions should avoid macOS text heuristics."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "darwin")
        monkeypatch.setattr("oeapp.ui.menus._is_offscreen_qt_platform", lambda: False)
        main_menu = MainMenu(mock_main_window)
        help_menu = HelpMenu(main_menu, mock_main_window)

        topic_action_texts = {topic.title for topic in HELP_TOPICS}
        for action in help_menu.help_menu.actions():
            if action.text() in topic_action_texts:
                assert action.menuRole() == QAction.MenuRole.NoRole

    def test_help_settings_topic_still_opens_help_topic_on_macos(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """The Settings help topic should still open help, not preferences."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "darwin")
        main_menu = MainMenu(mock_main_window)
        help_menu = HelpMenu(main_menu, mock_main_window)

        settings_topic_action = next(
            action
            for action in help_menu.help_menu.actions()
            if action.text() == "Settings"
        )
        settings_topic_action.trigger()

        mock_main_window.show_help.assert_any_call(topic="Settings")
        mock_main_window.show_settings_dialog.assert_not_called()


class TestPreferencesMenu:
    """Test cases for PreferencesMenu."""

    def test_preferences_menu_creates_menu(self, db_session, mock_main_window, qapp):
        """Test PreferencesMenu creates menu."""
        main_menu = MainMenu(mock_main_window)
        # FileMenu must be created first
        FileMenu(main_menu, mock_main_window)

        # PreferencesMenu creates menu when instantiated
        preferences_menu = PreferencesMenu(main_menu, mock_main_window)

        # Should not raise error
        assert preferences_menu is not None

    def test_preferences_action_uses_preferences_role_on_macos(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """MacOS preferences action should use PreferencesRole and open settings."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "darwin")
        monkeypatch.setattr("oeapp.ui.menus._is_offscreen_qt_platform", lambda: False)
        main_menu = MainMenu(mock_main_window)
        FileMenu(main_menu, mock_main_window)
        PreferencesMenu(main_menu, mock_main_window)

        preferences_action = next(
            action
            for action in main_menu.file_menu.actions()
            if action.text() == "&Preferences..."
        )
        assert preferences_action.menuRole() == QAction.MenuRole.PreferencesRole

        preferences_action.trigger()
        mock_main_window.show_settings_dialog.assert_called_once()

    def test_preferences_menu_non_macos_branch_creates_settings_action(
        self, db_session, mock_main_window, qapp, monkeypatch
    ):
        """Windows/Linux preferences entry should exist and open settings."""
        monkeypatch.setattr("oeapp.ui.menus.sys.platform", "win32")
        main_menu = MainMenu(mock_main_window)
        FileMenu(main_menu, mock_main_window)
        PreferencesMenu(main_menu, mock_main_window)

        settings_action = next(
            action
            for action in main_menu.file_menu.actions()
            if action.text() == "&Settings..."
        )
        settings_action.trigger()
        mock_main_window.show_settings_dialog.assert_called_once()


class TestViewMenu:
    """Test cases for ViewMenu."""

    def test_view_menu_lists_reset_layout(self, db_session, mock_main_window, qapp):
        """The View menu offers Reset Layout."""
        mock_main_window.window_state = MagicMock()
        main_menu = MainMenu(mock_main_window)

        view_menu = ViewMenu(main_menu, mock_main_window)

        assert _non_separator_action_texts(view_menu.view_menu) == [
            "Word Details",
            "Clear &Highlighting",
            "&Reset Layout",
        ]

    def test_clear_highlighting_follows_the_separator(
        self, db_session, mock_main_window, qapp
    ):
        """Clear Highlighting sits after the separator, before Reset Layout."""
        mock_main_window.window_state = MagicMock()
        view_menu = ViewMenu(MainMenu(mock_main_window), mock_main_window)

        actions = view_menu.view_menu.actions()
        index = actions.index(view_menu.clear_highlighting_action)
        assert actions[index - 1].isSeparator()
        assert actions[index + 1] is view_menu.reset_layout_action
        assert view_menu.clear_highlighting_action.isEnabled()
        assert view_menu.clear_highlighting_action.shortcut().isEmpty()

    def test_clear_highlighting_calls_project_ui(
        self, db_session, mock_main_window, qapp
    ):
        """The action is bound lazily: project_ui may appear after the menu."""
        mock_main_window.window_state = MagicMock()
        view_menu = ViewMenu(MainMenu(mock_main_window), mock_main_window)
        mock_main_window.project_ui = MagicMock()

        view_menu.clear_highlighting_action.trigger()

        mock_main_window.project_ui.clear_highlighting.assert_called_once_with()

    def test_view_menu_toggle_is_the_docks_action(
        self, db_session, mock_main_window, qapp
    ):
        """The first entry is the dock's own toggle, so Qt keeps it in sync."""
        mock_main_window.window_state = MagicMock()
        view_menu = ViewMenu(MainMenu(mock_main_window), mock_main_window)

        assert (
            view_menu.view_menu.actions()[0]
            is mock_main_window.token_details_dock.toggleViewAction()
        )

    def test_toggle_action_has_shortcut(self, db_session, mock_main_window, qapp):
        """Ctrl+Shift+D shows and hides the details dock."""
        mock_main_window.window_state = MagicMock()
        view_menu = ViewMenu(MainMenu(mock_main_window), mock_main_window)

        assert view_menu.details_action.shortcut() == QKeySequence("Ctrl+Shift+D")

    def test_toggle_action_checks_follow_dock(self, db_session, mock_main_window, qapp):
        """The toggle is checked while the dock is visible."""
        mock_main_window.window_state = MagicMock()
        view_menu = ViewMenu(MainMenu(mock_main_window), mock_main_window)
        mock_main_window.show()
        dock = mock_main_window.token_details_dock

        dock.show()
        assert view_menu.details_action.isChecked()
        dock.hide()
        assert not view_menu.details_action.isChecked()

    def test_reset_layout_calls_store(self, db_session, mock_main_window, qapp):
        """Choosing Reset Layout resets the saved window state."""
        mock_main_window.window_state = MagicMock()
        main_menu = MainMenu(mock_main_window)
        view_menu = ViewMenu(main_menu, mock_main_window)

        view_menu.reset_layout_action.trigger()

        mock_main_window.window_state.reset.assert_called_once_with()

    def test_view_menu_sits_between_edit_and_project(
        self, db_session, mock_main_window, qapp
    ):
        """View comes right after Edit and before Project."""
        mock_main_window.window_state = MagicMock()
        menu = MainMenu(mock_main_window)

        menu.build()

        titles = [
            a.text().replace("&", "") for a in mock_main_window.menuBar().actions()
        ]
        assert titles[:6] == ["File", "Edit", "Sentence", "View", "Go", "Project"]


def test_view_menu_clear_highlighting_clears_the_store(loaded_window):
    from oeapp.ui.highlight_categories import HighlightMode

    action = loaded_window.main_menu.view_menu_obj.clear_highlighting_action
    assert "Clear" in action.text() and "ighlighting" in action.text()
    store = loaded_window.project_ui.highlight_store
    sentence_id = loaded_window.sentence_cards[0].sentence.id
    store.set_mode(sentence_id, HighlightMode.POS)
    action.trigger()
    assert store.mode(sentence_id) is HighlightMode.NONE
