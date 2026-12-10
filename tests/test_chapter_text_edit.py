"""Tests for ChapterTextEdit and ReadingSelection (ADR 0030 D4)."""

from types import SimpleNamespace

import pytest
from oeapp.ui.full_translation.chapter_text_edit import ChapterTextEdit
from oeapp.ui.full_translation.position_map import PositionMap
from oeapp.ui.full_translation.reading_selection import ReadingSelection
from oeapp.ui.full_translation.view_mode import Column
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import apply_theme, theme
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextCursor, QWheelEvent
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
