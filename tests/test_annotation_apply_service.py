"""Annotation modal apply: before-snapshot, command, and Undo."""

import pytest
from oeapp.commands import AnnotateTokenCommand, push_command
from oeapp.db import get_runtime_session
from oeapp.models import Annotation, AnnotationEdit, Idiom
from oeapp.services.annotation_apply import AnnotationApplyService
from PySide6.QtGui import QUndoStack

from tests.conftest import create_test_project


def _existing_token_annotation(db_session, pos: str):
    session = get_runtime_session()
    project = create_test_project(db_session, name="Apply", text="Se cyning")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    annotation = Annotation.get_by_token(token.id, session=session)
    if annotation is None:
        annotation = Annotation(token_id=token.id)
    annotation.pos = pos
    annotation.save()
    get_runtime_session().commit()  # setup: models flush, the test commits
    db_session.refresh(token)
    return sentence, token


def test_begin_without_existing_annotation_is_empty() -> None:
    assert AnnotationApplyService().begin(None) == AnnotationEdit(before={})  # noqa: S101


@pytest.mark.usefixtures("qapp")
def test_before_snapshot_is_taken_before_the_edit(db_session) -> None:
    _, token = _existing_token_annotation(db_session, "V")
    service = AnnotationApplyService()
    edit = service.begin(token.annotation)
    token.annotation.pos = "N"
    assert edit.before["pos"] == "V"  # noqa: S101


@pytest.mark.usefixtures("qapp")
def test_undo_restores_an_edited_token_annotation(db_session) -> None:
    session = get_runtime_session()
    sentence, token = _existing_token_annotation(db_session, "V")
    service = AnnotationApplyService()
    edit = service.begin(token.annotation)
    applied = token.annotation
    applied.pos = "N"
    stack = QUndoStack()
    command = service.command_for(edit, applied, sentence.id)
    assert push_command(stack, command)  # noqa: S101
    assert Annotation.get_by_token(token.id, session=session).pos == "N"  # noqa: S101

    stack.undo()
    db_session.expire_all()
    assert Annotation.get_by_token(token.id, session=session).pos == "V"  # noqa: S101

    stack.redo()
    db_session.expire_all()
    assert Annotation.get_by_token(token.id, session=session).pos == "N"  # noqa: S101


@pytest.mark.usefixtures("qapp")
def test_undo_of_a_first_token_annotation_blanks_its_fields(db_session) -> None:
    session = get_runtime_session()
    project = create_test_project(db_session, name="First", text="Se cyning")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    existing = Annotation.get_by_token(token.id, session=session)
    if existing is not None:
        db_session.delete(existing)
        db_session.commit()
    assert Annotation.get_by_token(token.id, session=session) is None  # noqa: S101

    service = AnnotationApplyService()
    edit = service.begin(None)
    applied = Annotation(token_id=token.id, pos="N")
    stack = QUndoStack()
    assert push_command(stack, service.command_for(edit, applied, sentence.id))  # noqa: S101
    assert Annotation.get_by_token(token.id, session=session).pos == "N"  # noqa: S101

    stack.undo()
    db_session.expire_all()
    restored = Annotation.get_by_token(token.id, session=session)
    assert restored is not None  # noqa: S101
    assert restored.pos is None  # noqa: S101


@pytest.mark.usefixtures("qapp")
def test_undo_restores_an_edited_idiom_annotation(db_session) -> None:
    session = get_runtime_session()
    project = create_test_project(db_session, name="Idiom", text="Se cyning")
    sentence = project.sentences[0]
    tokens = list(sentence.tokens)
    idiom = Idiom(
        sentence_id=sentence.id,
        start_token_id=tokens[0].id,
        end_token_id=tokens[1].id,
    )
    idiom.save()
    Annotation(idiom_id=idiom.id, pos="V").save()
    db_session.refresh(idiom)

    service = AnnotationApplyService()
    edit = service.begin(idiom.annotation)
    applied = idiom.annotation
    applied.pos = "N"
    stack = QUndoStack()
    assert push_command(stack, service.command_for(edit, applied, sentence.id))  # noqa: S101

    stack.undo()
    db_session.expire_all()
    assert Annotation.get_by_idiom(idiom.id, session=session).pos == "V"  # noqa: S101


@pytest.mark.usefixtures("qapp")
def test_new_idiom_apply_creates_the_idiom_and_its_annotation(db_session) -> None:
    session = get_runtime_session()
    project = create_test_project(db_session, name="New", text="Se cyning")
    sentence = project.sentences[0]
    tokens = list(sentence.tokens)
    new_idiom = Idiom(
        sentence_id=sentence.id,
        start_token_id=tokens[0].id,
        end_token_id=tokens[1].id,
    )
    applied = Annotation(pos="N")
    applied.idiom = new_idiom

    service = AnnotationApplyService()
    edit = service.begin(None)
    command = service.command_for(edit, applied, sentence.id)
    assert command.new_idiom is new_idiom  # noqa: S101
    assert push_command(QUndoStack(), command)  # noqa: S101

    assert command.idiom_id is not None  # noqa: S101
    assert Annotation.get_by_idiom(command.idiom_id, session=session).pos == "N"  # noqa: S101


def test_finish_copies_a_created_idiom_id() -> None:
    created_idiom_id = 7
    applied = Annotation(pos="N")
    command = AnnotateTokenCommand(
        token_id=None,
        idiom_id=created_idiom_id,
        before={},
        after={},
        new_idiom=Idiom(sentence_id=1, start_token_id=1, end_token_id=2),
        sentence_id=1,
    )
    AnnotationApplyService().finish(applied, command)
    assert applied.idiom_id == created_idiom_id  # noqa: S101


def test_finish_leaves_an_existing_annotation_alone() -> None:
    idiom_id = 3
    applied = Annotation(pos="N", idiom_id=idiom_id)
    command = AnnotateTokenCommand(
        token_id=None, idiom_id=idiom_id, before={}, after={}, sentence_id=1
    )
    AnnotationApplyService().finish(applied, command)
    assert applied.idiom_id == idiom_id  # noqa: S101
