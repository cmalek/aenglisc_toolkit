"""The scrollable list of project notes in the Full Translation window (ADR 0030 D5)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from oeapp.ui.mixins import AnnotationLookupsMixin, ThemedWidgetMixin
from oeapp.ui.notes_panel import ClickableNoteLabel
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from PySide6.QtGui import QMouseEvent

    from oeapp.models.note import Note

#: HTML wrapped round a search match in a note's text.
MATCH_SPAN: Final[str] = (
    '<span style="background-color: #ffeb3b; color: black;">\\1</span>'
)
#: HTML wrapped round a match in the current note (orange and underlined, ADR 0025).
CURRENT_MATCH_SPAN: Final[str] = (
    '<span style="background-color: '
    f"{AnnotationLookupsMixin.CURRENT_SEARCH_COLOR.name()}; "
    f"color: {AnnotationLookupsMixin.SEARCH_TEXT_COLOR.name()}; "
    'text-decoration: underline;">\\1</span>'
)
#: Space above and below a row's text, in pixels.
ROW_PADDING_PX: Final[int] = 4
#: Space around the list, in pixels.
LIST_MARGIN_PX: Final[int] = 10


class NoteRow(QWidget):
    """
    One note in the list: its pill and its text.

    Args:
        note_num: Number of the note.
        note: The note.
        parent: Parent widget.

    """

    #: Emitted with the note number when the row is clicked.
    clicked = Signal(int)

    def __init__(self, note_num: int, note: Note, parent: QWidget | None = None):
        """
        Initialize the instance.

        Args:
            note_num: Number of the note.
            note: The note.
            parent: Parent widget.

        """
        super().__init__(parent)
        #: Number of the note.
        self.note_num = note_num
        #: The note.
        self.note = note
        #: Whether the row is selected.
        self.is_selected = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, ROW_PADDING_PX, 0, ROW_PADDING_PX)
        layout.setSpacing(0)
        #: Label holding the painted pill and the note text.
        self.label = ClickableNoteLabel(note)
        self.label.set_number(note_num)
        self.label.setText(note.note_text_md)
        self.label.setWordWrap(True)
        self.label.clicked.connect(lambda _note: self.clicked.emit(self.note_num))
        layout.addWidget(self.label)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"Note {note_num}")
        self.setAccessibleDescription(note.note_text_md)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Emit :attr:`clicked` when the row outside the label is left-clicked.

        Args:
            event: Mouse press event.

        """
        # A press on the label reaches both the label's own signal and, because
        # a QLabel ignores it, this handler; the label's signal covers it.
        if event.button() == Qt.MouseButton.LeftButton and (
            not self.label.geometry().contains(event.position().toPoint())
        ):
            self.clicked.emit(self.note_num)
        super().mousePressEvent(event)

    def set_selected(self, selected: bool) -> None:
        """
        Set the selected state, which the stylesheet tints.

        Args:
            selected: Whether the row is selected.

        Side Effects:
            Sets the ``selected`` style property and re-polishes the row.

        """
        self.is_selected = selected
        set_style_property(self, "selected", "true" if selected else None)

    def set_text_html(self, html: str) -> None:
        """
        Show the note text with search highlighting.

        Args:
            html: The note text, with highlight spans.

        """
        self.label.setText(html)


class NotesFooter(ThemedWidgetMixin, QWidget):
    """
    The project's notes as a scrollable list of rows.

    It owns the one scroll area of the notes section; the collapsible bar
    around it is :class:`NotesSection` (ADR 0030 D5).

    Args:
        notes: Pairs of note number and note, in numbering order.
        parent: Parent widget.

    """

    #: Emitted with the note number when a row is clicked.
    note_clicked = Signal(int)

    def __init__(self, notes: list[tuple[int, Note]], parent: QWidget | None = None):
        """
        Initialize the instance.

        Args:
            notes: Pairs of note number and note.
            parent: Parent widget.

        """
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        #: The one scroll area; rows scroll inside it.
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll_area)
        #: Container of the rows.
        self.container = QWidget()
        #: Layout of the rows.
        self.main_layout = QVBoxLayout(self.container)
        self.main_layout.setContentsMargins(*([LIST_MARGIN_PX] * 4))
        self.main_layout.setSpacing(0)
        self.main_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setWidget(self.container)
        #: Rows by note number.
        self.note_widgets: dict[int, NoteRow] = {}
        self.setAccessibleName("Notes list")

        if not notes:
            self.main_layout.addWidget(QLabel("No notes in this project."))
        for note_num, note in notes:
            row = NoteRow(note_num, note)
            row.clicked.connect(self.note_clicked.emit)
            self.main_layout.addWidget(row)
            self.note_widgets[note_num] = row

    def set_note_selected(self, number: int, selected: bool) -> None:
        """
        Select or deselect a note's row.

        Args:
            number: The note number; unknown numbers are ignored.
            selected: Whether the row is selected.

        """
        row = self.note_widgets.get(number)
        if row is not None:
            row.set_selected(selected)

    def clear_selection(self) -> None:
        """Deselect every row."""
        for row in self.note_widgets.values():
            row.set_selected(False)

    def ensure_note_visible(self, number: int) -> None:
        """
        Scroll the list so a note's row is in view.

        Args:
            number: The note number; unknown numbers are ignored.

        """
        row = self.note_widgets.get(number)
        if row is not None:
            self.scroll_area.ensureWidgetVisible(row)

    def content_height(self) -> int:
        """
        Return the height the rows need without scrolling.

        Returns:
            The height of the list's contents in pixels.

        """
        return self.container.sizeHint().height()

    def matching_note_numbers(self, text: str) -> list[int]:
        """
        Return the numbers of notes whose text contains ``text``.

        Args:
            text: Search text, matched without regard to case.

        Returns:
            Matching note numbers in list order; empty for empty text.

        """
        if not text:
            return []
        needle = text.lower()
        return [
            number
            for number, row in self.note_widgets.items()
            if needle in row.note.note_text_md.lower()
        ]

    def highlight_search(self, text: str, current_note: int | None = None) -> int:
        """
        Highlight search matches in the notes' text.

        Args:
            text: The text to highlight; empty clears the highlighting.
            current_note: Number of the note holding the current match, whose
                matches are orange and underlined.

        Returns:
            The number of notes that match.

        Side Effects:
            Rewrites each row's label text.

        """
        matches = set(self.matching_note_numbers(text))
        for number, row in self.note_widgets.items():
            original = row.note.note_text_md
            if number not in matches:
                row.set_text_html(original)
                continue
            span = CURRENT_MATCH_SPAN if number == current_note else MATCH_SPAN
            row.set_text_html(
                re.sub(f"({re.escape(text)})", span, original, flags=re.IGNORECASE)
            )
        return len(matches)
