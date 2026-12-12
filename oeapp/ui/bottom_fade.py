"""Soft fade over the bottom edge of a scrolling view."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QAbstractScrollArea, QWidget

from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent


class BottomFade(ThemedWidgetMixin, QWidget):
    """
    Soft fade into the dialog color, shown while more rows are hidden below.

    Args:
        parent: Widget the fade sits over.

    """

    #: Height of the fade in pixels.
    HEIGHT: Final[int] = 36

    def __init__(self, parent: QWidget) -> None:
        """
        Create the fade, transparent to the mouse.

        Args:
            parent: Widget the fade sits over.

        """
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(self.HEIGHT)
        #: The view this fade follows, once attached.
        self._view: QAbstractScrollArea | None = None

    def attach(self, view: QAbstractScrollArea) -> None:
        """
        Follow ``view``: sit over its bottom edge while rows are hidden below.

        The fade must share a parent with ``view``; it is placed from
        ``view.geometry()``.

        Args:
            view: The scrolling view to follow.

        Side Effects:
            Connects the view's vertical scrollbar and installs event filters
            on the view and its parent.

        """
        self._view = view
        bar = view.verticalScrollBar()
        bar.valueChanged.connect(self._update)
        bar.rangeChanged.connect(self._update)
        view.installEventFilter(self)
        parent = view.parentWidget()
        if parent is not None:
            parent.installEventFilter(self)
        self._update()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Re-place the fade when the view or its parent is shown, hidden or resized.

        Args:
            watched: The object the event is for.
            event: The event.

        Returns:
            Always ``False``; the event is never consumed.

        """
        if self._view is not None and event.type() in (
            QEvent.Type.Show,
            QEvent.Type.Hide,
            QEvent.Type.Resize,
        ):
            self._update()
        return super().eventFilter(watched, event)

    def _update(self) -> None:
        """Place the fade and show it only while more rows are hidden below."""
        view = self._view
        if view is None:
            return
        geometry = view.geometry()
        self.setGeometry(
            geometry.left(),
            geometry.bottom() + 1 - self.HEIGHT,
            geometry.width(),
            self.HEIGHT,
        )
        self.raise_()
        bar = view.verticalScrollBar()
        self.setVisible(
            view.isVisible() and bar.maximum() > 0 and bar.value() < bar.maximum()
        )

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802, ARG002
        """
        Paint a gradient from clear to the dialog color.

        Args:
            event: The paint event (unused).

        """
        clear = QColor(theme().current().dialog)
        solid = QColor(clear)
        clear.setAlpha(0)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, clear)
        gradient.setColorAt(1, solid)
        painter = QPainter(self)
        painter.fillRect(self.rect(), gradient)
        painter.end()
