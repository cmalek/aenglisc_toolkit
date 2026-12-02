"""A failed change is reported and the screen is rebuilt (ADR 0023 D9)."""

# ruff: noqa: ARG002, PLR2004, S101
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from oeapp.commands import AddNoteCommand, Command, push_command
from oeapp.commands.abstract import CommandLocators
from oeapp.db import get_runtime_session
from oeapp.models.headings import RefusalMixin
from oeapp.models.mixins import SessionMixin
from oeapp.models.project import Project
from oeapp.models.sentence import Sentence
from oeapp.models.token import Token
from oeapp.state import AppContext
from oeapp.ui.change_failure import (
    CHANGE_NOT_SAVED_TEXT,
    UNDO_NOT_DONE_TEXT,
    dialog_not_saved_text,
)
from oeapp.ui.dialogs.note_dialog import NoteDialog
from oeapp.ui.main_window import MainWindow
from oeapp.ui.sentence_card import SentenceCard
from PySide6.QtGui import QGuiApplication, QUndoStack
from PySide6.QtWidgets import QDialog, QMessageBox
from sqlalchemy import text
from structlog.testing import capture_logs

#: Words the warning must never use.
FORBIDDEN_WORDS = (
    "rolled back",
    "transaction",
    "database",
    "exception",
    "Traceback",
    "Backups",
    "Restore",
)

#: A secret built at run time, so no source line in a frame contains it.
SECRET = "SECRET-" + "TEXT"


@pytest.fixture
def mock_services():
    """Mock MigrationService and BackupService."""
    with (
        patch("oeapp.ui.main_window.MigrationService") as mock_mig,
        patch("oeapp.ui.main_window.BackupService") as mock_back,
    ):
        mock_mig.return_value.migrate.return_value = MagicMock(
            migration_version="abc", app_version="1.0.0"
        )
        yield mock_mig, mock_back


