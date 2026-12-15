"""Bounded waits that keep the Qt event loop running (ADR 0036, D3)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QAbstractEventDispatcher, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtWidgets import QWidget

#: Longest wait for the event loop to go idle, in milliseconds.
IDLE_LIMIT_MS = 2000

#: Interval between predicate checks in :meth:`EventPump.wait_until`.
POLL_MS = 20

#: Most popups or modals closed in one :meth:`PopupCloser.close_all` call.
MAX_CLOSE_ROUNDS = 8

#: How often :class:`ModalGuard` looks for an unexpected dialog, in ms.
GUARD_POLL_MS = 100


class EventPump:
    """
    Wait without starving events: every wait runs a bounded ``QEventLoop``.

    Plain ``time.sleep`` is never used, so timers, paints and nested loops keep
    running while the harness waits.
    """

    @staticmethod
    def settle(ms: int) -> None:
        """
        Run the event loop for ``ms`` milliseconds.

        Args:
            ms: How long to run it.

        Side Effects:
            Processes Qt events for the duration.

        """
        loop = QEventLoop()
        QTimer.singleShot(max(ms, 0), loop.quit)
        loop.exec()

    @staticmethod
    def wait_idle(limit_ms: int = IDLE_LIMIT_MS) -> bool:
        """
        Run the event loop until it is about to block for lack of events.

        Args:
            limit_ms: Upper bound on the wait.

        Returns:
            True if the loop went idle, False if ``limit_ms`` passed first.

        Side Effects:
            Processes Qt events.

        """
        dispatcher = QAbstractEventDispatcher.instance()
        if dispatcher is None:
            return False
        loop = QEventLoop()
        idle: list[bool] = []

        def on_block() -> None:
            idle.append(True)
            loop.quit()

        dispatcher.aboutToBlock.connect(on_block)
        guard = QTimer()
        guard.setSingleShot(True)
        guard.timeout.connect(loop.quit)
        guard.start(limit_ms)
        try:
            loop.exec()
        finally:
            guard.stop()
            dispatcher.aboutToBlock.disconnect(on_block)
        return bool(idle)

    def wait_until(self, predicate: Callable[[], bool], timeout_ms: int) -> bool:
        """
        Run the event loop until ``predicate()`` is true or time runs out.

        Args:
            predicate: Condition to wait for.
            timeout_ms: Upper bound on the wait.

        Returns:
            Whether the predicate became true.

        Side Effects:
            Processes Qt events while waiting.

        """
        deadline = time.monotonic() + timeout_ms / 1000
        while not predicate():
            if time.monotonic() >= deadline:
                return False
            self.settle(POLL_MS)
        return True


class UnexpectedDialogError(RuntimeError):
    """Raised when a dialog or popup the scene did not ask for appeared."""


class ModalGuard:
    """
    Close any popup or modal nobody asked for, and remember what it said.

    A timer polls for an active popup or modal. While :attr:`expected` is
    false (no ``capture_*`` call is waiting for one), the widget is closed at
    once, so the ``exec()`` that showed it returns, and its title and text
    are kept until :meth:`raise_if_tripped` reports them.

    Args:
        closer: Finds and closes popups and modals.

    Keyword Args:
        poll_ms: How often to look for one, in milliseconds.

    """

    def __init__(self, closer: PopupCloser, *, poll_ms: int = GUARD_POLL_MS) -> None:
        """
        Arm (but do not start) the polling timer.

        Args:
            closer: Finds and closes popups and modals.

        Keyword Args:
            poll_ms: How often to look for one, in milliseconds.

        """
        #: Finds and closes popups and modals.
        self.closer = closer
        #: Whether a ``capture_*`` call is currently waiting for a popup.
        self.expected = False
        #: Description of the first unexpected dialog since the last reset.
        self.tripped: str | None = None
        #: Polls for unexpected popups and modals.
        self._timer = QTimer()
        self._timer.setInterval(poll_ms)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        """
        Start polling.

        Side Effects:
            Starts the timer.

        """
        self._timer.start()

    def stop(self) -> None:
        """
        Stop polling.

        Side Effects:
            Stops the timer.

        """
        self._timer.stop()

    def raise_if_tripped(self) -> None:
        """
        Raise for, and forget, the last unexpected dialog.

        Raises:
            UnexpectedDialogError: If one appeared since the last call.

        """
        tripped, self.tripped = self.tripped, None
        if tripped is not None:
            raise UnexpectedDialogError(tripped)

    def _poll(self) -> None:
        """
        Timer slot: close an unexpected popup or modal and record it.

        Side Effects:
            Closes widgets and sets :attr:`tripped`.

        """
        if self.expected:
            return
        widget = self.closer.active()
        if widget is None:
            return
        if self.tripped is None:
            self.tripped = self.describe(widget)
        self.closer.close_all()

    @staticmethod
    def describe(widget: QWidget) -> str:
        """
        Describe a dialog by its title and message.

        Args:
            widget: The popup or modal.

        Returns:
            ``unexpected dialog '<title>': <text>``.

        """
        text = widget.text() if isinstance(widget, QMessageBox) else ""
        # macOS drops a QMessageBox's title, so fall back to the class name.
        title = widget.windowTitle() or type(widget).__name__
        detail = " ".join(text.split()) or "(no text)"
        return f"unexpected dialog {title!r}: {detail}"


class PopupCloser:
    """Find and close whatever popup or modal is currently open."""

    @staticmethod
    def active() -> QWidget | None:
        """
        Return the visible popup or modal widget, if any.

        Returns:
            The active popup (preferred) or modal widget, or None.

        """
        widget = QApplication.activePopupWidget() or QApplication.activeModalWidget()
        if widget is not None and widget.isVisible():
            return widget
        return None

    def close_all(self) -> None:
        """
        Close open popups and modals, innermost first.

        Side Effects:
            Closes widgets, which ends their nested ``exec()`` loops once
            control returns to them; rejects dialogs.

        """
        for _ in range(MAX_CLOSE_ROUNDS):
            widget = self.active()
            if widget is None:
                return
            if isinstance(widget, QDialog):
                widget.reject()
            if widget.isVisible():
                widget.close()
            QApplication.sendPostedEvents()
