"""Unit tests for EditProjectDialog."""

import re
from pathlib import Path

import oeapp
import pytest
from oeapp.models.project import Project
from oeapp.ui.dialogs.edit_project import EditProjectDialog, single_line
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    OE_FAMILY,
    StyleSheetRenderer,
    ThemeAssets,
    apply_theme,
)
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
)

from tests.conftest import create_test_project
from tests.support.pixels import _pixel

QSS = Path(oeapp.__file__).parent / "themes" / "default.qss"


class TestEditProjectDialog:
    """Test cases for EditProjectDialog."""

    def test_edit_project_dialog_initializes(self, db_session, mock_main_window, qapp):
        """Test EditProjectDialog initializes correctly."""
        project = create_test_project(db_session, name="Test Project")
        dialog = EditProjectDialog(mock_main_window, project)

        assert dialog.main_window == mock_main_window
        assert dialog.project == project

    def test_edit_project_dialog_builds(self, db_session, mock_main_window, qapp):
        """Test EditProjectDialog builds correctly."""
        project = create_test_project(db_session, name="Test Project")
        dialog = EditProjectDialog(mock_main_window, project)
        dialog.build()

        assert dialog.dialog is not None
        assert dialog.dialog.windowTitle() == "Edit Project"
        assert dialog.title_edit is not None
        assert dialog.source_edit is not None
        assert dialog.translator_edit is not None
        assert dialog.notes_edit is not None

        # Verify initial values
        assert dialog.title_edit.text() == "Test Project"
        assert dialog.source_edit.toPlainText() == ""
        assert dialog.translator_edit.text() == ""
        assert dialog.notes_edit.toPlainText() == ""

    def test_edit_project_dialog_saves_changes(
        self, db_session, mock_main_window, qapp, qtbot
    ):
        """Test EditProjectDialog saves changes correctly."""
        project = create_test_project(
            db_session,
            name="Original Title",
            source="Original Source",
            translator="Original Translator",
            notes="Original Notes",
        )
        dialog = EditProjectDialog(mock_main_window, project)
        dialog.build()

        # Update fields
        dialog.title_edit.setText("Updated Title")
        dialog.source_edit.setPlainText("Updated Source")
        dialog.translator_edit.setText("Updated Translator")
        dialog.notes_edit.setPlainText("Updated Notes")

        # Save the project
        with qtbot.waitSignal(dialog.dialog.finished):
            dialog.save_project()

        # Verify changes in database
        db_session.refresh(project)
        assert project.name == "Updated Title"
        assert project.source == "Updated Source"
        assert project.translator == "Updated Translator"
        assert project.notes == "Updated Notes"

    def test_edit_project_dialog_prevents_empty_title(
        self, db_session, mock_main_window, qapp, qtbot
    ):
        """Test EditProjectDialog prevents saving an empty title."""
        project = create_test_project(db_session, name="Valid Title")
        dialog = EditProjectDialog(mock_main_window, project)
        dialog.build()

        dialog.title_edit.setText("")

        # Save the project (should fail and not close)
        dialog.save_project()

        db_session.refresh(project)
        assert project.name == "Valid Title"

    def test_edit_project_dialog_prevents_duplicate_title(
        self, db_session, mock_main_window, qapp, qtbot
    ):
        """Test EditProjectDialog prevents saving a duplicate title."""
        create_test_project(db_session, name="Existing Project")
        project = create_test_project(db_session, name="New Project")
        dialog = EditProjectDialog(mock_main_window, project)
        dialog.build()

        dialog.title_edit.setText("Existing Project")

        # Save the project (should fail and not close)
        dialog.save_project()

        db_session.refresh(project)
        assert project.name == "New Project"


