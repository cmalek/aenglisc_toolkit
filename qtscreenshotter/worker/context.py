"""What a scene gets to stage the UI and capture it (ADR 0036, D3)."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from PySide6.QtCore import QElapsedTimer, QPoint, QRect, QTimer

from qtscreenshotter.worker.pump import EventPump, ModalGuard, PopupCloser

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.shotlist import Shot
    from qtscreenshotter.worker.grab import ScreenGrabber
    from qtscreenshotter.worker.locator import ResolvedLocation

#: How often the popup watcher looks for a popup or modal, in milliseconds.
POPUP_POLL_MS = 50

#: Pause after a popup appears, so its show animation finishes.
POPUP_SETTLE_MS = 150

#: Extra time allowed after ``opener()`` returns for the watcher to finish.
DRAIN_MARGIN_MS = 1000

#: How long :meth:`SceneContext.capture_visible` waits for the window.
VISIBLE_TIMEOUT_MS = 5000


class SceneTimeout(RuntimeError):  # noqa: N818 - name fixed by the plan
    """Raised when a popup, window or scene does not appear or finish in time."""


class PopupCapture:
    """
    One run of "wait for a popup, grab, close it", driven by a polling timer.

    A timer slot runs inside the popup's nested ``exec()`` and cannot raise
    through it, so the outcome (image or error) is recorded here instead.

    Args:
        grabber: Captures the rectangle.
        rect_fn: Computes the rectangle once the popup is visible.
        timeout_ms: How long to wait for a popup.

    Keyword Args:
        pump: Runs bounded event-loop waits.
        closer: Closes popups and modals.

    """

    def __init__(
        self,
        grabber: ScreenGrabber,
        rect_fn: Callable[[], QRect],
        timeout_ms: int,
        *,
        pump: EventPump,
        closer: PopupCloser,
    ) -> None:
        """
        Arm (but do not start) the polling timer.

        Args:
            grabber: Captures the rectangle.
            rect_fn: Computes the rectangle once the popup is visible.
            timeout_ms: How long to wait for a popup.

        Keyword Args:
            pump: Runs bounded event-loop waits.
            closer: Closes popups and modals.

        """
        #: Captures the rectangle.
        self.grabber = grabber
        #: Computes the rectangle once the popup is visible.
        self.rect_fn = rect_fn
        #: How long to wait for a popup.
        self.timeout_ms = timeout_ms
        #: Runs bounded event-loop waits.
        self.pump = pump
        #: Closes popups and modals.
        self.closer = closer
        #: The captured image, once grabbed.
        self.image: QImage | None = None
        #: The recorded failure, raised after ``opener()`` returns.
        self.error: BaseException | None = None
        #: Whether the run has ended, with an image or an error.
        self.finished = False
        #: Measures time since :meth:`start`.
        self._clock = QElapsedTimer()
        #: Polls for the popup.
        self._timer = QTimer()
        self._timer.setInterval(POPUP_POLL_MS)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        """
        Start polling.

        Side Effects:
            Starts the timer and the clock.

        """
        self._clock.start()
        self._timer.start()

    def stop(self) -> None:
        """
        Stop polling.

        Side Effects:
            Stops the timer.

        """
        self._timer.stop()

    def _poll(self) -> None:
        """
        Timer slot: grab once a popup is visible, or record a timeout.

        Side Effects:
            May grab the screen, close popups and stop the timer.

        """
        try:
            popup = self.closer.active()
            if popup is not None:
                self._grab_open_popup()
            elif self._clock.elapsed() >= self.timeout_ms:
                msg = f"No popup or modal appeared within {self.timeout_ms} ms"
                self._finish(SceneTimeout(msg))
        except Exception as exc:  # noqa: BLE001 - a slot cannot raise
            self._finish(exc)

    def _grab_open_popup(self) -> None:
        """
        Settle, grab ``rect_fn()`` and close the popup.

        Side Effects:
            Runs nested event loops, grabs the screen, closes the popup.

        """
        self._timer.stop()
        self.pump.settle(POPUP_SETTLE_MS)
        self.pump.wait_idle()
        self.image = self.grabber.grab(self.rect_fn())
        self._finish(None)

    def _finish(self, error: BaseException | None) -> None:
        """
        Record the outcome and close any popup so ``opener()`` can return.

        Args:
            error: The failure, or None on success.

        Side Effects:
            Stops the timer and closes popups and modals.

        """
        self._timer.stop()
        self.error = error
        self.finished = True
        self.closer.close_all()


class SceneContext:
    """
    Everything a scene needs: the window, the located content and capture tools.

    Args:
        window: The application's main window.
        location: The resolved project content for the Shot.
        shot: The Shot being taken.
        text: The Shot's typed-in text.
        grabber: Captures screen rectangles.

    Keyword Args:
        pump: Runs bounded event-loop waits.
        closer: Closes popups and modals.
        guard: Closes dialogs nobody asked for; told when a ``capture_*``
            call expects one.

    """

    def __init__(  # noqa: PLR0913
        self,
        window: QWidget,
        location: ResolvedLocation,
        shot: Shot,
        text: Mapping[str, str],
        grabber: ScreenGrabber,
        *,
        pump: EventPump | None = None,
        closer: PopupCloser | None = None,
        guard: ModalGuard | None = None,
    ) -> None:
        """
        Store the scene's collaborators.

        Args:
            window: The application's main window.
            location: The resolved project content for the Shot.
            shot: The Shot being taken.
            text: The Shot's typed-in text.
            grabber: Captures screen rectangles.

        Keyword Args:
            pump: Runs bounded event-loop waits.
            closer: Closes popups and modals.
            guard: Closes dialogs nobody asked for.

        """
        #: The application's main window.
        self.window = window
        #: The resolved project content for the Shot.
        self.location = location
        #: The Shot being taken.
        self.shot = shot
        #: The Shot's typed-in text.
        self.text = text
        #: Captures screen rectangles.
        self.grabber = grabber
        #: Runs bounded event-loop waits.
        self.pump = pump or EventPump()
        #: Closes popups and modals.
        self.closer = closer or PopupCloser()
        #: Closes dialogs nobody asked for; None when no guard runs.
        self.guard = guard
        #: The image taken by the last ``capture_*`` call, if any.
        self.captured: QImage | None = None

    @contextlib.contextmanager
    def expecting_popup(self) -> Iterator[None]:
        """
        Tell the guard, for the block's duration, that a popup is wanted.

        Blocks nest: the previous value is restored on exit.

        Yields:
            Nothing; the guard leaves popups alone inside the block.

        """
        if self.guard is None:
            yield
            return
        previous = self.guard.expected
        self.guard.expected = True
        try:
            yield
        finally:
            self.guard.expected = previous

    def region(self, widget: QWidget, *, margin: int = 0) -> QRect:
        """
        Return a widget's rectangle in global coordinates.

        Args:
            widget: The widget.

        Keyword Args:
            margin: Points added on every side.

        Returns:
            The global rectangle.

        """
        rect = QRect(widget.mapToGlobal(QPoint(0, 0)), widget.size())
        return rect.adjusted(-margin, -margin, margin, margin)

    def with_popup(self, anchor: QWidget, popup: QWidget) -> QRect:
        """
        Return the union of an anchor's region and a popup's region.

        Args:
            anchor: The widget the popup belongs to.
            popup: The popup, top-level or child; both map to global
                coordinates.

        Returns:
            The global rectangle covering both.

        """
        return self.region(anchor).united(self.region(popup))

    def capture_while_open(
        self,
        opener: Callable[[], None],
        rect_fn: Callable[[], QRect],
        *,
        timeout_ms: int = 5000,
    ) -> QImage:
        """
        Run ``opener`` (which blocks in a popup's ``exec()``) and grab the popup.

        Args:
            opener: Opens the popup or modal, typically blocking in ``exec()``.
            rect_fn: Computes the rectangle while the popup is visible.

        Keyword Args:
            timeout_ms: How long to wait for a popup to appear.

        Returns:
            The captured image.

        Raises:
            SceneTimeout: If no popup or modal appeared in time.

        Side Effects:
            Closes the popup; records the image as :attr:`captured`.

        """
        capture = PopupCapture(
            self.grabber, rect_fn, timeout_ms, pump=self.pump, closer=self.closer
        )
        capture.start()
        try:
            with self.expecting_popup():
                opener()
                self.pump.wait_until(
                    lambda: capture.finished, timeout_ms + DRAIN_MARGIN_MS
                )
        finally:
            capture.stop()
            self.closer.close_all()
        if capture.error is not None:
            raise capture.error
        if capture.image is None:
            msg = f"Popup capture did not finish within {timeout_ms} ms"
            raise SceneTimeout(msg)
        self.captured = capture.image
        return capture.image

    def capture_visible(
        self,
        show: Callable[[], QWidget],
        rect_fn: Callable[[], QRect],
        *,
        timeout_ms: int = VISIBLE_TIMEOUT_MS,
    ) -> QImage:
        """
        Show a non-modal window, grab it once visible and idle, then close it.

        Args:
            show: Shows the window and returns it.
            rect_fn: Computes the rectangle once the window is visible.

        Keyword Args:
            timeout_ms: How long to wait for the window to become visible.

        Returns:
            The captured image.

        Raises:
            SceneTimeout: If the window does not become visible in time.

        Side Effects:
            Closes the window; records the image as :attr:`captured`.

        """
        with self.expecting_popup():
            widget = show()
            try:
                if not self.pump.wait_until(widget.isVisible, timeout_ms):
                    msg = f"Window did not become visible within {timeout_ms} ms"
                    raise SceneTimeout(msg)
                self.pump.wait_idle()
                image = self.grabber.grab(rect_fn())
            finally:
                widget.close()
        self.captured = image
        return image
