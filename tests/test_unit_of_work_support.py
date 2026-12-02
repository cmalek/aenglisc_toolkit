"""Tests for the unit-of-work tracking helpers (ADR 0023 D6)."""

import pytest
from oeapp.models.project import Project
from tests.support.unit_of_work import (
    assert_unit_of_work_closed,
    table_row_counts,
)


def _flush_project(session, name):
    session.add(Project(name=name))
    session.flush()


def test_flush_without_commit_trips_the_guard(db_session):
    _flush_project(db_session, "a")
    with pytest.raises(AssertionError):
        assert_unit_of_work_closed(db_session)


def test_commit_clears_it(db_session):
    _flush_project(db_session, "a")
    db_session.commit()
    assert_unit_of_work_closed(db_session)


def test_outer_rollback_clears_it(db_session):
    _flush_project(db_session, "a")
    db_session.rollback()
    assert_unit_of_work_closed(db_session)


def test_savepoint_rollback_does_not_clear_the_guard(db_session):
    _flush_project(db_session, "b")
    nested = db_session.begin_nested()
    _flush_project(db_session, "c")
    nested.rollback()
    with pytest.raises(AssertionError):
        assert_unit_of_work_closed(db_session)


def test_fresh_session_sees_only_committed_rows(db_session, fresh_session):
    _flush_project(db_session, "a")
    assert table_row_counts(fresh_session)["projects"] == 0
    db_session.commit()
    fresh_session.rollback()
    assert table_row_counts(fresh_session)["projects"] == 1
