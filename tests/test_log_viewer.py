"""Tests for the log viewer dialog, its table model and its filter proxy."""
# ruff: noqa: S101, PLR2004, ARG001, ARG005, PTH123

import json
import re
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import oeapp
import pytest
from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.ui.dialogs.log_message_layout import ItemKind
from oeapp.ui.dialogs.log_row_height_sync import RowHeightSync
from oeapp.ui.dialogs.log_row_painters import mono_font
from oeapp.ui.dialogs.log_scroll_anchor import ScrollAnchor
from oeapp.ui.dialogs.log_toolbar import LogStatusBar
from oeapp.ui.dialogs.log_viewer import SCROLLBAR_WIDTH, LogViewerDialog
from oeapp.ui.menus import ViewMenu
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QItemSelectionModel,
    QModelIndex,
    QPoint,
    QRect,
    Qt,
)
from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QHeaderView
from shiboken6 import isValid

FMT = "%Y-%m-%d %H:%M:%S.%f"


@pytest.fixture
def log_file(tmp_path):
    """Create a temporary log file for testing."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    log_path = log_dir / "aenglisc_toolkit.log.json"

    logs = [
        {"timestamp": "2026-01-01T10:00:00Z", "level": "info", "event": "First log"},
        {
            "timestamp": "2026-01-01T10:01:00Z",
            "level": "warning",
            "event": "Second log",
            "user": "alice",
        },
        {
            "timestamp": "2026-01-01T10:02:00Z",
            "level": "error",
            "event": "Third log",
            "status": 500,
        },
    ]

    with open(log_path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(log) + "\n" for log in logs)

    return log_path


def _line(ts, event="m", level="info", **extra):
    log = {"level": level, "event": event, **extra}
    if ts is not None:
        log["timestamp"] = ts
    return log


def _newest_first(model):
    proxy = LogFilterProxy()
    proxy.setSourceModel(model)
    proxy.set_filter("", "DEBUG")
    proxy.sort(0, Qt.SortOrder.DescendingOrder)
    return proxy


def _messages(proxy):
    return [proxy.index(r, 2).data() for r in range(proxy.rowCount())]


def _dialog(qtbot, log_file, monkeypatch):
    monkeypatch.setattr(
        "oeapp.ui.dialogs.log_viewer.get_log_file_path", lambda: log_file
    )
    dialog = LogViewerDialog()
    qtbot.addWidget(dialog)
    return dialog


def test_log_table_model_keeps_file_order_and_formats():
    model = LogTableModel()
    model.set_logs(
        [
            _line("2026-01-01T10:00:00Z", "Info message"),
            _line("2026-01-01T10:01:00Z", "Error message", "error", extra="data"),
        ]
    )
    assert model.rowCount() == 2
    assert model.data(model.index(0, 2)) == "Info message"
    assert model.data(model.index(1, 2)) == "Error message extra=data"
    assert model.data(model.index(1, 1)) == "ERROR"
    assert model.data(model.index(1, 3)) == ""


def test_log_filter_proxy_filters_text_and_level():
    model = LogTableModel()
    model.set_logs(
        [
            _line("2026-01-01T10:00:00Z", "Info message"),
            _line("2026-01-01T10:01:00Z", "Error message", "error", extra="data"),
        ]
    )
    proxy = _newest_first(model)
    proxy.set_filter("", "INFO")
    assert _messages(proxy) == ["Error message extra=data", "Info message"]

    proxy.set_filter("", "ERROR")
    assert _messages(proxy) == ["Error message extra=data"]

    proxy.set_filter("extra=data", "INFO")
    assert _messages(proxy) == ["Error message extra=data"]

    proxy.set_filter("INFO", "INFO")  # case-insensitive substring
    assert _messages(proxy) == ["Info message"]


def test_level_threshold_uses_standard_names():
    model = LogTableModel()
    model.set_logs(
        [
            _line("2026-01-01T10:00:00Z", "i", "info"),
            _line("2026-01-01T10:01:00Z", "w", "warning"),
            _line("2026-01-01T10:02:00Z", "e", "error"),
            _line("2026-01-01T10:03:00Z", "b", "bogus"),
        ]
    )
    proxy = _newest_first(model)
    proxy.set_filter("", "WARNING")
    assert sorted(_messages(proxy)) == ["b", "e", "w"]
    proxy.set_filter("", "WARN")
    assert sorted(_messages(proxy)) == ["b", "e", "w"]
    # A level the viewer does not know always passes the threshold.
    proxy.set_filter("", "INFO")
    assert "b" in _messages(proxy)
    proxy.set_filter("", "DEBUG")
    assert "b" in _messages(proxy)
    proxy.set_filter("", "")
    assert "b" in _messages(proxy)
    # An unknown threshold name means 0: everything shows.
    proxy.set_filter("", "nonsense")
    assert len(_messages(proxy)) == 4


def test_timestamp_display_has_microseconds():
    model = LogTableModel()
    a, b = "2026-11-29T19:52:53.327359Z", "2026-11-29T19:52:53.498824Z"
    model.set_logs([_line(a), _line(b)])
    assert model.data(model.index(0, 0)) == "2026-11-29 19:52:53.327359"
    assert model.data(model.index(1, 0)) == "2026-11-29 19:52:53.498824"
    model.set_display_local_time(True)
    for row, ts in enumerate((a, b)):
        want = datetime.fromisoformat(ts).astimezone().strftime(FMT)
        assert model.data(model.index(row, 0)) == want
        assert model.data(model.index(row, 0)).endswith(ts[-8:-1])


def test_proxy_is_newest_first_by_source_row():
    model = LogTableModel()
    model.set_logs(
        [
            _line("2026-11-29T19:52:53.100000Z", "a"),
            _line("2026-11-29T19:52:53.900000Z", "c"),
            {"event": "bare"},
            _line("2026-11-29T19:52:53.500000Z", "b"),
            _line("2026-11-29T19:52:54.000000Z", "d1"),
            _line("2026-11-29T19:52:54.000000Z", "d2"),
        ]
    )
    proxy = _newest_first(model)
    # Order is by source row, not by timestamp; a bare record keeps its place.
    assert _messages(proxy) == ["d2", "d1", "b", "bare", "c", "a"]
    proxy.sort(0, Qt.SortOrder.AscendingOrder)
    assert _messages(proxy) == ["a", "c", "bare", "b", "d1", "d2"]
    proxy.sort(0, Qt.SortOrder.DescendingOrder)
    assert _messages(proxy) == ["d2", "d1", "b", "bare", "c", "a"]


def test_naive_and_unparseable_timestamps_do_not_raise():
    model = LogTableModel()
    model.set_logs(
        [
            _line("2026-01-01T10:00:00Z", "utc"),
            _line("not a date", "bad"),
            _line(None, "missing"),
            _line("2026-01-01T09:00:00", "naive"),
        ]
    )
    for local in (False, True):
        model.set_display_local_time(local)
        for row in range(model.rowCount()):
            assert isinstance(model.data(model.index(row, 0)), str)
    assert model.data(model.index(1, 0)) == "not a date"
    assert model.data(model.index(2, 0)) == ""
    assert model.data(model.index(3, 0)) != ""


def test_local_time_toggle_does_not_reorder_rows(monkeypatch):
    """
    Order follows the source rows in both display modes.

    The timestamps mix UTC offsets and straddle midnight in New York, so a sort
    on the displayed text would reorder them when the toggle changes.
    """
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        model = LogTableModel()
        model.set_logs(
            [
                _line("2026-12-31T23:59:59.900000Z", "a"),
                _line("2027-01-01T00:00:00.000001Z", "b"),
                _line("2026-12-31T23:59:59.100000Z", "c"),
                _line("2026-12-31T23:00:00-05:00", "d"),  # 2027-01-01 04:00Z
                _line("2027-01-01T01:00:00+02:00", "e"),  # 2026-12-31 23:00Z
            ]
        )
        proxy = _newest_first(model)
        newest_first = ["e", "d", "c", "b", "a"]
        assert _messages(proxy) == newest_first
        utc_text = proxy.index(3, 0).data()  # row b, written in UTC
        model.set_display_local_time(True)
        assert proxy.index(3, 0).data() != utc_text  # the toggle took effect
        assert _messages(proxy) == newest_first
        proxy.sort(0, Qt.SortOrder.AscendingOrder)
        assert _messages(proxy) == newest_first[::-1]
    finally:
        monkeypatch.undo()
        time.tzset()


def test_add_logs_trims_oldest_rows_and_emits_remove():
    model = LogTableModel()
    model._max_lines = 3
    model.set_logs(
        [_line("2026-01-01T10:00:00Z", "a"), _line("2026-01-01T10:01:00Z", "b")]
    )
    removed = []
    model.rowsRemoved.connect(lambda *a: removed.append(a))
    model.add_logs([_line(f"2026-01-01T11:0{i}:00Z", f"n{i}") for i in range(5)])
    assert [model.data(model.index(r, 2)) for r in range(model.rowCount())] == [
        "n2",
        "n3",
        "n4",
    ]
    assert removed


def test_add_logs_appends_without_reset():
    model = LogTableModel()
    model.set_logs([_line("2026-01-01T10:00:00Z", "a")])
    resets = []
    inserts = []
    model.modelReset.connect(lambda: resets.append(1))
    model.rowsInserted.connect(lambda *a: inserts.append(a))
    model.add_logs(
        [_line("2026-01-01T10:01:00Z", "b"), _line("2026-01-01T10:02:00Z", "c")]
    )
    assert resets == []
    assert len(inserts) == 1
    assert model.rowCount() == 3


def test_log_viewer_dialog_initial_load(qtbot, log_file, monkeypatch):
    """Test that LogViewerDialog loads initial logs, newest first."""
    dialog = _dialog(qtbot, log_file, monkeypatch)
    assert dialog.proxy.rowCount() == 3
    assert dialog.proxy.index(0, 2).data() == "Third log status=500"
    assert dialog.proxy.index(1, 2).data() == "Second log user=alice"


def test_default_sort_is_newest_first(qtbot, log_file, monkeypatch):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    assert _messages(dialog.proxy)[0] == "Third log status=500"
    assert dialog.proxy.mapToSource(dialog.proxy.index(0, 0)).row() == 2


def test_log_viewer_dialog_filtering(qtbot, log_file, monkeypatch):
    """Test UI filtering controls."""
    dialog = _dialog(qtbot, log_file, monkeypatch)

    dialog.search_input.setText("Second")
    assert dialog.proxy.rowCount() == 1
    assert dialog.proxy.index(0, 2).data() == "Second log user=alice"

    dialog.search_input.setText("")
    dialog.set_level("ERROR")
    assert dialog.proxy.rowCount() == 1
    assert dialog.proxy.index(0, 2).data() == "Third log status=500"


def test_log_viewer_local_time(qtbot, log_file, monkeypatch):
    """Test local time toggle and dataChanged signal."""
    dialog = _dialog(qtbot, log_file, monkeypatch)

    utc_time = dialog.proxy.index(0, 0).data()
    assert "2026-01-01 10:02:00" in utc_time

    dialog.local_time_btn.click()
    assert dialog.model.display_local_time is True

    local_time = dialog.proxy.index(0, 0).data()
    assert local_time is not None
    assert local_time != ""


def test_log_viewer_live_update(qtbot, log_file, monkeypatch):
    """Test live update with new log lines."""
    dialog = _dialog(qtbot, log_file, monkeypatch)
    assert dialog.proxy.rowCount() == 3

    new_log = {"timestamp": "2026-01-01T10:03:00Z", "level": "info", "event": "New log"}
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(new_log) + "\n")
    dialog.update_logs()

    assert dialog.proxy.rowCount() == 4
    assert dialog.proxy.index(0, 2).data() == "New log"


def test_live_update_keeps_selection(qtbot, log_file, monkeypatch):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.table_view.selectRow(1)
    assert dialog.proxy.index(1, 2).data() == "Second log user=alice"
    new_log = {"timestamp": "2026-01-01T10:03:00Z", "level": "info", "event": "New log"}
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(new_log) + "\n")
    dialog.update_logs()
    rows = dialog.table_view.selectionModel().selectedRows()
    assert len(rows) == 1
    assert dialog.proxy.index(rows[0].row(), 2).data() == "Second log user=alice"


def _export(dialog, tmp_path, monkeypatch):
    export_path = tmp_path / "exported_logs.txt"
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(export_path), "Text Files (*.txt)"),
    )
    dialog.on_export_clicked()
    return export_path.read_text(encoding="utf-8").splitlines()


def test_log_viewer_export(qtbot, log_file, tmp_path, monkeypatch):
    """Test log export functionality."""
    dialog = _dialog(qtbot, log_file, monkeypatch)
    content = "\n".join(_export(dialog, tmp_path, monkeypatch))
    assert "First log" in content
    assert "Second log user=alice" in content
    assert "Third log status=500" in content


def test_export_with_filter_writes_only_visible_rows_in_display_order(
    qtbot, log_file, tmp_path, monkeypatch
):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.set_level("WARNING")
    dialog.search_input.setText("log")
    lines = _export(dialog, tmp_path, monkeypatch)
    assert len(lines) == 2
    assert "Third log" in lines[0]
    assert "Second log" in lines[1]


def test_export_selected_rows_non_contiguous_multi_column(
    qtbot, log_file, tmp_path, monkeypatch
):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.set_level("DEBUG")
    sm = dialog.table_view.selectionModel()
    for row in (0, 2):  # newest and oldest; middle row skipped
        for col in range(3):
            sm.select(
                dialog.proxy.index(row, col), QItemSelectionModel.SelectionFlag.Select
            )
    lines = _export(dialog, tmp_path, monkeypatch)
    assert len(lines) == 2
    assert "Third log" in lines[0]
    assert "First log" in lines[1]


def test_export_uses_rows_chosen_before_the_save_dialog_opens(
    qtbot, log_file, tmp_path, monkeypatch
):
    """A live append while the save dialog is open must not change what is exported."""
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.set_level("DEBUG")
    dialog.table_view.selectRow(1)  # "Second log", with newest-first order
    export_path = tmp_path / "chosen.txt"

    def fake_save(*args, **kwargs):
        dialog.model.add_logs(
            [
                {"timestamp": "2026-01-01T11:00:00Z", "level": "info", "event": "n1"},
                {"timestamp": "2026-01-01T11:01:00Z", "level": "info", "event": "n2"},
            ]
        )
        return (str(export_path), "Text Files (*.txt)")

    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName", fake_save)
    dialog.on_export_clicked()
    lines = export_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert "Second log" in lines[0]


def _screen(monkeypatch, rect):
    monkeypatch.setattr(
        ScreenFit, "for_widget", classmethod(lambda cls, widget: ScreenFit(rect))
    )


def test_dialog_geometry_clamped_on_a_small_screen(qtbot, log_file, monkeypatch):
    _screen(monkeypatch, QRect(0, 0, 600, 400))
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.width() <= int(600 * 0.9)
    assert dialog.height() <= int(400 * 0.9)


def test_log_table_model_ignores_invalid_index():
    model = LogTableModel()
    assert model.data(QModelIndex()) is None
    assert model.get_log_at(5) is None


def _proxy_for(records, text="", level="DEBUG"):
    model = LogTableModel()
    model.set_logs(records)
    proxy = _newest_first(model)
    proxy.set_filter(text, level)
    return proxy


def test_bare_and_unknown_levels_pass_any_level_filter():
    records = [
        {"event": "bare"},
        _line("2026-01-01T10:00:00Z", "odd", "bogus"),
        _line("2026-01-01T10:00:00Z", "low", "info"),
        _line("2026-01-01T10:00:00Z", "high", "critical"),
    ]
    proxy = _proxy_for(records, level="CRITICAL")
    assert sorted(_messages(proxy)) == ["bare", "high", "odd"]


def test_filter_matches_key_value_and_logger():
    records = [
        _line("2026-01-01T10:00:00Z", "a", user="alice", logger="oeapp.backup"),
        _line("2026-01-01T10:00:01Z", "b", user="bob"),
    ]
    assert _messages(_proxy_for(records, "user=alice")) == ["a user=alice"]
    assert _messages(_proxy_for(records, "OEAPP.backup")) == ["a user=alice"]
    assert _messages(_proxy_for(records, "user=")) == ["b user=bob", "a user=alice"]


def test_filter_matches_old_english_without_folding():
    records = [_line("2026-01-01T10:00:00Z", "e", text="þe")]
    assert _messages(_proxy_for(records, "þe")) == ["e text=þe"]
    assert _messages(_proxy_for(records, "Þe")) == ["e text=þe"]
    assert _messages(_proxy_for(records, "pe")) == []


def test_level_display_role_is_upper_case():
    model = LogTableModel()
    model.set_logs([_line("2026-01-01T10:00:00Z", "e", "warn"), {"event": "b"}])
    assert model.data(model.index(0, 1)) == "WARNING"
    assert model.data(model.index(1, 1)) == "—"


def test_message_display_role_contains_fields():
    model = LogTableModel()
    model.set_logs([_line("2026-01-01T10:00:00Z", "Third", "error", status=500)])
    assert "status=500" in model.data(model.index(0, 2))


def test_entry_role_returns_the_entry_for_every_column():
    model = LogTableModel()
    model.set_logs([_line("2026-01-01T10:00:00Z", "e")])
    entry = model.get_log_at(0)
    assert entry is not None
    for column in range(model.columnCount()):
        assert model.data(model.index(0, column), LogTableModel.ENTRY_ROLE) is entry


def test_header_data_shows_utc_then_local_and_static_arrow():
    model = LogTableModel()
    changed = []
    model.headerDataChanged.connect(lambda *a: changed.append(a))
    horizontal = Qt.Orientation.Horizontal
    assert model.headerData(0, horizontal) == "Timestamp (UTC) ▾"
    assert [model.headerData(i, horizontal) for i in (1, 2, 3)] == [
        "Level",
        "Message",
        "Logger",
    ]
    model.set_display_local_time(True)
    assert model.headerData(0, horizontal) == "Timestamp (local) ▾"
    assert changed == [(horizontal, 0, 0)]


# ---------------------------------------------------------------------------
# The Scriptorium Logs window (ADR 0038 D1, D6, D8 to D10)
# ---------------------------------------------------------------------------

#: A traceback as ``format_exc_info`` writes it.
TRACEBACK = (
    "Traceback (most recent call last):\n"
    '  File "backup.py", line 12, in run\n'
    "OSError: [Errno 30] Read-only file system"
)
#: Mono sample the Timestamp column must hold (ADR 0038 D6).
STAMP_SAMPLE = "2026-12-11 19:14:33.015599"


def _write(path, records, tail=""):
    with open(path, "w", encoding="utf-8") as f:
        for record in records:
            text = record if isinstance(record, str) else json.dumps(record)
            f.write(text + "\n")
        f.write(tail)


def _append(path, records):
    with open(path, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(record) + "\n" for record in records)


def _shown(qtbot, dialog):
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: not dialog.row_heights._timer.isActive())
    return dialog


def _many(i, level="info"):
    return {
        "timestamp": f"2026-12-11T19:{i // 60 % 60:02d}:{i % 60:02d}Z",
        "level": level,
        "event": f"event.{i}",
        "path": "/segment/of/a/long/path" * (1 + i % 9),
    }


def _row_of(dialog, entry):
    for row in range(dialog.proxy.rowCount()):
        if dialog.proxy.index(row, 0).data(LogTableModel.ENTRY_ROLE) is entry:
            return row
    raise AssertionError(entry)


def _item_point(dialog, row, kind):
    """Centre of the first item of ``kind`` in a row's Message cell."""
    index = dialog.proxy.index(row, 2)
    entry = index.data(LogTableModel.ENTRY_ROLE)
    content = dialog.delegate.content_rect(2, dialog.table_view.visualRect(index))
    items = dialog.row_heights.geometry_for(entry).items
    item = next(item for item in items if item.kind is kind)
    line = item.layout.lineAt(0)
    return QPoint(
        int(content.left() + item.x + line.naturalTextWidth() / 2),
        int(content.top() + item.y + line.height() / 2),
    )


