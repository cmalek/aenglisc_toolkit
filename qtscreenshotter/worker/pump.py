"""Bounded waits that keep the Qt event loop running (ADR 0036, D3)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QAbstractEventDispatcher, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QDialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtWidgets import QWidget

#: Longest wait for the event loop to go idle, in milliseconds.
IDLE_LIMIT_MS = 2000

#: Interval between predicate checks in :meth:`EventPump.wait_until`.
POLL_MS = 20

#: Most popups or modals closed in one :meth:`PopupCloser.close_all` call.
MAX_CLOSE_ROUNDS = 8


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
