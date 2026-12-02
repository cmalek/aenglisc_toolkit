"""Tests for the chapter/section/paragraph models: relationships, ordering, navigation and JSON helpers."""

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.models.chapter import Chapter
from oeapp.models.section import Section
from oeapp.models.paragraph import Paragraph
from oeapp.models.sentence import Sentence

def test_chapter_model(db_session):
    project = Project(name="Test Project")
    db_session.add(project)
    db_session.flush()
    
    chapter = Chapter(project_id=project.id, number=1, title="Introduction")
    db_session.add(chapter)
    db_session.flush()
    
    assert chapter.display_title == "Introduction"
    assert chapter.project == project
    
    chapter2 = Chapter(project_id=project.id, number=2)
    db_session.add(chapter2)
    db_session.flush()
    assert chapter2.display_title == "Chapter 2"

def test_section_model(db_session):
    project = Project(name="Test Project")
    db_session.add(project)
    db_session.flush()
    
    chapter = Chapter(project_id=project.id, number=1)
    db_session.add(chapter)
    db_session.flush()
    
    section = Section(chapter_id=chapter.id, number=1, title="Section 1")
    db_session.add(section)
    db_session.flush()
    
    assert section.display_title == "Section 1"
    assert section.chapter == chapter
    
    section2 = Section(chapter_id=chapter.id, number=2)
    db_session.add(section2)
    db_session.flush()
    assert section2.display_title == "Section 2"

def test_paragraph_model(db_session):
    project = Project(name="Test Project")
    db_session.add(project)
    db_session.flush()
    
    chapter = Chapter(project_id=project.id, number=1)
    db_session.add(chapter)
    db_session.flush()
    
    section = Section(chapter_id=chapter.id, number=1)
    db_session.add(section)
    db_session.flush()
    
    paragraph = Paragraph(section_id=section.id, order=1)
    db_session.add(paragraph)
    db_session.flush()
    
    assert paragraph.section == section
    assert paragraph.order == 1

def test_hierarchy_relationships(db_session):
    project = Project(name="Hierarchy Project")
    db_session.add(project)
    db_session.flush()
    
    chapter = Chapter(project_id=project.id, number=1)
    db_session.add(chapter)
    db_session.flush()
    
    section = Section(chapter_id=chapter.id, number=1)
    db_session.add(section)
    db_session.flush()
    
    paragraph = Paragraph(section_id=section.id, order=1)
    db_session.add(paragraph)
    db_session.flush()
    
    sentence = Sentence(project_id=project.id, paragraph_id=paragraph.id, display_order=1, text_oe="Hwaet!")
    db_session.add(sentence)
    db_session.flush()
    
    assert sentence.paragraph == paragraph
    assert paragraph.sentences == [sentence]
    assert section.paragraphs == [paragraph]
    assert chapter.sections == [section]
    assert project.chapters == [chapter]


def test_chapter_methods_cover_ordering_and_navigation(db_session):
    session = get_runtime_session()
    project = Project(name="Hierarchy Project")
    db_session.add(project)
    db_session.flush()

    chapter1 = Chapter.create(
        project_id=project.id, number=1, title="One", session=session
    )
    chapter2 = Chapter.create(project_id=project.id, number=2, session=session)
    chapter3 = Chapter.create(project_id=project.id, number=3, session=session)

    assert [
        chapter.number
        for chapter in Chapter.list(project_id=project.id, session=session)
    ] == [1, 2, 3]
    assert Chapter.previous_chapter(project.id, 1, session=session) is None
    assert Chapter.previous_chapter(project.id, 3, session=session).id == chapter2.id
    assert [
        chapter.id
        for chapter in Chapter.get_chapters_after(project.id, 1, session=session)
    ] == [
        chapter2.id,
        chapter3.id,
    ]
    assert [
        chapter.id
        for chapter in Chapter.get_chapters_after(
            project.id, 1, exclude_chapter_id=chapter2.id, session=session
        )
    ] == [chapter3.id]
    assert chapter1.display_title == "One"
    assert chapter2.display_title == "Chapter 2"
    assert chapter1.last_section_number() == 0


