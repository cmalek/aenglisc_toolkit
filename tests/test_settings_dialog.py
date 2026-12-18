"""Unit tests for SettingsDialog."""

import inspect
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtCore import QRect, QSettings, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QToolButton

import oeapp.ui.dialogs.settings as settings_module
from oeapp.services.backup_interval import IntervalUnit
from oeapp.ui.dialogs.settings import SettingsDialog
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import apply_theme, migrate_theme_setting, theme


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
        [
            ("nord", "dark"),
            ("modern_light", "light"),
            ("bogus", "system"),
            ("dim", "dim"),
        ],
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
        assert list(d.theme_control.buttons) == ["dark", "dim", "light", "system"]
        labels = [b.text() for b in d.theme_control.buttons.values()]
        assert labels == ["Dark", "Dim", "Light", "System"]

    def test_help_text(self, mock_main_window, qapp):
        d = SettingsDialog(mock_main_window)
        d.build()
        texts = [lbl.text() for lbl in d.dialog.findChildren(QLabel, "setting_help")]
        assert "Dim sits between Dark and Light. Applies to every window." in texts

    def test_choosing_dim_applies_live_and_saves(self, opened):
        opened.theme_control.buttons["dim"].click()
        assert theme().setting == "dim"
        opened.save_button.click()
        assert opened.settings.value("theme/name") == "dim"

    def test_cancel_restores_dim(self, mock_main_window, qapp):
        QSettings().setValue("theme/name", "dim")
        apply_theme("dim")
        d = SettingsDialog(mock_main_window)
        d.build()
        d.dialog.show()
        qapp.processEvents()
        d.theme_control.buttons["light"].click()
        assert theme().setting == "light"
        d.cancel_button.click()
        qapp.processEvents()
        assert theme().setting == "dim"
        QSettings().remove("theme/name")

    def test_dim_persists_across_restart(self, opened):
        opened.theme_control.buttons["dim"].click()
        opened.save_button.click()
        assert migrate_theme_setting(QSettings()) == "dim"
        assert apply_theme("dim") == "dim"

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


NORMAL_INTERVAL_HELP = "Projects are backed up automatically in the background."
NORMAL_BACKUPS_HELP = "When the limit is reached, the oldest backup is deleted."


@pytest.fixture
def backup_settings(qapp):
    """Clear backup keys around a test."""
    keys = ("backup/num_backups", "backup/interval_minutes")
    s = QSettings()
    for k in keys:
        s.remove(k)
    yield s
    for k in keys:
        s.remove(k)


def build_with(mock_main_window, backups=None, minutes=None):
    s = QSettings()
    if backups is not None:
        s.setValue("backup/num_backups", backups)
    if minutes is not None:
        s.setValue("backup/interval_minutes", minutes)
    d = SettingsDialog(mock_main_window)
    d.build()
    return d


