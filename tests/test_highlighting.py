import importlib
from pathlib import Path

import oeapp.ui.highlighting as highlighting_module
import pytest
from oeapp.ui.theming import Theme, apply_theme
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import QTextEdit
from unittest.mock import patch

from PySide6.QtGui import QUndoStack
from oeapp.models.annotation import Annotation
from oeapp.ui.highlight_categories import HighlightCategories, HighlightMode
from oeapp.ui.highlight_layers import HighlightLayer
from oeapp.ui.highlight_store import HighlightStore
from oeapp.ui.highlighting import (
    SearchHighlighter,
    POSHighlighterCommand,
    CaseHighlighterCommand,
    NumberHighlighterCommand,
    NoneHighlighterCommand,
)
from oeapp.ui.search_scope import SearchScope
from oeapp.ui.sentence_card import SentenceCard
from tests.conftest import create_test_project


def _span_tint():
    from oeapp.ui.theming import theme

    palette = theme().current()
    return palette.tint(QColor(palette.accent))


def mode_entries(card):
    return card.oe_text_edit.highlight_layers._entries[HighlightLayer.MODE]


def build_card(db_session, mock_main_window, qtbot, *, store, sentence=None):
    """Build a ``SentenceCard`` sharing ``store`` (new project when no sentence)."""
    if sentence is None:
        project = create_test_project(db_session, name="Store", text="Se cyning fēoll.")
        sentence = project.sentences[0]
    card = SentenceCard(
        sentence,
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
        highlight_store=store,
    )
    qtbot.addWidget(card)
    return card


class TestHighlighting:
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

    def _annotate(self, card, db_session, fields_by_index):
        tokens = card.oe_text_edit.tokens
        db_session.add_all(tokens)
        db_session.commit()
        for index, fields in fields_by_index.items():
            tokens[index].annotation = Annotation(token_id=tokens[index].id, **fields)
        db_session.commit()
        card.sentence_highlighter.annotations = {t.id: t.annotation for t in tokens if t.id}

    def test_highlighter_initialization(self, highlighter, card):
        """A new card's highlighter starts in NONE with nothing hidden."""
        assert highlighter.card == card
        assert len(highlighter.tokens) == 3
        assert highlighter.mode is HighlightMode.NONE
        assert highlighter.hidden == frozenset()
        assert highlighter.active_command is None

    def test_commands_cover_every_mode(self, highlighter):
        """One command per mode, in menu order (was: the combo's items)."""
        assert list(highlighter.COMMANDS) == list(HighlightMode)
        assert [m.label for m in highlighter.COMMANDS] == [
            "None", "Part of speech", "Case", "Number"
        ]

    def test_set_mode_switches_command(self, highlighter, card):
        """Switching modes swaps the active command and clears on NONE."""
        highlighter.set_mode(HighlightMode.POS)
        assert isinstance(highlighter.active_command, POSHighlighterCommand)

        highlighter.set_mode(HighlightMode.NONE)
        assert isinstance(highlighter.active_command, NoneHighlighterCommand)
        assert mode_entries(card) == []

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

    def test_hidden_selection_persistence(self, highlighter):
        """Hidden categories are remembered per mode across switches."""
        highlighter.set_mode(HighlightMode.POS)
        highlighter.set_hidden({"verb", "adjective"})

        highlighter.set_mode(HighlightMode.CASE)
        assert highlighter.hidden == frozenset()

        highlighter.set_mode(HighlightMode.POS)
        assert highlighter.hidden == {"verb", "adjective"}

    def test_highlight_application(self, highlighter, card, db_session):
        """set_mode applies extra selections to the text edit."""
        self._annotate(
            card,
            db_session,
            {0: dict(pos="D", case="n", number="s"), 1: dict(pos="N", case="n", number="s")},
        )

        highlighter.set_mode(HighlightMode.POS)

        # "Se" (D) and "cyning" (N) should be highlighted
        assert len(card.oe_text_edit.extraSelections()) >= 2

    def test_idiom_is_not_a_highlighting_mode(self):
        from oeapp.ui import highlighting

        assert not hasattr(highlighting, "IdiomHighlighterCommand")
        assert list(highlighting.WholeSentenceHighlighter.COMMANDS) == [
            HighlightMode.NONE,
            HighlightMode.POS,
            HighlightMode.CASE,
            HighlightMode.NUMBER,
        ]

    def test_clear_highlights(self, highlighter, card):
        """unhighlight() recomposes the editor without needing a combo."""
        with patch.object(card.oe_text_edit, 'setExtraSelections') as mock_clear:
            highlighter.unhighlight()
            assert mock_clear.called

    def test_hiding_a_category_updates_highlights(self, highlighter, card, db_session):
        """Hiding a category removes its tokens; showing it again restores them."""
        self._annotate(
            card,
            db_session,
            {0: dict(pos="D", case="n", number="s"), 1: dict(pos="N", case="n", number="s")},
        )
        highlighter.set_mode(HighlightMode.POS)
        assert len(card.oe_text_edit.extraSelections()) >= 2

        highlighter.set_hidden({"noun"})
        assert len(card.oe_text_edit.extraSelections()) == 1

        highlighter.set_hidden(set())
        assert len(card.oe_text_edit.extraSelections()) == 2

    def test_number_highlighting_plural_verb(self, highlighter, card, db_session):
        """Plural verbs are highlighted (handling the p/pl discrepancy)."""
        self._annotate(card, db_session, {2: dict(pos="V", number="p")})

        highlighter.set_mode(HighlightMode.NUMBER)

        assert len(card.oe_text_edit.extraSelections()) > 0, "Plural verb 'p' should be highlighted"


