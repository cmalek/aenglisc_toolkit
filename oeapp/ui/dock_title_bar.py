"""A dock title bar that shows the dock can be detached and reattached."""

from typing import Final

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QEnterEvent, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QWidget,
)

from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import theme


class DockTitleBar(ThemedWidgetMixin, QWidget):
    """
    Title bar for a ``QDockWidget`` that invites the user to drag it off.

    It shows a grip glyph, a title, a detach/reattach button and a close
    button, paints a 1 px bottom divider, tints itself while the mouse is
    over it, and shows an open-hand cursor. Mouse
    presses and double clicks that it does not handle reach the dock, so
    Qt's own drag and double-click detaching keep working.

    Args:
        dock: the dock this bar belongs to
        title: the title shown after the grip
        parent: parent widget

    """

    #: Percentage of the highlight color blended in while hovered.
    HOVER_BLEND: Final[int] = 30
    #: Tooltip for the bar.
    TOOLTIP: Final[str] = "Drag to detach, double-click to detach or reattach"

    def __init__(
        self,
        dock: QDockWidget,
        title: str = "Word details",
        parent: QWidget | None = None,
    ) -> None:
        """
        Initialize the instance.

        Args:
            dock: the dock this bar belongs to
            title: the title shown after the grip
            parent: parent widget

        """
        super().__init__(parent or dock)
        #: The dock this bar controls.
        self.dock = dock
        #: Whether the mouse is over the bar.
        self.hovered = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(self.TOOLTIP)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 4, 2)
        #: Grip glyph at the left edge.
        self.grip = QLabel("⋮⋮", self)
        layout.addWidget(self.grip)
        #: Title text, styled by the ``#dock_title`` rule.
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("dock_title")
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        #: Detaches or reattaches the dock.
        self.float_button = QToolButton(self)
        self.float_button.setAutoRaise(True)
        self.float_button.clicked.connect(self._toggle_floating)
        layout.addWidget(self.float_button)
        #: Closes (hides) the dock.
        self.close_button = QToolButton(self)
        self.close_button.setText("✕")
        self.close_button.setToolTip("Hide")
        self.close_button.setAutoRaise(True)
        self.close_button.clicked.connect(dock.close)
        layout.addWidget(self.close_button)

        dock.topLevelChanged.connect(self._sync_float_tooltip)
        self._sync_float_tooltip(dock.isFloating())

    def _toggle_floating(self) -> None:
        """
        Detach the dock if it is docked, reattach it if it floats.

        Side Effects:
            Floats or re-docks the dock.
        """
        self.dock.setFloating(not self.dock.isFloating())

    def _sync_float_tooltip(self, floating: bool) -> None:
        """
        Name the float button's next action in its text and tooltip.

        Args:
            floating: whether the dock is now floating

        """
        self.float_button.setToolTip("Re-attach" if floating else "Detach")
        self.float_button.setText("Re-attach" if floating else "Detach")

    def enterEvent(self, event: QEnterEvent) -> None:  # noqa: N802
        """
        Tint the bar while the mouse is over it.

        Args:
            event: the enter event

        """
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        """
        Remove the hover tint.

        Args:
            event: the leave event

        """
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802, ARG002
        """
        Fill the bar with the window color, tinted toward the highlight,
        then draw the bottom divider.

        A stylesheet ``:hover`` rule did not apply on macOS, so the tint is
        painted here from the palette and follows light and dark themes.

        Args:
            event: the paint event

        """
        palette = self.palette()
        color = palette.color(QPalette.ColorRole.Window)
        if self.hovered:
            tint = palette.color(QPalette.ColorRole.Highlight)
            keep = 100 - self.HOVER_BLEND
            color = QColor(
                (color.red() * keep + tint.red() * self.HOVER_BLEND) // 100,
                (color.green() * keep + tint.green() * self.HOVER_BLEND) // 100,
                (color.blue() * keep + tint.blue() * self.HOVER_BLEND) // 100,
            )
        painter = QPainter(self)
        painter.fillRect(self.rect(), color)
        painter.fillRect(
            0,
            self.height() - 1,
            self.width(),
            1,
            QColor(theme().current().divider),
        )
        painter.end()
