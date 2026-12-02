"""Atomicity of composed creates (ADR 0023)."""

from __future__ import annotations

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.headings import _insert_title_sentence
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.models.token import Token
from oeapp.services.wyrdcraeft_ingest import WyrdcraeftIngestService

from tests.support.unit_of_work import table_row_counts

_XFAIL = pytest.mark.xfail(
    strict=True,
    reason="ADR 0023: models commit inside commit=False chains",
)


@_XFAIL
def test_ingest_failure_midway_leaves_zero_rows(db_session, monkeypatch):
    """A failure during ingest must not leave committed rows behind."""
    service = WyrdcraeftIngestService()
    original = Sentence.create.__func__
    calls = {"n": 0}

    def flaky(cls, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return original(cls, *args, **kwargs)

    monkeypatch.setattr(Sentence, "create", classmethod(flaky))

    with pytest.raises(RuntimeError):
        service.create_project(
            name="p",
            text="Her onginþ þis spell. Hit is langsumlic.",
        )

    db_session.rollback()
    assert sum(table_row_counts(db_session).values()) == 0


@_XFAIL
def test_heading_title_sentence_failure_leaves_zero_rows(db_session, monkeypatch):
    """A failure after the title sentence is created must roll everything back."""
    project = Project(name="p")
    db_session.add(project)
    db_session.flush()
    chapter = Chapter(project_id=project.id, number=1, title="Titel")
    db_session.add(chapter)
    db_session.flush()
    section = Section(chapter_id=chapter.id, number=1)
    db_session.add(section)
    db_session.flush()
    paragraph = Paragraph(section_id=section.id, order=1)
    db_session.add(paragraph)
    db_session.flush()

    original = Token.create_from_sentence.__func__

    def create_then_raise(cls, *args, **kwargs):
        original(cls, *args, **kwargs)
        raise RuntimeError("boom")

    monkeypatch.setattr(
        Token, "create_from_sentence", classmethod(create_then_raise)
    )

    with pytest.raises(RuntimeError):
        _insert_title_sentence(chapter, paragraph, 1, session=db_session)

    db_session.rollback()
    assert sum(table_row_counts(db_session).values()) == 0
