from pathlib import Path

import oeapp.ui.highlighting as highlighting_module
import pytest
from oeapp.ui.theming import Theme, apply_theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import QComboBox, QTextEdit
from unittest.mock import patch

from PySide6.QtGui import QUndoStack
from oeapp.models.annotation import Annotation
from oeapp.ui.highlight_layers import HighlightLayer
from oeapp.ui.highlighting import (
    SearchHighlighter,
    POSHighlighterCommand,
    CaseHighlighterCommand,
    NumberHighlighterCommand,
    NoneHighlighterCommand,
)
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.dialogs.sentence_filters import SentenceFilterDialog
from tests.conftest import create_test_project


def _span_tint():
    from oeapp.ui.theming import theme

    palette = theme().current()
    return palette.tint(QColor(palette.accent))


class TestHighlighting:
    @pytest.fixture(autouse=True)
    def patch_dialog_exec(self, monkeypatch):
        """Patch SentenceFilterDialog.exec to show() so it doesn't block tests."""
        monkeypatch.setattr(SentenceFilterDialog, "exec", lambda self: self.show())

    @pytest.fixture
    def card(self, db_session, qapp, qtbot, mock_main_window):
        project = create_test_project(db_session, name="Test Highlighting", text="Se cyning fēoll.")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        return card

    @pytest.fixture
    def highlighter(self, card):
        return card.sentence_highlighter

    def test_highlighter_initialization(self, highlighter, card):
        """Test that SentenceHighlighter initializes correctly."""
        assert highlighter.card == card
        assert len(highlighter.tokens) == 3
        assert highlighter.active_command is None
        assert isinstance(highlighter.item_selections, dict)
        # Should have selections for POS, Case, Number (those with FILTER_DIALOG_CLASS)
        assert len(highlighter.item_selections) == 3

    def test_build_combo_box(self, highlighter):
        """Test that build_combo_box creates a valid QComboBox."""
        combo = highlighter.build_combo_box()
        assert isinstance(combo, QComboBox)
        assert combo.count() == len(highlighter.HIGHLIGHTERS)
        assert combo.itemText(0) == "None"
        assert combo.itemText(1) == "Part of Speech"

    def test_on_highlighting_changed(self, highlighter, qtbot):
        """Test switching highlighting modes via combo box."""
        combo = highlighter.build_combo_box()

        # Switch to POS
        with qtbot.waitSignal(combo.currentIndexChanged):
            combo.setCurrentIndex(1)

        assert isinstance(highlighter.active_command, POSHighlighterCommand)
        pos_dialog = highlighter.active_command.dialog
        assert pos_dialog is not None
        assert pos_dialog.isVisible()

        # Switch to None
        with qtbot.waitSignal(combo.currentIndexChanged):
            combo.setCurrentIndex(0)

        assert isinstance(highlighter.active_command, NoneHighlighterCommand)
        # Previous dialog should be hidden
        assert not pos_dialog.isVisible()

    def test_pos_highlighter_get_value(self, highlighter):
        """Test POSHighlighterCommand value extraction."""
        command = POSHighlighterCommand(highlighter)
        annotation = Annotation(pos="N")
        assert command.get_value(annotation) == "N"

        annotation.pos = "V"
        assert command.get_value(annotation) == "V"

    def test_case_highlighter_get_value(self, highlighter):
        """Test CaseHighlighterCommand value extraction."""
        command = CaseHighlighterCommand(highlighter)

        # Noun with nominative case
        annotation = Annotation(pos="N", case="n")
        assert command.get_value(annotation) == "n"

        # Preposition with dative case
        annotation = Annotation(pos="E", prep_case="d")
        assert command.get_value(annotation) == "d"

        # Verb should not be highlighted for case
        annotation = Annotation(pos="V", case="n")
        assert command.get_value(annotation) is None

    def test_number_highlighter_get_value(self, highlighter):
        """Test NumberHighlighterCommand value extraction."""
        command = NumberHighlighterCommand(highlighter)

        # Noun with singular
        annotation = Annotation(pos="N", number="s")
        assert command.get_value(annotation) == "s"

        # Pronoun with plural (using pronoun_number)
        annotation = Annotation(pos="R", pronoun_number="pl")
        assert command.get_value(annotation) == "pl"

        # Preposition should not be highlighted for number
        annotation = Annotation(pos="E", number="s")
        assert command.get_value(annotation) is None

    def test_filter_selection_persistence(self, highlighter, qtbot):
        """Test that filter selections are saved when switching modes."""
        combo = highlighter.build_combo_box()

        # 1. Switch to POS
        combo.setCurrentIndex(1)
        pos_command = highlighter.active_command

        # Modify POS filter: deselect some items
        new_selection = {"V", "A"}
        pos_command.dialog.set_selected_items(new_selection)

        # 2. Switch to Case
        combo.setCurrentIndex(2)
        # Check that POS selection was saved in item_selections
        assert highlighter.item_selections[1] == new_selection

        # 3. Switch back to POS
        combo.setCurrentIndex(1)
        # Check that it was restored to the command
        assert highlighter.active_command.filter_selection == new_selection

    def test_highlight_application(self, highlighter, card, db_session):
        """Test that highlight() actually applies extra selections to the text edit."""
        # Setup tokens with annotations
        tokens = card.oe_text_edit.tokens
        # Token ids are assigned when saved
        db_session.add_all(tokens)
        db_session.commit()

        tokens[0].annotation = Annotation(token_id=tokens[0].id, pos="D", case="n", number="s")
        tokens[1].annotation = Annotation(token_id=tokens[1].id, pos="N", case="n", number="s")
        db_session.commit()

        # Update highlighter's reference to annotations
        highlighter.annotations = {t.id: t.annotation for t in tokens if t.id}

        # Switch to POS highlighting
        combo = highlighter.build_combo_box()
        combo.setCurrentIndex(1) # POS

        # Check if extra selections are set on the text edit
        selections = card.oe_text_edit.extraSelections()
        # "Se" (D) and "cyning" (N) should be highlighted
        assert len(selections) >= 2

    def test_idiom_is_not_a_highlighting_mode(self):
        from oeapp.ui import highlighting

        assert not hasattr(highlighting, "IdiomHighlighterCommand")
        assert [
            c.DESCRIPTIVE_NAME
            for c in highlighting.WholeSentenceHighlighter.HIGHLIGHTERS.values()
        ] == ["None", "Part of Speech", "Case", "Number"]

    def test_clear_highlights(self, highlighter, card):
        """Test clearing highlights."""
        highlighter.build_combo_box()

        # Mock card._clear_all_highlights
        with patch.object(card.oe_text_edit, 'setExtraSelections') as mock_clear:
            highlighter.unhighlight()
            assert mock_clear.called

    def test_show_hide_filter_dialog(self, highlighter, qtbot):
        """Test showing and hiding filter dialog from highlighter."""
        highlighter.build_combo_box()
        highlighter.highlighting_combo.setCurrentIndex(1) # POS

        active_cmd = highlighter.active_command
        assert active_cmd.dialog.isVisible()

        highlighter.hide_filter_dialog()
        assert not active_cmd.dialog.isVisible()

        highlighter.show_filter_dialog()
        assert active_cmd.dialog.isVisible()

    def test_filter_dialog_interaction(self, highlighter, card, db_session, qtbot):
        """Test that toggling a checkbox in the filter dialog updates highlights."""
        # Setup tokens with annotations
        tokens = card.oe_text_edit.tokens
        db_session.add_all(tokens)
        db_session.commit()

        tokens[0].annotation = Annotation(token_id=tokens[0].id, pos="D", case="n", number="s")
        tokens[1].annotation = Annotation(token_id=tokens[1].id, pos="N", case="n", number="s")
        db_session.commit()
        highlighter.annotations = {t.id: t.annotation for t in tokens if t.id}

        # 1. Switch to POS highlighting
        combo = highlighter.build_combo_box()
        combo.setCurrentIndex(1) # POS

        # Initially 2 highlights
        assert len(card.oe_text_edit.extraSelections()) >= 2

        # 2. Deselect Nouns (N) in the dialog
        pos_dialog = highlighter.active_command.dialog
        noun_checkbox = pos_dialog.checkboxes["N"]

        # Clicking checkbox should trigger highlight update
        noun_checkbox.setChecked(False)

        # Now only 1 highlight (D) should remain
        # Note: Depending on how markers/other highlights are handled, it might be exactly 1 or more
        # But it should definitely be less than before.
        selections = card.oe_text_edit.extraSelections()
        assert len(selections) == 1
        # The remaining selection should be for "Se" (D)
        # We can't easily check the text of the selection without more complex inspection,
        # but the count change is a good indicator.

        # 3. Reselect Nouns
        noun_checkbox.setChecked(True)
        assert len(card.oe_text_edit.extraSelections()) == 2

    def test_number_highlighting_plural_verb(self, highlighter, card, db_session):
        """Test that plural verbs are correctly highlighted (handling p/pl discrepancy)."""
        # Setup token with plural verb
        tokens = card.oe_text_edit.tokens
        db_session.add_all(tokens)
        db_session.commit()

        # "fēoll" is singular, but let's make it plural for testing
        tokens[2].annotation = Annotation(token_id=tokens[2].id, pos="V", number="p")
        db_session.commit()
        highlighter.annotations = {t.id: t.annotation for t in tokens if t.id}

        # Switch to Number highlighting
        combo = highlighter.build_combo_box()
        combo.setCurrentIndex(3) # Number

        # Check if the plural verb is highlighted
        # If there's a bug, it won't be highlighted because 'p' is not in the dialog's 's', 'd', 'pl'
        selections = card.oe_text_edit.extraSelections()

        # We also need to account for D and N which are also highlighted for number
        # tokens[0] (D) and tokens[1] (N) might not have annotations yet in this test
        # Let's ensure they don't or do.

        # The previous tests might have left annotations? No, new fixture per test.

        # Currently only tokens[2] has a number annotation.
        assert len(selections) > 0, "Plural verb 'p' should be highlighted"

