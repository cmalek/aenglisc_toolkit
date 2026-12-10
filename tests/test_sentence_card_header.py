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


def _selected(header):
    header.apply(
        selected=True,
        editing=False,
        pill_label="Mark as",
        add_note_enabled=True,
        table_open=False,
    )


def _grab_has_color(button, hexcolor, inset=0):
    from PySide6.QtGui import QColor

    image = button.grab().toImage()
    # ``inset`` leaves out the button's border (where a focus ring is drawn).
    image = image.copy(
        inset, inset, image.width() - 2 * inset, image.height() - 2 * inset
    )
    want = QColor(hexcolor)
    return any(
        image.pixelColor(x, y).alpha() > 0
        and abs(image.pixelColor(x, y).red() - want.red()) < 6
        and abs(image.pixelColor(x, y).green() - want.green()) < 6
        and abs(image.pixelColor(x, y).blue() - want.blue()) < 6
        for x in range(image.width())
        for y in range(image.height())
    )


def test_header_icons_retint_with_the_theme_and_state(header):
    from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
    from PySide6.QtGui import QIcon

    button = header.edit_oe_button
    apply_theme("dark")
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
    assert _pixel_color(button, QIcon.Mode.Disabled) == DARK_PALETTE.faint
    apply_theme("light")
    assert _pixel_color(button, QIcon.Mode.Normal) == LIGHT_PALETTE.muted
    assert (
        _pixel_color(header.add_note_button, QIcon.Mode.Normal) == LIGHT_PALETTE.muted
    )
    apply_theme("dark")


def test_hover_tints_the_icon_accent_and_leaving_restores_it(header, qtbot):
    from oeapp.ui.theming import DARK_PALETTE, apply_theme
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QIcon
    from PySide6.QtTest import QTest

    apply_theme("dark")
    _selected(header)
    button = header.edit_oe_button
    tinter = header._icon_tinter
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
    QTest.mouseMove(
        header.window(), button.mapTo(header.window(), button.rect().center())
    )
    QTest.mouseMove(button, button.rect().center())
    qtbot.waitUntil(lambda: tinter.is_hovered(button), timeout=1000)
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.accent
    assert _grab_has_color(button, DARK_PALETTE.accent)
    QTest.mouseMove(header.reference_label, QPoint(1, 1))
    qtbot.waitUntil(lambda: not tinter.is_hovered(button), timeout=1000)
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
    assert not _grab_has_color(button, DARK_PALETTE.accent)


def test_keyboard_focus_does_not_tint_the_icon_accent(header, qtbot):
    from oeapp.ui.theming import DARK_PALETTE, apply_theme
    from PySide6.QtGui import QIcon

    apply_theme("dark")
    _selected(header)
    button = header.add_note_button
    button.setFocus()
    qtbot.wait(20)
    assert not header._icon_tinter.is_hovered(button)
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
    # The focus cue is the accent ring in the rounded border (default.qss);
    # inside the corner radius only the icon is drawn, and it stays muted.
    radius = 6
    assert _grab_has_color(button, DARK_PALETTE.accent)
    assert _grab_has_color(button, DARK_PALETTE.muted, inset=radius)
    assert not _grab_has_color(button, DARK_PALETTE.accent, inset=radius)


def test_icons_render_at_the_screen_device_pixel_ratio(monkeypatch):
    from oeapp.ui.header_icons import ICON_SIZE, tinted_icon
    from PySide6.QtGui import QIcon

    stored = []
    real = QIcon.addPixmap

    def spy(self, pixmap, *args):
        stored.append(pixmap)
        return real(self, pixmap, *args)

    monkeypatch.setattr(QIcon, "addPixmap", spy)
    for ratio in (1.0, 2.0, 3.0):
        stored.clear()
        tinted_icon("pen", normal="#ff0000", disabled="#00ff00", ratio=ratio)
        assert len(stored) == 2
        for pixmap in stored:
            assert pixmap.devicePixelRatio() == ratio
            assert pixmap.width() == round(ICON_SIZE * ratio)


def test_the_header_tints_at_the_buttons_device_pixel_ratio(header, monkeypatch):
    from PySide6.QtWidgets import QToolButton

    seen = []
    import oeapp.ui.header_icons as mod

    real = mod.tinted_icon
    monkeypatch.setattr(
        mod, "tinted_icon", lambda *a, **k: seen.append(k["ratio"]) or real(*a, **k)
    )
    monkeypatch.setattr(QToolButton, "devicePixelRatioF", lambda self: 2.0)
    header._icon_tinter.retint()
    assert seen
    assert set(seen) == {2.0}


def _stored_pixels(button):
    from PySide6.QtGui import QIcon

    (size,) = button.icon().availableSizes(QIcon.Mode.Normal)
    return size.width()


def test_showing_a_button_redraws_its_icon_at_the_current_ratio(header, monkeypatch):
    from PySide6.QtWidgets import QToolButton

    _selected(header)
    button = header.edit_oe_button
    assert _stored_pixels(button) == 16
    button.hide()
    monkeypatch.setattr(QToolButton, "devicePixelRatioF", lambda self: 2.0)
    button.show()
    assert _stored_pixels(button) == 32


def test_a_device_pixel_ratio_change_redraws_the_icon(header, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QToolButton

    _selected(header)
    button = header.edit_oe_button
    assert _stored_pixels(button) == 16
    monkeypatch.setattr(QToolButton, "devicePixelRatioF", lambda self: 3.0)
    QCoreApplication.sendEvent(button, QEvent(QEvent.Type.DevicePixelRatioChange))
    assert _stored_pixels(button) == 48


def test_hiding_a_hovered_button_resets_its_hover_tint(header):
    from oeapp.ui.theming import DARK_PALETTE, apply_theme
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QIcon

    apply_theme("dark")
    _selected(header)
    button = header.edit_oe_button
    tinter = header._icon_tinter
    QCoreApplication.sendEvent(button, QEvent(QEvent.Type.Enter))
    assert tinter.is_hovered(button)
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.accent
    button.hide()
    assert not tinter.is_hovered(button)
    assert _pixel_color(button, QIcon.Mode.Normal) == DARK_PALETTE.muted
