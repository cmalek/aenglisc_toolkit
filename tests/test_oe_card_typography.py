"""Old English line height on the sentence card (ADR 0026 D5, ADR 0027)."""

from PySide6.QtGui import QTextBlockFormat, QTextCharFormat, QTextCursor

FIXED = QTextBlockFormat.LineHeightTypes.FixedHeight.value


def _block_fmt(edit, block=0):
    doc_block = edit.document().findBlockByNumber(block)
    return QTextCursor(doc_block).blockFormat()


def test_prose_card_uses_23px_with_fixed_30px_lines(make_card):
    edit = make_card().oe_text_edit
    assert edit.font().pixelSize() == 23
    fmt = _block_fmt(edit)
    assert fmt.lineHeight() == 30
    assert fmt.lineHeightType() == FIXED


def test_line_height_survives_rerender_and_edit_cycle(make_card):
    card = make_card()
    edit = card.oe_text_edit
    edit.render_readonly_text()
    assert _block_fmt(edit).lineHeight() == 30
    card.enter_edit_mode()
    assert _block_fmt(edit).lineHeight() == 30
    card._on_cancel_edit_clicked()
    assert _block_fmt(edit).lineHeight() == 30


def test_verse_card_uses_21px_with_fixed_27px_lines(make_verse_card):
    edit = make_verse_card().oe_text_edit
    assert edit.font().pixelSize() == 21
    edit.render_readonly_text()
    for block in range(edit.document().blockCount()):
        fmt = _block_fmt(edit, block)
        assert fmt.lineHeight() == 27
        assert fmt.lineHeightType() == FIXED


def test_two_line_prose_document_height_includes_document_margin(make_card):
    """Height is lines plus margin; the pitch itself is asserted via block formats."""
    edit = make_card().oe_text_edit
    edit.sentence.text_oe = "ǣ\nġ"
    edit.render_readonly_text()
    doc = edit.document()
    doc.setTextWidth(1000)
    assert [_block_fmt(edit, b).lineHeightType() for b in range(2)] == [FIXED, FIXED]
    assert round(doc.size().height()) == 2 * 30 + 2 * round(doc.documentMargin())


def test_card_height_fits_document_and_margins(make_card):
    edit = make_card().oe_text_edit
    edit.render_readonly_text()
    margins = edit.contentsMargins()
    expected = round(edit.document().size().height()) + margins.top() + margins.bottom()
    assert edit.height() == expected


def _spy(edit):
    counts = {"text": 0, "contents": 0}
    edit.textChanged.connect(lambda: counts.__setitem__("text", counts["text"] + 1))
    edit.document().contentsChanged.connect(
        lambda: counts.__setitem__("contents", counts["contents"] + 1)
    )
    return counts


def test_entering_edit_mode_leaves_no_undo_step(make_card):
    card = make_card()
    edit = card.oe_text_edit
    card.enter_edit_mode()
    assert not edit.document().isUndoAvailable()
    text = edit.toPlainText()
    edit.undo()
    assert edit.toPlainText() == text
    assert _block_fmt(edit).lineHeight() == 30


def test_readonly_rerender_leaves_no_undo_step(make_card):
    edit = make_card().oe_text_edit
    edit.render_readonly_text()
    assert not edit.document().isUndoAvailable()


def test_apply_line_height_emits_no_change_signals(make_card):
    edit = make_card().oe_text_edit
    modified = edit.document().isModified()
    counts = _spy(edit)
    edit._apply_line_height()
    assert counts == {"text": 0, "contents": 0}
    assert edit.document().isModified() == modified


def test_typing_undo_still_works_after_line_height(make_card):
    card = make_card()
    edit = card.oe_text_edit
    card.enter_edit_mode()
    before = edit.toPlainText()
    edit.moveCursor(QTextCursor.MoveOperation.End)
    edit.insertPlainText("x")
    assert edit.document().isUndoAvailable()
    edit.undo()
    assert edit.toPlainText() == before
    assert _block_fmt(edit).lineHeight() == 30


def test_char_format_survives_line_height(make_card):
    edit = make_card().oe_text_edit
    cur = QTextCursor(edit.document())
    cur.setPosition(0)
    cur.setPosition(2, QTextCursor.MoveMode.KeepAnchor)
    fmt = QTextCharFormat()
    fmt.setFontUnderline(True)
    cur.mergeCharFormat(fmt)
    edit._apply_line_height()
    probe = QTextCursor(edit.document())
    probe.setPosition(1)
    assert probe.charFormat().fontUnderline()
