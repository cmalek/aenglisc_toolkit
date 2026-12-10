"""The whole card is outlined while it is being edited (ADR 0029)."""

import pytest
from oeapp.ui.card_active_outline import CardActiveOutline
from oeapp.ui.edit_outline_flash import EditOutlineFlash
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFocusEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def _restore_theme(qapp):
    yield
    apply_theme("dark")


@pytest.fixture
def card(make_card, qtbot):
    card = make_card()
    card.resize(500, 300)
    card.show()
    qtbot.wait(20)
    return card


def _focus(widget, *, gain):
    kind = QFocusEvent.Type.FocusIn if gain else QFocusEvent.Type.FocusOut
    QApplication.sendEvent(widget, QFocusEvent(kind, Qt.FocusReason.TabFocusReason))


def _edge(card):
    image = card.grab().toImage()
    return image.pixelColor(card.width() // 2, 0)


def test_palette_roles_are_distinct_from_the_strong_accent():
    assert DARK_PALETTE.card_active_outline == "#867863"
    assert LIGHT_PALETTE.card_active_outline == "#6b5237"
    for pal in (DARK_PALETTE, LIGHT_PALETTE):
        assert pal.card_active_outline != pal.accent


def test_no_outline_at_rest(card):
    assert isinstance(card.outline, CardActiveOutline)
    assert not card.outline.is_active
    assert not card.outline.isVisible()


def test_outline_follows_old_english_edit_mode(card):
    card.oe_text_edit.in_edit_mode = True
    assert card.outline.is_active
    assert card.outline.isVisible()
    card.oe_text_edit.in_edit_mode = False
    assert not card.outline.isVisible()


def test_outline_follows_modern_english_focus(card):
    _focus(card.translation_edit, gain=True)
    assert card.outline.isVisible()
    _focus(card.translation_edit, gain=False)
    assert not card.outline.isVisible()


def test_outline_stays_while_either_editor_is_active(card):
    card.oe_text_edit.in_edit_mode = True
    _focus(card.translation_edit, gain=True)
    _focus(card.translation_edit, gain=False)
    assert card.outline.isVisible()


@pytest.mark.parametrize(
    ("theme", "pal"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_outline_paints_the_theme_color_and_follows_a_switch(card, theme, pal):
    apply_theme("dark" if theme == "light" else "light")
    _focus(card.translation_edit, gain=True)
    apply_theme(theme)
    assert _edge(card) == QColor(pal.card_active_outline)
    _focus(card.translation_edit, gain=False)
    assert _edge(card) != QColor(pal.card_active_outline)


def test_guard_flash_stays_above_the_outline(card):
    card.oe_text_edit.in_edit_mode = True
    flash = EditOutlineFlash.play(card)
    children = card.children()
    assert children.index(flash) > children.index(card.outline)
    assert flash.isVisible()


def test_outline_persists_while_a_popup_holds_focus(card):
    _focus(card.translation_edit, gain=True)
    QApplication.sendEvent(
        card.translation_edit,
        QFocusEvent(QFocusEvent.Type.FocusOut, Qt.FocusReason.PopupFocusReason),
    )
    assert card.outline.is_active
    assert card.outline.isVisible()
    _focus(card.translation_edit, gain=False)
    assert not card.outline.isVisible()


@pytest.mark.parametrize(
    ("pal", "old"), [(DARK_PALETTE, "#9c7d4d"), (LIGHT_PALETTE, "#8a5418")]
)
def test_outline_is_the_old_color_desaturated_to_45_percent_of_the_original(pal, old):
    def saturation(hex_):
        return QColor(hex_).hslSaturationF()

    ratio = saturation(pal.card_active_outline) / saturation(old)
    assert ratio == pytest.approx(0.45, abs=0.02)


@pytest.mark.parametrize(
    ("name", "pal"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_card_outline_is_visibly_not_the_text_box_accent_outline(name, pal):
    apply_theme(name)
    outline, accent = QColor(pal.card_active_outline), QColor(pal.accent)
    distance = sum(
        abs(a - b)
        for a, b in zip(outline.getRgb()[:3], accent.getRgb()[:3], strict=True)
    )
    assert distance >= 100


def test_card_padding_is_20_16_20_18_left_top_right_bottom_and_clears_the_outline(card):
    margins = card.layout().contentsMargins()
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
        20,
        16,
        20,
        18,
    )
    assert min(20, 16, 18) > CardActiveOutline.WIDTH
    assert card.header.geometry().top() >= 16
    assert card.header.geometry().left() >= 20
    last = card.layout().itemAt(card.layout().count() - 1).geometry()
    assert last.bottom() <= card.height() - 18


def test_clicking_the_read_only_old_english_text_outlines_the_card(card):
    _focus(card.oe_text_edit, gain=True)
    assert card.outline.isVisible()
    _focus(card.oe_text_edit, gain=False)
    assert not card.outline.isVisible()


def test_the_dialog_taking_focus_does_not_drop_the_outline(card):
    _focus(card.oe_text_edit, gain=True)
    QApplication.sendEvent(
        card.oe_text_edit,
        QFocusEvent(QFocusEvent.Type.FocusOut, Qt.FocusReason.ActiveWindowFocusReason),
    )
    assert card.outline.isVisible()


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_mark_as_and_highlight_pills_are_the_same_height(card, qtbot, theme_name):
    from oeapp.ui.highlight_control import HighlightControl

    apply_theme(theme_name)
    card.header.apply(
        selected=True,
        editing=False,
        pill_label="Chapter heading",
        add_note_enabled=True,
        table_open=False,
    )
    qtbot.wait(20)
    pill = card.header.pill_button
    highlight = card.findChild(HighlightControl)
    assert pill.isVisible()
    assert highlight is not None
    assert highlight.isVisible()
    assert pill.height() == highlight.height()


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_note_markers_are_small_painted_badges(make_card_with_notes, qtbot, theme_name):
    apply_theme(theme_name)
    palette = DARK_PALETTE if theme_name == "dark" else LIGHT_PALETTE
    card = make_card_with_notes()
    card.resize(560, 220)
    card.show()
    edit = card.oe_text_edit
    edit.render_readonly_text()
    qtbot.wait(30)
    assert [label for _s, _e, label in edit.note_badges] == ["1,2"]
    start, end, _label = edit.note_badges[0]
    cursor = edit.textCursor()
    cursor.setPosition(start)
    left = edit.cursorRect(cursor)
    cursor.setPosition(end)
    right = edit.cursorRect(cursor)
    image = edit.viewport().grab().toImage()
    fill = QColor(palette.positive)
    # Painted somewhere in the gap, but not down the whole line height.
    column = (left.left() + right.left()) // 2
    painted = [
        y
        for y in range(left.top(), left.top() + left.height())
        if image.pixelColor(column, y) == fill
    ]
    assert painted, "badge not painted"
    assert len(painted) < left.height() * 0.75


def test_note_badges_are_not_painted_while_editing(make_card_with_notes):
    card = make_card_with_notes()
    card.show()
    card.oe_text_edit.render_readonly_text()
    assert card.oe_text_edit.note_badges
    card.oe_text_edit.in_edit_mode = True
    image = card.oe_text_edit.viewport().grab().toImage()
    fill = QColor(DARK_PALETTE.positive)
    assert not any(
        image.pixelColor(x, y) == fill
        for x in range(0, image.width(), 2)
        for y in range(0, image.height(), 2)
    )
