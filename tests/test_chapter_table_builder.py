"""Tests for ChapterTableBuilder: table, headings, prose and view modes (ADR 0030)."""

from dataclasses import dataclass
from itertools import count

import pytest
from oeapp.models.chapter import Chapter
from oeapp.models.headings import HeadingRole
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.services.full_translation_rows import FullTranslationRowPlanner
from oeapp.services.note_numbering import NoteNumbering
from oeapp.ui.application import apply_ui_font, register_fonts
from oeapp.ui.full_translation.chapter_table_builder import ChapterTableBuilder
from oeapp.ui.full_translation.constants import (
    COLUMN_GAP_PX,
    GUTTER_WIDTH_PX,
    ME_FONT_PX,
    OE_FONT_PX,
    PROSE_LINE_HEIGHT_PX,
    ROW_GAP_PX,
)
from oeapp.ui.full_translation.fonts import ColumnFonts
from oeapp.ui.full_translation.properties import (
    COLUMN_PROPERTY,
    GUTTER_PROPERTY,
    NOTE_ID_PROPERTY,
    SENTENCE_ID_PROPERTY,
    TOKEN_ID_PROPERTY,
)
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.theming import OE_FAMILY, theme
from PySide6.QtGui import QFont, QFontInfo, QTextCharFormat, QTextDocument, QTextTable

NBSP = chr(0xA0)


@dataclass
class _Spec:
    """One sentence to create."""

    oe: str
    modern: str = ""
    role: HeadingRole | None = None
    paragraph: int = 1


@pytest.fixture
def fonts(qapp):
    register_fonts()
    old = QFont(qapp.font())
    apply_ui_font(qapp)
    yield ColumnFonts.old_english(), ColumnFonts.modern_english()
    qapp.setFont(old)


_COUNTER = count(1)


def _project(session, specs):
    project = Project(name=f"Builder {next(_COUNTER)}")
    project.save()
    chapter = Chapter.create(project_id=project.id, number=1, session=session)
    section = Section.create(chapter_id=chapter.id, number=1, session=session)
    paragraphs = {}
    sentences = []
    for index, spec in enumerate(specs):
        if spec.paragraph not in paragraphs:
            paragraph = Paragraph(section_id=section.id, order=spec.paragraph)
            session.add(paragraph)
            session.flush()
            paragraphs[spec.paragraph] = paragraph.id
        sentence = Sentence.create(
            project_id=project.id,
            display_order=index + 1,
            text_oe=spec.oe,
            paragraph_id=paragraphs[spec.paragraph],
            session=session,
        )
        sentence.text_modern = spec.modern
        sentence.heading_role = spec.role.value if spec.role else None
        sentences.append(sentence)
    session.commit()
    return project, sentences


def _build(session, fonts, specs, mode=ViewMode.SIDE_BY_SIDE, notes=None):
    """Build a project, plan it, build the first chapter; return doc + context."""
    project, sentences = _project(session, specs)
    if notes:
        for sentence_index, token_index in notes:
            sentence = sentences[sentence_index]
            token = sentence.sorted_tokens[0][token_index]
            Note.create(
                sentence_id=sentence.id,
                start_token_id=token.id,
                end_token_id=token.id,
                note_text_md="n",
                session=session,
            )
        session.commit()
    chapter = FullTranslationRowPlanner(project).plan()[0]
    doc = QTextDocument()
    ChapterTableBuilder(fonts[0], fonts[1], NoteNumbering(project)).build(
        doc, chapter, mode
    )
    return doc, chapter, sentences


def _table(doc) -> QTextTable:
    cursor = doc.rootFrame().firstCursorPosition()
    cursor.setPosition(1)
    table = cursor.currentTable()
    assert table is not None
    return table


def _cell_block(table, row, col):
    return table.cellAt(row, col).firstCursorPosition().block()


def _fragments(block):
    it = block.begin()
    while not it.atEnd():
        yield it.fragment()
        it += 1


def _cell_fragments(table, row, col):
    return list(_fragments(_cell_block(table, row, col)))


def _lines(block):
    layout = block.layout()
    return [layout.lineAt(i) for i in range(layout.lineCount())]


def _pitches(block):
    """Distances between consecutive laid-out lines of a block."""
    lines = _lines(block)
    return {b.y() - a.y() for a, b in zip(lines, lines[1:], strict=False)}