class TestBackupsLoad:
    def test_unset_defaults(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        assert d.interval_stepper.value() == 12
        assert d._unit == IntervalUnit.HOURS
        assert d.num_backups_stepper.value() == 5

    def test_stored_values(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window, minutes=90)
        assert (d.interval_stepper.value(), d._unit) == (90, IntervalUnit.MINUTES)
        d = build_with(mock_main_window, minutes=1440)
        assert (d.interval_stepper.value(), d._unit) == (24, IntervalUnit.HOURS)
        assert d.unit_button.text().startswith("hours")

    def test_ranges(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        sp = d.num_backups_stepper.spin
        assert (sp.minimum(), sp.maximum()) == (1, 25)
        sp = d.interval_stepper.spin
        assert (sp.minimum(), sp.maximum()) == (1, 24)
        d._on_unit_chosen(IntervalUnit.MINUTES)
        assert (sp.minimum(), sp.maximum()) == (30, 1440)

    def test_unit_button_shape(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        assert isinstance(d.unit_button, QToolButton)
        assert d.unit_button.property("variant") == "sort"
        assert d.unit_button.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup
        assert all(a.isCheckable() for a in d.unit_actions.values())

    def test_show_folder_button(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        b = d.show_folder_button
        assert b.text() == "Show backups folder"
        assert b.property("variant") == "link"
        assert b.autoDefault() is False


class TestHoursAvailability:
    def test_hours_item_disabled_for_90_minutes(
        self, mock_main_window, backup_settings
    ):
        assert (
            not build_with(mock_main_window, minutes=90)
            .unit_actions[IntervalUnit.HOURS]
            .isEnabled()
        )
        assert (
            build_with(mock_main_window, minutes=720)
            .unit_actions[IntervalUnit.HOURS]
            .isEnabled()
        )

    def test_hours_unavailable_explained(self, mock_main_window, backup_settings):
        reason = (
            "Hours is unavailable because 90 minutes is not a whole number of hours."
        )
        d = build_with(mock_main_window, minutes=90)
        assert d.interval_row.help_label.text() == reason
        assert d.unit_actions[IntervalUnit.HOURS].toolTip() == reason
        d.interval_stepper.set_value(120)
        assert d.unit_actions[IntervalUnit.HOURS].isEnabled()
        assert d.interval_row.help_label.text() == NORMAL_INTERVAL_HELP
        d = build_with(mock_main_window, minutes=720)
        assert d.interval_row.help_label.text() == NORMAL_INTERVAL_HELP

    def test_over_range_sentence_wins(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window, minutes=10)
        assert (
            d.interval_row.help_label.text()
            == "Currently 10 minutes; the limit is 30 minutes."
        )

    def test_unit_switch_keeps_minutes(self, mock_main_window, backup_settings):
        backup_settings.setValue("backup/interval_minutes", 720)
        d = build_with(mock_main_window)
        d._on_unit_chosen(IntervalUnit.MINUTES)
        assert d.interval_stepper.value() == 720
        assert d._interval_minutes == 720
        d._on_unit_chosen(IntervalUnit.HOURS)
        assert d.interval_stepper.value() == 12
        # Sentinel: Save must not write the interval, so unit switching never
        # marks it dirty and the sentinel survives.
        backup_settings.setValue("backup/interval_minutes", 999)
        d.save_settings()
        assert int(backup_settings.value("backup/interval_minutes")) == 999


class TestBackupsSave:
    def test_save_writes_minutes(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window, minutes=720)
        d.interval_stepper.plus.click()
        d.interval_stepper.plus.click()
        d.save_settings()
        assert int(backup_settings.value("backup/interval_minutes")) == 840

    def test_untouched_over_range_not_rewritten(
        self, mock_main_window, backup_settings
    ):
        d = build_with(mock_main_window, backups=50, minutes=10)
        assert d.num_backups_stepper.value() == 25
        assert d.interval_stepper.value() == 30
        assert d.backups_row.help_label.text() == "Currently 50; the limit is 25."
        assert (
            d.interval_row.help_label.text()
            == "Currently 10 minutes; the limit is 30 minutes."
        )
        d.save_settings()
        assert int(backup_settings.value("backup/num_backups")) == 50
        assert int(backup_settings.value("backup/interval_minutes")) == 10

    @pytest.mark.parametrize(("backups", "minutes"), [(50, 10), (50, 1500)])
    def test_focus_traffic_and_mouse_save_keep_legacy_values(
        self, mock_main_window, backup_settings, backups, minutes
    ):
        d = build_with(mock_main_window, backups=backups, minutes=minutes)
        d.dialog.show()
        interval_spin = d.interval_stepper.spin
        backups_spin = d.num_backups_stepper.spin
        interval_spin.setFocus()
        QTest.qWait(10)
        backups_spin.setFocus()
        QTest.qWait(10)
        QTest.keyClick(backups_spin, Qt.Key.Key_Tab)
        QTest.mouseClick(d.save_button, Qt.MouseButton.LeftButton)
        assert d._dirty == set()
        assert int(backup_settings.value("backup/num_backups")) == backups
        assert int(backup_settings.value("backup/interval_minutes")) == minutes

    def test_mouse_save_commits_typed_value(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        d.dialog.show()
        spin = d.num_backups_stepper.spin
        spin.setFocus()
        QTest.qWait(10)
        spin.lineEdit().selectAll()
        QTest.keyClicks(spin.lineEdit(), "3")
        QTest.mouseClick(d.save_button, Qt.MouseButton.LeftButton)
        assert int(backup_settings.value("backup/num_backups")) == 3

    def test_unit_menu_tooltips_visible(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        assert d.unit_button.menu().toolTipsVisible()

    def test_interval_above_max_shows_minutes(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window, minutes=1500)
        assert d._unit == IntervalUnit.MINUTES
        assert d.interval_stepper.value() == 1440
        assert (
            d.interval_row.help_label.text()
            == "Currently 1500 minutes; the limit is 1440 minutes."
        )

    def test_edited_over_range_value_is_clamped(
        self, mock_main_window, backup_settings
    ):
        d = build_with(mock_main_window, backups=50, minutes=10)
        d.num_backups_stepper.minus.click()
        assert d.num_backups_stepper.value() == 24
        assert d.backups_row.help_label.text() == NORMAL_BACKUPS_HELP
        d.save_settings()
        assert int(backup_settings.value("backup/num_backups")) == 24
        assert int(backup_settings.value("backup/interval_minutes")) == 10

    def test_enter_saves_typed_value(self, mock_main_window, qapp, backup_settings):
        d = build_with(mock_main_window)
        d.dialog.show()
        spin = d.num_backups_stepper.spin
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, "12")
        QTest.keyClick(spin, Qt.Key.Key_Return)
        assert d.dialog.result() == QDialog.DialogCode.Accepted
        assert int(backup_settings.value("backup/num_backups")) == 12

    def test_enter_with_out_of_range_text_clamps(
        self, mock_main_window, qapp, backup_settings
    ):
        d = build_with(mock_main_window)
        d.dialog.show()
        spin = d.num_backups_stepper.spin
        spin.setFocus()
        spin.lineEdit().setText("99")
        QTest.keyClick(spin, Qt.Key.Key_Return)
        assert int(backup_settings.value("backup/num_backups")) == 25

    def test_save_commits_pending_typed_value(
        self, mock_main_window, qapp, backup_settings
    ):
        d = build_with(mock_main_window)
        d.dialog.show()
        spin = d.num_backups_stepper.spin
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, "7")
        d.save_button.click()
        assert int(backup_settings.value("backup/num_backups")) == 7

    def test_cancel_discards_backup_changes(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window, backups=5, minutes=720)
        d.num_backups_stepper.plus.click()
        d.interval_stepper.plus.click()
        d.cancel_button.click()
        assert int(backup_settings.value("backup/num_backups")) == 5
        assert int(backup_settings.value("backup/interval_minutes")) == 720


class TestBackupsFolder:
    def test_show_folder_creates_and_opens(
        self, mock_main_window, backup_settings, tmp_path
    ):
        d = build_with(mock_main_window)
        target = tmp_path / "backups"
        with (
            patch.object(SettingsDialog, "_backup_dir", return_value=target),
            patch("oeapp.ui.dialogs.settings.QDesktopServices.openUrl") as opener,
        ):
            d.show_folder_button.click()
        assert target.is_dir()
        opener.assert_called_once()
        url = opener.call_args.args[0]
        assert isinstance(url, QUrl)
        assert url == QUrl.fromLocalFile(str(target))


class TestBackupsLayout:
    def test_section_gaps(self, mock_main_window, backup_settings):
        d = build_with(mock_main_window)
        items = [d.body.itemAt(i) for i in range(d.body.count())]
        idx = next(
            i
            for i, it in enumerate(items)
            if it.widget() is not None
            and it.widget().objectName() == "prefs_section"
            and it.widget().text() == "Backups"
        )
        assert items[idx - 1].spacerItem().sizeHint().height() == 22
        assert items[1].spacerItem().sizeHint().height() == 18


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_stepper_numbers_have_room(mock_main_window, qapp, mode):
    """The stepper line edit is wide enough to show a four-digit number."""
    from PySide6.QtGui import QFontMetrics

    apply_theme(mode)
    d = SettingsDialog(mock_main_window)
    d.build()
    d.dialog.show()
    qapp.processEvents()
    try:
        for stepper in (d.interval_stepper, d.num_backups_stepper):
            edit = stepper.spin.lineEdit()
            need = QFontMetrics(edit.font()).horizontalAdvance("1440")
            assert edit.width() >= need
            assert stepper.width() >= need + 2 * 34
    finally:
        d.dialog.close()
        qapp.processEvents()
