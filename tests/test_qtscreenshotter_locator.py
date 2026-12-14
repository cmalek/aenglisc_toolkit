"""Tests for the qtscreenshotter locator resolver (ADR 0036, D4)."""
# ruff: noqa: S101, ARG001

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.paragraph import Paragraph
from oeapp.models.section import Section
from qtscreenshotter.shotlist import Locator
from qtscreenshotter.worker.locator import LocatorError, LocatorResolver

from tests.conftest import create_test_project, create_test_sentence


@pytest.fixture
def project(db_session):
    """Build a project with 2 chapters; chapter 1 section 1 has 2 paragraphs."""
    proj = create_test_project(db_session, name="Beowulf")
    para1 = proj.chapters[0].sections[0].paragraphs[0]
    para2 = Paragraph(section_id=para1.section_id, order=2)
    db_session.add(para2)
    db_session.flush()
    create_test_sentence(db_session, proj.id, "Hwaet we Gardena", 1, para1.id)
    create_test_sentence(db_session, proj.id, "in geardagum", 2, para1.id)
    create_test_sentence(db_session, proj.id, "theodcyninga", 3, para2.id)
    chapter2 = Chapter(project_id=proj.id, number=2)
    db_session.add(chapter2)
    db_session.flush()
    db_session.add(Section(chapter_id=chapter2.id, number=1))
    db_session.commit()
    return proj


def test_resolves_chapter_section_sentence(db_session, project):
    """A full locator picks the n-th sentence across paragraphs."""
    result = LocatorResolver(db_session).resolve(
        "Beowulf", Locator(chapter=1, section=1, sentence=2)
    )
    assert result.project.id == project.id
    assert result.sentence.text_oe == "in geardagum"
    assert result.sentence_id == result.sentence.id
    assert result.chapter_id == project.chapters[0].id
    assert result.section_id == project.chapters[0].sections[0].id


def test_sentence_index_spans_paragraphs(db_session, project):
    """Sentence 3 lives in the second paragraph."""
    result = LocatorResolver(db_session).resolve("Beowulf", Locator(sentence=3))
    assert result.sentence.text_oe == "theodcyninga"


def test_omitted_levels_mean_first(db_session, project):
    """An empty locator descends to the first chapter/section/sentence."""
    result = LocatorResolver(db_session).resolve("Beowulf", Locator())
    assert result.sentence.text_oe == "Hwaet we Gardena"


def test_no_locator_resolves_project_only(db_session, project):
    """None resolves just the project."""
    result = LocatorResolver(db_session).resolve("Beowulf", None)
    assert result.project.id == project.id
    assert result.sentence is None
    assert result.chapter_id is None
    assert result.section_id is None
    assert result.sentence_id is None


def test_missing_project_lists_existing_names(db_session, project):
    """The error names the missing project and lists those that exist."""
    with pytest.raises(LocatorError) as exc:
        LocatorResolver(db_session).resolve("Missing", None)
    assert "Missing" in str(exc.value)
    assert "Beowulf" in str(exc.value)


def test_missing_chapter_message_names_what_exists(db_session, project):
    """The error lists the chapter numbers that exist."""
    with pytest.raises(LocatorError) as exc:
        LocatorResolver(db_session).resolve("Beowulf", Locator(chapter=9))
    assert "chapter 9" in str(exc.value)
    assert "1, 2" in str(exc.value)


def test_missing_section_message_names_what_exists(db_session, project):
    """The error lists the section numbers that exist."""
    with pytest.raises(LocatorError) as exc:
        LocatorResolver(db_session).resolve("Beowulf", Locator(chapter=1, section=5))
    assert "section 5" in str(exc.value)
    assert "1" in str(exc.value)


def test_missing_sentence_message_names_what_exists(db_session, project):
    """The error states how many sentences the section has."""
    with pytest.raises(LocatorError) as exc:
        LocatorResolver(db_session).resolve("Beowulf", Locator(sentence=7))
    assert "sentence 7" in str(exc.value)
    assert "3" in str(exc.value)


def test_expect_match_passes(db_session, project):
    """A matching substring is accepted."""
    result = LocatorResolver(db_session).resolve(
        "Beowulf", Locator(sentence=2, expect="geardag")
    )
    assert result.sentence.text_oe == "in geardagum"


def test_expect_mismatch_reports_found_and_expected(db_session, project):
    """A mismatch reports both texts."""
    with pytest.raises(LocatorError) as exc:
        LocatorResolver(db_session).resolve(
            "Beowulf", Locator(sentence=2, expect="XYZ")
        )
    assert "XYZ" in str(exc.value)
    assert "in geardagum" in str(exc.value)


def test_empty_section_without_sentence_has_no_sentence(db_session, project):
    """An empty section resolves with sentence None."""
    result = LocatorResolver(db_session).resolve("Beowulf", Locator(chapter=2))
    assert result.sentence is None
    assert result.section_id is not None


def test_empty_section_with_sentence_errors(db_session, project):
    """Asking for a sentence in an empty section fails loudly."""
    with pytest.raises(LocatorError):
        LocatorResolver(db_session).resolve("Beowulf", Locator(chapter=2, sentence=1))
