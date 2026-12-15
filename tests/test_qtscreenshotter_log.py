"""Logging contract of qtscreenshotter: structlog only, text or JSON."""

from __future__ import annotations

import ast
import json
import logging
from pathlib import Path

import pytest

from qtscreenshotter.cli import build_parser, main
from qtscreenshotter.log import (
    DEFAULT_LOG_FORMAT,
    configure_logging,
    get_logger,
    message_of,
)

PACKAGE = Path(__file__).resolve().parents[1] / "qtscreenshotter"


def test_default_log_format_is_text() -> None:
    args = build_parser().parse_args(["status"])
    assert args.log_format == DEFAULT_LOG_FORMAT == "text"


def test_json_format_emits_one_json_object_per_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("json")
    get_logger("qtscreenshotter.t").info("hello", shot="light")
    record = json.loads(capsys.readouterr().err.strip())
    assert record["event"] == "hello"
    assert record["shot"] == "light"
    assert record["level"] == "info"
    assert "timestamp" in record


def test_text_format_is_not_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("text")
    get_logger("qtscreenshotter.t").info("hello", shot="light")
    line = capsys.readouterr().err.strip()
    assert "hello" in line
    assert "shot=light" in line
    assert not line.startswith("{")


def test_stdlib_records_go_through_structlog(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("json")
    logging.getLogger("some.library").warning("from stdlib")
    record = json.loads(capsys.readouterr().err.strip())
    assert record["event"] == "from stdlib"
    assert record["logger"] == "some.library"


def test_unknown_format_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown log format"):
        configure_logging("xml")


def test_cli_flag_selects_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "screenshots.toml").write_text("", encoding="utf-8")
    args = ["--repo", str(tmp_path), "--log-format", "json", "bootstrap"]
    assert main(args) == 1  # shot list already exists
    record = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert record["event"] == "shot list already exists"


def test_message_of_unwraps_json_and_passes_text_through() -> None:
    assert message_of(json.dumps({"event": "boom", "level": "error"})) == "boom"
    assert message_of("  plain text \n") == "plain text"
    assert message_of("{not json") == "{not json"


def test_package_never_uses_stdlib_logging_or_raw_streams() -> None:
    offenders: list[str] = []
    for path in PACKAGE.rglob("*.py"):
        if path.name == "log.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                a.name == "logging" for a in node.names
            ):
                offenders.append(f"{path.name}: import logging")
            if (
                isinstance(node, ast.Attribute)
                and node.attr in {"write", "print"}
                and isinstance(node.value, ast.Attribute)
                and node.value.attr in {"stdout", "stderr"}
            ):
                offenders.append(f"{path.name}:{node.lineno}: {node.value.attr}.write")
    assert offenders == []
