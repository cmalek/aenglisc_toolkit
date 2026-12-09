"""Tests for :class:`oeapp.ui.wrapped_line_edit.WrappedLineEdit` (ADR 0029 D6)."""

from unittest.mock import patch

import pytest
from oeapp.ui.annotation_form_state import AnnotationFormState
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.wrapped_line_edit import (
    MAX_LINES,
    MIN_LINES,
    WrappedLineEdit,
    collapse_line_breaks,
)
from PySide6.QtCore import QMimeData, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from tests.conftest import create_test_project, create_test_sentence


def _height_for(edit: WrappedLineEdit, lines: int) -> int:
    """Return the expected height of ``edit`` showing ``lines`` lines."""
    margin = int(edit.document().documentMargin())
    return lines * edit.fontMetrics().lineSpacing() + 2 * edit.frameWidth() + 2 * margin


def _mime(text: str) -> QMimeData:
    """Return mime data carrying ``text`` as plain text."""
    data = QMimeData()
    data.setText(text)
    return data


@pytest.fixture
def edit(qtbot) -> WrappedLineEdit:
    """A bare wrapped line edit."""
    widget = WrappedLineEdit()
    qtbot.addWidget(widget)
    return widget


@pytest.fixture
def token(db_session):
    """A token to annotate."""
    project = create_test_project(db_session, name="Wrapped Edit Project")
    sentence = create_test_sentence(db_session, project_id=project.id, text="Se cyning")
    return sentence.tokens[1]


@pytest.fixture
def modal(qtbot, token) -> AnnotationModal:
    """An annotation modal for ``token``."""
    dialog = AnnotationModal(token=token)
    qtbot.addWidget(dialog)
    return dialog


def test_collapse_line_breaks_handles_crlf_blank_lines_and_unicode_separators():
    assert collapse_line_breaks("a\r\nb\n\nc d") == "a b c d"
    assert collapse_line_breaks("a\u2028b") == "a b"
    assert collapse_line_breaks("a \u2029  b") == "a b"
    assert collapse_line_breaks("one  two") == "one  two"


def test_return_and_keypad_enter_do_not_insert_a_newline(edit):
    edit.show()
    edit.setFocus()
    QTest.keyClicks(edit, "time")
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        for modifier in (
            Qt.KeyboardModifier.NoModifier,
            Qt.KeyboardModifier.ShiftModifier,
            Qt.KeyboardModifier.ControlModifier,
        ):
            try:
                QTest.keyClick(edit, key, modifier)
            finally:
                QTest.keyRelease(edit, Qt.Key.Key_Shift)
                QTest.keyRelease(edit, Qt.Key.Key_Control)
    assert edit.toPlainText() == "time"
    assert edit.document().blockCount() == 1


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_return_and_keypad_enter_apply_exactly_once(qtbot, token, key):
    """Review Focus 3: one save per key press, even with the Enter shortcut."""
    original_save = AnnotationModal.save
    calls: list[AnnotationModal] = []

    def counting_save(self: AnnotationModal) -> None:
        calls.append(self)
        original_save(self)

    with patch.object(AnnotationModal, "save", counting_save):
        modal = AnnotationModal(token=token)
        qtbot.addWidget(modal)
        applied: list[object] = []
        modal.annotation_applied.connect(applied.append)
        modal.show()
        modal.activateWindow()
        modal.modern_english_edit.setFocus()
        qtbot.waitUntil(modal.modern_english_edit.hasFocus)
        modal.modern_english_edit.setPlainText("time, season")
        with qtbot.waitSignal(modal.annotation_applied, timeout=1000):
            QTest.keyClick(modal.modern_english_edit, key)
        QApplication.processEvents()

    assert len(calls) == 1
    assert len(applied) == 1
    assert modal.annotation.modern_english_meaning == "time, season"


