"""Unit tests for sentence card selection with hyphenated words."""

import pytest
from unittest.mock import Mock, MagicMock

from PySide6.QtGui import QUndoStack

from oeapp.db import get_runtime_session
from oeapp.models.note import Note
from oeapp.models.token import Token
from oeapp.models.sentence import Sentence
from oeapp.mixins import TokenOccurrenceMixin
from oeapp.ui.sentence_card import SentenceCard

from tests.conftest import create_test_project


class MockSentenceCard(TokenOccurrenceMixin):
    """Mock sentence card for testing selection logic."""

    def __init__(self, tokens, sentence_text):
        self.tokens = tokens
        self.sentence_text = sentence_text

    def _find_token_at_position(self, text: str, position: int) -> int | None:
        """
        Find the token index that contains the given character position.
        """
        if not self.tokens:
            return None

        # Build a mapping of token positions in the text
        token_positions: list[tuple[int, int, int]] = []  # (start, end, token_index)

        for token_idx, token in enumerate(self.tokens):
            surface = token.surface
            if not surface:
                continue

            token_start = self._find_token_occurrence(text, token, self.tokens)
            if token_start is None:
                continue

            token_end = token_start + len(surface)
            token_positions.append((token_start, token_end, token_idx))

        # Find which token contains the position
        for start, end, token_idx in token_positions:
            if start <= position < end:
                return token_idx

        return None


class TestSentenceCardSelection:
    """Test cases for sentence card selection with hyphenated words."""

    def test_select_hyphenated_word_by_prefix(self):
        """Test clicking prefix selects entire token."""
        # Create mock tokens
        token = Mock()
        token.surface = "ġe-wāt"
        token.order_index = 0
        tokens = [token]

        sentence_card = MockSentenceCard(tokens, "ġe-wāt")

        # Click on prefix part (position 0-2: "ġe")
        result = sentence_card._find_token_at_position("ġe-wāt", 1)
        assert result == 0

    def test_select_hyphenated_word_by_hyphen(self):
        """Test clicking hyphen selects entire token."""
        token = Mock()
        token.surface = "ġe-wāt"
        token.order_index = 0
        tokens = [token]

        sentence_card = MockSentenceCard(tokens, "ġe-wāt")

        # Click on hyphen (position 2)
        result = sentence_card._find_token_at_position("ġe-wāt", 2)
        assert result == 0

    def test_select_hyphenated_word_by_main_word(self):
        """Test clicking main word selects entire token."""
        token = Mock()
        token.surface = "ġe-wāt"
        token.order_index = 0
        tokens = [token]

        sentence_card = MockSentenceCard(tokens, "ġe-wāt")

        # Click on main word part (position 3-6: "wāt")
        result = sentence_card._find_token_at_position("ġe-wāt", 4)
        assert result == 0

    def test_highlight_hyphenated_token(self):
        """Test highlighting works for hyphenated tokens."""
        token = Mock()
        token.surface = "ġe-wāt"
        token.order_index = 0
        tokens = [token]

        sentence_card = MockSentenceCard(tokens, "Se ġe-wāt cyning")

        # Find token occurrence
        pos = sentence_card._find_token_occurrence("Se ġe-wāt cyning", token, tokens)
        assert pos == 3  # Position after "Se "

        # Verify clicking anywhere in hyphenated word selects it
        result = sentence_card._find_token_at_position("Se ġe-wāt cyning", 4)  # In "ġe"
        assert result == 0
        result = sentence_card._find_token_at_position(
            "Se ġe-wāt cyning", 6
        )  # On hyphen
        assert result == 0
        result = sentence_card._find_token_at_position(
            "Se ġe-wāt cyning", 8
        )  # In "wāt"
        assert result == 0

    def test_find_token_at_position_hyphenated(self):
        """Test _find_token_at_position with hyphenated words."""
        token1 = Mock()
        token1.surface = "Se"
        token1.order_index = 0

        token2 = Mock()
        token2.surface = "ġe-wāt"
        token2.order_index = 1

        token3 = Mock()
        token3.surface = "cyning"
        token3.order_index = 2

        tokens = [token1, token2, token3]
        sentence_card = MockSentenceCard(tokens, "Se ġe-wāt cyning")

        # Test clicking on each token
        assert sentence_card._find_token_at_position("Se ġe-wāt cyning", 0) == 0  # "Se"
        assert (
            sentence_card._find_token_at_position("Se ġe-wāt cyning", 4) == 1
        )  # "ġe" part
        assert (
            sentence_card._find_token_at_position("Se ġe-wāt cyning", 6) == 1
        )  # hyphen
        assert (
            sentence_card._find_token_at_position("Se ġe-wāt cyning", 8) == 1
        )  # "wāt" part
        assert (
            sentence_card._find_token_at_position("Se ġe-wāt cyning", 10) == 2
        )  # "cyning"

    def test_multiple_hyphenated_words_selection(self):
        """Test selection with multiple hyphenated words."""
        token1 = Mock()
        token1.surface = "ġe-wāt"
        token1.order_index = 0

        token2 = Mock()
        token2.surface = "be-bode"
        token2.order_index = 1

        tokens = [token1, token2]
        sentence_card = MockSentenceCard(tokens, "ġe-wāt be-bode")

        # Test clicking on first hyphenated word
        assert (
            sentence_card._find_token_at_position("ġe-wāt be-bode", 1) == 0
        )  # In "ġe"
        assert (
            sentence_card._find_token_at_position("ġe-wāt be-bode", 5) == 0
        )  # In "wāt"

        # Test clicking on second hyphenated word
        assert (
            sentence_card._find_token_at_position("ġe-wāt be-bode", 8) == 1
        )  # In "be"
        assert (
            sentence_card._find_token_at_position("ġe-wāt be-bode", 13) == 1
        )  # In "bode"


