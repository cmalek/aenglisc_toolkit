"""Plan Full Translation table rows from a project (ADR 0030 D1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from oeapp.models.full_translation_rows import ChapterRows, RowKind, TableRow
from oeapp.models.headings import HeadingRole

if TYPE_CHECKING:
    from oeapp.models.project import Project
    from oeapp.models.sentence import Sentence


class _RowAccumulator:
    """
    Per-run state: the chapter groups built so far and the open paragraph row.
    """

    def __init__(self) -> None:
        """Start with no chapters and no open row."""
        #: Finished chapter groups.
        self.chapters: list[ChapterRows] = []
        #: Id of the chapter being filled.
        self._chapter_id: int | None = None
        #: Whether any chapter group has been started.
        self._started = False
        #: Rows of the chapter being filled.
        self._rows: list[TableRow] = []
        #: Open paragraph row: (paragraph id, sentences, gutter, is_first).
        self._open: tuple[int, list[Sentence], str, bool] | None = None
        #: Paragraph id whose number was already used as a gutter.
        self._numbered: int | None = None
        #: Whether the first sentence has been consumed.
        self._seen_first = False

    def add(self, sentence: Sentence) -> None:
        """
        Add one sentence in display order.

        Args:
            sentence: The next sentence.

        """
        paragraph = sentence.paragraph
        chapter_id = paragraph.section.chapter.id if paragraph else self._chapter_id
        if not self._started or chapter_id != self._chapter_id:
            self._start_chapter(chapter_id)
        first = not self._seen_first
        self._seen_first = True
        if sentence.heading_role:
            self._close()
            self._push(
                RowKind.HEADING,
                [sentence],
                "",
                first,
                HeadingRole(sentence.heading_role),
            )
        elif sentence.is_verse:
            self._close()
            label = str(sentence.verse_line_start)
            self._push(RowKind.STANZA, [sentence], label, first)
        else:
            self._add_prose(sentence, first)

    def finish(self) -> list[ChapterRows]:
        """
        Close the open chapter and return all groups.

        Returns:
            The planned chapter groups.

        """
        if self._started:
            self._start_chapter(self._chapter_id)
        return self.chapters

    def _add_prose(self, sentence: Sentence, first: bool) -> None:
        """
        Extend the open paragraph row or open a new one.

        Args:
            sentence: A prose sentence.
            first: Whether it is the project's first sentence.

        """
        paragraph = sentence.paragraph
        pid = paragraph.id if paragraph else -1
        if self._open is not None and self._open[0] == pid:
            self._open[1].append(sentence)
            return
        self._close()
        gutter = ""
        if paragraph is not None and self._numbered != pid:
            gutter = str(paragraph.order)
            self._numbered = pid
        self._open = (pid, [sentence], gutter, first)

    def _close(self) -> None:
        """Emit the open paragraph row, if any."""
        if self._open is None:
            return
        _pid, sentences, gutter, first = self._open
        self._push(RowKind.PARAGRAPH, sentences, gutter, first)
        self._open = None

    def _push(
        self,
        kind: RowKind,
        sentences: list[Sentence],
        gutter: str,
        first: bool,
        role: HeadingRole | None = None,
    ) -> None:
        """
        Append a row to the current chapter.

        Args:
            kind: The row kind.
            sentences: The row's sentences.
            gutter: The gutter label.
            first: Whether it holds the first sentence.
            role: The heading role, for heading rows.

        """
        self._rows.append(TableRow(kind, tuple(sentences), gutter, role, first))

    def _start_chapter(self, chapter_id: int | None) -> None:
        """
        Finish the current chapter group and begin another.

        Args:
            chapter_id: The new chapter's id.

        """
        self._close()
        if self._started:
            self.chapters.append(ChapterRows(self._chapter_id, tuple(self._rows)))
        self._rows = []
        self._chapter_id = chapter_id
        self._started = True


class FullTranslationRowPlanner:
    """
    Groups a project's sentences into chapter row plans.

    Args:
        project: The project to plan.

    """

    def __init__(self, project: Project) -> None:
        """
        Store the project.

        Args:
            project: The project to plan.

        """
        #: The project to plan.
        self.project = project

    def plan(self) -> list[ChapterRows]:
        """
        Plan the table rows.

        Returns:
            One ``ChapterRows`` per chapter, in order.

        """
        acc = _RowAccumulator()
        for sentence in self.project.sentences:
            acc.add(sentence)
        return acc.finish()
