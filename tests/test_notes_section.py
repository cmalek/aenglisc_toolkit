"""Tests for NotesBar and NotesSection, the collapsible Notes section (ADR 0030 D5)."""

from unittest.mock import MagicMock

from oeapp.ui.full_translation.constants import (
    NOTES_BAR_HEIGHT_PX,
    NOTES_FOOTER_MAX_HEIGHT_PX,
)
from oeapp.ui.full_translation.notes_footer import NotesFooter
from oeapp.ui.full_translation.notes_section import SETTINGS_KEY, NotesSection
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolButton


def _note(text):
    note = MagicMock()
    note.note_text_md = text
    return note


def _settings(tmp_path, name="s.ini"):
    return QSettings(str(tmp_path / name), QSettings.Format.IniFormat)


def _section(qtbot, tmp_path, count=3, settings=None, show=True):
    footer = NotesFooter([(i + 1, _note(f"Note text {i + 1}")) for i in range(count)])
    section = NotesSection(footer, settings or _settings(tmp_path))
    qtbot.addWidget(section)
    section.resize(600, section.height())
    if show:
        section.show()
        qtbot.waitExposed(section)
    return section


def _wait_idle(qtbot, section):
    qtbot.waitUntil(
        lambda: section._animation.state() != section._animation.State.Running
    )


