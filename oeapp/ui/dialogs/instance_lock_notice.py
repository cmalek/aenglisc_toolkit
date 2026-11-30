"""Text and dialog for a held or failed instance lock (ADR 0020 D5)."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QSysInfo
from PySide6.QtWidgets import QMessageBox

from oeapp.services.single_instance import LockResult

if TYPE_CHECKING:
    from oeapp.services.single_instance import SingleInstanceGuard

#: Fix for a lock folder that cannot be written, macOS.
_HINT_DARWIN: Final[str] = (
    "The folder is under ~/Library/Application Support. In Finder, select it, "
    "choose File > Get Info, and under Sharing & Permissions give your account "
    "Read & Write access. Do not delete the folder: it also holds your projects."
)
#: Fix for a lock folder that cannot be written, Windows.
_HINT_WIN32: Final[str] = (
    "The folder is in your user profile. Right-click it, choose Properties > "
    "Security, and make sure your account can write to it. Also check that "
    "antivirus software or a device-management policy is not blocking writes."
)
#: Fix for a lock folder that cannot be written, Linux and others.
_HINT_OTHER: Final[str] = (
    "The folder is under $XDG_RUNTIME_DIR (normally /run/user/<your user id>). "
    "Check that the variable is set and that you own the folder, for example "
    "with ls -ld, and fix it with chown or chmod."
)
#: Reason line for each failure result.
_REASONS: Final[dict[LockResult, str]] = {
    LockResult.NO_PERMISSION: "Ænglisc Toolkit is not allowed to write its lock file.",
    LockResult.FAILED: "Ænglisc Toolkit could not create its lock file.",
}


class InstanceLockNotice:
    """
    Describe why this copy of the app cannot start, and show it.

    Args:
        guard: The guard whose lock was not acquired.
        result: Why it was not acquired (anything but ``ACQUIRED``).
        platform: ``sys.platform`` value; defaults to the running platform.

    """

    def __init__(
        self,
        guard: SingleInstanceGuard,
        result: LockResult,
        platform: str | None = None,
    ) -> None:
        """
        Remember the guard, the result and the platform.

        Args:
            guard: The guard whose lock was not acquired.
            result: Why it was not acquired.
            platform: ``sys.platform`` value; defaults to the running platform.

        """
        #: Guard that failed to take the lock.
        self.guard = guard
        #: Why the lock was not acquired.
        self.result = result
        #: Platform used to pick the fix text.
        self.platform = platform or sys.platform

    @property
    def title(self) -> str:
        """
        Return the dialog title.

        Returns:
            A short title for the message box.

        """
        if self.result is LockResult.HELD:
            return "Ænglisc Toolkit is already running"
        return "Ænglisc Toolkit cannot start"

    def message(self) -> str:
        """
        Return the full dialog text.

        Returns:
            Plain text naming the problem, the lock path and what to do.

        """
        if self.result is LockResult.HELD:
            return self._held_message()
        folder = self.guard.lock_path.parent
        details = (
            f"Details: {self.guard.last_error}\n\n" if self.guard.last_error else ""
        )
        return (
            f"{_REASONS.get(self.result, _REASONS[LockResult.FAILED])} It will "
            "not run without the lock, so that two copies cannot damage your "
            "data.\n\n"
            f"Lock folder: {folder}\n\n{details}{self._fix_hint()}"
        )

    def stderr_line(self) -> str:
        """
        Return a one-line version for the terminal.

        Returns:
            One line without a trailing newline.

        """
        holder = self.guard.holder()
        if self.result is LockResult.HELD and holder is not None:
            return (
                f"Ænglisc Toolkit is already running (pid {holder.pid} on "
                f"{holder.hostname}); lock file: {self.guard.lock_path}"
            )
        if self.result is LockResult.HELD:
            return f"Ænglisc Toolkit cannot tell who holds {self.guard.lock_path}"
        error = f"; {self.guard.last_error}" if self.guard.last_error else ""
        return (
            f"Ænglisc Toolkit cannot lock its database ({self.result.value}); "
            f"lock folder: {self.guard.lock_path.parent}{error}"
        ).replace("\n", " ")

    def show(self) -> None:
        """Show the notice in a modal critical message box."""
        QMessageBox.critical(None, self.title, self.message())

    def _held_message(self) -> str:
        """
        Return the text for a lock held by another process.

        Returns:
            Holder details when Qt recorded them, else how to clear the file.

        """
        path = self.guard.lock_path
        holder = self.guard.holder()
        if holder is None:
            return (
                "Ænglisc Toolkit could not tell which copy holds its lock.\n\n"
                f"Lock file: {path}\n\n"
                "If no other copy is running, delete this file and start again."
            )
        where = holder.hostname
        if holder.hostname != QSysInfo.machineHostName():
            where += " (another computer)"
        return (
            "Ænglisc Toolkit is already running with this database.\n\n"
            f"Process ID: {holder.pid}\nProcess name: {holder.process_name}\n"
            f"Computer: {where}\nLock file: {path}\n\n"
            "Close the other copy, then start Ænglisc Toolkit again. If that "
            "process is not Ænglisc Toolkit (for example after a restart reused "
            "its number), delete the lock file and start again."
        )

    def _fix_hint(self) -> str:
        """
        Return the fix for an unwritable lock folder on this platform.

        Returns:
            Platform-specific steps.

        """
        if self.platform == "darwin":
            return _HINT_DARWIN
        if self.platform == "win32":
            return _HINT_WIN32
        return _HINT_OTHER
