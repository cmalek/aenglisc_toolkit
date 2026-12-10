"""Tests for PositionMap read back from rendered table documents (ADR 0030 D4)."""

from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from PySide6.QtGui import QTextCursor, QTextDocument

from tests.test_chapter_table_builder import NBSP, _build, _Spec, fonts  # noqa: F401

SPACES_15 = " " * 15


def _text(doc, start, end):
    cursor = QTextCursor(doc)
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    return cursor.selectedText()


def _mixed(session, fonts, **kwargs):  # noqa: F811
    """Prose with a note, then a stanza row with a long caesura."""
    specs = [
        _Spec("Hwæt we gardena", "Listen we", paragraph=1),
        _Spec("in geardagum", "in days", paragraph=1),
        _Spec(f"swa{SPACES_15}ende wyrd", "so end", paragraph=2, verse=(1, 1)),
    ]
    return _build(session, fonts, specs, notes=[(0, 1)], **kwargs)


def _tokens(sentences):
    return [t for s in sentences for t in s.sorted_tokens[0]]


def test_token_to_position_matches_rendered_text(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    tokens = _tokens(sentences)
    assert tokens
    for token in tokens:
        start, end = pmap.token_to_position[token.id]
        assert _text(doc, start, end) == token.surface


def test_token_at_uses_char_after_then_char_before(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    first = sentences[0].sorted_tokens[0][0]
    start, end = pmap.token_to_position[first.id]
    assert pmap.token_at(start) == first.id
    assert pmap.token_at(start + 1) == first.id
    assert pmap.token_at(end) == first.id  # no token starts at end: char before
    assert pmap.token_at(start - 1) != first.id
    second = sentences[0].sorted_tokens[0][1]
    s2, _ = pmap.token_to_position[second.id]
    assert pmap.token_at(s2) == second.id  # a token starting here wins
    assert pmap.token_at(0) is None


def test_sentence_spans_cover_both_columns_in_side_by_side(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    spans = pmap.sentence_spans(sentences[0].id)
    assert set(spans) == {Column.OLD_ENGLISH, Column.MODERN_ENGLISH}
    assert _text(doc, *spans[Column.MODERN_ENGLISH]) == "Listen we"
    assert _text(doc, *spans[Column.OLD_ENGLISH]).startswith("Hwæt we")
    mid = sum(spans[Column.MODERN_ENGLISH]) // 2
    assert pmap.sentence_at(mid) == sentences[0].id
    assert pmap.sentence_at(mid, Column.OLD_ENGLISH) is None
    assert pmap.sentence_spans(-1) == {}
    assert pmap.sentence_ids == [s.id for s in sentences]


def test_sentence_spans_in_old_english_mode_have_one_column(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts, mode=ViewMode.OLD_ENGLISH)
    pmap = PositionMap.from_document(doc)
    assert set(pmap.sentence_spans(sentences[1].id)) == {Column.OLD_ENGLISH}


def test_gutter_numbers_and_note_gaps_are_not_content(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    ranges = pmap.content_ranges()
    texts = [_text(doc, s, e) for s, e, _c, _i in ranges]
    assert all(NBSP not in t for t in texts)
    assert not any(t.strip().isdigit() for t in texts)
    # The note sits mid-sentence: the sentence yields two OE ranges.
    first_oe = [
        r for r in ranges if r[2] is Column.OLD_ENGLISH and r[3] == sentences[0].id
    ]
    assert len(first_oe) == 2
    assert ranges == sorted(ranges)
    # The joiner space between the two sentences of paragraph 1 is not content.
    assert " " not in texts


def test_positions_after_a_caesura_are_the_rendered_offsets(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    tokens = sentences[2].sorted_tokens[0]
    after = next(t for t in tokens if t.surface == "ende")
    start, end = pmap.token_to_position[after.id]
    assert _text(doc, start, end) == "ende"
    before = next(t for t in tokens if t.surface == "swa")
    assert start > pmap.token_to_position[before.id][1]
    assert pmap.token_at(start) == after.id


def test_note_at_returns_the_number_of_a_gap_range(qapp, db_session, fonts):  # noqa: F811
    doc, _chapter, _sentences = _mixed(db_session, fonts)
    pmap = PositionMap.from_document(doc)
    (start, end, label) = pmap.badges[0]
    assert label == "1"
    assert end - start >= 3
    assert pmap.note_at(start) == 1
    assert pmap.note_at(start + 1) == 1
    assert pmap.note_at(end - 1) == 1
    assert pmap.note_at(end) is None
    assert pmap.note_at(start - 1) is None


def test_badges_list_each_gap_with_its_label(qapp, db_session, fonts):  # noqa: F811
    specs = [_Spec("Hwæt we gardena", "Listen")]
    doc, _chapter, sentences = _build(db_session, fonts, specs, notes=[(0, 0), (0, 0)])
    pmap = PositionMap.from_document(doc)
    assert [label for _s, _e, label in pmap.badges] == ["1", "2"]
    (s1, e1, _l1), (s2, e2, _l2) = pmap.badges
    assert e1 == s2
    assert s1 < e1 and s2 < e2
    token = sentences[0].sorted_tokens[0][0]
    t_start, t_end = pmap.token_to_position[token.id]
    assert t_end == s1
    assert pmap.note_at(s2) == 2


def test_empty_document_gives_an_empty_map(qapp):
    pmap = PositionMap.from_document(QTextDocument())
    assert pmap.token_to_position == {}
    assert pmap.sentence_ids == []
    assert pmap.badges == []
    assert pmap.content_ranges() == []
    assert pmap.token_at(0) is None
    assert pmap.sentence_at(0) is None
    assert pmap.note_at(0) is None
    assert pmap.sentence_spans(1) == {}
