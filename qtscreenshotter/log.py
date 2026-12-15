"""Logging for qtscreenshotter: everything goes through structlog."""

from __future__ import annotations

import json
import logging
import sys
from typing import TYPE_CHECKING, TextIO

import structlog

if TYPE_CHECKING:
    from structlog.typing import Processor

#: The accepted values of ``--log-format``.
LOG_FORMATS: tuple[str, ...] = ("text", "json")

#: The default log format: human-readable text.
DEFAULT_LOG_FORMAT = "text"

#: Marks the handler this module installed, so it can be replaced.
_HANDLER_MARK = "_qtscreenshotter_handler"


def configure_logging(
    log_format: str = DEFAULT_LOG_FORMAT,
    *,
    stream: TextIO | None = None,
    level: int = logging.INFO,
) -> None:
    """
    Route structlog and standard-library logging to one stderr handler.

    Standard-library records (SQLAlchemy, the app's own modules) are
    rendered by the same structlog formatter, so nothing bypasses it.

    Args:
        log_format: ``"text"`` for console lines, ``"json"`` for one JSON
            object per line.

    Keyword Args:
        stream: Where to write; defaults to the current ``sys.stderr``.
        level: The minimum level for this tool's own loggers; other libraries
            stay at WARNING.

    Raises:
        ValueError: If ``log_format`` is not one of :data:`LOG_FORMATS`.

    Side Effects:
        Configures structlog and replaces this module's root handler.

    """
    if log_format not in LOG_FORMATS:
        msg = f"unknown log format {log_format!r}; expected one of {LOG_FORMATS}"
        raise ValueError(msg)
    out = stream if stream is not None else sys.stderr
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
    ]
    if log_format == "json":
        shared += [
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.format_exc_info,
        ]
        renderer: Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=out.isatty())
    handler = logging.StreamHandler(out)
    setattr(handler, _HANDLER_MARK, True)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                renderer,
            ],
        )
    )
    root = logging.getLogger()
    for old in [h for h in root.handlers if getattr(h, _HANDLER_MARK, False)]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    logging.getLogger("qtscreenshotter").setLevel(level)
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """
    Return a structlog logger.

    Args:
        name: The logger name; defaults to the caller's module.

    Returns:
        The bound logger.

    """
    return structlog.stdlib.get_logger(name)


def message_of(line: str) -> str:
    """
    Reduce a log line to its human message.

    A JSON log line gives its ``event``; any other line is returned as is.

    Args:
        line: One line of a worker's standard error.

    Returns:
        The message text.

    """
    stripped = line.strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
        except ValueError:
            return stripped
        if isinstance(data, dict) and isinstance(data.get("event"), str):
            return data["event"]
    return stripped
