"""Unit tests for commands pushed onto a QUndoStack."""

import pytest
from oeapp.commands import (
    AddNoteCommand,
    AnnotateTokenCommand,
    DeleteNoteCommand,
    SplitParagraphCommand,
    UpdateNoteCommand,
    push_command,
)
from oeapp.db import get_runtime_session
from oeapp.models.annotation import Annotation
from oeapp.models.idiom import Idiom
from oeapp.models.note import Note
from oeapp.models.sentence import Sentence
from oeapp.models.token import Token


class TestUndoStackCommands:
    """Test cases for commands run through the undo stack."""

    def test_execute_and_undo_new_annotation(self, command_setup):
        """Test executing and undoing a new annotation."""
        setup = command_setup
        token_id = setup["token_id"]
        undo_stack = setup["undo_stack"]
        session = setup["session"]

        before = dict.fromkeys(
            [
                "pos",
                "gender",
                "number",
                "case",
                "declension",
                "article_type",
                "pronoun_type",
                "pronoun_number",
                "verb_class",
                "verb_tense",
                "verb_person",
                "verb_mood",
                "verb_aspect",
                "verb_form",
                "verb_direct_object_case",
                "prep_case",
                "adjective_inflection",
                "adjective_degree",
                "conjunction_type",
                "adverb_degree",
                "last_inferred_json",
                "modern_english_meaning",
                "sense",
                "root",
                "confidence",
                "updated_at",
            ]
        )
        after = before.copy()
        after.update(
            {
                "pos": "R",
                "gender": "m",
                "number": "s",
                "case": "n",
                "pronoun_type": "d",
                "confidence": 95,
            }
        )

        command = AnnotateTokenCommand(token_id=token_id, before=before, after=after)

        # Execute command
        assert push_command(undo_stack, command)

        # Verify annotation was created
        annotation = session.get(Annotation, token_id)
        assert annotation is not None
        assert annotation.pos == "R"
        assert annotation.gender == "m"
        assert annotation.number == "s"
        assert annotation.case == "n"
        assert annotation.pronoun_type == "d"
        assert annotation.confidence == 95

        # Undo command
        undo_stack.undo()

        # Verify annotation was reset to before state (empty values)
        annotation = session.get(Annotation, token_id)
        assert annotation is not None
        assert annotation.pos is None
        assert annotation.gender is None
        assert annotation.number is None
        assert annotation.case is None
        assert annotation.pronoun_type is None
        assert annotation.confidence is None

    def test_execute_and_undo_update_annotation(self, command_setup, db_session):
        """Test executing and undoing an annotation update."""
        setup = command_setup
        token_id = setup["token_id"]
        undo_stack = setup["undo_stack"]
        session = setup["session"]

        # Get or create initial annotation
        annotation = session.get(Annotation, token_id)
        if annotation is None:
            annotation = Annotation(token_id=token_id)
            annotation.save()
        annotation.pos = "R"
        annotation.gender = "m"
        annotation.number = "s"
        annotation.case = "n"
        annotation.pronoun_type = "d"
        annotation.confidence = 80
        annotation.save()

        # Create command to update annotation
        before = {
            "pos": "R",
            "gender": "m",
            "number": "s",
            "case": "n",
            "declension": None,
            "article_type": None,
            "pronoun_type": "d",
            "pronoun_number": None,
            "verb_class": None,
            "verb_tense": None,
            "verb_person": None,
            "verb_mood": None,
            "verb_aspect": None,
            "verb_form": None,
            "verb_direct_object_case": None,
            "prep_case": None,
            "adjective_inflection": None,
            "adjective_degree": None,
            "conjunction_type": None,
            "adverb_degree": None,
            "confidence": 80,
        }
        after = before.copy()
        after.update(
            {
                "case": "a",  # Changed from nominative to accusative
                "confidence": 60,  # Lower confidence
            }
        )

        command = AnnotateTokenCommand(token_id=token_id, before=before, after=after)

        # Execute command
        assert push_command(undo_stack, command)

        # Verify annotation was updated
        annotation = session.get(Annotation, token_id)
        assert annotation.case == "a"
        assert annotation.confidence == 60

        # Undo command
        undo_stack.undo()

        # Verify annotation was restored
        annotation = session.get(Annotation, token_id)
        assert annotation.case == "n"
        assert annotation.confidence == 80

    def test_redo_after_undo(self, command_setup):
        """Test redo functionality after undo."""
        setup = command_setup
        token_id = setup["token_id"]
        undo_stack = setup["undo_stack"]
        session = setup["session"]

        before = dict.fromkeys(
            [
                "pos",
                "gender",
                "number",
                "case",
                "declension",
                "article_type",
                "pronoun_type",
                "pronoun_number",
                "verb_class",
                "verb_tense",
                "verb_person",
                "verb_mood",
                "verb_aspect",
                "verb_form",
                "verb_direct_object_case",
                "prep_case",
                "adjective_inflection",
                "adjective_degree",
                "conjunction_type",
                "adverb_degree",
                "confidence",
                "last_inferred_json",
                "modern_english_meaning",
                "sense",
                "root",
            ]
        )
        after = before.copy()
        after.update(
            {
                "pos": "N",
                "gender": "m",
                "number": "s",
                "case": "n",
                "declension": "s",
                "confidence": 100,
            }
        )

        command = AnnotateTokenCommand(token_id, before, after)
        push_command(undo_stack, command)

        # Undo
        undo_stack.undo()
        annotation = session.get(Annotation, token_id)
        assert annotation.pos is None

        # Redo
        undo_stack.redo()

        # Verify annotation is back
        annotation = session.get(Annotation, token_id)
        assert annotation.pos == "N"
        assert annotation.gender == "m"

    def test_multiple_commands_undo_order(self, command_setup):
        """Test that multiple commands are undone in reverse order."""
        setup = command_setup
        token_id = setup["token_id"]
        sentence_id = setup["sentence_id"]
        undo_stack = setup["undo_stack"]
        session = setup["session"]

        tokens = Token.list(sentence_id, session=session)
        if len(tokens) < 2:
            token2 = Token(sentence_id=sentence_id, order_index=1, surface="cyning")
            token2.save()
            token_id_2 = token2.id
        else:
            token_id_2 = tokens[1].id

        before = dict.fromkeys(
            [
                "pos",
                "gender",
                "number",
                "case",
                "declension",
                "article_type",
                "pronoun_type",
                "pronoun_number",
                "verb_class",
                "verb_tense",
                "verb_person",
                "verb_mood",
                "verb_aspect",
                "verb_form",
                "verb_direct_object_case",
                "prep_case",
                "adjective_inflection",
                "adjective_degree",
                "conjunction_type",
                "adverb_degree",
                "confidence",
                "last_inferred_json",
                "modern_english_meaning",
                "sense",
                "root",
            ]
        )

        after1 = before.copy()
        after1.update(
            {
                "pos": "R",
                "gender": "m",
                "number": "s",
                "case": "n",
                "pronoun_type": "d",
                "confidence": 100,
            }
        )

        after2 = before.copy()
        after2.update(
            {
                "pos": "N",
                "gender": "m",
                "number": "s",
                "case": "n",
                "declension": "s",
                "confidence": 100,
            }
        )

        command1 = AnnotateTokenCommand(token_id, before, after1)
        command2 = AnnotateTokenCommand(token_id_2, before, after2)

        push_command(undo_stack, command1)
        push_command(undo_stack, command2)

        # Undo once - should undo second command
        undo_stack.undo()
        annotation2 = session.get(Annotation, token_id_2)
        assert annotation2.pos is None
        annotation1 = session.get(Annotation, token_id)
        assert annotation1.pos == "R"

        # Undo again - should undo first command
        undo_stack.undo()
        annotation1 = session.get(Annotation, token_id)
        assert annotation1.pos is None

    def test_can_undo_can_redo(self, command_setup):
        """Test canUndo and canRedo state tracking."""
        undo_stack = command_setup["undo_stack"]
        token_id = command_setup["token_id"]

        assert not undo_stack.canUndo()
        assert not undo_stack.canRedo()

        before = dict.fromkeys(
            [
                "pos",
                "gender",
                "number",
                "case",
                "declension",
                "article_type",
                "pronoun_type",
                "pronoun_number",
                "verb_class",
                "verb_tense",
                "verb_person",
                "verb_mood",
                "verb_aspect",
                "verb_form",
                "verb_direct_object_case",
                "prep_case",
                "adjective_inflection",
                "adjective_degree",
                "conjunction_type",
                "adverb_degree",
                "confidence",
                "last_inferred_json",
                "modern_english_meaning",
                "sense",
                "root",
            ]
        )
        after = before.copy()
        after.update(
            {"pos": "N", "gender": "m", "number": "s", "case": "n", "confidence": 100}
        )

        command = AnnotateTokenCommand(token_id, before, after)
        push_command(undo_stack, command)

        assert undo_stack.canUndo()
        assert not undo_stack.canRedo()

        undo_stack.undo()
        assert not undo_stack.canUndo()
        assert undo_stack.canRedo()

        undo_stack.redo()
        assert undo_stack.canUndo()
        assert not undo_stack.canRedo()

    def test_execute_creates_new_idiom_and_annotation(self, command_setup):
        """A new_idiom is persisted, linked, and refreshes the sentence collections."""
        from oeapp.models.sentence import Sentence
        from oeapp.models.token import Token

        setup = command_setup
        undo_stack = setup["undo_stack"]
        session = setup["session"]
        sentence_id = setup["sentence_id"]

        tokens = Token.list(sentence_id, session=session)
        assert len(tokens) >= 2
        start_token, end_token = tokens[0], tokens[1]

        new_idiom = Idiom(
            sentence_id=sentence_id,
            start_token_id=start_token.id,
            end_token_id=end_token.id,
        )

        before = {"pos": None, "confidence": None}
        after = {"pos": "N", "confidence": 90}

        command = AnnotateTokenCommand(
            before=before,
            after=after,
            new_idiom=new_idiom,
            sentence_id=sentence_id,
        )

        assert push_command(undo_stack, command)

        # The idiom was persisted and given a real id.
        assert new_idiom.id is not None
        assert command.idiom_id == new_idiom.id

        # The annotation was created and linked to the new idiom.
        annotation = Annotation.get_by_idiom(new_idiom.id, session=session)
        assert annotation is not None
        assert annotation.pos == "N"
        assert annotation.confidence == 90

        # The sentence's idiom/token collections were refreshed in-session.
        sentence = Sentence.get(sentence_id, session=session)
        assert any(i.id == new_idiom.id for i in sentence.idioms)

    def test_undo_new_idiom_deletes_idiom_and_annotation(self, command_setup):
        """Undoing a new-idiom annotation deletes the idiom (annotation cascades)."""
        session = get_runtime_session()
        from oeapp.models.token import Token

        setup = command_setup
        undo_stack = setup["undo_stack"]
        sentence_id = setup["sentence_id"]

        tokens = Token.list(sentence_id, session=session)
        start_token, end_token = tokens[0], tokens[1]

        new_idiom = Idiom(
            sentence_id=sentence_id,
            start_token_id=start_token.id,
            end_token_id=end_token.id,
        )

        command = AnnotateTokenCommand(
            before={"pos": None},
            after={"pos": "N"},
            new_idiom=new_idiom,
            sentence_id=sentence_id,
        )

        assert push_command(undo_stack, command)
        created_idiom_id = command.idiom_id

        undo_stack.undo()

        assert Idiom.get(created_idiom_id, session=session) is None
        assert Annotation.get_by_idiom(created_idiom_id, session=session) is None

        # The delete must be committed, not just flushed: a later rollback
        # elsewhere in the app must not resurrect the "deleted" idiom row.
        get_runtime_session().rollback()

        assert Idiom.get(created_idiom_id, session=session) is None
        assert Annotation.get_by_idiom(created_idiom_id, session=session) is None

    def test_redo_new_idiom_recreates_idiom_and_annotation(self, command_setup):
        """Redo after undo must recreate the idiom, not reuse the deleted row's id."""
        session = get_runtime_session()
        from oeapp.models.token import Token

        setup = command_setup
        undo_stack = setup["undo_stack"]
        sentence_id = setup["sentence_id"]

        tokens = Token.list(sentence_id, session=session)
        start_token, end_token = tokens[0], tokens[1]

        new_idiom = Idiom(
            sentence_id=sentence_id,
            start_token_id=start_token.id,
            end_token_id=end_token.id,
        )

        command = AnnotateTokenCommand(
            before={"pos": None},
            after={"pos": "N"},
            new_idiom=new_idiom,
            sentence_id=sentence_id,
        )

        assert push_command(undo_stack, command)
        first_idiom_id = command.idiom_id

        undo_stack.undo()
        assert Idiom.get(first_idiom_id, session=session) is None

        undo_stack.redo()

        # Redo must have created a *new* idiom row (old id is gone for good).
        assert command.idiom_id is not None
        recreated = Idiom.get(command.idiom_id, session=session)
        assert recreated is not None
        annotation = Annotation.get_by_idiom(command.idiom_id, session=session)
        assert annotation is not None
        assert annotation.pos == "N"


