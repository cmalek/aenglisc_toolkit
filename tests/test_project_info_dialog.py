"""Tests for the read-only ProjectInfoDialog (Task 13A)."""

from datetime import datetime

from oeapp.services.date_humanizer import DateHumanizer
from oeapp.ui.dialogs.project_info import ProjectInfoDialog
from oeapp.ui.theming import apply_theme, theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton

from tests.conftest import create_test_project

NOW = datetime(2026, 12, 10, 15, 0, 0)  # noqa: DTZ001


def _project(session, **kwargs):
    project = create_test_project(session, **kwargs)
    project.created_at = datetime(2026, 12, 7, 9, 0)  # noqa: DTZ001
    project.updated_at = datetime(2026, 12, 9, 9, 0)  # noqa: DTZ001
    session.commit()
    return project


def _dialog(qtbot, project):
    dialog = ProjectInfoDialog(project, DateHumanizer(now=lambda: NOW))
    qtbot.addWidget(dialog)
    return dialog


def test_dialog_shows_title_source_translator_notes_created_and_modified(
    qtbot, db_session
):
    project = _project(
        db_session,
        name="Beowulf",
        source="Klaeber",
        translator="Ann",
        notes="Remember this",
    )
    dialog = _dialog(qtbot, project)
    assert dialog.windowTitle() == "Project info"
    assert dialog.objectName() == "project_info_dialog"
    assert dialog.title_value.text() == "Beowulf"
    assert dialog.source_value.text() == "Klaeber"
    assert dialog.translator_value.text() == "Ann"
    assert dialog.notes_value.toPlainText() == "Remember this"
    assert dialog.created_value.text() == "Created 3 days ago · Dec 7, 2026"
    assert dialog.modified_value.text() == "Last modified yesterday · Dec 9, 2026"
    assert not dialog.isModal()


def test_blank_or_missing_fields_show_muted_placeholders(qtbot, db_session):
    project = _project(db_session, name="B", source=None, translator="  ", notes=None)
    dialog = _dialog(qtbot, project)
    assert dialog.source_value.text() == "Not set"
    assert dialog.translator_value.text() == "Not set"
    assert dialog.notes_value.toPlainText() == "No project notes."
    muted = QColor(theme().current().muted)
    for value in (dialog.source_value, dialog.translator_value):
        assert value.palette().color(QPalette.ColorRole.WindowText) == muted


def test_multiline_project_notes_keep_their_line_breaks(qtbot, db_session):
    project = _project(db_session, notes="one\n\n  two\nthree")
    dialog = _dialog(qtbot, project)
    assert dialog.notes_value.toPlainText() == "one\n\n  two\nthree"


def test_dialog_is_read_only_and_does_not_touch_the_project(qtbot, db_session):
    project = _project(db_session, notes="n")
    before = project.updated_at
    dialog = _dialog(qtbot, project)
    assert dialog.notes_value.isReadOnly()
    assert dialog.notes_value.textInteractionFlags() & (
        Qt.TextInteractionFlag.TextSelectableByMouse
    )
    assert not any(
        isinstance(w, QPlainTextEdit) and not w.isReadOnly()
        for w in dialog.findChildren(QPlainTextEdit)
    )
    assert project.updated_at == before
    assert not db_session.dirty
    assert not db_session.new


def test_second_open_reuses_the_dialog(qtbot, db_session):
    project = _project(db_session)
    humanizer = DateHumanizer(now=lambda: NOW)
    first = ProjectInfoDialog.open_for(None, project, humanizer)
    qtbot.addWidget(first)
    second = ProjectInfoDialog.open_for(first, project, humanizer)
    assert second is first
    assert first.isVisible()
    first.close()
    third = ProjectInfoDialog.open_for(first, project, humanizer)
    qtbot.addWidget(third)
    assert third.isVisible()


def test_dialog_follows_a_theme_switch_and_has_no_inline_sheet(qtbot, db_session):
    project = _project(db_session, source=None)
    dialog = _dialog(qtbot, project)
    apply_theme("light")
    light = dialog.source_value.palette().color(QPalette.ColorRole.WindowText)
    apply_theme("dark")
    dark = dialog.source_value.palette().color(QPalette.ColorRole.WindowText)
    assert light != dark
    assert dialog.styleSheet() == ""
    assert all(w.styleSheet() == "" for w in dialog.findChildren(QLabel))


def test_values_have_accessible_names_and_labels_are_buddies(qtbot, db_session):
    dialog = _dialog(qtbot, _project(db_session))
    pairs = {
        "Title": dialog.title_value,
        "Source": dialog.source_value,
        "Translator": dialog.translator_value,
        "Project notes": dialog.notes_value,
        "Created": dialog.created_value,
        "Last modified": dialog.modified_value,
    }
    for name, widget in pairs.items():
        assert widget.accessibleName() == name
    buddies = {
        label.text().rstrip(":"): label.buddy()
        for label in dialog.findChildren(QLabel)
        if label.buddy() is not None
    }
    for name, widget in pairs.items():
        assert buddies[name] is widget


def test_keyboard_tab_order_escape_and_enter_on_close(qtbot, db_session):
    dialog = _dialog(qtbot, _project(db_session))
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.notes_value.focusPolicy() != Qt.FocusPolicy.NoFocus
    chain = []
    widget = dialog.title_value
    for _ in range(40):
        chain.append(widget)
        widget = widget.nextInFocusChain()
        if widget is dialog.title_value:
            break
    focusable = [w for w in chain if w.focusPolicy() != Qt.FocusPolicy.NoFocus]
    assert focusable.index(dialog.title_value) < focusable.index(dialog.notes_value)
    assert focusable.index(dialog.notes_value) < focusable.index(dialog.close_btn)
    dialog.close_btn.setFocus()
    QTest.keyClick(dialog.close_btn, Qt.Key.Key_Return)
    assert not dialog.isVisible()
    dialog.show()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()
    assert isinstance(dialog.close_btn, QPushButton)