@pytest.fixture
def detail_file(tmp_path):
    """A log with a plain record (oldest) and a record with a traceback."""
    path = tmp_path / "detail.log.json"
    _write(
        path,
        [
            {
                "timestamp": "2026-12-11T19:14:30Z",
                "level": "info",
                "event": "plain.event",
                "user": "alice",
            },
            {
                "timestamp": "2026-12-11T19:14:33Z",
                "level": "error",
                "event": "backup.failed",
                "exception": TRACEBACK,
            },
        ],
    )
    return path


@pytest.fixture
def opened(monkeypatch):
    """Record each Log entry dialog the window opens instead of showing it."""
    calls = []

    class Recorder:
        def __init__(self, entry, parent=None, *, local_time=False):
            calls.append((entry.event, parent, local_time))

        def exec(self):
            calls.append("exec")
            return 0

        def deleteLater(self):  # noqa: N802
            pass

    monkeypatch.setattr("oeapp.ui.dialogs.log_viewer.LogEntryDialog", Recorder)
    return calls


@pytest.fixture
def detail_dialog(qtbot, detail_file, monkeypatch):
    _screen(monkeypatch, QRect(0, 0, 1280, 720))
    return _shown(qtbot, _dialog(qtbot, detail_file, monkeypatch))


def test_object_name_and_default_geometry_fits_1280x720(qtbot, log_file, monkeypatch):
    available = QRect(0, 25, 1280, 695)
    _screen(monkeypatch, available)
    dialog = _shown(qtbot, _dialog(qtbot, log_file, monkeypatch))
    assert dialog.objectName() == "logs_dialog"
    assert not dialog.isModal()
    assert (dialog.width(), dialog.height()) == (920, 620)
    assert available.contains(dialog.geometry())
    assert dialog.minimumWidth() >= 600


