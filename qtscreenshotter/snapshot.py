"""Snapshot of the live project database, taken without writing to it (D2)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

#: Suffixes of the SQLite files that may sit beside the live database.
_SUFFIXES = ("", "-wal", "-shm")


class SnapshotError(Exception):
    """The live database could not be snapshotted."""


def resolve_live_db(override: Path | None) -> Path:
    """
    Return the live database path.

    Args:
        override: The ``--db`` path, which wins when given.

    Returns:
        The override, else ``AENGLISC_TOOLKIT_DB_PATH``, else the default
        project database path.

    """
    if override is not None:
        return override
    from oeapp.db import resolve_project_db_path  # noqa: PLC0415

    return resolve_project_db_path()


class Snapshot:
    """Copies the live database with SQLite's online backup, read-only."""

    @staticmethod
    def _uri(live_db: Path) -> str:
        """
        Build the read-only SQLite URI for the live database.

        Args:
            live_db: The live database file.

        Returns:
            A ``mode=ro`` URI when a WAL file exists, else ``immutable=1``.

        """
        wal = live_db.with_name(live_db.name + "-wal")
        mode = "mode=ro" if wal.exists() else "immutable=1"
        return f"{live_db.resolve().as_uri()}?{mode}"

    @staticmethod
    def take(live_db: Path, dest: Path) -> None:
        """
        Copy ``live_db`` to ``dest`` without modifying the live files.

        Uses ``mode=ro`` when ``<live>-wal`` exists (the app is running and
        owns the WAL files) and ``immutable=1`` otherwise, so no ``-wal`` or
        ``-shm`` file is created and nothing is checkpointed.

        Args:
            live_db: The live database file.
            dest: Where to write the copy.

        Side Effects:
            Creates or overwrites ``dest``.

        Raises:
            SnapshotError: If the live database is missing, unreadable, not
                a SQLite database, or has a stale ``-wal`` without ``-shm``.

        """
        if not live_db.is_file():
            msg = f"Live database not found: {live_db}"
            raise SnapshotError(msg)
        wal = live_db.with_name(live_db.name + "-wal")
        shm = live_db.with_name(live_db.name + "-shm")
        if wal.exists() and not shm.exists():
            msg = (
                f"Stale WAL without shared-memory file next to {live_db}; "
                "open and close the app once so it checkpoints, then retry."
            )
            raise SnapshotError(msg)
        src = dst = None
        try:
            src = sqlite3.connect(Snapshot._uri(live_db), uri=True)
            dst = sqlite3.connect(dest)
            src.backup(dst, pages=-1)
        except sqlite3.Error as exc:
            dest.unlink(missing_ok=True)
            msg = f"Cannot snapshot live database {live_db}: {exc}"
            raise SnapshotError(msg) from exc
        finally:
            if dst is not None:
                dst.close()
            if src is not None:
                src.close()


@dataclass(frozen=True)
class WitnessReport:
    """
    Outcome of comparing live files before and after a run.

    Args:
        changed: Whether any live file changed.
        details: Human-readable description of what changed.

    """

    #: Whether any live file changed.
    changed: bool
    #: Human-readable description of what changed.
    details: str


class LiveFileWitness:
    """
    Records size and mtime of the live database files to detect changes.

    A change is informational: the running app legitimately writes its own
    database; this only shows the tool did not do so unnoticed. With the app
    running, ``mode=ro`` reads can update the live ``-shm``, so a ``-shm``
    change is expected and informational.

    Args:
        live_db: The live database file.

    """

    def __init__(self, live_db: Path) -> None:
        """
        Initialise the witness.

        Args:
            live_db: The live database file.

        """
        #: The live database file.
        self.live_db = live_db
        #: Stat results taken by :meth:`before`.
        self._before: dict[str, tuple[int, int] | None] = {}

    def _stat(self) -> dict[str, tuple[int, int] | None]:
        """
        Stat the database and its WAL and SHM files.

        Returns:
            File name mapped to ``(size, mtime_ns)``, or ``None`` if absent.

        """
        result: dict[str, tuple[int, int] | None] = {}
        for suffix in _SUFFIXES:
            path = self.live_db.with_name(self.live_db.name + suffix)
            try:
                st = path.stat()
            except FileNotFoundError:
                result[path.name] = None
            else:
                result[path.name] = (st.st_size, st.st_mtime_ns)
        return result

    def before(self) -> None:
        """Record the current state of the live files."""
        self._before = self._stat()

    def after(self) -> WitnessReport:
        """
        Compare the live files with the state recorded by :meth:`before`.

        Returns:
            Whether anything changed, and which files.

        """
        now = self._stat()
        diffs = [
            f"{name}: {self._before.get(name)} -> {state}"
            for name, state in now.items()
            if self._before.get(name) != state
        ]
        return WitnessReport(bool(diffs), "; ".join(diffs))
