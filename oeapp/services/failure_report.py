"""Build the privacy-safe report of a failed change (ADR 0023 D9)."""

from __future__ import annotations

import platform
import sqlite3
import sys
import traceback
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, cast

import PySide6
import sqlalchemy

import oeapp
from oeapp.commands.abstract import Command
from oeapp.db import read_alembic_revision
from oeapp.models.failure_report import FailureReport, redact_home
from oeapp.services.logs import get_log_file_path

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from sqlalchemy import Engine

    from oeapp.state import AppContext

#: Value of a report field that could not be read.
UNKNOWN: Final[str] = "unknown"
#: How many undo-stack commands the report lists.
RECENT_ACTION_COUNT: Final[int] = 5
#: Most ids of one kind (sentence, token, idiom) the report lists.
MAX_IDS_PER_KIND: Final[int] = 10
#: The only module whose exception messages the report keeps.
MESSAGE_MODULE: Final[str] = "sqlite3"


def _guarded[T](read: Callable[[], T], fallback: T) -> T:
    """
    Read one report field, falling back when reading it fails.

    Args:
        read: Reads the field.
        fallback: Returned when ``read`` raises.

    Returns:
        The field, or ``fallback``.

    """
    try:
        return read()
    except Exception:  # noqa: BLE001
        return fallback


def exception_chain(error: BaseException | None) -> Iterator[BaseException]:
    """
    Walk an exception and the ``__cause__`` / ``__context__`` chain behind it.

    Args:
        error: The newest exception, or ``None``.

    Yields:
        ``error`` first, then each older exception once.

    """
    seen: set[int] = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def chain_entry(error: BaseException) -> tuple[str, str]:
    """
    Describe one exception through the allowlist.

    Args:
        error: One exception from the chain.

    Returns:
        ``(module.QualName, message)``; the message is empty unless the
        exception comes from the ``sqlite3`` driver, whose messages name
        constraints and tables but never bound values.

    """
    kind = type(error)
    name = f"{kind.__module__}.{kind.__qualname__}"
    message = ""
    if kind.__module__ == MESSAGE_MODULE:
        message = redact_home(_guarded(lambda: str(error), UNKNOWN))
    return name, message