def test_header_text_and_static_arrow(qtbot, log_file, monkeypatch):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    view = dialog.table_view
    header = view.horizontalHeader()
    horizontal = Qt.Orientation.Horizontal
    assert dialog.proxy.headerData(0, horizontal) == "Timestamp (UTC) ▾"
    dialog.local_time_btn.click()
    assert dialog.proxy.headerData(0, horizontal) == "Timestamp (local) ▾"
    assert not header.sectionsClickable()
    assert not header.isSortIndicatorShown()
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    assert header.defaultAlignment() == left
    align = Qt.ItemDataRole.TextAlignmentRole
    assert dialog.proxy.headerData(3, horizontal, align) == right
    assert dialog.proxy.headerData(2, horizontal, align) is None
    assert not view.isSortingEnabled()
    assert view.verticalHeader().isHidden()
    font = header.font()
    assert font.capitalization() == QFont.Capitalization.AllUppercase
    assert font.letterSpacingType() == QFont.SpacingType.PercentageSpacing
    assert font.letterSpacing() == 108
    assert font.pixelSize() == 11
    assert font.weight() == QFont.Weight.DemiBold
    assert header.viewport().font().capitalization() == QFont.AllUppercase


def test_columns_fixed_widths_and_timestamp_fits_text(qtbot, log_file, monkeypatch):
    _screen(monkeypatch, QRect(0, 0, 1280, 720))
    dialog = _shown(qtbot, _dialog(qtbot, log_file, monkeypatch))
    view = dialog.table_view
    header = view.horizontalHeader()
    advance = QFontMetricsF(mono_font(12)).horizontalAdvance(STAMP_SAMPLE)
    assert view.columnWidth(0) >= max(190, advance) + 23
    assert view.columnWidth(1) == 70 + 14
    assert view.columnWidth(3) == 170 + 23
    fixed, stretch = QHeaderView.ResizeMode.Fixed, QHeaderView.ResizeMode.Stretch
    modes = [header.sectionResizeMode(c) for c in range(4)]
    assert modes == [fixed, fixed, stretch, fixed]
    assert view.columnWidth(2) >= 240
    dialog.resize(dialog.minimumWidth(), dialog.height())
    qtbot.wait(20)
    assert view.columnWidth(2) >= 240