class TestAddNoteCommand:
    """Test cases for AddNoteCommand."""

    def test_execute_creates_note(self, command_setup):
        """Test execute() creates note."""
        session = get_runtime_session()
        setup = command_setup
        sentence_id = setup["sentence_id"]

        tokens = Token.list(sentence_id, session=session)
        start_token_id = tokens[0].id
        end_token_id = tokens[1].id if len(tokens) > 1 else tokens[0].id

        command = AddNoteCommand(
            sentence_id=sentence_id,
            start_token_id=start_token_id,
            end_token_id=end_token_id,
            note_text="Test note",
        )

        assert command.execute()
        assert command.note_id is not None

        note = Note.get(command.note_id, session=session)
        assert note is not None
        assert note.note_text_md == "Test note"

    def test_undo_deletes_note(self, db_session, command_setup):
        """Test undo() deletes note."""
        session = get_runtime_session()
        setup = command_setup
        sentence_id = setup["sentence_id"]

        tokens = Token.list(sentence_id, session=session)
        start_token_id = tokens[0].id
        end_token_id = tokens[0].id

        command = AddNoteCommand(
            sentence_id=sentence_id,
            start_token_id=start_token_id,
            end_token_id=end_token_id,
            note_text="Test note",
        )
        command.execute()
        note_id = command.note_id

        assert command.undo()
        assert Note.get(note_id, session=session) is None


