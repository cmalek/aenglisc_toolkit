"""Test helpers that detect flushed-but-uncommitted work on a Session."""

from oeapp.db import Base
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

_FLAG = "flushed_uncommitted"


def track_unit_of_work(session: Session) -> None:
    """Record on ``session.info`` whether flushed work is still uncommitted."""

    def _set(sess, _flush_context):
        sess.info[_FLAG] = True

    def _clear_commit(sess):
        sess.info[_FLAG] = False

    def _clear_rollback(sess, previous_transaction):
        # A savepoint rollback leaves earlier flushed work uncommitted.
        if not previous_transaction.nested:
            sess.info[_FLAG] = False

    event.listen(session, "after_flush", _set)
    event.listen(session, "after_commit", _clear_commit)
    event.listen(session, "after_soft_rollback", _clear_rollback)


def assert_unit_of_work_closed(session: Session) -> None:
    """Raise AssertionError if the session flushed work without committing."""
    if session.info.get(_FLAG):
        msg = "Session has flushed changes that were never committed"
        raise AssertionError(msg)


def table_row_counts(session: Session) -> dict[str, int]:
    """Return the row count of every table in the metadata."""
    return {
        table.name: session.execute(
            select(func.count()).select_from(table)
        ).scalar_one()
        for table in Base.metadata.sorted_tables
    }
