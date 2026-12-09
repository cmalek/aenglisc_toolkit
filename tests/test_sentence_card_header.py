"""Tests for the sentence card header view."""

from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QWidget

from oeapp.ui.sentence_actions import SentenceAction as A
from oeapp.ui.sentence_card_header import SentenceCardHeader, reference_text


def _s(**kw):
    base = dict(
        display_order=5,
        paragraph=SimpleNamespace(order=3),
        sentence_number_in_paragraph=5,
        is_verse=False,
        verse_line_start=None,
        verse_line_end=None,
    )
    return SimpleNamespace(**{**base, **kw})


def test_reference_text():
    assert reference_text(_s()) == "5 · ¶3 S5"
    assert (
        reference_text(
            _s(display_order=1, is_verse=True, verse_line_start=1, verse_line_end=5)
        )
        == "1 · Lines 1–5"
    )
    assert (
        reference_text(
            _s(display_order=1, is_verse=True, verse_line_start=3, verse_line_end=3)
        )
        == "1 · Line 3"
    )


@pytest.fixture
def header(qtbot):
    from unittest.mock import MagicMock

    from oeapp.ui.sentence_card_menus import MarkAsMenuBuilder, MoreMenuBuilder

    # The visibility tests never populate the Mark-as menu, so a spec'd mock will do.
    h = SentenceCardHeader(
        _s(),
        mark_as=MagicMock(spec=MarkAsMenuBuilder),
        more=MoreMenuBuilder(lambda a: None),
    )
    qtbot.addWidget(h)
    h.show()
    return h


def _vis(h, w):
    return w.isVisibleTo(h)


def test_unselected_with_no_role_shows_label_only(header):
    header.apply(
        selected=False,
        editing=False,
        pill_label=None,
        add_note_enabled=False,
        table_open=False,
    )
    assert _vis(header, header.reference_label)
    for w in (
        header.pill_button,
        header.edit_oe_button,
        header.add_note_button,
        header.more_button,
        header.highlight_slot,
        header.table_open_mark,
    ):
        assert not _vis(header, w)


def test_unselected_with_role_shows_pill_only(header):
    header.apply(
        selected=False,
        editing=False,
        pill_label="Chapter start",
        add_note_enabled=False,
        table_open=False,
    )
    assert _vis(header, header.pill_button)
    assert header.pill_button.text() == "Chapter start ▾"
    assert not _vis(header, header.more_button)


def test_selected_shows_actions_and_add_note_tooltip(header):
    header.apply(
        selected=True,
        editing=False,
        pill_label="Mark as",
        add_note_enabled=False,
        table_open=False,
    )
    for w in (
        header.pill_button,
        header.highlight_slot,
        header.edit_oe_button,
        header.add_note_button,
        header.more_button,
    ):
        assert _vis(header, w)
    assert not header.add_note_button.isEnabled()
    assert header.add_note_button.toolTip() == "Shift-click a token range first"
    header.apply(
        selected=True,
        editing=False,
        pill_label="Mark as",
        add_note_enabled=True,
        table_open=False,
    )
    assert header.add_note_button.isEnabled()
    tip = header.add_note_button.toolTip()
    assert tip.startswith("Add a note to the selected words (")
    assert tip.endswith("N)")


def test_editing_swaps_buttons_keeps_pill_and_more(header):
    header.apply(
        selected=True,
        editing=True,
        pill_label="Mark as",
        add_note_enabled=False,
        table_open=False,
    )
    assert _vis(header, header.save_oe_button)
    assert _vis(header, header.cancel_edit_button)
    assert not _vis(header, header.edit_oe_button)
    assert not _vis(header, header.add_note_button)
    assert _vis(header, header.pill_button)
    assert _vis(header, header.more_button)


def test_table_open_mark(header):
    header.apply(
        selected=False,
        editing=False,
        pill_label=None,
        add_note_enabled=False,
        table_open=True,
    )
    assert _vis(header, header.table_open_mark)


@pytest.mark.parametrize(
    ("attr", "action"),
    [
        ("edit_oe_button", A.EDIT_OE),
        ("add_note_button", A.ADD_NOTE),
        ("save_oe_button", A.SAVE_OE),
        ("cancel_edit_button", A.CANCEL_EDIT),
    ],
)
def test_buttons_emit_actions(header, attr, action):
    header.apply(
        selected=True,
        editing=attr.startswith(("save", "cancel")),
        pill_label=None,
        add_note_enabled=True,
        table_open=False,
    )
    got = []
    header.action_requested.connect(got.append)
    getattr(header, attr).click()
    assert got == [action]


def test_header_reserves_the_tallest_row(header):
    tallest = max(
        w.sizeHint().height()
        for w in (
            header.pill_button,
            header.edit_oe_button,
            header.add_note_button,
            header.save_oe_button,
            header.more_button,
        )
    )
    assert header.minimumHeight() >= tallest
    for selected in (False, True):
        header.apply(
            selected=selected,
            editing=False,
            pill_label="Mark as",
            add_note_enabled=True,
            table_open=False,
        )
        assert header.layout().minimumSize().height() <= header.minimumHeight()


def test_mount_highlight(header, qtbot):
    w = QWidget()
    qtbot.addWidget(w)
    header.mount_highlight(w)
    assert w.parentWidget() is header.highlight_slot


def test_set_reference_and_menus(header):
    header.set_reference("9 · ¶1 S1")
    assert header.reference_label.text() == "9 · ¶1 S1"
    assert header.pill_button.menu() is header.mark_as_menu
    assert header.more_button.menu() is header.more_menu
    assert header.more_menu.actions()


def _pixel_color(button, mode):
    from PySide6.QtGui import QIcon

    image = button.icon().pixmap(32, 32, mode).toImage()
    seen = [
        image.pixelColor(x, y)
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() == 255
    ]
    assert seen
    return seen[0].name()


def test_edit_and_add_note_are_icon_buttons_with_names_and_tooltips(header):
    from PySide6.QtGui import QKeySequence

    for button in (header.edit_oe_button, header.add_note_button):
        assert button.text() == ""
        assert not button.icon().isNull()
    assert header.edit_oe_button.accessibleName() == "Edit Old English"
    assert header.add_note_button.accessibleName() == "Add Note"
    native = QKeySequence("Ctrl+E").toString(QKeySequence.SequenceFormat.NativeText)
    assert header.edit_oe_button.toolTip() == f"Edit Old English ({native})"


def test_header_icons_retint_with_the_theme_and_state(header):
    from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
    from PySide6.QtGui import QIcon

    button = header.edit_oe_button
    apply_theme("dark")
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
    assert _pixel_color(button, QIcon.Mode.Active) == DARK_PALETTE.accent
    assert _pixel_color(button, QIcon.Mode.Disabled) == DARK_PALETTE.faint
    apply_theme("light")
    assert _pixel_color(button, QIcon.Mode.Normal) == LIGHT_PALETTE.muted
    assert (
        _pixel_color(header.add_note_button, QIcon.Mode.Normal) == LIGHT_PALETTE.muted
    )
    apply_theme("dark")
