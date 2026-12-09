"""A one-string text field that wraps its text over several lines (ADR 0029 D6)."""

import re
from typing import Final

from PySide6.QtCore import QEvent, QMimeData, Qt
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import QPlainTextEdit, QWidget

#: Fewest text lines the field is tall enough to show.
MIN_LINES: Final[int] = 4
#: Most text lines the field grows to before it scrolls.
MAX_LINES: Final[int] = 8

#: Runs of line breaks (CR, LF, U+2028 LINE SEPARATOR, U+2029 PARAGRAPH
#: SEPARATOR) and the whitespace around them.
_LINE_BREAKS: Final[re.Pattern[str]] = re.compile(r"\s*[\r\n\u2028\u2029]+\s*")


def collapse_line_breaks(text: str) -> str:
    """
    Replace each run of line breaks, with its surrounding whitespace, by a space.

    Args:
        text: Text that may contain CR, LF, U+2028 or U+2029 line breaks.

    Returns:
        The text as a single line.

    """
    return _LINE_BREAKS.sub(" ", text)


class WrappedLineEdit(QPlainTextEdit):
    """
    A single-string text field that wraps long text instead of scrolling sideways.

    The value never holds a line break: Return and Enter are left to the
    dialog (so its default button applies), and pasted or loaded line breaks
    collapse to single spaces.  Tab moves focus.  The field is between
    :data:`MIN_LINES` and :data:`MAX_LINES` lines tall, following the wrapped
    text, and scrolls past the cap.

    Args:
        parent: Parent widget.

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize the field.

        Args:
            parent: Parent widget.

        """
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().documentLayout().documentSizeChanged.connect(
            self._update_height
        )
        self._update_height()

    def setPlainText(self, text: str) -> None:  # noqa: N802
        """
        Replace the text, collapsing any line breaks to single spaces.

        Side Effects:
            Replaces the document text.

        Args:
            text: New text.

        """
        super().setPlainText(collapse_line_breaks(text))

    def insertFromMimeData(self, source: QMimeData) -> None:  # noqa: N802
        """
        Insert pasted or dropped text, collapsing line breaks to single spaces.

        Side Effects:
            Inserts text at the cursor.

        Args:
            source: Mime data being pasted or dropped.

        """
        if source.hasText():
            self.insertPlainText(collapse_line_breaks(source.text()))
            return
        super().insertFromMimeData(source)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Leave Return and Enter to the dialog; handle every other key normally.

        Side Effects:
            Ignores Return and Enter (any modifier) so they propagate to the
            parent and never insert a line break.

        Args:
            event: Key event.

        """
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-fit the height after a resize, since a width change re-wraps the text.

        Side Effects:
            May change the fixed height of the field.

        Args:
            event: Resize event.

        """
        super().resizeEvent(event)
        self._update_height()

    def event(self, event: QEvent) -> bool:
        """
        Re-fit the height once a style sheet or font has been applied.

        Side Effects:
            May change the fixed height of the field after polish, font or
            style changes, which alter the line spacing and frame width.

        Args:
            event: Any event delivered to the field.

        Returns:
            Whether the event was handled.

        """
        handled = super().event(event)
        if event.type() in (
            QEvent.Type.Polish,
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
        ):
            self._update_height()
        return handled

    def _update_height(self) -> None:
        """
        Fit the height to the wrapped line count, clamped to the line bounds.

        Side Effects:
            Sets the fixed height of the field when it changes.

        """
        lines = int(self.document().size().height())
        shown = max(MIN_LINES, min(lines, MAX_LINES))
        margin = int(self.document().documentMargin())
        height = (
            shown * self.fontMetrics().lineSpacing()
            + 2 * self.frameWidth()
            + 2 * margin
        )
        if height != self.height() or self.minimumHeight() != height:
            self.setFixedHeight(height)