def _top(doc, block):
    return doc.documentLayout().blockBoundingRect(block).top()


def test_side_by_side_table_has_gutter_oe_me_columns_and_one_row_per_planned_row(
    db_session, fonts
):
    doc, chapter, _ = _build(
        db_session,
        fonts,
        [
            _Spec("Heading", role=HeadingRole.CHAPTER),
            _Spec("Se cyning cwom.", "The king came.", paragraph=2),
        ],
    )
    table = _table(doc)
    assert table.columns() == 3
    assert table.rows() == len(chapter.rows) == 2
    fmt = table.format()
    assert fmt.border() == 0
    assert fmt.cellSpacing() == 0
    assert fmt.width().rawValue() == 100
    assert fmt.headerRowCount() == 0
    constraints = fmt.columnWidthConstraints()
    assert constraints[0].rawValue() == GUTTER_WIDTH_PX
    assert constraints[1].type() == constraints[2].type()


def test_content_columns_are_equal_and_fit_the_width(db_session, fonts):
    doc, _, _ = _build(db_session, fonts, [_Spec("Se cyning cwom.", "The king.")])
    doc.setTextWidth(800)
    ChapterTableBuilder.fit_columns(doc, 800)
    doc.size()
    table = _table(doc)
    oe = doc.documentLayout().blockBoundingRect(_cell_block(table, 0, 1))
    me = doc.documentLayout().blockBoundingRect(_cell_block(table, 0, 2))
    assert oe.width() == pytest.approx(me.width(), abs=1.0)
    assert me.right() <= 800.5
    assert me.left() - oe.right() == pytest.approx(COLUMN_GAP_PX, abs=1.0)


@pytest.mark.parametrize(
    ("mode", "absent", "present"),
    [
        (ViewMode.OLD_ENGLISH, "The king came.", "Se cyning cwom."),
        (ViewMode.MODERN_ENGLISH, "Se cyning cwom.", "The king came."),
    ],
)
def test_mode_switch_rebuilds_with_one_content_column(
    db_session, fonts, mode, absent, present
):
    doc, _, _ = _build(
        db_session, fonts, [_Spec("Se cyning cwom.", "The king came.")], mode
    )
    table = _table(doc)
    assert table.columns() == 2
    text = doc.toPlainText()
    assert present in text
    assert absent not in text


def test_build_clears_the_document_first(db_session, fonts):
    doc, chapter, _ = _build(db_session, fonts, [_Spec("Se cyning.", "King.")])
    project = Project(name="empty")
    builder = ChapterTableBuilder(fonts[0], fonts[1], NoteNumbering(project))
    builder.build(doc, chapter, ViewMode.OLD_ENGLISH)
    assert _table(doc).columns() == 2
    assert doc.toPlainText().count("Se cyning.") == 1


def test_paragraph_tops_align_across_columns_despite_different_wrapping(
    db_session, fonts
):
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec("Se cyning cwom to þam ham.", "The king came."),
            _Spec("Se cyning cwom to þam ham.", ""),
            _Spec("Se cyning cwom to þam ham.", ""),
        ],
    )
    doc.setTextWidth(400)
    doc.size()
    table = _table(doc)
    tops = [_top(doc, _cell_block(table, 0, c)) for c in (0, 1, 2)]
    assert tops[0] == tops[1] == tops[2]


def test_prose_line_pitch_is_identical_in_oe_and_me(db_session, fonts):
    long_oe = " ".join(["Se cyning cwom to þam ham and"] * 3)
    long_me = " ".join(["The king came to the home and then he went"] * 3)
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec(long_oe, long_me, paragraph=1),
            _Spec("Ende.", "End.", paragraph=2),
        ],
    )
    doc.setTextWidth(480)
    doc.size()
    table = _table(doc)
    counts = []
    for col in (1, 2):
        lines = _lines(_cell_block(table, 0, col))
        assert len(lines) >= 2
        assert _pitches(_cell_block(table, 0, col)) == {float(PROSE_LINE_HEIGHT_PX)}
        counts.append(len(lines))
    # Row height is the taller cell plus the row gap, a whole number of lines.
    pitch = _top(doc, _cell_block(table, 1, 1)) - _top(doc, _cell_block(table, 0, 1))
    assert pitch - ROW_GAP_PX == max(counts) * PROSE_LINE_HEIGHT_PX


