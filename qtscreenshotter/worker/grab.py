"""Grab a rectangle from the real screen at exactly 2x (ADR 0036, D1)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Protocol, cast

from PIL import Image, ImageStat
from PySide6.QtCore import QCoreApplication, QThread
from PySide6.QtGui import QGuiApplication, QImage

from qtscreenshotter.worker.occlusion import WindowOcclusion

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from PySide6.QtCore import QRect
    from PySide6.QtGui import QScreen
    from PySide6.QtWidgets import QWidget

#: Below this per-channel pixel standard deviation a capture counts as blank.
BLANK_STDDEV = 1.0


#: Device pixel ratio every documentation capture requires.
EXPECTED_DPR = 2.0

#: How long to wait for the app window to be the only thing in view, in ms.
VISIBLE_WAIT_MS = 3000

#: Pause between visibility checks, in milliseconds.
VISIBLE_POLL_MS = 200


class GrabError(RuntimeError):
    """Raised when a screen capture is impossible or came back blank."""


class ScreenLike(Protocol):
    """The parts of ``QScreen`` the grabber reads."""

    def devicePixelRatio(self) -> float:  # noqa: N802
        """Return the screen's device pixel ratio."""

    def availableGeometry(self) -> QRect:  # noqa: N802
        """Return the screen area not covered by the menu bar or Dock."""


def pick_capture_screen(
    screens: Sequence[ScreenLike], fallback: ScreenLike, expected_dpr: float
) -> ScreenLike:
    """
    Choose the screen to capture on.

    ``fallback`` wins if it has the ratio, else the first screen that does.

    Args:
        screens: Every connected screen, in system order.
        fallback: The window's current screen.
        expected_dpr: The required device pixel ratio.

    Returns:
        The chosen screen; ``fallback`` when no screen has the ratio.

    """
    if fallback.devicePixelRatio() == expected_dpr:
        return fallback
    for screen in screens:
        if screen.devicePixelRatio() == expected_dpr:
            return screen
    return fallback


class BlankCheck:
    """Decide whether a captured image shows nothing but one colour."""

    @staticmethod
    def is_blank(image: QImage) -> bool:
        """
        Return whether every colour channel is (nearly) uniform.

        Args:
            image: The captured image.

        Returns:
            True when each RGB channel's standard deviation is below
            :data:`BLANK_STDDEV`.

        """
        rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
        pil = Image.frombuffer(
            "RGBA",
            (rgba.width(), rgba.height()),
            bytes(rgba.constBits()),
            "raw",
            "RGBA",
            rgba.bytesPerLine(),
            1,
        )
        stddev = ImageStat.Stat(pil.convert("RGB")).stddev
        return max(stddev) < BLANK_STDDEV