@pytest.mark.parametrize("mode", [HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER])
def test_low_confidence_applies_in_every_mode(card, annotate_tokens, mode):
    annotate_tokens(card, {1: dict(pos="N", case="n", number="s", confidence=10)})
    card.sentence_highlighter.set_mode(mode)
    (entry,) = mode_entries(card)
    assert entry.low_confidence and entry.style.kind == mode.value


def test_none_mode_draws_nothing_even_for_low_confidence(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N", confidence=0)})
    card.sentence_highlighter.set_mode(HighlightMode.NONE)
    assert mode_entries(card) == [] and card.oe_text_edit.decorations.pieces() == []


def test_hidden_category_draws_no_dashes(card, annotate_tokens):
    annotate_tokens(card, {0: dict(pos="D", confidence=5), 1: dict(pos="N", confidence=5)})
    h = card.sentence_highlighter
    h.set_mode(HighlightMode.POS)
    h.set_hidden({"noun"})
    assert [e.style.name for e in mode_entries(card)] == ["D"]


def test_number_mode_plural_codes_share_one_category(card, annotate_tokens):
    annotate_tokens(card, {0: dict(pos="N", number="p"), 1: dict(pos="R", pronoun_number="pl")})
    card.sentence_highlighter.set_mode(HighlightMode.NUMBER)
    assert {e.style.name for e in mode_entries(card)} == {"p", "pl"}  # stored codes, one colour
    assert {HighlightCategories.find("number", e.style.name).key for e in mode_entries(card)} == {"plural"}
    card.sentence_highlighter.set_hidden({"plural"})
    assert mode_entries(card) == []


def test_unannotated_and_valueless_tokens_are_not_drawn(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="V")})  # token 0 and 2 have no annotation
    card.sentence_highlighter.set_mode(HighlightMode.CASE)  # V has no case
    assert mode_entries(card) == []


def test_rebuilt_card_restores_mode_and_hidden(db_session, mock_main_window, qtbot, annotate_tokens):
    store = HighlightStore()
    first = build_card(db_session, mock_main_window, qtbot, store=store)
    annotate_tokens(first, {0: dict(pos="D"), 1: dict(pos="N")})
    first.sentence_highlighter.set_mode(HighlightMode.POS)
    first.sentence_highlighter.set_hidden({"noun"})
    second = build_card(db_session, mock_main_window, qtbot, store=store, sentence=first.sentence)
    assert second.sentence_highlighter.mode is HighlightMode.POS
    assert second.highlight_control.mode is HighlightMode.POS
    second.oe_text_edit.render_readonly_text()
    assert [e.style.name for e in mode_entries(second)] == ["D"]


def test_escape_path_keeps_the_mode_layer(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N")})
    card.sentence_highlighter.set_mode(HighlightMode.POS)
    card.oe_text_edit.unhighlight()  # what on_escape_pressed calls on every card
    assert len(mode_entries(card)) == 1
    assert card.sentence_highlighter.mode is HighlightMode.POS


def test_control_selection_drives_the_highlighter_and_edit_resets_it(card, annotate_tokens):
    from oeapp.ui.sentence_actions import SentenceAction

    annotate_tokens(card, {1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()  # Part of speech
    assert card.sentence_highlighter.mode is HighlightMode.POS and len(mode_entries(card)) == 1
    card.perform_action(SentenceAction.EDIT_OE)  # Plan 2 action API
    assert card.sentence_highlighter.mode is HighlightMode.NONE
    assert card.highlight_control.mode is HighlightMode.NONE


def test_toggles_survive_switching_modes(card):
    h = card.sentence_highlighter
    h.set_mode(HighlightMode.CASE)
    h.set_hidden({"dative"})
    h.set_mode(HighlightMode.NUMBER)
    assert h.hidden == frozenset()
    h.set_mode(HighlightMode.CASE)
    assert h.hidden == {"dative"}


def test_edit_oe_resets_the_sentence_to_none(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N")})
    card.sentence_highlighter.set_mode(HighlightMode.POS)
    card.sentence_highlighter.reset()
    assert card.sentence_highlighter.mode is HighlightMode.NONE and mode_entries(card) == []


def test_filter_dialog_code_is_gone():
    import oeapp.ui.dialogs as dialogs

    assert not hasattr(dialogs, "SentenceFilterDialog")
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("oeapp.ui.dialogs.sentence_filters")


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

        card.highlight_search("king", SearchScope.MODERN_ENGLISH_TEXT)
        assert card.translation_edit.isReadOnly()
        assert card.translation_edit.extraSelections()

        card.highlight_search("king", SearchScope.OE_TEXT)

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
