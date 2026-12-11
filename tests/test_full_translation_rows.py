"""Tests for the Full Translation row planner (ADR 0030 D1)."""

from oeapp.models.chapter import Chapter
from oeapp.models.full_translation_rows import RowKind
from oeapp.models.headings import HeadingRole
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.services.full_translation_rows import FullTranslationRowPlanner


def _build(session, spec):
    """
    Build a project from ``(chapter, paragraph_order, role, verse)`` tuples.

    A ``None`` chapter makes a sentence without a paragraph.
    """
    project = Project(name="Rows")
    project.save()
    paragraphs = {}
    for index, (chapter_no, order, role, verse) in enumerate(spec):
        paragraph_id = None
        if chapter_no is not None:
            key = (chapter_no, order)
            if key not in paragraphs:
                chapter = (
                    Chapter.create(
                        project_id=project.id, number=chapter_no, session=session
                    )
                    if not any(k[0] == chapter_no for k in paragraphs)
                    else None
                )
                if chapter is None:
                    section_id = next(
                        v[1] for k, v in paragraphs.items() if k[0] == chapter_no
                    )
                else:
                    section_id = Section.create(
                        chapter_id=chapter.id, number=1, session=session
                    ).id
                paragraph = Paragraph(section_id=section_id, order=order)
                session.add(paragraph)
                session.flush()
                paragraphs[key] = (paragraph.id, section_id)
            paragraph_id = paragraphs[key][0]
        sentence = Sentence.create(
            project_id=project.id,
            display_order=index + 1,
            text_oe=f"Word{index}",
            paragraph_id=paragraph_id,
            session=session,
            verse_line_start=verse[0] if verse else None,
        )
        if verse:
            sentence.verse_line_end = verse[1]
        sentence.heading_role = role
        if chapter_no is None:
            sentence.paragraph_id = None  # create() makes a default paragraph
    session.commit()
    return project


def _plan(session, spec):
    return FullTranslationRowPlanner(_build(session, spec)).plan()


def test_prose_sentences_of_one_paragraph_are_one_row_with_its_number(db_session):
    chapters = _plan(db_session, [(1, 1, None, None), (1, 1, None, None)])
    row = chapters[0].rows[0]
    assert len(chapters[0].rows) == 1
    assert row.kind == RowKind.PARAGRAPH
    assert len(row.sentences) == 2
    assert row.gutter_label == "1"


def test_each_verse_sentence_is_one_stanza_row_labelled_with_its_first_line(
    db_session,
):
    chapters = _plan(db_session, [(1, 1, None, (1, 5)), (1, 1, None, (6, 10))])
    rows = chapters[0].rows
    assert [r.kind for r in rows] == [RowKind.STANZA, RowKind.STANZA]
    assert [r.gutter_label for r in rows] == ["1", "6"]


def test_heading_is_its_own_row_and_splits_a_paragraph_without_renumbering(
    db_session,
):
    chapters = _plan(
        db_session,
        [(1, 1, None, None), (1, 1, "subsection", None), (1, 1, None, None)],
    )
    rows = chapters[0].rows
    assert [r.kind for r in rows] == [
        RowKind.PARAGRAPH,
        RowKind.HEADING,
        RowKind.PARAGRAPH,
    ]
    assert [r.gutter_label for r in rows] == ["1", "", ""]
    assert rows[1].heading_role is HeadingRole.SUBSECTION


def test_chapter_change_starts_a_new_chapter_rows(db_session):
    chapters = _plan(db_session, [(1, 1, None, None), (2, 1, None, None)])
    assert len(chapters) == 2
    assert chapters[0].chapter_id != chapters[1].chapter_id


def test_sentence_without_paragraph_joins_current_chapter_and_has_empty_gutter(
    db_session,
):
    chapters = _plan(db_session, [(1, 1, None, None), (None, 0, None, None)])
    assert len(chapters) == 1
    rows = chapters[0].rows
    assert rows[-1].gutter_label == ""


def test_chapter_with_only_a_heading_yields_one_heading_row(db_session):
    chapters = _plan(db_session, [(1, 1, "chapter", None)])
    assert len(chapters[0].rows) == 1
    assert chapters[0].rows[0].kind == RowKind.HEADING


def test_only_the_first_sentence_is_flagged_first(db_session):
    chapters = _plan(
        db_session, [(1, 1, "chapter", None), (1, 1, None, None), (2, 1, None, None)]
    )
    flags = [r.is_first_sentence for c in chapters for r in c.rows]
    assert flags == [True, False, False]


def test_empty_project_plans_no_chapters(db_session):
    assert _plan(db_session, []) == []


def test_leading_sentence_without_paragraph_is_a_chapter_less_group(db_session):
    chapters = _plan(db_session, [(None, 0, None, None)])
    assert chapters[0].chapter_id is None


def test_paragraph_that_opens_with_a_heading_still_gets_its_number(db_session):
    chapters = _plan(
        db_session,
        [(1, 1, "chapter", None), (1, 1, None, None), (1, 1, None, None)],
    )
    rows = chapters[0].rows
    assert [r.kind for r in rows] == [RowKind.HEADING, RowKind.PARAGRAPH]
    assert [r.gutter_label for r in rows] == ["", "1"]
    assert len(rows[1].sentences) == 2
