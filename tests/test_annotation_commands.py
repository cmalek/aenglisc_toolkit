"""Failure-return tests for batch annotation commands (ADR 0023 / 0024)."""

import pytest
from oeapp.commands.annotation import (
    ApplyAnnotationPropagationCommand,
    ApplyRememberedAnnotationsCommand,
)
from oeapp.models.annotation import Annotation
from oeapp.models.token import Token
from sqlalchemy import select

BATCH_COMMANDS = [
    ApplyRememberedAnnotationsCommand,
    ApplyAnnotationPropagationCommand,
]


def _pos(session, token_id):
    row = session.scalar(select(Annotation.pos).where(Annotation.token_id == token_id))
    session.rollback()
    return row


def _live_pos(session, token_id):
    """Read pos without rolling back, so uncommitted partial writes stay visible."""
    session.expire_all()
    return session.scalar(
        select(Annotation.pos).where(Annotation.token_id == token_id)
    )


def _two_tokens(command_setup, db_session):
    token_ids = [
        t.id for t in Token.list(command_setup["sentence_id"], session=db_session)
    ]
    assert len(token_ids) >= 2
    db_session.commit()
    return token_ids[:2]


@pytest.mark.parametrize("command_cls", [ApplyAnnotationPropagationCommand])
def test_batch_execute_returns_false_when_apply_fails(
    command_cls, command_setup, db_session, fresh_session
):
    """
    A mapping with no payload for the second token fails the whole apply.

    Only the propagation command is parametrized here; the remembered-annotations
    execute failure is already pinned by ``test_commands.TestApplyCommandFailure``.
    """
    first, second = _two_tokens(command_setup, db_session)
    original = (_pos(fresh_session, first), _pos(fresh_session, second))

    command = command_cls(
        token_ids=[first, second],
        after={first: {"pos": "N"}},
    )

    assert command.execute() is False
    assert (_live_pos(db_session, first), _live_pos(db_session, second)) == original

    complete = command_cls(
        token_ids=[first, second],
        after={first: {"pos": "N"}, second: {"pos": "V"}},
    )
    assert complete.execute() is True


@pytest.mark.parametrize("command_cls", BATCH_COMMANDS)
def test_batch_undo_returns_false_when_restore_fails(
    command_cls, command_setup, db_session, fresh_session
):
    """A mapping with no prior state for the second token fails the restore."""
    first, second = _two_tokens(command_setup, db_session)
    applied = command_cls(
        token_ids=[first, second],
        after={first: {"pos": "N"}, second: {"pos": "V"}},
    )
    assert applied.execute() is True
    db_session.commit()
    applied_state = (_pos(fresh_session, first), _pos(fresh_session, second))
    assert applied_state == ("N", "V")

    command = command_cls(
        token_ids=[first, second],
        before={first: {"pos": "A"}},
    )

    assert command.undo() is False
    assert (
        _live_pos(db_session, first),
        _live_pos(db_session, second),
    ) == applied_state
