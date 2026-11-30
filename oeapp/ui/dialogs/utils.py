from typing import TYPE_CHECKING

from PySide6.QtWidgets import QTableWidgetItem

if TYPE_CHECKING:
    from datetime import datetime


class DateTimeTableWidgetItem(QTableWidgetItem):
    """
    Custom QTableWidgetItem that sorts by datetime value instead of display text.

    Args:
        display_text: Display text.
        dt: Dt.

    """

    def __init__(self, display_text: str, dt: "datetime") -> None:
        """
        Initialize the datetime table item.

        Args:
            display_text: Text to display in the table
            dt: Datetime object for sorting

        """
        super().__init__(display_text)
        #: Datetime.
        self._datetime = dt

    def __lt__(self, other: QTableWidgetItem) -> bool:
        """
        Compare items by datetime for proper sorting.

        Args:
            other: Other item to compare with

        Returns:
            True if this datetime is less than the other

        """
        if isinstance(other, DateTimeTableWidgetItem):
            return self._datetime < other._datetime
        # Fall back to text comparison for non-datetime items
        return self.text() < other.text()
