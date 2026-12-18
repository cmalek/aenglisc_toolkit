"""Tests for ChapterTextEdit and ReadingSelection (ADR 0030 D4)."""

from types import SimpleNamespace

import pytest
from oeapp.ui.full_translation.chapter_text_edit import ChapterTextEdit
from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.properties import GUTTER_PROPERTY
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.view_mode import Column
from oeapp.ui.highlight_layers import (
    SELECTION_STYLE,
    SPAN_STYLE,
    HighlightLayer,
    HighlightStyle,
)
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.theming import apply_theme, theme
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QTextCursor, QWheelEvent
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from tests.test_chapter_table_builder import _build, _Spec, fonts  # noqa: F401

SPACES_15 = " " * 15


@pytest.fixture
def chapter_edit(qtbot, db_session, fonts):  # noqa: F811
    specs = [
        _Spec("Hwæt we gardena", "Listen we", paragraph=1),
        _Spec("in geardagum", "in days", paragraph=1),
        _Spec(f"swa{SPACES_15}ende wyrd", "so end", paragraph=2, verse=(1, 1)),
        _Spec("Se cyning", "The king", paragraph=3),
    ]
    doc, _chapter, sentences = _build(db_session, fonts, specs, notes=[(0, 1)])
    tokens = {t.id: t for s in sentences for t in s.sorted_tokens[0]}
    edit = ChapterTextEdit()
    qtbot.addWidget(edit)
    edit.resize(900, 300)
    edit.show_chapter(doc, PositionMap.from_document(doc), tokens)
    edit.show()
    qtbot.wait(30)
    return SimpleNamespace(edit=edit, doc=doc, sentences=sentences, tokens=tokens)


def _tok(ctx, sentence, index):
    return ctx.sentences[sentence].sorted_tokens[0][index]


def _point_at(edit, position, dx=2):
    cursor = QTextCursor(edit.document())
    cursor.setPosition(position)
    rect = edit.cursorRect(cursor)
    return QPoint(rect.left() + dx, rect.center().y())


def _token_point(ctx, sentence, index):
    token = _tok(ctx, sentence, index)
    start, _end = ctx.edit.token_to_position[token.id]
    return token, _point_at(ctx.edit, start)


def _click(qtbot, edit, point, modifier=Qt.KeyboardModifier.NoModifier):
    qtbot.mouseClick(edit.viewport(), Qt.MouseButton.LeftButton, modifier, point)


class _Log:
    def __init__(self, edit):
        self.events = []
        for name in (
            "token_selected",
            "token_deselected",
            "sentence_clicked",
            "sentence_unselected",
            "note_clicked",
            "token_hovered",
            "sentence_activated",
        ):
            getattr(edit, name).connect(lambda *a, n=name: self.events.append((n, *a)))

    def names(self):
        return [e[0] for e in self.events]


def test_click_on_oe_token_emits_token_and_sentence_signals(qtbot, chapter_edit):
    edit = chapter_edit.edit
    log = _Log(edit)
    token, point = _token_point(chapter_edit, 0, 0)
    _click(qtbot, edit, point)
    assert log.events == [
        ("token_selected", token),
        ("sentence_clicked", token.sentence_id),
    ]
    assert edit.selection.token_id == token.id
    assert edit.selection.context_sentence_id == token.sentence_id


