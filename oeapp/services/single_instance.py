"""Single-instance guard over a ``QLockFile`` (ADR 0020)."""

from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from PySide6.QtCore import QLockFile, QStandardPaths

from oeapp.utils import APP_DATA_DIRNAME, get_app_data_path


class LockResult(StrEnum):
    """Outcome of :meth:`SingleInstanceGuard.acquire`."""

    #: This process now holds the lock.
    ACQUIRED = "acquired"
    #: Another process holds the lock.
    HELD = "held"
    #: The lock folder or file could not be written (permissions).
    NO_PERMISSION = "no_permission"
    #: Any other failure to take the lock.
    FAILED = "failed"


@dataclass(frozen=True)
class LockHolder:
    """Who holds a lock, as recorded in the lock file by Qt."""

    #: Process id of the holder.
    pid: int
    #: Hostname recorded by the holder.
    hostname: str
    #: Process name recorded by the holder (not the application name).
    process_name: str


#: How a failed ``tryLock`` maps to a result; anything else is ``FAILED``.
_FAILURES: Final[dict[QLockFile.LockError, LockResult]] = {
    QLockFile.LockError.LockFailedError: LockResult.HELD,
    QLockFile.LockError.PermissionError: LockResult.NO_PERMISSION,
}


class SingleInstanceGuard:
    """
    Hold one ``QLockFile`` so a second copy on the same database can refuse.

    The lock never goes stale by age (``setStaleLockTime(0)``); Qt still
    recovers a lock whose owning process is gone on the same machine.

    Args:
        lock_path: Lock file to take. Its folder is created by :meth:`acquire`.

    """

    #: How long :meth:`acquire` waits for a lock held elsewhere, in milliseconds.
    LOCK_TIMEOUT_MS: Final[int] = 200

    def __init__(self, lock_path: Path) -> None:
        """
        Remember the lock path.

        Args:
            lock_path: Lock file to take.

        """
        #: Lock file this guard takes.
        self._lock_path = lock_path
        #: The held ``QLockFile``, or ``None`` when not held.
        self._lock: QLockFile | None = None
        #: Text of the last failure from :meth:`acquire`, or ``""``.
        self.last_error = ""

    @property
    def lock_path(self) -> Path:
        """
        Return the lock file path.

        Returns:
            The path given to the constructor.

        """
        return self._lock_path

    @staticmethod
    def lock_path_for(db_path: Path, lock_dir: Path | None = None) -> Path:
        """
        Return the lock file path for a database file.

        The name is keyed by the resolved database path, so one database has
        one lock however it is spelled, and different databases do not collide.

        On macOS and Windows the path is lower-cased before hashing, because
        their file systems ignore case by default, so ``Proj.db`` and
        ``proj.db`` are one database and one lock. Linux keeps the case.

        Args:
            db_path: The database file (it need not exist yet).
            lock_dir: Folder for the lock; defaults to
                ``<RuntimeLocation>/Ænglisc Toolkit``, or the app data folder
                when Qt reports no runtime location.

        Returns:
            ``<lock_dir>/db-<16 hex of sha256 of the resolved path>.lock``.

        """
        if lock_dir is None:
            runtime = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.RuntimeLocation
            )
            lock_dir = (
                Path(runtime) / APP_DATA_DIRNAME if runtime else get_app_data_path()
            )
        key = str(db_path.resolve())
        if sys.platform in {"darwin", "win32"}:
            key = key.casefold()
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        return lock_dir / f"db-{digest}.lock"

    def acquire(self) -> LockResult:
        """
        Try to take the lock.

        Side Effects:
            Creates the lock folder, and the lock file on success.

        Returns:
            ``ACQUIRED``, ``HELD`` (another live process), ``NO_PERMISSION``
            or ``FAILED``. On the last two, :attr:`last_error` holds the error.

        """
        if self._lock is not None:
            return LockResult.ACQUIRED
        self.last_error = ""
        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.last_error = str(exc)
            if isinstance(exc, PermissionError):
                return LockResult.NO_PERMISSION
            return LockResult.FAILED
        lock = QLockFile(str(self._lock_path))
        lock.setStaleLockTime(0)
        if lock.tryLock(self.LOCK_TIMEOUT_MS):
            self._lock = lock
            return LockResult.ACQUIRED
        result = _FAILURES.get(lock.error(), LockResult.FAILED)
        if result is not LockResult.HELD:
            self.last_error = f"Qt reported {lock.error().name} for {self._lock_path}"
        return result

    def holder(self) -> LockHolder | None:
        """
        Return who is recorded in the lock file.

        Returns:
            The holder, or ``None`` when the file is missing, empty or
            unreadable (Qt reports PID 0 then).

        """
        pid, hostname, process_name = QLockFile(str(self._lock_path)).getLockInfo()
        if pid == 0:
            return None
        return LockHolder(pid=pid, hostname=hostname, process_name=process_name)

    def release(self) -> None:
        """Release the lock; safe to call when it is not held."""
        if self._lock is not None:
            self._lock.unlock()
            self._lock = None
