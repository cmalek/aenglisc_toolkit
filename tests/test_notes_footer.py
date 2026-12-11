"""Tests for NotesFooter, the rows of the Full Translation notes list (ADR 0030 D5)."""

from unittest.mock import MagicMock

import pytest
from oeapp.ui.full_translation.notes_footer import NoteRow, NotesFooter
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.notes_panel import ClickableNoteLabel
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    apply_theme,
    contrast_ratio,
    theme,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QScrollArea


def _note(text):
    note = MagicMock()
    note.note_text_md = text
    return note


def _footer(qtbot, *texts):
    footer = NotesFooter([(i + 1, _note(t)) for i, t in enumerate(texts)])
    qtbot.addWidget(footer)
    footer.resize(400, 200)
    return footer


def _row(qtbot):
    row = NoteRow(1, _note("A note"))
    qtbot.addWidget(row)
    row.resize(200, 40)
    return row


def test_rows_are_numbered_and_clickable(qapp, qtbot):
    footer = _footer(qtbot, "one", "two", "three")
    assert list(footer.note_widgets) == [1, 2, 3]
    with qtbot.waitSignal(footer.note_clicked) as blocker:
        footer.note_widgets[2].clicked.emit(2)
    assert blocker.args == [2]


def test_clicking_the_label_emits_note_clicked(qapp, qtbot):
    footer = _footer(qtbot, "one", "two")
    with qtbot.waitSignal(footer.note_clicked) as blocker:
        footer.note_widgets[2].label.clicked.emit(None)
    assert blocker.args == [2]


def test_selection_api(qapp, qtbot):
    footer = _footer(qtbot, "one", "two")
    footer.set_note_selected(1, True)
    assert footer.note_widgets[1].is_selected
    footer.set_note_selected(99, True)  # unknown number is ignored
    footer.set_note_selected(2, True)
    footer.clear_selection()
    assert not any(row.is_selected for row in footer.note_widgets.values())


def test_no_notes_label(qapp, qtbot):
    footer = _footer(qtbot)
    labels = footer.findChildren(QLabel)
    assert any("No notes" in label.text() for label in labels)
    assert footer.note_widgets == {}


def test_footer_owns_one_scroll_area(qapp, qtbot):
    footer = _footer(qtbot, "one")
    assert len(footer.findChildren(QScrollArea)) == 1


def test_search_highlights_matches_in_the_text_only(qapp, qtbot):
    footer = _footer(qtbot, "FindMe here", "nothing")
    assert footer.highlight_search("findme") == 1
    text = footer.note_widgets[1].label.text()
    assert (
        '<span style="background-color: #ffeb3b; color: black;">FindMe</span>' in text
    )
    assert "<b>" not in text
    assert footer.note_widgets[2].label.text() == "nothing"
    footer.highlight_search("")
    assert footer.note_widgets[1].label.text() == "FindMe here"


def test_current_note_is_orange_and_underlined(qapp, qtbot):
    footer = _footer(qtbot, "FindMe", "findme too")
    assert footer.highlight_search("FindMe", current_note=2) == 2
    current = footer.note_widgets[2].label.text()
    other = footer.note_widgets[1].label.text()
    assert "text-decoration: underline" in current
    assert "#ff9632" in current
    assert "text-decoration" not in other


def test_matching_note_numbers_is_case_insensitive(qapp, qtbot):
    footer = _footer(qtbot, "Alpha", "beta", "ALPHA beta")
    assert footer.matching_note_numbers("alpha") == [1, 3]
    assert footer.matching_note_numbers("") == []
    assert footer.matching_note_numbers("zzz") == []


def test_ensure_note_visible_scrolls_to_the_row(qapp, qtbot):
    footer = _footer(qtbot, *[f"note {i} " * 20 for i in range(30)])
    footer.resize(300, 120)
    footer.show()
    qtbot.wait(30)
    bar = footer.scroll_area.verticalScrollBar()
    assert bar.value() == 0
    footer.ensure_note_visible(30)
    assert bar.value() > 0
    footer.ensure_note_visible(404)  # unknown number is ignored


