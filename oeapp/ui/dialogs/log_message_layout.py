"""
Lay out the Logs window's Message cell as flowing, wrapping items.

The event name and each ``key=value`` field are separate items that flow
left to right with fixed gaps, wrap to new lines and share a baseline per
line (ADR 0038 D7). Exception and stack details collapse to a summary item
followed by a link item (D10).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import (
    QFont,
    QFontDatabase,
    QGuiApplication,
    QTextLayout,
    QTextOption,
)

from oeapp.ui.theming import OE_FAMILY

if TYPE_CHECKING:
    from oeapp.models.log_entry import LogEntry

#: Horizontal padding, in pixels, between a row's cell edge and its content.
ROW_PAD_X: Final = 16
#: Vertical padding, in pixels, above and below a row's content.
ROW_PAD_Y: Final = 8
#: Smallest height, in pixels, of a log row.
MIN_ROW_HEIGHT: Final = 34

#: Point size of the event name font.
_EVENT_POINT_SIZE: Final = 13.5
#: Point size of the monospace field font.
_MONO_POINT_SIZE: Final = 12.0
#: Link text for each detail key; other keys use the ``exception`` text.
_LINK_TEXT: Final[dict[str, str]] = {
    "exception": "View traceback",
    "stack": "View stack",
}
#: Text appended to a value cut at the display cap.
_ELLIPSIS: Final = "…"
#: Unicode line separator, a forced line break inside a ``QTextLayout``.
_LINE_SEPARATOR: Final = chr(0x2028)


class ItemKind(Enum):
    """The role of one item in the Message cell."""

    #: The event name.
    EVENT = auto()
    #: An ordinary ``key=value`` field.
    FIELD = auto()
    #: A collapsed exception or stack summary, ``key=first … last``.
    DETAIL = auto()
    #: The link that opens a detail's full text.
    LINK = auto()


@dataclass(frozen=True)
class MessageFonts:
    """
    The two faces used in the Message cell.

    Args:
        event: Font of the event name.
        mono: Monospace font of ``key=value`` fields, details and links.

    """

    #: Font of the event name.
    event: QFont
    #: Monospace font of fields, detail summaries and links.
    mono: QFont


@dataclass(frozen=True)
class PlacedItem:
    """
    One laid-out item with its top-left position in the cell's content box.

    Args:
        kind: What the item shows.
        layout: The item's finished text layout, lines positioned from 0, 0.
        x: Left edge of the item.
        y: Top of the item.
        key_len: Length of ``key=`` at the start of the text; 0 for an
            event or link.

    Keyword Args:
        detail_key: The detail's key (``exception`` or ``stack``) for
            ``DETAIL`` and ``LINK`` items; empty otherwise.

    """

    #: What the item shows.
    kind: ItemKind
    #: The item's text layout; draw it at ``(x, y)``.
    layout: QTextLayout
    #: Left edge of the item.
    x: float
    #: Top of the item.
    y: float
    #: Length of the ``key=`` prefix in the text.
    key_len: int
    #: The detail key for ``DETAIL`` and ``LINK`` items.
    detail_key: str = ""


@dataclass(frozen=True)
class MessageGeometry:
    """
    The positioned items of one Message cell and their total height.

    Args:
        items: The items in paint order.
        height: Height of the content, in whole pixels.

    """

    #: The items in paint order.
    items: tuple[PlacedItem, ...]
    #: Height of the content, in whole pixels.
    height: int


@dataclass(frozen=True)
class _Item:
    """
    An item laid out at the full width but not yet positioned.

    Args:
        kind: What the item shows.
        layout: The item's text layout.
        width: Widest line's natural width.
        key_len: Length of the ``key=`` prefix.
        detail_key: The detail key, or empty.

    """

    #: What the item shows.
    kind: ItemKind
    #: The item's text layout.
    layout: QTextLayout
    #: Widest line's natural width.
    width: float
    #: Length of the ``key=`` prefix.
    key_len: int
    #: The detail key, or empty.
    detail_key: str

    @property
    def ascent(self) -> float:
        """
        The first line's ascent, used to align baselines.

        Returns:
            The ascent in pixels.

        """
        return self.layout.lineAt(0).ascent()

    @property
    def height(self) -> float:
        """
        The height of all the item's lines.

        Returns:
            The height in pixels.

        """
        return self.layout.boundingRect().height()


def mono_font(point_size: float) -> QFont:
    """
    Build the system fixed font at a size, falling back to Junicode.

    Args:
        point_size: Size in points.

    Returns:
        The font with ``[primary, OE_FAMILY]`` families.

    """
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSizeF(point_size)
    font.setFamilies([font.family(), OE_FAMILY])
    return font


def build_fonts() -> MessageFonts:
    """
    Build the Message cell's fonts, each falling back to Junicode.

    Returns:
        The application font at 13.5 pt semibold and the system fixed font
        at 12 pt, both with ``[primary, OE_FAMILY]`` families.

    """
    event = QFont(QGuiApplication.font())
    event.setPointSizeF(_EVENT_POINT_SIZE)
    event.setWeight(QFont.Weight.DemiBold)
    event.setFamilies([event.family(), OE_FAMILY])
    return MessageFonts(event=event, mono=mono_font(_MONO_POINT_SIZE))


def _normalise(text: str) -> str:
    """
    Prepare text for display in a ``QTextLayout``.

    Args:
        text: The raw text.

    Returns:
        The text capped at :attr:`MessageLayout.MAX_VALUE_CHARS` (plus
        ``…``), with newlines as line separators and tabs as four spaces.

    """
    if len(text) > MessageLayout.MAX_VALUE_CHARS:
        text = text[: MessageLayout.MAX_VALUE_CHARS] + _ELLIPSIS
    return (
        text.replace("\r\n", "\n").replace("\n", _LINE_SEPARATOR).replace("\t", "    ")
    )


def _layout_item(
    text: str, font: QFont, width: float
) -> tuple[QTextLayout, float, int]:
    """
    Lay out one item's text, wrapping anywhere when it is wider than ``width``.

    Args:
        text: The normalised text.
        font: The font.
        width: The widest a line may be.

    Returns:
        The finished layout, its widest line's natural width and its line
        count.

    """
    layout = QTextLayout(text, font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    layout.beginLayout()
    top = 0.0
    natural = 0.0
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        line.setPosition(QPointF(0, top))
        top += line.height()
        natural = max(natural, line.naturalTextWidth())
    layout.endLayout()
    return layout, natural, layout.lineCount()


class MessageLayout:
    """
    Turn a log entry and a width into positioned Message items.

    Items flow left to right from the event name's line with :attr:`GAP_X`
    between them and :attr:`GAP_Y` between lines; an item that does not fit
    the rest of a line starts the next one, and an item wider than the
    whole width wraps inside its own layout. Items on a line share a
    baseline.

    Args:
        fonts: The event and monospace fonts.

    """

    #: Horizontal gap, in pixels, between items on a line.
    GAP_X: Final = 10
    #: Vertical gap, in pixels, between lines of items.
    GAP_Y: Final = 3
    #: Longest value shown, in characters, before ``…``.
    MAX_VALUE_CHARS: Final = 2000
    #: Narrowest width laid out; smaller widths use this.
    MIN_WIDTH: Final = 120

    def __init__(self, fonts: MessageFonts) -> None:
        """
        Keep the fonts every item is laid out in.

        Args:
            fonts: The event and monospace fonts.

        """
        #: The event and monospace fonts.
        self.fonts = fonts

    def measure(self, entry: LogEntry, width: int) -> MessageGeometry:
        """
        Lay out an entry's Message cell at a width.

        Args:
            entry: The log entry.
            width: The content width in pixels; floored at :attr:`MIN_WIDTH`.

        Returns:
            The positioned items and the content height.

        """
        full = float(max(width, self.MIN_WIDTH))
        items = self._items(entry, full)
        placed, height = self._flow(items, full)
        return MessageGeometry(items=tuple(placed), height=math.ceil(height))

    def hit_link(self, geometry: MessageGeometry, x: float, y: float) -> str | None:
        """
        Find the detail link under a point.

        Args:
            geometry: A result of :meth:`measure`.
            x: Horizontal position in the content box.
            y: Vertical position in the content box.

        Returns:
            The link's detail key, or ``None`` when no link is under the
            point.

        """
        for item in geometry.items:
            if item.kind is not ItemKind.LINK:
                continue
            rect = item.layout.boundingRect()
            width = max(
                item.layout.lineAt(i).naturalTextWidth()
                for i in range(item.layout.lineCount())
            )
            hit = QRectF(item.x, item.y, width, rect.height())
            if hit.contains(QPointF(x, y)):
                return item.detail_key
        return None

    def _items(self, entry: LogEntry, width: float) -> list[_Item]:
        """
        Lay out every item of an entry at the full width.

        Args:
            entry: The log entry.
            width: The full content width.

        Returns:
            The event item, a field item per field, then a summary and a
            link item per detail.

        """
        items = [self._item(ItemKind.EVENT, "", _normalise(entry.event), width)]
        for key, value in entry.fields:
            items.append(self._item(ItemKind.FIELD, key, _normalise(value), width))
        for key, value in entry.details:
            summary = _normalise(entry.summarise(value))
            items.append(self._item(ItemKind.DETAIL, key, summary, width, key))
            link = _LINK_TEXT.get(key, _LINK_TEXT["exception"])
            items.append(self._item(ItemKind.LINK, "", link, width, key))
        return items

    def _item(
        self,
        kind: ItemKind,
        key: str,
        text: str,
        width: float,
        detail_key: str = "",
    ) -> _Item:
        """
        Lay out one item.

        Args:
            kind: What the item shows.
            key: The field key, or empty for an event or link.
            text: The normalised value or text.
            width: The full content width.
            detail_key: The detail key for ``DETAIL`` and ``LINK`` items.

        Returns:
            The laid-out item.

        """
        prefix = f"{key}=" if key else ""
        font = self.fonts.event if kind is ItemKind.EVENT else self.fonts.mono
        layout, natural, _ = _layout_item(prefix + text, font, width)
        return _Item(kind, layout, natural, len(prefix), detail_key)

    def _flow(self, items: list[_Item], width: float) -> tuple[list[PlacedItem], float]:
        """
        Break items into lines greedily and place each line.

        Args:
            items: The laid-out items, event first.
            width: The full content width.

        Returns:
            The placed items and the bottom of the last line.

        """
        lines: list[list[_Item]] = [[]]
        used = 0.0
        for item in items:
            line = lines[-1]
            needed = item.width if not line else used + self.GAP_X + item.width
            if line and needed > width:
                lines.append([item])
                used = item.width
            else:
                line.append(item)
                used = needed
        placed: list[PlacedItem] = []
        top = 0.0
        bottom = 0.0
        for line in lines:
            line_items, bottom = self._place(line, top)
            placed.extend(line_items)
            top = bottom + self.GAP_Y
        return placed, bottom

    def _place(self, line: list[_Item], top: float) -> tuple[list[PlacedItem], float]:
        """
        Place one line's items left to right on a shared baseline.

        Args:
            line: The line's items, in order.
            top: The line's top.

        Returns:
            The placed items and the line's bottom.

        """
        ascent = max(item.ascent for item in line)
        placed: list[PlacedItem] = []
        x = 0.0
        bottom = top
        for item in line:
            y = top + ascent - item.ascent
            placed.append(
                PlacedItem(
                    kind=item.kind,
                    layout=item.layout,
                    x=x,
                    y=y,
                    key_len=item.key_len,
                    detail_key=item.detail_key,
                )
            )
            x += item.width + self.GAP_X
            bottom = max(bottom, y + item.height)
        return placed, bottom
