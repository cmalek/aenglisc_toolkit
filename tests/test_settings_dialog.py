"""Unit tests for SettingsDialog."""

import inspect
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPushButton

import oeapp.ui.dialogs.settings as settings_module
from oeapp.ui.dialogs.settings import SettingsDialog
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import apply_theme, theme


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    """Keep theme previews from leaking into later tests."""
    yield
    apply_theme("dark")


@pytest.fixture
def opened(mock_main_window, qapp):
    """Build and show a dialog opened with stored ``dark``."""
    QSettings().setValue("theme/name", "dark")
    apply_theme("dark")
    d = SettingsDialog(mock_main_window)
    d.build()
    d.dialog.show()
    qapp.processEvents()
    yield d
    d.dialog.close()
    qapp.processEvents()
    QSettings().remove("theme/name")
    apply_theme("dark")


class TestSettingsDialog:
    def test_settings_dialog_initializes(self, db_session, mock_main_window, qapp):
        dialog = SettingsDialog(mock_main_window)
        assert dialog.main_window == mock_main_window

    def test_settings_dialog_builds(self, db_session, mock_main_window, qapp):
        dialog = SettingsDialog(mock_main_window)
        dialog.build()
        assert dialog.dialog.windowTitle() == "Preferences"
        assert dialog.dialog.objectName() == "preferences_dialog"

    def test_construction_does_not_build(self, mock_main_window, qapp):
        assert not hasattr(SettingsDialog(mock_main_window), "dialog")

    def test_no_message_boxes(self):
        source = Path(settings_module.__file__).read_text(encoding="utf-8")
        assert "QMessageBox" not in source


