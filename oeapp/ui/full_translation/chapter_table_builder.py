"""Builds one chapter of the Full Translation view as a ``QTextTable`` (ADR 0030)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QFont, QTextCursor, QTextLength, QTextTableFormat

from oeapp.models.full_translation_rows import RowKind
from oeapp.ui.full_translation.caesura import CaesuraSpacer
from oeapp.ui.full_translation.constants import GUTTER_WIDTH_PX
from oeapp.ui.full_translation.row_writers import (
    ColumnStyles,
    HeadingRowWriter,
    ParagraphRowWriter,
    RowWriter,
    SentenceRunWriter,
    StanzaRowWriter,
)
from oeapp.ui.full_translation.view_mode import Column

if TYPE_CHECKING:
    from PySide6.QtGui import QTextDocument

    from oeapp.models.full_translation_rows import ChapterRows
    from oeapp.services.note_numbering import NoteNumbering
    from oeapp.ui.full_translation.view_mode import ViewMode


class ChapterTableBuilder:
    """
    Writes a chapter's planned rows into a document as one table.

    The table has a gutter column and one column per content column of the
    view mode; each planned row is one table row, filled by the writer for its
    kind. Both content columns share one fixed line height so they align.

    Args:
        oe_font: Pixel-sized Old English font.
        me_font: Pixel-sized Modern English font.
        notes: Project-wide note numbering.

    """

    def __init__(self, oe_font: QFont, me_font: QFont, notes: NoteNumbering) -> None:
        """
        Store the fonts and the note numbering.

        Args:
            oe_font: Pixel-sized Old English font.
            me_font: Pixel-sized Modern English font.
            notes: Project-wide note numbering.

        """
        #: Old English font, also the document default.
        self._oe_font = oe_font
        #: Modern English font.
        self._me_font = me_font
        #: Project-wide note numbering.
        self._notes = notes

    def build(
        self, document: QTextDocument, chapter: ChapterRows, mode: ViewMode
    ) -> None:
        """
        Replace the document's content with the chapter's table.

        The table is inserted and heading rows are merged before any cell is
        filled, and cells are then filled in document order.

        Args:
            document: The document to fill.
            chapter: The chapter's planned rows.
            mode: Which content columns to show.

        Raises:
            NotImplementedError: A row has a kind no writer handles; the
                document is left untouched.

        Side Effects:
            Clears the document and sets its default font.

        """
        writers = self._writers()
        for row in chapter.rows:
            if row.kind not in writers:
                msg = f"No row writer for {row.kind}"
                raise NotImplementedError(msg)
        document.clear()
        document.setDefaultFont(self._oe_font)
        columns = 1 + len(mode.columns)
        cursor = QTextCursor(document)
        table = cursor.insertTable(
            max(len(chapter.rows), 1), columns, self._table_format(columns)
        )
        for index, row in enumerate(chapter.rows):
            if row.kind is RowKind.HEADING:
                table.mergeCells(index, 0, 1, columns)
        for index, row in enumerate(chapter.rows):
            writers[row.kind].write(table, index, row, mode)
        if document.textWidth() > 0:
            self.fit_columns(document, document.textWidth())

    @staticmethod
    def fit_columns(document: QTextDocument, width: float) -> None:
        """
        Make the content columns equal at a text width.

        Percentages are shares of the whole table, so with a fixed gutter they
        must be worked out from the width; call this again when it changes.

        Args:
            document: A document built by :meth:`build`.
            width: The document's text width in pixels.

        Side Effects:
            Replaces the table's column width constraints.

        """
        cursor = QTextCursor(document)
        cursor.setPosition(1)
        table = cursor.currentTable()
        if table is None or table.columns() < 2:  # noqa: PLR2004
            return
        content = width - 2 * document.documentMargin()
        share = (content - GUTTER_WIDTH_PX) / (table.columns() - 1)
        percent = max(share, 1.0) / max(content, 1.0) * 100
        fmt = table.format()
        fmt.setColumnWidthConstraints(
            [QTextLength(QTextLength.Type.FixedLength, GUTTER_WIDTH_PX)]
            + [QTextLength(QTextLength.Type.PercentageLength, percent)]
            * (table.columns() - 1)
        )
        table.setFormat(fmt)

    def _writers(self) -> dict[RowKind, RowWriter]:
        """
        Build the row writer for each supported row kind.

        Returns:
            Writers keyed by row kind.

        """
        styles = ColumnStyles(self._oe_font, self._me_font)
        runs = SentenceRunWriter(styles, self._notes)
        return {
            RowKind.HEADING: HeadingRowWriter(styles, runs),
            RowKind.PARAGRAPH: ParagraphRowWriter(styles, runs),
            RowKind.STANZA: StanzaRowWriter(
                styles,
                runs,
                {
                    Column.OLD_ENGLISH: CaesuraSpacer(self._oe_font),
                    Column.MODERN_ENGLISH: CaesuraSpacer(self._me_font),
                },
            ),
        }

    @staticmethod
    def _table_format(columns: int) -> QTextTableFormat:
        """
        Build the borderless full-width table format.

        Args:
            columns: Total columns, the gutter included.

        Returns:
            The table format with a fixed gutter and equal content columns.

        """
        fmt = QTextTableFormat()
        fmt.setBorder(0)
        fmt.setCellSpacing(0)
        fmt.setCellPadding(0)
        fmt.setHeaderRowCount(0)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        # Until the width is known, variable columns share what the gutter
        # leaves; :meth:`fit_columns` makes them exactly equal.
        fmt.setColumnWidthConstraints(
            [QTextLength(QTextLength.Type.FixedLength, GUTTER_WIDTH_PX)]
            + [QTextLength(QTextLength.Type.VariableLength, 0)] * (columns - 1)
        )
        return fmt
