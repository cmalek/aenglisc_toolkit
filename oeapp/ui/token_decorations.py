"""Geometry of editor-drawn token decorations (rectangles per laid-out line)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QPoint, QPointF, QRectF
from PySide6.QtGui import QTextBlock, QTextDocument, QTextLine

from oeapp.ui.highlight_layers import DecorationRun

if TYPE_CHECKING:
    from oeapp.ui.oe_text_edit import OldEnglishTextEdit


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
            The label, or ``""`` when no labelled piece is under ``pos``.

        """
        point = QPointF(
            pos.x() + self.editor.horizontalScrollBar().value(),
            pos.y() + self.editor.verticalScrollBar().value(),
        )
        for piece in self.pieces():
            if piece.run.label and piece.rect.contains(point):
                return piece.run.label
        return ""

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
