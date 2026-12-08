import pytest
from PySide6.QtCore import QEvent, QObject, QPoint

from oeapp.ui.highlight_layers import (
    SELECTION_STYLE,
    HighlightEntry,
    HighlightLayer,
    HighlightStyle,
)


def tint(edit, index, **kw):
    token = edit.tokens[index].id
    edit.set_layer(HighlightLayer.MODE, [HighlightEntry(token, token, HighlightStyle("pos", "N"), **kw)])


@pytest.fixture
def shown(highlight_card, qtbot):
    highlight_card.show()
    qtbot.waitExposed(highlight_card)
    return highlight_card.oe_text_edit


def test_single_line_token_has_one_piece_on_its_line(shown):
    tint(shown, 1)
    (piece,) = shown.decorations.pieces()
    block = shown.document().firstBlock()
    line = block.layout().lineAt(0)
    origin = shown.document().documentLayout().blockBoundingRect(block).topLeft()
    assert piece.rect.width() > 0
    assert piece.rect.top() == pytest.approx(origin.y() + line.y())
    assert piece.rect.height() == pytest.approx(line.height())


def test_piece_x_tracks_the_character_offset(shown):
    tint(shown, 1)
    block = shown.document().firstBlock()
    origin = shown.document().documentLayout().blockBoundingRect(block).topLeft()
    expected = origin.x() + block.layout().lineAt(0).cursorToX(3)[0]
    assert shown.decorations.pieces()[0].rect.left() == pytest.approx(expected)


def test_block_origin_is_right_inside_a_table_cell(qapp):
    from PySide6.QtGui import QTextCursor, QTextDocument

    from oeapp.ui.token_decorations import block_origin

    doc = QTextDocument()
    doc.setTextWidth(300)  # a document without a page size lays nothing out
    table = QTextCursor(doc).insertTable(3, 2)
    table.cellAt(2, 1).firstCursorPosition().insertText("cell text")
    block = table.cellAt(2, 1).firstCursorPosition().block()
    assert block.layout().position().x() == 0  # the trap: relative to the cell
    assert block_origin(doc, block) == doc.documentLayout().blockBoundingRect(block).topLeft()
    assert block_origin(doc, block).x() > 0


# The viewport is 36px narrower than the widget (margins/padding), so 45 left a
# 9px viewport that cannot hold one glyph. 80 gives a 44px viewport: "cyning"
# wraps into exactly two pieces, each narrower than the viewport.
WRAP_WIDTH = 80
WRAP_TEXT_WIDTH = WRAP_WIDTH + 1


def test_wrapped_token_draws_two_clipped_pieces(shown, qtbot):
    shown.setFixedWidth(WRAP_WIDTH)
    qtbot.waitUntil(lambda: shown.document().textWidth() <= WRAP_TEXT_WIDTH)
    tint(shown, 1)
    pieces = shown.decorations.pieces()
    assert len(pieces) >= 2
    assert len({round(p.rect.top()) for p in pieces}) == len(pieces)
    assert all(p.rect.right() <= shown.viewport().width() + 1 for p in pieces)


def test_token_ending_at_line_end_has_no_empty_piece(shown, qtbot):
    shown.setFixedWidth(WRAP_WIDTH)
    qtbot.waitUntil(lambda: shown.document().textWidth() <= WRAP_TEXT_WIDTH)
    tint(shown, 0)
    assert all(p.rect.width() > 0 for p in shown.decorations.pieces())


def test_pieces_are_cached_until_invalidated(shown):
    tint(shown, 1)
    first = shown.decorations.pieces()
    assert shown.decorations.pieces() is first
    shown.decorations.invalidate()
    assert shown.decorations.pieces() is not first


def test_stale_ids_and_edit_mode_yield_no_pieces(shown):
    shown.set_layer(HighlightLayer.MODE, [HighlightEntry(10**9, 10**9, HighlightStyle("pos", "N"))])
    assert shown.decorations.pieces() == []
    tint(shown, 1)
    shown.in_edit_mode = True
    assert shown.decorations.pieces() == []


def test_label_at_uses_viewport_coordinates(shown):
    tint(shown, 1)
    rect = shown.decorations.pieces()[0].rect
    assert shown.decorations.label_at(QPoint(int(rect.center().x()), int(rect.center().y()))) == "Noun"
    assert shown.decorations.label_at(QPoint(int(rect.right()) + 40, int(rect.center().y()))) == ""


def pixels(edit):
    return edit.viewport().grab().toImage()


def piece_bottom_pixel(edit, piece, dy=1):
    x = int(piece.rect.center().x() - edit.horizontalScrollBar().value())
    y = int(piece.rect.bottom() - dy - edit.verticalScrollBar().value())
    return pixels(edit).pixelColor(x, y)


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_tint_underline_is_painted_over_glyph_layer(shown, theme_name, use_theme):
    from oeapp.ui.theming import theme

    use_theme(theme_name)
    tint(shown, 1)
    piece = shown.decorations.pieces()[0]
    expected = theme().current().category_color("pos", "N")
    got = piece_bottom_pixel(shown, piece)
    assert (got.red(), got.green(), got.blue()) == pytest.approx(expected.getRgb()[:3], abs=2)


