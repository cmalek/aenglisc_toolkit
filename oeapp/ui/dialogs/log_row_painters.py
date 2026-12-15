"""
Paint the parts of one Logs window row (ADR 0038 D6, D7, D10).

Each painter draws one column's content from the palette it is given, so a
theme switch needs only a repaint. Painters that own a font build it on
first use and drop it on :meth:`_FontedPainter.reset`. Text in the
Timestamp, Level and Logger columns sits on a baseline the caller chooses,
normally the first Message line's baseline.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QTextCharFormat,
    QTextLayout,
)

from oeapp.ui.dialogs.log_message_layout import ItemKind
from oeapp.ui.theming import OE_FAMILY

if TYPE_CHECKING:
    from oeapp.models.log_entry import LogEntry
    from oeapp.ui.dialogs.log_message_layout import MessageGeometry, PlacedItem
    from oeapp.ui.theming import Palette

#: Alpha (0-255) of the badge tints, as in the mockup.
BADGE_TINT_ALPHA: Final = 0x26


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


def centred_baseline(rect: QRect, metrics: QFontMetricsF) -> float:
    """
    Get the baseline that centres one line of text in a rectangle.

    Args:
        rect: The rectangle.
        metrics: Metrics of the text's font.

    Returns:
        The baseline's y.

    """
    height = metrics.ascent() + metrics.descent()
    return rect.top() + (rect.height() - height) / 2 + metrics.ascent()


class RowChrome:
    """Paint a row cell's background, selection bar and bottom divider."""

    #: Width, in pixels, of the selected row's accent bar in the first column.
    BAR_WIDTH: Final = 3
    #: Alpha (0-255) of the selected row's accent fill, about 12 %.
    FILL_ALPHA: Final = 31

    def paint(  # noqa: PLR0913
        self,
        painter: QPainter,
        row_rect: QRect,
        palette: Palette,
        *,
        selected: bool,
        hovered: bool,
        first_column: bool,
    ) -> None:
        """
        Paint the cell's chrome.

        Args:
            painter: Painter to draw with.
            row_rect: The cell rectangle.
            palette: Active palette.

        Keyword Args:
            selected: Whether the row is selected; wins over ``hovered``.
            hovered: Whether the mouse is over the row.
            first_column: Whether the cell is in column 0, which holds the
                selection bar.

        """
        if selected:
            fill = QColor(palette.accent)
            fill.setAlpha(self.FILL_ALPHA)
            painter.fillRect(row_rect, fill)
            if first_column:
                bar = QRect(
                    row_rect.left(), row_rect.top(), self.BAR_WIDTH, row_rect.height()
                )
                painter.fillRect(bar, QColor(palette.accent))
        elif hovered:
            painter.fillRect(row_rect, QColor(palette.row_hover))
        line = QRect(row_rect.left(), row_rect.bottom(), row_rect.width(), 1)
        painter.fillRect(line, QColor(palette.divider))


class _FontedPainter:
    """
    A painter with one font, built on first use.

    Subclasses implement :meth:`_build_font`.
    """

    def __init__(self) -> None:
        """Start with no font built."""
        #: The font, or ``None`` until first use.
        self._font: QFont | None = None

    def font(self) -> QFont:
        """
        Get the painter's font, building it when missing.

        Returns:
            The font.

        """
        if self._font is None:
            self._font = self._build_font()
        return self._font

    def reset(self) -> None:
        """Forget the font so the next paint builds it again."""
        self._font = None

    def baseline_in(self, rect: QRect, baseline: float | None) -> float:
        """
        Choose the text baseline inside a rectangle.

        Args:
            rect: The content rectangle.
            baseline: The requested baseline, or ``None`` to centre.

        Returns:
            The baseline's y.

        """
        if baseline is not None:
            return baseline
        return centred_baseline(rect, QFontMetricsF(self.font()))

    def _build_font(self) -> QFont:
        """
        Build the painter's font.

        Raises:
            NotImplementedError: Always; subclasses override it.

        """
        raise NotImplementedError


