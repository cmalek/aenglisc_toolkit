"""A wrapping layout that flows child items left to right, row by row."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QMargins, QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QLayoutItem

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget


class FlowLayout(QLayout):
    """
    Lay items out left to right, wrapping to a new row when a row is full.

    An item wider than the available width still takes a row of its own.

    Args:
        parent: Optional widget that owns this layout.

    Keyword Args:
        spacing: Horizontal and vertical gap between items, in pixels.

    """

    def __init__(self, parent: QWidget | None = None, *, spacing: int = 6) -> None:
        """
        Initialise the layout.

        Args:
            parent: Optional widget that owns this layout.

        Keyword Args:
            spacing: Gap between items, in pixels.

        """
        super().__init__(parent)
        #: Items managed by this layout, in insertion order.
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        """
        Append ``item`` to the layout.

        Args:
            item: Layout item to add.

        """
        self._items.append(item)

    def count(self) -> int:
        """
        Return the number of items.

        Returns:
            Item count.

        """
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        """
        Return the item at ``index``, or ``None`` when out of range.

        Args:
            index: Zero-based item position.

        Returns:
            The item, or ``None``.

        """
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        """
        Remove and return the item at ``index``, or ``None`` when out of range.

        Args:
            index: Zero-based item position.

        Returns:
            The item, or ``None``.

        """
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def clear(self) -> None:
        """
        Remove every item and delete its widget.

        Side Effects:
            Child widgets are scheduled for deletion.
        """
        while self._items:
            item = self._items.pop()
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        """
        Return no expanding directions.

        Returns:
            An empty orientation flag.

        """
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        """
        Report that height depends on width.

        Returns:
            Always ``True``.

        """
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """
        Return the height needed to lay items out at ``width``.

        Args:
            width: Available width in pixels.

        Returns:
            The required height in pixels.

        """
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        """
        Position items inside ``rect``.

        Args:
            rect: Rectangle assigned to this layout.

        """
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the minimum size as the size hint.

        Returns:
            The preferred size.

        """
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        """
        Return the size of the largest item plus margins.

        Returns:
            The minimum size.

        """
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins: QMargins = self.contentsMargins()
        return size + QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        """
        Flow items into ``rect`` and return the resulting height.

        Args:
            rect: Rectangle to lay out in.

        Keyword Args:
            test_only: When ``True``, compute height without moving items.

        Returns:
            The total height used, including vertical margins.

        """
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        spacing = self.spacing()
        pos = QPoint(area.x(), area.y())
        row_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = pos.x() + hint.width()
            if next_x > area.right() + 1 and row_height > 0:
                pos = QPoint(area.x(), pos.y() + row_height + spacing)
                next_x = pos.x() + hint.width()
                row_height = 0
            if not test_only:
                item.setGeometry(QRect(pos, hint))
            pos.setX(next_x + spacing)
            row_height = max(row_height, hint.height())
        return pos.y() + row_height - rect.y() + m.bottom()
