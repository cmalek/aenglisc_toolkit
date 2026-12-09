"""Tests for MatchLocator: the Current Match rectangle inside a card."""

from oeapp.db import get_runtime_session
from oeapp.models.note import Note
from oeapp.models.search_result import SearchResult
from oeapp.ui.match_locator import MatchLocator
from oeapp.ui.sentence_card import SentenceCard
from PySide6.QtCore import QRect
from PySide6.QtGui import QTextCursor, QUndoStack
from PySide6.QtWidgets import QTextEdit

from tests.conftest import create_test_project


def _card(db_session, mock_main_window, qtbot, *, text="Se cyning", notes=(), mode=""):
    project = create_test_project(db_session, name="Loc", text=text)
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    for note_text in notes:
        Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md=note_text,
        ).save()
    get_runtime_session().commit()
    card = SentenceCard(
        sentence=sentence,
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
    )
    qtbot.addWidget(card)
    card.notes_panel.update_notes()
    card.oe_text_edit.render_readonly_text()
    if mode:
        card.translation_edit.setPlainText(mode)
    card.resize(600, 700)
    card.show()
    qtbot.waitExposed(card)
    return card, sentence, token


def _result(sentence, kind, token_id=None):
    return SearchResult(
        chapter_id=0,
        section_id=0,
        sentence_id=sentence.id,
        match_kind=kind,
        token_id=token_id,
    )


def test_oe_match_rect_is_the_token_line(db_session, qapp, qtbot, mock_main_window):
    card, sentence, token = _card(db_session, mock_main_window, qtbot)
    token = sentence.tokens[1]
    rect = MatchLocator(card).rect(
        _result(sentence, "oe_surface", token.id), "cyning", 0, 500
    )
    edit = card.oe_text_edit
    cursor = QTextCursor(edit.document())
    cursor.setPosition(edit.token_to_position[token.id][0])
    local = edit.cursorRect(cursor)
    expected = QRect(edit.viewport().mapTo(card, local.topLeft()), local.size())
    assert rect == expected


def test_mode_match_rect_is_the_first_occurrence_line(
    db_session, qapp, qtbot, mock_main_window
):
    text = "\n".join(f"line {i}" for i in range(4)) + "\nking first\nking second"
    card, sentence, _ = _card(db_session, mock_main_window, qtbot, mode=text)
    box = card.translation_edit
    rect = MatchLocator(card).rect(_result(sentence, "mode_text"), "king", 0, 500)
    first = QTextCursor(box.document().find("king first"))
    first.setPosition(first.selectionStart())
    local = box.cursorRect(first)
    expected = QRect(box.viewport().mapTo(card, local.topLeft()), local.size())
    assert rect == expected
    second = QTextCursor(box.document().find("king second"))
    second.setPosition(second.selectionStart())
    assert box.cursorRect(second).y() != local.y()


def test_mode_match_on_a_hidden_line_is_scrolled_into_the_box_first(
    db_session, qapp, qtbot, mock_main_window, monkeypatch
):
    text = "\n".join(f"line {i}" for i in range(12)) + "\nneedle"
    card, sentence, _ = _card(db_session, mock_main_window, qtbot, mode=text)
    box = card.translation_edit
    # The box normally fits its text; pin it short to get a clipped box.
    monkeypatch.setattr(type(box), "_fit", lambda self: None)
    box.setFixedHeight(100)
    qapp.processEvents()
    box.verticalScrollBar().setValue(0)
    selection = QTextCursor(box.document())
    selection.setPosition(2)
    selection.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
    box.setTextCursor(selection)
    rect = MatchLocator(card).rect(_result(sentence, "mode_text"), "needle", 0, 500)
    assert rect is not None
    vp = box.viewport()
    box_rect = QRect(vp.mapTo(card, vp.rect().topLeft()), vp.size())
    assert box_rect.contains(rect)
    assert box.verticalScrollBar().value() > 0
    # The user's caret and selection are left alone.
    caret = box.textCursor()
    assert (caret.anchor(), caret.position()) == (2, 5)


def test_short_note_returns_the_label_rect(db_session, qapp, qtbot, mock_main_window):
    card, sentence, _ = _card(db_session, mock_main_window, qtbot, notes=["short king"])
    rect = MatchLocator(card).rect(_result(sentence, "note_text"), "king", 0, 500)
    label = card.notes_panel.matching_labels("king")[0]
    assert rect == QRect(label.mapTo(card, label.rect().topLeft()), label.size())


def test_note_ordinal_selects_the_matching_note(
    db_session, qapp, qtbot, mock_main_window
):
    card, sentence, _ = _card(
        db_session, mock_main_window, qtbot, notes=["king one", "nothing", "king two"]
    )
    locator = MatchLocator(card)
    labels = card.notes_panel.matching_labels("king")
    for ordinal in (0, 1):
        rect = locator.rect(_result(sentence, "note_text"), "king", ordinal, 500)
        label = labels[ordinal]
        assert rect == QRect(label.mapTo(card, label.rect().topLeft()), label.size())


def test_tall_note_returns_the_matching_line_not_the_label(
    db_session, qapp, qtbot, mock_main_window
):
    # "Se" is also in the label prefix (the quoted token); the body hit is last.
    long_note = "filler words " * 40 + "pad Se end"
    card, sentence, _ = _card(db_session, mock_main_window, qtbot, notes=[long_note])
    label = card.notes_panel.matching_labels("Se")[0]
    label_rect = QRect(label.mapTo(card, label.rect().topLeft()), label.size())
    assert label.height() > 60
    rect = MatchLocator(card).rect(_result(sentence, "note_text"), "Se", 0, 40)
    assert rect is not None
    assert rect.height() < label.height()
    assert label_rect.contains(rect)
    # The match is in the last line, not the prefix line at the top.
    assert rect.bottom() >= label_rect.bottom() - rect.height()
    assert rect.y() > label_rect.y() + rect.height()
    # The measuring document agrees with the label's own wrapped height.
    measure = QTextEdit()
    document = measure.document()
    document.setDocumentMargin(0)
    document.setDefaultFont(label.font())
    document.setHtml(label.text())
    document.setTextWidth(label.contentsRect().width())
    assert abs(document.size().height() - label.heightForWidth(label.width())) <= 2


def test_stale_result_returns_none(db_session, qapp, qtbot, mock_main_window):
    card, sentence, _ = _card(
        db_session, mock_main_window, qtbot, notes=["king"], mode="abc"
    )
    locator = MatchLocator(card)
    assert locator.rect(_result(sentence, "oe_surface", 999999), "x", 0, 500) is None
    assert locator.rect(_result(sentence, "mode_text"), "zzz", 0, 500) is None
    assert locator.rect(_result(sentence, "note_text"), "king", 5, 500) is None
