"""Notes panel UI component."""

import re
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QLabel,
    QLayout,
    QVBoxLayout,
    QWidget,
)

from oeapp.ui.dialogs.note_dialog import NoteDialog
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import set_style_property, ui_font
from oeapp.utils import clear_layout

if TYPE_CHECKING:
    from oeapp.models.note import Note
    from oeapp.models.sentence import Sentence
    from oeapp.ui.sentence_card import SentenceCard


class ClickableNoteLabel(QLabel):
    """
    QLabel that emits signals when clicked or double-clicked.

    Args:
        note: Note to display
        parent: Parent widget

    """

    #: Signal emitted when the note is clicked (emits Note)
    clicked = Signal(object)
    #: Signal emitted when the note is double-clicked (emits Note)
    double_clicked = Signal(object)

    def __init__(self, note: "Note", parent: QWidget | None = None):
        """
        Initialize the instance.

        Args:
            note: Note.
            parent: Parent.

        """
        super().__init__(parent)
        #: Note.
        self.note = note
        #: Number shown in the pill before the text (``None`` for no pill).
        self.number: int | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_number(self, number: int) -> None:
        """
        Show the note's number in a pill before its text.

        Args:
            number: The note number (1-based).

        Side Effects:
            Reserves room for the pill at the left and repaints.

        """
        self.number = number
        width = int(NoteBadge.width_for(str(number)))
        self.setContentsMargins(width + 2 * NoteBadge.GAP, 0, 0, 0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        """
        Paint the text, then the number pill level with the first line.

        Args:
            event: The paint event.

        """
        super().paintEvent(event)
        if self.number is None:
            return
        metrics = QFontMetricsF(self.font())
        baseline = self.contentsRect().top() + metrics.ascent()
        # The pill's center sits at about half the x-height above the baseline,
        # so it reads as the marker for this line of text.
        center = baseline - metrics.xHeight() / 2
        box = QRectF(
            0,
            center - NoteBadge.HEIGHT / 2,
            NoteBadge.width_for(str(self.number)),
            NoteBadge.HEIGHT,
        )
        painter = QPainter(self)
        NoteBadge.paint(painter, box, str(self.number))
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Handle mouse left button press event by emitting the :attr:`clicked`
        signal.

        Args:
            event: Mouse press event

        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.note)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Handle mouse double-click event by emitting the :attr:`double_clicked` signal.

        Args:
            event: Mouse double-click event

        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.note)
        super().mouseDoubleClickEvent(event)


