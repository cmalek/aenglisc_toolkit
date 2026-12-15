"""Compact on/off switch with a text label (the Logs window's Live and Local time)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import Palette, theme, ui_font

if TYPE_CHECKING:
    from PySide6.QtGui import QPalette

#: Width of the track in pixels.
TRACK_WIDTH: Final[int] = 30
#: Height of the track in pixels.
TRACK_HEIGHT: Final[int] = 18
#: Diameter of the knob in pixels.
KNOB_SIZE: Final[int] = 12
#: Gap between the track and the label in pixels.
LABEL_GAP: Final[int] = 8


class ToggleSwitch(ThemedWidgetMixin, QAbstractButton):
    """
    Checkable switch: a rounded track with a knob, followed by a label.

    Off, the track is the input border colour and the knob is muted; on, the
    track is the accent colour and the knob the on-accent colour. Colours are
    read from the theme at paint time. Space toggles it, a click anywhere
    (label included) toggles it, and it shows a focus ring when focused.

    Args:
        text: Label text; also the accessible name.
        parent: Optional parent widget.

    """

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        """
        Create an unchecked switch.

        Args:
            text: Label text; also the accessible name.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setAccessibleName(text)
        self.setFont(ui_font(13))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size of the track, the gap and the label.

        Returns:
            Width is 30 + 8 + the text width; height is the taller of the
            track and the text.

        """
        metrics = self.fontMetrics()
        width = TRACK_WIDTH + LABEL_GAP + metrics.horizontalAdvance(self.text())
        return QSize(width, max(TRACK_HEIGHT, metrics.height()))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """
        Return the minimum size, which equals the size hint.

        Returns:
            The size hint.

        """
        return self.sizeHint()

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Repaint with the new palette.

        Args:
            palette: Ignored; colours are read at paint time.

        """
        del palette
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Paint the track, the knob, the focus ring and the label.

        Args:
            event: Paint event (unused).

        """
        del event
        palette = theme().current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - TRACK_HEIGHT) / 2
        track = QRectF(0, top, TRACK_WIDTH, TRACK_HEIGHT)
        on = self.isChecked()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette.accent if on else palette.input_border))
        painter.drawRoundedRect(track, TRACK_HEIGHT / 2, TRACK_HEIGHT / 2)
        inset = (TRACK_HEIGHT - KNOB_SIZE) / 2
        knob_x = TRACK_WIDTH - inset - KNOB_SIZE if on else inset
        painter.setBrush(QColor(palette.on_accent if on else palette.muted))
        painter.drawEllipse(QRectF(knob_x, top + inset, KNOB_SIZE, KNOB_SIZE))
        if self.hasFocus():
            painter.setPen(QPen(QColor(palette.accent), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                track.adjusted(-1.5, -1.5, 1.5, 1.5),
                TRACK_HEIGHT / 2 + 1.5,
                TRACK_HEIGHT / 2 + 1.5,
            )
        painter.setPen(QColor(palette.text_secondary))
        text_rect = QRectF(
            TRACK_WIDTH + LABEL_GAP,
            0,
            self.width() - TRACK_WIDTH - LABEL_GAP,
            self.height(),
        )
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self.text(),
        )
        painter.end()
