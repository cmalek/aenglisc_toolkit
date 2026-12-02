"""The data step of the heading-role migration (revision 92ac9a3a52db)."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.test_headings import _chapter_sentences, _titled

VERSIONS = Path(__file__).resolve().parents[1] / "oeapp/models/alembic/versions"


def _promote(session) -> None:
    """Run the migration's data step on the session's connection."""
    path = next(VERSIONS.glob("92ac9a3a52db_*.py"))
    spec = importlib.util.spec_from_file_location("heading_role_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Operations.context(MigrationContext.configure(session.connection())):
        module._promote_official_chapter_titles()


def test_official_title_becomes_a_chapter_heading(db_session) -> None:
    chapter, sections = _titled(db_session, [[False]], title="Beowulf.")
    sections[0][0].text_oe = "Beowulf"
    db_session.commit()
    _promote(db_session)
    db_session.expire_all()
    sentences = _chapter_sentences(chapter)
    assert [s.text_oe for s in sentences] == ["Beowulf.", "Beowulf"]
    assert [s.heading_role for s in sentences] == ["chapter", None]


def test_generated_title_is_left_alone(db_session) -> None:
    chapter, sections = _titled(db_session, [[False]], title="Beowulf.")
    chapter.title_auto = True
    db_session.commit()
    _promote(db_session)
    db_session.expire_all()
    assert all(s.heading_role is None for s in _chapter_sentences(chapter))


def test_running_the_step_twice_adds_no_second_heading(db_session) -> None:
    chapter, sections = _titled(db_session, [[False]], title="Beowulf.")
    db_session.commit()
    _promote(db_session)
    db_session.expire_all()
    count = len(_chapter_sentences(chapter))
    _promote(db_session)
    db_session.expire_all()
    assert len(_chapter_sentences(chapter)) == count
