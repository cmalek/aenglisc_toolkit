"""Tests for the LogEntry data model."""
# ruff: noqa: S101

import time
from datetime import datetime

import pytest
from oeapp.models.log_entry import TIMESTAMP_FORMAT, LogEntry

TRACE = (
    "Traceback (most recent call last):\n"
    '  File "x.py", line 1, in f\n'
    "OSError: [Errno 30] x"
)


def _entry(**record):
    return LogEntry.from_record(record)


def test_fields_exclude_reserved_keys_and_keep_order():
    entry = _entry(
        zeta="1",
        event="e",
        alpha="2",
        level="info",
        timestamp="2026-01-01T00:00:00Z",
        logger="L",
        mid="3",
    )
    assert entry.fields == (("zeta", "1"), ("alpha", "2"), ("mid", "3"))


def test_export_pairs_include_logger_in_dict_order():
    entry = _entry(
        backup_path="x",
        event="e",
        level="info",
        logger="L",
        timestamp="2026-01-01T00:00:00Z",
    )
    assert entry.export_pairs == (("backup_path", "x"), ("logger", "L"))
    assert (
        entry.export_line()
        == "[2026-01-01T00:00:00Z] INFO     e backup_path=x logger=L"
    )


def test_export_line_uses_raw_level_and_pads_bare_records():
    warn = _entry(timestamp="T", level="warn", event="e")
    assert warn.export_line().startswith("[T] WARN     ")
    bare = _entry(timestamp="T", event="e")
    assert bare.export_line().startswith("[T] " + " " * 8)


@pytest.mark.parametrize(
    ("raw", "level", "text"),
    [
        ("warn", "warning", "WARNING"),
        ("exception", "error", "ERROR"),
        ("WARNING", "warning", "WARNING"),
        ("notset", None, "—"),
        ("", None, "—"),
        (None, None, "—"),
    ],
)
def test_level_normalisation(raw, level, text):
    record = {"event": "e"}
    if raw is not None:
        record["level"] = raw
    entry = LogEntry.from_record(record)
    assert entry.level == level
    assert entry.level_text == text
    if level is None:
        assert entry.rank() is None
    else:
        assert entry.rank() is not None


def test_bare_record_has_none_level_logger_timestamp():
    entry = _entry(event="e")
    assert entry.level is None
    assert entry.logger is None
    assert entry.timestamp is None
    assert entry.timestamp_text() == ""
    assert entry.raw_timestamp == ""
    assert entry.raw_level == ""


def test_non_string_values_are_str():
    entry = _entry(event="e", a=[1, 2], b={"k": 1}, c=None)
    assert entry.fields == (("a", "[1, 2]"), ("b", "{'k': 1}"), ("c", "None"))


def test_naive_timestamp_is_read_as_utc_and_converted_for_local(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        entry = _entry(event="e", timestamp="2026-01-01T09:00:00")
        assert entry.timestamp_text() == "2026-01-01 09:00:00.000000"
        assert entry.timestamp_text(local=True) == "2026-01-01 04:00:00.000000"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_aware_timestamp_has_microseconds_and_local_conversion():
    ts = "2026-11-29T19:52:53.327359Z"
    entry = _entry(event="e", timestamp=ts)
    assert entry.timestamp_text() == "2026-11-29 19:52:53.327359"
    want = datetime.fromisoformat(ts).astimezone().strftime(TIMESTAMP_FORMAT)
    assert entry.timestamp_text(local=True) == want


def test_unparseable_timestamp_is_shown_raw():
    entry = _entry(event="e", timestamp="not a date")
    assert entry.timestamp is None
    assert entry.timestamp_text() == "not a date"
    assert entry.timestamp_text(local=True) == "not a date"


def test_search_text_contains_event_pairs_and_logger_lowercased():
    entry = _entry(event="Hello", Key="Val", logger="My.Logger")
    assert entry.search_text == "hello\nkey=val\nmy.logger"


def test_logger_named_field_is_shadowed_in_fields_but_kept_in_export_pairs():
    entry = _entry(event="e", logger="real")
    assert entry.logger == "real"
    assert ("logger", "real") not in entry.fields
    assert ("logger", "real") in entry.export_pairs


def test_multiline_exception_becomes_a_detail_not_a_field():
    entry = _entry(event="e", exception=TRACE, other="o")
    assert entry.details == (("exception", TRACE),)
    assert entry.fields == (("other", "o"),)
    assert entry.display_text == (
        "e exception=Traceback (most recent call last): … OSError: [Errno 30] x other=o"
    )


def test_single_line_exception_stays_an_ordinary_field():
    entry = _entry(event="e", exception="boom")
    assert entry.details == ()
    assert entry.fields == (("exception", "boom"),)
    assert entry.display_text == "e exception=boom"


def test_multiline_text_oe_stays_an_ordinary_field():
    entry = _entry(event="e", text_oe="a\nb")
    assert entry.details == ()
    assert entry.fields == (("text_oe", "a\nb"),)


def test_summarise_first_and_last_line():
    assert LogEntry.summarise(TRACE).startswith("Traceback (most recent call last): … ")
    assert LogEntry.summarise(TRACE).endswith("OSError: [Errno 30] x")
    assert LogEntry.summarise(TRACE) == (
        "Traceback (most recent call last): … OSError: [Errno 30] x"
    )
    assert LogEntry.summarise("only") == "only"
    assert LogEntry.summarise("\n\na\n\n\nb\n\n") == "a … b"


def test_search_text_finds_text_inside_a_traceback():
    entry = _entry(event="e", exception=TRACE)
    assert 'file "x.py", line 1' in entry.search_text


def test_export_pairs_keep_full_traceback_text():
    entry = _entry(event="e", exception=TRACE)
    assert entry.export_pairs == (("exception", TRACE),)
    assert TRACE in entry.export_line()
