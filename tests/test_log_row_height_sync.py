"""Tests for ``RowHeightSync``: explicit row heights from measured cells."""

from __future__ import annotations

import pytest
from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.ui.dialogs.log_message_layout import (
    MIN_ROW_HEIGHT,
    ROW_PAD_Y,
    MessageLayout,
    build_fonts,
)
from oeapp.ui.dialogs.log_row_delegate import LogRowDelegate
from oeapp.ui.dialogs.log_row_height_sync import RowHeightSync
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QTableView

MESSAGE_COLUMN = 2


def _record(i: int) -> dict[str, object]:
    return {
        "event": f"event.number.{i}",
        "level": "warning" if i % 2 else "info",
        "path": "/some/long/path/segment/" * (1 + i % 7),
        "note": f"value {i}",
    }


class Rig:
    def __init__(
        self, qtbot, count: int = 1000, width: int = 700, track: bool = True
    ) -> None:
        self.model = LogTableModel()
        self.model.set_logs([_record(i) for i in range(count)])
        self.proxy = LogFilterProxy()
        self.proxy.setSourceModel(self.model)
        self.view = QTableView()
        if track:
            qtbot.addWidget(self.view)
        self.view.setModel(self.proxy)
        self.view.resize(1000, 600)
        self.view.setColumnWidth(MESSAGE_COLUMN, width)
        self.sync = RowHeightSync(
            self.view, self.proxy, MessageLayout(build_fonts()), MESSAGE_COLUMN
        )
        self.sync.attach()

    def entry(self, row: int) -> LogEntry:
        entry = self.model.get_log_at(
            self.proxy.mapToSource(self.proxy.index(row, 0)).row()
        )
        assert entry is not None
        return entry

    def assert_heights(self) -> None:
        for row in range(self.proxy.rowCount()):
            assert self.view.rowHeight(row) == self.sync.row_height_for(self.entry(row))


@pytest.fixture
def rig(qtbot) -> Rig:
    return Rig(qtbot)


def test_insert_measures_only_inserted_rows(rig):
    rig.sync.remeasure_all()
    before = rig.sync.measure_count
    tall = {"event": "tall", "path": "/long/path/segment/" * 40}
    rig.model.add_logs([_record(5000), tall])
    # No event-loop turn: heights are set by the time the insert returns.
    assert rig.sync.measure_count - before == 2
    heights = {rig.entry(row).event: rig.view.rowHeight(row) for row in (0, 1)}
    assert set(heights) == {"tall", "event.number.5000"}
    for row in (0, 1):
        assert rig.view.rowHeight(row) == rig.sync.row_height_for(rig.entry(row))
    assert heights["tall"] > heights["event.number.5000"]


def _settle(rig, qtbot):
    qtbot.waitUntil(lambda: not rig.sync._timer.isActive())


def test_debounce_interval_is_the_named_constant(rig):
    assert RowHeightSync.REMEASURE_DELAY_MS == 40
    assert rig.sync._timer.interval() == RowHeightSync.REMEASURE_DELAY_MS


def test_slots_end_with_the_view(qtbot):
    from shiboken6 import delete

    rig = Rig(qtbot, count=20, track=False)
    rig.sync.remeasure_all()
    delete(rig.view)
    rig.model.add_logs([_record(5000)])
    rig.model.set_logs([_record(1)])
    qtbot.wait(10)


def test_layout_change_remeasures(rig, qtbot):
    rig.sync.remeasure_all()
    for row in range(5):
        rig.view.setRowHeight(row, 7)
    rig.proxy.sort(0, Qt.SortOrder.AscendingOrder)
    _settle(rig, qtbot)
    rig.assert_heights()


def test_resize_remeasures_once_after_debounce(rig, qtbot):
    rig.sync.remeasure_all()
    before = rig.sync.measure_count
    rig.view.setColumnWidth(MESSAGE_COLUMN, 250)
    qtbot.waitUntil(lambda: rig.sync.measure_count > before)
    _settle(rig, qtbot)
    rig.assert_heights()
    assert rig.sync.measure_count - before <= 1000


