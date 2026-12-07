"""SelectionTracker: click or focus-in anywhere in a card selects it."""

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QVBoxLayout


def _sel(w):
    return w.project_ui.selection


def test_click_in_old_english_selects(loaded_window):
    card = loaded_window.sentence_cards[1]
    QTest.mouseClick(
        card.oe_text_edit.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(5, 5)
    )
    assert _sel(loaded_window).current is card


def test_focus_in_translation_selects(loaded_window):
    card = loaded_window.sentence_cards[2]
    card.translation_edit.setFocus(Qt.FocusReason.TabFocusReason)
    assert _sel(loaded_window).current is card


def test_click_on_non_focusable_card_area_selects(loaded_window):
    card = loaded_window.sentence_cards[1]
    # The card container itself (a non-focusable area). Not the notes panel:
    # Task 14 hides an empty one.
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert _sel(loaded_window).current is card


def test_dialog_popup_and_activation_focus_do_not_select(loaded_window, qtbot):
    a, b = loaded_window.sentence_cards[:2]
    _sel(loaded_window).select(a)
    dlg = QDialog(b)
    edit = QLineEdit()
    QVBoxLayout(dlg).addWidget(edit)
    qtbot.addWidget(dlg)
    dlg.show()
    edit.setFocus()
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    assert _sel(loaded_window).current is a
    for reason in (
        Qt.FocusReason.PopupFocusReason,
        Qt.FocusReason.ActiveWindowFocusReason,
    ):
        QApplication.sendEvent(
            b.translation_edit, QFocusEvent(QEvent.Type.FocusIn, reason)
        )
        assert _sel(loaded_window).current is a


def test_dock_click_does_not_change_selection(loaded_window):
    a = loaded_window.sentence_cards[0]
    _sel(loaded_window).select(a)
    dock = loaded_window.token_details_dock
    QTest.mouseClick(dock, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert _sel(loaded_window).current is a


def test_first_click_in_translation_keeps_typed_run(loaded_window, qtbot):
    a, _b = loaded_window.sentence_cards[:2]
    run = loaded_window.app_context.typed_run
    a.translation_edit.setFocus()
    qtbot.keyClicks(a.translation_edit, "ab")
    assert run.open_command is not None
    _sel(loaded_window).clear()
    QTest.mouseClick(
        a.translation_edit.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(3, 3)
    )
    assert _sel(loaded_window).current is a
    assert run.open_command is not None
    qtbot.keyClicks(a.translation_edit, "c")
    assert a.undo_stack.count() == 1
