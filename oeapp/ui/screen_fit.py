"""Fit window rectangles to the usable area of a screen."""

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRect, QSize
from PySide6.QtGui import QCursor, QGuiApplication

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

#: Usable area assumed when Qt reports no screen at all.
FALLBACK_AVAILABLE: Final[QRect] = QRect(0, 0, 1920, 1080)


class ScreenFit:
    """
    Answer how much room a screen offers and keep rectangles inside it.

    The usable area is the screen's ``availableGeometry``: the screen minus
    the menu bar, Dock and taskbar.

    Args:
        available: the usable area of the screen to fit to

    """

    #: Fraction of the usable area a first-run window may take.
    DEFAULT_FRACTION: Final[float] = 0.9

    def __init__(self, available: QRect) -> None:
        """
        Initialize the instance.

        Args:
            available: the usable area of the screen to fit to

        """
        #: The usable area of the screen.
        self.available: QRect = available

    @classmethod
    def for_launch_screen(cls) -> "ScreenFit":
        """
        Build a fit for the screen the app is launching on.

        Uses the screen under the mouse cursor, else the primary screen,
        else a 1920 by 1080 fallback.

        Returns:
            A fit for that screen.

        """
        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        if screen is None:
            return cls(QRect(FALLBACK_AVAILABLE))
        return cls(screen.availableGeometry())

    @classmethod
    def for_widget(cls, widget: "QWidget") -> "ScreenFit":
        """
        Build a fit for the screen a widget is on.

        Args:
            widget: the widget whose screen to use

        Returns:
            A fit for that screen, or for the 1920 by 1080 fallback when Qt
            reports no screen.

        """
        screen = widget.screen()
        if screen is None:
            return cls(QRect(FALLBACK_AVAILABLE))
        return cls(screen.availableGeometry())

    def default_geometry(self, width: int, height: int) -> QRect:
        """
        Size a first-run window and centre it.

        Args:
            width: preferred width
            height: preferred height

        Returns:
            The preferred size capped at ``DEFAULT_FRACTION`` of the usable
            area, centred in it.

        """
        avail = self.available
        w = min(width, int(avail.width() * self.DEFAULT_FRACTION))
        h = min(height, int(avail.height() * self.DEFAULT_FRACTION))
        return QRect(
            avail.x() + (avail.width() - w) // 2,
            avail.y() + (avail.height() - h) // 2,
            w,
            h,
        )

    def dialog_size(
        self, preferred: QSize, *, ceiling_width: int | None = None
    ) -> QSize:
        """
        Size a dialog so it never outgrows the screen.

        Args:
            preferred: the size the dialog would like

        Keyword Args:
            ceiling_width: optional hard cap on the width

        Returns:
            ``preferred`` with the width capped at ``ceiling_width`` (when
            given) and both dimensions capped at ``DEFAULT_FRACTION`` of the
            usable area.

        """
        avail = self.available
        width = min(preferred.width(), int(avail.width() * self.DEFAULT_FRACTION))
        if ceiling_width is not None:
            width = min(width, ceiling_width)
        height = min(preferred.height(), int(avail.height() * self.DEFAULT_FRACTION))
        return QSize(width, height)

    def clamp(self, frame: QRect) -> QRect:
        """
        Shrink a frame to the usable area and move it fully inside.

        Args:
            frame: the frame to fit

        Returns:
            A frame no larger than the usable area and lying inside it.

        """
        avail = self.available
        w = min(frame.width(), avail.width())
        h = min(frame.height(), avail.height())
        x = max(avail.x(), min(frame.x(), avail.x() + avail.width() - w))
        y = max(avail.y(), min(frame.y(), avail.y() + avail.height() - h))
        return QRect(x, y, w, h)

    def bound_minimum(self, hint: QSize) -> QSize:
        """
        Limit a minimum size so it never demands more than the screen has.

        Args:
            hint: the minimum size the content asks for

        Returns:
            ``hint`` with each dimension capped at the usable area.

        """
        return QSize(
            min(hint.width(), self.available.width()),
            min(hint.height(), self.available.height()),
        )