class TimestampPainter(_FontedPainter):
    """Paint the timestamp: date in ``muted``, time in ``text_secondary``."""

    #: Point size of the timestamp font.
    POINT_SIZE: Final = 12.0

    def paint(  # noqa: PLR0913
        self,
        painter: QPainter,
        rect: QRect,
        entry: LogEntry,
        palette: Palette,
        *,
        baseline: float | None = None,
        local: bool = False,
    ) -> None:
        """
        Paint the timestamp text at the left of the content rectangle.

        Args:
            painter: Painter to draw with.
            rect: The content rectangle.
            entry: The log entry.
            palette: Active palette.

        Keyword Args:
            baseline: Text baseline; ``None`` centres the text.
            local: Show local time instead of UTC.

        """
        text = entry.timestamp_text(local)
        font = self.font()
        painter.setFont(font)
        y = self.baseline_in(rect, baseline)
        if entry.timestamp is None or " " not in text:
            painter.setPen(QColor(palette.text_secondary))
            painter.drawText(QPointF(rect.left(), y), text)
            return
        date, time = text.split(" ", 1)
        painter.setPen(QColor(palette.muted))
        painter.drawText(QPointF(rect.left(), y), date)
        x = rect.left() + QFontMetricsF(font).horizontalAdvance(date + " ")
        painter.setPen(QColor(palette.text_secondary))
        painter.drawText(QPointF(x, y), time)

    def _build_font(self) -> QFont:
        """
        Build the monospace 12 pt font.

        Returns:
            The font.

        """
        return mono_font(self.POINT_SIZE)


class LevelBadgePainter(_FontedPainter):
    """Paint the level as a rounded badge coloured by level."""

    #: Point size of the badge text.
    POINT_SIZE: Final = 11.0
    #: Letter spacing of the badge text, as a percentage of normal.
    LETTER_SPACING: Final = 104.0
    #: Corner radius, in pixels.
    RADIUS: Final = 5
    #: Horizontal padding, in pixels.
    PAD_X: Final = 7
    #: Vertical padding, in pixels.
    PAD_Y: Final = 2

    def paint(
        self,
        painter: QPainter,
        rect: QRect,
        entry: LogEntry,
        palette: Palette,
        *,
        baseline: float | None = None,
    ) -> None:
        """
        Paint the badge at the left of the content rectangle.

        Args:
            painter: Painter to draw with.
            rect: The content rectangle.
            entry: The log entry.
            palette: Active palette.

        Keyword Args:
            baseline: Text baseline; ``None`` centres the badge.

        """
        text, fill, ink = self.colours(entry, palette)
        badge = self.badge_rect(rect, entry, baseline)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(badge), self.RADIUS, self.RADIUS)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(shape, fill)
        painter.restore()
        painter.setFont(self.font())
        painter.setPen(ink)
        y = self.baseline_in(rect, baseline)
        painter.drawText(QPointF(badge.left() + self.PAD_X, y), text)

    def badge_rect(self, rect: QRect, entry: LogEntry, baseline: float | None) -> QRect:
        """
        Get the badge's rectangle.

        Args:
            rect: The content rectangle.
            entry: The log entry.
            baseline: Text baseline; ``None`` centres the badge.

        Returns:
            The badge, its text on the baseline, at the content's left.

        """
        metrics = QFontMetricsF(self.font())
        y = self.baseline_in(rect, baseline)
        width = metrics.horizontalAdvance(entry.level_text) + 2 * self.PAD_X
        top = y - metrics.ascent() - self.PAD_Y
        height = metrics.ascent() + metrics.descent() + 2 * self.PAD_Y
        return QRectF(rect.left(), top, width, height).toAlignedRect()

    @staticmethod
    def colours(entry: LogEntry, palette: Palette) -> tuple[str, QColor, QColor]:
        """
        Choose the badge's text and colours for an entry's level.

        Args:
            entry: The log entry.
            palette: Active palette.

        Returns:
            The text, the fill and the text colour.

        """
        level = entry.level
        if level == "warning":
            return entry.level_text, _tint(palette.accent), QColor(palette.accent)
        if level in {"error", "critical"}:
            return entry.level_text, _tint(palette.danger), QColor(palette.danger)
        ink = palette.muted if level == "info" else palette.faint
        return entry.level_text, QColor(palette.chip), QColor(ink)

    def _build_font(self) -> QFont:
        """
        Build the Inter 11 pt semibold font with 4 % letter spacing.

        Returns:
            The font.

        """
        font = QFont(QGuiApplication.font())
        font.setPointSizeF(self.POINT_SIZE)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, self.LETTER_SPACING)
        font.setFamilies([font.family(), OE_FAMILY])
        return font


def _tint(hex_colour: str) -> QColor:
    """
    Get a colour at the badge tint alpha.

    Args:
        hex_colour: The solid colour.

    Returns:
        The colour with alpha :data:`BADGE_TINT_ALPHA`.

    """
    colour = QColor(hex_colour)
    colour.setAlpha(BADGE_TINT_ALPHA)
    return colour