class TestUpdateNoteCommand:
    """Test cases for UpdateNoteCommand."""

    @pytest.fixture
    def note_setup(self, db_session, command_setup):
        """Set up a note for update tests."""
        setup = command_setup
        session = db_session
        sentence_id = setup["sentence_id"]
        token_id = setup["token_id"]

        note = Note(
            sentence_id=sentence_id,
            start_token=token_id,
            end_token=token_id,
            note_text_md="Original note",
        )
        note.save()
        setup["note_id"] = note.id
        return setup

    def test_execute_updates_note(self, note_setup):
        """Test execute() updates note."""
        session = get_runtime_session()
        setup = note_setup
        note_id = setup["note_id"]
        token_id = setup["token_id"]

        note = Note.get(note_id, session=session)
        original_text = note.note_text_md

        command = UpdateNoteCommand(
            note_id=note_id,
            before_text=original_text,
            after_text="Updated note",
            before_start_token=token_id,
            before_end_token=token_id,
            after_start_token=token_id,
            after_end_token=token_id,
        )

        assert command.execute()
        assert Note.get(note_id, session=session).note_text_md == "Updated note"

    def test_undo_restores_note(self, note_setup):
        """Test undo() restores original note text."""
        session = get_runtime_session()
        setup = note_setup
        note_id = setup["note_id"]
        token_id = setup["token_id"]

        note = Note.get(note_id, session=session)
        original_text = note.note_text_md

        command = UpdateNoteCommand(
            note_id=note_id,
            before_text=original_text,
            after_text="Updated note",
            before_start_token=token_id,
            before_end_token=token_id,
            after_start_token=token_id,
            after_end_token=token_id,
        )
        command.execute()
        assert command.undo()
        assert Note.get(note_id, session=session).note_text_md == original_text


