# ruff: noqa: ARG002, PLR2004, S101

from __future__ import annotations

from oeapp.db import get_runtime_session
from oeapp.models.headings import promote_official_chapter_title
from oeapp.models.note import Note
from oeapp.models.project import Project
from oeapp.models.sentence import Sentence
from oeapp.models.token import Token
from oeapp.services.export_reading_text import ReadingTextExporter


def _mark_verse(sentence, start: int, end: int) -> None:
    sentence.verse_line_start = start
    sentence.verse_line_end = end


def _require_n_sentences(project: Project, n: int) -> None:
    assert len(project.sentences) == n, (
        f"splitter yielded {len(project.sentences)} sentences, need {n}; "
        "build with Sentence.create like tests/test_export_docx.py"
    )


class TestReadingTextExporter:
    def test_prose_uses_text_oe_without_notes(self, db_session) -> None:
        session = get_runtime_session()
        project = Project.create(
            name="Prose", text="Hwæt. We Gardena.", session=session
        )
        first = project.sentences[0]
        token = Token.list(first.id, session=session)[0]
        Note.create(
            sentence_id=first.id,
            start_token_id=token.id,
            end_token_id=token.id,
            note_text_md="should not appear",
            session=session,
        )
        db_session.commit()
        text = ReadingTextExporter().render_old_english(project)
        assert "Hwæt" in text
        assert "should not appear" not in text

    def test_omits_auto_titles_and_title_line(self, db_session) -> None:
        session = get_runtime_session()
        project = Project.create(name="Titles", text="Line one.", session=session)
        sentence = project.sentences[0]
        section = sentence.paragraph.section
        chapter = section.chapter
        chapter.title = "Auto Chapter"
        chapter.title_auto = True
        section.title = "Lines 1-25"
        section.title_auto = True
        db_session.commit()
        text = ReadingTextExporter().render_old_english(project)
        assert "Auto Chapter" not in text
        assert "Lines 1-25" not in text

        chapter.title = "Beowulf"
        chapter.title_auto = False
        section.title = "The opening"
        section.title_auto = False
        db_session.commit()
        text = ReadingTextExporter().render_old_english(project)
        assert "Beowulf" not in text
        assert "The opening" not in text
        assert "Line one" in text

    def test_title_line_replaced_by_untranslated_heading(self, db_session) -> None:
        session = get_runtime_session()
        project = Project.create(name="Heading", text="Hwæt.", session=session)
        sentence = project.sentences[0]
        chapter = sentence.paragraph.section.chapter
        chapter.title = "Her onginneð"
        chapter.title_auto = False
        sentence.text_oe = "Hwæt"
        sentence.text_modern = None
        sentence.heading_role = "chapter"
        db_session.commit()
        exporter = ReadingTextExporter()
        old_english = exporter.render_old_english(project)
        assert "Hwæt" in old_english
        assert "Her onginneð" not in old_english
        translation = exporter.render_translation(project)
        assert "Hwæt" not in translation
        assert "Her onginneð" not in translation

    def test_promoted_prose_heading_ends_its_line(self, db_session) -> None:
        session = get_runtime_session()
        project = Project.create(
            name="Promoted", text="Se cyning rad.", session=session
        )
        chapter = project.sentences[0].paragraph.section.chapter
        chapter.title = "Be ðǣm cyninge"
        chapter.title_auto = False
        project.sentences[0].text_modern = "The king rode."
        db_session.commit()
        promote_official_chapter_title(chapter, session=session)
        db_session.commit()
        db_session.refresh(project)
        heading = project.sentences[0]
        assert heading.heading_role == "chapter"
        assert heading.text_modern is None

        exporter = ReadingTextExporter()
        lines = exporter.render_old_english(project).split("\n")
        assert lines[0] == "Be ðǣm cyninge"
        assert "Se cyning rad." in lines[1:]
        translation = exporter.render_translation(project)
        assert translation == "The king rode."
        assert not translation.startswith(" ")

    def test_verse_indent_and_every_five_numbers(self, db_session) -> None:
        session = get_runtime_session()
        lines = " ".join(f"Line{i}." for i in range(1, 8))
        project = Project.create(name="Verse", text=lines, session=session)
        _require_n_sentences(project, 7)
        for i, sentence in enumerate(project.sentences, start=1):
            _mark_verse(sentence, i, i)
            sentence.text_oe = f"OE{i}"
        db_session.commit()
        text = ReadingTextExporter().render_old_english(project)
        assert "    OE1" in text
        assert "\n5\n" in text or text.endswith("\n5")
        assert "\n5\n    OE6" in text or "5\n    OE6" in text
        assert "\n7" not in text  # short remainder, no number

    def test_translation_empty_no_placeholder_no_number(self, db_session) -> None:
        session = get_runtime_session()
        lines = " ".join(f"Line{i}." for i in range(1, 6))
        project = Project.create(name="EmptyME", text=lines, session=session)
        _require_n_sentences(project, 5)
        for i, sentence in enumerate(project.sentences, start=1):
            _mark_verse(sentence, i, i)
            sentence.text_oe = f"OE{i}"
            sentence.text_modern = "ok" if i < 5 else None
        db_session.commit()
        text = ReadingTextExporter().render_translation(project)
        assert "[...]" not in text
        assert "ok" in text
        assert not text.rstrip().endswith("5")

    def test_translation_uses_modern_english_body(self, db_session) -> None:
        session = get_runtime_session()
        project = Project.create(name="MEBody", text="Hwæt.", session=session)
        project.sentences[0].text_modern = "Listen."
        db_session.commit()
        text = ReadingTextExporter().render_translation(project)
        assert "Listen." in text
        assert "Hwæt" not in text

    def test_translation_numbers_by_oe_line_count_not_me(self, db_session) -> None:
        """A 5-line OE verse stanza with a one-line ME must still print "5"."""
        session = get_runtime_session()
        project = Project.create(name="OECount", text="Hwæt.", session=session)
        sentence = project.sentences[0]
        _mark_verse(sentence, 1, 5)
        sentence.text_oe = "OE1\nOE2\nOE3\nOE4\nOE5"
        sentence.text_modern = "One line translation."
        db_session.commit()
        text = ReadingTextExporter().render_translation(project)
        assert "\n5" in text

    def test_crossing_multiple_resumes_numbering(self, db_session) -> None:
        """13 lines then +5 (-> 18, never landing on a multiple) still prints 15."""
        session = get_runtime_session()
        project = Project.create(
            name="Crossing", text="First. Second.", session=session
        )
        _require_n_sentences(project, 2)
        first, second = project.sentences
        _mark_verse(first, 1, 13)
        first.text_oe = "\n".join(f"OE{i}" for i in range(1, 14))
        _mark_verse(second, 14, 18)
        second.text_oe = "\n".join(f"OE{i}" for i in range(14, 19))
        db_session.commit()
        text = ReadingTextExporter().render_old_english(project)
        assert "\n15" in text
        assert "\n18" not in text

    def test_verse_run_resets_after_prose(self, db_session) -> None:
        """Each verse run must number 5, 10, ... independently of earlier runs."""
        session = get_runtime_session()
        project = Project.create(name="Reset", text="First. Second.", session=session)
        _require_n_sentences(project, 2)
        first, second = project.sentences
        _mark_verse(first, 1, 3)
        first.text_oe = "OE1\nOE2\nOE3"
        # `second` stays prose (no verse_line_start/end).
        db_session.commit()

        third = Sentence.create(
            project_id=project.id,
            paragraph_id=second.paragraph_id,
            display_order=second.display_order + 1,
            text_oe="OE4\nOE5\nOE6\nOE7\nOE8",
            verse_line_start=1,
            verse_line_end=5,
            session=session,
        )
        db_session.commit()

        text = ReadingTextExporter().render_old_english(project)
        assert "\n5" in text
        # The first (silent, off-multiple) run must not have printed a number.
        assert "\n3" not in text
        assert third.is_verse

    def test_write_utf8_forces_txt(self, db_session, tmp_path) -> None:
        session = get_runtime_session()
        project = Project.create(name="Write", text="A.", session=session)
        get_runtime_session().commit()  # setup: models flush, the test commits
        path = tmp_path / "out"
        exporter = ReadingTextExporter()
        exporter.write_utf8(path, exporter.render_old_english(project))
        written = tmp_path / "out.txt"
        assert written.exists()
        assert "A" in written.read_text(encoding="utf-8")
