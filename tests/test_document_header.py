"""Tests for the Full Translation DocumentHeader (ADR 0030 D5)."""

import pytest
from oeapp.models.full_translation_rows import RowKind
from oeapp.ui.full_translation.constants import COLUMN_GAP_PX, GUTTER_WIDTH_PX
from oeapp.ui.full_translation.document_header import DocumentHeader
from oeapp.ui.full_translation.view_mode import ViewMode
from PySide6.QtWidgets import QScrollArea

#: QTextDocument's default margin, which insets the table inside a chapter.
DOCUMENT_MARGIN = 4


@pytest.fixture
def header(qtbot):
    widget = DocumentHeader("Beowulf", "Klaeber", "Ann Author")
    qtbot.addWidget(widget)
    widget.resize(1100, 120)
    widget.show()
    return widget


def test_title_always_shown(qtbot):
    widget = DocumentHeader("Beowulf", None, None)
    qtbot.addWidget(widget)
    assert widget.title_label.text() == "Beowulf"


def test_meta_line_has_source_and_translator_on_one_line(header):
    assert header.meta_label.text() == "Source: Klaeber  ·  Translator: Ann Author"
    assert "\n" not in header.meta_label.text()


def test_meta_line_omits_a_missing_half(qtbot):
    widget = DocumentHeader("B", "Klaeber", None)
    qtbot.addWidget(widget)
    assert widget.meta_label.text() == "Source: Klaeber"


def test_meta_line_hidden_without_source_and_translator(qtbot):
    widget = DocumentHeader("B", " ", "")
    qtbot.addWidget(widget)
    widget.show()
    assert widget.meta_label.isHidden()


def test_long_meta_is_elided_and_tooltip_has_full_text(qtbot):
    source = "Very long source " * 10
    full = f"Source: {source.strip()}  ·  Translator: Ann"
    widget = DocumentHeader("B", source, "Ann")
    qtbot.addWidget(widget)
    widget.resize(300, 120)
    widget.show()
    assert widget.meta_label.text() != full
    assert widget.meta_label.text().endswith("…")
    assert widget.toolTip() == full


def test_header_does_not_scroll_with_the_stack(header):
    assert not isinstance(header, QScrollArea)
    assert header.findChildren(QScrollArea) == []


def test_info_button_emits_info_requested(header, qtbot):
    assert header.info_btn.accessibleName() == "Project info"
    with qtbot.waitSignal(header.info_requested):
        header.info_btn.click()


def _texts(strip):
    return [label.text() for label in strip.labels if not label.isHidden()]


def test_column_strip_labels_follow_the_view_mode_and_gutter_kind(header):
    header.set_row_kinds([RowKind.PARAGRAPH, RowKind.STANZA])
    header.set_mode(ViewMode.SIDE_BY_SIDE)
    assert _texts(header.column_strip) == ["¶", "Old English", "Modern English"]
    header.set_mode(ViewMode.OLD_ENGLISH)
    assert _texts(header.column_strip) == ["¶", "Old English"]
    header.set_mode(ViewMode.MODERN_ENGLISH)
    assert _texts(header.column_strip) == ["¶", "Modern English"]
    header.set_row_kinds([RowKind.STANZA, RowKind.STANZA])
    assert _texts(header.column_strip)[0] == "Line"


def test_column_strip_labels_sit_over_their_table_columns(header):
    header.set_mode(ViewMode.SIDE_BY_SIDE)
    content = header.width() - 2 * DOCUMENT_MARGIN
    share = (content - GUTTER_WIDTH_PX) / 2
    gutter, old, modern = header.column_strip.labels
    assert abs(gutter.x() - DOCUMENT_MARGIN) <= 1
    assert abs(old.x() - (DOCUMENT_MARGIN + GUTTER_WIDTH_PX)) <= 1
    # The table pads the Modern English cell by half the column gap.
    half_gap = COLUMN_GAP_PX // 2
    assert abs(modern.x() - (DOCUMENT_MARGIN + GUTTER_WIDTH_PX + share + half_gap)) <= 1


def test_single_column_labels_start_at_the_column_edge_without_padding(header):
    start = DOCUMENT_MARGIN + GUTTER_WIDTH_PX
    for mode, index in ((ViewMode.OLD_ENGLISH, 1), (ViewMode.MODERN_ENGLISH, 2)):
        header.set_mode(mode)
        assert abs(header.column_strip.labels[index].x() - start) <= 1


def test_empty_row_kinds_keep_the_paragraph_gutter(header):
    header.set_row_kinds([])
    assert header.column_strip.labels[0].text() == "¶"


def test_long_title_is_elided_and_its_tooltip_has_the_whole_title(qtbot):
    title = "A very long project title " * 12
    widget = DocumentHeader(title, None, None)
    qtbot.addWidget(widget)
    widget.resize(500, 120)
    widget.show()
    assert widget.title_label.text() != title
    assert widget.title_label.text().endswith("…")
    assert widget.title_label.toolTip() == title


def test_right_inset_narrows_the_column_strip_over_the_table(header):
    before = header.column_strip.labels[2].x()
    header.set_insets(0, 16)
    after = header.column_strip.labels[2].x()
    assert after < before


def test_left_inset_moves_the_labels_right(header):
    before = header.column_strip.labels[1].x()
    header.set_insets(9, 0)
    assert header.column_strip.labels[1].x() == before + 9
