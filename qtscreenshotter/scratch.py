"""The scratch area a screenshot run works in (ADR 0036, D2)."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


class ScratchArea:
    """
    A throwaway directory holding the Snapshot and all app runtime state.

    Args:
        root: The scratch directory; its parent also holds ``staged/``.

    """

    def __init__(self, root: Path) -> None:
        """
        Initialise the scratch area.

        Args:
            root: The scratch directory.

        """
        #: The scratch directory.
        self.root = root

    @property
    def data_dir(self) -> Path:
        """
        Directory for ``AENGLISC_TOOLKIT_DATA_PATH`` (logs, help runtime).

        Returns:
            The directory path.

        """
        return self.root / "data"

    @property
    def db_path(self) -> Path:
        """
        Snapshot database path; backups and the lock live beside it.

        Returns:
            The database file path.

        """
        return self.root / "projects" / "default.db"

    @property
    def cache_dir(self) -> Path:
        """
        Directory for ``AENGLISC_TOOLKIT_CACHE_PATH`` (theme assets).

        Returns:
            The directory path.

        """
        return self.root / "cache"

    @property
    def settings_dir(self) -> Path:
        """
        Directory the worker points ``QSettings`` at.

        Returns:
            The directory path.

        """
        return self.root / "settings"

    @property
    def staged_dir(self) -> Path:
        """
        Staged images directory, outside scratch so cleanup keeps it.

        Returns:
            The ``staged`` directory beside the scratch root.

        """
        return self.root.parent / "staged"

    def purge_stale(self) -> None:
        """
        Remove scratch left behind by a killed run.

        Side Effects:
            Deletes the scratch directory if it exists.
        """
        shutil.rmtree(self.root, ignore_errors=True)

    def create(self) -> None:
        """
        Create the scratch directories.

        Side Effects:
            Creates the scratch root and its data, projects, cache and
            settings directories.
        """
        for directory in (
            self.data_dir,
            self.db_path.parent,
            self.cache_dir,
            self.settings_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def cleanup(self) -> None:
        """
        Remove the scratch directory, never the staged images.

        Side Effects:
            Deletes the scratch directory if it exists.
        """
        shutil.rmtree(self.root, ignore_errors=True)

    def environment(self) -> dict[str, str]:
        """
        Return the environment variables that isolate the app in scratch.

        Returns:
            Variable names mapped to scratch paths.

        """
        return {
            "AENGLISC_TOOLKIT_DATA_PATH": str(self.data_dir),
            "AENGLISC_TOOLKIT_DB_PATH": str(self.db_path),
            "AENGLISC_TOOLKIT_CACHE_PATH": str(self.cache_dir),
        }
