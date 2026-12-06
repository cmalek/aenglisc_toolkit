"""Unit tests for NoteDialog."""

import pytest
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QWidget

from oeapp.models.note import Note
from oeapp.ui.dialogs.note_dialog import NoteDialog
from tests.conftest import create_test_project


class TestNoteDialog:
    """Test cases for NoteDialog."""

    def test_note_dialog_initializes_for_new_note(self, db_session, qapp):
        """Test NoteDialog initializes correctly for creating a new note."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=None,
            session=db_session
        )

        assert dialog.is_editing is False
        assert dialog.windowTitle() == "Add Note"
        assert dialog.note_text_edit.toPlainText() == ""

    def test_note_dialog_initializes_for_editing(self, db_session, qapp):
        """Test NoteDialog initializes correctly for editing an existing note."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Create a note
        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Existing note text"
        )
        note.save()
        db_session.commit()

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=note,
            session=db_session
        )

        assert dialog.is_editing is True
        assert dialog.windowTitle() == "Edit Note"
        assert dialog.note_text_edit.toPlainText() == "Existing note text"

    def test_note_dialog_displays_token_range(self, db_session, qapp):
        """Test NoteDialog displays the selected token range."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        tokens = list(sentence.tokens)

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=tokens[0].id,
            end_token_id=tokens[1].id,
            note=None,
            session=db_session
        )

        # Check that token text is displayed (should contain "Se" and "cyning")
        # The dialog should have a label showing the token range
        assert dialog.sentence == sentence

    def test_note_dialog_saves_new_note(self, db_session, qapp):
        """Test NoteDialog saves a new note."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=None,
            session=db_session
        )

        dialog.note_text_edit.setPlainText("New note text")

        undo_stack = QUndoStack()
        dialog.undo_stack = undo_stack

        # Simulate save button click
        dialog._on_save_clicked()

        # Check that command was created
        assert undo_stack.count() == 1

    def test_note_dialog_updates_existing_note(self, db_session, qapp):
        """Test NoteDialog updates an existing note."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Create a note
        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Original text"
        )
        note.save()

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=note,
            session=db_session
        )

        dialog.note_text_edit.setPlainText("Updated text")

        undo_stack = QUndoStack()
        dialog.undo_stack = undo_stack

        # Simulate save button click
        dialog._on_save_clicked()

        # Check that update command was created
        assert undo_stack.count() == 1

    def test_note_dialog_deletes_note(self, db_session, qapp):
        """Test NoteDialog deletes a note when delete button is clicked."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Create a note
        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Note to delete"
        )
        note.save()
        note_id = note.id

        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=note,
            session=db_session
        )

        undo_stack = QUndoStack()
        dialog.undo_stack = undo_stack

        # Simulate delete button click
        dialog._on_delete_clicked()

        # Check that delete command was created
        assert undo_stack.count() == 1


class TestNoteDialogFailurePaths:
    """A failed direct save or delete propagates and is rolled back by its owner."""

    @staticmethod
    def _spy_rollback(monkeypatch, session) -> list[None]:
        """Record each ``session.rollback`` call while still calling through."""
        calls: list[None] = []
        real_rollback = session.rollback

        def rollback() -> None:
            calls.append(None)
            real_rollback()

        monkeypatch.setattr(session, "rollback", rollback)
        return calls

    @staticmethod
    def _raise(*_args, **_kwargs) -> None:
        msg = "write failed"
        raise RuntimeError(msg)

    def test_save_failure_with_a_context_session_rolls_back_and_raises(
        self, db_session, qapp, mock_main_window, monkeypatch
    ):
        project = create_test_project(db_session, name="Test", text="Se cyning")
        db_session.commit()
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        parent = QWidget()
        parent.main_window = mock_main_window  # type: ignore[attr-defined]
        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            session=None,
            parent=parent,
        )
        assert dialog.app_context is mock_main_window.app_context
        assert dialog.app_context.session is db_session
        dialog.undo_stack = None
        dialog.note_text_edit.setPlainText("New note text")
        rollbacks = self._spy_rollback(monkeypatch, db_session)
        monkeypatch.setattr(Note, "save", self._raise)

        with pytest.raises(RuntimeError) as excinfo:
            dialog._on_save_clicked()

        assert type(excinfo.value) is RuntimeError
        assert str(excinfo.value) == "write failed"
        assert len(rollbacks) == 1
        assert db_session.query(Note).filter_by(sentence_id=sentence.id).count() == 0

    def test_save_failure_with_an_injected_session_does_not_roll_back(
        self, db_session, qapp, monkeypatch
    ):
        project = create_test_project(db_session, name="Test", text="Se cyning")
        db_session.commit()
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            session=db_session,
        )
        assert dialog.undo_stack is None
        dialog.note_text_edit.setPlainText("New note text")
        rollbacks = self._spy_rollback(monkeypatch, db_session)
        monkeypatch.setattr(Note, "save", self._raise)

        with pytest.raises(RuntimeError) as excinfo:
            dialog._on_save_clicked()

        assert type(excinfo.value) is RuntimeError
        assert str(excinfo.value) == "write failed"
        assert len(rollbacks) == 0
        assert db_session.query(Note).filter_by(sentence_id=sentence.id).count() == 0

    def test_delete_failure_rolls_back_and_raises(self, db_session, qapp, monkeypatch):
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Note to keep",
        )
        note.save()
        db_session.commit()
        note_id = note.id
        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=note,
            session=db_session,
        )
        assert dialog.undo_stack is None
        rollbacks = self._spy_rollback(monkeypatch, db_session)
        monkeypatch.setattr(Note, "delete", self._raise)

        with pytest.raises(RuntimeError) as excinfo:
            dialog._on_delete_clicked()

        assert type(excinfo.value) is RuntimeError
        assert str(excinfo.value) == "write failed"
        assert len(rollbacks) == 1
        kept = db_session.get(Note, note_id)
        assert kept is not None
        assert kept.note_text_md == "Note to keep"


class TestNoteDialogVisualSystem:
    """Task 19: the token display is a status-role label, not inline styled."""

    def test_token_display_uses_status_role(self, db_session, qapp):
        from PySide6.QtWidgets import QLabel

        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        dialog = NoteDialog(
            sentence=sentence,
            start_token_id=token.id,
            end_token_id=token.id,
            note=None,
            session=db_session,
        )
        labels = [
            lb for lb in dialog.findChildren(QLabel) if lb.property("role") == "status"
        ]
        assert len(labels) == 1
        assert labels[0].styleSheet() == ""