def test_failed_save_keeps_other_pending_edits(
    db_session, mock_main_window, qapp, monkeypatch
):
    """Other unsaved work is committed before the details are written."""
    project = create_test_project(db_session, name="Keep Me")
    other = create_test_project(db_session, name="Other")
    other.notes = "pending edit"  # unflushed edit to a different row
    dialog = EditProjectDialog(mock_main_window, project)
    dialog.build()
    dialog.title_edit.setText("New Title")

    def boom(*_args, **_kwargs):
        raise RuntimeError("details save failed")

    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(project, "save", boom)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    dialog.save_project()
    monkeypatch.undo()

    db_session.expire_all()
    assert other.notes == "pending edit"  # committed before the failure
    assert project.name == "Keep Me"  # the failed change was not made


# Scriptorium layout (ADR 0035) ------------------------------------------------


def _shown(qtbot, use_theme, mock_main_window, db_session, **fields):
    use_theme("dark")
    project = create_test_project(db_session, name="Layout", **fields)
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    qtbot.addWidget(builder.dialog)
    builder.dialog.show()
    builder.dialog.activateWindow()
    qtbot.waitActive(builder.dialog)
    qtbot.waitUntil(builder.dialog.isActiveWindow)
    return builder


def _label(builder, text: str) -> QLabel:
    return next(w for w in builder.dialog.findChildren(QLabel) if w.text() == text)


def test_dialog_object_name_and_window_title(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="P")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    assert builder.dialog.objectName() == "edit_project_dialog"
    assert builder.dialog.windowTitle() == "Edit Project"


def test_heading_and_labels(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="P")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    heading = _label(builder, "Edit project")
    assert heading.font().pixelSize() == 18
    assert heading.font().weight() == QFont.Weight.DemiBold
    for text, field in (
        ("Title", builder.title_edit),
        ("Source", builder.source_edit),
        ("Translator", builder.translator_edit),
        ("Notes", builder.notes_edit),
    ):
        assert _label(builder, text).buddy() is field
    assert (
        builder.source_help.text()
        == "Shown under the title in the full translation and in exported PDFs."
    )
    assert builder.source_help.wordWrap()