@pytest.fixture
def main_window(qapp, db_session, mock_services):
    """Show a MainWindow with a two-sentence project loaded."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning cōm. Hē wæs gōd.",
        name=f"Change Failure {id(db_session)}",
        session=session,
    )
    session.commit()
    window = MainWindow(app_context=AppContext(session=db_session))
    window.app_context.current_project_id = project.id
    window.load_project(project)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    yield window
    window.close()
    window.deleteLater()
    qapp.processEvents()


class Boxes:
    """
    Record every QMessageBox shown and script which button is clicked.

    Args:
        script: Per-show choice: ``"copy"``, ``"ok"`` or ``None`` (Esc).

    """

    def __init__(self, script: list[str | None] | None = None) -> None:
        self.script = list(script or [])
        self.shown: list[QMessageBox] = []
        self.texts: list[str] = []
        self.copy_labels: list[str] = []
        self.events: list[str] | None = None

    def exec(self, box: QMessageBox) -> int:
        """Record ``box`` and click the scripted button."""
        self.shown.append(box)
        self.texts.append(box.text())
        copy = _copy_button(box)
        self.copy_labels.append(copy.text() if copy is not None else "")
        if self.events is not None:
            self.events.append("exec")
        choice = self.script.pop(0) if self.script else "ok"
        if choice == "copy" and copy is not None:
            copy.click()
        elif choice == "ok":
            box.button(QMessageBox.StandardButton.Ok).click()
        return 0


def _copy_button(box: QMessageBox):
    for button in box.buttons():
        if box.buttonRole(button) == QMessageBox.ButtonRole.ActionRole:
            return button
    return None


@pytest.fixture
def boxes(monkeypatch):
    """Capture message boxes instead of showing them."""
    recorder = Boxes()
    monkeypatch.setattr(QMessageBox, "exec", lambda box: recorder.exec(box))
    return recorder


@pytest.fixture
def reloads(main_window, monkeypatch, boxes):
    """Record reload_project calls (and keep them working) in event order."""
    events: list[str] = []
    calls: list[int | None] = []
    boxes.events = events
    original = main_window.reload_project

    def reload_project(sentence_id=None):
        events.append("reload")
        calls.append(sentence_id)
        original(sentence_id=sentence_id)

    monkeypatch.setattr(main_window, "reload_project", reload_project)
    return events, calls


class ScriptedCommand(SessionMixin, Command):
    """
    Command whose ``execute`` and ``undo`` run scripted bodies.

    Args:
        execute: Body run by ``execute``.

    Keyword Args:
        undo: Body run by ``undo``.
        sentence_ids: Locator sentence ids.

    """

    def __init__(self, execute, *, undo=None, sentence_ids=()) -> None:
        self._execute = execute
        self._undo = undo or (lambda: True)
        self._sentence_ids = set(sentence_ids)

    def execute(self) -> bool:
        """Run the scripted body."""
        return self._execute()

    def undo(self) -> bool:
        """Run the scripted undo body."""
        return self._undo()

    def menu_text(self) -> str:
        """Describe the command."""
        return "Scripted change"

    def locators(self) -> CommandLocators:
        """Report the scripted sentence ids."""
        return CommandLocators(sentence_ids=set(self._sentence_ids))


class RefusingCommand(RefusalMixin, SessionMixin, Command):
    """Command that always refuses to protect a heading."""

    def execute(self) -> bool:
        """Refuse."""
        return not self.refuse_unless(legal=False)

    def undo(self) -> bool:
        """Succeed."""
        return True

    def menu_text(self) -> str:
        """Describe the command."""
        return "Refused move"


class RenameProjectCommand(SessionMixin, Command):
    """
    Rename a project, flushing through a frame filed under the home directory.

    Args:
        project_id: Project to rename.
        name: New name.

    """

    def __init__(self, project_id: int, name: str) -> None:
        self.project_id = project_id
        self.name = name

    def execute(self) -> bool:
        """Rename and flush; a duplicate name raises IntegrityError."""
        session = get_runtime_session()
        project = Project.get(self.project_id, session=session)
        assert project is not None
        project.name = self.name
        _call_from_home_frame(session.flush)
        return True

    def undo(self) -> bool:
        """Not used."""
        return True

    def menu_text(self) -> str:
        """Describe the command."""
        return "Rename project"


def _call_from_home_frame(function) -> None:
    """Call ``function`` from a frame whose file lives under the home directory."""
    filename = str(Path.home() / "change-failure-probe" / "frame.py")
    namespace: dict = {}
    exec(compile("def call(f):\n    f()\n", filename, "exec"), namespace)  # noqa: S102
    namespace["call"](function)


def _raise(error: BaseException):
    def body():
        raise error

    return body


def _type(card, text_to_type: str, qtbot) -> None:
    card.translation_edit.setFocus()
    card.translation_edit.moveCursor(
        card.translation_edit.textCursor().MoveOperation.End
    )
    qtbot.keyClicks(card.translation_edit, text_to_type)


def _clipboard_report(main_window, boxes, command) -> str:
    """Fail ``command`` through the app context, copy the report, return it."""
    boxes.script = ["copy", "ok"]
    assert main_window.app_context.push_command(command) is False
    return QGuiApplication.clipboard().text()


# ---------------------------------------------------------------------------
# Undo stack
# ---------------------------------------------------------------------------


def test_a_raising_execute_is_not_left_on_the_undo_stack(qapp, db_session):
    stack = QUndoStack()
    error = RuntimeError("boom")
    command = ScriptedCommand(_raise(error))

    assert push_command(stack, command) is False

    assert stack.count() == 0
    assert command.last_error is error


# ---------------------------------------------------------------------------
# The warning
# ---------------------------------------------------------------------------


def test_failed_change_shows_one_box_after_the_reload(main_window, boxes, reloads):
    events, _calls = reloads
    sentence_id = main_window.sentence_cards[1].sentence.id
    command = ScriptedCommand(
        _raise(RuntimeError("boom")), sentence_ids=[sentence_id]
    )

    assert main_window.app_context.push_command(command) is False

    assert len(boxes.shown) == 1
    box_text = boxes.texts[0]
    assert box_text.startswith(CHANGE_NOT_SAVED_TEXT)
    assert "Error ID: " in box_text
    for word in FORBIDDEN_WORDS:
        assert word.lower() not in box_text.lower()
    assert events == ["reload", "exec"]
    assert reloads[1] == [sentence_id]
    assert command.last_error is None


def test_refusal_shows_no_generic_box_and_no_reload(main_window, boxes, reloads):
    assert main_window.app_context.push_command(RefusingCommand()) is False

    assert boxes.shown == []
    assert reloads[0] == []


def test_failure_with_no_exception_says_so(main_window, boxes):
    report = _clipboard_report(
        main_window, boxes, ScriptedCommand(lambda: False)
    )

    assert "No exception: the command reported failure." in report


def test_copy_button_copies_the_report_and_keeps_the_box_open(main_window, boxes):
    QGuiApplication.clipboard().setText("")
    boxes.script = ["copy", "ok"]
    with patch(
        "oeapp.ui.change_failure.FailureReport.to_clipboard_text",
        autospec=True,
        side_effect=lambda report: f"REPORT {report.error_id}",
    ):
        main_window.app_context.push_command(ScriptedCommand(lambda: False))

    assert len(boxes.shown) == 2
    assert boxes.shown[0] is boxes.shown[1]
    assert boxes.copy_labels == ["Copy Error Report", "Copied"]
    error_id = boxes.texts[0].split("Error ID: ")[1].split()[0]
    assert QGuiApplication.clipboard().text() == f"REPORT {error_id}"


def test_escape_ends_the_copy_loop(main_window, boxes):
    boxes.script = ["copy", None]

    main_window.app_context.push_command(ScriptedCommand(lambda: False))

    assert len(boxes.shown) == 2


# ---------------------------------------------------------------------------
# The report leaves out project text
# ---------------------------------------------------------------------------


def test_report_has_no_project_text_or_sql_parameters(main_window, boxes):
    session = get_runtime_session()
    Project.create(text="Wæs hāl.", name="SECRET-NAME", session=session)
    session.commit()
    project_id = main_window.app_context.current_project_id
    command = RenameProjectCommand(project_id, "SECRET-NAME")

    report = _clipboard_report(main_window, boxes, command)

    error_id = boxes.texts[0].split("Error ID: ")[1].split()[0]
    assert error_id in report
    assert "Rename project" in report
    assert f"project_id={project_id}" in report
    assert "UNIQUE constraint failed: projects.name" in report
    assert "SECRET-NAME" not in report
    assert str(Path.home()) not in report
    assert str(Path.home().resolve()) not in report
    assert "~/change-failure-probe/frame.py" in report


def test_report_allowlist_leaks_nothing_from_any_exception_type(main_window, boxes):
    def chained():
        try:
            raise KeyError(SECRET)
        except KeyError:
            raise RuntimeError("wrapper") from None

    outer = "OUTER-" + "MESSAGE"

    def with_context():
        try:
            raise ValueError(SECRET)
        except ValueError:
            raise LookupError(outer)  # noqa: B904

    reports = [
        _clipboard_report(main_window, boxes, ScriptedCommand(_raise(error)))
        for error in (ValueError(SECRET), KeyError(SECRET))
    ]
    reports.append(_clipboard_report(main_window, boxes, ScriptedCommand(with_context)))
    reports.append(_clipboard_report(main_window, boxes, ScriptedCommand(chained)))

    for report in reports:
        assert SECRET not in report
    assert "builtins.ValueError" in reports[0]
    assert "builtins.KeyError" in reports[1]
    assert "builtins.ValueError" in reports[2]
    assert "builtins.LookupError" in reports[2]
    assert outer not in reports[2]


def test_report_still_appears_when_building_it_fails(main_window, boxes, reloads):
    events, _calls = reloads
    boxes.script = ["copy", "ok"]
    with patch(
        "oeapp.services.failure_report.read_alembic_revision",
        side_effect=RuntimeError("database is locked"),
    ):
        main_window.app_context.push_command(ScriptedCommand(lambda: False))

    assert events[0] == "reload"
    assert "exec" in events
    assert "Schema revision: unknown" in QGuiApplication.clipboard().text()


def test_report_still_appears_when_the_whole_builder_fails(main_window, boxes, reloads):
    events, _calls = reloads
    with patch(
        "oeapp.ui.change_failure.FailureReportBuilder.build",
        side_effect=RuntimeError("broken"),
    ):
        main_window.app_context.push_command(ScriptedCommand(lambda: False))

    assert events == ["reload", "exec"]
    assert boxes.texts[0].startswith(CHANGE_NOT_SAVED_TEXT)


def test_log_record_matches_the_report(main_window, boxes):
    project_id = main_window.app_context.current_project_id
    error = RuntimeError("boom")
    with capture_logs() as logs:
        main_window.app_context.push_command(ScriptedCommand(_raise(error)))

    errors = [log for log in logs if log.get("log_level") == "error"]
    assert len(errors) == 1
    record = errors[0]
    assert record["event"] == "change.failed"
    error_id = boxes.texts[0].split("Error ID: ")[1].split()[0]
    assert record["error_id"] == error_id
    assert record["exc_info"] is error
    assert record["ids"]["project_id"] == project_id
    assert isinstance(record["recent_actions"], list)
    assert "ScriptedCommand" in record["action"]


# ---------------------------------------------------------------------------
# Failed edits
# ---------------------------------------------------------------------------


def _fail_sentence_save(monkeypatch) -> None:
    def raiser(self):
        raise RuntimeError("disk full")

    monkeypatch.setattr(Sentence, "save", raiser)


def test_failed_edit_puts_the_typed_text_in_the_details(
    main_window, boxes, qtbot, monkeypatch
):
    card = main_window.sentence_cards[0]
    _fail_sentence_save(monkeypatch)

    _type(card, "q", qtbot)

    assert len(boxes.shown) == 1
    assert boxes.shown[0].detailedText() == "q"


def test_failed_old_english_save_puts_the_typed_text_in_the_details(
    main_window, boxes, monkeypatch, qapp, fresh_session
):
    card = main_window.sentence_cards[0]
    sentence_id = card.sentence.id
    original = card.sentence.text_oe

    def raiser(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(Token, "update_from_sentence", raiser)
    card.enter_edit_mode()
    card.oe_text_edit.setPlainText("Se cyning fōr.")
    card.save_oe_button.click()
    qapp.processEvents()

    assert len(boxes.shown) == 1
    assert "Se cyning fōr." in boxes.shown[0].detailedText()
    assert main_window._edit_mode_count == 0
    assert main_window.search_input.isEnabled()
    saved = fresh_session.execute(
        text("SELECT text_oe FROM sentences WHERE id = :id"), {"id": sentence_id}
    ).scalar_one()
    assert saved == original
    assert main_window.sentence_cards[0].oe_text_edit.toPlainText() == original


def test_screen_and_database_agree_after_a_failed_edit(
    main_window, boxes, qtbot, monkeypatch, qapp, fresh_session
):
    card = main_window.sentence_cards[0]
    sentence_id = card.sentence.id
    original = card.sentence.text_modern or ""
    stack = main_window.app_context.undo_stack
    count, index = stack.count(), stack.index()
    _fail_sentence_save(monkeypatch)

    _type(card, "q", qtbot)
    qapp.processEvents()

    fresh = main_window.sentence_cards[0]
    assert fresh is not card
    assert fresh.translation_edit.toPlainText() == original
    saved = fresh_session.execute(
        text("SELECT text_modern FROM sentences WHERE id = :id"),
        {"id": sentence_id},
    ).scalar_one()
    assert (saved or "") == original
    assert (stack.count(), stack.index()) == (count, index)
    main_window.app_context.undo()
    assert (stack.count(), stack.index()) == (count, index)
    assert len(boxes.shown) == 1


def test_failed_undo_says_work_is_as_it_was_and_does_not_reload(
    main_window, boxes, reloads
):
    command = ScriptedCommand(lambda: True, undo=_raise(RuntimeError("boom")))
    assert main_window.app_context.push_command(command) is True

    main_window.app_context.undo()

    assert len(boxes.shown) == 1
    assert boxes.texts[0].startswith(UNDO_NOT_DONE_TEXT)
    assert reloads[0] == ["exec"]
    stack = main_window.app_context.undo_stack
    assert (stack.count(), stack.index()) == (1, 1)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------


def test_dialog_failure_keeps_the_dialog_open_and_does_not_reload(
    main_window, boxes, reloads, monkeypatch
):
    session = get_runtime_session()
    card = main_window.sentence_cards[0]
    tokens = sorted(card.sentence.tokens, key=lambda token: token.order_index)
    dialog = NoteDialog(card.sentence, tokens[0].id, tokens[0].id, parent=card)
    dialog.note_text_edit.setPlainText("My note")
    real_commit = session.commit
    failures = [RuntimeError("disk full")]

    def commit():
        if failures:
            raise failures.pop()
        real_commit()

    monkeypatch.setattr(session, "commit", commit)

    dialog._on_save_clicked()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert len(boxes.shown) == 1
    assert boxes.texts[0].startswith(dialog_not_saved_text("note"))
    assert reloads[0] == ["exec"]
    later = AddNoteCommand(
        sentence_id=card.sentence.id,
        start_token_id=tokens[0].id,
        end_token_id=tokens[0].id,
        note_text="Later",
    )
    assert main_window.app_context.push_command(later) is True


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------


def test_nested_failure_during_report_shows_one_box(main_window, boxes, monkeypatch):
    context = main_window.app_context

    def reload_project(sentence_id=None):
        context.push_command(ScriptedCommand(_raise(RuntimeError("again"))))

    monkeypatch.setattr(main_window, "reload_project", reload_project)

    context.push_command(ScriptedCommand(_raise(RuntimeError("first"))))

    assert len(boxes.shown) == 1


def test_card_push_without_a_main_window_falls_back_to_the_plain_push(
    qapp, db_session, sample_project, mock_main_window, boxes
):
    get_runtime_session().commit()
    sentence = sample_project.sentences[0]
    stack = QUndoStack()
    card = SentenceCard(sentence, undo_stack=stack, main_window=mock_main_window)
    card.main_window = None
    command = ScriptedCommand(lambda: True)
    with patch(
        "oeapp.ui.sentence_card.push_command", return_value=False
    ) as plain_push:
        assert card.push(command) is False

    plain_push.assert_called_once_with(stack, command)
    assert boxes.shown == []
