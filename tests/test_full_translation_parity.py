"""Parity tests: real exports render the way their source says (ADR 0030)."""

# ruff: noqa: F811

from pathlib import Path

import pytest
from oeapp.models.full_translation_rows import RowKind
from oeapp.services.full_translation_rows import FullTranslationRowPlanner
from oeapp.services.import_export import ProjectImporter
from oeapp.services.note_numbering import NoteNumbering
from oeapp.ui.full_translation.chapter_stack import ChapterStack
from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder
from oeapp.ui.full_translation.constants import (
    PROSE_LINE_HEIGHT_PX,
    VERSE_LINE_HEIGHT_PX,
)
from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from PySide6.QtGui import QTextCursor, QTextDocument

from tests.test_chapter_table_builder import (  # noqa: F401
    _cell_block,
    _lines,
    _top,
    fonts,
)

ROOT = Path(__file__).resolve().parent.parent
MALDON = ROOT / "tests/fixtures/The_Battle_of_Maldon.json"
INSTITUTES = ROOT / "tests/fixtures/The_Institutes_of_Polity_2.json"
CAEDMON = ROOT / "texts/The_Story_of_Cædmon.json"

#: A caesura as the exports write it: a run of five spaces.
CAESURA = " " * 5


def _import(db_session, path):
    """Import an export file as a project and commit it."""
    project, _renamed = ProjectImporter().import_project_json(str(path))
    db_session.commit()
    return project


def _stack_over(qtbot, project, fonts, width=1000):
    """Show a stack over a project with every chapter built."""
    stack = ChapterStack(project, NoteNumbering(project), *fonts, ReadingSelection())
    qtbot.addWidget(stack)
    stack.resize(width, 700)
    stack.show()
    for index in range(len(stack.chapters)):
        stack.ensure_built(index)
    return stack


def _plain(document, start, end):
    """Return a document's text between two positions."""
    cursor = QTextCursor(document)
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    return cursor.selection().toPlainText().replace(chr(0xA0), " ")


def _oe_text(slot, sentence_id):
    """Join the searchable Old English text a chapter renders for a sentence."""
    assert slot.document is not None
    assert slot.position_map is not None
    parts = [
        _plain(slot.document, start, end)
        for start, end, column, found in slot.position_map.content_ranges()
        if found == sentence_id and column is Column.OLD_ENGLISH
    ]
    return "".join(parts)


def test_every_sentence_of_a_real_export_appears_once_per_column(
    qtbot,
    db_session,
    fonts,
):
    project = _import(db_session, MALDON)
    stack = _stack_over(qtbot, project, fonts)
    verse_lines = [
        s for s in project.sentences if s.verse_line_start and not s.heading_role
    ]
    assert verse_lines, "Maldon must exercise stanza rows"
    for sentence in project.sentences:
        slot = stack.chapters[stack._sentence_chapter[sentence.id]]  # noqa: SLF001
        assert slot.position_map is not None
        columns = set(slot.position_map.sentence_spans(sentence.id))
        if sentence.heading_role:
            assert Column.OLD_ENGLISH in columns, sentence.id
        else:
            assert {Column.OLD_ENGLISH, Column.MODERN_ENGLISH} <= columns, sentence.id
    caesuras = [s for s in project.sentences if CAESURA in s.text_oe]
    assert caesuras
    for sentence in project.sentences:
        for line in sentence.text_oe.split("\n"):
            if CAESURA not in line:
                continue
            slot = stack.chapters[stack._sentence_chapter[sentence.id]]  # noqa: SLF001
            assert line in _oe_text(slot, sentence.id), line
    runs = sum(line.count(CAESURA) for s in caesuras for line in s.text_oe.split("\n"))
    assert runs >= 323  # 323 lines of Maldon carry the five-space caesura


@pytest.mark.parametrize("path", [MALDON, INSTITUTES, CAEDMON], ids=lambda p: p.stem)
def test_oe_text_in_the_map_equals_the_source_text_apart_from_note_gaps(
    qtbot,
    db_session,
    fonts,
    path,
):
    project = _import(db_session, path)
    stack = _stack_over(qtbot, project, fonts)
    checked = 0
    for sentence in project.sentences:
        slot = stack.chapters[stack._sentence_chapter[sentence.id]]  # noqa: SLF001
        rendered = _oe_text(slot, sentence.id)
        # Verse lines are blocks (a newline in the document); prose is one run.
        assert rendered.replace("\n", "") == sentence.text_oe.replace("\n", ""), (
            sentence.id
        )
        checked += 1
    assert checked == len(project.sentences) > 0


@pytest.mark.parametrize("path", [MALDON, INSTITUTES], ids=lambda p: p.stem)
def test_rendered_line_pitch_matches_across_columns_for_a_real_export(
    qtbot,
    db_session,
    fonts,
    path,
):
    project = _import(db_session, path)
    builder = ChapterTableBuilder(*fonts, NoteNumbering(project))
    pitch = {
        RowKind.STANZA: VERSE_LINE_HEIGHT_PX,
        RowKind.PARAGRAPH: PROSE_LINE_HEIGHT_PX,
    }
    seen = set()
    for chapter in FullTranslationRowPlanner(project).plan():
        doc = QTextDocument()
        builder.build(doc, chapter, ViewMode.SIDE_BY_SIDE)
        doc.setTextWidth(1000)
        doc.size()
        cursor = doc.rootFrame().firstCursorPosition()
        cursor.setPosition(1)
        table = cursor.currentTable()
        assert table is not None
        for index, row in enumerate(chapter.rows):
            if row.kind is RowKind.HEADING:
                continue
            seen.add(row.kind)
            tops = {_top(doc, _cell_block(table, index, col)) for col in (0, 1, 2)}
            assert len(tops) == 1, (index, tops)
            for col in (1, 2):
                block = _cell_block(table, index, col)
                end = table.cellAt(index, col).lastCursorPosition().block()
                while True:
                    lines = _lines(block)
                    pitches = {
                        b.y() - a.y() for a, b in zip(lines, lines[1:], strict=False)
                    }
                    assert pitches <= {float(pitch[row.kind])}, (index, col, pitches)
                    if block == end:
                        break
                    block = block.next()
    assert seen


def test_positions_are_the_same_at_every_width(qtbot, db_session, fonts):
    project = _import(db_session, MALDON)
    stack = _stack_over(qtbot, project, fonts)
    before = {}
    for index, slot in enumerate(stack.chapters):
        assert slot.position_map is not None
        before[index] = slot.position_map.content_ranges()
    stack.resize(640, 700)
    stack.relayout_now()
    for index, slot in enumerate(stack.chapters):
        assert slot.document is not None
        rebuilt = PositionMap.from_document(slot.document)
        assert rebuilt.content_ranges() == before[index]
        assert slot.position_map is not None
        assert slot.position_map.content_ranges() == before[index]


def test_switching_view_mode_on_a_real_chapter_is_fast(qtbot, db_session, fonts):
    """Maldon's 66-row chapter took minutes when rebuilt inside its editor."""
    import time  # noqa: PLC0415

    project = _import(db_session, MALDON)
    stack = _stack_over(qtbot, project, fonts)
    started = time.perf_counter()
    for mode in (ViewMode.OLD_ENGLISH, ViewMode.MODERN_ENGLISH, ViewMode.SIDE_BY_SIDE):
        stack.set_mode(mode)
    assert time.perf_counter() - started < 15