class NotesPanel(QWidget):
    """
    Widget displaying notes panel.

    Keyword Args:
        sentence: Sentence to display notes for
        parent: Parent widget

    """

    # -------------------------------------------------------------------------
    # Signals
    # -------------------------------------------------------------------------

    #: Signal emitted when a note is clicked.
    note_clicked = Signal(object)
    #: Signal emitted when a note is double-clicked.
    note_double_clicked = Signal(object)

    # -------------------------------------------------------------------------
    # Constants
    # -------------------------------------------------------------------------

    #: Font size in points for note labels.
    FONT_SIZE_IN_POINTS: Final[int] = 11

    def __init__(
        self,
        sentence: "Sentence | None" = None,
        parent: QWidget | None = None,
    ):
        """
        Initialize the instance.

        Args:
            sentence: Sentence.
            parent: Parent.

        """
        super().__init__(parent)
        assert sentence is not None, "Sentence must be provided"  # noqa: S101
        #: Sentence.
        self.sentence = cast("Sentence", sentence)
        #: Card.
        self.card = cast("SentenceCard", parent)
        assert self.card.main_window is not None  # noqa: S101
        #: Main window.
        self.main_window = self.card.main_window
        #: App context.
        self.app_context = self.main_window.app_context
        self.build()

    def build(self) -> None:
        """Set up the UI layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        # Will be populated by update_notes()
        self.note_labels: list[ClickableNoteLabel] = []

    def note_line(self, note_index: int, note: "Note") -> ClickableNoteLabel:
        """
        Show a single note.

        Args:
            note_index: Note index (1-based)
            note: Note to display

        Returns:
            Note label

        """
        note_text = self.build_note(note_index, note)
        note_label = ClickableNoteLabel(note, self)
        note_label.setText(note_text)
        note_label.set_number(note_index)
        note_label.setFont(ui_font(self.FONT_SIZE_IN_POINTS))
        note_label.setWordWrap(True)
        set_style_property(note_label, "role", "footnote")
        note_label.clicked.connect(self.note_clicked.emit)
        note_label.double_clicked.connect(self.note_double_clicked.emit)
        note_label.clicked.connect(self._on_note_clicked)
        note_label.double_clicked.connect(self._on_note_double_clicked)
        return note_label

    def clear_notes(self) -> None:
        """Clear all notes."""
        for label in self.note_labels:
            label.deleteLater()
        self.note_labels.clear()

    def clear_layout(self) -> None:
        """Clear the layout and notes."""
        self.clear_notes()
        layout = self.layout()
        if layout is None:
            return
        clear_layout(cast("QLayout", layout))

    def update_notes(self, sentence: "Sentence | None" = None) -> None:
        """
        Update notes display.

        Note:
            You can't name this method "update" because it conflicts with the
            built-in method `update` in QWidget.

        Keyword Args:
            sentence: Sentence to display notes for (optional, uses
                :attr:`sentence` if ``None``)

        """
        if sentence is not None:
            self.sentence = sentence
        self.app_context.session.refresh(self.sentence, ["notes"])

        layout = self.layout()
        if layout is None:
            return
        self.clear_layout()

        notes_list = (
            list(self.sentence.notes) if self.sentence and self.sentence.notes else []
        )
        self.setVisible(bool(notes_list))
        if not notes_list:
            return

        # Display each note with dynamic numbering (1-based index)
        for note_idx, note in enumerate(self.sentence.sorted_notes, start=1):
            note_label = self.note_line(note_idx, note)
            layout.addWidget(note_label)
            self.note_labels.append(note_label)

        # If there is an active search, re-apply it
        if (
            hasattr(self.main_window, "search_input")
            and self.main_window.search_input.text()
        ):
            self.card.reapply_search()

    def matching_labels(self, pattern: str) -> list[ClickableNoteLabel]:
        """
        List the note labels whose note text contains ``pattern``.

        Matching is case-insensitive on the raw note text, the criterion the
        project-wide search uses, not on the numbered display.

        Args:
            pattern: Search pattern

        Returns:
            Matching labels, in display order.

        """
        if not pattern:
            return []
        needle = pattern.lower()
        return [
            label
            for label in self.note_labels
            if needle in (label.note.note_text_md or "").lower()
        ]

    @staticmethod
    def _mark_parts(text: str, pattern: str, *, mark_first: bool) -> tuple[str, int]:
        """
        Wrap matches in ``text`` in highlight spans, leaving HTML tags alone.

        Args:
            text: Label HTML fragment.
            pattern: Search pattern.

        Keyword Args:
            mark_first: Style the first match as the Current Match.

        Returns:
            The marked HTML and the number of matches.

        """
        count = 0
        marked = mark_first

        def replace_func(match: re.Match[str]) -> str:
            nonlocal count, marked
            count += 1
            if marked:
                marked = False
                return (
                    '<span style="background-color: #ff9632; color: #111111;">'
                    f"<u>{match.group(0)}</u></span>"
                )
            return (
                '<span style="background-color: yellow; color: black;'
                f'">{match.group(0)}</span>'
            )

        escaped_pattern = re.escape(pattern)
        parts = re.split(r"(<[^>]+>)", text)
        out = [
            part
            if part.startswith("<")
            else re.sub(escaped_pattern, replace_func, part, flags=re.IGNORECASE)
            for part in parts
        ]
        return "".join(out), count

    def highlight_search(
        self, pattern: str, *, current_note_ordinal: int | None = None
    ) -> int:
        """
        Highlight matches in all note labels.

        Args:
            pattern: Search pattern

        Keyword Args:
            current_note_ordinal: Index among :meth:`matching_labels` of the
                note whose first occurrence is the Current Match.

        Returns:
            int: Number of matches found

        """
        total_matches = 0
        if not pattern:
            # Clear highlights
            for i, note in enumerate(self.sentence.sorted_notes, start=1):
                if i <= len(self.note_labels):
                    self.note_labels[i - 1].setText(self.build_note(i, note))
            return 0

        current_label = None
        matching = self.matching_labels(pattern)
        if current_note_ordinal is not None and 0 <= current_note_ordinal < len(
            matching
        ):
            current_label = matching[current_note_ordinal]

        for i, note in enumerate(self.sentence.sorted_notes, start=1):
            if i > len(self.note_labels):
                continue

            label = self.note_labels[i - 1]
            original_text = self.build_note(i, note)
            body = note.note_text_md or ""
            split = len(original_text) - len(body)
            prefix, text = original_text[:split], original_text[split:]
            marked_prefix, prefix_matches = self._mark_parts(
                prefix, pattern, mark_first=False
            )
            marked_body, body_matches = self._mark_parts(
                text, pattern, mark_first=label is current_label
            )
            label.setText(marked_prefix + marked_body)
            total_matches += prefix_matches + body_matches

        return total_matches

    def build_note(self, note_number: int, note: "Note") -> str:  # noqa: ARG002
        """
        Format note for display.

        Format:

            .. code-block:: text

                <i>"<quoted tokens>"</i> - <note text>

            The number is not part of the text: the label paints it as a pill.

        Args:
            note_number: Note number (1-based); shown by the label, not the text
            note: Note to format

        Returns:
            Formatted note string

        """
        # Get token text
        token_text = self.sentence.get_token_surfaces(note.start_token, note.end_token)

        if token_text:
            return f'<i>"{token_text}"</i> - {note.note_text_md}'
        return note.note_text_md

    # ========================================================================
    # Event handlers
    # ========================================================================

    def _on_note_clicked(self, note: "Note") -> None:
        """
        Handle note clicked.

        - Reset the current active selection in the OE text edit
        - Highlight the note

        Args:
            note: Note.

        """
        self.card.reset_selected_token()
        self.card.oe_text_edit.highlight_note(note)

    def _on_note_double_clicked(self, note: "Note") -> None:
        """
        Handle note double-clicked.

        - End the open Typed Run
        - Open the note edit dialog

        Args:
            note: Note.

        """
        self.card.end_typed_run()
        if not note.start_token or not note.end_token:
            return

        # Open dialog for editing note
        dialog = NoteDialog(
            sentence=self.sentence,
            start_token_id=note.start_token,
            end_token_id=note.end_token,
            note=note,
            parent=self.card,
        )
        dialog.note_saved.connect(self._on_note_saved)
        dialog.note_saved.connect(self.card._on_note_saved)
        dialog.exec()

    def _on_note_saved(self, note_id: int) -> None:  # noqa: ARG002
        """
        Handle note saved signal - refresh the notes display.

        :class:`~oeapp.ui.sentence_card.SentenceCard` will re-render the OE text.

        Args:
            note_id: Note id.

        """
        self.app_context.session.refresh(self.card.sentence)
        self.update_notes()