class TestSingleInstanceHighlighter:
    @pytest.fixture
    def card(self, db_session, qapp, qtbot, mock_main_window):
        project = create_test_project(db_session, name="Test Single Highlighting", text="Se cyning fēoll.")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        return card

    @pytest.fixture
    def span_highlighter(self, card):
        return card.oe_text_edit.span_highlighter

    def test_initialization(self, span_highlighter, card):
        """Test that SingleInstanceHighlighter initializes correctly."""
        assert span_highlighter.card == card
        assert span_highlighter.oe_text_edit == card.oe_text_edit
        assert len(span_highlighter.tokens) == 3
        assert not span_highlighter.is_highlighted

    def test_get_token_positions(self, span_highlighter):
        """Test retrieving character positions for token ranges."""
        # Se (0-2), cyning (3-9), fēoll (10-15)
        positions = span_highlighter.get_token_positions(0, 0)
        assert len(positions) == 1
        assert positions[0] == (0, 2)

        positions = span_highlighter.get_token_positions(0, 1)
        assert len(positions) == 2
        assert positions[0] == (0, 2)
        assert positions[1] == (3, 9)

    def test_highlight_single_token(self, span_highlighter, card):
        """Test highlighting a single token."""
        span_highlighter.highlight(0)
        assert span_highlighter.is_highlighted
        assert span_highlighter._current_highlight_start == 0
        assert span_highlighter._current_highlight_length == 2

        # A lone token is a ring (editor-drawn), so it adds no native selection
        assert card.oe_text_edit.extraSelections() == []
        assert [e.first_token_id for e in card.oe_text_edit.highlight_layers._entries[HighlightLayer.SPAN]] == [card.oe_text_edit.tokens[0].id]

    def test_highlight_range(self, span_highlighter, card):
        """Test highlighting a range of tokens."""
        span_highlighter.highlight(0, 1)
        assert span_highlighter.is_highlighted
        # Range covers "Se cyning" (0 to 9)
        assert span_highlighter._current_highlight_start == 0
        assert span_highlighter._current_highlight_length == 9

        selections = card.oe_text_edit.extraSelections()
        assert len(selections) == 2  # One for each token in range

    def test_unhighlight(self, span_highlighter, card):
        """Test clearing highlights."""
        span_highlighter.highlight(0)
        assert span_highlighter.is_highlighted

        span_highlighter.unhighlight()
        assert not span_highlighter.is_highlighted
        assert card.oe_text_edit.extraSelections() == []

    def test_unhighlight_preserves_other_layers(self, span_highlighter, card):
        """Unhighlighting the span leaves the search layer alone."""
        SearchHighlighter.highlight_text(card.oe_text_edit, "fēoll")
        span_highlighter.highlight(1)  # "cyning"
        assert len(card.oe_text_edit.extraSelections()) == 1  # the ring is not native
        assert card.oe_text_edit.highlight_layers._entries[HighlightLayer.SPAN]

        span_highlighter.unhighlight()

        assert not card.oe_text_edit.highlight_layers._entries[HighlightLayer.SPAN]

        remaining = card.oe_text_edit.extraSelections()
        assert len(remaining) == 1
        assert remaining[0].format.background().color() == SearchHighlighter.SEARCH_COLOR

    def test_selected_idiom_span_still_highlights(self, span_highlighter, card):
        """The selected-idiom span colour survives the Idiom mode removal."""
        span_highlighter.highlight(0, color_name="idiom")
        highlight = card.oe_text_edit.extraSelections()[0]
        assert highlight.format.background().color() == _span_tint()

    def test_highlight_different_colors(self, span_highlighter, card):
        """Test highlighting with different defined colors."""
        span_highlighter.highlight(0, color_name="idiom")
        highlight = card.oe_text_edit.extraSelections()[0]
        assert highlight.format.background().color() == _span_tint()

    def test_highlight_invalid_color(self, span_highlighter):
        """Test that invalid color names raise AssertionError."""
        with pytest.raises(AssertionError, match="Invalid color name"):
            span_highlighter.highlight(0, color_name="nonexistent")

    def test_highlight_invalid_range(self, span_highlighter):
        """Test that invalid ranges raise AssertionError."""
        with pytest.raises(AssertionError, match="Start order must be less or equal to end order"):
            span_highlighter.highlight(1, 0)

    def test_highlight_out_of_bounds(self, span_highlighter):
        """Test highlighting out-of-bounds indices (should fail gracefully)."""
        span_highlighter.highlight(10, 11)
        assert not span_highlighter.is_highlighted

    def test_highlight_clears_previous_own_highlight(self, span_highlighter, card):
        """Test that new highlights replace old ones from the same highlighter."""
        span_highlighter.highlight(0)
        assert span_highlighter._current_highlight_start == 0

        span_highlighter.highlight(1)
        assert span_highlighter._current_highlight_start == 3  # "cyning" starts at 3

        entries = card.oe_text_edit.highlight_layers._entries[HighlightLayer.SPAN]
        assert [e.first_token_id for e in entries] == [card.oe_text_edit.tokens[1].id]


