"""Unit tests for SentenceCard."""

from unittest.mock import MagicMock, patch

import pytest
from oeapp.commands import push_command
from oeapp.db import get_runtime_session
from oeapp.models import Annotation
from oeapp.models.idiom import Idiom
from oeapp.models.token import Token
from oeapp.services.annotation_apply import AnnotationApplyService
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_control import HighlightControl
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.search_scope import SearchScope
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    apply_theme,
    contrast_ratio,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QKeyEvent, QUndoStack
from PySide6.QtWidgets import QVBoxLayout, QWidget

from tests.conftest import create_test_project, create_test_sentence


class _Signal:
    """Minimal stand-in for a Qt signal."""

    def __init__(self) -> None:
        self._slots: list = []

    def connect(self, slot) -> None:
        self._slots.append(slot)

    def emit(self, value) -> None:
        for slot in self._slots:
            slot(value)


class _InPlaceModal:
    """Stand-in modal that edits the given annotation in place, as save() does."""

    def __init__(self, *, annotation, **_kwargs) -> None:
        self.annotation = annotation
        self.annotation_applied = _Signal()

    def summary_text(self) -> str:
        return "POS: Noun"

    def exec(self) -> int:
        self.annotation.pos = "N"
        self.annotation_applied.emit(self.annotation)
        return 1


