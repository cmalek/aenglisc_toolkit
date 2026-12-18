"""Tests for ``LogRowDelegate`` and its column painters (pixels sampled)."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

from typing import Any

import pytest
from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.ui.dialogs.log_message_layout import (
    MIN_ROW_HEIGHT,
    ROW_PAD_X,
    ItemKind,
    MessageLayout,
    build_fonts,
)
from oeapp.ui.dialogs.log_row_delegate import LogRowDelegate
from oeapp.ui.dialogs.log_row_height_sync import RowHeightSync
from oeapp.ui.theming import composite, theme
from PySide6.QtCore import QEvent, QPoint, QRect, QSize
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QHelpEvent, QImage, QPainter
from PySide6.QtWidgets import QStyle, QStyleOptionViewItem, QTableView, QToolTip

#: Qt needs the shared application fixture.
pytestmark = pytest.mark.usefixtures("qapp")

#: Column indexes.
TIMESTAMP, LEVEL, MESSAGE, LOGGER = 0, 1, 2, 3
#: Qt column widths at a 920 px window (ADR 0038 D6).
WIDTHS = (213, 84, 430, 193)
#: Alpha of the badge tints.
BADGE_ALPHA = 0x26
#: Long logger name that cannot fit the Logger column.
HTML_LOGGER = "oeapp.services.some.really.long.module.<b>bold</b>.overflows.the.cell"
LONG_LOGGER = "oeapp.services.some.really.long.module.name.that.overflows.the.cell"

#: Records, one per row.
RECORDS: list[dict[str, Any]] = [
    {
        "timestamp": "2026-12-11T19:14:33.015599",
        "level": "info",
        "event": "app.started",
        "logger": "oeapp.main",
        "path": "/x/y/z",
    },
    {"level": "debug", "event": "debug.event", "logger": "a"},
    {"level": "warning", "event": "warn.event", "logger": "a"},
    {"level": "error", "event": "error.event", "logger": "a"},
    {"level": "critical", "event": "critical.event", "logger": "a"},
    {"event": "bare.event"},
    {
        "level": "error",
        "event": "boom",
        "exception": "Traceback (most recent call last):\n  File x\nValueError: boom",
    },
    {"level": "info", "event": "long.logger", "logger": LONG_LOGGER},
    {"level": "info", "event": "html.logger", "logger": HTML_LOGGER},
]


class Rig:
    """A model, proxy, view, sync and delegate wired together."""

    def __init__(self, qtbot) -> None:
        self.model = LogTableModel()
        self.model.set_logs(RECORDS)
        self.proxy = LogFilterProxy()
        self.proxy.setSourceModel(self.model)
        self.view = QTableView()
        qtbot.addWidget(self.view)
        self.view.setModel(self.proxy)
        self.view.resize(920, 600)
        for column, width in enumerate(WIDTHS):
            self.view.setColumnWidth(column, width)
        self.sync = RowHeightSync(
            self.view, self.proxy, MessageLayout(build_fonts()), MESSAGE
        )
        self.delegate = LogRowDelegate(self.view, self.sync)

    def row_of(self, event: str) -> int:
        for row in range(self.proxy.rowCount()):
            if self.entry(row).event == event:
                return row
        raise AssertionError(event)

    def entry(self, row: int) -> LogEntry:
        entry = self.proxy.index(row, 0).data(LogTableModel.ENTRY_ROLE)
        assert isinstance(entry, LogEntry)
        return entry

    def option(self, row: int, column: int, *, selected: bool = False):
        option = QStyleOptionViewItem()
        height = self.sync.row_height_for(self.entry(row))
        option.rect = QRect(0, 0, WIDTHS[column], height)
        option.font = QFont()
        if selected:
            option.state |= QStyle.StateFlag.State_Selected
        return option

    def render(self, row: int, column: int, *, selected: bool = False) -> QImage:
        option = self.option(row, column, selected=selected)
        image = QImage(option.rect.size(), QImage.Format.Format_ARGB32)
        image.fill(background())
        painter = QPainter(image)
        self.delegate.paint(painter, option, self.proxy.index(row, column))
        painter.end()
        return image


def background() -> QColor:
    """The colour the test images are filled with."""
    return QColor(theme().current().card)


def tint(hex_colour: str) -> QColor:
    """A colour at the badge tint alpha, composited on the background."""
    colour = QColor(hex_colour)
    colour.setAlpha(BADGE_ALPHA)
    return composite(background(), colour)


def near(a: QColor, b: QColor, tol: int = 3) -> bool:
    """Whether two colours match within ``tol`` per channel."""
    return (
        abs(a.red() - b.red()) <= tol
        and abs(a.green() - b.green()) <= tol
        and abs(a.blue() - b.blue()) <= tol
    )


def has(image: QImage, rect: QRect, colour: str | QColor, tol: int = 6) -> bool:
    """Whether any pixel inside ``rect`` is near ``colour``."""
    target = QColor(colour)
    area = rect.intersected(image.rect())
    for y in range(area.top(), area.bottom() + 1):
        for x in range(area.left(), area.right() + 1):
            if near(image.pixelColor(x, y), target, tol):
                return True
    return False


@pytest.fixture(params=["dark", "dim", "light"])
def themed(request, use_theme) -> str:
    """Run the test in both themes."""
    use_theme(request.param)
    return request.param


@pytest.fixture
def rig(qtbot) -> Rig:
    return Rig(qtbot)


def _badge(rig: Rig, event: str) -> tuple[QImage, QRect]:
    row = rig.row_of(event)
    image = rig.render(row, LEVEL)
    option = rig.option(row, LEVEL)
    rect = rig.delegate.level_badge_rect(option.rect, rig.proxy.index(row, LEVEL))
    return image, rect


def _fill(image: QImage, rect: QRect) -> QColor:
    return image.pixelColor(rect.left() + 2, rect.center().y())


@pytest.mark.usefixtures("themed")
def test_info_badge_uses_chip_background_and_muted_text(rig) -> None:
    palette = theme().current()
    image, rect = _badge(rig, "app.started")
    assert near(_fill(image, rect), QColor(palette.chip))
    assert has(image, rect, palette.muted)


@pytest.mark.usefixtures("themed")
def test_debug_badge_uses_chip_background_and_faint_text(rig) -> None:
    palette = theme().current()
    image, rect = _badge(rig, "debug.event")
    assert near(_fill(image, rect), QColor(palette.chip))
    assert has(image, rect, palette.faint)
    assert not has(image, rect, palette.muted, tol=3)


@pytest.mark.usefixtures("themed")
def test_warning_badge_uses_accent_text_on_accent_tint(rig) -> None:
    palette = theme().current()
    image, rect = _badge(rig, "warn.event")
    assert near(_fill(image, rect), tint(palette.accent))
    assert has(image, rect, palette.accent)


@pytest.mark.parametrize("event", ["error.event", "critical.event"])
@pytest.mark.usefixtures("themed")
def test_error_and_critical_badges_use_danger(rig, event) -> None:
    palette = theme().current()
    image, rect = _badge(rig, event)
    assert near(_fill(image, rect), tint(palette.danger))
    assert has(image, rect, palette.danger)


@pytest.mark.usefixtures("themed")
def test_bare_entry_paints_dash_badge(rig) -> None:
    palette = theme().current()
    image, rect = _badge(rig, "bare.event")
    _, info = _badge(rig, "app.started")
    assert rect.width() < info.width()
    assert near(_fill(image, rect), QColor(palette.chip))
    assert has(image, rect, palette.faint)
    assert not has(image, rect, palette.muted, tol=3)


@pytest.mark.usefixtures("themed")
def test_selected_row_has_accent_bar_3px_and_12pct_fill(rig) -> None:
    palette = theme().current()
    first = rig.render(0, TIMESTAMP, selected=True)
    fill = QColor(palette.accent)
    fill.setAlpha(31)
    expected = composite(background(), fill)
    assert near(first.pixelColor(1, 2), QColor(palette.accent))
    assert near(first.pixelColor(2, 2), QColor(palette.accent))
    assert near(first.pixelColor(3, 2), expected)
    assert near(first.pixelColor(10, 2), expected)
    other = rig.render(0, MESSAGE, selected=True)
    assert near(other.pixelColor(1, 2), expected)


@pytest.mark.usefixtures("themed")
def test_hover_row_uses_row_hover_background(rig) -> None:
    hover = QColor(theme().current().row_hover)
    rig.delegate.set_hover_row(0)
    for column in range(4):
        image = rig.render(0, column)
        assert near(image.pixelColor(image.width() - 3, 2), hover)
    other = rig.render(1, MESSAGE)
    assert near(other.pixelColor(other.width() - 3, 2), background())


@pytest.mark.usefixtures("themed")
def test_row_divider_is_the_bottom_pixel_row(rig) -> None:
    divider = QColor(theme().current().divider)
    for column in range(4):
        image = rig.render(1, column)
        bottom = image.height() - 1
        assert near(image.pixelColor(image.width() - 3, bottom), divider)
        assert near(image.pixelColor(image.width() - 3, bottom - 1), background())


@pytest.mark.usefixtures("themed")
def test_timestamp_date_muted_time_secondary(rig) -> None:
    palette = theme().current()
    image = rig.render(rig.row_of("app.started"), TIMESTAMP)
    metrics = QFontMetricsF(rig.delegate.timestamp.font())
    date_end = ROW_PAD_X + int(metrics.horizontalAdvance("2026-12-11"))
    time_start = ROW_PAD_X + int(metrics.horizontalAdvance("2026-12-11 "))
    date = QRect(ROW_PAD_X, 0, date_end - ROW_PAD_X, image.height())
    time = QRect(time_start, 0, image.width() - time_start, image.height())
    assert has(image, date, palette.muted)
    assert not has(image, date, palette.text_secondary, tol=3)
    assert has(image, time, palette.text_secondary)


def _ink_columns(image: QImage) -> list[int]:
    """The x of every column holding a pixel that is not the background."""
    back = background()
    return [
        x
        for x in range(image.width())
        if any(
            not near(image.pixelColor(x, y), back, 8) for y in range(image.height() - 2)
        )
    ]


@pytest.mark.usefixtures("themed")
def test_logger_is_right_aligned_and_elided_with_tooltip(rig, monkeypatch) -> None:
    short = _ink_columns(rig.render(rig.row_of("app.started"), LOGGER))
    assert WIDTHS[LOGGER] - ROW_PAD_X - 3 <= max(short) < WIDTHS[LOGGER] - ROW_PAD_X
    assert min(short) > 60
    long_row = rig.row_of("long.logger")
    ink = _ink_columns(rig.render(long_row, LOGGER))
    assert min(ink) >= LogRowDelegate.GAP // 2
    assert max(ink) < WIDTHS[LOGGER] - ROW_PAD_X
    shown: list[str] = []
    hidden: list[bool] = []
    monkeypatch.setattr(QToolTip, "showText", lambda *a: shown.append(a[1]))
    monkeypatch.setattr(QToolTip, "hideText", lambda: hidden.append(True))

    def fire(row: int) -> bool:
        event = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5))
        index = rig.proxy.index(row, LOGGER)
        return rig.delegate.helpEvent(event, rig.view, rig.option(row, LOGGER), index)

    assert fire(long_row) is True
    assert shown == [f"<span>{LONG_LOGGER}</span>"]
    assert not hidden
    shown.clear()
    assert fire(rig.row_of("app.started")) is True
    assert not shown
    assert hidden


def _item_rect(rig: Rig, row: int, item_index: int, chars: int = 0) -> QRect:
    """The pixel rect of a Message item in a rendered Message cell."""
    option = rig.option(row, MESSAGE)
    cell = QRect(option.rect)
    origin = rig.delegate.content_rect(MESSAGE, cell).topLeft()
    item = rig.sync.geometry_for(rig.entry(row)).items[item_index]
    line = item.layout.lineAt(0)
    width = line.naturalTextWidth()
    if chars:
        width = line.cursorToX(chars)[0]
    return QRect(
        int(origin.x() + item.x),
        int(origin.y() + item.y),
        int(width),
        int(item.layout.boundingRect().height()),
    )


@pytest.mark.usefixtures("themed")
def test_message_event_name_uses_text_primary_and_key_muted(rig) -> None:
    palette = theme().current()
    row = rig.row_of("app.started")
    image = rig.render(row, MESSAGE)
    geometry = rig.sync.geometry_for(rig.entry(row))
    assert geometry.items[0].kind is ItemKind.EVENT
    assert has(image, _item_rect(rig, row, 0), palette.text_primary)
    field = geometry.items[1]
    assert field.kind is ItemKind.FIELD
    key = _item_rect(rig, row, 1, chars=field.key_len)
    assert has(image, key, palette.muted)
    assert not has(image, key, palette.text_secondary, tol=3)
    value = _item_rect(rig, row, 1)
    value.setLeft(key.right() + 1)
    assert has(image, value, palette.text_secondary)


@pytest.mark.usefixtures("themed")
def test_link_item_is_accent_and_underlined(rig) -> None:
    palette = theme().current()
    row = rig.row_of("boom")
    image = rig.render(row, MESSAGE)
    items = rig.sync.geometry_for(rig.entry(row)).items
    index = next(i for i, item in enumerate(items) if item.kind is ItemKind.LINK)
    rect = _item_rect(rig, row, index)
    assert has(image, rect, palette.accent)
    accent = QColor(palette.accent)
    underlined = any(
        sum(
            near(image.pixelColor(x, y), accent, 8)
            for x in range(rect.left(), rect.right())
        )
        >= 0.8 * rect.width()
        for y in range(rect.top(), rect.bottom() + 3)
    )
    assert underlined


def test_size_hint_message_is_synced_height_and_others_are_min_height(rig) -> None:
    row = rig.row_of("boom")
    for column in range(4):
        hint = rig.delegate.sizeHint(
            rig.option(row, column), rig.proxy.index(row, column)
        )
        if column == MESSAGE:
            assert hint == QSize(0, rig.sync.row_height_for(rig.entry(row)))
        else:
            assert hint == QSize(0, MIN_ROW_HEIGHT)


def test_refresh_repaints_with_new_palette(rig, use_theme) -> None:
    use_theme("dark")
    rig.delegate.set_hover_row(0)
    dark = rig.render(0, MESSAGE).pixelColor(WIDTHS[MESSAGE] - 3, 2)
    use_theme("light")
    rig.delegate.refresh()
    light = rig.render(0, MESSAGE).pixelColor(WIDTHS[MESSAGE] - 3, 2)
    assert near(light, QColor(theme().current().row_hover))
    assert not near(dark, light)


def _link_point(rig: Rig, row: int) -> QPoint:
    """The centre of the row's link item, in cell coordinates."""
    items = rig.sync.geometry_for(rig.entry(row)).items
    index = next(i for i, item in enumerate(items) if item.kind is ItemKind.LINK)
    return _item_rect(rig, row, index).center()