def test_live_toggle_updates_status_text(qtbot, log_file, monkeypatch):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    assert dialog.live_btn.isChecked()
    assert dialog.status_bar.text() == LogStatusBar.LIVE_TEXT
    dialog.live_btn.click()
    assert not dialog.live_btn.isChecked()
    assert dialog.status_bar.text() == LogStatusBar.PAUSED_TEXT
    _append(log_file, [_line("2026-01-01T10:05:00Z", "While paused")])
    dialog.update_logs()
    assert dialog.proxy.rowCount() == 3
    dialog.live_btn.click()  # turning Live on catches up at once
    assert dialog.status_bar.text() == LogStatusBar.LIVE_TEXT
    assert dialog.proxy.rowCount() == 4
    assert dialog.proxy.index(0, 2).data() == "While paused"


def test_dialog_with_only_bare_records_shows_them(qtbot, tmp_path, monkeypatch):
    path = tmp_path / "bare.log.json"
    _write(path, [{"event": "Context impl SQLiteImpl."}, {"event": "Will assume."}])
    dialog = _dialog(qtbot, path, monkeypatch)
    assert dialog.level_name == "INFO"
    assert _messages(dialog.proxy) == ["Will assume.", "Context impl SQLiteImpl."]


def test_empty_and_missing_log_file_show_no_rows(qtbot, tmp_path, monkeypatch):
    empty = tmp_path / "empty.log.json"
    empty.write_text("", encoding="utf-8")
    assert _dialog(qtbot, empty, monkeypatch).proxy.rowCount() == 0
    missing = tmp_path / "missing.log.json"
    dialog = _dialog(qtbot, missing, monkeypatch)
    assert dialog.proxy.rowCount() == 0
    dialog.update_logs()
    assert dialog.proxy.rowCount() == 0
    _write(missing, [_line("2026-01-01T10:00:00Z", "created later")])
    dialog.update_logs()
    assert _messages(dialog.proxy) == ["created later"]