class TestSentenceCard:
    """Test cases for SentenceCard."""

    def test_sentence_card_initializes(self, db_session, qapp, mock_main_window):
        """Test SentenceCard initializes correctly."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        assert card.sentence == sentence
        assert card.undo_stack is not None
        assert card.token_table is not None

    def test_sentence_card_has_color_maps(self, db_session, qapp, mock_main_window):
        """Test SentenceCard has POS and case color maps."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        assert DARK_PALETTE.category_color("pos", "N").isValid()
        assert DARK_PALETTE.category_color("case", "n").isValid()
        assert DARK_PALETTE.category_color("number", "s").isValid()
        assert not hasattr(card, "POS_COLORS")

    def test_sentence_card_emits_token_selected_signal(
        self, db_session, qapp, mock_main_window
    ):
        """Test SentenceCard emits token_selected_for_details signal."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        # Connect signal
        received_token = None
        received_sentence = None

        def on_token_selected(token, sentence, card):
            nonlocal received_token, received_sentence
            received_token = token
            received_sentence = sentence

        card.token_selected_for_details.connect(on_token_selected)

        # Simulate token selection
        card.token_selected_for_details.emit(token, sentence, card)

        assert received_token == token
        assert received_sentence == sentence

    def test_sentence_card_handles_paragraph_start(
        self, db_session, qapp, mock_main_window
    ):
        """Test SentenceCard handles paragraph start flag."""
        project = create_test_project(db_session, name="Test", text="")

        sentence = create_test_sentence(
            db_session, project_id=project.id, text="First paragraph.", display_order=1
        )

        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        assert card.sentence.paragraph.order == 1

    def test_token_navigation_next_prev(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """Test token navigation using arrow keys."""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent

        project = create_test_project(db_session, name="Test", text="Se cyning fēoll")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        # Manually render to populate positions
        card.oe_text_edit.render_readonly_text()
        card.show()
        qtbot.addWidget(card)

        # 1. Select first token (Se)
        card.oe_text_edit.set_selected_token_index(0)
        card.token_table.select_token(0)

        # 2. Press Right Arrow -> should move to "cyning" (index 1)
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event)

        assert card.oe_text_edit.current_token_index() == 1
        assert card.token_table.table.currentRow() == 1

        # 3. Press Right Arrow -> should move to "fēoll" (index 2)
        event2 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event2)
        assert card.oe_text_edit.current_token_index() == 2
        assert card.token_table.table.currentRow() == 2

        # 4. Press Right Arrow at end -> should stay at "fēoll" (index 2)
        event3 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event3)
        assert card.oe_text_edit.current_token_index() == 2
        assert card.token_table.table.currentRow() == 2

        # 5. Press Left Arrow -> should move back to "cyning" (index 1)
        event_left = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event_left)
        assert card.oe_text_edit.current_token_index() == 1
        assert card.token_table.table.currentRow() == 1

        # 6. Press Left Arrow -> should move back to "Se" (index 0)
        event_left2 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event_left2)
        assert card.oe_text_edit.current_token_index() == 0
        assert card.token_table.table.currentRow() == 0

        # 7. Press Left Arrow at start -> should stay at "Se" (index 0)
        event_left3 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event_left3)
        assert card.oe_text_edit.current_token_index() == 0
        assert card.token_table.table.currentRow() == 0

    def test_enter_key_opens_annotation_modal(
        self, db_session, qapp, qtbot, monkeypatch, mock_main_window
    ):
        """Test that pressing Enter key opens the annotation modal when a token is selected."""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent

        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        # Mock _open_annotation_modal to see if it's called
        mock_open_modal = MagicMock()
        monkeypatch.setattr(card, "_open_annotation_modal", mock_open_modal)

        # Select a token
        card.oe_text_edit.set_selected_token_index(0)

        # Press Enter
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Enter, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event)

        assert mock_open_modal.called
        assert event.isAccepted()

        # Press Return (standard Enter)
        mock_open_modal.reset_mock()
        event2 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event2)

        assert mock_open_modal.called
        assert event2.isAccepted()

    def test_enter_key_in_edit_mode_not_intercepted(
        self, db_session, qapp, qtbot, monkeypatch, mock_main_window
    ):
        """Test that Enter key is NOT intercepted by SentenceCard when in edit mode."""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent

        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        # Enter edit mode
        card._on_edit_oe_clicked()
        assert card.oe_text_edit.in_edit_mode is True

        # Mock _open_annotation_modal
        mock_open_modal = MagicMock()
        monkeypatch.setattr(card, "_open_annotation_modal", mock_open_modal)

        # Select a token (even though in edit mode, it might have an index)
        card.oe_text_edit.set_selected_token_index(0)

        # Press Enter
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Enter, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event)

        # Should NOT call open_modal.
        # Note: QTextEdit will accept the event to insert a newline.
        assert not mock_open_modal.called

    def test_enter_key_without_token_selected_does_nothing(
        self, db_session, qapp, qtbot, monkeypatch, mock_main_window
    ):
        """Test that Enter key does nothing if no token is selected."""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent

        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        # Ensure no token selected
        card.oe_text_edit.reset_selection()

        # Mock _open_annotation_modal
        mock_open_modal = MagicMock()
        monkeypatch.setattr(card, "_open_annotation_modal", mock_open_modal)

        # Press Enter
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Enter, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event)

        assert not mock_open_modal.called
        assert not event.isAccepted()

    def _create_card_with_idiom(self, db_session, qtbot, mock_main_window):
        project = create_test_project(
            db_session, name="Test", text="Se cyning fēoll on eorþan"
        )
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        card.oe_text_edit.render_readonly_text()
        card.show()

        db_session.refresh(sentence)
        card.set_tokens()
        card.oe_text_edit.render_readonly_text()

        tokens = list(card.oe_text_edit.tokens)
        idiom = Idiom(
            sentence_id=sentence.id,
            start_token_id=tokens[0].id,
            end_token_id=tokens[1].id,
        )
        idiom.sentence = sentence
        idiom.start_token = tokens[0]
        idiom.end_token = tokens[1]
        sentence.idioms.append(idiom)
        idiom.save()
        db_session.commit()
        db_session.refresh(sentence)
        card.set_tokens()
        card.oe_text_edit.idioms = sentence.idioms
        card.oe_text_edit.render_readonly_text()
        tokens = list(card.oe_text_edit.tokens)
        idiom = card.oe_text_edit.idioms[0]
        return card, tokens, idiom

    def test_double_click_selected_idiom_opens_idiom_modal(
        self, db_session, qtbot, monkeypatch, mock_main_window
    ):
        card, tokens, idiom = self._create_card_with_idiom(
            db_session, qtbot, mock_main_window
        )
        card.oe_text_edit.selector.idiom_selection(tokens[0].order_index)
        card.oe_text_edit.selector.idiom_selection(tokens[1].order_index)
        selection = card.oe_text_edit.current_range()

        idiom_calls = []
        token_calls = []
        monkeypatch.setattr(card.controller, "open_idiom_modal", idiom_calls.append)
        monkeypatch.setattr(card.controller, "open_token_modal", token_calls.append)
        monkeypatch.setattr(
            card.oe_text_edit, "find_token_at_position", lambda _: tokens[0].order_index
        )

        from PySide6.QtGui import QMouseEvent

        event = QMouseEvent(
            QMouseEvent.Type.MouseButtonDblClick,
            QPoint(0, 0),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        card.oe_text_edit.mouseDoubleClickEvent(event)

        assert idiom_calls and idiom_calls[0].id == idiom.id
        assert token_calls == []
        assert card.oe_text_edit.current_range() == selection

    def test_token_table_selection_syncs_to_card(
        self, db_session, qapp, mock_main_window
    ):
        """Test that selecting a token in the table updates the card state."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        # Manually render to populate positions
        card.oe_text_edit.render_readonly_text()

        # Select second token in table
        token = sentence.tokens[1]
        card.token_table.token_selected.emit(token)

        assert card.oe_text_edit.current_token_index() == token.order_index
        assert card.oe_text_edit.span_highlighter.is_highlighted

    def test_arrow_keys_in_edit_mode_move_cursor(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """Test that arrow keys move the cursor instead of tokens in edit mode."""
        project = create_test_project(
            db_session, name="TestEdit", text="Se cyning fēoll"
        )
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        card.show()

        # Enter edit mode
        card._on_edit_oe_clicked()
        assert card.oe_text_edit.in_edit_mode is True
        assert card.oe_text_edit.isReadOnly() is False

        # Set cursor position to end (length of "Se cyning fēoll" is 15)
        text = "Se cyning fēoll"
        card.oe_text_edit.setPlainText(text)
        cursor = card.oe_text_edit.textCursor()
        cursor.setPosition(len(text))
        card.oe_text_edit.setTextCursor(cursor)
        assert card.oe_text_edit.textCursor().position() == 15

        # Press Left Arrow - should move cursor left (to 14)
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.NoModifier)
        card.oe_text_edit.keyPressEvent(event)
        assert card.oe_text_edit.textCursor().position() == 14
        # Token selection should not have changed from None
        assert card.oe_text_edit.current_token_index() is None

    def test_split_save_then_annotate_new_token_does_not_crash(
        self, db_session, qapp, monkeypatch, mock_main_window
    ):
        """
        Regression test for split/save then annotation selection crash.
        """
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        text_edit = card.oe_text_edit

        # Split one token into two and save.
        card._on_edit_oe_clicked()
        text_edit.setPlainText("Se cyn ing")
        card._on_save_oe_clicked()

        # Verify mappings were rebound to the live text edit state.
        selector = text_edit.selector
        assert selector is not None
        assert selector.tokens_by_index is text_edit.tokens_by_index
        assert selector.order_to_list_index is text_edit.order_to_list_index
        assert text_edit.span_highlighter is not None
        assert text_edit.span_highlighter.tokens_by_index is text_edit.tokens_by_index

        # Ensure we target a newly split token index.
        assert 2 in text_edit.tokens_by_index
        new_order_index = 2

        open_modal = MagicMock()
        monkeypatch.setattr(card, "_open_annotation_modal", open_modal)
        monkeypatch.setattr(
            text_edit,
            "find_token_at_position",
            lambda _cursor_pos: new_order_index,
        )

        # Must not raise assertion errors from stale token order indices.
        text_edit.annotate_token(QPoint(0, 0))

        assert open_modal.called
        assert text_edit.current_token_index() == new_order_index
        assert text_edit.current_token_index() is not None
        assert text_edit.current_token_index() >= 0

    def test_open_annotation_modal_uses_oe_selected_token_when_table_unselected(
        self, db_session, qapp, monkeypatch, mock_main_window
    ):
        """
        Ensure modal token resolution follows OE selection, not table fallback.
        """
        project = create_test_project(db_session, name="Test", text="Se cyn ing")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        text_edit = card.oe_text_edit

        # Pick token "cyn" (order index 1 in this controlled sentence).
        assert 1 in text_edit.tokens_by_index
        selected = text_edit.tokens_by_index[1]
        text_edit.set_selected_token_index(1, emit=False)
        card.token_table.table.clearSelection()

        opened_tokens = []
        monkeypatch.setattr(card.controller, "open_idiom_modal", lambda _idiom: None)
        monkeypatch.setattr(card.controller, "open_token_modal", opened_tokens.append)

        card._open_annotation_modal()

        assert len(opened_tokens) == 1
        assert opened_tokens[0].id == selected.id

    def test_token_table_selection_handler_remaps_stale_token_by_id(
        self, db_session, qapp, mock_main_window
    ):
        """
        If a stale token object is emitted, remap via token ID to live token.
        """
        project = create_test_project(db_session, name="Test", text="Se cyn ing")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        live_token = card.oe_text_edit.tokens_by_index[1]

        # Simulate stale pre-retokenization object shape.
        stale = Token(sentence_id=sentence.id, order_index=-1, surface="stale")
        stale.id = live_token.id

        card._on_token_table_token_selected(stale)

        assert card.oe_text_edit.current_token_index() == live_token.order_index
        assert card.oe_text_edit.current_token_index() >= 0

    def test_sentence_card_has_highlighter(self, db_session, qapp, mock_main_window):
        """Test that SentenceCard has a SentenceHighlighter."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        assert card.sentence_highlighter is not None
        assert card.sentence_highlighter.card == card

    def test_sentence_card_highlight_control_in_header(
        self, db_session, qapp, mock_main_window
    ):
        """The Highlight control is the card's mounted highlight widget."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        assert isinstance(card.highlight_control, HighlightControl)
        assert card.highlight_widget is card.highlight_control
        assert card.highlight_control.parentWidget() is card.header.highlight_slot
        assert card.highlight_control.mode is HighlightMode.NONE

    def test_annotation_applied_updates_existing_token_annotation(
        self, db_session, qapp, mock_main_window
    ):
        """Applying a token annotation updates the existing row via the command."""
        session = get_runtime_session()
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]

        existing = Annotation.get_by_token(token.id, session=session)
        if not existing:
            existing = Annotation(token_id=token.id, pos="V")
            existing.save()
        else:
            existing.pos = "V"
            existing.save()

        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        new_ann = Annotation(token_id=token.id, pos="N")
        edit = AnnotationApplyService().begin(existing)
        card.controller.apply_annotation(edit, new_ann)

        updated = Annotation.get_by_token(token.id, session=session)
        assert updated.pos == "N"

    def test_annotation_applied_updates_existing_idiom_annotation(
        self, db_session, qapp, mock_main_window
    ):
        """Applying an idiom annotation updates the existing row via the command."""
        session = get_runtime_session()
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token1 = sentence.tokens[0]
        token2 = sentence.tokens[1]

        idiom = Idiom(
            sentence_id=sentence.id, start_token_id=token1.id, end_token_id=token2.id
        )
        idiom.save()

        existing = Annotation(idiom_id=idiom.id, pos="V")
        existing.save()

        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        new_ann = Annotation(idiom_id=idiom.id, pos="N")
        edit = AnnotationApplyService().begin(existing)
        card.controller.apply_annotation(edit, new_ann)

        updated = Annotation.get_by_idiom(idiom.id, session=session)
        assert updated.pos == "N"

    def test_idiom_annotation_applied_creates_idiom_via_command(
        self, db_session, qapp, mock_main_window
    ):
        """A brand-new idiom is created through the command, not idiom.save()."""
        session = get_runtime_session()
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token1 = sentence.tokens[0]
        token2 = sentence.tokens[1]

        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        new_idiom = Idiom(
            sentence_id=sentence.id,
            start_token_id=token1.id,
            end_token_id=token2.id,
        )
        annotation = Annotation(pos="N")
        annotation.idiom = new_idiom

        card.controller.apply_annotation(
            AnnotationApplyService().begin(None), annotation
        )

        assert new_idiom.id is not None
        saved = Annotation.get_by_idiom(new_idiom.id, session=session)
        assert saved is not None
        assert saved.pos == "N"

    @pytest.mark.usefixtures("qapp")
    def test_failed_annotation_push_does_not_paint(self, db_session, mock_main_window):
        """A failed push leaves the card unpainted and emits nothing."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        emitted: list[Annotation] = []
        card.annotation_applied.connect(emitted.append)
        before = card.oe_text_edit.annotations.get(token.id)

        with patch.object(card, "push", return_value=False):
            card.controller.apply_annotation(
                AnnotationApplyService().begin(None),
                Annotation(token_id=token.id, pos="N"),
            )

        assert emitted == []  # noqa: S101
        assert card.oe_text_edit.annotations.get(token.id) is before  # noqa: S101

    @pytest.mark.usefixtures("qapp")
    def test_undo_after_editing_a_token_annotation_in_the_modal(
        self, db_session, mock_main_window, monkeypatch
    ):
        """Undo restores the value the token had before the modal edited it."""
        session = get_runtime_session()
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        existing = Annotation.get_by_token(token.id, session=session) or Annotation(
            token_id=token.id
        )
        existing.pos = "V"
        existing.save()
        db_session.refresh(token)
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        monkeypatch.setattr(
            "oeapp.ui.sentence_card_controller.AnnotationModal", _InPlaceModal
        )

        card.controller.open_token_modal(token)
        assert Annotation.get_by_token(token.id, session=session).pos == "N"  # noqa: S101

        card.undo_stack.undo()
        db_session.expire_all()
        assert Annotation.get_by_token(token.id, session=session).pos == "V"  # noqa: S101

    @pytest.mark.usefixtures("qapp")
    def test_undo_after_editing_an_idiom_annotation_in_the_modal(
        self, db_session, mock_main_window, monkeypatch
    ):
        """Undo restores the value the idiom had before the modal edited it."""
        session = get_runtime_session()
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        token1 = sentence.tokens[0]
        token2 = sentence.tokens[1]
        idiom = Idiom(
            sentence_id=sentence.id, start_token_id=token1.id, end_token_id=token2.id
        )
        idiom.save()
        Annotation(idiom_id=idiom.id, pos="V").save()
        db_session.refresh(idiom)
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        monkeypatch.setattr(
            "oeapp.ui.sentence_card_controller.AnnotationModal", _InPlaceModal
        )

        card.controller.open_idiom_modal(idiom)
        assert Annotation.get_by_idiom(idiom.id, session=session).pos == "N"  # noqa: S101

        card.undo_stack.undo()
        db_session.expire_all()
        assert Annotation.get_by_idiom(idiom.id, session=session).pos == "V"  # noqa: S101

    def test_sentence_card_requires_undo_stack(
        self, db_session, qapp, mock_main_window
    ):
        """SentenceCard cannot be constructed without an undo_stack."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]

        with pytest.raises(TypeError):
            SentenceCard(sentence, main_window=mock_main_window, parent=None)

    def test_sentence_card_has_no_session_attribute(
        self, db_session, qapp, mock_main_window
    ):
        """SentenceCard no longer carries a raw session (SessionMixin removed)."""
        project = create_test_project(db_session, name="Test", text="Se cyning")
        sentence = project.sentences[0]
        card = SentenceCard(
            sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        assert not hasattr(card, "session")

    def test_hierarchy_action_emits_structure_changed_not_sentence_added(
        self, db_session, qapp, mock_main_window
    ):
        """A hierarchy toggle emits structure_changed, never sentence_added."""
        project = create_test_project(db_session, name="Test", text="Se cyning fēoll")
        sentence = project.sentences[0]
        # This project has one paragraph and one sentence, so display_order == 1
        # and the paragraph button would be hidden; force it into a splittable
        # position by adding a second sentence to the same paragraph.
        from oeapp.commands import AddSentenceCommand

        undo_stack = QUndoStack()
        add_command = AddSentenceCommand(
            project_id=project.id, reference_sentence_id=sentence.id, position="after"
        )
        push_command(undo_stack, add_command)
        db_session.refresh(sentence)
        second = sentence.paragraph.sentences[-1]

        card = SentenceCard(
            second,
            undo_stack=undo_stack,
            main_window=mock_main_window,
            parent=None,
        )

        structure_changed_ids = []
        sentence_added_ids = []
        card.structure_changed.connect(structure_changed_ids.append)
        card.sentence_added.connect(sentence_added_ids.append)

        card._on_split_paragraph_clicked()

        assert structure_changed_ids == [second.id]
        assert sentence_added_ids == []


class TestOldEnglishTextEditInternal:
    """Internal tests for OldEnglishTextEdit when used within SentenceCard."""

    def test_clickable_text_edit_ignores_arrows(self, qapp, mock_main_window):
        """Test that OldEnglishTextEdit ignores arrow keys so they bubble up when read-only."""
        from unittest.mock import PropertyMock

        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeyEvent

        widget = OldEnglishTextEdit(parent=None)
        # We need a mock sentence and card for it to work properly
        mock_sentence = MagicMock()
        type(mock_sentence).sorted_tokens = PropertyMock(return_value=([], {}))
        mock_sentence.idioms = []
        mock_card = MagicMock(sentence=mock_sentence, main_window=mock_main_window)
        # mock_card.sentence_highlighter is also needed by OldEnglishTextEdit.sentence_card setter
        mock_card.sentence_highlighter = MagicMock()
        widget.sentence_card = mock_card

        widget.setReadOnly(True)

        # Test Right Arrow - should be ignored (bubbled up)
        event_right = QKeyEvent(
            QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.NoModifier
        )
        widget.keyPressEvent(event_right)
        assert event_right.isAccepted() is False

        # Test Left Arrow - should be ignored (bubbled up)
        event_left = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.NoModifier)
        widget.keyPressEvent(event_left)
        assert event_left.isAccepted() is False

        # Test not read-only (edit mode)
        widget.setReadOnly(False)
        event_right_edit = QKeyEvent(
            QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.NoModifier
        )
        widget.keyPressEvent(event_right_edit)
        # When not read-only, it should be accepted by QTextEdit
        assert event_right_edit.isAccepted() is True


