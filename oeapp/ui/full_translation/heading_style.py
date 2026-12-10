"""The Full Translation heading style, shared by every column renderer."""

from typing import TYPE_CHECKING, Final

from PySide6.QtGui import (
    QFont,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)

from oeapp.models.headings import HeadingRole
from oeapp.models.text_flow import plain_text_separator, sentence_separator_kind

if TYPE_CHECKING:
    from oeapp.models.sentence import Sentence


class HeadingStyle:
    """
    Formats heading sentences in the Full Translation columns.

    Both columns style a heading's characters and block the same way, so the
    rules live here. Stored text is never changed: capitals are a render flag.
    """

    #: Top margin of a chapter heading that is the project's first sentence.
    FIRST_CHAPTER_TOP: Final[float] = 4
    #: Top margin of every other chapter heading.
    CHAPTER_TOP: Final[float] = 22
    #: Bottom margin of a chapter heading.
    CHAPTER_BOTTOM: Final[float] = 16
    #: Top and bottom margin of a section heading.
    SECTION_MARGIN: Final[float] = 12
    #: Top and bottom margin of a subsection heading.
    SUBSECTION_MARGIN: Final[float] = 6

    @classmethod
    def char_format(cls, role: str) -> QTextCharFormat:
        """
        Build the character format for a heading role.

        Args:
            role: A ``Sentence.heading_role`` value.

        Returns:
            Bold capitals for a chapter, bold for a section, italic for a
            subsection.

        """
        fmt = QTextCharFormat()
        if role == HeadingRole.CHAPTER:
            fmt.setFontCapitalization(QFont.Capitalization.AllUppercase)
            fmt.setFontWeight(QFont.Weight.Bold)
        elif role == HeadingRole.SECTION:
            fmt.setFontWeight(QFont.Weight.Bold)
        else:
            fmt.setFontItalic(True)
        return fmt

    @classmethod
    def block_format(cls, role: str, *, is_first: bool) -> QTextBlockFormat:
        """
        Build the block format for a heading role.

        Args:
            role: A ``Sentence.heading_role`` value.

        Keyword Args:
            is_first: Whether the heading is the project's first sentence.

        Returns:
            The block format carrying the heading's top and bottom margins.

        """
        fmt = QTextBlockFormat()
        if role == HeadingRole.CHAPTER:
            fmt.setTopMargin(cls.FIRST_CHAPTER_TOP if is_first else cls.CHAPTER_TOP)
            fmt.setBottomMargin(cls.CHAPTER_BOTTOM)
        else:
            margin = (
                cls.SECTION_MARGIN
                if role == HeadingRole.SECTION
                else cls.SUBSECTION_MARGIN
            )
            fmt.setTopMargin(margin)
            fmt.setBottomMargin(margin)
        return fmt

    @classmethod
    def apply(
        cls,
        cursor: QTextCursor,
        sentence: "Sentence",
        start: int,
        end: int,
        *,
        is_first: bool,
    ) -> None:
        """
        Style a heading sentence's inserted range, if it is a heading.

        Args:
            cursor: Cursor on the document; its position is restored.
            sentence: The sentence just inserted.
            start: Document position where the sentence begins.
            end: Document position where the sentence ends.

        Keyword Args:
            is_first: Whether the sentence is the project's first sentence.

        Side Effects:
            Merges character and block formats into the document.

        """
        role = sentence.heading_role
        if role is None:
            return
        resume = cursor.position()
        cursor.setPosition(start)
        cursor.setBlockFormat(cls.block_format(role, is_first=is_first))
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.mergeCharFormat(cls.char_format(role))
        cursor.setPosition(resume)

    @staticmethod
    def separator(previous: "Sentence | None", sentence: "Sentence") -> str:
        """
        Return the gap inserted before a sentence.

        A heading owns its block, so a gap next to a heading always contains
        a line break.

        Args:
            previous: The previous rendered sentence, if any.
            sentence: The sentence about to be inserted.

        Returns:
            The plain-text separator for the pair.

        """
        kind = sentence_separator_kind(previous, sentence, has_titles=False)
        gap = plain_text_separator(kind)
        if (
            previous is not None
            and "\n" not in gap
            and (previous.heading_role or sentence.heading_role)
        ):
            return "\n"
        return gap

    @staticmethod
    def insert_gap(cursor: QTextCursor, gap: str) -> None:
        """
        Insert a sentence separator, giving every new block a default format.

        ``QTextCursor.insertText`` copies the current block's format into any
        block it creates, so a heading's margins would leak into the blocks
        that follow it.

        Args:
            cursor: Cursor at the insertion point.
            gap: The separator from :meth:`separator`.

        Side Effects:
            Inserts text and blocks at the cursor.

        """
        for index, part in enumerate(gap.split("\n")):
            if index:
                cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
            if part:
                cursor.insertText(part)

    @staticmethod
    def modern_text(sentence: "Sentence") -> str:
        """
        Return the Modern English body for a sentence.

        Args:
            sentence: The sentence to render.

        Returns:
            ``text_modern`` when it has non-blank text, else ``text_oe`` for a
            heading, else ``[...]``.

        """
        if sentence.text_modern and sentence.text_modern.strip():
            return sentence.text_modern
        return sentence.text_oe if sentence.heading_role else "[...]"