def test_me_column_is_inter_in_text_modern_colour_and_oe_is_junicode(db_session, fonts):
    doc, _, _ = _build(db_session, fonts, [_Spec("Se cyning cwom.", "The king came.")])
    table = _table(doc)
    for frag in _cell_fragments(table, 0, 2):
        fmt = frag.charFormat()
        assert QFontInfo(fmt.font()).family() == "Inter"
        assert fmt.font().pixelSize() == ME_FONT_PX
        assert fmt.foreground().color().name() == theme().current().text_modern
    for frag in _cell_fragments(table, 0, 1):
        font = frag.charFormat().font()
        assert font.family() == OE_FAMILY
        assert font.pixelSize() == OE_FONT_PX


def test_prose_has_paragraph_number_in_gutter_and_no_inline_sentence_numbers(
    db_session, fonts
):
    doc, _, _ = _build(
        db_session,
        fonts,
        [_Spec("Se cyning.", "King."), _Spec("Se eorl.", "Earl.")],
    )
    table = _table(doc)
    gutter = _cell_fragments(table, 0, 0)
    assert [f.text() for f in gutter] == ["1"]
    fmt = gutter[0].charFormat()
    assert fmt.property(GUTTER_PROPERTY)
    assert fmt.font().pixelSize() == 12
    assert fmt.font().weight() == QFont.Weight.DemiBold
    assert fmt.foreground().color().name() == theme().current().muted
    assert _cell_block(table, 0, 1).text() == "Se cyning. Se eorl."
    assert _cell_block(table, 0, 2).text() == "King. Earl."


def test_runs_carry_token_sentence_and_column_properties(db_session, fonts):
    doc, _, sentences = _build(
        db_session, fonts, [_Spec("Se cyning, cwom.", "The king.")]
    )
    table = _table(doc)
    token_ids = {t.id for t in sentences[0].tokens}
    seen = set()
    for frag in _cell_fragments(table, 0, 1):
        fmt = frag.charFormat()
        assert fmt.property(SENTENCE_ID_PROPERTY) == sentences[0].id
        assert fmt.property(COLUMN_PROPERTY) == Column.OLD_ENGLISH.value
        token_id = fmt.property(TOKEN_ID_PROPERTY)
        if token_id:
            seen.add(token_id)
            assert isinstance(
                fmt.property(OldEnglishTextEdit.TOKEN_INDEX_PROPERTY), int
            )
    assert seen == token_ids
    for frag in _cell_fragments(table, 0, 2):
        fmt = frag.charFormat()
        assert fmt.property(COLUMN_PROPERTY) == Column.MODERN_ENGLISH.value
        assert fmt.property(SENTENCE_ID_PROPERTY) == sentences[0].id


def test_heading_cell_spans_all_columns_with_heading_style(db_session, fonts):
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec("First", "First m", role=HeadingRole.CHAPTER, paragraph=1),
            _Spec("Body", "Body m", paragraph=2),
            _Spec("Second", "Second m", role=HeadingRole.CHAPTER, paragraph=3),
        ],
    )
    table = _table(doc)
    assert table.cellAt(0, 0).columnSpan() == 3
    first = _cell_block(table, 0, 0)
    assert first.blockFormat().topMargin() == 4
    assert first.blockFormat().bottomMargin() == 16
    frag = next(iter(_fragments(first)))
    caps = frag.charFormat().fontCapitalization()
    assert caps == QFont.Capitalization.AllUppercase
    assert frag.charFormat().fontWeight() == QFont.Weight.Bold
    later = _cell_block(table, 2, 0)
    assert later.blockFormat().topMargin() == 22
    assert later.blockFormat().bottomMargin() == 16


def test_section_and_subsection_heading_margins_are_12_and_6(db_session, fonts):
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec("Sec", role=HeadingRole.SECTION, paragraph=1),
            _Spec("Sub", role=HeadingRole.SUBSECTION, paragraph=2),
        ],
    )
    table = _table(doc)
    section = _cell_block(table, 0, 0).blockFormat()
    sub = _cell_block(table, 1, 0).blockFormat()
    assert (section.topMargin(), section.bottomMargin()) == (12, 12)
    assert (sub.topMargin(), sub.bottomMargin()) == (6, 6)


