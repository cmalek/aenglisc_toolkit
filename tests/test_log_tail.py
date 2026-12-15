"""Tests for the LogTail service."""

import json
from pathlib import Path

import pytest
from oeapp.models.log_entry import MAX_LOG_ROWS
from oeapp.services.log_tail import LogTail


def _line(i: int) -> str:
    return json.dumps({"event": f"e{i}"}) + "\n"


def _write(path: Path, lines: list[str]) -> None:
    path.write_text("".join(lines), encoding="utf-8")


def _append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(text)


def test_load_initial_missing_file_is_empty(tmp_path: Path) -> None:
    assert LogTail(tmp_path / "missing.jsonl").load_initial() == []


def test_load_initial_returns_last_1000_parsed_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(i) for i in range(1500)])
    calls = 0
    real = json.loads

    def counting(*args, **kwargs):
        nonlocal calls
        calls += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(json, "loads", counting)
    events = LogTail(path).load_initial()
    assert len(events) == MAX_LOG_ROWS == 1000
    assert events[0]["event"] == "e500"
    assert events[-1]["event"] == "e1499"
    assert calls <= 1000


def test_invalid_and_non_dict_lines_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(1), "not json\n", "[1, 2]\n", "\n", _line(2)])
    events = LogTail(path).load_initial()
    assert [e["event"] for e in events] == ["e1", "e2"]


def test_poll_returns_only_new_lines(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(1)])
    tail = LogTail(path)
    tail.load_initial()
    _append(path, _line(2) + _line(3))
    events, reset = tail.poll()
    assert [e["event"] for e in events] == ["e2", "e3"]
    assert reset is False


def test_poll_no_change_returns_empty(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(1)])
    tail = LogTail(path)
    tail.load_initial()
    assert tail.poll() == ([], False)


def test_poll_reloads_after_truncation(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(i) for i in range(10)])
    tail = LogTail(path)
    tail.load_initial()
    _write(path, [_line(99)])
    events, reset = tail.poll()
    assert reset is True
    assert [e["event"] for e in events] == ["e99"]


def test_poll_reloads_after_rotation_to_a_larger_file(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(1)])
    tail = LogTail(path)
    tail.load_initial()
    new = tmp_path / "new.jsonl"
    _write(new, [_line(i) for i in range(20)])
    new.replace(path)
    events, reset = tail.poll()
    assert reset is True
    assert len(events) == 20


def test_poll_keeps_a_partial_last_line_for_the_next_poll(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [])
    tail = LogTail(path)
    tail.load_initial()
    _append(path, '{"event": "a"}\n{"event": "b')
    events, reset = tail.poll()
    assert [e["event"] for e in events] == ["a"]
    assert reset is False
    _append(path, '"}\n')
    events, _ = tail.poll()
    assert [e["event"] for e in events] == ["b"]


def test_pathologically_nested_line_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    path.write_text("[" * 100_000 + "\n" + _line(1), encoding="utf-8")
    events = LogTail(path).load_initial()
    assert [e["event"] for e in events] == ["e1"]


def test_crlf_line_endings_are_parsed(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    path.write_bytes(b'{"event": "a"}\r\n{"event": "b"}\r\n')
    tail = LogTail(path)
    assert [e["event"] for e in tail.load_initial()] == ["a", "b"]
    with path.open("ab") as fh:
        fh.write(b'{"event": "c"}\r\n')
    events, reset = tail.poll()
    assert [e["event"] for e in events] == ["c"]
    assert reset is False


def test_non_utf8_bytes_are_replaced_not_fatal(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    path.write_bytes(b'{"event": "caf\xe9"}\n' + _line(2).encode())
    events = LogTail(path).load_initial()
    assert [e["event"] for e in events] == ["caf�", "e2"]


def test_poll_after_file_removed_returns_nothing(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    _write(path, [_line(1)])
    tail = LogTail(path)
    tail.load_initial()
    path.unlink()
    assert tail.poll() == ([], False)
