"""Tests for the undo-safe proportional line-height helper (ADR 0035 D3)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextBlockFormat, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTextEdit

from oeapp.ui.line_height import apply_line_height

_PROPORTIONAL = QTextBlockFormat.LineHeightTypes.ProportionalHeight.value


def _make_edit(qtbot, text: str | None = None) -> QTextEdit:
    """Build a shown 300 px wide plain-text QTextEdit."""
    edit = QTextEdit()
    edit.setAcceptRichText(False)
    edit.resize(300, 200)
    qtbot.addWidget(edit)
    if text is not None:
        edit.setPlainText(text)
    edit.show()
    qtbot.waitActive(edit)
    return edit


def _blocks(doc: QTextDocument):
    block = doc.begin()
    while block.isValid():
        yield block
        block = block.next()


def _assert_all_formatted(edit: QTextEdit, factor: float = 1.5) -> None:
    for block in _blocks(edit.document()):
        fmt = block.blockFormat()
        assert fmt.lineHeight() == factor * 100
        assert fmt.lineHeightType() == _PROPORTIONAL


def test_set_plain_text_gets_proportional_height(qtbot):
    """setPlainText after apply gives every block 150% height."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    edit.setPlainText("a\nb")
    _assert_all_formatted(edit)

    plain = _make_edit(qtbot, "a\nb")
    layout, plain_layout = (
        edit.document().documentLayout(),
        plain.document().documentLayout(),
    )
    doc, plain_doc = edit.document(), plain.document()
    spacing = (
        layout.blockBoundingRect(doc.findBlockByNumber(1)).top()
        - layout.blockBoundingRect(doc.findBlockByNumber(0)).top()
    )
    plain_spacing = (
        plain_layout.blockBoundingRect(plain_doc.findBlockByNumber(1)).top()
        - plain_layout.blockBoundingRect(plain_doc.findBlockByNumber(0)).top()
    )
    assert spacing >= 1.4 * plain_spacing


def test_typing_new_block_gets_height(qtbot):
    """A block created by typing Enter is formatted."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    QTest.keyClicks(edit, "x")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    QTest.keyClicks(edit, "y")
    assert edit.document().blockCount() == 2
    _assert_all_formatted(edit)


def test_paste_multiline_formats_all_new_blocks(qtbot):
    """A multi-line insert formats every new block."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    edit.insertPlainText("1\n2\n3\n4")
    assert edit.document().blockCount() == 4
    _assert_all_formatted(edit)


def test_undo_redo_survive_multiline_paste(qtbot):
    """Undo and redo work after a multi-line paste."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    QTest.keyClicks(edit, "a")
    edit.insertPlainText("1\n2\n3")
    assert edit.toPlainText() == "a1\n2\n3"
    edit.undo()
    assert edit.toPlainText() == "a"
    edit.redo()
    assert edit.toPlainText() == "a1\n2\n3"
    edit.undo()
    assert edit.toPlainText() == "a"


def test_only_changed_blocks_are_touched(qtbot):
    """Typing one character adds one undo step and one revision."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    edit.setPlainText("\n".join(str(i) for i in range(50)))
    doc = edit.document()
    steps, revision = doc.availableUndoSteps(), doc.revision()
    QTest.keyClicks(edit, "x")
    assert doc.availableUndoSteps() == steps + 1
    assert doc.revision() == revision + 1


def test_no_undo_step_after_apply(qtbot):
    """The initial formatting pass leaves no undo step or modified flag."""
    edit = _make_edit(qtbot, "one\ntwo\nthree")
    apply_line_height(edit, 1.5)
    doc = edit.document()
    assert doc.availableUndoSteps() == 0
    assert not doc.isModified()
    _assert_all_formatted(edit)


def test_enter_in_empty_edit_inserts_newline(qtbot):
    """Qt drops the first Enter in an empty, block-formatted document."""
    edit = QTextEdit()
    edit.setAcceptRichText(False)
    apply_line_height(edit, 1.5)
    qtbot.addWidget(edit)
    edit.show()
    qtbot.waitActive(edit)
    edit.setFocus()
    QTest.keyClick(edit, Qt.Key.Key_Return)
    assert edit.toPlainText() == "\n"
    assert edit.document().blockCount() == 2


# Undo and redo in an initially empty edit (final review, Critical 1) ----------


def _empty_edit(qtbot) -> QTextEdit:
    """Build an empty edit with the helper applied, focused for typing."""
    edit = _make_edit(qtbot)
    apply_line_height(edit, 1.5)
    edit.setFocus()
    return edit


def test_empty_edit_type_undo_redo(qtbot):
    """Typing into an empty edit undoes to empty in one step and redoes."""
    edit = _empty_edit(qtbot)
    QTest.keyClicks(edit, "hello")
    _assert_all_formatted(edit)
    edit.undo()
    assert edit.toPlainText() == ""
    assert edit.document().isRedoAvailable()
    edit.redo()
    assert edit.toPlainText() == "hello"
    _assert_all_formatted(edit)


def test_empty_edit_paste_undo_redo(qtbot):
    """A multi-line paste into an empty edit undoes and redoes, formatted."""
    edit = _empty_edit(qtbot)
    edit.insertPlainText("1\n2\n3")
    _assert_all_formatted(edit)
    edit.undo()
    assert edit.toPlainText() == ""
    edit.redo()
    assert edit.toPlainText() == "1\n2\n3"
    assert edit.document().blockCount() == 3
    _assert_all_formatted(edit)


def test_empty_edit_one_undo_step_per_typing_run(qtbot):
    """Typing into an empty edit adds no extra undo steps for the format."""
    edit = _empty_edit(qtbot)
    doc = edit.document()
    for char in "abc":
        QTest.keyClicks(edit, char)
        assert doc.availableUndoSteps() == 1


def test_enter_twice_makes_blank_line(qtbot):
    """Enter on an empty formatted line inserts a newline, not a format reset."""
    edit = _empty_edit(qtbot)
    QTest.keyClicks(edit, "x")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    QTest.keyClick(edit, Qt.Key.Key_Return)
    QTest.keyClicks(edit, "y")
    assert edit.toPlainText() == "x\n\ny"
    _assert_all_formatted(edit)


def test_enter_in_empty_edit_keeps_height(qtbot):
    """Enter in an empty edit adds a formatted line; undo restores one."""
    edit = _empty_edit(qtbot)
    QTest.keyClick(edit, Qt.Key.Key_Return)
    assert edit.toPlainText() == "\n"
    _assert_all_formatted(edit)
    edit.undo()
    assert edit.toPlainText() == ""
    edit.redo()
    assert edit.toPlainText() == "\n"
