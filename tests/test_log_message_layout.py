"""Tests for ``MessageLayout``: wrapping the Message column's items."""

from __future__ import annotations

import math

import pytest
from oeapp.models.log_entry import LogEntry
from oeapp.ui.dialogs.log_message_layout import (
    ItemKind,
    MessageGeometry,
    MessageLayout,
    PlacedItem,
    build_fonts,
)
from oeapp.ui.theming import OE_FAMILY
from PySide6.QtGui import QFontMetricsF


@pytest.fixture
def layout(qapp) -> MessageLayout:
    return MessageLayout(build_fonts())


def _entry(event: str = "project.saved", **fields: object) -> LogEntry:
    return LogEntry.from_record({"event": event, "level": "info", **fields}, 1)


def _baseline(item: PlacedItem) -> float:
    return item.y + item.layout.lineAt(0).ascent()


def _height(item: PlacedItem) -> float:
    return item.layout.boundingRect().height()


def _right(item: PlacedItem) -> float:
    layout = item.layout
    width = max(layout.lineAt(i).naturalTextWidth() for i in range(layout.lineCount()))
    return item.x + width


def test_pairs_continue_on_the_event_line(layout):
    geometry = layout.measure(_entry(project_id=21, sentences_count=230), 800)
    assert [item.kind for item in geometry.items] == [
        ItemKind.EVENT,
        ItemKind.FIELD,
        ItemKind.FIELD,
    ]
    baselines = [_baseline(item) for item in geometry.items]
    assert max(baselines) - min(baselines) <= 0.5
    assert geometry.items[1].key_len == len("project_id=")
    assert geometry.items[0].key_len == 0


def test_pair_that_does_not_fit_starts_a_new_line(layout):
    entry = _entry(first_key=12345, second_key=67890, third_key=13579)
    items = layout.measure(entry, 140).items
    assert items[3].y > items[1].y
    gap = items[3].y - (items[2].y + _height(items[2]))
    assert gap == pytest.approx(MessageLayout.GAP_Y, abs=0.5)


def test_horizontal_gap_is_10(layout):
    items = layout.measure(_entry(project_id=21), 800).items
    assert items[1].x == pytest.approx(_right(items[0]) + 10, abs=0.5)


def test_long_unspaced_path_wraps_anywhere(layout):
    geometry = layout.measure(_entry(path="x" * 300), 200)
    item = geometry.items[1]
    assert item.layout.lineCount() > 1
    for index in range(item.layout.lineCount()):
        assert item.layout.lineAt(index).naturalTextWidth() <= 200


def test_multiline_value_splits_and_huge_value_is_capped(layout):
    item = layout.measure(_entry(value="a\nb\nc"), 800).items[1]
    assert item.layout.lineCount() == 3
    huge = layout.measure(_entry(value="y" * 100_000), 800).items[1]
    expected = "value=" + "y" * MessageLayout.MAX_VALUE_CHARS + "…"
    assert huge.layout.text() == expected


@pytest.mark.parametrize("width", [0, 1, -5])
def test_tiny_width_uses_a_floor_and_stays_bounded(layout, width):
    entry = _entry(value="z" * 2000)
    geometry = layout.measure(entry, width)
    for item in geometry.items:
        assert math.isfinite(item.x)
        assert math.isfinite(item.y)
    # Font-derived upper bound: at worst one character per line.
    line = max(
        QFontMetricsF(f).lineSpacing() for f in (layout.fonts.event, layout.fonts.mono)
    )
    chars = sum(len(item.layout.text()) for item in geometry.items)
    assert 0 < geometry.height <= (chars + len(geometry.items)) * line
    floor = layout.measure(entry, MessageLayout.MIN_WIDTH)
    assert geometry.height == floor.height
    assert [(i.x, i.y) for i in geometry.items] == [(i.x, i.y) for i in floor.items]


def test_height_grows_as_width_shrinks(layout):
    entry = _entry(project_id=21, path="/Users/someone/Library/backups/project.db")
    assert layout.measure(entry, 200).height > layout.measure(entry, 900).height