def test_content_height_covers_all_rows(qapp, qtbot):
    one = _footer(qtbot, "one")
    many = _footer(qtbot, *["x"] * 10)
    assert many.content_height() > one.content_height() > 0


def test_row_label_is_a_clickable_note_label_with_the_pill_number(qapp, qtbot):
    footer = _footer(qtbot, "plain text")
    label = footer.note_widgets[1].label
    assert isinstance(label, ClickableNoteLabel)
    assert label.number == 1
    assert label.text() == "plain text"


def test_each_row_paints_the_note_pill_before_its_text(qapp, qtbot):
    footer = _footer(qtbot, "one", "two")
    footer.show()
    qtbot.wait(30)
    fill = NoteBadge.colors()[0]
    for row in footer.note_widgets.values():
        assert row.label.contentsMargins().left() >= NoteBadge.MIN_WIDTH
        image = row.label.grab().toImage()
        painted = [
            y
            for y in range(image.height())
            if image.pixelColor(NoteBadge.GAP + 2, y).rgb() == fill.rgb()
        ]
        assert painted


def test_footer_pill_is_vertically_centred_in_its_row(qapp, qtbot):
    footer = _footer(qtbot, "one")
    footer.show()
    qtbot.wait(30)
    row = footer.note_widgets[1]
    fill = NoteBadge.colors()[0]
    image = row.grab().toImage()
    painted = [
        y
        for y in range(image.height())
        if image.pixelColor(NoteBadge.GAP + 2, y).rgb() == fill.rgb()
    ]
    assert painted
    centre = (painted[0] + painted[-1]) / 2
    assert abs(centre - (image.height() - 1) / 2) <= 1


def test_note_selection_uses_property(qapp, qtbot):
    row = _row(qtbot)
    row.set_selected(True)
    assert row.property("selected") == "true"
    assert row.is_selected
    assert row.styleSheet() == ""
    row.set_selected(False)
    assert not row.property("selected")
    assert row.styleSheet() == ""


def _bg(row):
    """Return the row's background pixel over the current window surface."""
    current = theme().current()
    pal = row.palette()
    pal.setColor(row.backgroundRole(), QColor(current.window))
    row.setPalette(pal)
    row.setAutoFillBackground(True)
    return row.grab().toImage().pixelColor(150, 30)


def test_selected_note_paints_the_accent_tint_and_follows_switch(qapp, qtbot):
    row = _row(qtbot)
    try:
        apply_theme("dark")
        row.show()
        unselected = _bg(row)
        row.set_selected(True)
        dark = _bg(row)
        assert dark != unselected
        assert dark != QColor(DARK_PALETTE.accent)
        apply_theme("light")
        light = _bg(row)
        assert light != dark
        assert light != QColor(LIGHT_PALETTE.accent)
        row.set_selected(False)
        assert _bg(row) != light
    finally:
        apply_theme("dark")


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_selected_note_text_contrast(qapp, qtbot, theme_name):
    row = _row(qtbot)
    try:
        apply_theme(theme_name)
        row.show()
        row.set_selected(True)
        bg = _bg(row)
        palette = DARK_PALETTE if theme_name == "dark" else LIGHT_PALETTE
        assert contrast_ratio(bg, QColor(palette.text_primary)) >= 4.5
    finally:
        apply_theme("dark")


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_selected_row_keeps_its_pill_visible(qapp, qtbot, theme_name):
    row = _row(qtbot)
    try:
        apply_theme(theme_name)
        row.show()
        row.set_selected(True)
        assert contrast_ratio(NoteBadge.colors()[0], _bg(row)) > 1.5
    finally:
        apply_theme("dark")


def test_right_click_on_the_row_padding_does_not_select(qapp, qtbot):
    row = _row(qtbot)
    row.show()
    seen = []
    row.clicked.connect(seen.append)
    QTest.mouseClick(row, Qt.MouseButton.RightButton, pos=QPoint(2, 2))
    assert seen == []
    QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert seen == [row.note_num]
