from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from oeapp.ui.theming import apply_theme, normalize_theme_setting

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow


class SettingsDialog:
    """
    Settings dialog for backup and theme configuration.

    The theme setting is ``"system"``, ``"light"`` or ``"dark"``; legacy
    stored names are mapped on read, and a change is applied immediately.

    Args:
        main_window: Main window.

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 400
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 200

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
        """
        self.create_layout()
        # Number of backups
        num_backups = self.get_int_value("backup/num_backups", 5)
        self.num_backups_spin = self.add_spin_box(
            "Number of backups to keep:", 1, 100, num_backups
        )
        interval = self.get_int_value("backup/interval_minutes", 720)
        self.interval_spin = self.add_spin_box(
            "Backup interval (minutes):", 1, 1440, interval
        )
        theme = normalize_theme_setting(self.get_str_value("theme/name", "system"))
        self.theme_combo = self.add_combo_box(
            "Theme:", ["system", "light", "dark"], theme
        )
        self.layout.addWidget(self.theme_combo)

        self.button_box = self.add_button_box()

    def create_layout(self) -> None:
        """
        Create a layout for the settings dialog.
        """
        self.dialog = QDialog(self.main_window)
        self.dialog.setWindowTitle("Preferences")
        self.dialog.setMinimumSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
        self.layout = QVBoxLayout(self.dialog)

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

    def add_button_box(self) -> QDialogButtonBox:
        """
        Add the button box to the dialog.  The button box will be used to accept
        or cancel the dialog.

        Returns:
            Button box widget

        """
        self.button_box = QDialogButtonBox(self.dialog)
        self.button_box.addButton(QDialogButtonBox.StandardButton.Ok)
        self.button_box.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.save_settings)
        self.button_box.rejected.connect(self.dialog.reject)
        self.layout.addWidget(self.button_box)
        return self.button_box

    def add_combo_box(self, label: str, items: list[str], value: str) -> QComboBox:
        """
        Create a combo box for a settings key that has a string value.

        Args:
            label: Label for the combo box
            items: Items for the combo box
            value: Value for the combo box

        Returns:
            Combo box widget

        """
        combo = QComboBox(self.dialog)
        combo.addItems(items)
        combo.setCurrentText(value)
        self.layout.addWidget(QLabel(label))
        self.layout.addWidget(combo)
        return combo

    def save_settings(self) -> None:
        """
        Save settings to QSettings.
        """
        self.settings.setValue("backup/num_backups", self.num_backups_spin.value())
        self.settings.setValue("backup/interval_minutes", self.interval_spin.value())
        old_theme = normalize_theme_setting(self.get_str_value("theme/name", "system"))
        new_theme = self.theme_combo.currentText()
        if old_theme != new_theme:
            QTimer.singleShot(0, self._on_theme_changed)
        self.settings.setValue("theme/name", new_theme)
        self.dialog.accept()

    def _on_theme_changed(self) -> None:
        """
        Apply the newly selected theme to the running application.

        Setting the theme sets the application palette, which Qt
        propagates to already-constructed widgets, so no restart is needed.

        Returns:
            None

        """
        apply_theme(self.theme_combo.currentText())
        self.main_window.refresh_theme_dependent_widgets()

    def execute(self) -> None:
        """
        Execute the settings dialog.
        """
        self.build()
        self.dialog.exec()