def test_no_fields_is_one_line(layout):
    geometry = layout.measure(_entry(), 800)
    assert len(geometry.items) == 1
    item = geometry.items[0]
    assert item.layout.lineCount() == 1
    assert geometry.height == math.ceil(_height(item))


def test_exception_collapses_to_summary_and_link_items(layout):
    lines = [f"line {n}" for n in range(1, 41)]
    geometry = layout.measure(_entry(exception="\n".join(lines)), 800)
    kinds = [item.kind for item in geometry.items]
    assert kinds == [ItemKind.EVENT, ItemKind.DETAIL, ItemKind.LINK]
    detail = geometry.items[1]
    assert detail.layout.text() == "exception=line 1 … line 40"
    assert detail.key_len == len("exception=")
    assert detail.detail_key == "exception"
    link = geometry.items[2]
    assert link.layout.text() == "View traceback"
    assert link.detail_key == "exception"
    one_line = max(_height(item) for item in geometry.items)
    assert geometry.height <= 2 * one_line


def test_link_text_is_view_stack_for_stack(layout):
    items = layout.measure(_entry(stack="first\nsecond"), 800).items
    assert items[-1].kind is ItemKind.LINK
    assert items[-1].layout.text() == "View stack"
    assert items[-1].detail_key == "stack"


def test_hit_link_returns_key_inside_the_link_rect_and_none_outside(layout):
    geometry = layout.measure(_entry(exception="Traceback\nOSError: boom"), 800)
    link = geometry.items[-1]
    inside_x = link.x + 2
    inside_y = link.y + _height(link) / 2
    assert layout.hit_link(geometry, inside_x, inside_y) == "exception"
    event = geometry.items[0]
    assert layout.hit_link(geometry, event.x + 2, event.y + 2) is None
    assert layout.hit_link(geometry, -50, -50) is None
    assert layout.hit_link(geometry, inside_x, geometry.height + 50) is None


def test_hit_link_is_none_without_links(layout):
    geometry = layout.measure(_entry(project_id=21), 800)
    assert layout.hit_link(geometry, 5, 5) is None


def test_multiline_text_oe_still_splits_on_newlines_and_is_capped(layout):
    text_oe = "Hwæt! Wē Gār-Dena\nin ġeār-dagum,\nþēod-cyninga þrym ġefrūnon"
    item = layout.measure(_entry(text_oe=text_oe), 800).items[1]
    assert item.kind is ItemKind.FIELD
    assert item.layout.lineCount() == 3
    long_oe = layout.measure(_entry(text_oe="þ\n" * 5000), 800).items[1]
    assert len(long_oe.layout.text()) == len("text_oe=") + 2001
    assert long_oe.layout.text().endswith("…")


def test_tabs_become_four_spaces(layout):
    item = layout.measure(_entry(value="a\tb"), 800).items[1]
    assert item.layout.text() == "value=a    b"


def test_every_font_lists_junicode_fallback(qapp):
    fonts = build_fonts()
    for font in (fonts.event, fonts.mono):
        families = font.families()
        assert len(families) == 2
        assert families[1] == OE_FAMILY
        assert families[0] == font.family()
    assert fonts.event.pointSizeF() == pytest.approx(13.5)
    assert fonts.mono.pointSizeF() == pytest.approx(12)


def test_measure_returns_message_geometry(layout):
    geometry = layout.measure(_entry(), 800)
    assert isinstance(geometry, MessageGeometry)
    assert isinstance(geometry.items, tuple)


def test_mono_font_is_the_single_canonical_builder() -> None:
    from oeapp.ui.dialogs import log_message_layout, log_row_painters

    assert log_row_painters.mono_font is log_message_layout.mono_font
    font = log_message_layout.mono_font(12)
    assert font.families()[-1] == OE_FAMILY
    assert font.pointSizeF() == 12
    assert build_fonts().mono.families() == log_message_layout.mono_font(12).families()
