"""Tests for project-wide note numbering."""

from oeapp.models.note import Note
from oeapp.models.project import Project
from oeapp.models.sentence import Sentence
from oeapp.services.note_numbering import NoteNumbering


def _project(session):
    """Build a two-sentence project and return it with its sentences."""
    project = Project(name="Notes")
    project.save()
    first = Sentence.create(
        project_id=project.id,
        display_order=1,
        text_oe="Se cyning com",
        session=session,
    )
    second = Sentence.create(
        project_id=project.id,
        display_order=2,
        text_oe="Se scip wearð",
        session=session,
    )
    session.commit()
    return project, first, second


def _note(session, sentence, token, text):
    Note.create(
        sentence_id=sentence.id,
        start_token_id=token.id,
        end_token_id=token.id,
        note_text_md=text,
        session=session,
    )


def test_note_numbering_matches_the_old_collection(db_session):
    project, first, second = _project(db_session)
    _note(db_session, first, first.tokens[0], "a")
    _note(db_session, first, first.tokens[2], "b")
    _note(db_session, second, second.tokens[1], "c")
    db_session.commit()
    expected = []
    number = 1
    for sentence in project.sentences:
        for note in sentence.sorted_notes:
            expected.append((number, note))
            number += 1
    numbered = NoteNumbering(project).numbered
    assert [n for n, _ in numbered] == [1, 2, 3]
    assert numbered == expected


def test_end_token_numbers_groups_notes_on_one_token(db_session):
    project, first, second = _project(db_session)
    _note(db_session, first, first.tokens[1], "a")
    _note(db_session, first, first.tokens[1], "b")
    _note(db_session, second, second.tokens[0], "c")
    db_session.commit()
    numbering = NoteNumbering(project)
    assert numbering.end_token_numbers(first.id) == {first.tokens[1].id: [1, 2]}
    assert numbering.end_token_numbers(second.id) == {second.tokens[0].id: [3]}