def test_section_methods_cover_ordering_and_navigation(db_session):
    session = get_runtime_session()
    project = Project(name="Hierarchy Project")
    db_session.add(project)
    db_session.flush()
    chapter = Chapter.create(project_id=project.id, number=1, session=session)

    section1 = Section.create(
        chapter_id=chapter.id, number=1, title="Intro", session=session
    )
    section2 = Section.create(chapter_id=chapter.id, number=2, session=session)
    section3 = Section.create(chapter_id=chapter.id, number=3, session=session)

    assert [
        section.number
        for section in Section.list(chapter_id=chapter.id, session=session)
    ] == [1, 2, 3]
    assert Section.previous_section(chapter.id, 1, session=session) is None
    assert Section.previous_section(chapter.id, 3, session=session).id == section2.id
    assert [
        section.id
        for section in Section.get_sections_after(chapter.id, 1, session=session)
    ] == [
        section2.id,
        section3.id,
    ]
    assert [
        section.id
        for section in Section.get_sections_after(
            chapter.id, 1, exclude_section_id=section2.id, session=session
        )
    ] == [section3.id]
    assert section1.display_title == "Intro"
    assert section2.display_title == "Section 2"
    assert section1.last_paragraph_number() == 0


def test_paragraph_methods_cover_ordering_navigation_and_json(db_session):
    session = get_runtime_session()
    project = Project(name="Hierarchy Project")
    db_session.add(project)
    db_session.flush()
    chapter = Chapter.create(project_id=project.id, number=1, session=session)
    section = Section.create(chapter_id=chapter.id, number=1, session=session)

    paragraph1 = Paragraph.create(section_id=section.id, order=1, session=session)
    paragraph2 = Paragraph.create(section_id=section.id, order=2, session=session)
    paragraph3 = Paragraph.create(section_id=section.id, order=3, session=session)
    sentence = Sentence.create(
        project_id=project.id,
        display_order=1,
        text_oe="S1.",
        paragraph_id=paragraph2.id,
        session=session,
    )

    assert [
        paragraph.order
        for paragraph in Paragraph.list(section_id=section.id, session=session)
    ] == [1, 2, 3]
    assert Paragraph.previous_paragraph(section.id, 1, session=session) is None
    assert (
        Paragraph.previous_paragraph(section.id, 3, session=session).id == paragraph2.id
    )
    assert [
        paragraph.id
        for paragraph in Paragraph.get_paragraphs_after(section.id, 1, session=session)
    ] == [
        paragraph2.id,
        paragraph3.id,
    ]
    assert [
        paragraph.id
        for paragraph in Paragraph.get_paragraphs_after(
            section.id, 1, exclude_paragraph_id=paragraph2.id, session=session
        )
    ] == [paragraph3.id]
    assert paragraph2.last_sentence_number() == sentence.display_order
    assert paragraph2.to_json() == {
        "order": 2,
    }


def test_hierarchy_from_json_methods_create_nested_entities(db_session):
    session = get_runtime_session()
    project = Project(name="Import Hierarchy")
    db_session.add(project)
    db_session.flush()

    chapter_data = {
        "number": 1,
        "title": "Intro",
        "sections": [
            {
                "number": 1,
                "title": "S1",
                "paragraphs": [{"order": 1}, {"order": 2}],
            }
        ],
    }

    chapter = Chapter.from_json(project.id, chapter_data, session=session)
    db_session.refresh(chapter)
    assert chapter.number == 1
    assert len(chapter.sections) == 1
    assert chapter.sections[0].number == 1
    assert len(chapter.sections[0].paragraphs) == 2
    assert chapter.sections[0].paragraphs[0].order == 1
    assert chapter.sections[0].paragraphs[1].order == 2
