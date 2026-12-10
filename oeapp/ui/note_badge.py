"""The readable pill that marks a note, in the text and in the notes list."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontInfo,
    QFontMetricsF,
    QPainter,
    QTextCharFormat,
    QTextCursor,
)

from oeapp.ui.theming import theme, ui_font

if TYPE_CHECKING:
    from PySide6.QtWidgets import QTextEdit


class NoteBadge:
    """
    Geometry, font, colors and painting of a note marker pill.

    A pill is 16 px high, at least 16 px wide, with 3 px of padding either side
    of its number, which is bold Inter at 11 px (ADR 0029). Colors come from the
    active palette (``accent`` and ``on_accent``). In the text, the pill sits
    2 px after its word with its center about 0.7 em above the baseline, and
    never makes the line taller.
    """

    #: Pill height in logical pixels.
    HEIGHT: Final[int] = 16
    #: Smallest pill width in logical pixels.
    MIN_WIDTH: Final[int] = 16
    #: Padding either side of the number.
    PADDING: Final[int] = 3
    #: Space between the word and the pill.
    GAP: Final[int] = 2
    #: Number size in logical pixels.
    FONT_PIXELS: Final[int] = 11
    #: Pill center above the baseline, in ems of the text it sits in.
    RAISE_EM: Final[float] = 0.7

    @classmethod
    def font(cls) -> QFont:
        """
        Return the number's font.

        Returns:
            The bold sans-serif UI face at :attr:`FONT_PIXELS`.

        """
        font = ui_font(10, bold=True)
        font.setPixelSize(cls.FONT_PIXELS)
        return font

    @classmethod
    def width_for(cls, label: str) -> float:
        """
        Return the width of the pill for a label.

        Args:
            label: The note number(s) shown in the pill.

        Returns:
            The pill width in logical pixels.

        """
        text_width = QFontMetricsF(cls.font()).horizontalAdvance(label)
        return max(float(cls.MIN_WIDTH), text_width + 2 * cls.PADDING)

    @classmethod
    def gap_text(cls, label: str) -> str:
        """
        Build the text that reserves room for a pill in a document.

        The text is the label wrapped in no-break spaces, wide enough for the
        pill and its gap. It is drawn transparent; the pill is painted over it,
        so a copy of the text still holds the plain number.

        Args:
            label: The note number(s) shown in the pill.

        Returns:
            The text to insert, in :meth:`font`, with a transparent color.

        """
        metrics = QFontMetricsF(cls.font())
        need = cls.width_for(label) + cls.GAP
        space = metrics.horizontalAdvance("\u00a0")
        pairs = max(
            1, math.ceil((need - metrics.horizontalAdvance(label)) / (2 * space))
        )
        pad = "\u00a0" * pairs
        return f"{pad}{label}{pad}"

    @classmethod
    def gap_format(cls, properties: dict[int, object] | None = None) -> QTextCharFormat:
        """
        Build the character format of a gap: the pill's font, drawn transparent.

        A text background would fill the whole line, and a superscript is too
        small to read, so the gap is transparent text the pill is painted over.

        Args:
            properties: Extra character-format properties to set on the gap.

        Returns:
            The format to insert :meth:`gap_text` with.

        """
        fmt = QTextCharFormat()
        fmt.setFont(cls.font())
        fmt.setForeground(QColor(Qt.GlobalColor.transparent))
        for key, value in (properties or {}).items():
            fmt.setProperty(key, value)
        return fmt

    @staticmethod
    def colors() -> tuple[QColor, QColor]:
        """
        Return the pill's fill and number colors for the active theme.

        Returns:
            ``(fill, ink)``.

        """
        palette = theme().current()
        return QColor(palette.accent), QColor(palette.on_accent)

    @classmethod
    def paint(cls, painter: QPainter, box: QRectF, label: str) -> None:
        """
        Paint a pill with its number.

        Args:
            painter: Painter to draw with.
            box: Rectangle of the pill.
            label: The number(s) to show.

        """
        fill, ink = cls.colors()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(cls.font())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setPen(ink)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    @classmethod
    def paint_in_text(
        cls,
        edit: QTextEdit,
        painter: QPainter,
        badges: list[tuple[int, int, str]],
    ) -> None:
        """
        Paint each reserved gap of a text editor as a pill.

        A gap split across two lines is left as plain space.

        Args:
            edit: The editor holding the gaps.
            painter: Painter on the editor's viewport.
            badges: ``(start, end, label)`` for each gap, in cursor positions.

        """
        for start, end, label in badges:
            box = cls.pill_rect(edit, start, end, label)
            if box is not None:
                cls.paint(painter, box, label)

    @classmethod
    def pill_rect(
        cls, edit: QTextEdit, start: int, end: int, label: str
    ) -> QRectF | None:
        """
        Return the rectangle a gap's pill is painted in.

        Args:
            edit: The editor holding the gap.
            start: Cursor position where the gap starts.
            end: Cursor position where the gap ends.
            label: The note number(s) shown in the pill.

        Returns:
            The pill's rectangle in viewport coordinates, or ``None`` for a gap
            split across two lines.

        """
        em = float(QFontInfo(edit.font()).pixelSize())
        document = edit.document()
        first = QTextCursor(document)
        first.setPosition(start)
        last = QTextCursor(document)
        last.setPosition(end)
        left, right = edit.cursorRect(first), edit.cursorRect(last)
        if left.top() != right.top():
            return None
        block = document.findBlock(start)
        line = block.layout().lineForTextPosition(start - block.position())
        baseline = left.top() + line.ascent()
        top = baseline - cls.RAISE_EM * em - cls.HEIGHT / 2
        return QRectF(left.left() + cls.GAP, top, cls.width_for(label), cls.HEIGHT)
