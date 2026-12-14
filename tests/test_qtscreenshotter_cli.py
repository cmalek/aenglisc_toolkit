"""Tests for the qtscreenshotter command-line shell."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from qtscreenshotter.cli import main

EXIT_USAGE = 2
COMMANDS = ("bootstrap", "check", "status", "capture", "promote")


def test_help_lists_all_commands(capsys: pytest.CaptureFixture[str]) -> None:
    """``--help`` exits 0 and names every subcommand."""
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for command in COMMANDS:
        assert command in out


def test_unknown_command_exits_2() -> None:
    """An unknown subcommand is a usage error."""
    with pytest.raises(SystemExit) as exc:
        main(["nonsense"])
    assert exc.value.code == EXIT_USAGE


def test_unregistered_handler_exits_2(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A known command without a handler reports "not implemented"."""
    monkeypatch.setattr("qtscreenshotter.cli._HANDLERS", {})
    assert main(["status"]) == EXIT_USAGE
    assert "not implemented" in capsys.readouterr().err


def test_entry_point_declared() -> None:
    """Pyproject declares the console script."""
    root = Path(__file__).resolve().parent.parent
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["scripts"]["qtscreenshotter"] == "qtscreenshotter.cli:main"