def test_fields_types_and_heights(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    assert isinstance(builder.title_edit, QLineEdit)
    assert isinstance(builder.translator_edit, QLineEdit)
    assert builder.title_edit.height() == 36
    assert builder.translator_edit.height() == 36
    for edit in (builder.source_edit, builder.notes_edit):
        assert isinstance(edit, QTextEdit)
        assert edit.acceptRichText() is False
    assert builder.source_edit.placeholderText() == "Enter bibliographic source..."
    assert builder.translator_edit.placeholderText() == "Enter translator name..."
    assert builder.notes_edit.placeholderText() == "Enter project notes..."
    assert builder.title_edit.font().family() == OE_FAMILY
    assert builder.title_edit.font().pixelSize() == 17


def test_source_shows_three_lines(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    edit = builder.source_edit
    bar = edit.verticalScrollBar()
    edit.setPlainText("a\nb\nc")
    qtbot.wait(20)
    assert bar.maximum() == 0
    edit.setPlainText("a\nb\nc\nd")
    qtbot.wait(20)
    assert bar.maximum() > 0


def test_accessibility(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="P")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    for text, field in (
        ("Title", builder.title_edit),
        ("Source", builder.source_edit),
        ("Translator", builder.translator_edit),
        ("Notes", builder.notes_edit),
    ):
        assert field.accessibleName() == text
    assert builder.source_edit.accessibleDescription() == builder.source_help.text()


def _qss_rules(text: str) -> list[tuple[str, str]]:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return [
        (m.group(1).strip(), m.group(2))
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text)
    ]


def test_qss_block_is_scoped_and_font_free(tmp_path) -> None:
    rules = [
        (sel, body)
        for sel, body in _qss_rules(QSS.read_text())
        if "#edit_project_dialog" in sel or "#edit_project_footer" in sel
    ]
    for selector, body in rules:
        assert "font" not in body, selector
        for single in selector.split(","):
            assert single.strip().startswith("QDialog#edit_project_dialog"), single
    by_selector = {
        " ".join(single.split()): body
        for selector, body in rules
        for single in selector.split(",")
    }
    scope = "QDialog#edit_project_dialog"
    assert "$accent" in by_selector[f"{scope} QLineEdit:focus"]
    assert "$accent" in by_selector[f"{scope} QTextEdit:focus"]
    assert "width: 10px" in by_selector[f"{scope} QScrollBar:vertical"]
    handle = by_selector[f"{scope} QScrollBar::handle:vertical"]
    assert "$chip" in handle
    assert "border-radius: 4px" in handle
    assert "$hover_border" in by_selector[f"{scope} QScrollBar::handle:vertical:hover"]
    footer = by_selector[f"{scope} QFrame#edit_project_footer"]
    assert "$toolbar" in footer
    assert "$divider" in footer
    for palette in (DARK_PALETTE, LIGHT_PALETTE):
        css = StyleSheetRenderer(QSS, ThemeAssets(tmp_path)).render(palette)
        assert "$" not in css
        assert "QDialog#edit_project_dialog" in css


def test_horizontal_scrollbar_hidden(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.notes_edit.setPlainText("x" * 400)
    qtbot.wait(20)
    bar = builder.notes_edit.horizontalScrollBar()
    assert not bar.isVisible()
    assert bar.maximum() == 0


def test_notes_takes_extra_height(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.dialog.resize(640, 640)
    qtbot.wait(20)
    notes, source = builder.notes_edit.height(), builder.source_edit.height()
    builder.dialog.resize(640, 800)
    qtbot.wait(20)
    assert builder.notes_edit.height() >= notes + 150
    assert builder.source_edit.height() == source


def test_notes_scrollbar_only_when_needed(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    bar = builder.notes_edit.verticalScrollBar()
    assert not bar.isVisible()
    builder.notes_edit.setPlainText("\n".join(f"line {i}" for i in range(200)))
    qtbot.wait(20)
    assert bar.isVisible()


def test_fits_1280x720(qtbot, use_theme, db_session, mock_main_window, monkeypatch):
    fit = ScreenFit(QRect(0, 25, 1280, 650))
    monkeypatch.setattr(ScreenFit, "for_widget", classmethod(lambda cls, w: fit))
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    assert builder.dialog.height() <= 650
    minimum = builder.dialog.minimumSize()
    assert minimum.width() <= 1280
    assert minimum.height() <= 650


def test_footer_buttons(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="P")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    save, cancel = builder.save_button, builder.cancel_button
    assert isinstance(save, QPushButton)
    assert (save.text(), cancel.text()) == ("Save", "Cancel")
    assert save.property("variant") == "primary"
    assert cancel.property("variant") == "secondary"
    assert save.isDefault()
    assert not save.autoDefault()
    assert not cancel.autoDefault()
    assert save.minimumHeight() == save.maximumHeight() == 36
    assert cancel.minimumHeight() == cancel.maximumHeight() == 36


def test_minimum_width_floor(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    assert builder.dialog.minimumSize().width() == 540


def test_minimum_bounded_by_small_fit(
    qtbot, use_theme, db_session, mock_main_window, monkeypatch
):
    fit = ScreenFit(QRect(0, 25, 500, 400))
    monkeypatch.setattr(ScreenFit, "for_widget", classmethod(lambda cls, w: fit))
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    minimum = builder.dialog.minimumSize()
    assert minimum.width() <= 500
    assert minimum.height() <= 400


# Behaviour (ADR 0035 D4) -------------------------------------------------------


def _accepted(builder) -> bool:
    return builder.dialog.result() == QDialog.DialogCode.Accepted


def test_single_line_table():
    assert single_line("a\nb") == "a b"
    assert single_line("a \t b") == "a b"
    assert single_line("a\r\n\r\nb") == "a b"
    assert single_line("  x  ") == "x"
    assert single_line("a  b") == "a  b"
    assert single_line("") == ""


def test_save_disabled_until_title(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="X")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    assert builder.save_button.isEnabled()
    builder.title_edit.setText("")
    assert not builder.save_button.isEnabled()
    builder.title_edit.setText("   ")
    assert not builder.save_button.isEnabled()
    builder.title_edit.setText("Y")
    assert builder.save_button.isEnabled()


def test_blank_stored_title_opens_disabled(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="X")
    project.name = "  "
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    assert not builder.save_button.isEnabled()
    builder.title_edit.setText("Fixed")
    assert builder.save_button.isEnabled()
    builder.save_project()
    assert project.name == "Fixed"


FIELDS = ("title_edit", "source_edit", "translator_edit", "notes_edit")


@pytest.mark.parametrize("default", [True, False])
@pytest.mark.parametrize("field_name", FIELDS)
def test_ctrl_enter_saves_from_each_field(
    qtbot, use_theme, db_session, mock_main_window, field_name, default
):
    builder = _shown(
        qtbot, use_theme, mock_main_window, db_session, source="src", notes="nts"
    )
    builder.save_button.setDefault(default)
    field = getattr(builder, field_name)
    field.setFocus()
    builder.title_edit.setText("Ctrl Saved")
    QTest.keyClick(field, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert _accepted(builder)
    assert builder.project.name == "Ctrl Saved"
    # Ctrl+Enter saves; it must not also type a newline into the field.
    assert builder.source_edit.toPlainText() == "src"
    assert builder.notes_edit.toPlainText() == "nts"


@pytest.mark.parametrize("field_name", FIELDS)
def test_ctrl_enter_with_blank_title_does_nothing(
    qtbot, use_theme, db_session, mock_main_window, field_name
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.save_button.setDefault(False)
    field = getattr(builder, field_name)
    field.setFocus()
    builder.title_edit.setText("")
    QTest.keyClick(field, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert builder.dialog.isVisible()
    assert builder.project.name == "Layout"


def test_two_ctrl_enter_shortcuts(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="P")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    keys = {s.key().toString() for s in builder.dialog.findChildren(QShortcut)}
    assert keys == {"Ctrl+Return", "Ctrl+Enter"}


@pytest.mark.parametrize("field_name", ["source_edit", "notes_edit"])
def test_enter_in_source_and_notes_inserts_newline(
    qtbot, use_theme, db_session, mock_main_window, field_name
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    field = getattr(builder, field_name)
    field.setFocus()
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert field.toPlainText() == "\n"
    assert builder.dialog.isVisible()


def test_enter_in_title_saves(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.title_edit.setFocus()
    builder.title_edit.setText("Entered")
    QTest.keyClick(builder.title_edit, Qt.Key.Key_Return)
    assert _accepted(builder)
    assert builder.project.name == "Entered"


def test_enter_in_blank_title_does_nothing(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.title_edit.setFocus()
    builder.title_edit.setText("")
    QTest.keyClick(builder.title_edit, Qt.Key.Key_Return)
    assert builder.dialog.isVisible()
    assert builder.project.name == "Layout"


def test_return_on_cancel_clicks_save(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.title_edit.setText("Via Cancel")
    builder.cancel_button.setFocus()
    QTest.keyClick(builder.cancel_button, Qt.Key.Key_Return)
    assert _accepted(builder)
    assert builder.project.name == "Via Cancel"


def test_esc_cancels_without_saving(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.title_edit.setText("Nope")
    QTest.keyClick(builder.title_edit, Qt.Key.Key_Escape)
    assert not builder.dialog.isVisible()
    assert builder.dialog.result() == QDialog.DialogCode.Rejected
    assert builder.project.name == "Layout"


def test_tab_order(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    expected = [
        builder.source_edit,
        builder.translator_edit,
        builder.notes_edit,
        builder.cancel_button,
        builder.save_button,
    ]
    builder.title_edit.setFocus()
    seen = []
    for _ in expected:
        QTest.keyClick(builder.dialog.focusWidget(), Qt.Key.Key_Tab)
        seen.append(builder.dialog.focusWidget())
    assert seen == expected
    expected_back = [
        builder.cancel_button,
        builder.notes_edit,
        builder.translator_edit,
        builder.source_edit,
        builder.title_edit,
    ]
    back = []
    for _ in expected_back:
        QTest.keyClick(
            builder.dialog.focusWidget(),
            Qt.Key.Key_Backtab,
            Qt.KeyboardModifier.ShiftModifier,
        )
        back.append(builder.dialog.focusWidget())
    assert back == expected_back


def test_title_has_focus_on_open_without_selection(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    assert builder.title_edit.hasFocus()
    assert builder.title_edit.selectedText() == ""
    assert builder.title_edit.cursorPosition() == len(builder.title_edit.text())


def test_pasted_linebreak_saves_one_line(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    builder.title_edit.setText("Old\nTitle")
    builder.translator_edit.setText("A\tB")
    builder.save_project()
    assert builder.project.name == "Old Title"
    assert builder.project.translator == "A B"


def test_existing_values_round_trip(db_session, mock_main_window, qapp):
    project = create_test_project(
        db_session, name="RT", source="l1\nl2", notes="n1\n\nn3"
    )
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    builder.source_edit.setPlainText("  l1\nl2  ")
    builder.save_project()
    assert project.source == "l1\nl2"
    assert project.notes == "n1\n\nn3"


# Theme coverage (ADR 0035, ADR 0026) -------------------------------------------


def _colour_near(got, want: str) -> bool:
    # grab() renders flat fills and straight 1 px borders without blending,
    # so the sampled pixel is exactly the palette colour.
    return got.getRgb()[:3] == QColor(want).getRgb()[:3]


@pytest.mark.parametrize(
    ("scheme", "pal"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)]
)
def test_footer_and_fields_follow_theme(
    qtbot, use_theme, db_session, mock_main_window, scheme, pal
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    # Start from the other theme so switching to ``scheme`` is a real change.
    apply_theme("light" if scheme == "dark" else "dark")
    qtbot.wait(20)
    apply_theme(scheme)
    qtbot.wait(20)
    # Row 0 of the footer is the divider, so sample just below it.
    footer = _pixel(builder.footer, 8, 6)
    assert _colour_near(footer, pal.toolbar), footer.name()
    save = builder.save_button
    assert _colour_near(_pixel(save, 4, save.height() // 2), pal.accent)
    title = builder.title_edit
    builder.source_edit.setFocus()
    qtbot.wait(20)
    border = _pixel(title, 0, title.height() // 2)
    assert _colour_near(border, pal.input_border), border.name()
    title.setFocus()
    qtbot.wait(20)
    focus = _pixel(title, 0, title.height() // 2)
    assert _colour_near(focus, pal.accent), focus.name()


def test_theme_switch_keeps_code_fonts_and_colours(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    heading = _label(builder, "Edit project")
    label = _label(builder, "Title")
    before = (
        heading.font().pixelSize(),
        label.font(),
        builder.source_help.font(),
        builder.title_edit.font().family(),
        builder.title_edit.font().pixelSize(),
    )
    for scheme, pal in (("light", LIGHT_PALETTE), ("dark", DARK_PALETTE)):
        apply_theme(scheme)
        qtbot.wait(20)
        QApplication.processEvents()
        after = (
            heading.font().pixelSize(),
            label.font(),
            builder.source_help.font(),
            builder.title_edit.font().family(),
            builder.title_edit.font().pixelSize(),
        )
        assert after == before
        footer = _pixel(builder.footer, 8, 6)
        assert _colour_near(footer, pal.toolbar), (scheme, footer.name())
        title = builder.title_edit
        builder.source_edit.setFocus()
        qtbot.wait(20)
        border = _pixel(title, 0, title.height() // 2)
        assert _colour_near(border, pal.input_border), (scheme, border.name())
        save = builder.save_button
        accent = _pixel(save, 4, save.height() // 2)
        assert _colour_near(accent, pal.accent), (scheme, accent.name())


# Undo in Source and Notes (final review) ---------------------------------------


def _all_blocks_at(edit: QTextEdit, percent: float) -> bool:
    block = edit.document().begin()
    while block.isValid():
        if block.blockFormat().lineHeight() != percent:
            return False
        block = block.next()
    return True


def test_empty_notes_undo_redo(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    notes = builder.notes_edit
    percent = builder.NOTES_LINE_HEIGHT * 100
    notes.setFocus()
    QTest.keyClicks(notes, "hello")
    assert notes.document().availableUndoSteps() == 1
    notes.undo()
    assert notes.toPlainText() == ""
    notes.redo()
    assert notes.toPlainText() == "hello"
    notes.selectAll()
    notes.textCursor().removeSelectedText()
    notes.document().clearUndoRedoStacks()
    notes.insertPlainText("1\n2\n3")
    notes.undo()
    assert notes.toPlainText() == ""
    notes.redo()
    assert notes.toPlainText() == "1\n2\n3"
    assert _all_blocks_at(notes, percent)


def test_blank_line_in_notes(qtbot, use_theme, db_session, mock_main_window):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session, notes="a")
    notes = builder.notes_edit
    notes.setFocus()
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    QTest.keyClick(notes, Qt.Key.Key_Return)
    QTest.keyClick(notes, Qt.Key.Key_Return)
    QTest.keyClicks(notes, "b")
    assert notes.toPlainText() == "a\n\nb"


def test_stored_notes_open_without_undo_step(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session, notes="n1\nn2")
    notes = builder.notes_edit
    doc = notes.document()
    assert doc.availableUndoSteps() == 0
    assert not doc.isModified()
    assert _all_blocks_at(notes, builder.NOTES_LINE_HEIGHT * 100)
    notes.setFocus()
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    QTest.keyClicks(notes, "x")
    notes.undo()
    assert notes.toPlainText() == "n1\nn2"


# One-shot caret placement, font builder and layout constants (fix wave 2) -----


def test_reshow_keeps_user_title_selection(
    qtbot, use_theme, db_session, mock_main_window
):
    builder = _shown(qtbot, use_theme, mock_main_window, db_session)
    title = builder.title_edit
    qtbot.wait(20)  # let the open-time caret placement run
    title.setSelection(0, 3)
    builder.dialog.hide()
    builder.dialog.show()
    qtbot.waitExposed(builder.dialog)
    qtbot.wait(20)
    assert title.selectedText() == "Lay"


@pytest.mark.parametrize("kwargs", [{}, {"px": 12, "pt": 12.0}])
def test_font_needs_exactly_one_size(kwargs):
    with pytest.raises(ValueError, match="px or pt"):
        EditProjectDialog._font(**kwargs)


def test_layout_constants(db_session, mock_main_window, qapp):
    project = create_test_project(db_session, name="L", source="s", notes="n")
    builder = EditProjectDialog(mock_main_window, project)
    builder.build()
    margins = builder.body.contentsMargins()
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
        24,
        20,
        24,
        20,
    )
    assert builder.body.spacing() == 16
    heading = _label(builder, "Edit project")
    assert heading.font().pixelSize() == 18
    for text in ("Title", "Source", "Translator", "Notes"):
        assert _label(builder, text).font().pointSizeF() == 12.5
    assert builder.source_help.font().pointSizeF() == 12
    assert builder.title_edit.font().pixelSize() == 17
    for widget in (
        builder.translator_edit,
        builder.source_edit,
        builder.notes_edit,
        builder.cancel_button,
        builder.save_button,
    ):
        assert widget.font().pointSizeF() == 13.5, widget
    for edit, percent in ((builder.source_edit, 150), (builder.notes_edit, 155)):
        assert edit.document().firstBlock().blockFormat().lineHeight() == percent