def test_clicking_every_part_of_a_long_sentence_selects_the_token_under_it(
    db_session, qapp, mock_main_window
):
    """Click positions in a long Old English sentence resolve to the right token.

    Moved from test_user_repro_clicks.py (test_user_problematic_sentence_clicks).
    """
    text = "Men ða lēofstan, manað ūs and myngaþ þeos hāliġe bōc þæt wē sīen  ġe-myndiġe ymb ūre sawle þearfe, ond ēac swā ūres þæs nēhstan dæġes ond þǣre tō-scadednesse ūre sāwle þonne hīo of ðam liċ-homan lǣdde bīo."
    project = create_test_project(db_session, name="Test", text=text)
    sentence = project.sentences[0]
    card = SentenceCard(
        sentence,
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
    )
    card.show()
    card.oe_text_edit.render_readonly_text()

    # "of" is at order_index 32
    # Find its position in the editor
    of_token = [t for t in card.oe_text_edit.tokens if t.order_index == 32][0]
    start, end = card.oe_text_edit.token_to_position[of_token.id]

    # Test click at START of "of"
    res = card.oe_text_edit.find_token_at_position(start)
    assert res == 32, f"Expected 32 at start of 'of' (pos {start}), got {res}"

    # Test click in MIDDLE of "of"
    res = card.oe_text_edit.find_token_at_position(start + 1)
    assert res == 32, f"Expected 32 in middle of 'of' (pos {start + 1}), got {res}"

    # Test click at END of "of"
    # End position is inclusive for find_token_at_position
    res = card.oe_text_edit.find_token_at_position(end)
    assert res == 32, f"Expected 32 at end of 'of' (pos {end}), got {res}"

    # "hīo" is at order_index 31
    hio_token = [t for t in card.oe_text_edit.tokens if t.order_index == 31][0]
    h_start, h_end = card.oe_text_edit.token_to_position[hio_token.id]

    res = card.oe_text_edit.find_token_at_position(h_start)
    assert res == 31


def test_click_on_word_boundary_selects_the_expected_token(
    db_session, qapp, mock_main_window
):
    """Clicks at the start of word2 and the end of word1 pick the right token.

    Moved from test_selection_edges.py (test_token_selection_edge_cases).
    """
    text = "word1 word2"
    project = create_test_project(db_session, name="Test", text=text)
    sentence = project.sentences[0]
    card = SentenceCard(
        sentence,
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
    )
    card.show()

    # Ensure rendered
    card.oe_text_edit.render_readonly_text()

    # Text: "word1 word2"
    # word1 (0): 0-5
    # space: 5-6
    # word2 (1): 6-11

    # Test click on START of word2 (pos 6)
    # find_token_at_position should return 1 (word2)
    res = card.oe_text_edit.find_token_at_position(6)
    assert res == 1

    # Test click on END of word1 (pos 5)
    # This is exactly between '1' and ' '.
    res = card.oe_text_edit.find_token_at_position(5)
    assert res == 0


