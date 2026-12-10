"""Unit tests for NotesPanel."""

from oeapp.db import get_runtime_session
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog
from PySide6.QtGui import QUndoStack
from oeapp.ui.notes_panel import NotesPanel, ClickableNoteLabel
from oeapp.ui.sentence_card import SentenceCard
from tests.conftest import create_test_project


def _card_for(sentence, qtbot, main_window):
    """Build the SentenceCard parent that NotesPanel requires."""
    card = SentenceCard(sentence, main_window=main_window, parent=None)
    qtbot.addWidget(card)
    return card


class TestNotesPanel:
    """Test cases for NotesPanel."""

    def test_notes_panel_initialize_requires_sentence(self, db_session, qapp):
        """
        Test NotesPanel initializes correctly.
        """
        with pytest.raises(AssertionError):
            NotesPanel(parent=None)

    def test_notes_panel_initializes_with_sentence(
        self, db_session, qapp, mock_main_window
    ):
        """Test NotesPanel initializes with a sentence."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )

        assert card.notes_panel.sentence == sentence

    def test_notes_panel_displays_notes(self, db_session, qapp, mock_main_window):
        """Test NotesPanel displays notes for a sentence."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        # Create notes
        note1 = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="First note",
        )
        note2 = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Second note",
        )
        note1.save()
        note2.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        card.notes_panel.update_notes()

        # Should have note labels
        assert len(card.notes_panel.note_labels) == 2

    def test_notes_panel_handles_empty_notes(self, db_session, qapp, mock_main_window):
        """Test NotesPanel handles sentence with no notes."""
        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        card.notes_panel.update_notes()

        # Should have no note labels
        assert len(card.notes_panel.note_labels) == 0

    def test_notes_panel_emits_note_clicked_signal(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        """Test NotesPanel emits signal when note is clicked."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Test note",
        )
        note.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)

        card.notes_panel.update_notes()

        # Connect signal
        clicked_note = None

        def on_clicked(note):
            nonlocal clicked_note
            clicked_note = note

        card.notes_panel.note_clicked.connect(on_clicked)

        # Use qtbot to simulate click on first note label
        if card.notes_panel.note_labels:
            label = card.notes_panel.note_labels[0]
            qtbot.mouseClick(label, Qt.MouseButton.LeftButton)
            assert clicked_note == note

    def test_notes_panel_emits_note_double_clicked_signal(
        self, db_session, qapp, qtbot, mock_main_window, monkeypatch
    ):
        """Test NotesPanel emits signal when note is double-clicked."""
        from oeapp.models.note import Note
        from oeapp.ui.dialogs.note_dialog import NoteDialog

        # Mock exec to avoid hanging when dialog opens
        monkeypatch.setattr(NoteDialog, "exec", lambda self: QDialog.Accepted)

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Test note",
        )
        note.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)

        card.notes_panel.update_notes()

        # Connect signal
        double_clicked_note = None

        def on_double_clicked(note):
            nonlocal double_clicked_note
            double_clicked_note = note

        card.notes_panel.note_double_clicked.connect(on_double_clicked)

        # Use qtbot to simulate double-click on first note label
        if card.notes_panel.note_labels:
            label = card.notes_panel.note_labels[0]
            qtbot.mouseDClick(label, Qt.MouseButton.LeftButton)
            assert double_clicked_note == note

    def test_notes_panel_updates_when_sentence_changes(
        self, db_session, qapp, mock_main_window
    ):
        """Test NotesPanel updates when sentence changes."""
        from oeapp.models.note import Note

        project = create_test_project(
            db_session, name="Test", text="Se cyning. Þæt scip."
        )

        sentence1 = project.sentences[0]
        sentence2 = project.sentences[1]

        # Add note to first sentence
        token1 = sentence1.tokens[0]
        note = Note(
            sentence_id=sentence1.id,
            start_token=token1.id,
            end_token=token1.id,
            note_text_md="Note for sentence 1",
        )
        note.save()
        get_runtime_session().commit()  # setup: models flush, the test commits

        card = SentenceCard(
            sentence=sentence1,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        card.notes_panel.update_notes()

        assert len(card.notes_panel.note_labels) == 1

        # Update to second sentence (no notes)
        card.notes_panel.update_notes(sentence2)

        assert len(card.notes_panel.note_labels) == 0


class TestClickableNoteLabel:
    """Test cases for ClickableNoteLabel."""

    def test_clickable_note_label_initializes(self, db_session, qapp):
        """Test ClickableNoteLabel initializes correctly."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Test note",
        )

        label = ClickableNoteLabel(note, parent=None)

        assert label.note == note

    def test_clickable_note_label_emits_clicked_signal(self, db_session, qapp):
        """Test ClickableNoteLabel emits clicked signal."""
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Test", text="Se cyning")

        sentence = project.sentences[0]
        token = sentence.tokens[0]

        note = Note(
            sentence_id=sentence.id,
            start_token=token.id,
            end_token=token.id,
            note_text_md="Test note",
        )

        label = ClickableNoteLabel(note, parent=None)

        # Connect signal
        clicked_note = None

        def on_clicked(note):
            nonlocal clicked_note
            clicked_note = note

        label.clicked.connect(on_clicked)

        # Simulate click
        label.clicked.emit(note)

        assert clicked_note == note


