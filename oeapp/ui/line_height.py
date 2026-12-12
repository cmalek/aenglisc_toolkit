"""
Undo-safe proportional line height for ``QTextEdit``.

``QPlainTextEdit`` ignores block line height, so the Edit Project dialog uses
``QTextEdit`` with rich paste off.  Re-applying a block format to every block
on each edit would break the undo stack, so the helper formats the whole
document once (with undo disabled), even when it is empty.  New blocks then
inherit the format from the block they split, so typing, pasting, undo and
redo never need a format change of their own.

Qt treats Enter on an empty block whose format is not the default as "leave
this list or quote": it resets the block format and drops the newline.  The
helper therefore inserts the paragraph break itself, keeping the format.
Blocks that still arrive without the height (``setPlainText`` clears the
document's formats) are formatted when they change.  See ADR 0035 D3.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QKeyEvent, QKeySequence, QTextBlockFormat, QTextCursor

if TYPE_CHECKING:
    from PySide6.QtWidgets import QTextEdit


class _LineHeightApplier(QObject):
    """
    Keep every block of one ``QTextEdit`` at a proportional line height.

    The applier is a child of the edit, so it lives exactly as long as it.

    Args:
        edit: The text edit whose document is formatted.
        factor: Line height as a multiple of the font height (1.5 = 150%).

    """

    def __init__(self, edit: QTextEdit, factor: float) -> None:
        """
        Store the edit and the target line height.

        Args:
            edit: The text edit whose document is formatted.
            factor: Line height as a multiple of the font height.

        """
        super().__init__(edit)
        #: The text edit whose document is formatted.
        self._edit = edit
        #: Proportional line height in percent, as Qt stores it.
        self._percent = factor * 100
        #: True while this class is editing, so its own edits are ignored.
        self._busy = False

    def _format(self) -> QTextBlockFormat:
        """
        Build the block format carrying only the proportional height.

        Returns:
            A block format to merge into blocks.

        """
        fmt = QTextBlockFormat()
        fmt.setLineHeight(
            self._percent, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        )
        return fmt

    def apply_initial(self) -> None:
        """
        Format the whole document without touching undo or modified state.

        An empty document is formatted too, so the first text typed or
        pasted into it inherits the height inside its own undo step.

        Side Effects:
            Edits block formats silently: no undo step, change signals or
            modified flag.
        """
        doc = self._edit.document()
        was_modified = doc.isModified()
        was_undo = doc.isUndoRedoEnabled()
        was_blocked = doc.blockSignals(True)  # noqa: FBT003
        doc.setUndoRedoEnabled(False)
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(self._format())
        doc.setUndoRedoEnabled(was_undo)
        doc.setModified(was_modified)
        doc.blockSignals(was_blocked)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Insert the paragraph break for Enter, keeping the block format.

        Args:
            watched: The text edit.
            event: The event.

        Side Effects:
            On Enter, inserts a block at the edit's cursor (replacing any
            selection) as one undo step.

        Returns:
            True when Enter was handled here, else False.

        """
        if (
            watched is self._edit
            and event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and event.matches(QKeySequence.StandardKey.InsertParagraphSeparator)
            and not self._edit.isReadOnly()
        ):
            cursor = self._edit.textCursor()
            cursor.insertBlock()
            self._edit.setTextCursor(cursor)
            self._edit.ensureCursorVisible()
            return True
        return super().eventFilter(watched, event)

    def on_contents_change(self, position: int, removed: int, added: int) -> None:  # noqa: ARG002
        """
        Format the blocks of a changed range that lack the line height.

        Nothing is done while Redo is available: the change is then an Undo
        or Redo, and a new format step would wipe the Redo history.

        Args:
            position: Character offset where the change began.
            removed: Number of characters removed.
            added: Number of characters added.

        Side Effects:
            Merges block formats into the edit's current undo step.

        """
        if self._busy or self._edit.document().isRedoAvailable():
            return
        doc = self._edit.document()
        block = doc.findBlock(position)
        last = doc.findBlock(position + added)
        stale = []
        while block.isValid():
            if block.blockFormat().lineHeight() != self._percent:
                stale.append(block.position())
            if block == last:
                break
            block = block.next()
        if not stale:
            return
        self._busy = True
        try:
            cursor = QTextCursor(doc)
            cursor.joinPreviousEditBlock()
            fmt = self._format()
            for pos in stale:
                cursor.setPosition(pos)
                cursor.mergeBlockFormat(fmt)
            cursor.endEditBlock()
        finally:
            self._busy = False


def apply_line_height(edit: QTextEdit, factor: float) -> None:
    """
    Give every block of ``edit`` a proportional line height, now and later.

    Args:
        edit: The text edit to format.
        factor: Line height as a multiple of the font height (1.5 = 150%).

    Side Effects:
        Formats the current document silently, connects to the document's
        ``contentsChange`` signal to format changed blocks, and installs an
        event filter on ``edit`` that handles Enter.

    """
    applier = _LineHeightApplier(edit, factor)
    applier.apply_initial()
    edit.document().contentsChange.connect(applier.on_contents_change)
    edit.installEventFilter(applier)
