"""Brief accent outline that shows which sentence card is still being edited."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent


class EditOutlineFlash(QWidget):
    """
    Transparent overlay that flashes the accent outline of its parent card.

    The outline is painted here, at paint time, from the theme's accent color,
    so no style sheet is set (ADR 0026 D3). The overlay ignores the mouse and
    hides itself when the animation ends.

    Args:
        card: The widget whose outline flashes; becomes the parent.

    """

    #: Length of one flash, in milliseconds.
    DURATION_MS: Final[int] = 600
    #: Outline width in pixels.
    WIDTH: Final[int] = 3

    def __init__(self, card: QWidget) -> None:
        """
        Build a hidden overlay covering ``card``.

        Args:
            card: The widget whose outline flashes.

        Side Effects:
            Installs an event filter on ``card`` to follow its size.

        """
        super().__init__(card)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # noqa: FBT003
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)  # noqa: FBT003
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        #: Strength of the outline, 0 (invisible) to 1 (full accent).
        self._strength = 0.0
        #: Rise-and-fall animation of :attr:`_strength`.
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(self.DURATION_MS)
        self._animation.setKeyValueAt(0.0, 0.0)
        self._animation.setKeyValueAt(0.15, 1.0)
        self._animation.setKeyValueAt(1.0, 0.0)
        self._animation.valueChanged.connect(self._on_value)
        self._animation.finished.connect(self.hide)
        card.installEventFilter(self)
        self.hide()

    @classmethod
    def play(cls, card: QWidget) -> EditOutlineFlash:
        """
        Flash ``card``'s outline, reusing the card's overlay if it has one.

        Args:
            card: The widget to flash.

        Returns:
            The overlay, already flashing.

        """
        overlay = card.findChild(cls) or cls(card)
        overlay.start()
        return overlay

    @property
    def is_flashing(self) -> bool:
        """
        Return whether the flash is running.

        Returns:
            ``True`` between :meth:`start` and the end of the animation.

        """
        return self._animation.state() == QVariantAnimation.State.Running

    def start(self) -> None:
        """
        Restart the flash.

        Side Effects:
            Shows the overlay over the whole card and runs the animation.

        """
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self._animation.stop()
        self._animation.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Keep the overlay the size of the card.

        Args:
            watched: The card.
            event: The event seen by the card.

        Returns:
            ``False``; the card still handles every event.

        """
        parent = self.parentWidget()
        if event.type() == QEvent.Type.Resize and parent is not None:
            self.setGeometry(parent.rect())
        return super().eventFilter(watched, event)

    def _on_value(self, value: object) -> None:
        """
        Store the animation value and repaint.

        Args:
            value: Current animation value, a float from 0 to 1.

        """
        self._strength = float(value) if isinstance(value, float) else 0.0
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        """
        Draw the accent outline at the current strength.

        Args:
            event: The paint event.

        """
        color = QColor(theme().current().accent)
        color.setAlphaF(self._strength)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, self.WIDTH))
        half = self.WIDTH / 2
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(half, half, -half, -half), 8, 8
        )
        painter.end()