def test_second_click_on_selected_token_deselects_after_100ms(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token, point = _token_point(chapter_edit, 0, 0)
    _click(qtbot, edit, point)
    log = _Log(edit)
    _click(qtbot, edit, point)
    assert log.events == []
    qtbot.waitUntil(lambda: "token_deselected" in log.names(), timeout=1000)
    assert edit.selection.token_id is None
    assert "token_selected" not in log.names()


def _pill(ctx):
    start, end, label = ctx.edit.note_badges[0]
    box = NoteBadge.pill_rect(ctx.edit, start, end, label)
    assert box is not None
    return box


def test_click_on_note_pill_emits_note_clicked_not_token(qtbot, chapter_edit):
    edit = chapter_edit.edit
    box = _pill(chapter_edit)
    mid = int(box.center().y())
    for x in (box.left() + 1, box.center().x(), box.right() - 1):
        edit.selection.select_note(None)  # a second click on a pill clears it
        log = _Log(edit)
        _click(qtbot, edit, QPoint(int(x), mid))
        assert log.events == [("note_clicked", 1)]
        assert edit.selection.note_number == 1
    # The word just before the pill still selects the word.
    log = _Log(edit)
    token, point = _token_point(chapter_edit, 0, 1)
    _click(qtbot, edit, point)
    assert "token_selected" in log.names()
    assert "note_clicked" not in log.names()


def test_click_on_a_wrapped_gap_selects_nothing(qtbot, chapter_edit, monkeypatch):
    edit = chapter_edit.edit
    start, end, _label = edit.note_badges[0]
    monkeypatch.setattr(NoteBadge, "pill_rect", classmethod(lambda *a, **k: None))
    log = _Log(edit)
    _click(qtbot, edit, _point_at(edit, (start + end) // 2, dx=1))
    assert not any(n in log.names() for n in ("token_selected", "note_clicked"))


def test_shift_and_ctrl_click_are_ordinary_clicks(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token, point = _token_point(chapter_edit, 0, 0)
    log = _Log(edit)
    _click(qtbot, edit, point, Qt.KeyboardModifier.ShiftModifier)
    assert log.names() == ["token_selected", "sentence_clicked"]
    other, point2 = _token_point(chapter_edit, 1, 0)
    _click(qtbot, edit, point2, Qt.KeyboardModifier.ControlModifier)
    assert edit.selection.token_id == other.id


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_theme_switch_repaints_the_pills_in_the_new_palette(
    qtbot, chapter_edit, theme_name
):
    edit = chapter_edit.edit
    apply_theme(theme_name)
    qtbot.wait(30)
    box = _pill(chapter_edit)
    image = edit.viewport().grab().toImage()
    pixel = image.pixelColor(int(box.left()) + 3, int(box.center().y()))
    assert pixel.rgb() == NoteBadge.colors()[0].rgb()
    assert theme().current().accent


def test_show_chapter_reconnects_the_size_signal(qtbot, chapter_edit, monkeypatch):
    edit = chapter_edit.edit
    calls = []
    monkeypatch.setattr(edit.decorations, "invalidate", lambda: calls.append(1))
    edit.document().setTextWidth(600)
    edit.document().documentLayout().documentSize()
    assert calls


def test_click_on_blank_cell_area_deselects(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token, point = _token_point(chapter_edit, 0, 0)
    _click(qtbot, edit, point)
    log = _Log(edit)
    _click(qtbot, edit, QPoint(edit.width() - 3, point.y()))
    assert log.names() == ["token_deselected", "sentence_unselected"]
    assert edit.selection.token_id is None


def _me_point(ctx, sentence_index):
    sid = ctx.sentences[sentence_index].id
    start, end = ctx.edit.position_map.sentence_spans(sid)[Column.MODERN_ENGLISH]
    return sid, _point_at(ctx.edit, start + 1)


def test_click_on_me_sentence_toggles_it(qtbot, chapter_edit):
    edit = chapter_edit.edit
    sid, point = _me_point(chapter_edit, 3)
    log = _Log(edit)
    _click(qtbot, edit, point)
    assert log.events == [("sentence_clicked", sid)]
    assert edit.selection.sentence_id == sid
    _click(qtbot, edit, point)
    assert log.names() == ["sentence_clicked", "sentence_unselected"]
    assert edit.selection.sentence_id is None


def test_click_in_gutter_or_heading_selects_nothing(qtbot, chapter_edit):
    edit = chapter_edit.edit
    log = _Log(edit)
    _click(qtbot, edit, QPoint(10, 12))
    _click(qtbot, edit, QPoint(10, edit.height() - 3))
    assert log.events == []
    assert edit.selection.context_sentence_id is None


def test_double_click_on_oe_token_emits_sentence_activated(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token, point = _token_point(chapter_edit, 1, 0)
    log = _Log(edit)
    qtbot.mouseDClick(edit.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert ("sentence_activated", token.sentence_id) in log.events
    assert not edit.textCursor().hasSelection()


def test_hover_emits_token_then_none(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token, point = _token_point(chapter_edit, 0, 0)
    log = _Log(edit)
    qtbot.mouseMove(edit.viewport(), point)
    qtbot.mouseMove(edit.viewport(), QPoint(edit.width() - 3, point.y()))
    assert [e for e in log.events if e[0] == "token_hovered"] == [
        ("token_hovered", token),
        ("token_hovered", None),
    ]


def test_find_token_and_sentence_at_position_use_the_map(chapter_edit):
    edit = chapter_edit.edit
    token = _tok(chapter_edit, 0, 0)
    start, _end = edit.token_to_position[token.id]
    assert edit.find_token_at_position(start) == token.id
    assert edit.find_sentence_at_position(start) == token.sentence_id
    assert edit.find_token_at_position(0) is None
    assert edit.position_map.token_to_position is edit.token_to_position
    assert edit.note_badges == list(edit.position_map.badges)


def test_copy_across_a_caesura_returns_the_original_characters(qtbot, chapter_edit):
    edit = chapter_edit.edit
    first, last = _tok(chapter_edit, 2, 0), _tok(chapter_edit, 2, -1)
    cursor = QTextCursor(edit.document())
    cursor.setPosition(edit.token_to_position[first.id][0])
    cursor.setPosition(
        edit.token_to_position[last.id][1], QTextCursor.MoveMode.KeepAnchor
    )
    edit.setTextCursor(cursor)
    QApplication.clipboard().clear()
    qtbot.keyClick(edit, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert f"swa{SPACES_15}ende wyrd" in QApplication.clipboard().text()


def test_copy_across_a_note_pill_keeps_the_number(qtbot, chapter_edit):
    edit = chapter_edit.edit
    spans = edit.position_map.sentence_spans(chapter_edit.sentences[0].id)
    start, end = spans[Column.OLD_ENGLISH]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    edit.setTextCursor(cursor)
    QApplication.clipboard().clear()
    qtbot.keyClick(edit, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert "1" in QApplication.clipboard().text()


def test_wheel_is_forwarded_to_the_enclosing_scroll_area(qtbot):
    area = QScrollArea()
    qtbot.addWidget(area)
    holder = QWidget()
    edit = ChapterTextEdit(holder)
    area.setWidget(holder)
    area.setWidgetResizable(True)
    area.resize(500, 100)
    holder.setMinimumHeight(2000)
    area.show()
    qtbot.wait(30)
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,  # noqa: FBT003
    )
    QApplication.sendEvent(edit.viewport(), event)
    assert area.verticalScrollBar().value() > 0


def test_height_follows_the_document(qtbot, chapter_edit):
    edit = chapter_edit.edit
    edit.resize(400, 100)
    qtbot.wait(30)
    narrow = edit.height()
    edit.resize(1200, 100)
    qtbot.wait(30)
    assert edit.height() < narrow


def test_selection_state_object_tracks_context_sentence():
    selection = ReadingSelection()
    fired = []
    selection.changed.connect(lambda: fired.append(1))
    token = SimpleNamespace(id=5, sentence_id=9)
    selection.select_token(token)
    assert (selection.token_id, selection.context_sentence_id) == (5, 9)
    selection.toggle_sentence(7)
    assert (selection.token_id, selection.context_sentence_id) == (None, 7)
    selection.toggle_sentence(7)
    assert selection.context_sentence_id is None
    selection.select_note(3)
    assert selection.note_number == 3
    selection.clear()
    assert selection.note_number is None
    count = len(fired)
    selection.clear()
    assert len(fired) == count


# ----------------------------------------------------------------------
# Task 9: highlights, search ranges and decorations on the map
# ----------------------------------------------------------------------


def _make_edit(qtbot, db_session, fonts, specs, notes, width=900, selection=None):  # noqa: F811
    doc, _chapter, sentences = _build(db_session, fonts, specs, notes=notes)
    tokens = {t.id: t for s in sentences for t in s.sorted_tokens[0]}
    edit = ChapterTextEdit()
    qtbot.addWidget(edit)
    if selection is not None:
        edit.apply_selection(selection)
    edit.resize(width, 300)
    edit.show_chapter(doc, PositionMap.from_document(doc), tokens)
    edit.show()
    qtbot.wait(30)
    return SimpleNamespace(edit=edit, doc=doc, sentences=sentences, tokens=tokens)


def _fills(edit):
    return [
        (
            (s.cursor.selectionStart(), s.cursor.selectionEnd()),
            s.format.background().color(),
        )
        for s in edit.extraSelections()
    ]


def _runs(edit):
    return [(r.start, r.end, r.style) for r in edit.highlight_layers.decoration_runs()]


def test_search_layer_ignores_gutter_digits_and_note_gaps(qtbot, chapter_edit):
    edit = chapter_edit.edit
    assert edit.document().toPlainText().count("1") >= 2  # gutter and note gap
    edit.set_search_pattern("1")
    assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) == 0
    edit.set_search_pattern("end")
    assert edit.highlight_layers.match_count(HighlightLayer.SEARCH) == 2  # OE, ME


def test_search_hits_never_span_cells(qtbot, chapter_edit):
    edit = chapter_edit.edit
    content = edit.position_map.content_ranges()
    for pattern in ("e", " ", "a"):
        hits = edit.find_pattern_ranges(pattern)
        assert hits
        for start, end in hits:
            assert any(c[0] <= start and end <= c[1] for c in content)
    # A pattern crossing the joiner between two sentences in one cell finds nothing.
    assert edit.find_pattern_ranges("gardena in") == []


def test_selected_token_is_a_span_layer_entry_and_replaces_the_old_selection(
    qtbot, chapter_edit
):
    edit = chapter_edit.edit
    first, second = _tok(chapter_edit, 0, 0), _tok(chapter_edit, 3, 0)
    edit.selection.select_token(first)
    assert _runs(edit) == [(*edit.token_to_position[first.id], SELECTION_STYLE)]
    edit.selection.select_token(second)
    assert _runs(edit) == [(*edit.token_to_position[second.id], SELECTION_STYLE)]
    edit.selection.clear()
    assert _runs(edit) == []


def test_context_sentence_is_tinted_in_both_columns(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token = _tok(chapter_edit, 0, 0)
    edit.selection.select_token(token)
    spans = sorted(edit.position_map.sentence_spans(token.sentence_id).values())
    assert len(spans) == 2
    tint = QColor(theme().current().tint(QColor(theme().current().accent)))
    tints = [(r, c) for r, c in _fills(edit) if r in spans]
    assert sorted(r for r, _c in tints) == spans
    assert all(c == tint for _r, c in tints)


def test_context_sentence_follows_the_open_points_colour(qtbot, chapter_edit):
    edit = chapter_edit.edit
    edit.context_style = HighlightStyle("constant", "SEARCH_COLOR")
    edit.selection.select_token(_tok(chapter_edit, 0, 0))
    assert AnnotationLookupsMixin.SEARCH_COLOR in [c for _r, c in _fills(edit)]


def test_note_span_highlight_covers_start_to_end_token_and_clears(qtbot, chapter_edit):
    edit = chapter_edit.edit
    start, end = _tok(chapter_edit, 0, 0), _tok(chapter_edit, 0, 2)
    edit.note_spans = {1: (start.id, end.id)}
    edit.selection.select_note(1)
    runs = _runs(edit)
    expected = [
        (*edit.token_to_position[_tok(chapter_edit, 0, i).id], SPAN_STYLE)
        for i in range(3)
    ]
    assert runs == expected
    gap_start, gap_end, _label = edit.note_badges[0]
    assert not any(r[0] < gap_end and gap_start < r[1] for r in runs)
    edit.selection.select_note(None)
    assert _runs(edit) == []
    # A one-token note is a span entry, not the selection ring.
    one = _tok(chapter_edit, 0, 1)
    edit.note_spans = {1: (one.id, one.id)}
    edit.selection.select_note(1)
    assert _runs(edit) == [(*edit.token_to_position[one.id], SPAN_STYLE)]


def test_clicking_a_selected_pill_again_clears_the_note(qtbot, chapter_edit):
    edit = chapter_edit.edit
    box = _pill(chapter_edit)
    point = QPoint(int(box.center().x()), int(box.center().y()))
    _click(qtbot, edit, point)
    assert edit.selection.note_number == 1
    log = _Log(edit)
    _click(qtbot, edit, point)
    assert edit.selection.note_number is None
    assert "note_clicked" not in log.names()
    _click(qtbot, edit, point)
    assert edit.selection.note_number == 1


def _assert_pills_inside_their_cells(edit):
    document = edit.document()
    seen = 0
    for start, end, label in edit.note_badges:
        box = NoteBadge.pill_rect(edit, start, end, label)
        if box is None:
            continue
        cursor = QTextCursor(document)
        cursor.setPosition(start)
        cell = document.documentLayout().blockBoundingRect(cursor.block())
        assert cell.left() <= box.left() <= box.right() <= cell.right() + 1
        assert cell.top() - 2 <= box.top() <= box.bottom() <= cell.bottom() + 2
        seen += 1
    return seen


def test_pill_rect_lies_inside_its_own_cell_in_prose_and_stanza_rows(
    qtbot,
    db_session,
    fonts,  # noqa: F811
):
    specs = [
        _Spec("Hwæt we gardena", "Listen we", paragraph=1),
        _Spec("in geardagum", "in days", paragraph=1),
        _Spec("swa ende wyrd", "so end", paragraph=2, verse=(1, 1)),
    ]
    ctx = _make_edit(qtbot, db_session, fonts, specs, notes=[(0, 1), (2, 1)])
    assert len(ctx.edit.note_badges) == 2
    assert _assert_pills_inside_their_cells(ctx.edit) == 2
    ctx.edit.resize(160, 300)  # wrapped gaps are not painted, the rest stay inside
    qtbot.wait(30)
    _assert_pills_inside_their_cells(ctx.edit)


def test_selection_in_another_chapter_leaves_this_editor_unhighlighted(
    qtbot,
    db_session,
    fonts,  # noqa: F811
):
    shared = ReadingSelection()
    spec_a = [_Spec("Hwæt we gardena", "Listen we")]
    spec_b = [_Spec("Se cyning", "The king")]
    one = _make_edit(qtbot, db_session, fonts, spec_a, None, selection=shared)
    two = _make_edit(qtbot, db_session, fonts, spec_b, None, selection=shared)
    shared.select_token(one.sentences[0].sorted_tokens[0][0])
    assert one.edit.extraSelections()
    assert _runs(one.edit)
    assert two.edit.extraSelections() == []
    assert _runs(two.edit) == []


def test_current_hit_is_orange_and_underlined_in_both_themes(qtbot, chapter_edit):
    edit = chapter_edit.edit
    start, end = edit.find_pattern_ranges("king")[0]
    for name in ("dark", "light"):
        apply_theme(name)
        edit.set_current_hit((start, end))
        last = edit.extraSelections()[-1]
        assert (last.cursor.selectionStart(), last.cursor.selectionEnd()) == (
            start,
            end,
        )
        assert last.format.background().color() == (
            AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
        )
        assert last.format.fontUnderline()
    edit.set_current_hit(None)
    assert all(
        s.format.background().color() != AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
        for s in edit.extraSelections()
    )


def test_highlights_survive_a_document_rebuild(qtbot, chapter_edit):
    edit = chapter_edit.edit
    token = _tok(chapter_edit, 0, 0)
    edit.selection.select_token(token)
    before = (_runs(edit), _fills(edit))
    edit.show_chapter(
        chapter_edit.doc,
        PositionMap.from_document(chapter_edit.doc),
        chapter_edit.tokens,
    )
    assert edit.selection.token_id == token.id
    assert (_runs(edit), _fills(edit)) == before
    assert before[0] and before[1]


def test_show_chapter_resets_hover_and_a_stale_own_selection(qtbot, chapter_edit):
    edit = chapter_edit.edit
    log = _Log(edit)
    _token, point = _token_point(chapter_edit, 0, 0)
    qtbot.mouseMove(edit.viewport(), point)
    assert edit._hovered_id is not None
    edit.show_chapter(
        chapter_edit.doc,
        PositionMap.from_document(chapter_edit.doc),
        chapter_edit.tokens,
    )
    assert edit._hovered_id is None
    assert log.events[-1] == ("token_hovered", None)


def test_leave_event_reports_no_hover(qtbot, chapter_edit):
    edit = chapter_edit.edit
    _token, point = _token_point(chapter_edit, 0, 0)
    qtbot.mouseMove(edit.viewport(), point)
    qtbot.wait(30)
    edit.mouseMoveEvent(
        QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(point),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    assert edit._hovered_id is not None
    log = _Log(edit)
    QApplication.sendEvent(edit.viewport(), QEvent(QEvent.Type.Leave))
    assert log.events == [("token_hovered", None)]
    assert edit._hovered_id is None


def test_decoration_rect_for_a_token_lies_inside_its_own_cell(qtbot, chapter_edit):
    edit = chapter_edit.edit
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(edit)
    area.resize(900, 120)
    area.show()
    qtbot.wait(30)
    token = _tok(chapter_edit, 3, 0)  # the last row
    edit.selection.select_token(token)
    pieces = edit.decorations.pieces()
    assert pieces
    cursor = QTextCursor(edit.document())
    cursor.setPosition(edit.token_to_position[token.id][0])
    cell = edit.document().documentLayout().blockBoundingRect(cursor.block())
    rect = pieces[0].rect
    assert cell.left() <= rect.left() and rect.right() <= cell.right() + 1
    # The piece follows the glyph line, which sits ``line.y()`` below the block.
    line_y = cursor.block().layout().lineAt(0).y()
    assert rect.top() == pytest.approx(cell.top() + line_y)
    assert cell.top() <= rect.top() < cell.bottom()
    before = QRectF(rect)
    area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
    qtbot.wait(30)
    assert edit.decorations.pieces()[0].rect == before
    area.takeWidget()  # the edit is owned by the chapter_edit fixture
    area.close()


@pytest.mark.parametrize("name", ["dark", "light"])
def test_live_theme_switch_recolors_tint_and_gutter(qtbot, chapter_edit, name):
    edit = chapter_edit.edit
    edit.selection.select_token(_tok(chapter_edit, 0, 0))
    apply_theme(name)
    qtbot.wait(30)
    palette = theme().current()
    tint = palette.tint(QColor(palette.accent))
    assert any(c == tint for _r, c in _fills(edit))
    gutters = 0
    block = edit.document().begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if fmt.hasProperty(GUTTER_PROPERTY):
                assert fmt.foreground().color() == QColor(palette.muted)
                gutters += 1
            it += 1
        block = block.next()
    assert gutters


def test_context_tint_is_the_base_layer_below_search_and_ring(qtbot, chapter_edit):
    edit = chapter_edit.edit
    edit.set_search_pattern("Hwæt")
    edit.set_current_hit(edit.find_pattern_ranges("Hwæt")[0])
    edit.selection.select_token(_tok(chapter_edit, 0, 0))
    palette = theme().current()
    tint = QColor(palette.tint(QColor(palette.accent)))
    fills = _fills(edit)
    tint_at = [i for i, (_r, c) in enumerate(fills) if c == tint]
    others = [i for i, (_r, c) in enumerate(fills) if c != tint]
    assert len(tint_at) == 2  # both columns of the context sentence
    assert others
    assert max(tint_at) < min(others)
    assert max(tint_at) == len(tint_at) - 1


def _fragments(edit):
    """Yield every text fragment format of the edit's document."""
    block = edit.document().begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            yield it.fragment().charFormat()
            it += 1
        block = block.next()


@pytest.mark.parametrize("verse", [False, True])
def test_theme_switch_recolors_modern_english_in_a_built_chapter(
    qtbot,
    db_session,
    fonts,
    verse,  # noqa: F811
):
    from oeapp.models.headings import HeadingRole  # noqa: PLC0415
    from oeapp.ui.full_translation.properties import COLUMN_PROPERTY  # noqa: PLC0415

    body = (
        [_Spec("Se cyning", "The king", paragraph=2, verse=(1, i)) for i in (1, 2)]
        if verse
        else [_Spec("Se cyning", "The king", paragraph=2)]
    )
    specs = [
        _Spec("Hwæt", "Listen", role=HeadingRole.SECTION, paragraph=1),
        *body,
    ]
    apply_theme("light")
    doc, _chapter, _sentences = _build(db_session, fonts, specs)
    edit = ChapterTextEdit()
    qtbot.addWidget(edit)
    edit.resize(900, 300)
    edit.show_chapter(doc, PositionMap.from_document(doc), {})
    oe_before = [
        f.foreground().style()
        for f in _fragments(edit)
        if f.property(COLUMN_PROPERTY) == Column.OLD_ENGLISH.value
    ]
    for name in ("dark", "light", "dark"):
        apply_theme(name)
        qtbot.wait(30)
        palette = theme().current()
        modern = [
            f
            for f in _fragments(edit)
            if f.property(COLUMN_PROPERTY) == Column.MODERN_ENGLISH.value
        ]
        assert len(modern) >= 2  # the heading's block and a body run
        for fmt in modern:
            assert fmt.foreground().color() == QColor(palette.text_modern)
        for fmt in _fragments(edit):
            if fmt.hasProperty(GUTTER_PROPERTY):
                assert fmt.foreground().color() == QColor(palette.muted)
    oe_after = [
        f.foreground().style()
        for f in _fragments(edit)
        if f.property(COLUMN_PROPERTY) == Column.OLD_ENGLISH.value
    ]
    assert oe_after == oe_before


def _brute_force_ranges(edit, pattern):
    """The old O(matches x cells) filter, kept as the reference."""
    content = edit.position_map.content_ranges()
    return [
        (start, end)
        for start, end in OldEnglishTextEdit.find_pattern_ranges(edit, pattern)
        if any(c_start <= start and end <= c_end for c_start, c_end, *_ in content)
    ]


def test_find_pattern_ranges_equals_the_linear_filter(chapter_edit):
    edit = chapter_edit.edit
    for pattern in ("e", "in", "Listen we", "1", "king", "wyrd", " ", "so end"):
        assert edit.find_pattern_ranges(pattern) == _brute_force_ranges(
            edit, pattern
        ), pattern
    # A match spanning two cells (the gutter and a cell) is rejected.
    raw = OldEnglishTextEdit.find_pattern_ranges(edit, " ")
    assert len(edit.find_pattern_ranges(" ")) < len(raw)


def test_find_pattern_ranges_does_bisect_work_per_match_not_a_scan(
    qtbot,
    db_session,
    fonts,
    monkeypatch,  # noqa: F811
):
    from oeapp.ui.full_translation import position_map as pm  # noqa: PLC0415

    specs = [_Spec("aa " * 22, "bb a " * 11, paragraph=i + 1) for i in range(230)]
    doc, _chapter, _sentences = _build(db_session, fonts, specs)
    edit = ChapterTextEdit()
    qtbot.addWidget(edit)
    edit.resize(900, 300)
    edit.show_chapter(doc, PositionMap.from_document(doc), {})
    raw = OldEnglishTextEdit.find_pattern_ranges(edit, "a")
    assert len(raw) >= 10_000
    calls = []
    real = pm.bisect_right

    def counting(seq, value, *args):
        calls.append(len(seq))
        return real(seq, value, *args)

    monkeypatch.setattr(pm, "bisect_right", counting)
    found = edit.find_pattern_ranges("a")
    assert len(calls) == len(raw)  # one bisect per match, no per-cell scan
    assert found == _brute_force_ranges(edit, "a")