def test_non_object_json_lines_do_not_crash_the_window(qtbot, tmp_path, monkeypatch):
    path = tmp_path / "odd.log.json"
    _write(
        path,
        ["42", "[1]", '"text"', "null", json.dumps({"event": "bare"})],
        tail='{"event": "trunc',
    )
    dialog = _dialog(qtbot, path, monkeypatch)
    assert _messages(dialog.proxy) == ["bare"]
    with open(path, "a", encoding="utf-8") as f:
        f.write('ated"}\n7\n[2, 3]\n')
    dialog.update_logs()
    assert _messages(dialog.proxy) == ["truncated", "bare"]


def test_copy_puts_export_lines_in_display_order(qtbot, log_file, monkeypatch):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.local_time_btn.click()  # display changes; copied text does not
    view = dialog.table_view
    flags = (
        QItemSelectionModel.SelectionFlag.Select
        | QItemSelectionModel.SelectionFlag.Rows
    )
    for row in (2, 0):
        view.selectionModel().select(dialog.proxy.index(row, 0), flags)
    want = (
        "[2026-01-01T10:02:00Z] ERROR    Third log status=500\n"
        "[2026-01-01T10:00:00Z] INFO     First log"
    )
    assert [e.event for e in view.selected_entries()] == ["Third log", "First log"]
    clipboard = QGuiApplication.clipboard()
    clipboard.setText("")
    view.copy_selected()
    assert clipboard.text() == want
    clipboard.setText("")
    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert clipboard.text() == want


