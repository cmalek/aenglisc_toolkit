"""Tests for ChapterStack: chapter tables in one scroll area (ADR 0030 D1)."""

from itertools import count
from types import SimpleNamespace

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.services.note_numbering import NoteNumbering
from oeapp.ui.full_translation.chapter_stack import (
    ChapterSlot,
    ChapterStack,
    StackHit,
)
from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder
from oeapp.ui.full_translation.constants import RELAYOUT_DELAY_MS
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextCursor, QWheelEvent
from PySide6.QtWidgets import QApplication

from tests.test_chapter_table_builder import fonts  # noqa: F401

_COUNTER = count(1)
OE_TEXT = "Hwæt we gardena in geardagum þeodcyninga þrym gefrunon hu ða æþelingas"
ME_TEXT = "Listen we have heard of the glory of the kings of the people of old days"


def _project(session, chapters=3, per_chapter=10, orphan=False):
    project = Project(name=f"Stack {next(_COUNTER)}")
    project.save()
    sentences = []
    order = 0
    if orphan:
        order += 1
        sentences.append(
            Sentence.create(
                project_id=project.id,
                display_order=order,
                text_oe="Orphan sentence",
                session=session,
            )
        )
        sentences[-1].text_modern = "An orphan"
    for number in range(1, chapters + 1):
        chapter = Chapter.create(project_id=project.id, number=number, session=session)
        section = Section.create(chapter_id=chapter.id, number=1, session=session)
        for index in range(per_chapter):
            paragraph = Paragraph(section_id=section.id, order=index + 1)
            session.add(paragraph)
            session.flush()
            order += 1
            sentence = Sentence.create(
                project_id=project.id,
                display_order=order,
                text_oe=f"{OE_TEXT} c{number}s{index}",
                paragraph_id=paragraph.id,
                session=session,
            )
            sentence.text_modern = f"{ME_TEXT} c{number}s{index}"
            sentences.append(sentence)
    session.commit()
    return project, sentences


def _stack(qtbot, session, fonts, register=True, **kwargs):  # noqa: F811
    project, sentences = _project(session, **kwargs)
    note_sentence = sentences[1 if kwargs.get("orphan") else 0]
    token = note_sentence.sorted_tokens[0][1]
    Note.create(
        sentence_id=note_sentence.id,
        start_token_id=token.id,
        end_token_id=token.id,
        note_text_md="n",
        session=session,
    )
    session.commit()
    selection = ReadingSelection()
    stack = ChapterStack(project, NoteNumbering(project), *fonts, selection)
    if register:
        qtbot.addWidget(stack)
    stack.resize(800, 400)
    stack.show()
    qtbot.wait(50)
    return SimpleNamespace(stack=stack, selection=selection, sentences=sentences)


@pytest.fixture
def stack(qtbot, db_session, fonts):  # noqa: F811
    return _stack(qtbot, db_session, fonts)


def test_chapter_widgets_stack_vertically_in_one_scroll_area(qtbot, stack):
    chapters = stack.stack.chapters
    assert len(chapters) == 3
    assert all(isinstance(slot, ChapterSlot) for slot in chapters)
    tops = [slot.widget.y() for slot in chapters]
    assert tops == sorted(set(tops))
    for slot in chapters:
        edit = slot.widget
        assert edit.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert edit.height() >= slot.document.size().height()
    assert stack.stack.verticalScrollBar().maximum() > 0


def test_mode_switch_keeps_selection_and_top_sentence(qtbot, stack):
    target = stack.sentences[15]
    stack.stack.scroll_to_sentence(target.id)
    qtbot.wait(20)
    token = target.sorted_tokens[0][0]
    stack.selection.select_token(token)
    assert stack.stack.top_sentence_id() == target.id
    stack.stack.set_mode(ViewMode.OLD_ENGLISH)
    qtbot.wait(20)
    assert stack.selection.token_id == token.id
    assert stack.stack.top_sentence_id() == target.id
    stack.stack.set_mode(ViewMode.SIDE_BY_SIDE)
    qtbot.wait(20)
    assert stack.stack.top_sentence_id() == target.id


def test_mode_switch_rebuilds_documents_and_maps(qtbot, stack):
    slot = stack.stack.chapters[0]
    document = slot.document
    before = slot.position_map
    stack.stack.set_mode(ViewMode.MODERN_ENGLISH)
    assert stack.stack.chapters[0].document is document
    assert stack.stack.chapters[0].position_map is not before
    columns = {
        c for _s, _e, c, _i in stack.stack.chapters[0].position_map.content_ranges()
    }
    assert columns == {Column.MODERN_ENGLISH}
    assert (
        stack.stack.chapters[0].widget.position_map
        is stack.stack.chapters[0].position_map
    )


