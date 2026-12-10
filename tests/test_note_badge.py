"""Note markers are readable pills in the text and in the notes list (ADR 0029)."""

import pytest
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtGui import QColor, QFontMetricsF

NBSP = chr(0xA0)


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    yield
    apply_theme("dark")


def test_pill_spec():
    assert (NoteBadge.HEIGHT, NoteBadge.MIN_WIDTH, NoteBadge.PADDING) == (16, 16, 3)
    assert NoteBadge.GAP == 2
    font = NoteBadge.font()
    assert font.pixelSize() == 11
    assert font.bold()
    assert NoteBadge.width_for("1") == 16
    wide = NoteBadge.width_for("99")
    assert wide == QFontMetricsF(font).horizontalAdvance("99") + 6
    assert wide > 16


def test_gap_text_holds_the_number_and_is_wide_enough():
    for label in ("1", "12", "1,2"):
        text = NoteBadge.gap_text(label)
        assert text.strip(NBSP) == label
        width = QFontMetricsF(NoteBadge.font()).horizontalAdvance(text)
        assert width >= NoteBadge.width_for(label) + NoteBadge.GAP


@pytest.mark.parametrize(
    ("theme_name", "palette"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_colors_come_from_the_palette(qapp, theme_name, palette):
    apply_theme(theme_name)
    fill, ink = NoteBadge.colors()
    assert fill == QColor(palette.accent)
    assert ink == QColor(palette.on_accent)


def _pill_rows(edit):
    start, _end, label = edit.note_badges[0]
    cursor = edit.textCursor()
    cursor.setPosition(start)
    left = edit.cursorRect(cursor)
    image = edit.viewport().grab().toImage()
    fill = NoteBadge.colors()[0]
    # A column just inside the pill's left end, where there is no number.
    column = int(left.left() + NoteBadge.GAP + 2)
    rows = [
        y
        for y in range(image.height())
        if image.pixelColor(column, y).rgb() == fill.rgb()
    ]
    return left, rows, label


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_the_pill_is_painted_about_16_px_high_level_with_the_line(
    make_card_with_notes, qtbot, theme_name
):
    apply_theme(theme_name)
    card = make_card_with_notes()
    card.resize(560, 220)
    card.show()
    edit = card.oe_text_edit
    edit.render_readonly_text()
    qtbot.wait(30)
    assert [label for _s, _e, label in edit.note_badges] == ["1,2"]
    left, rows, _label = _pill_rows(edit)
    assert rows, "pill not painted"
    assert 8 <= len(rows) <= NoteBadge.HEIGHT
    assert left.top() - 6 <= rows[0]
    assert rows[-1] <= left.top() + left.height()


def test_notes_do_not_change_the_line_height(make_card_with_notes):
    card = make_card_with_notes(text="Se cyning cōm. Hē wæs gōd.")
    card.resize(560, 220)
    card.show()
    edit = card.oe_text_edit
    edit.render_readonly_text()
    assert edit.note_badges
    # Every line keeps the fixed pitch, with the pill's 11 px text inside it.
    pitches = set()
    block = edit.document().begin()
    while block.isValid():
        layout = block.layout()
        pitches |= {round(layout.lineAt(i).height()) for i in range(layout.lineCount())}
        block = block.next()
    assert len(pitches) == 1


def test_the_number_stays_in_the_copied_text(make_card_with_notes):
    card = make_card_with_notes()
    card.oe_text_edit.render_readonly_text()
    assert "1,2" in card.oe_text_edit.toPlainText()


def test_no_pill_while_editing(make_card_with_notes):
    card = make_card_with_notes()
    card.show()
    card.oe_text_edit.render_readonly_text()
    card.oe_text_edit.in_edit_mode = True
    image = card.oe_text_edit.viewport().grab().toImage()
    fill = NoteBadge.colors()[0]
    assert not any(
        image.pixelColor(x, y).rgb() == fill.rgb()
        for x in range(0, image.width(), 2)
        for y in range(0, image.height(), 2)
    )


def test_notes_list_labels_carry_a_painted_pill(make_card_with_notes, qtbot):
    card = make_card_with_notes()
    card.show()
    qtbot.wait(30)
    labels = card.notes_panel.note_labels
    assert [label.number for label in labels] == [1, 2]
    fill = NoteBadge.colors()[0]
    for label in labels:
        assert label.contentsMargins().left() >= NoteBadge.MIN_WIDTH
        image = label.grab().toImage()
        painted = [
            y
            for y in range(image.height())
            if image.pixelColor(NoteBadge.GAP + 2, y).rgb() == fill.rgb()
        ]
        assert painted, "no pill in the notes list"


def test_gap_format_is_the_pill_font_transparent_with_properties(qapp):
    fmt = NoteBadge.gap_format({1234: 7})
    assert fmt.font().pixelSize() == NoteBadge.FONT_PIXELS
    assert fmt.font().bold()
    assert fmt.foreground().color().alpha() == 0
    assert fmt.property(1234) == 7
    assert NoteBadge.gap_format().foreground().color().alpha() == 0


def test_pill_rect_equals_the_painted_pill(make_card_with_notes, qtbot):
    card = make_card_with_notes()
    card.resize(560, 220)
    card.show()
    edit = card.oe_text_edit
    edit.render_readonly_text()
    qtbot.wait(30)
    start, end, label = edit.note_badges[0]
    box = NoteBadge.pill_rect(edit, start, end, label)
    assert box is not None
    assert box.width() == NoteBadge.width_for(label)
    assert box.height() == NoteBadge.HEIGHT
    _left, rows, _label = _pill_rows(edit)
    assert rows
    assert box.top() - 1 <= rows[0] <= rows[-1] <= box.bottom() + 1