def test_row_height_sync_attaches_before_scroll_anchor(qtbot, log_file, monkeypatch):
    order = []
    sync_attach, anchor_attach = RowHeightSync.attach, ScrollAnchor.attach

    def sync(self):
        order.append("sync")
        sync_attach(self)

    def anchor(self):
        order.append("anchor")
        anchor_attach(self)

    monkeypatch.setattr(RowHeightSync, "attach", sync)
    monkeypatch.setattr(ScrollAnchor, "attach", anchor)
    _dialog(qtbot, log_file, monkeypatch)
    assert order == ["sync", "anchor"]


@pytest.fixture
def many(qtbot, tmp_path, monkeypatch):
    """A shown window over 500 rows of mixed heights, and its log file."""
    path = tmp_path / "many.log.json"
    _write(path, [_many(i) for i in range(500)])
    _screen(monkeypatch, QRect(0, 0, 1280, 720))
    dialog = _shown(qtbot, _dialog(qtbot, path, monkeypatch))
    return dialog, path


def _scroll_to_middle(qtbot, dialog):
    index = dialog.proxy.index(250, 2)
    dialog.table_view.scrollTo(index, dialog.table_view.ScrollHint.PositionAtTop)
    qtbot.wait(20)
    assert dialog.table_view.verticalScrollBar().value() > 0
    return index


def test_scroll_anchor_holds_view_when_scrolled_and_new_rows_arrive(qtbot, many):
    dialog, path = many
    view = dialog.table_view
    index = _scroll_to_middle(qtbot, dialog)
    entry = index.data(LogTableModel.ENTRY_ROLE)
    top = view.visualRect(index).top()
    _append(path, [_many(1000 + i) for i in range(5)])
    dialog.update_logs()
    qtbot.wait(50)
    row = _row_of(dialog, entry)
    assert row == 255
    assert abs(view.visualRect(dialog.proxy.index(row, 2)).top() - top) <= 1


def test_scroll_anchor_does_nothing_at_top(qtbot, many):
    dialog, path = many
    bar = dialog.table_view.verticalScrollBar()
    assert bar.value() == 0
    _append(path, [_many(1000 + i) for i in range(5)])
    dialog.update_logs()
    qtbot.wait(50)
    assert bar.value() == 0
    assert dialog.proxy.index(0, 2).data().startswith("event.1004")


def test_hidden_insert_does_not_move_view(qtbot, many):
    dialog, path = many
    _scroll_to_middle(qtbot, dialog)
    bar = dialog.table_view.verticalScrollBar()
    value = bar.value()
    _append(path, [_many(1000 + i, level="debug") for i in range(5)])
    dialog.update_logs()
    qtbot.wait(50)
    assert dialog.proxy.rowCount() == 500
    assert bar.value() == value


def test_filter_or_level_change_scrolls_to_top(qtbot, many):
    dialog, _path = many
    bar = dialog.table_view.verticalScrollBar()
    _scroll_to_middle(qtbot, dialog)
    dialog.search_input.setText("event.")
    qtbot.wait(20)
    assert bar.value() == 0
    _scroll_to_middle(qtbot, dialog)
    dialog.set_level("DEBUG")
    assert dialog.level_name == "DEBUG"
    qtbot.wait(20)
    assert bar.value() == 0


def _pre_change_export_line(log):
    """The Export formatter as it was before ADR 0038, kept as the reference."""
    skip = ("event", "level", "timestamp")
    parts = [f"{k}={v}" for k, v in log.items() if k not in skip]
    event = str(log.get("event", ""))
    message = f"{event} {' '.join(parts)}" if parts else event
    return f"[{log.get('timestamp', '')}] {log.get('level', '').upper():8} {message}\n"


def test_export_text_is_byte_identical_to_pre_change_format(
    qtbot, tmp_path, monkeypatch
):
    records = [
        {
            "event": "backup.success",
            "level": "info",
            "logger": "oeapp.services.backup",
            "path": "/Users/x/Ænglisc Toolkit/b.db",
            "timestamp": "2026-12-11T19:14:33.015599Z",
        },
        {"event": "careful", "level": "warn", "timestamp": "2026-12-11T19:14:34Z"},
        {"event": "Context impl SQLiteImpl."},
        {
            "event": "project.opened",
            "level": "info",
            "logger": "oeapp.ui",
            "project_name": "The Institutes of Polity (2)",
            "timestamp": "2026-12-11T19:14:35Z",
        },
    ]
    path = tmp_path / "export.log.json"
    _write(path, [json.dumps(r, sort_keys=True) for r in records])
    dialog = _dialog(qtbot, path, monkeypatch)
    export_path = tmp_path / "out.txt"
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *a, **k: (str(export_path), "Text Files (*.txt)"),
    )
    dialog.on_export_clicked()
    expected = (
        "[2026-12-11T19:14:35Z] INFO     project.opened logger=oeapp.ui "
        "project_name=The Institutes of Polity (2)\n"
        "[]          Context impl SQLiteImpl.\n"
        "[2026-12-11T19:14:34Z] WARN     careful\n"
        "[2026-12-11T19:14:33.015599Z] INFO     backup.success "
        "logger=oeapp.services.backup path=/Users/x/Ænglisc Toolkit/b.db\n"
    )
    assert export_path.read_bytes() == expected.encode("utf-8")
    reference = "".join(_pre_change_export_line(r) for r in reversed(records))
    assert expected == reference