def test_shift_return_does_not_apply(modal):
    applied: list[object] = []
    modal.annotation_applied.connect(applied.append)
    modal.show()
    modal.modern_english_edit.setFocus()
    try:
        QTest.keyClick(
            modal.modern_english_edit,
            Qt.Key.Key_Return,
            Qt.KeyboardModifier.ShiftModifier,
        )
    finally:
        QTest.keyRelease(modal.modern_english_edit, Qt.Key.Key_Shift)
    QApplication.processEvents()
    assert applied == []
    assert "\n" not in modal.modern_english_edit.toPlainText()


def test_pasted_newlines_collapse_to_single_spaces(edit):
    edit.insertFromMimeData(_mime("a\r\nb\n\nc d"))
    assert edit.toPlainText() == "a b c d"


def test_pasted_unicode_line_separator_collapses(edit):
    edit.insertFromMimeData(_mime("sea\u2028water"))
    assert edit.toPlainText() == "sea water"


def test_set_plain_text_collapses_loaded_newlines(edit):
    edit.setPlainText("time,\r\n\nseason\u2028tide")
    assert edit.toPlainText() == "time, season tide"
    assert edit.document().blockCount() == 1


def test_tab_moves_focus_and_inserts_no_tab(qtbot):
    host = QWidget()
    qtbot.addWidget(host)
    layout = QVBoxLayout(host)
    edit = WrappedLineEdit(host)
    after = QLineEdit(host)
    layout.addWidget(edit)
    layout.addWidget(after)
    host.show()
    host.activateWindow()
    edit.setFocus()
    qtbot.waitUntil(edit.hasFocus)
    QTest.keyClick(edit, Qt.Key.Key_Tab)
    qtbot.waitUntil(after.hasFocus)
    assert "\t" not in edit.toPlainText()
    assert edit.tabChangesFocus()


def test_wraps_and_grows_to_the_cap_then_scrolls(qtbot, edit):
    edit.resize(200, 10)
    edit.show()
    edit.setPlainText("word " * 400)
    capped_height = _height_for(edit, MAX_LINES)
    qtbot.waitUntil(lambda: edit.height() == capped_height)
    assert edit.lineWrapMode() == WrappedLineEdit.LineWrapMode.WidgetWidth
    qtbot.waitUntil(edit.verticalScrollBar().isVisible)


def test_grows_between_the_floor_and_the_cap(qtbot, edit):
    edit.resize(200, 10)
    edit.show()
    edit.setPlainText("word " * 60)
    qtbot.waitUntil(lambda: edit.height() > _height_for(edit, MIN_LINES))
    assert edit.height() <= _height_for(edit, MAX_LINES)


def test_default_height_is_four_lines(edit):
    assert MIN_LINES == 4  # noqa: PLR2004
    assert edit.height() == _height_for(edit, MIN_LINES)
    edit.setPlainText("time")
    assert edit.height() == _height_for(edit, MIN_LINES)


def test_widening_the_edit_shrinks_its_height(qtbot, edit):
    edit.resize(200, 10)
    edit.show()
    edit.setPlainText("word " * 60)
    tall = edit.height()
    assert tall > _height_for(edit, MIN_LINES)
    edit.resize(600, edit.height())
    qtbot.waitUntil(lambda: edit.height() < tall)


def test_modal_root_definition_is_a_wrapped_line_edit(modal):
    assert isinstance(modal.modern_english_edit, WrappedLineEdit)
    assert modal.modern_english_edit.placeholderText() == "e.g., time, season"


def test_form_state_reads_stripped_plain_text_and_none_when_blank(modal):
    modal.modern_english_edit.setPlainText("  time, season  ")
    state = AnnotationFormState.from_modal(modal)
    assert state.modern_english_meaning == "time, season"

    modal.modern_english_edit.setPlainText("   ")
    assert AnnotationFormState.from_modal(modal).modern_english_meaning is None

    modal.modern_english_edit.clear()
    state.apply_metadata_to_modal(modal)
    assert modal.modern_english_edit.toPlainText() == "time, season"


def test_summary_text_includes_root_definition_from_plain_text(modal):
    modal.modern_english_edit.setPlainText("  time, season  ")
    summary = modal.summary_text()
    assert "Root definition: time, season" in summary.splitlines()
    assert "Definition of root word" not in summary