def test_resize_burst_relayouts_once_after_the_delay(qtbot, stack, monkeypatch):
    calls = []
    real = ChapterTableBuilder.fit_columns

    def spy(document, width):
        calls.append(width)
        real(document, width)

    monkeypatch.setattr(ChapterTableBuilder, "fit_columns", staticmethod(spy))
    widths = [slot.widget.width() for slot in stack.stack.chapters]
    for width in (780, 760, 740, 720, 700):
        stack.stack.resize(width, 400)
    qtbot.wait(RELAYOUT_DELAY_MS // 3)
    assert calls == []
    assert [slot.widget.width() for slot in stack.stack.chapters] == widths
    qtbot.waitUntil(lambda: len(calls) >= 3, timeout=3000)
    qtbot.wait(RELAYOUT_DELAY_MS * 2)
    assert len(calls) == len(stack.stack.chapters)
    viewport = stack.stack.viewport().width()
    assert {slot.widget.width() for slot in stack.stack.chapters} == {viewport}


def test_selecting_in_chapter_two_clears_chapter_one(qtbot, stack):
    one, two = stack.stack.chapters[0], stack.stack.chapters[1]
    first = stack.sentences[0].sorted_tokens[0][0]
    stack.selection.select_token(first)
    assert one.widget.extraSelections()
    second = stack.sentences[10].sorted_tokens[0][0]
    stack.selection.select_token(second)
    assert one.widget.extraSelections() == []
    assert two.widget.extraSelections()
    assert all(
        slot.widget.selection is stack.selection for slot in stack.stack.chapters
    )


def test_scroll_to_sentence_puts_it_8px_below_the_viewport_top(qtbot, stack):
    target = stack.sentences[12]
    stack.stack.scroll_to_sentence(target.id)
    qtbot.wait(20)
    edit = stack.stack.edit_for_sentence(target.id)
    start = min(s for s, _e in edit.position_map.sentence_spans(target.id).values())
    cursor = QTextCursor(edit.document())
    cursor.setPosition(start)
    top = edit.viewport().mapTo(
        stack.stack.viewport(), QPoint(0, edit.cursorRect(cursor).top())
    )
    assert top.y() == 8


def test_search_ranges_come_back_in_document_order_across_chapters(qtbot, stack):
    hits = stack.stack.search_ranges("c")
    assert all(isinstance(hit, StackHit) for hit in hits)
    keys = [(hit.chapter_index, hit.start) for hit in hits]
    assert keys == sorted(keys)
    assert {hit.chapter_index for hit in hits} == {0, 1, 2}
    tagged = stack.stack.search_ranges("c1s3")
    assert [(h.chapter_index, h.sentence_id, h.column) for h in tagged] == [
        (0, stack.sentences[3].id, Column.OLD_ENGLISH),
        (0, stack.sentences[3].id, Column.MODERN_ENGLISH),
    ]
    only_oe = stack.stack.search_ranges("gardena")
    assert len(only_oe) == 30
    assert {hit.column for hit in only_oe} == {Column.OLD_ENGLISH}
    assert stack.stack.search_ranges("1") == [] or all(
        hit.column in (Column.OLD_ENGLISH, Column.MODERN_ENGLISH)
        for hit in stack.stack.search_ranges("1")
    )


def test_deleting_the_stack_with_a_pending_timer_does_not_fire(
    qtbot,
    db_session,
    fonts,
    monkeypatch,  # noqa: F811
):
    stack = _stack(qtbot, db_session, fonts, register=False)
    calls = []
    monkeypatch.setattr(
        ChapterTableBuilder, "fit_columns", staticmethod(lambda d, w: calls.append(w))
    )
    stack.stack.resize(700, 400)
    assert stack.stack.relayout_pending
    stack.stack.close()
    stack.stack.deleteLater()
    del stack
    QApplication.sendPostedEvents(None, 0)
    qtbot.wait(RELAYOUT_DELAY_MS * 2)
    assert calls == []


def test_wheel_over_a_chapter_scrolls_the_stack(qtbot, stack):
    edit = stack.stack.chapters[0].widget
    bar = stack.stack.verticalScrollBar()
    before = bar.value()
    event = QWheelEvent(
        QPointF(20, 20),
        QPointF(20, 20),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(edit.viewport(), event)
    assert bar.value() > before


def test_orphan_sentences_render_in_the_flow(qtbot, db_session, fonts):  # noqa: F811
    ctx = _stack(qtbot, db_session, fonts, chapters=2, orphan=True)
    orphan = ctx.sentences[0]
    edit = ctx.stack.edit_for_sentence(orphan.id)
    assert edit is not None
    assert "Orphan sentence" in edit.document().toPlainText()
    assert len(ctx.stack.chapters) == 3


def test_tokens_and_note_spans_reach_each_chapter(qtbot, stack):
    first = stack.stack.chapters[0].widget
    token = stack.sentences[0].sorted_tokens[0][1]
    assert first.tokens_by_id[token.id] is token
    assert first.note_spans == {1: (token.id, token.id)}
    assert stack.stack.chapters[1].widget.note_spans == {1: (token.id, token.id)}


def test_signals_from_chapters_are_re_emitted(qtbot, stack):
    seen = []
    stack.stack.sentence_clicked.connect(seen.append)
    edit = stack.stack.chapters[1].widget
    edit.sentence_clicked.emit(42)
    assert seen == [42]
