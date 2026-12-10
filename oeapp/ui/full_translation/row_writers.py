"""Writers that fill one table row of a chapter table (ADR 0030 D1, D2)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Protocol

from PySide6.QtGui import (
    QColor,
    QFont,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextTableCellFormat,
)

from oeapp.ui.full_translation.constants import (
    CAESURA_MIN_RUN,
    COLUMN_GAP_PX,
    PROSE_LINE_HEIGHT_PX,
    ROW_GAP_PX,
)
from oeapp.ui.full_translation.heading_style import HeadingStyle
from oeapp.ui.full_translation.properties import (
    COLUMN_PROPERTY,
    GUTTER_PROPERTY,
    NOTE_ID_PROPERTY,
    SENTENCE_ID_PROPERTY,
    TOKEN_ID_PROPERTY,
)
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PySide6.QtGui import QTextTable

    from oeapp.models.full_translation_rows import TableRow
    from oeapp.models.sentence import Sentence
    from oeapp.services.note_numbering import NoteNumbering
    from oeapp.ui.full_translation.caesura import CaesuraSpacer

#: Pixel size of the gutter number.
_GUTTER_FONT_PX = 12

#: A span of text, ``(start, end, format)``, whose format is merged into its run.
Span = tuple[int, int, QTextCharFormat]


class RowWriter(Protocol):
    """Fills the cells of one planned row in a chapter table."""

    def write(
        self, table: QTextTable, index: int, row: TableRow, mode: ViewMode
    ) -> None:
        """
        Fill the cells of one row.

        Args:
            table: The chapter table.
            index: Zero-based table row index.
            row: The planned row.
            mode: Which content columns the table shows.

        """


class ColumnStyles:
    """
    Character, block and cell formats shared by every row writer.

    Colours come from the current palette at construction time.

    Args:
        oe_font: Pixel-sized Old English font.
        me_font: Pixel-sized Modern English font.

    """

    def __init__(self, oe_font: QFont, me_font: QFont) -> None:
        """
        Store the fonts and read the palette.

        Args:
            oe_font: Pixel-sized Old English font.
            me_font: Pixel-sized Modern English font.

        """
        palette = theme().current()
        #: Old English character format.
        self.oe = self._char(oe_font, None)
        #: Modern English character format, in the ``text_modern`` colour.
        self.me = self._char(me_font, QColor(palette.text_modern))
        gutter_font = QFont()
        gutter_font.setPixelSize(_GUTTER_FONT_PX)
        gutter_font.setWeight(QFont.Weight.DemiBold)
        #: Gutter number character format.
        self.gutter = self._char(gutter_font, QColor(palette.muted))
        self.gutter.setProperty(GUTTER_PROPERTY, 1)
        self.gutter.setProperty(COLUMN_PROPERTY, Column.GUTTER.value)

    @staticmethod
    def _char(font: QFont, color: QColor | None) -> QTextCharFormat:
        """
        Build a character format.

        Args:
            font: The font to set.
            color: Foreground colour, or ``None`` to inherit.

        Returns:
            The format.

        """
        fmt = QTextCharFormat()
        fmt.setFont(font)
        if color is not None:
            fmt.setForeground(color)
        return fmt

    @staticmethod
    def block(base: QTextBlockFormat | None = None) -> QTextBlockFormat:
        """
        Build a block format on the shared fixed line height.

        Args:
            base: A block format to start from, such as a heading's.

        Returns:
            The format with the fixed ``PROSE_LINE_HEIGHT_PX`` line height.

        """
        fmt = QTextBlockFormat(base) if base is not None else QTextBlockFormat()
        fmt.setLineHeight(
            float(PROSE_LINE_HEIGHT_PX),
            QTextBlockFormat.LineHeightTypes.FixedHeight.value,
        )
        return fmt

    @staticmethod
    def cell(column: int, columns: int, *, merged: bool) -> QTextTableCellFormat:
        """
        Build a cell format: row gap above and below, column gap between.

        Args:
            column: The cell's column index (0 is the gutter).
            columns: Total columns in the table.

        Keyword Args:
            merged: Whether the cell spans every column.

        Returns:
            The cell format.

        """
        fmt = QTextTableCellFormat()
        fmt.setTopPadding(ROW_GAP_PX / 2)
        fmt.setBottomPadding(ROW_GAP_PX / 2)
        fmt.setLeftPadding(0)
        fmt.setRightPadding(0)
        if not merged and columns == 3 and column in (1, 2):  # noqa: PLR2004
            half = COLUMN_GAP_PX / 2
            if column == 1:
                fmt.setRightPadding(half)
            else:
                fmt.setLeftPadding(half)
        return fmt


class SentenceRunWriter:
    """
    Writes one sentence's runs into a cursor, tagged for later read-back.

    Old English runs carry the token id, the token's ``order_index``, the
    sentence id and the column; note numbers are transparent pill gaps in the
    Old English column only. Modern English runs carry the sentence id and the
    column.

    Args:
        styles: The shared formats.
        notes: Project-wide note numbering.

    """

    def __init__(self, styles: ColumnStyles, notes: NoteNumbering) -> None:
        """
        Store the collaborators.

        Args:
            styles: The shared formats.
            notes: Project-wide note numbering.

        """
        #: Shared formats.
        self._styles = styles
        #: Project-wide note numbering.
        self._notes = notes

    def write_old_english(
        self,
        cursor: QTextCursor,
        sentence: Sentence,
        extra: QTextCharFormat | None = None,
    ) -> None:
        """
        Write a sentence's Old English text as token, gap and note runs.

        Args:
            cursor: Cursor to write at; left after the text.
            sentence: The sentence to write.
            extra: A format merged into every text run, such as a heading's.

        Side Effects:
            Inserts text at the cursor.

        """
        self.write_old_english_range(
            cursor, sentence, (0, len(sentence.text_oe)), extra=extra
        )

    def write_old_english_range(
        self,
        cursor: QTextCursor,
        sentence: Sentence,
        bounds: tuple[int, int],
        *,
        extra: QTextCharFormat | None = None,
        spans: Sequence[Span] = (),
    ) -> None:
        """
        Write part of a sentence's Old English text as token, gap and note runs.

        A token never spans the range's ends. Note gaps follow their end token
        and so sit outside any span.

        Args:
            cursor: Cursor to write at; left after the text.
            sentence: The sentence to write.
            bounds: ``(start, end)`` offsets in ``text_oe``.

        Keyword Args:
            extra: A format merged into every text run, such as a heading's.
            spans: Offset ranges of ``text_oe`` whose format is merged into
                the plain text runs they cover, such as caesura gaps.

        Side Effects:
            Inserts text at the cursor.

        """
        text = sentence.text_oe
        tokens, starts = sentence.sorted_tokens
        note_numbers = self._notes.end_token_numbers(sentence.id)
        plain = self._run_format(self._styles.oe, sentence, Column.OLD_ENGLISH, extra)
        start, end = bounds
        done = start
        for token in tokens:
            token_start = starts[token.id]
            token_end = token_start + len(token.surface)
            if token_start < start or token_end > end:
                continue
            self._insert_spanned(cursor, text, (done, token_start), plain, spans)
            fmt = QTextCharFormat(plain)
            fmt.setProperty(TOKEN_ID_PROPERTY, token.id)
            fmt.setProperty(OldEnglishTextEdit.TOKEN_INDEX_PROPERTY, token.order_index)
            cursor.insertText(token.surface, fmt)
            for number in note_numbers.get(token.id, []):
                self._insert_gap(cursor, sentence, number)
            done = token_end
        self._insert_spanned(cursor, text, (done, end), plain, spans)

    def write_modern_english(
        self,
        cursor: QTextCursor,
        sentence: Sentence,
        text: str,
        extra: QTextCharFormat | None = None,
        spans: Sequence[Span] = (),
    ) -> None:
        """
        Write a sentence's Modern English text as one run, or split at spans.

        Args:
            cursor: Cursor to write at; left after the text.
            sentence: The sentence the text belongs to.
            text: The text to write.
            extra: A format merged into the run, such as a heading's.
            spans: Offset ranges of ``text`` whose format is merged into the
                run they cover, such as caesura gaps.

        Side Effects:
            Inserts text at the cursor.

        """
        base = self._run_format(self._styles.me, sentence, Column.MODERN_ENGLISH, extra)
        pos = 0
        for span_start, span_end, span_fmt in spans:
            if span_start > pos:
                cursor.insertText(text[pos:span_start], base)
            fmt = QTextCharFormat(base)
            fmt.merge(span_fmt)
            cursor.insertText(text[span_start:span_end], fmt)
            pos = span_end
        if pos < len(text) or not text:
            cursor.insertText(text[pos:], base)

    def write_joiner(self, cursor: QTextCursor, column: Column) -> None:
        """
        Write the single space between two sentences of a paragraph.

        Args:
            cursor: Cursor to write at.
            column: The column being written.

        Side Effects:
            Inserts a space at the cursor.

        """
        base = self._styles.oe if column is Column.OLD_ENGLISH else self._styles.me
        fmt = QTextCharFormat(base)
        fmt.setProperty(COLUMN_PROPERTY, column.value)
        cursor.insertText(" ", fmt)

    @staticmethod
    def _run_format(
        base: QTextCharFormat,
        sentence: Sentence,
        column: Column,
        extra: QTextCharFormat | None,
    ) -> QTextCharFormat:
        """
        Build a run format carrying the sentence id and column.

        Args:
            base: The column's character format.
            sentence: The sentence the run belongs to.
            column: The column of the run.
            extra: A format merged on top, or ``None``.

        Returns:
            The run format.

        """
        fmt = QTextCharFormat(base)
        if extra is not None:
            fmt.merge(extra)
        fmt.setProperty(SENTENCE_ID_PROPERTY, sentence.id)
        fmt.setProperty(COLUMN_PROPERTY, column.value)
        return fmt

    def _insert_spanned(
        self,
        cursor: QTextCursor,
        text: str,
        bounds: tuple[int, int],
        base: QTextCharFormat,
        spans: Sequence[Span],
    ) -> None:
        """
        Insert non-token Old English text, tagged with the sentence only.

        Args:
            cursor: Cursor to write at.
            text: The sentence's whole Old English text.
            bounds: ``(start, end)`` offsets of the part to insert.
            base: The runs' format, carrying the sentence id and column.
            spans: Ranges whose format is merged into the runs they cover.

        """
        pos, end = bounds
        for span_start, span_end, span_fmt in spans:
            if span_end <= pos or span_start >= end:
                continue
            if span_start > pos:
                cursor.insertText(text[pos:span_start], base)
            fmt = QTextCharFormat(base)
            fmt.merge(span_fmt)
            cursor.insertText(text[max(span_start, pos) : min(span_end, end)], fmt)
            pos = min(span_end, end)
        if pos < end:
            cursor.insertText(text[pos:end], base)

    @staticmethod
    def _insert_gap(cursor: QTextCursor, sentence: Sentence, number: int) -> None:
        """
        Insert the transparent gap a note pill is painted over.

        Args:
            cursor: Cursor to write at.
            sentence: The sentence the note belongs to.
            number: The project-wide note number.

        """
        fmt = NoteBadge.gap_format(
            {
                SENTENCE_ID_PROPERTY: sentence.id,
                NOTE_ID_PROPERTY: number,
                COLUMN_PROPERTY: Column.OLD_ENGLISH.value,
            }
        )
        cursor.insertText(NoteBadge.gap_text(str(number)), fmt)


class _RowWriterBase:
    """
    Shared cell plumbing of the row writers.

    Args:
        styles: The shared formats.
        runs: The sentence run writer.

    """

    def __init__(self, styles: ColumnStyles, runs: SentenceRunWriter) -> None:
        """
        Store the collaborators.

        Args:
            styles: The shared formats.
            runs: The sentence run writer.

        """
        #: Shared formats.
        self._styles = styles
        #: Sentence run writer.
        self._runs = runs

    def _cursor(
        self,
        table: QTextTable,
        index: int,
        column: int,
        *,
        merged: bool,
        base: QTextBlockFormat | None = None,
    ) -> QTextCursor:
        """
        Format a cell and return a cursor in its first block.

        Args:
            table: The chapter table.
            index: Table row index.
            column: Table column index.

        Keyword Args:
            merged: Whether the cell spans every column.
            base: A block format to start from.

        Returns:
            A cursor at the start of the cell.

        """
        cell = table.cellAt(index, column)
        cell.setFormat(ColumnStyles.cell(column, table.columns(), merged=merged))
        cursor = cell.firstCursorPosition()
        cursor.setBlockFormat(ColumnStyles.block(base))
        return cursor


class ParagraphRowWriter(_RowWriterBase):
    """
    Writes a paragraph row: the number in the gutter, sentences joined by a
    single space in each content column.
    """

    def write(
        self, table: QTextTable, index: int, row: TableRow, mode: ViewMode
    ) -> None:
        """
        Fill the gutter and content cells of a paragraph row.

        Args:
            table: The chapter table.
            index: Zero-based table row index.
            row: The planned row.
            mode: Which content columns the table shows.

        Side Effects:
            Inserts text into the table's cells.

        """
        gutter = self._cursor(table, index, 0, merged=False)
        if row.gutter_label:
            gutter.insertText(row.gutter_label, self._styles.gutter)
        for offset, column in enumerate(mode.columns, start=1):
            cursor = self._cursor(table, index, offset, merged=False)
            self._write_column(cursor, row, column)

    def _write_column(self, cursor: QTextCursor, row: TableRow, column: Column) -> None:
        """
        Write every sentence of a row into one content cell.

        Args:
            cursor: Cursor at the start of the cell.
            row: The planned row.
            column: The content column being written.

        """
        for position, sentence in enumerate(row.sentences):
            if position:
                self._runs.write_joiner(cursor, column)
            if column is Column.OLD_ENGLISH:
                self._runs.write_old_english(cursor, sentence)
            else:
                text = HeadingStyle.modern_text(sentence)
                self._runs.write_modern_english(cursor, sentence, text)


class HeadingRowWriter(_RowWriterBase):
    """
    Writes a heading row into one cell merged across every column.

    Side by side, the Old English text comes first and the Modern English text
    follows in a second block when it differs; a single-column mode shows that
    column's text.
    """

    def write(
        self, table: QTextTable, index: int, row: TableRow, mode: ViewMode
    ) -> None:
        """
        Fill the merged heading cell.

        Args:
            table: The chapter table.
            index: Zero-based table row index.
            row: The planned row.
            mode: Which content columns the table shows.

        Side Effects:
            Inserts text into the table's cells.

        """
        role = row.heading_role
        sentence = row.sentences[0]
        assert role is not None  # noqa: S101
        block = HeadingStyle.block_format(role, is_first=row.is_first_sentence)
        extra = HeadingStyle.char_format(role)
        cursor = self._cursor(table, index, 0, merged=True, base=block)
        modern = HeadingStyle.modern_text(sentence)
        columns = [
            column
            for column in mode.columns
            if not (
                column is Column.MODERN_ENGLISH
                and len(mode.columns) > 1
                and modern == sentence.text_oe
            )
        ]
        for position, column in enumerate(columns):
            if position:
                cursor.insertBlock(ColumnStyles.block(block), QTextCharFormat())
            if column is Column.OLD_ENGLISH:
                self._runs.write_old_english(cursor, sentence, extra)
            else:
                self._runs.write_modern_english(cursor, sentence, modern, extra)


class StanzaRowWriter(_RowWriterBase):
    """
    Writes a stanza row: one block per source line in each content column.

    Every block uses the shared fixed line height, so lines keep the same
    pitch in both columns. A caesura (a run of spaces between words) becomes
    a letter-spaced gap sized from its own column's font; a line that begins
    with spaces (a b-verse alone) gets a fixed indent. The gutter holds the
    row's label on the first line only.

    Args:
        styles: The shared formats.
        runs: The sentence run writer.
        spacers: The caesura spacer of each content column.

    """

    #: A run of leading spaces, which marks a b-verse written without its a-verse.
    _LEADING = re.compile(rf" {{{CAESURA_MIN_RUN},}}(?=\S)")

    def __init__(
        self,
        styles: ColumnStyles,
        runs: SentenceRunWriter,
        spacers: dict[Column, CaesuraSpacer],
    ) -> None:
        """
        Store the collaborators.

        Args:
            styles: The shared formats.
            runs: The sentence run writer.
            spacers: The caesura spacer of each content column.

        """
        super().__init__(styles, runs)
        #: Caesura spacer per content column.
        self._spacers = spacers

    def write(
        self, table: QTextTable, index: int, row: TableRow, mode: ViewMode
    ) -> None:
        """
        Fill the gutter and content cells of a stanza row.

        Args:
            table: The chapter table.
            index: Zero-based table row index.
            row: The planned row.
            mode: Which content columns the table shows.

        Side Effects:
            Inserts text and blocks into the table's cells.

        """
        gutter = self._cursor(table, index, 0, merged=False)
        if row.gutter_label:
            gutter.insertText(row.gutter_label, self._styles.gutter)
        sentence = row.sentences[0]
        for offset, column in enumerate(mode.columns, start=1):
            cursor = self._cursor(table, index, offset, merged=False)
            if column is Column.OLD_ENGLISH:
                self._write_old_english(cursor, sentence)
            else:
                self._write_modern_english(cursor, sentence)

    def _write_old_english(self, cursor: QTextCursor, sentence: Sentence) -> None:
        """
        Write each Old English source line as its own block.

        Args:
            cursor: Cursor at the start of the cell.
            sentence: The verse sentence.

        """
        spacer = self._spacers[Column.OLD_ENGLISH]
        start = 0
        for position, line in enumerate(sentence.text_oe.split("\n")):
            if position:
                cursor.insertBlock(ColumnStyles.block(), QTextCharFormat())
            spans = self._spans(spacer, line, start)
            self._runs.write_old_english_range(
                cursor, sentence, (start, start + len(line)), spans=spans
            )
            start += len(line) + 1

    def _write_modern_english(self, cursor: QTextCursor, sentence: Sentence) -> None:
        """
        Write each Modern English source line as its own block.

        Args:
            cursor: Cursor at the start of the cell.
            sentence: The verse sentence.

        """
        spacer = self._spacers[Column.MODERN_ENGLISH]
        for position, line in enumerate(HeadingStyle.modern_text(sentence).split("\n")):
            if position:
                cursor.insertBlock(ColumnStyles.block(), QTextCharFormat())
            self._runs.write_modern_english(
                cursor, sentence, line, spans=self._spans(spacer, line, 0)
            )

    @classmethod
    def _spans(cls, spacer: CaesuraSpacer, line: str, offset: int) -> list[Span]:
        """
        Find the gap spans of one line.

        Args:
            spacer: The column's caesura spacer.
            line: The line's text.
            offset: Offset of the line in the text the spans refer to.

        Returns:
            The leading indent span, if any, and one span per caesura.

        """
        spans: list[Span] = []
        lead = cls._LEADING.match(line)
        if lead:
            spans.append(
                (offset, offset + lead.end(), spacer.leading_format(lead.end()))
            )
        pos = 0
        for text, is_gap in spacer.split(line):
            if is_gap:
                spans.append(
                    (
                        offset + pos,
                        offset + pos + len(text),
                        spacer.gap_format(len(text)),
                    )
                )
            pos += len(text)
        return spans