def test_link_click_opens_entry_dialog(qtbot, detail_dialog, opened):
    point = _item_point(detail_dialog, 0, ItemKind.LINK)
    viewport = detail_dialog.table_view.viewport()
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), point)
    assert opened == [("backup.failed", detail_dialog, False), "exec"]


def test_double_click_row_with_exception_opens_dialog(qtbot, detail_dialog, opened):
    view = detail_dialog.table_view
    point = view.visualRect(detail_dialog.proxy.index(0, 0)).center()
    QTest.mouseDClick(
        view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), point
    )
    assert opened == [("backup.failed", detail_dialog, False), "exec"]


def test_enter_on_selected_row_with_exception_opens_dialog(
    qtbot, detail_dialog, opened
):
    view = detail_dialog.table_view
    view.setFocus()
    view.selectRow(0)
    QTest.keyClick(view, Qt.Key.Key_Return)
    QTest.keyClick(view, Qt.Key.Key_Enter)
    assert opened == [("backup.failed", detail_dialog, False), "exec"] * 2


def test_row_without_exception_ignores_double_click_and_enter(
    qtbot, detail_dialog, opened
):
    view = detail_dialog.table_view
    point = view.visualRect(detail_dialog.proxy.index(1, 2)).center()
    QTest.mouseDClick(
        view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), point
    )
    view.setFocus()
    view.selectRow(1)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert opened == []


def test_single_click_on_the_summary_only_selects(qtbot, detail_dialog, opened):
    view = detail_dialog.table_view
    point = _item_point(detail_dialog, 0, ItemKind.DETAIL)
    QTest.mouseClick(
        view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), point
    )
    assert opened == []
    assert [i.row() for i in view.selectionModel().selectedRows()] == [0]


def test_link_shows_pointing_hand_cursor(qtbot, detail_dialog):
    view = detail_dialog.table_view
    viewport = view.viewport()
    QTest.mouseMove(viewport, _item_point(detail_dialog, 0, ItemKind.LINK))
    qtbot.wait(10)
    assert viewport.cursor().shape() == Qt.CursorShape.PointingHandCursor
    QTest.mouseMove(viewport, view.visualRect(detail_dialog.proxy.index(1, 0)).center())
    qtbot.wait(10)
    assert viewport.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_dialog_receives_local_time_state(qtbot, detail_dialog, opened):
    detail_dialog.local_time_btn.click()
    view = detail_dialog.table_view
    view.setFocus()
    view.selectRow(0)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert opened == [("backup.failed", detail_dialog, True), "exec"]


def test_theme_switch_while_open_repaints_and_remeasures(
    qtbot, detail_dialog, monkeypatch, use_theme
):
    use_theme("dark")
    qtbot.wait(20)
    refreshed = []
    refresh = detail_dialog.delegate.refresh

    def spy():
        refreshed.append(True)
        refresh()

    monkeypatch.setattr(detail_dialog.delegate, "refresh", spy)
    before = detail_dialog.row_heights.measure_count
    use_theme("light")
    qtbot.wait(20)
    assert refreshed
    measured = detail_dialog.row_heights.measure_count - before
    assert measured >= detail_dialog.proxy.rowCount()
    font = detail_dialog.table_view.horizontalHeader().font()
    assert font.capitalization() == QFont.Capitalization.AllUppercase
    use_theme("dark")


# ---------------------------------------------------------------------------
# Review fix round 1
# ---------------------------------------------------------------------------


def _visible_anchor(dialog):
    """The entry near the top of the viewport and its row's top."""
    view = dialog.table_view
    index = view.indexAt(QPoint(5, 40))
    assert index.isValid()
    return index.data(LogTableModel.ENTRY_ROLE), view.visualRect(index).top()


def _assert_still(dialog, entry, top):
    row = _row_of(dialog, entry)
    now = dialog.table_view.visualRect(dialog.proxy.index(row, 0)).top()
    assert abs(now - top) <= 1, f"moved {now - top} px"


@pytest.mark.parametrize("offset", [0, 50])
def test_scroll_anchor_holds_view_near_the_bottom(qtbot, many, offset):
    dialog, path = many
    bar = dialog.table_view.verticalScrollBar()
    bar.setValue(bar.maximum() - offset)
    qtbot.wait(20)
    assert bar.value() > 0
    entry, top = _visible_anchor(dialog)
    _append(path, [_many(1000 + i) for i in range(5)])
    dialog.update_logs()
    qtbot.wait(50)
    _assert_still(dialog, entry, top)


def test_scroll_anchor_holds_view_for_two_appends_in_one_pass(qtbot, many):
    dialog, _path = many
    bar = dialog.table_view.verticalScrollBar()
    bar.setValue(bar.maximum() - 20)
    qtbot.wait(20)
    entry, top = _visible_anchor(dialog)
    dialog.model.add_logs([_many(2000 + i) for i in range(3)])
    dialog.model.add_logs([_many(3000 + i) for i in range(4)])
    qtbot.wait(50)
    _assert_still(dialog, entry, top)


def test_hidden_window_stops_polling_and_reshow_catches_up(qtbot, many):
    dialog, path = many
    dialog._timer.setInterval(5)
    dialog.hide()
    assert not dialog._timer.isActive()
    _append(path, [_many(1000)])
    qtbot.wait(50)
    assert dialog.proxy.rowCount() == 500
    dialog.show()
    assert dialog.proxy.rowCount() == 501
    assert dialog._timer.isActive()


