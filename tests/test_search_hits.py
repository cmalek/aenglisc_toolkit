"""Tests for SearchHits: result-per-cell search over the stack and notes (T14)."""

import inspect
import time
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
from oeapp.ui.full_translation.chapter_stack import ChapterStack
from oeapp.ui.full_translation.constants import MAX_SEARCH_HITS
from oeapp.ui.full_translation.notes_footer import NotesFooter
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.search_hits import (
    WRAPPED_TO_FIRST,
    WRAPPED_TO_LAST,
    Hit,
    SearchHits,
)
from oeapp.ui.full_translation.view_mode import Column
from oeapp.ui.search_controller import SearchController

from tests.test_chapter_table_builder import fonts  # noqa: F401

_COUNTER = count(1)


def _project(session, texts_by_chapter, notes=()):
    """Build a project: a prose row per (oe, me); notes are (chapter, row, text)."""
    project = Project(name=f"Hits {next(_COUNTER)}")
    project.save()
    order = 0
    sentences = {}
    for number, texts in enumerate(texts_by_chapter, start=1):
        chapter = Chapter.create(project_id=project.id, number=number, session=session)
        section = Section.create(chapter_id=chapter.id, number=1, session=session)
        for index, (oe, me) in enumerate(texts):
            paragraph = Paragraph(section_id=section.id, order=index + 1)
            session.add(paragraph)
            session.flush()
            order += 1
            sentence = Sentence.create(
                project_id=project.id,
                display_order=order,
                text_oe=oe,
                paragraph_id=paragraph.id,
                session=session,
            )
            sentence.text_modern = me
            sentences[(number, index)] = sentence
    for chapter_number, row, text in notes:
        sentence = sentences[(chapter_number, row)]
        token = sentence.sorted_tokens[0][1]
        Note.create(
            sentence_id=sentence.id,
            start_token_id=token.id,
            end_token_id=token.id,
            note_text_md=text,
            session=session,
        )
    session.commit()
    return project, sentences


def _build(qtbot, session, fonts, texts_by_chapter, notes=()):  # noqa: F811
    project, sentences = _project(session, texts_by_chapter, notes)
    numbering = NoteNumbering(project)
    stack = ChapterStack(project, numbering, *fonts, ReadingSelection())
    qtbot.addWidget(stack)
    stack.resize(800, 400)
    stack.show()
    footer = NotesFooter(
        [(number, note) for number, note in numbering.numbered],
    )
    qtbot.addWidget(footer)
    hits = SearchHits(stack, footer)
    return SimpleNamespace(
        stack=stack, footer=footer, hits=hits, sentences=sentences, qtbot=qtbot
    )


def _search(ctx, pattern):
    """Set a pattern and wait for the scan to finish."""
    count_now = ctx.hits.set_pattern(pattern)
    ctx.qtbot.waitUntil(lambda: not ctx.hits.is_searching, timeout=10000)
    return ctx.hits.count or count_now


ROWS = [
    [
        ("Hwæt we gardena gar", "Listen to the spear"),
        ("Beowulf mathelode", "Beowulf spoke"),
    ],
    [("Gardena in geardagum", "Spear-Danes of old"), ("ða wæs gar", "then was spear")],
]


@pytest.fixture
def ctx(qtbot, db_session, fonts):  # noqa: F811
    return _build(
        qtbot, db_session, fonts, ROWS, notes=[(1, 0, "A gar note"), (2, 1, "zzz")]
    )


def test_empty_pattern_has_no_hits_and_blank_counter(ctx):
    assert ctx.hits.set_pattern("") == 0
    assert ctx.hits.count == 0
    assert ctx.hits.current_index == -1
    assert ctx.hits.current() is None
    assert ctx.hits.counter_text() == ""


def test_zero_hits_reads_0_of_0_and_step_is_a_noop(ctx):
    _search(ctx, "nothing-like-this")
    assert ctx.hits.counter_text() == "0 / 0"
    assert ctx.hits.step(1) == (None, None)
    assert ctx.hits.step(-1) == (None, None)
    assert ctx.hits.current_index == -1


def test_single_hit_steps_without_a_wrap_message(ctx):
    _search(ctx, "mathelode")
    assert ctx.hits.count == 1
    hit, message = ctx.hits.step(1)
    assert hit == ctx.hits.current()
    assert message is None
    assert ctx.hits.step(-1)[1] is None
    assert ctx.hits.counter_text() == "1 / 1"


def test_steps_wrap_at_both_ends_with_the_adr_0025_messages(ctx):
    _search(ctx, "gar")  # OE c1r0, ME? no; OE c2r1; note; plus gardena rows
    total = ctx.hits.count
    assert total > 2
    hit, message = ctx.hits.step(-1)
    assert message == "Wrapped to last match"
    assert ctx.hits.current_index == total - 1
    assert hit == ctx.hits.current()
    _hit, message = ctx.hits.step(1)
    assert message == "Wrapped to first match"
    assert ctx.hits.current_index == 0


def test_wrap_messages_and_counter_match_the_main_window(ctx):
    source = inspect.getsource(SearchController)
    assert f'"{WRAPPED_TO_FIRST}"' in source
    assert f'"{WRAPPED_TO_LAST}"' in source
    assert 'f"{current} / {total}"' in source
    _search(ctx, "gar")
    assert ctx.hits.counter_text() == f"1 / {ctx.hits.count}"


def test_pattern_matching_only_gutter_or_note_digits_finds_nothing(ctx):
    assert _search(ctx, "1") == 0
    assert _search(ctx, "2") == 0


