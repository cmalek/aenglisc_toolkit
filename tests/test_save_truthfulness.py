"""Saving and quitting tell the truth (ADR 0023 D10)."""

# ruff: noqa: ARG001, PLR2004, S101
from unittest.mock import MagicMock, patch

import pytest
from oeapp import db as oeapp_db
from oeapp.commands import AddNoteCommand
from oeapp.db import get_runtime_session, pop_ui_db_busy, push_ui_db_busy
from oeapp.models.note import Note
from oeapp.models.project import Project
from oeapp.services.autosave import AutosaveService
from oeapp.state import AppContext
from oeapp.ui import main_window as main_window_module
from oeapp.ui.change_failure import SAVE_FAILED_TEXT
from oeapp.ui.main_window import MainWindow
from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtWidgets import QMessageBox
from sqlalchemy import event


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
def boxes(monkeypatch):
    """Capture message boxes instead of showing them; every box clicks OK."""
    shown: list[str] = []

    def fake_exec(box: QMessageBox) -> int:
        shown.append(box.text())
        return int(QMessageBox.StandardButton.Ok)

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    return shown


@pytest.fixture
def asked(monkeypatch):
    """Record each quit prompt; answer with ``asked.answer`` (default: keep working)."""

    class Prompts(list):
        answer = False

    prompts = Prompts()

    def confirm(parent) -> bool:
        prompts.append(parent)
        return prompts.answer

    monkeypatch.setattr(main_window_module, "confirm_quit_with_unsaved", confirm)
    return prompts


@pytest.fixture
def main_window(qapp, db_session, mock_services, boxes, asked):
    """Show a MainWindow with a two-sentence project loaded."""
    session = get_runtime_session()
    project = Project.create(
        text="Se cyning cōm. Hē wæs gōd.",
        name=f"Save Truth {id(db_session)}",
        session=session,
    )
    session.commit()
    window = MainWindow(app_context=AppContext(session=db_session))
    window.app_context.current_project_id = project.id
    window.load_project(project)
    window.show()
    qapp.processEvents()
    yield window
    window.close()
    window.deleteLater()
    qapp.processEvents()


@pytest.fixture
def reloads(main_window, monkeypatch):
    """Record reload_project calls and keep them working."""
    calls: list[int | None] = []
    original = main_window.reload_project

    def reload_project(sentence_id=None):
        calls.append(sentence_id)
        original(sentence_id=sentence_id)

    monkeypatch.setattr(main_window, "reload_project", reload_project)
    return calls


@pytest.fixture
def status_messages(main_window):
    """Record every status bar message."""
    messages: list[str] = []
    main_window.statusBar().messageChanged.connect(messages.append)
    return messages


def _break_the_next_save(main_window) -> None:
    """Add a duplicate project so the next save's flush raises IntegrityError."""
    session = get_runtime_session()
    project = Project.get(main_window.app_context.current_project_id, session=session)
    assert project is not None
    session.add(Project(name=project.name))


def _run_autosave(main_window) -> None:
    """Trigger the autosave and let its debounce timer fire."""
    service = main_window.autosave_service
    service.debounce_ms = 1
    service.trigger()
    timer = QElapsedTimer()
    timer.start()
    while service._pending and timer.elapsed() < 2000:
        QCoreApplication.processEvents()
    assert not service._pending


@pytest.mark.enable_autosave
def test_failed_autosave_rolls_back_reports_and_reloads(main_window, reloads, boxes):
    failures: list[object] = []
    main_window.autosave_service.failed.connect(failures.append)
    _break_the_next_save(main_window)

    _run_autosave(main_window)

    assert len(failures) == 1
    assert len(reloads) == 1
    assert len(boxes) == 1
    assert boxes[0].startswith(SAVE_FAILED_TEXT)
    assert main_window.autosave_service.has_unsaved is False
    card = main_window.sentence_cards[0]
    token = card.sentence.tokens[0]
    later = AddNoteCommand(
        sentence_id=card.sentence.id,
        start_token_id=token.id,
        end_token_id=token.id,
        note_text="Later",
    )
    assert main_window.app_context.push_command(later) is True
    assert get_runtime_session().get(Note, later.note_id) is not None


def test_cancel_clears_the_failed_state(qapp):
    error = RuntimeError("disk full")
    service = AutosaveService(MagicMock(side_effect=error))

    assert service.save_now() is False
    assert service.has_unsaved is True
    assert service.last_error is error

    service.cancel()

    assert service.has_unsaved is False
    assert service.last_error is None


@pytest.mark.enable_autosave
def test_saved_message_only_after_a_successful_commit(
    main_window, status_messages, boxes
):
    session = get_runtime_session()
    order: list[str] = []
    event.listen(session, "after_commit", lambda _s: order.append("commit"))
    main_window.statusBar().messageChanged.connect(order.append)
    _break_the_next_save(main_window)

    _run_autosave(main_window)

    assert "Saved" not in status_messages
    _run_autosave(main_window)
    assert "Saved" in order
    assert "commit" in order[: order.index("Saved")]


def test_project_workspace_save_does_not_claim_saved_on_failure(
    main_window, status_messages, boxes
):
    _break_the_next_save(main_window)

    main_window.project_ui.save()

    assert "Project saved" not in status_messages
    assert len(boxes) == 1
    main_window.project_ui.save()
    assert "Project saved" in status_messages


def test_quit_with_a_failing_save_and_keep_working_leaves_the_window_intact(
    main_window, reloads, asked, boxes
):
    asked.answer = False
    _break_the_next_save(main_window)

    assert main_window.close() is False

    assert len(asked) == 1
    assert main_window.isVisible()
    assert main_window.autosave_service is not None
    assert main_window.backup_timer is not None
    assert len(reloads) == 1
    assert main_window._closing is False
    assert boxes == []
    assert not get_runtime_session().new


def test_quit_with_a_failing_save_and_quit_anyway_closes_and_tears_down(
    main_window, asked, boxes
):
    asked.answer = True
    _break_the_next_save(main_window)

    assert main_window.close() is True

    assert len(asked) == 1
    assert not main_window.isVisible()
    assert main_window.autosave_service is None
    assert main_window.backup_timer is None
    assert boxes == []
    assert not get_runtime_session().new


def test_quit_with_nothing_unsaved_closes_without_asking_or_committing(
    main_window, asked, boxes
):
    commits: list[object] = []
    event.listen(get_runtime_session(), "after_commit", commits.append)

    assert main_window.close() is True

    assert asked == []
    assert commits == []
    assert boxes == []
    assert main_window.autosave_service is None


def test_quit_while_a_background_task_runs_waits_then_closes(
    main_window, status_messages, asked, boxes
):
    callbacks_before = len(oeapp_db._UI_DB_IDLE)
    push_ui_db_busy()
    try:
        assert main_window.close() is False
        assert main_window.close() is False
        assert main_window.isVisible()
        assert main_window.autosave_service is not None
        assert len(oeapp_db._UI_DB_IDLE) == callbacks_before + 1
        assert (
            "Finishing a background task. The window will close when it is done."
            in status_messages
        )
    finally:
        pop_ui_db_busy()

    assert not main_window.isVisible()
    assert main_window.autosave_service is None
    assert len(oeapp_db._UI_DB_IDLE) == callbacks_before
    assert asked == []
    assert boxes == []
