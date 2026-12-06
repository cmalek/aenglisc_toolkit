from typing import cast

from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QWidget

from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import CategoryKind, theme


class HorizontalSeparatorWidget(QFrame):
    """
    A simple horizontal separator widget.

    Keyword Args:
        parent: Parent widget
        height: Height of the separator in pixels

    Example:
        >>> separator = HorizontalSeparatorWidget()
        >>> separator.setStyleSheet("border: 1px solid palette(border);")
        >>> separator.show()

    """

    def __init__(self, parent: QWidget | None = None, height: int = 3):
        """
        Initialize the instance.

        Args:
            parent: Parent.
            height: Height.

        """
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setLineWidth(height)
        self.setMidLineWidth(height)
        self.setStyleSheet(f"border: {height}px solid palette(border);")


class ColorSwatch(ThemedWidgetMixin, QWidget):
    """
    A fixed 20x20 swatch of a palette category color.

    The swatch is painted from the current :class:`~oeapp.ui.theming.Palette`,
    so it follows a live theme change.

    Args:
        kind: Palette category kind (``"pos"``, ``"case"`` or ``"number"``).
        key: Stored annotation code within the kind.
        parent: Parent widget.

    """

    #: Edge length of the swatch in pixels
    SIZE = 20

    def __init__(self, kind: str, key: str, parent: QWidget | None = None) -> None:
        """
        Initialize the instance.

        Args:
            kind: Palette category kind.
            key: Stored annotation code within the kind.
            parent: Parent.

        """
        super().__init__(parent)
        #: Palette category kind
        self.kind: str = kind
        #: Stored annotation code
        self.key: str = key
        self.setFixedSize(self.SIZE, self.SIZE)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        """
        Paint the solid category color with a divider border.

        Args:
            event: The paint event.

        """
        palette = theme().current()
        painter = QPainter(self)
        painter.fillRect(
            self.rect(),
            palette.category_color(cast("CategoryKind", self.kind), self.key),
        )
        painter.setPen(QColor(palette.divider))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()
