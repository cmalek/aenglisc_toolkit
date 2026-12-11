"""Tests for ChapterStack: chapter tables in one scroll area (ADR 0030 D1)."""

from itertools import count
from types import SimpleNamespace

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.full_translation_rows import RowKind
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
from oeapp.ui.full_translation.constants import (
    RELAYOUT_DELAY_MS,
    ROW_ESTIMATE_PX,
    SCROLL_BUILD_DELAY_MS,
)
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


def _build_all(ctx):
    """Build every chapter, as an eager stack would have."""
    for index in range(len(ctx.stack.chapters)):
        ctx.stack.ensure_built(index)
    return ctx


@pytest.fixture
def stack(qtbot, db_session, fonts):  # noqa: F811
    return _build_all(_stack(qtbot, db_session, fonts))


@pytest.fixture
def lazy(qtbot, db_session, fonts):  # noqa: F811
    """Five chapters of ten prose rows; only the first is near the viewport."""
    return _stack(qtbot, db_session, fonts, chapters=5)


def _view_y(ctx, sentence):
    """Viewport y of a sentence's first line."""
    edit = ctx.stack.edit_for_sentence(sentence.id)
    start = min(s for s, _e in edit.position_map.sentence_spans(sentence.id).values())
    cursor = QTextCursor(edit.document())
    cursor.setPosition(start)
    return (
        edit.viewport()
        .mapTo(ctx.stack.viewport(), QPoint(0, edit.cursorRect(cursor).top()))
        .y()
    )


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
    # A fresh document: rebuilding the one an editor shows relays it out per insert.
    assert stack.stack.chapters[0].document is not document
    assert stack.stack.chapters[0].widget.document() is stack.stack.chapters[0].document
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
    ones = stack.stack.search_ranges("1")
    expected = sum(
        sentence.text_oe.count("1") + sentence.text_modern.count("1")
        for sentence in stack.sentences
    )
    assert expected > 0
    assert len(ones) == expected
    assert [(h.chapter_index, h.start) for h in ones] == sorted(
        (h.chapter_index, h.start) for h in ones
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


# ----------------------------------------------------------------------
# T10 review: showEvent, trailing stretch, relayout while scrolled
# ----------------------------------------------------------------------


def test_show_event_lays_the_chapters_out_at_the_shown_width(
    qtbot,
    db_session,
    fonts,  # noqa: F811
):
    project, _sentences = _project(db_session, chapters=1, per_chapter=3)
    stack = ChapterStack(project, NoteNumbering(project), *fonts, ReadingSelection())
    qtbot.addWidget(stack)
    stack.resize(700, 400)
    stack.show()
    qtbot.wait(20)
    assert stack.chapters[0].widget.width() == stack.viewport().width()
    stack.hide()
    stack.resize(640, 400)
    stack.show()
    qtbot.wait(20)
    assert not stack.relayout_pending
    assert stack.chapters[0].widget.width() == stack.viewport().width()


def test_spare_height_goes_below_the_chapters(qtbot, db_session, fonts):  # noqa: F811
    ctx = _build_all(_stack(qtbot, db_session, fonts, chapters=1, per_chapter=1))
    stack = ctx.stack
    stack.resize(800, 900)
    stack.relayout_now()
    qtbot.wait(20)
    edit = stack.chapters[0].widget
    assert edit.y() == 0
    assert edit.height() < stack.viewport().height()
    last = stack.widget().layout().itemAt(stack.widget().layout().count() - 1)
    assert last.spacerItem() is not None


def test_relayout_while_scrolled_keeps_the_top_sentence(qtbot, stack):
    target = stack.sentences[15]
    stack.stack.scroll_to_sentence(target.id)
    qtbot.wait(20)
    assert stack.stack.top_sentence_id() == target.id
    stack.stack.resize(620, 400)
    stack.stack.relayout_now()
    qtbot.wait(20)
    assert stack.stack.top_sentence_id() == target.id


# ----------------------------------------------------------------------
# T11: lazy documents and widgets
# ----------------------------------------------------------------------


def test_only_near_viewport_chapters_get_widgets(qtbot, lazy):
    chapters = lazy.stack.chapters
    assert chapters[0].widget is not None
    assert chapters[0].document is not None
    for slot in chapters[2:]:
        assert slot.widget is None
        assert slot.document is None
        assert slot.position_map is None
        assert slot.placeholder is not None


def test_placeholder_height_comes_from_the_row_estimate(qtbot, lazy):
    slot = lazy.stack.chapters[4]
    assert slot.placeholder.height() == 10 * ROW_ESTIMATE_PX[RowKind.PARAGRAPH]


def test_building_a_chapter_above_the_viewport_does_not_move_the_visible_text(
    qtbot, lazy
):
    target = lazy.sentences[42]  # chapter index 4
    lazy.stack.scroll_to_sentence(target.id)
    qtbot.wait(SCROLL_BUILD_DELAY_MS * 3)
    assert lazy.stack.chapters[1].widget is None
    before = _view_y(lazy, target)
    lazy.stack.ensure_built(1)
    qtbot.wait(SCROLL_BUILD_DELAY_MS * 3)
    assert lazy.stack.chapters[1].widget is not None
    assert _view_y(lazy, target) == before == 8
    assert lazy.stack.top_sentence_id() == target.id


def test_scrolling_builds_chapters_as_they_come_near(qtbot, lazy):
    bar = lazy.stack.verticalScrollBar()
    bar.setValue(bar.maximum())
    qtbot.waitUntil(lambda: lazy.stack.chapters[4].widget is not None, timeout=3000)
    assert lazy.stack.chapters[1].widget is None


def test_search_hit_in_an_unbuilt_chapter_is_found_and_scrolled_to(qtbot, lazy):
    target = lazy.sentences[42]  # chapter 4
    assert lazy.stack.chapters[4].widget is None
    hits = lazy.stack.search_ranges("c5s2")
    assert {h.sentence_id for h in hits} == {target.id}
    assert lazy.stack.chapters[4].widget is None
    lazy.stack.scroll_to_sentence(hits[0].sentence_id)
    qtbot.wait(SCROLL_BUILD_DELAY_MS * 3)
    assert lazy.stack.chapters[4].widget is not None
    assert lazy.stack.top_sentence_id() == target.id
    assert _view_y(lazy, target) == 8


def test_lazy_search_equals_eager_search(qtbot, lazy):
    patterns = ["c", "c3s4", "gardena", "of the kings", "LISTEN", "1", "zzz", " "]
    lazy_hits = {p: lazy.stack.search_ranges(p) for p in patterns}
    assert lazy.stack.chapters[4].widget is None  # searching built no widget
    assert lazy.stack.chapters[4].document is None
    _build_all(lazy)
    for pattern in patterns:
        assert lazy.stack.search_ranges(pattern) == lazy_hits[pattern], pattern
    assert lazy_hits["zzz"] == []


def test_search_without_a_hit_builds_nothing(qtbot, lazy, monkeypatch):
    calls = []
    real = ChapterTableBuilder.build

    def spy(self, document, rows, mode):
        calls.append(rows.chapter_id)
        return real(self, document, rows, mode)

    monkeypatch.setattr(ChapterTableBuilder, "build", spy)
    assert lazy.stack.search_ranges("nowhere in these chapters") == []
    assert calls == []
    assert len(lazy.stack.search_ranges("c5s2")) == 2
    assert len(calls) == 1


def test_selection_survives_a_widget_being_built_later(qtbot, lazy):
    sentence = lazy.sentences[42]
    token = sentence.sorted_tokens[0][0]
    lazy.selection.select_token(token)
    assert lazy.stack.chapters[4].widget is None
    edit = lazy.stack.edit_for_sentence(sentence.id)
    assert edit is not None
    assert edit.selection is lazy.selection
    assert edit.extraSelections()


def test_edit_for_sentence_builds_on_demand(qtbot, lazy):
    assert lazy.stack.chapters[3].widget is None
    edit = lazy.stack.edit_for_sentence(lazy.sentences[32].id)
    assert edit is lazy.stack.chapters[3].widget
    assert lazy.stack.edit_for_sentence(-1) is None


def test_relayout_skips_unbuilt_slots(qtbot, lazy):
    lazy.stack.resize(640, 400)
    lazy.stack.relayout_now()
    qtbot.wait(20)
    assert all(slot.widget is None for slot in lazy.stack.chapters[2:])
    assert all(slot.document is None for slot in lazy.stack.chapters[2:])
    placeholder = lazy.stack.chapters[4].placeholder
    assert placeholder.width() == lazy.stack.viewport().width()


def test_mode_switch_rebuilds_only_built_slots(qtbot, lazy):
    lazy.stack.set_mode(ViewMode.MODERN_ENGLISH)
    assert lazy.stack.chapters[4].document is None
    edit = lazy.stack.edit_for_sentence(lazy.sentences[42].id)
    columns = {c for _s, _e, c, _i in edit.position_map.content_ranges()}
    assert columns == {Column.MODERN_ENGLISH}


def test_top_sentence_over_a_placeholder_comes_from_the_row_plan(qtbot, lazy):
    slot = lazy.stack.chapters[4]
    bar = lazy.stack.verticalScrollBar()
    bar.setValue(slot.placeholder.y() + 1)
    found = lazy.stack.top_sentence_id()
    assert found in {s.id for s in lazy.sentences[40:50]}


def _mixed_project(session):
    """Chapter 1 prose; chapter 2 heading, stanza, blank-modern, noted prose."""
    project = Project(name=f"Mixed {next(_COUNTER)}")
    project.save()
    sentences = []
    order = 0

    def add(chapter, text_oe, modern, **kwargs):
        nonlocal order
        order += 1
        paragraph = Paragraph(section_id=chapter[1].id, order=order)
        session.add(paragraph)
        session.flush()
        sentence = Sentence.create(
            project_id=project.id,
            display_order=order,
            text_oe=text_oe,
            paragraph_id=paragraph.id,
            session=session,
        )
        sentence.text_modern = modern
        for key, value in kwargs.items():
            setattr(sentence, key, value)
        sentences.append(sentence)
        return sentence

    chapters = []
    for number in (1, 2, 3):
        chapter = Chapter.create(project_id=project.id, number=number, session=session)
        section = Section.create(chapter_id=chapter.id, number=1, session=session)
        chapters.append((chapter, section))
    for index in range(8):
        add(chapters[0], f"{OE_TEXT} a{index}", f"{ME_TEXT} a{index}")
    add(chapters[1], "Heading one", "", heading_role="chapter")
    add(chapters[1], "Heading two", "Titled two", heading_role="section")
    add(
        chapters[1],
        "Hwæt we   gardena in",
        "Listen   we heard",
        verse_line_start=7,
        verse_line_end=7,
    )
    add(chapters[1], "Blank modern body", "")
    noted = add(chapters[1], "Noted sentence here", "A noted sentence")
    for index in range(8):
        add(chapters[2], f"{OE_TEXT} z{index}", f"{ME_TEXT} z{index}")
    session.commit()
    token = noted.sorted_tokens[0][1]
    Note.create(
        sentence_id=noted.id,
        start_token_id=token.id,
        end_token_id=token.id,
        note_text_md="n",
        session=session,
    )
    session.commit()
    return project, sentences


def test_lazy_search_equals_eager_for_headings_verse_blanks_and_notes(
    qtbot,
    db_session,
    fonts,  # noqa: F811
):
    project, _sentences = _mixed_project(db_session)
    stack = ChapterStack(project, NoteNumbering(project), *fonts, ReadingSelection())
    qtbot.addWidget(stack)
    stack.resize(800, 400)
    stack.show()
    qtbot.wait(50)
    assert stack.chapters[1].document is None
    patterns = ["[...]", "...", "[", "1", "7", "we gardena", "we   gardena", "Heading"]
    patterns += ["Titled", "noted", "Listen we", "heard"]
    lazy_hits = {p: stack.search_ranges(p) for p in patterns}
    assert stack.chapters[1].document is None
    assert lazy_hits["[...]"]
    for index in range(len(stack.chapters)):
        stack.ensure_built(index)
    for pattern in patterns:
        assert stack.search_ranges(pattern) == lazy_hits[pattern], pattern


# ----------------------------------------------------------------------
# T17: eviction of built chapters
# ----------------------------------------------------------------------


def _built(stack):
    return [i for i, slot in enumerate(stack.chapters) if slot.widget is not None]


def test_built_chapters_are_bounded_and_the_visible_text_does_not_move(
    qtbot, db_session, fonts, monkeypatch
):
    monkeypatch.setattr("oeapp.ui.full_translation.chapter_stack.MAX_BUILT_CHAPTERS", 3)
    ctx = _build_all(_stack(qtbot, db_session, fonts, chapters=8))
    stack = ctx.stack
    assert len(_built(stack)) == 8
    target = ctx.sentences[42]  # chapter index 4
    stack.scroll_to_sentence(target.id)
    qtbot.wait(SCROLL_BUILD_DELAY_MS * 3)
    built = _built(stack)
    assert len(built) <= 3 + 3  # the bound, plus chapters inside the build window
    assert 4 in built
    assert len(built) < 8
    assert stack.top_sentence_id() == target.id
    assert _view_y(ctx, target) == 8
    far = next(i for i in range(8) if i not in built)
    placeholder = stack.chapters[far].placeholder
    assert placeholder is not None
    assert stack.chapters[far].document is None
    assert stack.chapters[far].position_map is None


def test_an_evicted_chapter_keeps_its_height_and_rebuilds_on_demand(
    qtbot, db_session, fonts, monkeypatch
):
    monkeypatch.setattr("oeapp.ui.full_translation.chapter_stack.MAX_BUILT_CHAPTERS", 2)
    ctx = _build_all(_stack(qtbot, db_session, fonts, chapters=8))
    stack = ctx.stack
    heights = [slot.widget.height() for slot in stack.chapters]
    total = sum(heights)
    stack._build_near_viewport()  # noqa: SLF001
    qtbot.wait(20)
    assert len(_built(stack)) < 8
    evicted = [i for i, slot in enumerate(stack.chapters) if slot.widget is None]
    assert evicted
    for index in evicted:
        assert stack.chapters[index].placeholder.height() == heights[index]
    assert stack._body.height() >= total  # noqa: SLF001
    sentence = ctx.sentences[10 * evicted[-1]]
    edit = stack.edit_for_sentence(sentence.id)
    assert edit is not None
    assert edit.height() == heights[evicted[-1]]


def test_the_chapter_of_the_current_search_hit_is_never_evicted(
    qtbot, db_session, fonts, monkeypatch
):
    monkeypatch.setattr("oeapp.ui.full_translation.chapter_stack.MAX_BUILT_CHAPTERS", 1)
    ctx = _build_all(_stack(qtbot, db_session, fonts, chapters=8))
    stack = ctx.stack
    hits = stack.search_ranges("c8s2")
    stack.set_current_hit(hits[0].chapter_index, (hits[0].start, hits[0].end))
    stack._build_near_viewport()  # noqa: SLF001
    assert stack.chapters[7].widget is not None


def test_estimates_follow_the_view_mode(qtbot, lazy):
    stack = lazy.stack
    side = stack.chapters[4].placeholder.height()
    stack.set_mode(ViewMode.OLD_ENGLISH)
    one = stack.chapters[4].placeholder.height()
    assert one < side
    assert one == sum(stack.chapters[4].row_estimates)


def _marks(edit):
    """The edit's painted highlights as comparable tuples."""
    return sorted(
        (
            sel.cursor.selectionStart(),
            sel.cursor.selectionEnd(),
            sel.format.background().color().rgba(),
        )
        for sel in edit.extraSelections()
    )


def test_a_rebuilt_chapter_regains_selection_note_span_and_search_marks(
    qtbot, db_session, fonts
):
    ctx = _build_all(_stack(qtbot, db_session, fonts, chapters=3))
    stack = ctx.stack
    token = ctx.sentences[0].sorted_tokens[0][1]
    ctx.selection.select_token(token)
    ctx.selection.select_note(1)
    # The current hit sits in another chapter: that one is never evicted.
    hit_edit = stack.chapters[2].widget
    other = stack.search_ranges("c3s")[0]
    stack.set_search_pattern("c1s")
    stack.set_current_hit(2, (other.start, other.end))
    before = stack.chapters[0].widget
    marks = _marks(before)
    assert before.note_spans
    assert len(marks) >= 4  # tint, search marks, current hit, ring/note span
    assert ctx.selection.token_id == token.id
    assert ctx.selection.note_number == 1

    stack._evict(0)  # noqa: SLF001
    assert stack.chapters[0].widget is None
    rebuilt = stack.ensure_built(0).widget

    assert rebuilt is not None
    assert rebuilt is not before
    assert rebuilt.selection is ctx.selection
    assert rebuilt.note_spans == before.note_spans
    assert hit_edit._current_hit == (other.start, other.end)  # noqa: SLF001
    assert rebuilt.find_pattern_ranges("c1s")  # the rebuilt chapter marks hits
    assert rebuilt.highlight_layers._search_pattern == "c1s"  # noqa: SLF001
    assert _marks(rebuilt) == marks
    assert rebuilt.decorations.pieces()  # the token ring is drawn again