def test_link_at_finds_the_link_through_the_content_rect(rig) -> None:
    row = rig.row_of("boom")
    option = rig.option(row, MESSAGE)
    cell = QRect(option.rect)
    index = rig.proxy.index(row, MESSAGE)
    assert rig.delegate.link_at(index, cell, _link_point(rig, row)) == "exception"
    assert rig.delegate.link_at(index, cell, QPoint(2, 2)) is None
    other = rig.proxy.index(row, LOGGER)
    assert rig.delegate.link_at(other, cell, _link_point(rig, row)) is None


def test_link_at_maps_points_with_the_painted_insets(rig) -> None:
    """Just inside the link's painted edges hits; just outside misses."""
    row = rig.row_of("boom")
    option = rig.option(row, MESSAGE)
    cell = QRect(option.rect)
    index = rig.proxy.index(row, MESSAGE)
    items = rig.sync.geometry_for(rig.entry(row)).items
    link = next(i for i, item in enumerate(items) if item.kind is ItemKind.LINK)
    rect = _item_rect(rig, row, link)
    middle = rect.center().y()
    assert rig.delegate.link_at(index, cell, QPoint(rect.left() + 1, middle))
    assert rig.delegate.link_at(index, cell, QPoint(rect.right() - 1, middle))
    assert rig.delegate.link_at(index, cell, QPoint(rect.left() - 3, middle)) is None
    assert rig.delegate.link_at(index, cell, QPoint(rect.right() + 3, middle)) is None


