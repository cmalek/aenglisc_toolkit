from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from oeapp.services.backup import BackupService
from oeapp.services.backup_interval import BackupInterval, IntervalUnit
from oeapp.ui.dialogs.preferences_widgets import (
    SegmentedControl,
    SettingRow,
    Stepper,
    section_label,
)
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import (
    SettingValue,
    apply_theme,
    normalize_theme_setting,
    set_style_property,
    theme,
)

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


class SettingsDialog:
    """
    Preferences dialog for backup and theme configuration.

    The theme setting is ``"system"``, ``"light"``, ``"dim"`` or ``"dark"``;
    legacy stored names are mapped on read. Choosing a theme previews it live;
    Cancel, Esc or closing the dialog reverts to the theme at open, and Save
    keeps it.

    Args:
        main_window: Main window.

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 560
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 500
    #: Gap in pixels between the title and the first section
    TITLE_GAP: Final[int] = 18
    #: Gap in pixels above every section after the first
    SECTION_GAP: Final[int] = 22
    #: Help text of the backups-to-keep row
    BACKUPS_HELP: Final[str] = (
        "When the limit is reached, the oldest backup is deleted."
    )
    #: Help text of the interval row
    INTERVAL_HELP: Final[str] = (
        "Projects are backed up automatically in the background."
    )

    def __init__(self, main_window: "MainWindow") -> None:
        """
        Initialize settings dialog.

        Args:
            main_window: Main window.

        """
        #: Main window.
        self.main_window = main_window
        #: Settings.
        self.settings = QSettings()

    def get_int_value(self, key: str, default: int) -> int:
        """
        Get the value of a setting key that has an integer value.

        Args:
            key: Key for the settings value
            default: Default value for the setting

        Returns:
            Value for the setting

        """
        value = cast("int", self.settings.value(key, default, type=int))
        return int(value) if value is not None else default

    def get_str_value(self, key: str, default: str) -> str:
        """
        Get the value of a setting key that has a string value.

        Args:
            key: Key for the settings value
            default: Default value for the setting

        Returns:
            Value for the setting

        """
        value = cast("str", self.settings.value(key, default, type=str))
        return value if value is not None else default

    def build(self) -> None:
        """
        Build the settings dialog.

        Side Effects:
            Captures the theme in effect when the dialog opened, so a
            cancelled preview can be reverted.
        """
        stored = normalize_theme_setting(self.get_str_value("theme/name", "system"))
        #: Theme setting in effect when the dialog opened.
        self._opened_setting: SettingValue = theme().setting or stored
        self.create_layout()
        self._build_title()
        self._build_appearance(stored)
        self._build_backups(self.body)
        self.body.addStretch(1)
        self._build_footer()
        self.dialog.rejected.connect(self._on_rejected)

    def create_layout(self) -> None:
        """
        Create the dialog, its screen-bounded size and its layouts.
        """
        self.dialog = QDialog(self.main_window)
        self.dialog.setObjectName("preferences_dialog")
        self.dialog.setWindowTitle("Preferences")
        fit = ScreenFit.for_widget(self.dialog)
        self.dialog.setMinimumSize(
            fit.bound_minimum(QSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT))
        )
        self.dialog.resize(
            min(self.DIALOG_WIDTH, fit.available.width()),
            min(self.DIALOG_HEIGHT, fit.available.height()),
        )
        #: Outer layout: body above, footer below.
        self.outer = QVBoxLayout(self.dialog)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        #: Padded layout holding the title and the sections.
        self.body = QVBoxLayout()
        self.body.setContentsMargins(24, 20, 24, 0)
        self.body.setSpacing(0)
        self.outer.addLayout(self.body, 1)

    def _build_title(self) -> None:
        """
        Add the dialog title, 18 px below which the first section starts.
        """
        #: Dialog title label.
        self.title_label = QLabel("Preferences", self.dialog)
        self.title_label.setObjectName("prefs_title")
        font = QFont(self.title_label.font())
        font.setPixelSize(18)
        font.setWeight(QFont.Weight.DemiBold)
        self.title_label.setFont(font)
        self.body.addWidget(self.title_label)
        self.body.addSpacing(self.TITLE_GAP)

    def _build_appearance(self, stored: str) -> None:
        """
        Add the APPEARANCE section with the theme control.

        The control's value is set before ``value_changed`` is connected,
        so opening the dialog never applies a theme.

        Args:
            stored: Normalized stored theme setting.

        """
        self.body.addWidget(section_label("Appearance", self.dialog))
        #: Segmented control choosing the theme.
        self.theme_control = SegmentedControl(
            [
                ("dark", "Dark"),
                ("dim", "Dim"),
                ("light", "Light"),
                ("system", "System"),
            ],
            self.dialog,
        )
        self.theme_control.set_value(stored)
        #: Theme value shown when the dialog opened.
        self._initial_theme: str = self.theme_control.value()
        self.theme_control.value_changed.connect(self._on_theme_chosen)
        self.body.addWidget(
            SettingRow(
                "Theme",
                "Dim sits between Dark and Light. Applies to every window.",
                self.theme_control,
                self.dialog,
            )
        )

    def _build_footer(self) -> None:
        """
        Add the footer with right-aligned Cancel and Save buttons.
        """
        footer = QFrame(self.dialog)
        footer.setObjectName("prefs_footer")
        row = QHBoxLayout(footer)
        row.setContentsMargins(20, 12, 20, 12)
        row.setSpacing(8)
        row.addStretch(1)
        font = QFont()
        font.setPointSizeF(13.5)
        #: Cancel button; reverts any theme preview.
        self.cancel_button = QPushButton("Cancel", footer)
        self.cancel_button.setObjectName("prefs_cancel")
        #: Save button; the dialog's default.
        self.save_button = QPushButton("Save", footer)
        self.save_button.setObjectName("prefs_save")
        for button, variant in (
            (self.cancel_button, "secondary"),
            (self.save_button, "primary"),
        ):
            # Font first: a later polish by the stylesheet restores the old font.
            button.setFont(font)
            set_style_property(button, "variant", variant)
            button.setFixedHeight(36)
            button.setAutoDefault(False)
            row.addWidget(button)
        self.save_button.setDefault(True)
        self.cancel_button.clicked.connect(self.dialog.reject)
        self.save_button.clicked.connect(self.save_settings)
        self.outer.addWidget(footer)

    def _build_backups(self, layout: QVBoxLayout) -> None:
        """
        Add the BACKUPS section: interval, count and the folder link.

        Args:
            layout: Layout receiving the section.

        """
        stored_n = self.get_int_value(
            "backup/num_backups", BackupInterval.DEFAULT_BACKUPS
        )
        stored_m = self.get_int_value(
            "backup/interval_minutes", BackupInterval.DEFAULT_MINUTES
        )
        #: Stored backup count when the dialog opened.
        self._stored_num_backups: int = stored_n
        #: Canonical interval in minutes.
        self._interval_minutes: int = stored_m
        #: Unit in which the interval is shown.
        self._unit: IntervalUnit = BackupInterval.unit_for(stored_m)
        #: Settings the user changed.
        self._dirty: set[str] = set()
        #: True while the steppers are updated programmatically.
        self._updating: bool = False
        layout.addSpacing(self.SECTION_GAP)
        layout.addWidget(section_label("Backups", self.dialog))
        low, high = BackupInterval.display_range(self._unit)
        #: Stepper for the backup interval.
        self.interval_stepper = Stepper(low, high, self.dialog)
        self.interval_stepper.set_value(BackupInterval.to_display(stored_m, self._unit))
        #: Stepper for the number of backups to keep.
        self.num_backups_stepper = Stepper(
            BackupInterval.MIN_BACKUPS, BackupInterval.MAX_BACKUPS, self.dialog
        )
        self.num_backups_stepper.set_value(stored_n)
        #: Row holding the interval control.
        self.interval_row = SettingRow(
            "Back up every",
            self.INTERVAL_HELP,
            self._interval_control(),
            self.dialog,
        )
        #: Row holding the backups-to-keep control.
        self.backups_row = SettingRow(
            "Backups to keep", self.BACKUPS_HELP, self.num_backups_stepper, self.dialog
        )
        layout.addWidget(self.interval_row)
        layout.addWidget(self.backups_row)
        self._build_folder_link(layout)
        self._refresh_interval_display()
        self._refresh_backups_help()
        self.interval_stepper.value_changed.connect(self._on_interval_edited)
        self.num_backups_stepper.value_changed.connect(self._on_backups_edited)

    def _interval_control(self) -> QWidget:
        """
        Build the stepper plus unit button container.

        Returns:
            Container holding ``interval_stepper`` and ``unit_button``.

        """
        box = QWidget(self.dialog)
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        font = QFont()
        font.setPointSizeF(13.5)
        #: Flat button opening the unit menu.
        self.unit_button = QToolButton(box)
        self.unit_button.setObjectName("unit_button")
        self.unit_button.setFont(font)
        self.unit_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.unit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unit_button.setAccessibleName("Interval unit")
        set_style_property(self.unit_button, "variant", "sort")
        menu = QMenu(self.unit_button)
        menu.setToolTipsVisible(True)
        group = QActionGroup(menu)
        group.setExclusive(True)
        #: Unit menu actions by unit.
        self.unit_actions: dict[IntervalUnit, QAction] = {}
        for unit in (IntervalUnit.MINUTES, IntervalUnit.HOURS):
            action = menu.addAction(unit.value)
            action.setCheckable(True)
            action.setActionGroup(group)
            action.setChecked(unit == self._unit)
            action.triggered.connect(
                lambda _checked=False, u=unit: self._on_unit_chosen(u)
            )
            self.unit_actions[unit] = action
        self.unit_button.setMenu(menu)
        row.addWidget(self.interval_stepper)
        row.addWidget(self.unit_button)
        return box

    def _build_folder_link(self, layout: QVBoxLayout) -> None:
        """
        Add the left-aligned "Show backups folder" link button.

        Args:
            layout: Layout receiving the button.

        """
        layout.addSpacing(10)
        font = QFont()
        font.setPointSizeF(13.5)
        #: Link button opening the backups folder.
        self.show_folder_button = QPushButton("Show backups folder", self.dialog)
        self.show_folder_button.setFont(font)
        self.show_folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_folder_button.setAutoDefault(False)
        set_style_property(self.show_folder_button, "variant", "link")
        self.show_folder_button.clicked.connect(self.show_backups_folder)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.show_folder_button)
        row.addStretch(1)
        layout.addLayout(row)

    def _on_interval_edited(self, value: int) -> None:
        """
        Record a user edit of the interval stepper.

        Args:
            value: New displayed value.

        """
        if self._updating:
            return
        self._interval_minutes = BackupInterval.to_minutes(value, self._unit)
        self._dirty.add("interval")
        self._refresh_interval_display()

    def _on_backups_edited(self, _value: int) -> None:
        """
        Record a user edit of the backups stepper.

        Args:
            _value: New value (unused).

        """
        if self._updating:
            return
        self._dirty.add("num_backups")
        self._refresh_backups_help()

    def _on_unit_chosen(self, unit: IntervalUnit) -> None:
        """
        Show the unchanged interval in another unit.

        Args:
            unit: Chosen unit.

        Side Effects:
            Resets the interval stepper's range and value; never marks the
            interval as changed.

        """
        self._unit = unit
        self._updating = True
        try:
            low, high = BackupInterval.display_range(unit)
            self.interval_stepper.set_range(low, high)
            self.interval_stepper.set_value(
                BackupInterval.to_display(self._interval_minutes, unit)
            )
        finally:
            self._updating = False
        self._refresh_interval_display()

    def _refresh_interval_display(self) -> None:
        """
        Refresh the unit button, Hours availability and the interval help.

        Help precedence: over-range sentence, hours-unavailable reason,
        normal text.
        """
        minutes = self._interval_minutes
        self.unit_button.setText(f"{self._unit.value} \u25be")
        self.unit_actions[self._unit].setChecked(True)
        reason = BackupInterval.hours_unavailable_reason(minutes)
        hours = self.unit_actions[IntervalUnit.HOURS]
        hours.setEnabled(reason is None)
        hours.setToolTip(reason or "")
        over = "interval" not in self._dirty and not (
            BackupInterval.MIN_MINUTES <= minutes <= BackupInterval.MAX_MINUTES
        )
        if over:
            limit = (
                BackupInterval.MIN_MINUTES
                if minutes < BackupInterval.MIN_MINUTES
                else BackupInterval.MAX_MINUTES
            )
            text = f"Currently {minutes} minutes; the limit is {limit} minutes."
        else:
            text = reason or self.INTERVAL_HELP
        self.interval_row.set_help(text)

    def _refresh_backups_help(self) -> None:
        """
        Show the over-range sentence until the backups stepper is edited.
        """
        n = self._stored_num_backups
        if "num_backups" not in self._dirty and n > BackupInterval.MAX_BACKUPS:
            text = f"Currently {n}; the limit is {BackupInterval.MAX_BACKUPS}."
        elif "num_backups" not in self._dirty and n < BackupInterval.MIN_BACKUPS:
            text = f"Currently {n}; the limit is {BackupInterval.MIN_BACKUPS}."
        else:
            text = self.BACKUPS_HELP
        self.backups_row.set_help(text)

    def _commit_steppers(self) -> None:
        """
        Apply any typed-but-uncommitted text in both steppers.
        """
        self.num_backups_stepper.commit()
        self.interval_stepper.commit()

    def _backup_dir(self) -> Path:
        """
        Return the folder holding backups.

        Returns:
            The backup service's backup directory.

        """
        return BackupService().backup_dir

    def show_backups_folder(self) -> None:
        """
        Open the backups folder in the system file browser.

        Side Effects:
            Creates the folder if missing and opens it externally.
        """
        path = self._backup_dir()
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def save_settings(self) -> None:
        """
        Save settings to QSettings and accept the dialog.

        Only settings the user changed are written, so untouched legacy
        values stay as stored. The theme is already applied live, so it is
        not applied again.
        """
        self._commit_steppers()
        if "num_backups" in self._dirty:
            self.settings.setValue(
                "backup/num_backups", self.num_backups_stepper.value()
            )
        if "interval" in self._dirty:
            self.settings.setValue("backup/interval_minutes", self._interval_minutes)
        chosen = self.theme_control.value()
        if chosen != self._initial_theme:
            self.settings.setValue("theme/name", chosen)
        self.dialog.accept()

    def _on_theme_chosen(self, value: str) -> None:
        """
        Apply a chosen theme live as a preview.

        Args:
            value: Chosen theme setting.

        Side Effects:
            Applies the theme to the running application.

        """
        apply_theme(value)

    def _on_rejected(self) -> None:
        """
        Revert a previewed theme when the dialog is cancelled or closed.

        Side Effects:
            Schedules re-applying the theme captured at open, only if the
            current theme differs from it.

        """
        opened = self._opened_setting
        if theme().setting != opened:
            QTimer.singleShot(0, lambda: apply_theme(opened))

    def execute(self) -> None:
        """
        Execute the settings dialog.
        """
        self.build()
        self.dialog.exec()