class TestSearchHighlighterClear:
    def test_clear_drops_search_marks_on_read_only_edit(self, qapp):
        """clear_highlight removes search selections even when read-only."""
        edit = QTextEdit()
        edit.setPlainText("Se cyning fēoll.")
        other = QTextEdit.ExtraSelection()
        other.cursor = QTextCursor(edit.document())
        edit.setExtraSelections([other])
        SearchHighlighter.highlight_token_ranges(edit, [(3, 9)])
        edit.setReadOnly(True)
        assert len(edit.extraSelections()) == 2

        SearchHighlighter.clear_highlight(edit)

        remaining = edit.extraSelections()
        assert len(remaining) == 1
        assert not remaining[0].format.property(
            SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY
        )

    def test_card_clears_read_only_translation_on_scope_change(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """A scope that excludes ModE clears marks on the read-only translation pane."""
        project = create_test_project(db_session, name="Clear", text="Se cyning fēoll.")
        card = SentenceCard(
            project.sentences[0],
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        card.translation_edit.setPlainText("The king fell.")

        card.highlight_search("king", "ModE text")
        assert card.translation_edit.isReadOnly()
        assert card.translation_edit.extraSelections()

        card.highlight_search("king", "OE Text")

        assert not card.translation_edit.extraSelections()


class TestCurrentRangeMark:
    def test_first_match_range_finds_first_occurrence_case_insensitively(self, qapp):
        edit = QTextEdit()
        edit.setPlainText("King king")
        assert SearchHighlighter.first_match_range(edit, "king") == (0, 4)

    def test_first_match_range_is_none_without_a_match(self, qapp):
        edit = QTextEdit()
        edit.setPlainText("Se cyning")
        assert SearchHighlighter.first_match_range(edit, "xyz") is None
        assert SearchHighlighter.first_match_range(edit, "") is None

    def test_mark_current_range_adds_one_orange_underlined_selection_that_clear_removes(
        self, qapp
    ):
        edit = QTextEdit()
        edit.setPlainText("King king")
        SearchHighlighter.highlight_text(edit, "king")
        SearchHighlighter.mark_current_range(edit, 5, 9)

        selections = edit.extraSelections()
        assert len(selections) == 3
        last = selections[-1]
        assert (last.cursor.selectionStart(), last.cursor.selectionEnd()) == (5, 9)
        assert last.format.background().color() == QColor(255, 150, 50)
        assert last.format.foreground().color() == QColor("#111111")
        assert last.format.fontUnderline()
        assert last.format.property(SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY)

        SearchHighlighter.clear_highlight(edit)
        assert edit.extraSelections() == []

    def test_highlight_text_output_is_unchanged_without_a_current_mark(self, qapp):
        edit = QTextEdit()
        edit.setPlainText("King king")
        assert SearchHighlighter.highlight_text(edit, "king") == 2
        selections = edit.extraSelections()
        assert len(selections) == 2
        assert all(
            s.format.background().color() == SearchHighlighter.SEARCH_COLOR
            for s in selections
        )
        assert not any(s.format.fontUnderline() for s in selections)


_SCHEMES = [
    ("dark", None),
    ("light", None),
    ("system", Qt.ColorScheme.Dark),
    ("system", Qt.ColorScheme.Light),
]


def _set_scheme(monkeypatch, stored, system):
    if system is not None:
        monkeypatch.setattr(Theme, "system_scheme", lambda self: system)
    apply_theme(stored)


@pytest.mark.parametrize(("stored", "system"), _SCHEMES)
def test_direct_search_selection_foreground_is_fixed(
    stored, system, qapp, qtbot, monkeypatch
):
    """Direct-path search selections use the fixed dark text in every theme."""
    _set_scheme(monkeypatch, stored, system)
    edit = QTextEdit()
    qtbot.addWidget(edit)
    edit.setPlainText("Se cyning")
    SearchHighlighter.highlight_text(edit, "cyning")
    selections = edit.extraSelections()  # keep alive: format is a view
    assert selections[0].format.foreground().color() == QColor("#111111")


@pytest.mark.parametrize(("stored", "system"), _SCHEMES)
def test_direct_token_range_foreground_is_fixed(
    stored, system, qapp, qtbot, monkeypatch
):
    """Direct-path token-range selections use the fixed dark text in every theme."""
    _set_scheme(monkeypatch, stored, system)
    edit = QTextEdit()
    qtbot.addWidget(edit)
    edit.setPlainText("Se cyning")
    assert SearchHighlighter.highlight_token_ranges(edit, [(3, 9)]) == 1
    selections = edit.extraSelections()  # keep alive: format is a view
    assert selections[0].format.foreground().color() == QColor("#111111")


def test_highlighting_module_does_not_read_theme_setting():
    source = Path(highlighting_module.__file__).read_text()
    assert "theme/name" not in source


def test_single_token_selection_is_a_ring_and_a_range_is_a_span(highlight_card):
    from oeapp.ui.highlight_layers import HighlightLayer, HighlightRole

    edit = highlight_card.oe_text_edit
    roles = lambda: {e.style.role for e in edit.highlight_layers._entries[HighlightLayer.SPAN]}  # noqa: E731
    edit.span_highlighter.highlight(1)
    assert roles() == {HighlightRole.RING}
    edit.span_highlighter.highlight(0, 1)
    assert roles() == {HighlightRole.SPAN}
    edit.span_highlighter.highlight(1, color_name="idiom")
    assert roles() == {HighlightRole.SPAN}