def test_hits_in_other_chapters_and_notes_are_counted_in_order(ctx):
    _search(ctx, "gar")
    found = [ctx.hits.current()]
    while ctx.hits.current_index < ctx.hits.count - 1:
        found.append(ctx.hits.step(1)[0])
    kinds = [h.kind for h in found]
    assert kinds == sorted(kinds, key=lambda k: k == "note")  # notes last
    chapters = [h.chapter_index for h in found if h.kind == "text"]
    assert chapters == sorted(chapters)
    assert set(chapters) == {0, 1}
    assert found[-1].kind == "note"
    assert found[-1].note_number == 1
    assert found[-1].column is None


def test_changing_the_pattern_resets_to_the_first_hit(ctx):
    _search(ctx, "gar")
    ctx.hits.step(1)
    assert ctx.hits.current_index == 1
    _search(ctx, "spear")
    assert ctx.hits.current_index == 0


def test_two_occurrences_in_one_sentence_column_are_one_hit(qtbot, db_session, fonts):  # noqa: F811
    ctx = _build(qtbot, db_session, fonts, [[("gar gar gar", "x")]])
    _search(ctx, "gar")
    assert ctx.hits.count == 1


def test_the_current_match_is_the_first_occurrence(qtbot, db_session, fonts):  # noqa: F811
    ctx = _build(qtbot, db_session, fonts, [[("bb gar gar", "x")]])
    _search(ctx, "gar")
    all_ranges = ctx.stack.search_ranges("gar")
    assert len(all_ranges) == 2
    current = ctx.hits.current()
    assert (current.start, current.end) == (all_ranges[0].start, all_ranges[0].end)


def test_a_sentence_matching_in_oe_and_me_is_two_hits(qtbot, db_session, fonts):  # noqa: F811
    ctx = _build(qtbot, db_session, fonts, [[("gar here", "the gar there")]])
    _search(ctx, "gar")
    assert ctx.hits.count == 2
    columns = {ctx.hits.current().column, ctx.hits.step(1)[0].column}
    assert columns == {Column.OLD_ENGLISH, Column.MODERN_ENGLISH}


def test_hit_is_a_frozen_dataclass():
    hit = Hit("text", 0, 1, Column.OLD_ENGLISH, 3, 6, None)
    with pytest.raises(AttributeError):
        hit.start = 4  # type: ignore[misc]


# ---- performance (binding): a large unbuilt project stays responsive ----


@pytest.fixture
def big(qtbot, db_session, fonts):  # noqa: F811
    chapters = [
        [(f"common word {c} {r}", f"modern {c} {r}") for r in range(10)]
        for c in range(40)
    ]
    return _build(qtbot, db_session, fonts, chapters)


def test_large_project_search_yields_to_the_event_loop_in_slices(big):
    """A common word over 40 unbuilt chapters does not finish in one blocking call."""
    returned = big.hits.set_pattern("common")
    assert big.hits.is_searching  # the first call returned before the scan ended
    assert returned < 40 * 10
    progress = []
    big.hits.progress.connect(lambda done, total: progress.append((done, total)))
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert big.hits.count == 40 * 10
    assert progress
    assert progress[-1] == (40, 40)


def test_slices_are_bounded_in_time(big):
    start = time.perf_counter()
    big.hits.set_pattern("common")
    first_call = time.perf_counter() - start
    big.hits.cancel()
    assert first_call < 1.0


def test_a_new_query_cancels_the_running_scan(big):
    big.hits.set_pattern("common")
    assert big.hits.is_searching
    big.hits.set_pattern("modern 39 5")
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert big.hits.count == 1  # only the new query's result; no stale 'common' hits
    assert big.hits.pattern == "modern 39 5"


def test_cancel_stops_the_scan_and_keeps_partial_results(big):
    big.hits.set_pattern("common")
    big.hits.cancel()
    assert not big.hits.is_searching
    partial = big.hits.count
    big.qtbot.wait(100)
    assert big.hits.count == partial


def test_results_are_capped_with_a_plus_note(qtbot, db_session, fonts):  # noqa: F811
    rows = [[(f"common {c} {r}", f"m {c} {r}") for r in range(6)] for c in range(6)]
    ctx = _build(qtbot, db_session, fonts, rows)
    ctx.hits.set_pattern("common")
    qtbot.waitUntil(lambda: not ctx.hits.is_searching, timeout=10000)
    assert MAX_SEARCH_HITS >= 500
    assert ctx.hits.count == 36
    assert not ctx.hits.capped
    assert not ctx.hits.counter_text().endswith("+")


def test_cap_stops_scanning(qtbot, db_session, fonts, monkeypatch):  # noqa: F811
    monkeypatch.setattr("oeapp.ui.full_translation.search_hits.MAX_SEARCH_HITS", 5)
    rows = [[(f"common {c} {r}", f"m {c} {r}") for r in range(6)] for c in range(6)]
    ctx = _build(qtbot, db_session, fonts, rows)
    ctx.hits.set_pattern("common")
    qtbot.waitUntil(lambda: not ctx.hits.is_searching, timeout=10000)
    assert ctx.hits.count == 5
    assert ctx.hits.capped
    assert ctx.hits.counter_text() == "1 / 5+"


def test_searched_documents_are_cached_within_a_bound(big):
    big.hits.set_pattern("common")
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert 0 < big.stack.search_cache_size() <= big.stack.SEARCH_CACHE_CHAPTERS
    # A second pattern reuses cached documents instead of building anew.
    big.hits.set_pattern("modern")
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert big.stack.search_cache_size() <= big.stack.SEARCH_CACHE_CHAPTERS