class TestNotesPanelCurrentMark:
    ORANGE = "background-color: #ff9632; color: #111111;"

    def _panel(self, db_session, mock_main_window, qtbot, texts):
        from oeapp.models.note import Note

        project = create_test_project(db_session, name="Cur", text="Se cyning")
        sentence = project.sentences[0]
        token = sentence.tokens[0]
        for text in texts:
            Note(
                sentence_id=sentence.id,
                start_token=token.id,
                end_token=token.id,
                note_text_md=text,
            ).save()
        get_runtime_session().commit()
        card = SentenceCard(
            sentence=sentence,
            undo_stack=QUndoStack(),
            main_window=mock_main_window,
            parent=None,
        )
        qtbot.addWidget(card)
        card.notes_panel.update_notes()
        return card, card.notes_panel

    def test_matching_labels_use_note_text_not_the_numbered_display(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        _card, panel = self._panel(
            db_session, mock_main_window, qtbot, ["alpha", "beta 1"]
        )
        labels = panel.matching_labels("1")
        assert [lb.note.note_text_md for lb in labels] == ["beta 1"]
        assert len(panel.matching_labels("A")) == 2

    def test_ordinal_marks_only_that_notes_first_occurrence(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        _card, panel = self._panel(
            db_session, mock_main_window, qtbot, ["king one king", "king two"]
        )
        panel.highlight_search("king", current_note_ordinal=1)
        first, second = panel.note_labels
        assert self.ORANGE not in first.text()
        assert second.text().count(self.ORANGE) == 1
        assert "<u>king</u>" in second.text()
        assert first.text().count("background-color: yellow") == 2
        panel.highlight_search("king", current_note_ordinal=0)
        assert first.text().count(self.ORANGE) == 1
        assert first.text().count("background-color: yellow") == 1
        assert self.ORANGE not in second.text()

    def test_no_mark_without_ordinal_and_output_is_unchanged(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        _card, panel = self._panel(db_session, mock_main_window, qtbot, ["king"])
        assert panel.highlight_search("king") == 1
        text = panel.note_labels[0].text()
        assert self.ORANGE not in text
        assert "<u>" not in text
        assert 'background-color: yellow; color: black;">king</span>' in text

    def test_special_characters_note_keeps_text_and_marks_exactly_one_occurrence(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        _card, panel = self._panel(db_session, mock_main_window, qtbot, ["a < b & c"])
        panel.highlight_search("b", current_note_ordinal=0)
        text = panel.note_labels[0].text()
        assert "a < " in text and " & c" in text
        assert text.count(self.ORANGE) == 1

    def test_update_notes_keeps_the_current_mark_after_a_rebuild(
        self, db_session, qapp, qtbot, mock_main_window
    ):
        card, panel = self._panel(db_session, mock_main_window, qtbot, ["king"])
        mock_main_window.search_input = type("S", (), {"text": lambda s: "king"})()
        card.reapply_search = lambda: panel.highlight_search(
            "king", current_note_ordinal=0
        )
        panel.update_notes()
        assert len(panel.note_labels) == 1
        assert panel.note_labels[0].text().count(self.ORANGE) == 1

    assert not hasattr(NotesPanel, "NOTE_STYLE")


def test_build_note_is_a_footnote_with_body_as_suffix(make_card_with_notes):
    panel = make_card_with_notes().notes_panel
    note = panel.sentence.sorted_notes[0]
    text = panel.build_note(1, note)
    assert "<sup>" not in text  # the number is a painted pill, not text
    assert text.endswith(note.note_text_md)
    assert panel.note_labels[0].number == 1


def test_empty_panel_is_hidden_and_no_empty_state_text(make_card):
    from PySide6.QtWidgets import QLabel

    card = make_card()
    card.show()
    assert card.notes_panel.isHidden()
    assert not [
        w for w in card.findChildren(QLabel) if w.text() in ("(No notes yet)", "Notes:")
    ]


def test_footnote_labels_use_the_variant_and_no_inline_style(make_card_with_notes):
    card = make_card_with_notes()
    card.show()
    assert not card.notes_panel.isHidden()
    assert card.notes_panel.note_labels
    for label in card.notes_panel.note_labels:
        assert label.property("role") == "footnote"
        assert label.styleSheet() == ""


def test_search_highlight_never_matches_the_number_pill(make_card_with_notes):
    panel = make_card_with_notes().notes_panel
    assert panel.highlight_search("sup") == 0
    assert panel.note_labels[0].number == 1
    body_word = panel.sentence.sorted_notes[0].note_text_md.split()[0]
    assert panel.highlight_search(body_word) >= 1
    assert panel.note_labels[0].number == 1