def test_link_shows_the_detail_tooltip(rig, monkeypatch) -> None:
    shown: list[str] = []
    hidden: list[bool] = []
    monkeypatch.setattr(QToolTip, "showText", lambda *a: shown.append(a[1]))
    monkeypatch.setattr(QToolTip, "hideText", lambda: hidden.append(True))
    row = rig.row_of("boom")
    index = rig.proxy.index(row, MESSAGE)

    def fire(point: QPoint) -> bool:
        event = QHelpEvent(QEvent.Type.ToolTip, point, point)
        return rig.delegate.helpEvent(event, rig.view, rig.option(row, MESSAGE), index)

    assert fire(_link_point(rig, row)) is True
    assert shown == [LogRowDelegate.LINK_TOOLTIP]
    assert "double-click the row or press Enter" in LogRowDelegate.LINK_TOOLTIP
    shown.clear()
    assert fire(QPoint(ROW_PAD_X, 2)) is True
    assert not shown
    assert hidden


@pytest.mark.usefixtures("themed")
def test_logger_tooltip_is_escaped_so_html_renders_literally(rig, monkeypatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(QToolTip, "showText", lambda *a: shown.append(a[1]))
    row = rig.row_of("html.logger")
    event = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5))
    rig.delegate.helpEvent(
        event, rig.view, rig.option(row, LOGGER), rig.proxy.index(row, LOGGER)
    )
    assert shown
    assert "<b>" not in shown[0]
    assert "&lt;b&gt;bold&lt;/b&gt;" in shown[0]
