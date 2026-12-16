"""Command-line entry point for qtscreenshotter."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from qtscreenshotter.capture import add_capture_arguments
from qtscreenshotter.log import (
    DEFAULT_LOG_FORMAT,
    LOG_FORMATS,
    configure_logging,
    get_logger,
)

#: The module logger.
log = get_logger(__name__)

#: A command handler receives parsed arguments and returns an exit code.
Handler = Callable[[argparse.Namespace], int]

#: Subcommand names mapped to their help text.
COMMANDS: dict[str, str] = {
    "bootstrap": "create the shot list from existing screenshot PNGs",
    "check": "validate the shot list and scenes without capturing",
    "status": "report which screenshots are stale or missing",
    "accept": "record that every screenshot was reviewed, clearing 'stale'",
    "capture": "retake screenshots into the staging area",
    "promote": "copy staged screenshots into the documentation",
}

#: Handlers registered by later modules, keyed by command name.
_HANDLERS: dict[str, Handler] = {}


def register_handler(command: str, handler: Handler) -> None:
    """
    Register the handler for a subcommand.

    Args:
        command: One of :data:`COMMANDS`.
        handler: Callable taking the parsed namespace and returning an exit code.

    Side Effects:
        Replaces any previously registered handler for ``command``.

    """
    _HANDLERS[command] = handler


def build_parser() -> argparse.ArgumentParser:
    """
    Build the argument parser.

    Returns:
        The configured top-level parser.

    """
    parser = argparse.ArgumentParser(
        prog="qtscreenshotter",
        description="Retake documentation screenshots of the app.",
    )
    parser.add_argument(
        "--shotlist",
        type=Path,
        default=Path("doc/screenshots.toml"),
        help="path to the shot list (default: doc/screenshots.toml)",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="repository root (default: current directory)",
    )
    parser.add_argument(
        "--log-format",
        choices=LOG_FORMATS,
        default=DEFAULT_LOG_FORMAT,
        help="log output: human-readable text (default) or one JSON object per line",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, help_text in COMMANDS.items():
        subparser = sub.add_parser(name, help=help_text, description=help_text)
        if name == "capture":
            add_capture_arguments(subparser)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """
    Run the command line.

    Args:
        argv: Arguments excluding the program name; defaults to ``sys.argv``.

    Returns:
        The process exit code.

    """
    args = build_parser().parse_args(argv)
    configure_logging(args.log_format)
    handler = _HANDLERS.get(args.command)
    if handler is None:
        log.error("not implemented", command=args.command)
        return 2
    return handler(args)


def _register_commands() -> None:
    """
    Register the handlers of the implemented commands.

    Side Effects:
        Populates the handler registry.

    """
    from qtscreenshotter.bootstrap import run_bootstrap  # noqa: PLC0415
    from qtscreenshotter.capture import run_capture, run_promote  # noqa: PLC0415
    from qtscreenshotter.check import run_check  # noqa: PLC0415
    from qtscreenshotter.status import run_accept, run_status  # noqa: PLC0415

    register_handler("bootstrap", run_bootstrap)
    register_handler("check", run_check)
    register_handler("status", run_status)
    register_handler("accept", run_accept)
    register_handler("capture", run_capture)
    register_handler("promote", run_promote)


_register_commands()


if __name__ == "__main__":
    sys.exit(main())