def test_reshow_with_live_off_stays_paused(qtbot, many):
    dialog, path = many
    dialog._timer.setInterval(5)
    dialog.live_btn.click()
    dialog.hide()
    _append(path, [_many(1000)])
    dialog.show()
    qtbot.wait(50)
    assert dialog.proxy.rowCount() == 500
    assert dialog.status_bar.text() == LogStatusBar.PAUSED_TEXT


def test_close_stops_polling_and_deletes_the_window(qtbot, log_file, monkeypatch):
    dialog = _shown(qtbot, _dialog(qtbot, log_file, monkeypatch))
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    timer = dialog._timer
    dialog.close()
    assert not timer.isActive()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(dialog)


def test_view_menu_reopens_after_the_window_was_deleted(monkeypatch):
    made = []

    class Dialog:
        def __init__(self, parent):  # noqa: ARG002
            made.append(self)

        def show(self):
            pass

    class Gone:
        def isVisible(self):  # noqa: N802
            msg = "Internal C++ object already deleted."
            raise RuntimeError(msg)

    monkeypatch.setattr("oeapp.ui.menus.LogViewerDialog", Dialog)
    menu = ViewMenu.__new__(ViewMenu)
    menu.main_window = MagicMock()
    menu._log_viewer = Gone()
    ViewMenu._show_log_viewer(menu)
    assert len(made) == 1
    assert menu._log_viewer is made[0]


def test_return_in_the_filter_field_does_not_export(qtbot, log_file, monkeypatch):
    saves = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *a, **k: saves.append(a) or ("", ""),
    )
    dialog = _shown(qtbot, _dialog(qtbot, log_file, monkeypatch))
    assert not dialog.export_btn.autoDefault()
    dialog.activateWindow()
    dialog.search_input.setFocus()
    QTest.keyClick(dialog.search_input, Qt.Key.Key_Return)
    QTest.keyClick(dialog.search_input, Qt.Key.Key_Enter)
    assert saves == []
    assert dialog.isVisible()


def test_hover_is_cleared_when_rows_change(qtbot, detail_dialog, detail_file):
    view = detail_dialog.table_view
    # The mouse is not over the table (offscreen state may say otherwise).
    view.viewport().setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)  # noqa: FBT003
    view.hover_row_changed.emit(1)
    assert detail_dialog.delegate._hover_row == 1
    _append(detail_file, [_line("2026-12-11T19:15:00Z", "newer")])
    detail_dialog.update_logs()
    assert detail_dialog.delegate._hover_row == -1
    view.hover_row_changed.emit(0)
    detail_dialog.search_input.setText("plain")
    assert detail_dialog.delegate._hover_row == -1


def test_modified_click_on_link_only_selects(qtbot, detail_dialog, opened):
    viewport = detail_dialog.table_view.viewport()
    point = _item_point(detail_dialog, 0, ItemKind.LINK)
    for modifier in (
        Qt.KeyboardModifier.ShiftModifier,
        Qt.KeyboardModifier.ControlModifier,
        Qt.KeyboardModifier.MetaModifier,
    ):
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, modifier, point)
    assert opened == []


def test_link_needs_press_and_release_on_the_link(qtbot, detail_dialog, opened):
    view = detail_dialog.table_view
    viewport = view.viewport()
    link = _item_point(detail_dialog, 0, ItemKind.LINK)
    elsewhere = view.visualRect(detail_dialog.proxy.index(0, 0)).center()
    left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0)
    QTest.mousePress(viewport, left, none, elsewhere)
    QTest.mouseRelease(viewport, left, none, link)
    QTest.mousePress(viewport, left, none, link)
    QTest.mouseRelease(viewport, left, none, elsewhere)
    assert opened == []


def _qss_section(text, start, end):
    return text[text.index(start) : text.index(end)]


def test_logs_qss_leaves_self_painted_widgets_and_fonts_alone():
    text = (Path(oeapp.__file__).parent / "themes" / "default.qss").read_text()
    section = _qss_section(
        text, "/* Application Logs window (ADR 0038)", "/* Edit Project dialog"
    )
    assert not re.search(r"\bfont(-[a-z]+)?\s*:", section)
    for name in ("log_toolbar", "log_status_bar", "log_level_button"):
        assert name not in section
    assert "QToolButton" not in section
    assert "ToggleSwitch" not in section
    assert "QAbstractButton" not in section
    for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", section):
        if "log_entry_dialog" in selector and "QLabel" in selector:
            assert "color" not in body, selector
    width = re.search(
        r"QDialog#logs_dialog QScrollBar:vertical[^{]*\{[^}]*?width:\s*(\d+)px",
        section,
    )
    assert width is not None
    assert int(width.group(1)) == SCROLLBAR_WIDTH


def test_entry_dialog_is_deleted_after_exec(qtbot, log_file, monkeypatch):
    from oeapp.models.log_entry import LogEntry
    from oeapp.ui.dialogs.log_entry_dialog import LogEntryDialog
    from PySide6.QtCore import QCoreApplication, QEvent

    window = _dialog(qtbot, log_file, monkeypatch)
    monkeypatch.setattr(LogEntryDialog, "exec", lambda self: 0)
    record = {"timestamp": "2026-01-01T10:00:00Z", "level": "info", "event": "e"}
    window.on_detail_requested(LogEntry.from_record(record))
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert window.findChildren(LogEntryDialog) == []
