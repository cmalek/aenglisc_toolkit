"""Unit tests for SettingsDialog."""

from pathlib import Path
from unittest.mock import patch

import oeapp.ui.dialogs.settings as settings_module
from oeapp.ui.dialogs.settings import SettingsDialog

from tests.conftest import MockMainWindow

class TestSettingsDialog:
    """Test cases for SettingsDialog."""

    def test_settings_dialog_initializes(self, db_session, mock_main_window, qapp):
        """Test SettingsDialog initializes correctly."""

        dialog = SettingsDialog(mock_main_window)

        assert dialog.main_window == mock_main_window

    def test_settings_dialog_builds(self, db_session, mock_main_window, qapp):
        """Test SettingsDialog builds correctly."""

        dialog = SettingsDialog(mock_main_window)
        dialog.build()

        assert dialog.dialog is not None
        assert dialog.dialog.windowTitle() == "Preferences"  # Actual title is "Preferences"


class TestSettingsDialogThemeSwitching:
    """Test cases for live theme switching."""

    def test_theme_change_applies_theme_immediately(
        self, db_session, mock_main_window, qapp
    ):
        """Changing the theme applies it live, without requiring a restart."""
        dialog = SettingsDialog(mock_main_window)
        dialog.build()
        dialog.settings.setValue("theme/name", "dark")
        dialog.theme_combo.setCurrentText("light")

        with patch("oeapp.ui.dialogs.settings.apply_theme") as mock_apply:
            dialog._on_theme_changed()

        mock_apply.assert_called_once_with("light")

    def test_settings_module_no_longer_uses_message_boxes(
        self, db_session, mock_main_window, qapp
    ):
        """The obsolete 'quit and restart' message box is not shown."""
        dialog = SettingsDialog(mock_main_window)
        dialog.build()
        dialog.theme_combo.setCurrentText("light")

        source = Path(settings_module.__file__).read_text(encoding="utf-8")
        assert "QMessageBox" not in source

        with patch("oeapp.ui.dialogs.settings.apply_theme"):
            dialog._on_theme_changed()


class TestSettingsDialogSystemOption:
    """The theme combo offers System, Light and Dark and maps legacy values."""

    @staticmethod
    def _items(dialog):
        return [
            dialog.theme_combo.itemText(i) for i in range(dialog.theme_combo.count())
        ]

    def test_combo_offers_system_light_dark_and_maps_nord(
        self, mock_main_window, qapp
    ):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "nord")
        d.build()
        assert self._items(d) == ["system", "light", "dark"]
        assert d.theme_combo.currentText() == "dark"

    def test_combo_maps_modern_light_to_light(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "modern_light")
        d.build()
        assert d.theme_combo.currentText() == "light"

    def test_combo_maps_garbage_to_system(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "bogus")
        d.build()
        assert d.theme_combo.currentText() == "system"

    def test_combo_defaults_to_system_when_unset(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.remove("theme/name")
        d.build()
        assert d.theme_combo.currentText() == "system"

    def test_save_stores_system(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.build()
        d.theme_combo.setCurrentText("system")
        with patch("oeapp.ui.dialogs.settings.apply_theme"):
            d.save_settings()
        assert d.settings.value("theme/name") == "system"

    def test_save_from_legacy_value_schedules_apply(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "nord")
        d.build()
        d.theme_combo.setCurrentText("light")
        with patch("oeapp.ui.dialogs.settings.QTimer.singleShot") as shot:
            d.save_settings()
        shot.assert_called_once()
        assert d.settings.value("theme/name") == "light"