class MessagePainter:
    """
    Paint a Message cell's placed items in their colours.

    The event is ``text_primary``; a field's or detail's ``key=`` is
    ``muted`` and its value ``text_secondary``; a link is ``accent`` and
    underlined. Layouts carry no colours, so they are applied here.
    """

    def paint(
        self,
        painter: QPainter,
        rect: QRect,
        entry: LogEntry,  # noqa: ARG002
        palette: Palette,
        geometry: MessageGeometry,
    ) -> None:
        """
        Paint every item with its top-left at the content rectangle's.

        Args:
            painter: Painter to draw with.
            rect: The content rectangle.
            entry: The log entry the geometry was measured for.
            palette: Active palette.
            geometry: The entry's measured items.

        """
        for item in geometry.items:
            origin = QPointF(rect.left() + item.x, rect.top() + item.y)
            if item.kind is ItemKind.EVENT:
                painter.setPen(QColor(palette.text_primary))
                item.layout.draw(painter, origin)
            elif item.kind is ItemKind.LINK:
                self._paint_link(painter, item, origin, palette)
            else:
                self._paint_pair(painter, item, origin, palette)

    @staticmethod
    def _paint_pair(
        painter: QPainter, item: PlacedItem, origin: QPointF, palette: Palette
    ) -> None:
        """
        Paint a ``key=value`` item: the key muted, the value secondary.

        Args:
            painter: Painter to draw with.
            item: The field or detail item.
            origin: Where the item's layout is drawn.
            palette: Active palette.

        """
        painter.setPen(QColor(palette.text_secondary))
        key = QTextLayout.FormatRange()
        key.start = 0
        key.length = item.key_len
        key_format = QTextCharFormat()
        key_format.setForeground(QColor(palette.muted))
        key.format = key_format
        item.layout.draw(painter, origin, [key] if item.key_len else [])

    @staticmethod
    def _paint_link(
        painter: QPainter, item: PlacedItem, origin: QPointF, palette: Palette
    ) -> None:
        """
        Paint a link item in the accent colour with a 1 px underline.

        Args:
            painter: Painter to draw with.
            item: The link item.
            origin: Where the item's layout is drawn.
            palette: Active palette.

        """
        accent = QColor(palette.accent)
        painter.setPen(accent)
        item.layout.draw(painter, origin)
        for index in range(item.layout.lineCount()):
            line = item.layout.lineAt(index)
            y = origin.y() + line.y() + line.ascent() + 1
            under = QRectF(
                origin.x() + line.x(), y, line.naturalTextWidth(), 1
            ).toAlignedRect()
            painter.fillRect(under, accent)


class LoggerPainter(_FontedPainter):
    """Paint the logger name: ``muted``, right-aligned, elided on the right."""

    #: Point size of the logger font.
    POINT_SIZE: Final = 11.5

    def paint(
        self,
        painter: QPainter,
        rect: QRect,
        entry: LogEntry,
        palette: Palette,
        *,
        baseline: float | None = None,
    ) -> None:
        """
        Paint the logger name at the right of the content rectangle.

        Args:
            painter: Painter to draw with.
            rect: The content rectangle.
            entry: The log entry.
            palette: Active palette.

        Keyword Args:
            baseline: Text baseline; ``None`` centres the text.

        """
        text = self.elided(entry, rect.width())
        metrics = QFontMetricsF(self.font())
        x = rect.left() + rect.width() - metrics.horizontalAdvance(text)
        painter.setFont(self.font())
        painter.setPen(QColor(palette.muted))
        painter.drawText(QPointF(x, self.baseline_in(rect, baseline)), text)

    def elided(self, entry: LogEntry, width: int) -> str:
        """
        Get the logger text that fits a width.

        Args:
            entry: The log entry.
            width: The available width in pixels.

        Returns:
            The logger name, elided on the right when it is too wide.

        """
        return QFontMetricsF(self.font()).elidedText(
            entry.logger or "", Qt.TextElideMode.ElideRight, width
        )

    def is_elided(self, entry: LogEntry, width: int) -> bool:
        """
        Whether the logger name does not fit a width.

        Args:
            entry: The log entry.
            width: The available width in pixels.

        Returns:
            ``True`` when the painted text is elided.

        """
        return self.elided(entry, width) != (entry.logger or "")

    def _build_font(self) -> QFont:
        """
        Build the monospace 11.5 pt font.

        Returns:
            The font.

        """
        return mono_font(self.POINT_SIZE)