def test_section_is_collapsed_by_default_and_shows_only_the_bar(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    assert section.height() == NOTES_BAR_HEIGHT_PX
    assert section.footer.isHidden()
    assert not section.bar.isChecked()
    assert not section.is_expanded()


def test_clicking_the_bar_expands_and_clicking_again_collapses(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    seen = []
    section.expanded_changed.connect(seen.append)
    QTest.mouseClick(section.bar, Qt.MouseButton.LeftButton)
    _wait_idle(qtbot, section)
    assert section.is_expanded()
    assert section.bar.isChecked()
    assert not section.footer.isHidden()
    QTest.mouseClick(section.bar, Qt.MouseButton.LeftButton)
    _wait_idle(qtbot, section)
    assert not section.is_expanded()
    assert section.footer.isHidden()
    assert seen == [True, False]


def test_toolbar_button_and_bar_stay_in_sync(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    button = QToolButton()
    qtbot.addWidget(button)
    button.setCheckable(True)
    button.toggled.connect(section.set_expanded)
    section.expanded_changed.connect(button.setChecked)
    seen = []
    section.expanded_changed.connect(seen.append)
    button.click()
    assert section.is_expanded()
    assert section.bar.isChecked()
    section.bar.click()
    assert not section.is_expanded()
    assert not button.isChecked()
    assert seen == [True, False]


def test_expanded_height_is_capped_and_the_rows_scroll_inside(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path, count=30)
    section.set_expanded(True, animate=False)
    section.footer.scroll_area.verticalScrollBar()  # touch
    assert section.height() == NOTES_FOOTER_MAX_HEIGHT_PX
    assert section.footer.scroll_area.verticalScrollBar().maximum() > 0
    assert section.bar.y() == 0
    assert section.bar.height() == NOTES_BAR_HEIGHT_PX


def test_expanded_height_fits_content_when_there_are_few_notes(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path, count=1)
    section.set_expanded(True, animate=False)
    expected = NOTES_BAR_HEIGHT_PX + section.footer.content_height()
    assert expected < NOTES_FOOTER_MAX_HEIGHT_PX
    assert section.height() == expected


def test_toggle_animates_the_height_and_the_end_state_is_exact(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    section.toggle()
    assert section._animation.state() == section._animation.State.Running
    _wait_idle(qtbot, section)
    assert section.height() == section._target(True)
    section.set_expanded(False, animate=False)
    assert section._animation.state() != section._animation.State.Running
    assert section.height() == NOTES_BAR_HEIGHT_PX


def test_expanded_state_is_remembered_across_sessions(qapp, qtbot, tmp_path):
    settings = _settings(tmp_path)
    first = _section(qtbot, tmp_path, settings=settings, show=False)
    first.set_expanded(True, animate=False)
    settings.sync()
    second = _section(qtbot, tmp_path, settings=_settings(tmp_path))
    assert second.is_expanded()
    assert second.bar.isChecked()
    assert second.height() == second._target(True)
    bad = _settings(tmp_path, "bad.ini")
    bad.setValue(SETTINGS_KEY, "garbage")
    assert not _section(qtbot, tmp_path, settings=bad).is_expanded()


def test_collapsed_bar_shows_count_and_notes_in_view(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path, count=46)
    bar = section.bar
    parts = bar.layout_parts()
    assert not parts.pills
    assert parts.in_view is None
    assert parts.trailing_text == "46 notes"
    section.set_notes_in_view([43, 44, 45, 46], "A very long first note " * 20, 46)
    parts = bar.layout_parts()
    assert [label for _, label in parts.pills] == ["43", "44", "45", "46"]
    assert parts.in_view is not None
    assert parts.trailing_text.endswith("…")
    section.set_notes_in_view([5], "Only one", 46)
    parts = bar.layout_parts()
    assert parts.in_view is None
    assert parts.trailing_text == "Only one"


def test_collapsed_bar_pills_match_the_mockup_metrics(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    section.set_notes_in_view([1, 22, 333], "x", 3)
    parts = section.bar.layout_parts()
    boxes = [box for box, _ in parts.pills]
    assert all(box.height() == 16 and box.width() >= 16 for box in boxes)
    assert boxes[0].width() == NoteBadge.width_for("1")
    assert boxes[1].left() - boxes[0].right() == 4
    assert NoteBadge.PADDING == 3
    assert NoteBadge.FONT_PIXELS == 11
    assert NoteBadge.font().bold()
    fill, _ink = NoteBadge.colors()
    assert fill.name() == QColor(LIGHT_PALETTE.accent).name() or fill.name() == (
        QColor(DARK_PALETTE.accent).name()
    )
    assert parts.chevron.left() == 24
    assert parts.title.left() == 24 + 14 + 12


def test_clicking_a_row_selects_it_and_emits_once(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    section.set_expanded(True, animate=False)
    seen = []
    section.note_clicked.connect(seen.append)
    row = section.footer.note_widgets[2]
    QTest.mouseClick(row.label, Qt.MouseButton.LeftButton)
    assert seen == [2]
    assert row.is_selected
    assert not section.footer.note_widgets[1].is_selected


def test_reveal_note_expands_and_scrolls_to_its_row(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path, count=30)
    section.reveal_note(25)
    _wait_idle(qtbot, section)
    assert section.is_expanded()
    row = section.footer.note_widgets[25]
    assert row.is_selected
    scroll = section.footer.scroll_area
    qtbot.waitUntil(lambda: scroll.verticalScrollBar().value() > 0)
    viewport = scroll.viewport().rect()
    top = row.mapTo(scroll.viewport(), QPoint(0, 0)).y()
    assert 0 <= top <= viewport.height()


def test_bar_is_keyboard_operable_and_has_accessible_names(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    bar = section.bar
    assert bar.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert bar.accessibleName() == "Notes"
    assert bar.accessibleDescription() == "collapsed, 3 notes"
    bar.setFocus()
    QTest.keyClick(bar, Qt.Key.Key_Space)
    assert section.is_expanded()
    assert bar.accessibleDescription() == "expanded, 3 notes"
    QTest.keyClick(bar, Qt.Key.Key_Return)
    assert not section.is_expanded()
    QTest.keyClick(bar, Qt.Key.Key_Enter)
    assert section.is_expanded()
    assert section.accessible_label() == "Notes, 3 notes"


def test_focus_ring_is_painted_when_focused(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    section.bar.clearFocus()
    plain = section.bar.grab().toImage().pixelColor(0, 20)
    section.bar.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(section.bar.hasFocus)
    ringed = section.bar.grab().toImage().pixelColor(0, 20)
    assert ringed != plain


def test_section_is_hidden_without_sentence_notes(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path, count=0, show=False)
    assert section.isHidden()
    assert section.note_count == 0


def test_section_follows_a_theme_switch(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    apply_theme("light")
    light = section.bar.grab().toImage()
    assert (
        QColor(light.pixelColor(5, 20)).name() == QColor(LIGHT_PALETTE.toolbar).name()
    )
    assert QColor(light.pixelColor(5, 0)).name() == QColor(LIGHT_PALETTE.divider).name()
    apply_theme("dark")
    dark = section.bar.grab().toImage()
    assert QColor(dark.pixelColor(5, 20)).name() == QColor(DARK_PALETTE.toolbar).name()
    assert QColor(dark.pixelColor(5, 0)).name() == QColor(DARK_PALETTE.divider).name()


def test_clicking_the_row_padding_emits_once(qapp, qtbot, tmp_path):
    section = _section(qtbot, tmp_path)
    section.set_expanded(True, animate=False)
    seen = []
    section.footer.note_clicked.connect(seen.append)
    row = section.footer.note_widgets[1]
    QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
    assert seen == [1]
