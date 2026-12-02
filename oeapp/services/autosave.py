"""Autosave service with debounced writes."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from oeapp.db import ui_db_busy

from .logs import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable


class AutosaveService(QObject):
    """
    Service for debounced autosave operations.

    A save that raises is logged and announced through :attr:`failed`; the
    service then counts as having unsaved work until :meth:`acknowledge_failure`
    or :meth:`cancel` clears it (ADR 0023 D10).

    Args:
        save_callback: Function to call when saving
        debounce_ms: Debounce delay in milliseconds

    """

    #: Emitted with the exception when a save fails.
    failed = Signal(object)

    def __init__(
        self, save_callback: "Callable[[], None]", debounce_ms: int = 500
    ) -> None:
        """
        Initialize the instance.

        Args:
            save_callback: Save callback.
            debounce_ms: Debounce ms.

        """
        super().__init__()
        #: The function to call when saving.
        self.save_callback = save_callback
        #: The debounce delay in milliseconds.
        self.debounce_ms = debounce_ms
        #: The timer for the debounce.
        self._timer: QTimer | None = None
        #: Whether there is a pending autosave.
        self._pending = False
        #: Whether the last save failed and nobody has acknowledged it yet.
        self._last_failed = False
        #: The exception from the last failed save, until it is cleared.
        self.last_error: Exception | None = None
        #: The logger for the autosave service.
        self.logger = get_logger(__name__)

    def trigger(self) -> None:
        """
        Trigger autosave (will be debounced).
        """
        self._pending = True
        # Cancel existing timer if any
        if self._timer:
            self._timer.stop()
            self._timer.deleteLater()
        # Create and start new timer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._save)
        self._timer.start(self.debounce_ms)

    @property
    def has_unsaved(self) -> bool:
        """
        Whether a save is pending or the last one failed unacknowledged.

        Returns:
            ``True`` while there is work the service has not saved.

        """
        return self._pending or self._last_failed

    def _save(self) -> None:
        """
        Execute the save callback when the debounce delay has elapsed.

        Waits for any background database task first. A failure is logged
        and announced through :attr:`failed`.

        Side Effects:
            Calls the save callback and clears the pending flag.

        """
        if ui_db_busy():
            self.trigger()
            return
        if self._pending:
            self._pending = False
            self._run("timer")

    def _run(self, trigger: str) -> bool:
        """
        Call the save callback, recording and announcing a failure.

        Args:
            trigger: What started this save (``"timer"`` or ``"now"``), for
                the log.

        Side Effects:
            Sets or clears the failed state, logs the outcome and emits
            :attr:`failed` when the callback raises.

        Returns:
            ``True`` if the callback returned without raising.

        """
        self._last_failed = False
        self.last_error = None
        try:
            self.save_callback()
        except Exception as exc:
            self._last_failed = True
            self.last_error = exc
            self.logger.exception("autosave.failed", trigger=trigger)
            self.failed.emit(exc)
            return False
        self.logger.info("autosave.saved", trigger=trigger)
        return True

    def save_now(self) -> bool:
        """
        Save immediately, cancelling any pending debounced save.

        Side Effects:
            Calls the save callback; on failure logs it and emits
            :attr:`failed`.

        Returns:
            ``True`` if the save succeeded.

        """
        if self._timer:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        self._pending = False
        return self._run("now")

    def acknowledge_failure(self) -> None:
        """
        Clear the failed state once the screen matches the database again.

        Side Effects:
            Clears :attr:`last_error` and the failed flag.

        """
        self._last_failed = False
        self.last_error = None

    def cancel(self) -> None:
        """
        Cancel pending autosave, meaning the autosave timer is cancelled and the
        save callback is not called.

        Side Effects:
            Stops the timer and clears the pending and failed state.

        """
        if self._timer:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        self._pending = False
        self.acknowledge_failure()
