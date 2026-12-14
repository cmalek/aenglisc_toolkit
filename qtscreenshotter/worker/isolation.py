"""
Worker isolation guard (ADR 0036, D2).

Module level imports only ``PySide6.QtCore`` and ``oeapp.identity``; every
other ``oeapp`` import is lazy so nothing runs before the settings redirect.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings

#: Exit code when the Snapshot is newer than this build understands.
EXIT_NEWER_DB = 3

#: Exit code when a path resolves outside scratch.
EXIT_ISOLATION = 4


class IsolationError(Exception):
    """
    Raised when a path the app would touch resolves outside scratch.

    Args:
        offenders: Human-readable descriptions, one per offending path.

    """

    def __init__(self, offenders: list[str]) -> None:
        """
        Initialise the error.

        Args:
            offenders: One description per offending path.

        """
        super().__init__(
            "Refusing to run: paths outside scratch: " + "; ".join(offenders)
        )
        #: The offending path descriptions.
        self.offenders = offenders


class NewerDatabaseError(Exception):
    """
    Raised when the Snapshot revision is newer than this build.

    Args:
        original: The underlying ``UnknownDatabaseRevision``.

    """

    def __init__(self, original: Exception) -> None:
        """
        Initialise the error.

        Args:
            original: The underlying ``UnknownDatabaseRevision``.

        """
        super().__init__(str(original))
        #: The underlying exception.
        self.original = original


class IsolationGuard:
    """
    Redirects ``QSettings`` into scratch and verifies every path is there.

    Args:
        scratch_root: The scratch directory all app state must live under.

    """

    def __init__(self, scratch_root: Path) -> None:
        """
        Initialise the guard.

        Args:
            scratch_root: The scratch directory.

        """
        #: The scratch directory.
        self.scratch_root = Path(scratch_root)

    @property
    def settings_dir(self) -> Path:
        """
        Directory ``QSettings`` is pointed at.

        Returns:
            ``<scratch>/settings``.

        """
        return self.scratch_root / "settings"

    def redirect_settings(self) -> None:
        """
        Set the app identity and point ``QSettings`` at scratch.

        Side Effects:
            Sets the organization and application names, the default
            ``QSettings`` format and its user and system search paths.

        """
        from oeapp.identity import configure_identity  # noqa: PLC0415

        configure_identity()
        fmt = QSettings.Format.IniFormat
        QSettings.setDefaultFormat(fmt)
        for scope in (QSettings.Scope.UserScope, QSettings.Scope.SystemScope):
            QSettings.setPath(fmt, scope, str(self.settings_dir))

    def _under_scratch(self, path: Path) -> bool:
        """
        Report whether a path resolves to scratch or beneath it.

        Args:
            path: The path to test.

        Returns:
            ``True`` when the resolved path is inside the scratch root.

        """
        root = self.scratch_root.resolve()
        resolved = Path(path).resolve()
        return resolved == root or root in resolved.parents

    def verify_paths(self) -> None:
        """
        Check every path the app would use resolves under scratch.

        Raises:
            IsolationError: Listing every path outside scratch.

        """
        from oeapp.db import resolve_project_db_path  # noqa: PLC0415
        from oeapp.ui.theming import default_assets_dir  # noqa: PLC0415
        from oeapp.utils import get_app_data_path  # noqa: PLC0415

        db_path = resolve_project_db_path()
        checks = [
            ("app data path", get_app_data_path()),
            ("project database", db_path),
            ("database directory", db_path.parent),
            ("backups directory", db_path.parent / "backups"),
            ("theme cache", default_assets_dir()),
            ("settings file", Path(QSettings().fileName())),
        ]
        offenders = [
            f"{label} {path}" for label, path in checks if not self._under_scratch(path)
        ]
        if offenders:
            raise IsolationError(offenders)

    def check_revision(self) -> None:
        """
        Refuse a Snapshot whose revision this build does not know.

        Raises:
            NewerDatabaseError: If the database revision is unknown.

        """
        from oeapp.exc import UnknownDatabaseRevision  # noqa: PLC0415
        from oeapp.services.migration import MigrationService  # noqa: PLC0415

        try:
            MigrationService().ensure_known_revision()
        except UnknownDatabaseRevision as exc:
            raise NewerDatabaseError(exc) from exc
