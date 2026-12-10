"""Row value objects for the Full Translation table (ADR 0030 D1)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from oeapp.models.headings import HeadingRole
    from oeapp.models.sentence import Sentence


class RowKind(StrEnum):
    """
    The kind of one table row.
    """

    #: A heading sentence on its own row.
    HEADING = "heading"
    #: Consecutive prose sentences of one paragraph.
    PARAGRAPH = "paragraph"
    #: One verse sentence.
    STANZA = "stanza"


@dataclass(frozen=True)
class TableRow:
    """
    One planned table row.

    Args:
        kind: The row kind.
        sentences: The sentences shown in the row, in display order.
        gutter_label: Paragraph number or first verse line; ``""`` if none.
        heading_role: The heading role for a ``HEADING`` row.
        is_first_sentence: True only for the project's first sentence.

    """

    #: The row kind.
    kind: RowKind
    #: The sentences shown in the row.
    sentences: tuple[Sentence, ...]
    #: The gutter label.
    gutter_label: str
    #: The heading role for a heading row.
    heading_role: HeadingRole | None = None
    #: Whether the row holds the project's first sentence.
    is_first_sentence: bool = False


@dataclass(frozen=True)
class ChapterRows:
    """
    The rows of one chapter.

    Args:
        chapter_id: The chapter id, or ``None`` for sentences before any chapter.
        rows: The chapter's rows in order.

    """

    #: The chapter id.
    chapter_id: int | None
    #: The chapter's rows.
    rows: tuple[TableRow, ...]