class FailureReportBuilder:
    """
    Collect the fields of a :class:`FailureReport` for one failed change.

    Every field is read through a guard, so a field that cannot be read
    (the schema revision reads the database, which may be locked at exactly
    this moment) reads ``"unknown"`` and the report is still built.

    Args:
        app_context: Supplies the open ids, the undo stack and the session's
            engine.

    """

    def __init__(self, app_context: AppContext) -> None:
        """
        Initialize the builder.

        Args:
            app_context: Supplies the open ids, the undo stack and the engine.

        """
        #: Supplies the open ids, the undo stack and the engine.
        self.app_context = app_context

    def build(
        self,
        *,
        command: Command | None,
        error: BaseException | None,
        action: str | None,
    ) -> FailureReport:
        """
        Build the report.

        Keyword Args:
            command: The command that failed, if any.
            error: The exception that failed it, if any.
            action: What the user was doing; defaults to the command's class
                and menu text.

        Returns:
            The report, holding no project text and no SQL parameters.

        """
        return FailureReport(
            error_id=uuid.uuid4().hex[:8],
            occurred_at=datetime.now(UTC),
            action=_guarded(lambda: self._action(command, action), UNKNOWN),
            recent_actions=_guarded(self._recent_actions, [UNKNOWN]),
            ids=self._ids(command),
            versions=self._versions(),
            error_chain=_guarded(
                lambda: [chain_entry(exc) for exc in exception_chain(error)],
                [(UNKNOWN, "")],
            ),
            traceback_text=_guarded(lambda: self._traceback_text(error), UNKNOWN),
            log_file_name=_guarded(lambda: get_log_file_path().name, UNKNOWN),
        )

    @staticmethod
    def _describe(command: Command) -> str:
        """
        Name a command by class and menu text.

        Args:
            command: Any command.

        Returns:
            Text such as ``AddNoteCommand (Add note)``.

        """
        return f"{type(command).__name__} ({command.menu_text()})"

    def _action(self, command: Command | None, action: str | None) -> str:
        """
        Say what the user was doing.

        Args:
            command: The failed command, if any.
            action: The caller's description, if any.

        Returns:
            ``action``, else the command's class and menu text.

        """
        if action:
            return action
        if command is not None:
            return self._describe(command)
        return UNKNOWN

    def _recent_actions(self) -> list[str]:
        """
        List the last commands on the undo stack.

        Returns:
            Class and menu text of up to :data:`RECENT_ACTION_COUNT` commands,
            oldest first.

        """
        stack = self.app_context.undo_stack
        count = stack.count()
        actions: list[str] = []
        for index in range(max(0, count - RECENT_ACTION_COUNT), count):
            entry = stack.command(index)
            inner = getattr(entry, "command", None)
            if isinstance(inner, Command):
                actions.append(self._describe(inner))
            elif entry is not None:
                actions.append(type(entry).__name__)
        return actions

    def _ids(self, command: Command | None) -> dict[str, int | None]:
        """
        Collect the ids of the open project and of the command's rows.

        Args:
            command: The failed command, if any.

        Returns:
            ``project_id``, ``chapter_id``, ``section_id``, then the command's
            sentence, token and idiom ids (at most :data:`MAX_IDS_PER_KIND`
            of each, with a ``*_ids_total`` count when there are more).

        """
        context = self.app_context
        ids: dict[str, int | None] = {
            "project_id": _guarded(lambda: context.current_project_id, None),
            "chapter_id": _guarded(lambda: context.current_chapter_id, None),
            "section_id": _guarded(lambda: context.current_section_id, None),
        }
        if command is None:
            return ids
        locators = _guarded(command.locators, None)
        if locators is None:
            return ids
        for kind, values in (
            ("sentence", locators.sentence_ids),
            ("token", locators.token_ids),
            ("idiom", locators.idiom_ids),
        ):
            ordered = sorted(values)
            for number, value in enumerate(ordered[:MAX_IDS_PER_KIND], start=1):
                key = f"{kind}_id" if len(ordered) == 1 else f"{kind}_id_{number}"
                ids[key] = value
            if len(ordered) > MAX_IDS_PER_KIND:
                ids[f"{kind}_ids_total"] = len(ordered)
        return ids

    def _versions(self) -> dict[str, str]:
        """
        Read the application, schema and library versions.

        Returns:
            Version text by label; a value that cannot be read is
            ``"unknown"``.

        """
        return {
            "Ænglisc Toolkit": _guarded(lambda: oeapp.__version__, UNKNOWN),
            "Schema revision": _guarded(self._schema_revision, UNKNOWN),
            "Operating system": _guarded(platform.platform, UNKNOWN),
            "Python": _guarded(lambda: sys.version.replace("\n", " "), UNKNOWN),
            "PySide6": _guarded(lambda: PySide6.__version__, UNKNOWN),
            "SQLAlchemy": _guarded(lambda: sqlalchemy.__version__, UNKNOWN),
            "SQLite": _guarded(lambda: sqlite3.sqlite_version, UNKNOWN),
        }

    def _schema_revision(self) -> str:
        """
        Read the database's Alembic revision through the engine.

        The session is not used: its transaction may be the one that failed.

        Returns:
            The revision, or ``"none"`` when the database has none.

        """
        engine = cast("Engine", self.app_context.session.get_bind())
        return read_alembic_revision(engine) or "none"

    @staticmethod
    def _traceback_text(error: BaseException | None) -> str:
        """
        Render the chain's stack frames and type lines, oldest first.

        Only :func:`traceback.format_tb` frames and :func:`chain_entry` lines
        are used, never an exception's own text.

        Args:
            error: The newest exception, or ``None``.

        Returns:
            The traceback with the home directory as ``~``, or an empty
            string when there was no exception.

        """
        parts: list[str] = []
        for exc in reversed(list(exception_chain(error))):
            if parts:
                parts.append("\nThe above exception led to the following:\n\n")
            parts.append("Traceback (most recent call last):\n")
            parts.extend(traceback.format_tb(exc.__traceback__))
            name, message = chain_entry(exc)
            parts.append(f"{name}: {message}\n" if message else f"{name}\n")
        return redact_home("".join(parts))
