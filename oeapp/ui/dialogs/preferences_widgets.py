"""Building blocks for the Scriptorium Preferences dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


def section_label(text: str, parent: QWidget | None = None) -> QLabel:
    """
    Build an uppercase, letter-spaced section heading.

    Args:
        text: Heading text, stored as given (capitalised only when painted).
        parent: Optional parent widget.

    Returns:
        A label with object name ``prefs_section``.

    """
    label = QLabel(text, parent)
    label.setObjectName("prefs_section")
    font = QFont(label.font())
    font.setPointSizeF(11)
    font.setWeight(QFont.Weight.DemiBold)
    font.setCapitalization(QFont.Capitalization.AllUppercase)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
    label.setFont(font)
    return label


class SettingRow(QWidget):
    """
    One preference: a title and help text on the left, a control on the right.

    The row paints a divider along its bottom edge through the dialog QSS.

    Args:
        label: Setting title.
        help_text: Explanatory text shown under the title.
        control: Widget that edits the setting.
        parent: Optional parent widget.

    """

    def __init__(
        self,
        label: str,
        help_text: str,
        control: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        """
        Lay out the title, help text and control.

        Args:
            label: Setting title.
            help_text: Explanatory text shown under the title.
            control: Widget that edits the setting.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("setting_row")
        # A plain QWidget paints no QSS border without this.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        #: Setting title label.
        self.label = QLabel(label, self)
        #: Wrapped help text label.
        self.help_label = QLabel(help_text, self)
        #: Widget that edits the setting.
        self.control = control

        title_font = QFont(self.label.font())
        title_font.setPointSizeF(13.5)
        self.label.setFont(title_font)
        help_font = QFont(self.help_label.font())
        help_font.setPointSizeF(12)
        self.help_label.setFont(help_font)
        self.help_label.setObjectName("setting_help")
        self.help_label.setWordWrap(True)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(3)
        text_column.addWidget(self.label)
        text_column.addWidget(self.help_label)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 14, 0, 14)
        row.setSpacing(16)
        row.addLayout(text_column, 1)
        row.addWidget(
            control,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

    def set_help(self, text: str) -> None:
        """
        Replace the help text.

        Args:
            text: New help text.

        """
        self.help_label.setText(text)