class TestThemeControl:
    @pytest.mark.parametrize(
        ("stored", "want"),
        [("nord", "dark"), ("modern_light", "light"), ("bogus", "system")],
    )
    def test_stored_maps_to_segment(self, mock_main_window, qapp, stored, want):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", stored)
        d.build()
        assert d.theme_control.value() == want
        d.settings.remove("theme/name")

    def test_unset_is_system(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.remove("theme/name")
        d.build()
        assert d.theme_control.value() == "system"

    def test_options_in_order(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.build()
        assert list(d.theme_control.buttons) == ["dark", "light", "system"]
        labels = [b.text() for b in d.theme_control.buttons.values()]
        assert labels == ["Dark", "Light", "System"]

    def test_no_theme_apply_on_open(self, mock_main_window, qapp):
        with patch("oeapp.ui.dialogs.settings.apply_theme") as mock_apply:
            d = SettingsDialog(mock_main_window)
            d.build()
            d.dialog.show()
            qapp.processEvents()
        mock_apply.assert_not_called()
        d.dialog.close()


class TestLivePreview:
    def test_choosing_a_segment_applies_theme_live(self, opened):
        with patch("oeapp.ui.dialogs.settings.apply_theme") as mock_apply:
            opened.theme_control.buttons["light"].click()
        mock_apply.assert_called_once_with("light")

    def test_cancel_reverts_preview(self, opened, qapp):
        opened.theme_control.buttons["light"].click()
        assert theme().setting == "light"
        opened.cancel_button.click()
        qapp.processEvents()
        assert theme().setting == "dark"
        assert opened.settings.value("theme/name") == "dark"

    def test_escape_reverts_preview(self, opened, qapp):
        opened.theme_control.buttons["light"].click()
        QTest.keyClick(opened.dialog, Qt.Key.Key_Escape)
        qapp.processEvents()
        assert theme().setting == "dark"

    def test_close_button_reverts_preview(self, opened, qapp):
        opened.theme_control.buttons["light"].click()
        opened.dialog.close()
        qapp.processEvents()
        assert theme().setting == "dark"

    def test_revert_uses_opening_theme_even_if_legacy(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "nord")
        apply_theme("nord")
        d.build()
        d.dialog.show()
        d.theme_control.buttons["light"].click()
        d.cancel_button.click()
        qapp.processEvents()
        assert theme().setting == "dark"
        d.settings.remove("theme/name")

    def test_cancel_without_change_does_not_reapply(self, opened, qapp):
        with patch("oeapp.ui.dialogs.settings.apply_theme") as mock_apply:
            opened.cancel_button.click()
            qapp.processEvents()
        mock_apply.assert_not_called()

    def test_save_keeps_preview(self, opened, qapp):
        opened.theme_control.buttons["light"].click()
        opened.save_button.click()
        qapp.processEvents()
        assert opened.settings.value("theme/name") == "light"
        assert theme().setting == "light"

    def test_save_writes_theme_only_when_changed(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.settings.setValue("theme/name", "nord")
        d.build()
        d.save_settings()
        assert d.settings.value("theme/name") == "nord"
        d2 = SettingsDialog(mock_main_window)
        d2.build()
        d2.theme_control.buttons["light"].click()
        d2.save_settings()
        assert d2.settings.value("theme/name") == "light"
        d2.settings.remove("theme/name")
        apply_theme("dark")

    def test_fonts_survive_theme_preview(self, opened, qapp):
        def sizes():
            section = opened.dialog.findChild(QLabel, "prefs_section")
            row = opened.dialog.findChild(QLabel, "setting_help").parent().label
            return [
                (w.font().pointSizeF(), w.font().pixelSize())
                for w in (section, row, opened.save_button)
            ]

        before = sizes()
        opened.theme_control.buttons["light"].click()
        qapp.processEvents()
        assert sizes() == before

    def test_theme_preview_reaches_other_windows(self):
        from oeapp.ui import main_window as mw  # noqa: PLC0415
        from oeapp.ui.full_translation_window import (  # noqa: PLC0415
            FullTranslationWindow,
        )
        from oeapp.ui.mixins import ThemedWidgetMixin  # noqa: PLC0415

        src = inspect.getsource(mw.MainWindow)
        assert "theme().changed.connect(self._on_theme_changed)" in src
        assert "self._help_dialog.refresh_theme()" in src
        assert issubclass(FullTranslationWindow, ThemedWidgetMixin)


class TestLayout:
    def test_footer_buttons_are_36_high(self, opened):
        assert opened.save_button.height() == 36
        assert opened.cancel_button.height() == 36
        assert opened.save_button.property("variant") == "primary"
        assert opened.cancel_button.property("variant") == "secondary"

    def test_title_gap_is_18(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.build()
        assert d.body.itemAt(0).widget() is d.title_label
        assert d.body.itemAt(1).spacerItem().sizeHint().height() == 18
        assert d.body.itemAt(2).widget().objectName() == "prefs_section"

    def test_only_save_is_default(self, opened):
        assert opened.save_button.isDefault()
        for button in opened.dialog.findChildren(QPushButton):
            if button is not opened.save_button:
                assert button.autoDefault() is False

    def test_footer_frame_name(self, opened):
        assert opened.cancel_button.parent().objectName() == "prefs_footer"

    def test_small_screen_bounds_size(self, mock_main_window, qapp):
        area = QRect(0, 0, 500, 400)
        with patch.object(
            ScreenFit, "for_widget", classmethod(lambda cls, w: ScreenFit(area))
        ):
            d = SettingsDialog(mock_main_window)
            d.build()
        assert d.dialog.width() <= 500
        assert d.dialog.height() <= 400
        assert d.dialog.minimumWidth() <= 500
        assert d.dialog.minimumHeight() <= 400

    def test_large_screen_size(self, mock_main_window, qapp):
        area = QRect(0, 0, 3000, 2000)
        with patch.object(
            ScreenFit, "for_widget", classmethod(lambda cls, w: ScreenFit(area))
        ):
            d = SettingsDialog(mock_main_window)
            d.build()
        assert (d.dialog.width(), d.dialog.height()) == (560, 500)
