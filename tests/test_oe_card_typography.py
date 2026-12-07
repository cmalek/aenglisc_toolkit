"""Old English line height on the sentence card (ADR 0026 D5, ADR 0027)."""

from PySide6.QtGui import QTextBlockFormat, QTextCursor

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


def test_two_line_prose_document_height_matches_fixed_pitch(make_card):
    edit = make_card().oe_text_edit
    edit.sentence.text_oe = "ǣ\nġ"
    edit.render_readonly_text()
    doc = edit.document()
    assert doc.blockCount() == 2
    assert all(_block_fmt(edit, b).lineHeightType() == FIXED for b in range(2))
    doc.setTextWidth(1000)
    assert round(doc.size().height()) == 2 * 30 + 2 * round(doc.documentMargin())


def test_card_height_fits_document_and_margins(make_card):
    edit = make_card().oe_text_edit
    edit.render_readonly_text()
    margins = edit.contentsMargins()
    expected = round(edit.document().size().height()) + margins.top() + margins.bottom()
    assert edit.height() == expected