def test_heading_shows_modern_in_second_block_only_when_it_differs(db_session, fonts):
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec("Hwæt", "Listen", role=HeadingRole.SECTION, paragraph=1),
            _Spec("Same", "", role=HeadingRole.SECTION, paragraph=2),
        ],
    )
    table = _table(doc)
    first = _cell_block(table, 0, 0)
    assert first.text() == "Hwæt"
    assert first.next().text() == "Listen"
    assert _cell_block(table, 1, 0).text() == "Same"
    assert doc.toPlainText().count("Same") == 1


def test_empty_modern_heading_falls_back_to_old_english_and_does_not_repeat_it(
    db_session, fonts
):
    doc, _, _ = _build(
        db_session,
        fonts,
        [_Spec("Heading", "  ", role=HeadingRole.CHAPTER)],
        ViewMode.MODERN_ENGLISH,
    )
    assert doc.toPlainText().count("Heading") == 1
    doc, _, _ = _build(
        db_session,
        fonts,
        [_Spec("Heading", "", role=HeadingRole.CHAPTER)],
    )
    assert doc.toPlainText().count("Heading") == 1


def test_auto_titles_are_never_printed(db_session, fonts):
    doc, _, _ = _build(db_session, fonts, [_Spec("Se cyning.", "King.")])
    assert "Lines" not in doc.toPlainText()


def test_missing_modern_english_shows_placeholder(db_session, fonts):
    doc, _, _ = _build(db_session, fonts, [_Spec("Se cyning.", "")])
    assert _cell_block(_table(doc), 0, 2).text() == "[...]"


def _gaps(table, row, col):
    return [
        f
        for f in _cell_fragments(table, row, col)
        if f.charFormat().property(NOTE_ID_PROPERTY)
    ]


def test_note_numbers_are_pill_gaps_after_their_end_token(db_session, fonts):
    doc, _, _ = _build(
        db_session,
        fonts,
        [_Spec("Se cyning cwom.", "The king came.")],
        notes=[(0, 1), (0, 1)],
    )
    table = _table(doc)
    gaps = _gaps(table, 0, 1)
    assert [g.text().strip(NBSP) for g in gaps] == ["1", "2"]
    for gap in gaps:
        fmt = gap.charFormat()
        assert gap.text().startswith(NBSP)
        assert fmt.font() == NoteBadge.font()
        assert fmt.foreground().color().alpha() == 0
        assert fmt.property(COLUMN_PROPERTY) == Column.OLD_ENGLISH.value
        assert fmt.verticalAlignment() == QTextCharFormat.VerticalAlignment.AlignNormal
    assert gaps[1].position() == gaps[0].position() + gaps[0].length()
    assert not _gaps(table, 0, 2)
    assert not _gaps(table, 0, 0)
    block = doc.findBlock(gaps[0].position())
    before = block.text()[: gaps[0].position() - block.position()]
    assert before.endswith("cyning")


def test_note_gaps_do_not_change_the_line_pitch(db_session, fonts):
    text = " ".join(["Se cyning cwom to þam ham and"] * 4)
    doc, _, _ = _build(
        db_session,
        fonts,
        [_Spec(text, "King.")],
        notes=[(0, 1), (0, 5), (0, 9)],
    )
    doc.setTextWidth(300)
    doc.size()
    lines = _lines(_cell_block(_table(doc), 0, 1))
    assert len(lines) > 2
    assert _pitches(_cell_block(_table(doc), 0, 1)) == {float(PROSE_LINE_HEIGHT_PX)}


def test_row_gap_is_six_pixels_above_and_below_each_row(db_session, fonts):
    doc, _, _ = _build(
        db_session,
        fonts,
        [
            _Spec("Head", role=HeadingRole.SECTION),
            _Spec("Body", "B", paragraph=2),
        ],
    )
    table = _table(doc)
    for row, cols in ((0, (0,)), (1, (0, 1, 2))):
        for col in cols:
            fmt = table.cellAt(row, col).format().toTableCellFormat()
            assert fmt.topPadding() == ROW_GAP_PX / 2
            assert fmt.bottomPadding() == ROW_GAP_PX / 2
