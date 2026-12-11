# ruff: noqa: INP001, T201, S311, PLR2004, FBT003
r"""
Performance gate for the Full Translation chapter-table design (ADR 0030 D6).

Builds one ``QTextTable`` per chapter from plain rows (no database), shows the
stack in a scroll area and prints first-paint and relayout timings per input.
With ``--real`` the production ``ChapterStack`` (planner, ``ChapterTableBuilder``,
one ``ChapterTextEdit`` per chapter) is measured instead, with real widgets and
a real viewport resize.

Usage::

    QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/gate_full_translation_table.py \\
        --json tests/fixtures/The_Battle_of_Maldon.json --beowulf --bede \\
        --chronicle --synthetic 5000 --chapters 50
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QFont,
    QFontInfo,
    QFontMetricsF,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextLength,
    QTextTable,
    QTextTableCell,
    QTextTableFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: Old English face family and pixel size (spike configuration).
OE_FAMILY: Final[str] = "Junicode"
#: Old English font pixel size.
OE_FONT_PX: Final[int] = 23
#: Modern English face family.
ME_FAMILY: Final[str] = "Inter"
#: Modern English font pixel size.
ME_FONT_PX: Final[int] = 18
#: Fixed line height in pixels for verse and prose blocks in both columns.
LINE_HEIGHT_PX: Final[float] = 29.0
#: Target width in pixels of one caesura run.
CAESURA_PX: Final[float] = 28.75
#: Width in pixels of the gutter column.
GUTTER_PX: Final[float] = 40.0
#: Viewport width and height in pixels used for the gate.
VIEW_W: Final[int] = 1100
VIEW_H: Final[int] = 720
#: Amount the viewport is narrowed for the relayout measurement.
NARROW_PX: Final[int] = 100
#: Verdict thresholds in seconds.
FIRST_PAINT_LIMIT_S: Final[float] = 1.0
RELAYOUT_LIMIT_S: Final[float] = 0.3
#: Seed shared by every simulated project.
SEED: Final[int] = 20261210

#: Fixed Old English-looking word list (exercises Junicode glyph paths).
OE_WORDS: Final[tuple[str, ...]] = (
    "þæt", "ðā", "hwæt", "cyning", "ǣrest", "ġeār", "hlāford", "wulfes",
    "mǣġ", "sċip", "ealdor", "fēond", "þēoden", "ġesiðas", "hāliġ", "ġod",
    "burg", "wyrd", "māþum", "ċeorl", "hēr", "synd", "wæs", "ond",
    "heofon", "ēadiġ", "stānes", "þurh", "tō", "of", "mid", "ġeond",
    "swā", "nū", "þā", "sēo", "his", "hira", "bēon", "fōr",
)  # fmt: skip
#: Fixed lorem-ipsum word list for Modern English.
ME_WORDS: Final[tuple[str, ...]] = (
    "lorem", "ipsum", "dolor", "sit", "amet", "consectetur", "adipiscing",
    "elit", "sed", "do", "eiusmod", "tempor", "incididunt", "ut", "labore",
    "et", "dolore", "magna", "aliqua", "enim", "ad", "minim", "veniam",
    "quis", "nostrud", "exercitation", "ullamco", "laboris", "nisi",
)  # fmt: skip
POS_CHOICES: Final[tuple[str, ...]] = ("N", "V", "A", "D", "B", "C", "E", "R")
CASE_CHOICES: Final[tuple[str, ...]] = ("n", "a", "g", "d", "i")
NUMBER_CHOICES: Final[tuple[str, ...]] = ("s", "p")
#: Gap run (three or more spaces) that marks a caesura.
GAP_RE: Final[re.Pattern[str]] = re.compile(r"( {3,})")
#: Splits a text piece into words and whitespace.
WORD_RE: Final[re.Pattern[str]] = re.compile(r"\S+|\s+")


@dataclass(frozen=True)
class Mark:
    """
    A pseudo-random token annotation.

    Args:
        pos: Part-of-speech code.
        case: Case code.
        number: Number code.
        note: Whether the token carries a note pill.

    """

    pos: str
    case: str
    number: str
    note: bool


@dataclass(frozen=True)
class Row:
    """
    One table row.

    Args:
        role: Heading role (``None`` for a body sentence).
        oe: Old English text (may hold newlines and caesura gaps).
        me: Modern English text.
        is_verse: Whether the row is verse.
        marks: One optional annotation per Old English word.

    """

    role: str | None
    oe: str
    me: str
    is_verse: bool
    marks: tuple[Mark | None, ...] = ()


@dataclass
class Result:
    """
    Timings for one input.

    Args:
        label: Input name.
        rows: Row count.
        chapters: Chapter count.
        build_s: Seconds spent building the documents.
        first_paint_s: Seconds to create, show and lay out every chapter.
        relayout_s: Worst relayout seconds over the visible chapters.
        relayout_all_s: Relayout seconds summed over every chapter.
        row_px: Mean laid-out pixels per row (built chapters only with ``--real``).
        built: Chapters built at first paint (``--real``; else every chapter).
        scroll_far_s: Seconds to ``scroll_to_sentence`` into the last chapter
            and build what that brings near (``--real``).

    """

    label: str
    rows: int
    chapters: int
    build_s: float
    first_paint_s: float
    relayout_s: float
    relayout_all_s: float
    row_px: float
    built: int = 0
    scroll_far_s: float = 0.0

    @property
    def passed(self) -> bool:
        """
        Apply the ADR 0030 D6 rule to this input.

        Returns:
            ``True`` when first paint and relayout are within the limits.

        """
        return (
            self.first_paint_s <= FIRST_PAINT_LIMIT_S
            and self.relayout_s <= RELAYOUT_LIMIT_S
        )


# ---------------------------------------------------------------- text data


def lorem_words(words: tuple[str, ...], length: int, offset: int) -> str:
    """
    Build deterministic lorem text of about ``length`` characters.

    Args:
        words: Word list to cycle through.
        length: Target length in characters.
        offset: Starting position in the word list.

    Returns:
        Space-joined words, never empty.

    """
    out: list[str] = []
    size = 0
    i = offset
    while size < max(length, 1):
        word = words[i % len(words)]
        out.append(word)
        size += len(word) + 1
        i += 1
    return " ".join(out)


def lorem_fill(oe: str, index: int) -> str:
    """
    Make Modern English lorem ipsum mirroring ``oe``, about 1.2 times as long.

    Newlines and gap runs are kept so verse lines and caesuras line up.

    Args:
        oe: The sentence's Old English text.
        index: Sentence index, which varies the starting word.

    Returns:
        Deterministic lorem text; the same input always gives the same output.

    """
    lines = []
    for n, line in enumerate(oe.split("\n")):
        parts = []
        for piece in GAP_RE.split(line):
            if GAP_RE.fullmatch(piece) or not piece.strip():
                parts.append(piece)
            else:
                length = round(len(piece.strip()) * 1.2)
                parts.append(lorem_words(ME_WORDS, length, index * 7 + n))
        lines.append("".join(parts))
    return "\n".join(lines)


def fill_empty_modern(sentences: list[dict]) -> list[dict]:
    """
    Fill each empty ``text_modern`` with lorem ipsum, in memory only.

    Args:
        sentences: Export ``sentences[]`` entries.

    Returns:
        New sentence dicts; a non-empty ``text_modern`` is left untouched and
        the input list is not modified.

    """
    out = []
    for i, sentence in enumerate(sentences):
        copy = dict(sentence)
        if not (copy.get("text_modern") or "").strip():
            copy["text_modern"] = lorem_fill(copy.get("text_oe") or "", i)
        out.append(copy)
    return out


def random_marks(rng: random.Random, oe: str) -> tuple[Mark | None, ...]:
    """
    Draw a pseudo-random annotation for every Old English word.

    Args:
        rng: Seeded random generator.
        oe: Old English text.

    Returns:
        One entry per word: a mark for about 90 percent, ``None`` otherwise;
        about 1 sentence word in 10 carries a note.

    """
    marks: list[Mark | None] = []
    for _ in oe.split():
        if rng.random() < 0.9:
            marks.append(
                Mark(
                    rng.choice(POS_CHOICES),
                    rng.choice(CASE_CHOICES),
                    rng.choice(NUMBER_CHOICES),
                    rng.random() < 0.1,
                )
            )
        else:
            marks.append(None)
    return tuple(marks)


def load_json_rows(path: Path) -> list[list[Row]]:
    """
    Load a project-export JSON as chapters of rows.

    Args:
        path: Export file; it is never modified.

    Returns:
        Chapters in order; empty Modern English is filled with lorem ipsum.

    """
    data = json.loads(path.read_text(encoding="utf-8"))
    sentences = fill_empty_modern(data["sentences"])
    chapters: dict[int, list[Row]] = {}
    for s in sentences:
        oe = s.get("text_oe") or ""
        verse = s.get("verse_line_start") is not None or "\n" in oe
        number = s["paragraph_ref"]["chapter_number"]
        chapters.setdefault(number, []).append(
            Row(s.get("heading_role"), oe, s["text_modern"], verse)
        )
    return [chapters[k] for k in sorted(chapters)]


def beowulf_rows(path: Path, seed: int = SEED) -> list[list[Row]]:
    """
    Build Beowulf as stanza rows with lorem Modern English and random marks.

    Args:
        path: ``texts/Beowulf.txt``.
        seed: Random seed for the annotations.

    Returns:
        Chapters of up to 50 stanzas each.

    """
    rng = random.Random(seed)
    groups = [g for g in path.read_text(encoding="utf-8").split("\n\n") if g.strip()]
    rows = []
    for i, group in enumerate(groups[1:]):
        oe = "\n".join(line.rstrip() for line in group.splitlines())
        rows.append(Row(None, oe, lorem_fill(oe, i), True, random_marks(rng, oe)))
    return [rows[i : i + 50] for i in range(0, len(rows), 50)]


def simulated_prose(chapters: int, sentences: int, seed: int = SEED) -> list[list[Row]]:
    """
    Generate a simulated prose project (Bede, Chronicle) in memory.

    Args:
        chapters: Number of chapters.
        sentences: Total sentence count.
        seed: Random seed.

    Returns:
        Chapters, each opening with a heading row; text is lorem ipsum.

    """
    rng = random.Random(seed)
    per = max(sentences // chapters, 1)
    out = []
    for c in range(chapters):
        rows = [Row("chapter", f"Capitulum {c + 1}", f"Chapter {c + 1}", False)]
        for _ in range(per):
            oe = lorem_words(OE_WORDS, rng.randint(60, 300), rng.randint(0, 99))
            me = lorem_words(ME_WORDS, round(len(oe) * 1.2), rng.randint(0, 99))
            rows.append(Row(None, oe, me, False, random_marks(rng, oe)))
        out.append(rows)
    return out


def synthetic_rows(total: int, chapters: int, seed: int = SEED) -> list[list[Row]]:
    """
    Generate the synthetic project: columns of about 350 characters.

    Args:
        total: Total row count.
        chapters: Number of chapters.
        seed: Random seed.

    Returns:
        Chapters; 20 percent of rows are stanzas with a 15-space caesura.

    """
    rng = random.Random(seed)
    per = max(total // chapters, 1)
    out = []
    for _ in range(chapters):
        rows = []
        for _ in range(per):
            verse = rng.random() < 0.2
            oe = lorem_words(OE_WORDS, 350, rng.randint(0, 99))
            me = lorem_words(ME_WORDS, 350, rng.randint(0, 99))
            if verse:
                oe = oe[:170] + " " * 15 + oe[170:]
                me = me[:170] + " " * 15 + me[170:]
            rows.append(Row(None, oe, me, verse))
        out.append(rows)
    return out


# ------------------------------------------------------------------ builder


def make_font(family: str, pixel_size: int) -> QFont:
    """
    Build a font sized in pixels.

    Args:
        family: Family name.
        pixel_size: Pixel size.

    Returns:
        The font.

    """
    font = QFont(family)
    font.setPixelSize(pixel_size)
    return font


def caesura_spacing(font: QFont, n_spaces: int) -> float:
    """
    Compute the per-character letter spacing that makes a gap 28.75 px wide.

    Args:
        font: Font the gap is set in.
        n_spaces: Number of spaces in the gap.

    Returns:
        Absolute letter spacing in pixels per character.

    """
    advance = QFontMetricsF(font).horizontalAdvance(" ")
    return (CAESURA_PX - n_spaces * advance) / n_spaces


class TableBuilder:
    """
    Throwaway chapter-table builder mirroring ADR 0030 D1-D3.

    Args:
        oe_font: Old English font.
        me_font: Modern English font.

    """

    def __init__(self, oe_font: QFont, me_font: QFont) -> None:
        #: Old English font.
        self.oe_font = oe_font
        #: Modern English font.
        self.me_font = me_font

    def build(self, rows: list[Row]) -> QTextDocument:
        """
        Build one chapter's document.

        Args:
            rows: The chapter's rows.

        Returns:
            A document holding one three-column table.

        """
        doc = QTextDocument()
        doc.setDefaultFont(self.me_font)
        cursor = QTextCursor(doc)
        fmt = QTextTableFormat()
        fmt.setBorder(0)
        fmt.setCellPadding(6)
        fmt.setCellSpacing(0)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        fmt.setColumnWidthConstraints(
            [
                QTextLength(QTextLength.Type.FixedLength, GUTTER_PX),
                QTextLength(QTextLength.Type.PercentageLength, 50),
                QTextLength(QTextLength.Type.PercentageLength, 50),
            ]
        )
        table = cursor.insertTable(len(rows), 3, fmt)
        for r, row in enumerate(rows):
            self._fill_row(table, r, row)
        return doc

    def _fill_row(self, table: QTextTable, r: int, row: Row) -> None:
        """
        Fill one table row.

        Args:
            table: The chapter table.
            r: Row index.
            row: Row data.

        """
        if row.role:
            table.mergeCells(r, 0, 1, 3)
            self._write(table.cellAt(r, 0), row.oe, self.oe_font, (), False)
            return
        self._write(table.cellAt(r, 0), str(r + 1), self.me_font, (), False)
        self._write(table.cellAt(r, 1), row.oe, self.oe_font, row.marks, row.is_verse)
        self._write(table.cellAt(r, 2), row.me, self.me_font, (), row.is_verse)

    def _write(
        self,
        cell: QTextTableCell,
        text: str,
        font: QFont,
        marks: tuple[Mark | None, ...],
        verse: bool,
    ) -> None:
        """
        Write text into a cell with the fixed line height and caesura spacing.

        Args:
            cell: Target cell.
            text: Cell text.
            font: Font for the text.
            marks: Per-word annotations (Old English column only).
            verse: Whether caesura gaps get absolute letter spacing.

        """
        block = QTextBlockFormat()
        block.setLineHeight(
            LINE_HEIGHT_PX, QTextBlockFormat.LineHeightTypes.FixedHeight.value
        )
        cur = cell.firstCursorPosition()
        base = QTextCharFormat()
        base.setFont(font)
        cur.setBlockFormat(block)
        word_index = 0
        for n, line in enumerate(text.split("\n")):
            if n:
                cur.insertBlock(block)
            for piece in GAP_RE.split(line):
                if verse and GAP_RE.fullmatch(piece):
                    gap = QTextCharFormat(base)
                    gap.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
                    gap.setFontLetterSpacing(caesura_spacing(font, len(piece)))
                    cur.insertText(piece, gap)
                else:
                    word_index = self._write_words(cur, piece, base, marks, word_index)

    @staticmethod
    def _write_words(
        cur: QTextCursor,
        piece: str,
        base: QTextCharFormat,
        marks: tuple[Mark | None, ...],
        word_index: int,
    ) -> int:
        """
        Insert words, giving each annotated word its own decorated run.

        Args:
            cur: Insertion cursor.
            piece: Text without a caesura gap.
            base: Base character format.
            marks: Per-word annotations.
            word_index: Index of the next word.

        Returns:
            The updated word index.

        """
        buffer = ""
        for tok in WORD_RE.findall(piece):
            if not tok.strip():
                buffer += tok
                continue
            mark = marks[word_index] if word_index < len(marks) else None
            word_index += 1
            if mark is None:
                buffer += tok
                continue
            if buffer:
                cur.insertText(buffer, base)
                buffer = ""
            deco = QTextCharFormat(base)
            deco.setFontUnderline(True)
            deco.setFontWeight(QFont.Weight.Bold if mark.note else QFont.Weight.Normal)
            cur.insertText(tok, deco)
        if buffer:
            cur.insertText(buffer, base)
        return word_index


# ---------------------------------------------------------------- measuring


def measure(
    label: str, chapters: list[list[Row]], oe_font: QFont, me_font: QFont
) -> Result:
    """
    Time build, first paint and relayout for one input.

    Args:
        label: Input name.
        chapters: Chapters of rows.
        oe_font: Old English font.
        me_font: Modern English font.

    Returns:
        The timings.

    """
    t0 = time.perf_counter()
    builder = TableBuilder(oe_font, me_font)
    docs = [builder.build(rows) for rows in chapters]
    build_s = time.perf_counter() - t0

    scroll = QScrollArea()
    scroll.resize(VIEW_W, VIEW_H)
    scroll.setWidgetResizable(True)
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    scroll.setWidget(body)
    width = VIEW_W - 20
    t0 = time.perf_counter()
    edits = []
    for doc in docs:
        edit = QTextEdit()
        edit.setDocument(doc)
        edit.setReadOnly(True)
        edit.setFrameShape(QTextEdit.Shape.NoFrame)
        edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(edit)
        edits.append(edit)
    scroll.show()
    QApplication.processEvents()
    heights = []
    for doc in docs:
        doc.setTextWidth(width)
        heights.append(doc.size().height())
    first_paint_s = time.perf_counter() - t0

    visible: list[int] = []
    y = 0.0
    for i, h in enumerate(heights):
        if y >= VIEW_H and visible:
            break
        visible.append(i)
        y += h
    per_chapter = []
    for doc in docs:
        t0 = time.perf_counter()
        doc.setTextWidth(width - NARROW_PX)
        doc.size()
        per_chapter.append(time.perf_counter() - t0)
    scroll.close()
    n_rows = sum(len(c) for c in chapters)
    return Result(
        label,
        n_rows,
        len(chapters),
        build_s,
        first_paint_s,
        max(per_chapter[i] for i in visible),
        sum(per_chapter),
        sum(heights) / n_rows,
    )


# ------------------------------------------------------------- real stack


@dataclass
class FakeToken:
    """
    A token stand-in with the attributes the row writers read.

    Args:
        id: Token id.
        surface: Token text.
        order_index: Position in the sentence.
        sentence_id: Owning sentence id.

    """

    id: int
    surface: str
    order_index: int
    sentence_id: int


@dataclass
class FakeNote:
    """
    A note stand-in.

    Args:
        start_token: First token id.
        end_token: Last token id.

    """

    start_token: int
    end_token: int


@dataclass
class FakeSentence:
    """
    A sentence stand-in with what the planner and writers read.

    Args:
        id: Sentence id.
        text_oe: Old English text.
        text_modern: Modern English text.
        heading_role: Heading role value, or ``None``.
        verse_line_start: First verse line, or ``None`` for prose.
        paragraph: Paragraph stand-in.
        tokens: One token per Old English word.

    """

    id: int
    text_oe: str
    text_modern: str
    heading_role: str | None
    verse_line_start: int | None
    paragraph: Any
    tokens: list[FakeToken] = field(default_factory=list)

    @property
    def is_verse(self) -> bool:
        """
        Whether the sentence is verse.

        Returns:
            ``True`` when it has a first verse line.

        """
        return self.verse_line_start is not None

    @property
    def sorted_tokens(self) -> tuple[list[FakeToken], dict[int, int]]:
        """
        Return the tokens and where each starts in the text.

        Returns:
            The tokens in text order and a token id to start offset map.

        """
        starts: dict[int, int] = {}
        pos = 0
        for token in self.tokens:
            found = self.text_oe.find(token.surface, pos)
            starts[token.id] = found
            pos = found + len(token.surface)
        return self.tokens, starts


class FakeNumbering:
    """
    A ``NoteNumbering`` stand-in.

    Args:
        numbered: ``(number, note)`` pairs.
        by_sentence: Sentence id to ``{end token id: [numbers]}``.

    """

    def __init__(
        self,
        numbered: list[tuple[int, FakeNote]],
        by_sentence: dict[int, dict[int, list[int]]],
    ) -> None:
        #: ``(number, note)`` pairs.
        self.numbered = numbered
        #: Sentence id to note numbers by end token.
        self._by_sentence = by_sentence

    def end_token_numbers(self, sentence_id: int) -> dict[int, list[int]]:
        """
        Group a sentence's note numbers by end token.

        Args:
            sentence_id: The sentence id.

        Returns:
            End token id to note numbers.

        """
        return self._by_sentence.get(sentence_id, {})


def fake_project(
    chapters: list[list[Row]],
) -> tuple[SimpleNamespace, FakeNumbering]:
    """
    Turn chapters of rows into a project stand-in with tokens and notes.

    Every Old English word becomes a token; each mark that carries a note
    puts a note on its word. Every row is its own paragraph, so the real
    planner emits one table row per input row.

    Args:
        chapters: Chapters of rows.

    Returns:
        A project with ``sentences`` and the matching note numbering.

    """
    sentences: list[FakeSentence] = []
    numbered: list[tuple[int, FakeNote]] = []
    by_sentence: dict[int, dict[int, list[int]]] = {}
    ids = iter(range(1, 10**9))
    verse_line = 1
    for number, rows in enumerate(chapters, 1):
        chapter = SimpleNamespace(id=number)
        section = SimpleNamespace(chapter=chapter)
        for order, row in enumerate(rows, 1):
            sid = next(ids)
            paragraph = SimpleNamespace(id=sid, order=order, section=section)
            line = verse_line if row.is_verse and not row.role else None
            sentence = FakeSentence(sid, row.oe, row.me, row.role, line, paragraph)
            if line is not None:
                verse_line += row.oe.count("\n") + 1
            for index, match in enumerate(re.finditer(r"\S+", row.oe)):
                token = FakeToken(next(ids), match.group(), index, sid)
                sentence.tokens.append(token)
                mark = row.marks[index] if index < len(row.marks) else None
                if mark is not None and mark.note:
                    note_number = len(numbered) + 1
                    numbered.append((note_number, FakeNote(token.id, token.id)))
                    by_sentence.setdefault(sid, {}).setdefault(token.id, []).append(
                        note_number
                    )
            sentences.append(sentence)
    return SimpleNamespace(sentences=sentences), FakeNumbering(numbered, by_sentence)


def measure_real(label: str, chapters: list[list[Row]]) -> Result:
    """
    Time the production stack: construction, first paint and a real resize.

    The first paint is the whole wait: planning, ``show()`` and building and
    laying out the chapters near the viewport (the stack builds lazily). After
    the relayout the last chapter's middle sentence is scrolled to, timing the
    scroll to a far chapter.
    The relayout narrows the stack by ``NARROW_PX`` and times
    ``ChapterStack.relayout_now`` over every chapter (the debounce delay itself
    is excluded); the visible chapters' editors are also resized one by one so
    the per-visible-chapter figure of the pass rule is real.

    Args:
        label: Input name.
        chapters: Chapters of rows.

    Returns:
        The timings; ``build_s`` is the stack constructor alone.

    """
    from oeapp.ui.full_translation.chapter_stack import ChapterStack  # noqa: PLC0415
    from oeapp.ui.full_translation.fonts import ColumnFonts  # noqa: PLC0415
    from oeapp.ui.full_translation.reading_selection import (  # noqa: PLC0415
        ReadingSelection,
    )

    project, numbering = fake_project(chapters)
    t0 = time.perf_counter()
    stack = ChapterStack(
        project,  # type: ignore[arg-type]
        numbering,  # type: ignore[arg-type]
        ColumnFonts.old_english(),
        ColumnFonts.modern_english(),
        ReadingSelection(),
    )
    build_s = time.perf_counter() - t0
    stack.resize(VIEW_W, VIEW_H)
    stack.show()
    QApplication.processEvents()
    stack.relayout_now()
    built_slots = [slot for slot in stack.chapters if slot.document is not None]
    heights = [slot.document.size().height() for slot in built_slots]  # type: ignore[union-attr]
    built_rows = sum(len(slot.rows.rows) for slot in built_slots)
    first_paint_s = time.perf_counter() - t0
    visible = [
        slot.widget
        for slot in stack.chapters
        if slot.widget is not None and slot.widget.y() < VIEW_H
    ]
    wide = stack.viewport().width()
    per_visible = []
    for widget in visible:
        t = time.perf_counter()
        widget.resize(wide - NARROW_PX, widget.height())
        widget.document().size()
        per_visible.append(time.perf_counter() - t)
        widget.resize(wide, widget.height())
    stack.resize(VIEW_W - NARROW_PX, VIEW_H)
    t0 = time.perf_counter()
    stack.relayout_now()
    QApplication.processEvents()
    relayout_all_s = time.perf_counter() - t0
    relayout_s = max(per_visible, default=0.0)
    n_rows = sum(len(slot.rows.rows) for slot in stack.chapters)
    far = stack.chapters[-1].rows.rows
    t0 = time.perf_counter()
    stack.scroll_to_sentence(far[len(far) // 2].sentences[0].id)
    QApplication.processEvents()
    scroll_far_s = time.perf_counter() - t0
    result = Result(
        label,
        n_rows,
        len(stack.chapters),
        build_s,
        first_paint_s,
        relayout_s,
        relayout_all_s,
        sum(heights) / max(built_rows, 1),
        len(built_slots),
        scroll_far_s,
    )
    stack.close()
    stack.deleteLater()
    return result


def format_result(result: Result) -> str:
    """
    Format a result as one table row.

    Args:
        result: The timings.

    Returns:
        A line of the form ``label | rows | ... | verdict``.

    """
    return (
        f"{result.label} | rows={result.rows} | chapters={result.chapters} | "
        f"build_s={result.build_s:.3f} | first_paint_s={result.first_paint_s:.3f} | "
        f"relayout_s={result.relayout_s:.3f} | "
        f"relayout_all_s={result.relayout_all_s:.3f} | "
        f"row_px={result.row_px:.1f} | built={result.built} | "
        f"scroll_far_s={result.scroll_far_s:.3f} | "
        f"{'PASS' if result.passed else 'FAIL'}"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """
    Parse the command line.

    Args:
        argv: Arguments; defaults to ``sys.argv``.

    Returns:
        The parsed namespace.

    """
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("--json", action="append", default=[], type=Path)
    p.add_argument("--beowulf", action="store_true")
    p.add_argument("--bede", action="store_true")
    p.add_argument("--chronicle", action="store_true")
    p.add_argument("--synthetic", type=int)
    p.add_argument("--chapters", type=int, default=50)
    p.add_argument(
        "--real",
        action="store_true",
        help="measure the production ChapterStack instead of the throwaway builder",
    )
    return p.parse_args(argv)


def collect_inputs(args: argparse.Namespace) -> list[tuple[str, list[list[Row]]]]:
    """
    Build every requested input, plus the single 1,000-row chapter.

    Args:
        args: Parsed arguments.

    Returns:
        ``(label, chapters)`` pairs.

    """
    inputs = [(p.name, load_json_rows(p)) for p in args.json]
    if args.beowulf:
        inputs.append(("Beowulf", beowulf_rows(ROOT / "texts" / "Beowulf.txt")))
    if args.bede:
        inputs.append(("Bede (simulated)", simulated_prose(400, 10000)))
    if args.chronicle:
        inputs.append(("Chronicle (simulated)", simulated_prose(1000, 5000)))
    if args.synthetic:
        label = f"synthetic {args.synthetic}/{args.chapters}ch"
        inputs.append((label, synthetic_rows(args.synthetic, args.chapters)))
    inputs.append(("single chapter 1000 rows", synthetic_rows(1000, 1)))
    return inputs


def main(argv: list[str] | None = None) -> int:
    """
    Run the gate.

    Args:
        argv: Arguments; defaults to ``sys.argv``.

    Side Effects:
        Creates a ``QApplication``, registers fonts and prints timings.

    Returns:
        Process exit code.

    """
    args = parse_args(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    from oeapp.ui.application import apply_ui_font, register_fonts  # noqa: PLC0415

    register_fonts()
    if args.real:
        from oeapp.ui.full_translation.fonts import ColumnFonts  # noqa: PLC0415

        apply_ui_font(app)  # type: ignore[arg-type]
        oe_font, me_font = ColumnFonts.old_english(), ColumnFonts.modern_english()
    else:
        oe_font = make_font(OE_FAMILY, OE_FONT_PX)
        me_font = make_font(ME_FAMILY, ME_FONT_PX)
    oe_got, me_got = QFontInfo(oe_font).family(), QFontInfo(me_font).family()
    print(f"fonts: OE={oe_got} ME={me_got}")
    if oe_got != OE_FAMILY or me_got != ME_FAMILY:
        print("fallback family: run invalid")
        return 1
    for label, chapters in collect_inputs(args):
        if args.real:
            result = measure_real(label, chapters)
        else:
            result = measure(label, chapters, oe_font, me_font)
        print(format_result(result), flush=True)
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
