"""
Undo-safe proportional line height for ``QTextEdit``.

``QPlainTextEdit`` ignores block line height, so the Edit Project dialog uses
``QTextEdit`` with rich paste off.  Re-applying a block format to every block
on each edit would break the undo stack, so the helper formats the whole
document once (with undo disabled) and afterwards only the blocks touched by
each change, merged into the edit's own undo step.  See ADR 0035 D3.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QTextBlockFormat, QTextCursor

if TYPE_CHECKING:
    from PySide6.QtWidgets import QTextEdit


class _LineHeightApplier:
    """
    Keep every block of one ``QTextEdit`` at a proportional line height.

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

        An empty document is left alone: Qt drops the first Enter typed into
        an empty document whose only block carries a block format.
        ``on_contents_change`` formats the blocks once text arrives.

        Side Effects:
            Edits block formats silently: no undo step, change signals or
            modified flag.
        """
        doc = self._edit.document()
        if doc.isEmpty():
            return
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

    def on_contents_change(self, position: int, removed: int, added: int) -> None:  # noqa: ARG002
        """
        Format the blocks of a changed range that lack the line height.

        Args:
            position: Character offset where the change began.
            removed: Number of characters removed.
            added: Number of characters added.

        Side Effects:
            Merges block formats into the edit's current undo step.

        """
        if self._busy:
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
        Formats the current document silently, then connects to the
        document's ``contentsChange`` signal to format changed blocks.

    """
    applier = _LineHeightApplier(edit, factor)
    applier.apply_initial()
    edit.document().contentsChange.connect(applier.on_contents_change)
    # Keep the applier alive as long as the edit.
    edit._line_height_applier = applier  # type: ignore[attr-defined]