def test_low_confidence_draws_dashes_not_a_solid_line(shown):
    tint(shown, 1, low_confidence=True)
    piece = shown.decorations.pieces()[0]
    img = pixels(shown)
    y = int(piece.rect.bottom() - 1.5)
    row = [
        img.pixelColor(x, y).name()
        for x in range(int(piece.rect.left()) + 2, int(piece.rect.right()) - 2)
    ]
    assert len(set(row)) > 1


def test_edit_mode_paints_no_decorations(shown):
    tint(shown, 1)
    shown.in_edit_mode = True
    shown.viewport().repaint()  # must not raise
    assert shown.decorations.pieces() == []


def test_flipping_edit_mode_invalidates_cached_pieces(shown):
    tint(shown, 1)
    assert shown.decorations.pieces()
    shown.in_edit_mode = True
    assert shown.decorations.pieces() == []
    shown.in_edit_mode = False
    tint(shown, 1)
    assert shown.decorations.pieces()
    shown.in_edit_mode = True
    assert shown.decorations.pieces() == []


def test_resize_and_theme_change_invalidate_cache(shown):
    from oeapp.ui.theming import theme

    tint(shown, 1)
    first = shown.decorations.pieces()
    shown.resize(shown.width() + 20, shown.height())
    assert shown.decorations.pieces() is not first
    second = shown.decorations.pieces()
    shown.on_theme_changed(theme().current())
    assert shown.decorations.pieces() is not second


def test_hover_tooltip_names_the_category(shown, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent

    seen = []
    monkeypatch.setattr(
        "oeapp.ui.oe_text_edit.QToolTip.showText",
        lambda pos, text, widget=None: seen.append(text),
    )
    tint(shown, 1)
    c = shown.decorations.pieces()[0].rect.center().toPoint()
    shown.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, c, shown.viewport().mapToGlobal(c)))
    assert seen == ["Noun"]
    tint(shown, 1, low_confidence=True)
    shown.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, c, shown.viewport().mapToGlobal(c)))
    assert seen[-1] == "Noun (low confidence)"


def piece_band_has(edit, piece, wanted):
    """Whether a pixel of the 3 px band at the piece's left edge (mid height) is wanted."""
    image = pixels(edit)
    y = int(piece.rect.center().y() - edit.verticalScrollBar().value())
    x0 = int(piece.rect.left() - edit.horizontalScrollBar().value())
    return any(image.pixelColor(x, y).rgb() in wanted for x in range(x0 - 1, x0 + 3))


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_ring_and_current_match_are_both_drawn_and_distinguishable(shown, theme_name, use_theme):
    from oeapp.ui.highlight_layers import CURRENT_SEARCH_STYLE, SELECTION_STYLE, HighlightRole
    from oeapp.ui.mixins import AnnotationLookupsMixin
    from oeapp.ui.theming import contrast_ratio, theme

    use_theme(theme_name)
    token = shown.tokens[1].id
    shown.set_layer(HighlightLayer.SPAN, [HighlightEntry(token, token, SELECTION_STYLE)])
    shown.set_layer(HighlightLayer.SEARCH, [HighlightEntry(token, token, CURRENT_SEARCH_STYLE)])
    selection = shown.extraSelections()[-1]
    assert selection.format.fontUnderline()
    assert selection.format.background().color().rgb() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR.rgb()
    (piece,) = [p for p in shown.decorations.pieces() if p.run.style.role is HighlightRole.RING]
    assert piece.run.over_current_match
    ring, halo = shown.decorations.ring_colors(theme().current())
    assert piece_band_has(shown, piece, {halo.rgb(), ring.rgb()})
    orange = AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
    assert contrast_ratio(halo, orange) >= 4.5
    assert contrast_ratio(ring, halo) >= 3.0


class PaintRecorder(QObject):
    """Count Paint events reaching a viewport."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            self.count += 1
        return False


def paints_after(edit, qtbot, action):
    """Run action and return how many paint events followed it."""
    recorder = PaintRecorder()
    edit.viewport().installEventFilter(recorder)
    qtbot.wait(100)
    recorder.count = 0
    action()
    qtbot.wait(200)
    edit.viewport().removeEventFilter(recorder)
    return recorder.count


def test_moving_the_ring_repaints_the_viewport(shown, qtbot):
    first, third = shown.tokens[0].id, shown.tokens[2].id
    shown.set_layer(HighlightLayer.SPAN, [HighlightEntry(first, first, SELECTION_STYLE)])

    count = paints_after(
        shown,
        qtbot,
        lambda: shown.set_layer(
            HighlightLayer.SPAN, [HighlightEntry(third, third, SELECTION_STYLE)]
        ),
    )

    assert count > 0


def test_clearing_low_confidence_tints_repaints_the_viewport(shown, qtbot):
    tint(shown, 1, low_confidence=True)

    count = paints_after(
        shown, qtbot, lambda: shown.set_layer(HighlightLayer.MODE, [])
    )

    assert count > 0