class TestSentenceCardSelectionRobustness:
    """Test cases for robust token selection.

    Moved from test_token_selection_robustness.py (TestTokenSelectionRobustness).
    """

    def test_tokens_stay_selectable_with_note_superscripts_and_extra_spaces(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """
        Test that tokens are correctly selected even with superscripts and extra spaces.
        This reproduces the problematic sentence provided by the user.
        """
        text = "Men ða lēofstan, manað ūs and myngaþ þeos hāliġe bōc þæt wē sīen  ġe-myndiġe ymb ūre sawle þearfe, ond ēac swā ūres þæs nēhstan dæġes ond þǣre tō-scadednesse ūre sāwle þonne hīo of ðam liċ-homan lǣdde bīo."
        project = create_test_project(db_session, name="Test Project", text=text)
        sentence = project.sentences[0]

        # Add some notes to trigger superscripts
        # 'of' is at tokens[32] (0-indexed)
        # last 'ūre' is at tokens[28]
        tokens = sentence.tokens
        of_token = tokens[32]
        ure_token = tokens[28]

        note1 = Note(
            sentence_id=sentence.id,
            start_token=of_token.id,
            end_token=of_token.id,
            note_text_md="Note on of",
        )
        note2 = Note(
            sentence_id=sentence.id,
            start_token=ure_token.id,
            end_token=ure_token.id,
            note_text_md="Note on ure",
        )
        db_session.add(note1)
        db_session.add(note2)
        db_session.commit()

        # Re-fetch everything from DB
        db_session.refresh(sentence)
        for t in sentence.tokens:
            db_session.refresh(t)

        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        card.show()
        qtbot.addWidget(card)

        # Force a render
        card.oe_text_edit.render_readonly_text()

        # Find 'of' in the editor using positions
        card_of_token = card.oe_text_edit.tokens[32]
        assert card_of_token.id in card.oe_text_edit.token_to_position
        of_start, of_end = card.oe_text_edit.token_to_position[card_of_token.id]

        # Middle of 'of'
        of_mid = (of_start + of_end) // 2

        token_idx = card.oe_text_edit.find_token_at_position(of_mid)
        assert token_idx == 32

        # Test selection of 'ūre'
        card_ure_token = card.oe_text_edit.tokens[28]
        assert card_ure_token.id in card.oe_text_edit.token_to_position
        ure_start, ure_end = card.oe_text_edit.token_to_position[card_ure_token.id]
        ure_mid = (ure_start + ure_end) // 2
        token_idx = card.oe_text_edit.find_token_at_position(ure_mid)
        assert token_idx == 28

    def test_selecting_a_token_in_one_card_deselects_other_cards(
        self, db_session, qapp, qtbot
    ):
        """
        Test that selecting a token in one card clears selections in other cards.
        """
        session = get_runtime_session()
        from oeapp.models.project import Project
        from oeapp.ui.main_window import MainWindow

        window = MainWindow()
        window.app_context.session = db_session

        text1 = "Sentence one."
        text2 = "Sentence two."
        project = create_test_project(
            db_session,
            name="Test Project",
            text=text1 + " " + text2,
        )
        db_session.commit()
        db_session.refresh(project)

        project = Project.get(project.id, session=session)
        window.load_project(project)
        window.show()
        qtbot.addWidget(window)

        project_ui = window.project_ui
        assert len(project_ui.sentence_cards) == 2

        card1 = project_ui.sentence_cards[0]
        card2 = project_ui.sentence_cards[1]

        # Ensure rendered
        card1.oe_text_edit.render_readonly_text()
        card2.oe_text_edit.render_readonly_text()

        # Select token in card1
        token1 = card1.oe_text_edit.tokens[0]
        card1.oe_text_edit.set_selected_token_index(0)
        card1.oe_text_edit.span_highlighter.highlight(token1.order_index)
        card1.token_selected_for_details.emit(token1, card1.sentence, card1)

        assert card1.oe_text_edit.current_token_index() == 0
        assert card1.oe_text_edit.span_highlighter.is_highlighted

        # Select token in card2
        token2 = card2.oe_text_edit.tokens[0]
        card2.oe_text_edit.set_selected_token_index(0)
        card2.oe_text_edit.span_highlighter.highlight(token2.order_index)
        card2.token_selected_for_details.emit(token2, card2.sentence, card2)

        # Card1 should be deselected
        assert card1.oe_text_edit.current_token_index() is None
        assert card1.oe_text_edit.span_highlighter.is_highlighted is False

        # Card2 should be selected
        assert card2.oe_text_edit.current_token_index() == 0
        assert card2.oe_text_edit.span_highlighter.is_highlighted
