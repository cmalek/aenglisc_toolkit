"""Locate the Current Match rectangle inside a sentence card."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QTextCursor, QTextDocumentFragment
from PySide6.QtWidgets import QTextEdit

from oeapp.ui.highlighting import SearchHighlighter

if TYPE_CHECKING:
    from oeapp.models.search_result import SearchResult
    from oeapp.ui.notes_panel import ClickableNoteLabel
    from oeapp.ui.sentence_card import SentenceCard


class MatchLocator:
    """
    Find the rectangle of a search match in a card's own coordinates.

    Args:
        card: Card whose widgets hold the match.

    """

    def __init__(self, card: "SentenceCard") -> None:
        """
        Initialize the instance.

        Args:
            card: Card to measure.

        """
        #: Card to measure.
        self.card = card

    def rect(
        self,
        result: "SearchResult",
        pattern: str,
        note_ordinal: int,
        max_height: int,
    ) -> QRect | None:
        """
        Locate the Current Match.

        Args:
            result: Result naming the match kind and token.
            pattern: Search pattern.
            note_ordinal: Index among the notes matching ``pattern``.
            max_height: Height above which a note label is measured by line.

        Returns:
            Rectangle in the card's coordinates, or ``None`` when the card has
            no match for ``result``.

        """
        if result.match_kind in {"oe_surface", "oe_root"}:
            return self._oe_rect(result.token_id)
        if result.match_kind == "mode_text":
            return self._mode_rect(pattern)
        if result.match_kind == "note_text":
            return self._note_rect(pattern, note_ordinal, max_height)
        return None

    def _edit_line_rect(self, edit: QTextEdit, position: int) -> QRect:
        """
        Measure the line at ``position`` of ``edit`` in card coordinates.

        The measuring cursor is never applied to ``edit``, so the user's caret
        and selection are left alone. A line outside the box's own viewport is
        first scrolled into it with the box's scrollbar.

        Side Effects:
            May move ``edit``'s vertical scrollbar.

        Args:
            edit: Text box to measure.
            position: Character offset.

        Returns:
            The line rectangle mapped into the card.

        """
        cursor = QTextCursor(edit.document())
        cursor.setPosition(position)
        local = edit.cursorRect(cursor)
        view = edit.viewport().rect()
        delta = 0
        if local.top() < view.top():
            delta = local.top() - view.top()
        elif local.bottom() > view.bottom():
            delta = local.bottom() - view.bottom()
        if delta:
            bar = edit.verticalScrollBar()
            bar.setValue(bar.value() + delta)
            local = edit.cursorRect(cursor)
        return QRect(edit.viewport().mapTo(self.card, local.topLeft()), local.size())

    def _oe_rect(self, token_id: int | None) -> QRect | None:
        """
        Locate an Old English token's line.

        Args:
            token_id: Matched token id.

        Returns:
            Line rectangle in the card, or ``None`` for an unknown token.

        """
        edit = self.card.oe_text_edit
        if token_id is None or token_id not in edit.token_to_position:
            return None
        return self._edit_line_rect(edit, edit.token_to_position[token_id][0])

    def _mode_rect(self, pattern: str) -> QRect | None:
        """
        Locate the first occurrence in the Modern English box.

        Args:
            pattern: Search pattern.

        Returns:
            Line rectangle in the card, or ``None`` without a match.

        """
        edit = self.card.translation_edit
        found = SearchHighlighter.first_match_range(edit, pattern)
        if found is None:
            return None
        return self._edit_line_rect(edit, found[0])

    def _note_rect(
        self, pattern: str, note_ordinal: int, max_height: int
    ) -> QRect | None:
        """
        Locate a note: its label, or its matching line when the label is tall.

        Args:
            pattern: Search pattern.
            note_ordinal: Index among the matching notes.
            max_height: Height above which the line is measured.

        Returns:
            Rectangle in the card, or ``None`` when the ordinal is stale.

        """
        labels = self.card.notes_panel.matching_labels(pattern)
        if not 0 <= note_ordinal < len(labels):
            return None
        label = labels[note_ordinal]
        whole = QRect(label.mapTo(self.card, QPoint(0, 0)), label.size())
        if label.height() <= max_height:
            return whole
        line = self._label_line_rect(label, pattern)
        if line is None:
            return whole
        return line.translated(whole.topLeft())

    @staticmethod
    def _label_line_rect(label: "ClickableNoteLabel", pattern: str) -> QRect | None:
        """
        Measure the first occurrence's line in a wrapped rich-text label.

        Only the note body is searched: the number and quoted token prefix
        never carry the Current Match.

        Args:
            label: Note label.
            pattern: Search pattern.

        Returns:
            Line rectangle in the label's coordinates, or ``None``.

        """
        # Workaround: building a QTextDocument in Python here showed an
        # intermittent segfault under PySide 6.12 (root cause not identified).
        # A hidden QTextEdit's document is built in C++ and avoids it.
        measure = QTextEdit()
        document = measure.document()
        document.setDocumentMargin(0)
        document.setDefaultFont(label.font())
        document.setHtml(label.text())
        document.setTextWidth(label.contentsRect().width())
        body = QTextDocumentFragment.fromHtml(label.note.note_text_md or "")
        body_start = max(0, len(document.toPlainText()) - len(body.toPlainText()))
        hit = document.find(pattern, body_start)
        if hit.isNull():
            return None
        block = hit.block()
        # blockBoundingRect lays the block out; before that its lines are invalid.
        block_top = document.documentLayout().blockBoundingRect(block).top()
        line = block.layout().lineForTextPosition(
            hit.selectionStart() - block.position()
        )
        if not line.isValid():
            return None
        origin = label.contentsRect().topLeft()
        return QRect(
            origin.x() + int(line.x()),
            origin.y() + int(block_top + line.y()),
            int(line.width()),
            int(line.height()),
        )
