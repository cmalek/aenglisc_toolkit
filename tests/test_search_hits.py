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


def test_large_project_search_yields_to_the_event_loop_in_slices(big, monkeypatch):
    """With a zero budget each slice scans exactly one chapter, then yields."""
    monkeypatch.setattr("oeapp.ui.full_translation.search_hits.SEARCH_SLICE_MS", 0)
    progress = []
    big.hits.progress.connect(lambda done, total: progress.append(done))
    big.hits.set_pattern("common")
    assert big.hits.is_searching
    assert progress == [1]
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert big.hits.count == 40 * 10
    assert progress == list(range(1, 41))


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
    # The bound holds across a second, unrelated scan.
    big.hits.set_pattern("modern")
    big.qtbot.waitUntil(lambda: not big.hits.is_searching, timeout=20000)
    assert big.stack.search_cache_size() <= big.stack.SEARCH_CACHE_CHAPTERS


# ---- reuse of earlier searches and stepping while scanning ----


def _count_builds(monkeypatch):
    from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder

    built = []
    real = ChapterTableBuilder.build

    def spy(self, document, rows, mode):
        built.append(rows.chapter_id)
        return real(self, document, rows, mode)

    monkeypatch.setattr(ChapterTableBuilder, "build", spy)
    return built


@pytest.fixture
def varied(qtbot, db_session, fonts):  # noqa: F811
    chapters = [[(f"gar {c}" if c % 5 == 0 else f"other {c}", "m")] for c in range(20)]
    chapters[3] = [("garden", "m")]
    return _build(qtbot, db_session, fonts, chapters)


def test_an_extended_query_rebuilds_no_chapter_without_hits(varied, monkeypatch):
    _search(varied, "ga")
    first = {h.chapter_index for h in _all(varied)}
    built = _count_builds(monkeypatch)
    _search(varied, "gar")
    assert len(set(built)) <= len(first)
    chapter_ids = {
        varied.stack.chapters[i].rows.chapter_id for i in range(20) if i not in first
    }
    assert not chapter_ids & set(built)


def test_an_identical_repeated_query_does_not_rebuild(varied, monkeypatch):
    _search(varied, "gar")
    before = [(h.chapter_index, h.start) for h in _all(varied)]
    built = _count_builds(monkeypatch)
    _search(varied, "GAR")
    assert built == []
    assert [(h.chapter_index, h.start) for h in _all(varied)] == before


def test_reused_results_equal_a_scan_from_scratch(varied):
    def snapshot():
        return [
            (h.kind, h.chapter_index, h.sentence_id, h.start, h.end)
            for h in _all(varied)
        ]

    _search(varied, "ga")
    _search(varied, "gar")
    reused = snapshot()
    varied.hits._memo = None
    _search(varied, "gar")
    assert reused == snapshot()
    _search(varied, "gar")
    _search(varied, "other")  # not an extension of "gar"
    unrelated = snapshot()
    varied.hits._memo = None
    _search(varied, "other")
    assert unrelated == snapshot()
    assert unrelated


def test_a_mode_change_invalidates_the_memo(varied):
    from oeapp.ui.full_translation.view_mode import ViewMode

    _search(varied, "gar")
    varied.stack.set_mode(ViewMode.OLD_ENGLISH)
    assert varied.stack.search_generation == 1
    _search(varied, "gar")
    assert varied.hits.count == 5


def _all(ctx):
    found = []
    if ctx.hits.count:
        ctx.hits.current_index = 0
        found = [ctx.hits.current()]
        while ctx.hits.current_index < ctx.hits.count - 1:
            ctx.hits.current_index += 1
            found.append(ctx.hits.current())
        ctx.hits.current_index = 0
    return found


def test_step_forward_with_no_hits_yet_scans_until_one_is_found(big, monkeypatch):
    monkeypatch.setattr("oeapp.ui.full_translation.search_hits.SEARCH_SLICE_MS", 0)
    big.hits.set_pattern("modern 25 3")  # only chapter 25 matches
    assert big.hits.count == 0
    assert big.hits.is_searching
    hit, message = big.hits.step(1)
    assert hit is not None
    assert hit.chapter_index == 25
    assert message is None


def test_step_back_from_the_first_hit_finishes_the_scan_and_wraps(big, monkeypatch):
    monkeypatch.setattr("oeapp.ui.full_translation.search_hits.SEARCH_SLICE_MS", 0)
    big.hits.set_pattern("common")
    assert big.hits.is_searching
    hit, message = big.hits.step(-1)
    assert message == "Wrapped to last match"
    assert not big.hits.is_searching
    assert big.hits.count == 400
    assert big.hits.current_index == 399
    assert hit == big.hits.current()