class ScreenGrabber:
    """
    Capture a global-coordinate rectangle from one screen, never resampled.

    Args:
        screen: The screen the window is on (or a stand-in).
        expected_dpr: The device pixel ratio every capture requires.

    Keyword Args:
        source: Returns the raw image for a rectangle; defaults to
            ``QScreen.grabWindow(0, x, y, w, h)``.
        obstructions: Returns the reasons a rectangle would show something
            other than the app (another Space, another app's window in
            front); empty means clear. ``None`` skips the check. The grab
            reads whatever the display shows, so this is what keeps other
            applications' windows out of documentation images.
        bring_forward: Asks the system to raise the app window; called while
            waiting for ``obstructions`` to clear.

    """

    def __init__(
        self,
        screen: QScreen | ScreenLike,
        expected_dpr: float = 2.0,
        *,
        source: Callable[[QRect], QImage] | None = None,
        obstructions: Callable[[QRect], list[str]] | None = None,
        bring_forward: Callable[[], None] | None = None,
    ) -> None:
        """
        Store the screen and image source.

        Args:
            screen: The screen the window is on (or a stand-in).
            expected_dpr: The device pixel ratio every capture requires.

        Keyword Args:
            source: Returns the raw image for a rectangle; defaults to
                ``QScreen.grabWindow(0, x, y, w, h)``.
            obstructions: Returns why a rectangle would show something other
                than the app; ``None`` skips the check.
            bring_forward: Asks the system to raise the app window.

        """
        #: Returns why a rectangle would not show only the app, or None.
        self.obstructions = obstructions
        #: Asks the system to raise the app window.
        self.bring_forward = bring_forward
        #: The screen captured from.
        self.screen = screen
        #: The device pixel ratio every capture requires.
        self.expected_dpr = expected_dpr
        #: Returns the raw image for a global rectangle.
        self.source: Callable[[QRect], QImage] = source or self._grab_screen

    @classmethod
    def for_window(cls, window: QWidget) -> ScreenGrabber:
        """
        Build a grabber for the screen the window is captured on.

        On a desk with several displays the window may start on a 1x
        monitor, so the grabber takes the first 2x screen; the runner then
        places the window there.

        Args:
            window: The main window.

        Returns:
            A grabber on the first screen of the expected ratio, else on
            ``window.screen()`` (whose grabs then fail with the ratio error).

        """
        screen = pick_capture_screen(
            QGuiApplication.screens(), window.screen(), EXPECTED_DPR
        )
        occlusion = WindowOcclusion(os.getpid())

        def bring_forward() -> None:
            window.activateWindow()
            window.raise_()

        return cls(
            cast("QScreen", screen),
            obstructions=occlusion.problems,
            bring_forward=bring_forward,
        )

    def grab(self, rect: QRect) -> QImage:
        """
        Capture ``rect`` (global points) from the screen.

        Args:
            rect: The rectangle to capture, in global coordinates.

        Returns:
            The captured image at the screen's native 2x resolution.

        Raises:
            GrabError: If the screen is not 2x, the rectangle does not fit the
                available geometry, the capture is blank, or the image is not
                exactly ``expected_dpr`` times the rectangle.

        """
        self._check_ratio()
        self._check_fits(rect)
        self._require_clear(rect, wait=True)
        image = self.source(rect)
        # If something moved in during the grab, the pixels may be another
        # app's, so the image is discarded.
        self._require_clear(rect, wait=False)
        if image.isNull():
            raise GrabError(self._blank_message())
        self._check_image_size(rect, image)
        if BlankCheck.is_blank(image):
            raise GrabError(self._blank_message())
        return image

    def _require_clear(self, rect: QRect, *, wait: bool) -> None:
        """
        Fail unless ``rect`` shows only this app.

        Another Space, or another application's window in front, would put
        that content (possibly private) into the image. When ``wait`` is set,
        ask the system to raise the window and recheck for a few seconds
        before giving up; a different Space cannot be fixed from here.

        Args:
            rect: The region about to be captured, in global points.

        Keyword Args:
            wait: Whether to try to raise the window and wait, or check once.

        Raises:
            GrabError: If something other than the app would be captured.

        Side Effects:
            May raise the window and runs the event loop while waiting.

        """
        if self.obstructions is None:
            return
        problems = self.obstructions(rect)
        waited = 0
        while problems and wait and waited < VISIBLE_WAIT_MS:
            if self.bring_forward is not None:
                self.bring_forward()
            QCoreApplication.processEvents()
            QThread.msleep(VISIBLE_POLL_MS)
            waited += VISIBLE_POLL_MS
            problems = self.obstructions(rect)
        if problems:
            msg = (
                "Refusing to capture: " + "; ".join(problems) + ". Stay on the "
                "Space the app opens on and keep other windows off it, or run "
                "the capture on a spare Space or display"
            )
            raise GrabError(msg)

    @staticmethod
    def _blank_message() -> str:
        """
        Return the blank-capture message naming the permission.

        Returns:
            The message.

        """
        return (
            "Capture came back blank or showing only the desktop; check "
            "Screen Recording permission for this terminal (System "
            "Settings > Privacy & Security > Screen Recording)"
        )

    def _check_image_size(self, rect: QRect, image: QImage) -> None:
        """
        Fail unless the image is exactly ``expected_dpr`` times ``rect``.

        Args:
            rect: The requested rectangle in points.
            image: The captured image.

        Raises:
            GrabError: If the pixel size differs; nothing is ever resampled.

        """
        expected = (
            round(rect.width() * self.expected_dpr),
            round(rect.height() * self.expected_dpr),
        )
        actual = (image.width(), image.height())
        if actual != expected:
            msg = (
                f"Capture is {actual[0]}x{actual[1]}px but must be exactly "
                f"{self.expected_dpr:g}x the {rect.width()}x{rect.height()}pt "
                f"rectangle ({expected[0]}x{expected[1]}px); nothing is resampled"
            )
            raise GrabError(msg)

    def _check_ratio(self) -> None:
        """
        Fail unless the screen has the expected device pixel ratio.

        Raises:
            GrabError: If the ratio differs.

        """
        dpr = self.screen.devicePixelRatio()
        if dpr != self.expected_dpr:
            msg = (
                f"Capture needs a {self.expected_dpr:g}x screen; the window's "
                f"screen has devicePixelRatio {dpr:g}"
            )
            raise GrabError(msg)

    def _check_fits(self, rect: QRect) -> None:
        """
        Fail unless ``rect`` lies inside the available geometry.

        Args:
            rect: The requested rectangle.

        Raises:
            GrabError: If the rectangle is empty or exceeds the screen.

        """
        available = self.screen.availableGeometry()
        if rect.isEmpty() or not available.contains(rect):
            msg = (
                f"Shot needs {rect.width()}x{rect.height()}pt at "
                f"({rect.x()}, {rect.y()}), screen offers "
                f"{available.width()}x{available.height()}pt at "
                f"({available.x()}, {available.y()})"
            )
            raise GrabError(msg)

    def _grab_screen(self, rect: QRect) -> QImage:
        """
        Grab ``rect`` from the real screen.

        Args:
            rect: The rectangle in global coordinates.

        Returns:
            The captured image.

        """
        screen = cast("QScreen", self.screen)
        # With window id 0, x/y are global desktop coordinates in points, not
        # screen-local ones. Verified on macOS (Cocoa) in the Task 14 real
        # run, including a secondary Retina screen at negative x (-1728);
        # the result is exactly devicePixelRatio times the rectangle.
        pixmap = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        return pixmap.toImage()
