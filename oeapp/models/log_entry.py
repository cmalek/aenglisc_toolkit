"""Log entry model and shared log-window constants."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

#: Maximum number of log rows held in memory and shown in the Logs window.
MAX_LOG_ROWS: Final[int] = 1000
#: Timestamp display format, with microseconds.
TIMESTAMP_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S.%f"
#: Normalised level names the viewer recognises.
_KNOWN_LEVELS: Final[frozenset[str]] = frozenset(
    {"debug", "info", "warning", "error", "critical"}
)
#: Alternative level spellings and the level they normalise to.
_LEVEL_ALIASES: Final[dict[str, str]] = {"warn": "warning", "exception": "error"}
#: Keys that are not shown as ``key=value`` fields.
_RESERVED_KEYS: Final[frozenset[str]] = frozenset(
    {"event", "level", "timestamp", "logger"}
)
#: Keys whose multi-line values are kept as details.
_DETAIL_KEYS: Final[frozenset[str]] = frozenset({"exception", "stack"})
#: Keys left out of the exported ``key=value`` pairs.
_EXPORT_SKIP_KEYS: Final[frozenset[str]] = frozenset({"event", "level", "timestamp"})


@dataclass(frozen=True, slots=True)
class LogEntry:
    """
    One parsed log record, tolerant of missing or odd fields.

    Build instances with :meth:`from_record`.
    """

    #: Monotonic number assigned by the table model.
    serial: int
    #: The timestamp text exactly as logged (empty when missing).
    raw_timestamp: str
    #: The parsed timestamp, or ``None`` when missing or unparseable.
    timestamp: datetime | None
    #: The level text exactly as logged (empty when missing).
    raw_level: str
    #: Normalised lower-case level, or ``None`` when missing or unknown.
    level: str | None
    #: The event text.
    event: str
    #: The logger name, or ``None``.
    logger: str | None
    #: Extra ``(key, value)`` pairs shown inline, in record order.
    fields: tuple[tuple[str, str], ...]
    #: Multi-line ``exception``/``stack`` values with their full text.
    details: tuple[tuple[str, str], ...]
    #: All pairs written on export (includes the logger and full details).
    export_pairs: tuple[tuple[str, str], ...]
    #: Lower-cased text the filter searches.
    search_text: str
    #: The message column text (details shown as a summary).
    display_text: str

    @classmethod
    def from_record(cls, record: Mapping[str, Any], serial: int = 0) -> LogEntry:
        """
        Build an entry from a decoded JSON log record.

        Args:
            record: The decoded record.
            serial: The serial number to give the entry.

        Returns:
            The entry.

        """
        raw_timestamp = cls._text(record.get("timestamp"))
        raw_level = cls._text(record.get("level"))
        event = cls._text(record.get("event"))
        raw_logger = record.get("logger")
        logger = None if raw_logger is None else str(raw_logger)
        fields: list[tuple[str, str]] = []
        details: list[tuple[str, str]] = []
        shown: list[str] = []
        searched: list[str] = [event]
        for key, value in record.items():
            if key in _RESERVED_KEYS:
                continue
            text = str(value)
            if key in _DETAIL_KEYS and "\n" in text:
                details.append((key, text))
                shown.append(f"{key}={cls.summarise(text)}")
            else:
                fields.append((key, text))
                shown.append(f"{key}={text}")
            searched.append(f"{key}={text}")
        if logger is not None:
            searched.append(logger)
        export_pairs = tuple(
            (str(key), str(value))
            for key, value in record.items()
            if key not in _EXPORT_SKIP_KEYS
        )
        return cls(
            serial=serial,
            raw_timestamp=raw_timestamp,
            timestamp=cls._parse_timestamp(raw_timestamp),
            raw_level=raw_level,
            level=cls._normalise_level(raw_level),
            event=event,
            logger=logger,
            fields=tuple(fields),
            details=tuple(details),
            export_pairs=export_pairs,
            search_text="\n".join(searched).lower(),
            display_text=" ".join([event, *shown]),
        )

    @staticmethod
    def _text(value: Any) -> str:
        """
        Return a value as text, with ``None`` as the empty string.

        Args:
            value: The value.

        Returns:
            The text.

        """
        return "" if value is None else str(value)

    @staticmethod
    def _parse_timestamp(text: str) -> datetime | None:
        """
        Parse an ISO timestamp.

        Args:
            text: The timestamp text.

        Returns:
            The datetime, or ``None`` when it cannot be parsed.

        """
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None

    @staticmethod
    def _normalise_level(raw: str) -> str | None:
        """
        Normalise a level name.

        Args:
            raw: The level as logged.

        Returns:
            The lower-case standard name, or ``None`` when unknown.

        """
        name = raw.strip().lower()
        name = _LEVEL_ALIASES.get(name, name)
        return name if name in _KNOWN_LEVELS else None

    @property
    def level_text(self) -> str:
        """
        The level in upper case.

        Returns:
            The upper-case level, or an em dash when there is none.

        """
        return self.level.upper() if self.level else "—"

    def rank(self) -> int | None:
        """
        Return the standard ``logging`` value of the level.

        Returns:
            The value, or ``None`` when the level is missing or unknown.

        """
        if self.level is None:
            return None
        return logging.getLevelNamesMapping()[self.level.upper()]

    @staticmethod
    def summarise(text: str) -> str:
        """
        Collapse multi-line text to its first and last non-empty lines.

        Args:
            text: The text.

        Returns:
            The first line, `` … ``, and the last line; just the line when
            there is only one.

        """
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return ""
        if len(lines) == 1:
            return lines[0]
        return f"{lines[0]} … {lines[-1]}"

    def timestamp_text(self, local: bool = False) -> str:
        """
        Format the timestamp for display.

        Args:
            local: Show local time; naive timestamps are read as UTC.

        Returns:
            Text with microseconds, the raw text when unparseable, or ``""``.

        """
        stamp = self.timestamp
        if stamp is None:
            return self.raw_timestamp
        if local:
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            stamp = stamp.astimezone()
        return stamp.strftime(TIMESTAMP_FORMAT)

    def export_line(self) -> str:
        """
        Return the entry as one line of the exported text file.

        Returns:
            ``[timestamp] LEVEL    event key=value ...``.

        """
        pairs = "".join(f" {key}={value}" for key, value in self.export_pairs)
        return f"[{self.raw_timestamp}] {self.raw_level.upper():8} {self.event}{pairs}"
