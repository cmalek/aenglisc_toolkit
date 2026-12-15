"""Tests for the log viewer dialog, its table model and its filter proxy."""
# ruff: noqa: S101, PLR2004, ARG001, ARG005, PTH123

import json
import time
from datetime import datetime

import pytest
from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.ui.dialogs.log_viewer import LogViewerDialog
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QItemSelectionModel, QModelIndex, QRect, Qt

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
    dialog.level_combo.setCurrentText("ERROR")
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
    dialog.level_combo.setCurrentText("WARNING")
    dialog.search_input.setText("log")
    lines = _export(dialog, tmp_path, monkeypatch)
    assert len(lines) == 2
    assert "Third log" in lines[0]
    assert "Second log" in lines[1]


def test_export_selected_rows_non_contiguous_multi_column(
    qtbot, log_file, tmp_path, monkeypatch
):
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.level_combo.setCurrentText("DEBUG")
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
    dialog.level_combo.setCurrentText("DEBUG")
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


def test_dialog_geometry_clamped_and_timestamp_column_fits(
    qtbot, log_file, monkeypatch
):
    monkeypatch.setattr(
        ScreenFit,
        "for_widget",
        classmethod(lambda cls, widget: ScreenFit(QRect(0, 0, 600, 400))),
    )
    dialog = _dialog(qtbot, log_file, monkeypatch)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.width() <= int(600 * 0.9)
    sample = "2026-11-29 19:52:53.327359"
    assert (
        dialog.table_view.columnWidth(0)
        >= dialog.table_view.fontMetrics().horizontalAdvance(sample) + 16
    )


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