class TestDeleteNoteCommand:
    """Test cases for DeleteNoteCommand."""

    @pytest.fixture
    def note_setup(self, command_setup):
        """Set up a note for delete tests."""
        setup = command_setup
        session = setup["session"]
        sentence_id = setup["sentence_id"]
        token_id = setup["token_id"]

        note = Note(
            sentence_id=sentence_id,
            start_token=token_id,
            end_token=token_id,
            note_text_md="Note to delete",
        )
        note.save()
        setup["note_id"] = note.id
        return setup

    def test_execute_deletes_note(self, note_setup):
        """Test execute() deletes note."""
        session = get_runtime_session()
        note_id = note_setup["note_id"]
        command = DeleteNoteCommand(note_id=note_id)
        assert command.execute()
        assert Note.get(note_id, session=session) is None

    def test_undo_restores_note(self, note_setup):
        """Test undo() restores deleted note."""
        session = get_runtime_session()
        note_id = note_setup["note_id"]
        command = DeleteNoteCommand(note_id=note_id)
        command.execute()
        assert command.undo()
        note = Note.get(note_id, session=session)
        assert note is not None
        assert note.note_text_md == "Note to delete"


class TestSplitParagraphCommand:
    """Test cases for SplitParagraphCommand."""

    def test_execute_splits_paragraph(self, command_setup):
        """Test execute() splits a paragraph."""
        sentence_id = command_setup["sentence_id"]
        session = command_setup["session"]

        # Ensure we have a second sentence in the same paragraph to split
        sentence = Sentence.get(sentence_id, session=session)
        project_id = sentence.project_id

        # Create a second sentence in the same paragraph
        s2 = Sentence.create(
            project_id=project_id,
            display_order=sentence.display_order + 1,
            text_oe="Second sentence.",
            paragraph_id=sentence.paragraph_id,
            commit=True,
            session=session,
        )
        s2_id = s2.id

        original_p_id = sentence.paragraph_id
        command = SplitParagraphCommand(sentence_id=s2_id)

        assert command.execute()
        s2 = Sentence.get(s2_id, session=session)
        assert s2.paragraph_id != original_p_id
        assert s2.paragraph.order == 2

    def test_undo_restores_paragraph(self, command_setup):
        """Test undo() restores original paragraph."""
        sentence_id = command_setup["sentence_id"]
        session = command_setup["session"]

        sentence = Sentence.get(sentence_id, session=session)
        s2 = Sentence.create(
            project_id=sentence.project_id,
            display_order=sentence.display_order + 1,
            text_oe="Second sentence.",
            paragraph_id=sentence.paragraph_id,
            commit=True,
            session=session,
        )
        s2_id = s2.id
        original_p_id = sentence.paragraph_id

        command = SplitParagraphCommand(sentence_id=s2_id)
        command.execute()

        # Verify it moved
        s2_after_exec = session.get(Sentence, s2_id)
        assert s2_after_exec.paragraph_id != original_p_id

        # Undo
        assert command.undo()

        # Use a fresh query from the session
        # Use session.scalar(select(Sentence).where(Sentence.id == s2_id))
        from sqlalchemy import select

        s2_after_undo = session.scalar(select(Sentence).where(Sentence.id == s2_id))
        if s2_after_undo is None:
            # Try to see if it's in the project at all
            all_s = session.scalars(
                select(Sentence).where(Sentence.project_id == sentence.project_id)
            ).all()
            print(f"DEBUG: all sentences in project: {[s.id for s in all_s]}")
        assert s2_after_undo is not None, f"Sentence {s2_id} not found after undo"
        assert s2_after_undo.paragraph_id == original_p_id