def test_narrow_rows_are_taller_than_wide_rows(rig, qtbot):
    rig.sync.remeasure_all()
    wide = rig.view.rowHeight(6)
    rig.view.setColumnWidth(MESSAGE_COLUMN, 200)
    qtbot.waitUntil(lambda: rig.view.rowHeight(6) != wide)
    assert rig.view.rowHeight(6) > wide


def test_cache_is_keyed_by_serial_not_object_id(rig):
    first = LogEntry.from_record({"event": "a", "path": "x " * 300}, 90001)
    other = LogEntry.from_record({"event": "b"}, 90001)
    tall = rig.sync.row_height_for(first)
    # Same serial and width: the cached result is reused.
    assert rig.sync.row_height_for(other) == tall
    # A replaced entry carrying a new serial is measured afresh.
    fresh = LogEntry.from_record({"event": "b"}, 90002)
    before = rig.sync.measure_count
    assert rig.sync.row_height_for(fresh) < tall
    assert rig.sync.measure_count == before + 1


def test_cache_clears_when_it_exceeds_2000_entries(rig):
    for serial in range(100000, 100000 + RowHeightSync.MAX_CACHE + 1):
        rig.sync.geometry_for(LogEntry.from_record({"event": "e"}, serial))
    assert len(rig.sync._cache) == 1


def test_every_row_has_at_least_min_height(rig):
    rig.model.add_log({"event": "x", "level": "info"})
    rig.sync.remeasure_all()
    assert all(
        rig.view.rowHeight(r) >= MIN_ROW_HEIGHT for r in range(rig.proxy.rowCount())
    )
    entry = LogEntry.from_record({"event": "x"}, 1)
    assert rig.sync.row_height_for(entry) >= max(MIN_ROW_HEIGHT, 2 * ROW_PAD_Y)


def test_geometry_for_returns_the_cached_object_for_the_same_serial_and_width(rig):
    entry = rig.entry(3)
    assert rig.sync.geometry_for(entry) is rig.sync.geometry_for(entry)
    rig.view.setColumnWidth(MESSAGE_COLUMN, 400)
    assert rig.sync.geometry_for(entry) is rig.sync.geometry_for(entry)


def test_model_reset_measures_new_rows(rig, qtbot):
    rig.model.set_logs([_record(i) for i in range(50, 80)])
    qtbot.waitUntil(lambda: rig.proxy.rowCount() == 30)
    _settle(rig, qtbot)
    rig.assert_heights()


def test_filter_changes_give_newly_visible_rows_heights(rig, qtbot):
    rig.sync.remeasure_all()
    rig.proxy.set_filter("", "WARNING")
    qtbot.wait(20)
    assert rig.proxy.rowCount() == 500
    rig.assert_heights()
    rig.proxy.set_filter("", "DEBUG")
    qtbot.wait(20)
    assert rig.proxy.rowCount() == 1000
    rig.assert_heights()
    rig.proxy.set_filter("event.number.12", "DEBUG")
    qtbot.wait(20)
    assert 0 < rig.proxy.rowCount() < 1000
    rig.assert_heights()


def test_measures_at_the_painted_message_content_width(qtbot):
    """The width measured equals the Message box the delegate paints (ADR D6)."""

    rig = Rig(qtbot, count=1, width=430)
    widths: list[int] = []
    measure = rig.sync._layout.measure

    def spy(entry, width):
        widths.append(width)
        return measure(entry, width)

    rig.sync._layout.measure = spy  # type: ignore[method-assign]
    rig.sync.clear_cache()
    rig.sync.geometry_for(rig.entry(0))
    delegate = LogRowDelegate(rig.view, rig.sync)
    painted = delegate.content_rect(MESSAGE_COLUMN, QRect(0, 0, 430, 60)).width()
    assert widths == [416]
    assert painted == 416
