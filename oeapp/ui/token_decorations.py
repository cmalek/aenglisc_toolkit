"""Geometry of editor-drawn token decorations (rectangles per laid-out line)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QTextBlock,
    QTextDocument,
    QTextLine,
)

from oeapp.ui.highlight_layers import DecorationRun, HighlightRole
from oeapp.ui.theming import CategoryKind, Palette, theme

if TYPE_CHECKING:
    from oeapp.ui.oe_text_edit import OldEnglishTextEdit

#: Near-black halo drawn outside the ring over the Current Match (ADR 0025's
#: match text colour), so the ring and the orange fill separate by edge.
RING_HALO_COLOR: Final[QColor] = QColor("#111111")


def block_origin(document: QTextDocument, block: QTextBlock) -> QPointF:
    """
    Return a block's origin in document coordinates.

    ``blockBoundingRect`` is used because ``block.layout().position()`` is
    relative to the enclosing table cell inside a ``QTextTable``.

    Args:
        document: The document owning the block.
        block: The block to locate.

    Returns:
        The top-left corner of the block in document coordinates.

    """
    return document.documentLayout().blockBoundingRect(block).topLeft()


@dataclass(frozen=True)
class DecorationPiece:
    """
    One drawable rectangle of a run (a run wrapping over N lines has N pieces).

    Args:
        rect: Rectangle in document coordinates.
        run: The run the rectangle belongs to.

    """

    #: Rectangle in document coordinates
    rect: QRectF
    #: The run the rectangle belongs to
    run: DecorationRun


class TokenDecorations:
    """
    Computes and caches the rectangles for an editor's decoration runs.

    Args:
        editor: The editor whose document and highlight layers are used.

    """

    def __init__(self, editor: "OldEnglishTextEdit") -> None:
        """
        Initialize with an empty cache.

        Args:
            editor: The editor to decorate.

        """
        #: The decorated editor
        self.editor = editor
        #: Cached pieces, or None when stale
        self._pieces: list[DecorationPiece] | None = None

    def invalidate(self) -> None:
        """
        Drop the cached pieces so the next request recomputes them.
        """
        self._pieces = None

    def pieces(self) -> list[DecorationPiece]:
        """
        Return the (cached) pieces for the current runs.

        Returns:
            The pieces; empty when layers are unused, in edit mode, or before
            any line has been laid out.

        """
        if self._pieces is None:
            self._pieces = self._compute()
        return self._pieces

    def label_at(self, pos: QPoint) -> str:
        """
        Return the label of the piece under a viewport position.

        Args:
            pos: Position in viewport coordinates.

        Returns:
            The label (suffixed ``(low confidence)`` when applicable), or
            ``""`` when no labelled piece is under ``pos``.

        """
        point = QPointF(
            pos.x() + self.editor.horizontalScrollBar().value(),
            pos.y() + self.editor.verticalScrollBar().value(),
        )
        for piece in self.pieces():
            if piece.run.label and piece.rect.contains(point):
                if piece.run.low_confidence:
                    return f"{piece.run.label} (low confidence)"
                return piece.run.label
        return ""

    def paint(self, painter: QPainter) -> None:
        """
        Paint the decorations over the native text layer.

        Args:
            painter: Painter on the editor's viewport.

        Side Effects:
            Draws on the viewport; the painter state is saved and restored.

        """
        pieces = self.pieces()
        if not pieces:
            return
        palette = theme().current()
        offset = QPointF(
            self.editor.horizontalScrollBar().value(),
            self.editor.verticalScrollBar().value(),
        )
        clip = painter.clipBoundingRect()
        painter.save()
        painter.translate(-offset)
        clip = clip.translated(offset)
        for piece in pieces:
            if not piece.rect.intersects(clip):
                continue
            role = piece.run.style.role
            if role == HighlightRole.RING:
                self._paint_ring(
                    painter,
                    piece.rect,
                    palette,
                    halo=piece.run.over_current_match,
                )
            elif role == HighlightRole.TINT:
                self._paint_tint(painter, piece, palette)
        painter.restore()

    @staticmethod
    def _tint_color(run: DecorationRun, palette: Palette) -> QColor | None:
        """
        Return the solid colour of a tint run.

        Args:
            run: The run to colour.
            palette: The active palette.

        Returns:
            The colour, or ``None`` when the style has no solid colour.

        """
        style = run.style
        if style.kind == "accent":
            return QColor(palette.accent)
        if style.kind in ("pos", "case", "number") and style.name:
            try:
                return palette.category_color(
                    cast("CategoryKind", style.kind), style.name
                )
            except KeyError:
                return None
        return None

    def _paint_tint(
        self, painter: QPainter, piece: DecorationPiece, palette: Palette
    ) -> None:
        """
        Paint a tint run's underline, with a dashed outline if low confidence.

        Args:
            painter: Painter in document coordinates.
            piece: The piece to paint.
            palette: The active palette.

        """
        color = self._tint_color(piece.run, palette)
        if color is None:
            return
        color.setAlpha(255)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, on=False)
        if piece.run.low_confidence:
            self._paint_outline(painter, piece.rect, color)
        self._paint_underline(
            painter, piece.rect, color, dashed=piece.run.low_confidence
        )

    @staticmethod
    def _paint_underline(
        painter: QPainter, rect: QRectF, color: QColor, *, dashed: bool
    ) -> None:
        """
        Draw the 3 px underline along the bottom of a piece.

        Args:
            painter: Painter in document coordinates.
            rect: The piece rectangle.
            color: Opaque line colour.

        Keyword Args:
            dashed: Whether to use a dashed rather than a solid line.

        """
        style = Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine
        pen = QPen(color, 3, style)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        y = rect.bottom() - 1.5
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

    @staticmethod
    def _paint_outline(painter: QPainter, rect: QRectF, color: QColor) -> None:
        """
        Draw the dashed outline of a low-confidence piece.

        Args:
            painter: Painter in document coordinates.
            rect: The piece rectangle.
            color: Opaque line colour.

        """
        painter.setPen(QPen(color, 1.5, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(0.5, 1, -0.5, -1))

    @staticmethod
    def ring_colors(palette: Palette) -> tuple[QColor, QColor]:
        """
        Return the colours of the selection ring and its halo.

        Args:
            palette: The active palette.

        Returns:
            ``(accent_ring, halo)``.

        """
        return QColor(palette.accent), QColor(RING_HALO_COLOR)

    @classmethod
    def _paint_ring(
        cls,
        painter: QPainter,
        rect: QRectF,
        palette: Palette,
        *,
        halo: bool = False,
    ) -> None:
        """
        Draw the selection ring around a piece.

        Args:
            painter: Painter in document coordinates.
            rect: The piece rectangle.
            palette: The active palette.

        Keyword Args:
            halo: Whether to stroke a 1 px halo outside the ring (the piece
                lies over the Current Match).

        """
        ring, halo_color = cls.ring_colors(palette)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, on=True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if halo:
            painter.setPen(QPen(halo_color, 1, Qt.PenStyle.SolidLine))
            painter.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), 3, 3)
        painter.setPen(QPen(ring, 2.5, Qt.PenStyle.SolidLine))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 3, 3)

    def _compute(self) -> list[DecorationPiece]:
        """
        Compute pieces for every run.

        Returns:
            The computed pieces.

        """
        editor = self.editor
        if not editor.uses_highlight_layers or editor.in_edit_mode:
            return []
        document = editor.document()
        result: list[DecorationPiece] = []
        for run in editor.highlight_layers.decoration_runs():
            result.extend(self._run_pieces(document, run))
        return result

    def _run_pieces(
        self, document: QTextDocument, run: DecorationRun
    ) -> list[DecorationPiece]:
        """
        Compute the per-line rectangles of one run.

        Args:
            document: The editor's document.
            run: The run to measure.

        Returns:
            One piece per laid-out line the run touches.

        """
        pieces: list[DecorationPiece] = []
        block = document.findBlock(run.start)
        last = document.findBlock(max(run.start, run.end - 1))
        while block.isValid():
            layout = block.layout()
            if layout is not None and layout.lineCount() > 0:
                pieces.extend(self._block_pieces(document, block, run))
            if block == last:
                break
            block = block.next()
        return pieces

    @staticmethod
    def _x_at(line: QTextLine, offset: int) -> float:
        """
        Return the x coordinate of a block-relative character offset.

        Args:
            line: The line containing the offset.
            offset: Character offset relative to the block start.

        Returns:
            The x coordinate within the line.

        """
        return float(cast("tuple[float, int]", line.cursorToX(offset))[0])

    def _block_pieces(
        self, document: QTextDocument, block: QTextBlock, run: DecorationRun
    ) -> list[DecorationPiece]:
        """
        Compute a run's rectangles within one block.

        Args:
            document: The editor's document.
            block: The block to measure.
            run: The run being measured.

        Returns:
            One piece per line of the block that the run overlaps.

        """
        layout = block.layout()
        origin = block_origin(document, block)
        base = block.position()
        pieces: list[DecorationPiece] = []
        for i in range(layout.lineCount()):
            line = layout.lineAt(i)
            line_start = base + line.textStart()
            line_end = line_start + line.textLength()
            start = max(run.start, line_start)
            end = min(run.end, line_end)
            if start >= end:
                continue
            x0 = self._x_at(line, start - base)
            x1 = self._x_at(line, end - base)
            rect = QRectF(
                origin.x() + x0, origin.y() + line.y(), x1 - x0, line.height()
            )
            pieces.append(DecorationPiece(rect, run))
        return pieces
