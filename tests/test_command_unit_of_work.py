"""Each command runs as one unit of work (ADR 0023 D4)."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from typing import TYPE_CHECKING

import oeapp.commands
import pytest
from oeapp.commands.abstract import Command
from oeapp.models.mixins import SessionMixin
from oeapp.models.project import Project
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from tests.support.unit_of_work import assert_unit_of_work_closed

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.orm import Session


def _never(_session: Session) -> bool:
    raise AssertionError("not called")


class _Flusher(SessionMixin, Command):
    """Test command whose execute and undo run caller-supplied bodies."""

    def __init__(
        self,
        body: Callable[[Session], bool],
        undo_body: Callable[[Session], bool] = _never,
    ) -> None:
        self.body = body
        self.undo_body = undo_body

    def execute(self) -> bool:
        return self.body(self._get_session())

    def undo(self) -> bool:
        return self.undo_body(self._get_session())

    def menu_text(self) -> str:
        return "flusher"


def _names(fresh_session: Session) -> list[str]:
    return sorted(fresh_session.scalars(select(Project.name)).all())


def _flush_project(session: Session, name: str) -> None:
    session.add(Project(name=name))
    session.flush()


def test_success_commits(db_session, fresh_session):
    def body(session: Session) -> bool:
        _flush_project(session, "a")
        return True

    assert _Flusher(body).execute() is True

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["a"]


def test_false_result_leaves_no_fragment_and_commits_pending_edits(
    db_session, fresh_session
):
    db_session.add(Project(name="pending"))

    def body(session: Session) -> bool:
        _flush_project(session, "fragment")
        return False

    assert _Flusher(body).execute() is False

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["pending"]


def test_exception_rolls_back_keeps_pending_edit_and_reraises(
    db_session, fresh_session
):
    db_session.add(Project(name="pending"))

    def body(session: Session) -> bool:
        _flush_project(session, "fragment")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        _Flusher(body).execute()

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["pending"]


def test_failed_flush_propagates_the_integrity_error(db_session, fresh_session):
    db_session.add(Project(name="dup"))
    db_session.commit()
    db_session.add(Project(name="pending"))

    def body(session: Session) -> bool:
        _flush_project(session, "dup")
        return True

    with pytest.raises(IntegrityError):
        _Flusher(body).execute()

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["dup", "pending"]


def test_caught_failed_flush_returning_false(db_session, fresh_session):
    db_session.add(Project(name="dup"))
    db_session.commit()
    db_session.add(Project(name="pending"))

    def body(session: Session) -> bool:
        try:
            _flush_project(session, "dup")
        except IntegrityError:
            return False
        return True

    assert _Flusher(body).execute() is False

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["dup", "pending"]


def _add_after(session: Session) -> bool:
    _flush_project(session, "after")
    return True


def test_unflushed_duplicate_fails_when_the_savepoint_commits(
    db_session, fresh_session
):
    db_session.add(Project(name="dup"))
    db_session.commit()
    db_session.add(Project(name="pending"))

    def body(session: Session) -> bool:
        session.add(Project(name="dup"))
        return True

    with pytest.raises(IntegrityError):
        _Flusher(body).execute()

    assert_unit_of_work_closed(db_session)
    assert not db_session.in_transaction()
    assert _names(fresh_session) == ["dup", "pending"]

    assert _Flusher(_add_after).execute() is True
    fresh_session.rollback()
    assert _names(fresh_session) == ["after", "dup", "pending"]


def test_failed_flush_when_opening_the_savepoint_leaves_a_usable_session(
    db_session, fresh_session
):
    db_session.add(Project(name="dup"))
    db_session.commit()
    # begin_nested() flushes this pending duplicate and fails. The session is
    # rolled back, so the caller's pending edit is necessarily lost.
    db_session.add(Project(name="dup"))

    with pytest.raises(IntegrityError):
        _Flusher(_never).execute()

    assert_unit_of_work_closed(db_session)
    assert not db_session.in_transaction()
    assert db_session.info["command_unit_of_work_depth"] == 0

    assert _Flusher(_add_after).execute() is True
    assert _names(fresh_session) == ["after", "dup"]


def test_secondary_failure_does_not_mask_the_original_exception(
    db_session, monkeypatch
):
    def body(session: Session) -> bool:
        _flush_project(session, "fragment")
        msg = "boom"
        raise RuntimeError(msg)

    def broken(*_args, **_kwargs):
        msg = "secondary"
        raise OSError(msg)

    monkeypatch.setattr(db_session, "commit", broken)
    monkeypatch.setattr(db_session, "rollback", broken)

    with pytest.raises(RuntimeError, match="boom"):
        _Flusher(body).execute()


def test_body_that_commits_itself(db_session, fresh_session):
    def body(session: Session) -> bool:
        session.add(Project(name="self"))
        session.commit()
        return False

    assert _Flusher(body).execute() is False

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == ["self"]


def test_nested_wrapped_call_does_not_commit_early(db_session, fresh_session):
    def inner(session: Session) -> bool:
        _flush_project(session, "inner")
        return True

    def outer(session: Session) -> bool:
        _flush_project(session, "outer")
        assert _Flusher(inner).execute() is True
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        _Flusher(outer).execute()

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == []
    assert db_session.info["command_unit_of_work_depth"] == 0


def test_undo_is_wrapped_too(db_session, fresh_session):
    def undo_body(session: Session) -> bool:
        _flush_project(session, "fragment")
        return False

    assert _Flusher(_never, undo_body).undo() is False

    assert_unit_of_work_closed(db_session)
    assert _names(fresh_session) == []


def test_every_concrete_command_is_wrapped():
    for info in pkgutil.iter_modules(oeapp.commands.__path__):
        importlib.import_module(f"oeapp.commands.{info.name}")

    concrete = [
        cls
        for cls in _all_subclasses(Command)
        if cls.__module__.startswith("oeapp.commands") and not inspect.isabstract(cls)
    ]

    assert concrete
    for cls in concrete:
        assert issubclass(cls, SessionMixin), cls
        assert hasattr(cls.__dict__["execute"], "__wrapped__"), cls
        assert hasattr(cls.__dict__["undo"], "__wrapped__"), cls


def _all_subclasses(cls: type) -> set[type]:
    found: set[type] = set()
    for sub in cls.__subclasses__():
        found.add(sub)
        found |= _all_subclasses(sub)
    return found