def test_highlight_search_with_a_mock_controller_paints_no_current_match(
    db_session, qapp, qtbot, mock_main_window
):
    project = create_test_project(db_session, name="Mock Ctl", text="Se cyning")
    card = SentenceCard(
        sentence=project.sentences[0],
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
    )
    qtbot.addWidget(card)
    card.translation_edit.setPlainText("The cyning")
    mock_current = mock_main_window.search_controller.current_result()
    card.highlight_search(
        "cyning", SearchScope.MODERN_ENGLISH_TEXT, None, set(), current=mock_current
    )
    assert all(
        s.format.background().color() != QColor(255, 150, 50)
        for s in card.translation_edit.extraSelections()
    )


def _make_card(
    db_session, mock_main_window, qtbot, *, verse: bool, host: QWidget | None = None
) -> SentenceCard:
    """Build a shown prose or verse card sized for pixel checks."""
    project = create_test_project(db_session, name=f"Test {verse}", text="Se cyning")
    sentence = project.sentences[0]
    if verse:
        sentence.verse_line_start = 1
        sentence.verse_line_end = 2
    card = SentenceCard(
        sentence,
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=host,
    )
    if host is None:
        qtbot.addWidget(card)
        card.resize(400, 200)
        card.show()
    return card


class TestCardStateProperties:
    """Verse and flash states are properties styled by the template."""

    def test_flash_added_toggles_property_not_stylesheet(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """flash_added sets a property and the timer clears it."""
        card = _make_card(db_session, mock_main_window, qtbot, verse=False)
        card.flash_added()
        assert card.property("flash") == "true"
        assert card.styleSheet() == ""
        card.flash_added()
        qtbot.waitUntil(lambda: not card.property("flash"), timeout=2000)
        assert card.styleSheet() == ""

    def test_verse_card_marked_by_property(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """A verse card carries verse=true and no inline stylesheet."""
        card = _make_card(db_session, mock_main_window, qtbot, verse=True)
        assert card.property("verse") == "true"
        assert card.styleSheet() == ""

    def test_card_does_not_read_theme_setting(self):
        """The card follows Theme, never QSettings theme/name."""
        import inspect

        import oeapp.ui.sentence_card as module

        assert "theme/name" not in inspect.getsource(module)

    def test_flash_and_verse_paint_theme_colors(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """Verse and flash backgrounds are theme colors that follow a switch."""
        prose = _make_card(db_session, mock_main_window, qtbot, verse=False)
        verse = _make_card(db_session, mock_main_window, qtbot, verse=True)
        try:
            apply_theme("dark")
            px = lambda c: c.grab().toImage().pixelColor(40, 4)  # noqa: E731
            assert px(verse) == QColor(DARK_PALETTE.toolbar)
            prose.flash_added()
            assert px(prose) != QColor(DARK_PALETTE.card)
            assert px(prose) != QColor(DARK_PALETTE.window)
            apply_theme("light")
            assert px(verse) == QColor(LIGHT_PALETTE.toolbar)
        finally:
            apply_theme("dark")

    @pytest.mark.parametrize("theme", ["dark", "light"])
    def test_flash_keeps_text_contrast(
        self, db_session, qapp, qtbot, mock_main_window, theme
    ):
        """Body text stays AA-readable on the real rendered flash pixel."""
        host = QWidget()
        qtbot.addWidget(host)
        prose = _make_card(db_session, mock_main_window, qtbot, verse=False, host=host)
        try:
            apply_theme(theme)
            # Whole-window grab: the tint composites over the real base.
            QVBoxLayout(host).setContentsMargins(0, 0, 0, 0)
            host.layout().addWidget(prose)
            host.resize(400, 300)
            host.show()
            qtbot.wait(50)  # let the card's deferred initial render run
            prose.flash_added()
            bg = host.grab().toImage().pixelColor(40, 4)
            palette = DARK_PALETTE if theme == "dark" else LIGHT_PALETTE
            assert contrast_ratio(bg, QColor(palette.text_body)) >= 4.5
        finally:
            apply_theme("dark")


# ---------------------------------------------------------------------------
# Highlight control and legend on the card (ADR 0028, Task 12)
# ---------------------------------------------------------------------------


@pytest.fixture
def workspace_store():
    """A session :class:`HighlightStore` shared by the cards of a test."""
    from oeapp.ui.highlight_store import HighlightStore

    return HighlightStore()


def _store_card(project, mock_main_window, qtbot, store, selection=None):
    card = SentenceCard(
        project.sentences[0],
        undo_stack=QUndoStack(),
        main_window=mock_main_window,
        parent=None,
        highlight_store=store,
        selection=selection,
    )
    qtbot.addWidget(card)
    card.oe_text_edit.render_readonly_text()
    return card


@pytest.fixture
def store_card(db_session, qapp, qtbot, mock_main_window, workspace_store):
    """A rendered card using ``workspace_store``: Se (0), cyning (1), fēoll (2)."""
    project = create_test_project(db_session, name="Store", text="Se cyning fēoll.")
    return _store_card(project, mock_main_window, qtbot, workspace_store)


def test_choosing_a_mode_shows_the_legend_and_tints(store_card, annotate_tokens):
    card = store_card
    annotate_tokens(card, {1: dict(pos="N")})
    card.show()
    card.selection.select(card)  # the legend shows on the selected card
    card.highlight_control.menu().actions()[1].trigger()  # Part of speech
    assert not card.highlight_legend.isHidden()
    assert card.highlight_legend.isVisible()
    assert len(card.oe_text_edit.extraSelections()) == 1


def test_legend_sits_directly_under_the_oe_text(store_card):
    layout = store_card.layout()
    index = layout.indexOf(store_card.oe_text_edit)
    assert layout.itemAt(index + 1).widget() is store_card.highlight_legend


def test_unselected_new_card_starts_with_legend_collapsed(store_card):
    store_card.show()
    store_card.highlight_control.menu().actions()[1].trigger()
    assert store_card.highlight_legend.isHidden()


def test_deselecting_collapses_legend_but_keeps_decorations(
    store_card, annotate_tokens
):
    card = store_card
    annotate_tokens(card, {1: dict(pos="N")})
    card.show()
    card.selection.select(card)
    card.highlight_control.menu().actions()[1].trigger()
    card.selection.clear()  # the real selection path, not apply_selection
    assert card.highlight_legend.isHidden()
    assert len(card.oe_text_edit.extraSelections()) == 1
    assert card.oe_text_edit.decorations.pieces()
    card.selection.select(card)
    assert not card.highlight_legend.isHidden()
    assert card.highlight_legend.isVisible()


def test_legend_toggle_hides_a_category_on_the_text(store_card, annotate_tokens):
    card = store_card
    card.selection.select(card)
    annotate_tokens(card, {0: dict(pos="D"), 1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()
    card.highlight_legend.chips["noun"].click()
    assert len(card.oe_text_edit.extraSelections()) == 1
    assert card.sentence_highlighter.hidden == frozenset({"noun"})


def test_clear_highlighting_resets_loaded_cards(
    store_card, annotate_tokens, workspace_store
):
    card = store_card
    card.selection.select(card)
    annotate_tokens(card, {1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()
    workspace_store.clear_all()
    assert card.sentence_highlighter.mode is HighlightMode.NONE
    assert card.highlight_legend.isHidden()
    assert card.oe_text_edit.extraSelections() == []
    assert card.highlight_control.mode is HighlightMode.NONE


def test_rebuilt_card_restores_mode_hidden_and_legend(
    db_session, qapp, qtbot, mock_main_window, workspace_store, annotate_tokens
):
    """A card rebuilt for the same sentence restores the stored state."""
    project = create_test_project(db_session, name="Rebuilt", text="Se cyning fēoll.")
    first = _store_card(project, mock_main_window, qtbot, workspace_store)
    annotate_tokens(first, {0: dict(pos="D"), 1: dict(pos="N")})
    first.highlight_control.menu().actions()[1].trigger()
    first.highlight_legend.chips["noun"].click()
    second = _store_card(project, mock_main_window, qtbot, workspace_store)
    second.show()
    second.selection.select(second)
    assert second.highlight_control.mode is HighlightMode.POS
    assert second.sentence_highlighter.hidden == frozenset({"noun"})
    assert second.highlight_legend.isVisible()
    assert not second.highlight_legend.chips["noun"].isChecked()


def test_active_mode_is_redrawn_after_a_theme_change(
    store_card, annotate_tokens, use_theme
):
    from oeapp.ui.highlight_layers import HighlightLayer

    card = store_card
    annotate_tokens(card, {1: dict(pos="N")})
    use_theme("dark")
    card.highlight_control.menu().actions()[1].trigger()
    dark_selections = card.oe_text_edit.extraSelections()  # hold: Qt frees formats
    dark = dark_selections[0].format.background().color()
    dark_swatch = QColor(card.highlight_legend.chips["noun"]._color)
    try:
        use_theme("light")
        assert card.highlight_legend.chips["noun"]._color != dark_swatch
        layers = card.oe_text_edit.highlight_layers
        assert layers.match_count(HighlightLayer.MODE) == 1
        selections = card.oe_text_edit.extraSelections()
        assert len(selections) == 1
        assert selections[0].format.background().color() != dark
    finally:
        use_theme("dark")
