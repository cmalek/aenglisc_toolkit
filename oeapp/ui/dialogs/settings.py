from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QSettings, QSize, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from oeapp.ui.dialogs.preferences_widgets import (
    SegmentedControl,
    SettingRow,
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

    The theme setting is ``"system"``, ``"light"`` or ``"dark"``; legacy
    stored names are mapped on read. Choosing a theme previews it live;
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
        # Number of backups (replaced by the Backups section later)
        num_backups = self.get_int_value("backup/num_backups", 5)
        self.num_backups_spin = self.add_spin_box(
            "Number of backups to keep:", 1, 100, num_backups
        )
        interval = self.get_int_value("backup/interval_minutes", 720)
        self.interval_spin = self.add_spin_box(
            "Backup interval (minutes):", 1, 1440, interval
        )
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
        self.layout = self.body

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
            [("dark", "Dark"), ("light", "Light"), ("system", "System")],
            self.dialog,
        )
        self.theme_control.set_value(stored)
        #: Theme value shown when the dialog opened.
        self._initial_theme: str = self.theme_control.value()
        self.theme_control.value_changed.connect(self._on_theme_chosen)
        self.body.addWidget(
            SettingRow(
                "Theme", "Applies to every window.", self.theme_control, self.dialog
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

    def add_spin_box(
        self, label: str, minimum: int, maximum: int, value: int
    ) -> QSpinBox:
        """
        Create a spin box for a settings key that has an integer value.

        Args:
            label: Label for the spin box
            key: Key for the settings value
            minimum: Minimum value for the spin box
            maximum: Maximum value for the spin box
            value: Value for the spin box

        Returns:
            Spin box widget

        """
        spin_box = QSpinBox(self.dialog)
        spin_box.setMinimum(minimum)
        spin_box.setMaximum(maximum)
        spin_box.setValue(value)
        self.layout.addWidget(QLabel(label))
        self.layout.addWidget(spin_box)
        return spin_box

    def save_settings(self) -> None:
        """
        Save settings to QSettings and accept the dialog.

        The theme is written only when the user changed the segment; it is
        already applied live, so it is not applied again.
        """
        self.settings.setValue("backup/num_backups", self.num_backups_spin.value())
        self.settings.setValue("backup/interval_minutes", self.interval_spin.value())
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