class TestApplyCommandFailure:
    """A failing batch apply is atomic and leaves the user's pending edits."""

    def test_a_failing_apply_leaves_no_rows_changed_and_keeps_pending_edits(
        self, command_setup, db_session, fresh_session, monkeypatch
    ):
        """The unit of work rolls back to its savepoint, not the whole session."""
        from oeapp.commands import ApplyRememberedAnnotationsCommand
        from oeapp.models.project import Project
        from sqlalchemy import select

        sentence_id = command_setup["sentence_id"]
        token_ids = [t.id for t in Token.list(sentence_id, session=db_session)]
        assert len(token_ids) >= 2
        db_session.commit()

        def _pos(token_id):
            row = fresh_session.scalar(
                select(Annotation.pos).where(Annotation.token_id == token_id)
            )
            fresh_session.rollback()
            return row

        before = _pos(token_ids[0])
        db_session.add(Project(name="pending"))

        real = Annotation.from_json
        calls = []

        def _flaky(token_id, ann_data, *args, **kwargs):
            calls.append(token_id)
            if len(calls) == 2:
                msg = "boom"
                raise ValueError(msg)
            return real(token_id, ann_data, *args, **kwargs)

        monkeypatch.setattr(Annotation, "from_json", _flaky)
        command = ApplyRememberedAnnotationsCommand(
            token_ids=token_ids[:2],
            after={tid: {"pos": "N"} for tid in token_ids[:2]},
        )

        assert command.execute() is False

        assert _pos(token_ids[0]) == before
        pending = fresh_session.scalar(select(Project).where(Project.name == "pending"))
        assert pending is not None
