"""A text box whose height follows its wrapped text."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QSizePolicy, QTextEdit, QWidget

if TYPE_CHECKING:
    from PySide6.QtGui import QShowEvent


class AutoHeightTextEdit(QTextEdit):
    """
    A :class:`~PySide6.QtWidgets.QTextEdit` that is as tall as its text.

    The height follows the wrapped text between :attr:`MIN_LINES` and
    :attr:`MAX_LINES` lines, plus whatever the frame and the style sheet's
    padding add, and the box scrolls past the cap. It refits when the text,
    the width, the font or the style changes, so long text grows the box and
    short text shrinks it back.

    Args:
        parent: Parent widget.

    """

    #: Fewest text lines the box shows, even when empty.
    MIN_LINES: Final[int] = 2
    #: Most text lines the box grows to before it scrolls.
    MAX_LINES: Final[int] = 12

    #: Events after which the height is recomputed.
    _REFIT_EVENTS: Final[frozenset[QEvent.Type]] = frozenset(
        {
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
            QEvent.Type.PolishRequest,
            QEvent.Type.Polish,
        }
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the box and follow its document's size.

        Args:
            parent: Parent widget.

        """
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.document().documentLayout().documentSizeChanged.connect(self._fit)
        self._fit()

    def _fit(self) -> None:
        """
        Set the fixed height from the wrapped text.

        Side Effects:
            Calls ``setFixedHeight`` when the wanted height changed.
        """
        document = self.document()
        margin = document.documentMargin()
        line = QFontMetrics(document.defaultFont()).lineSpacing()
        low = self.MIN_LINES * line + 2 * margin
        high = self.MAX_LINES * line + 2 * margin
        text_height = min(max(math.ceil(document.size().height()), low), high)
        chrome = max(self.height() - self.viewport().height(), 0)
        height = math.ceil(text_height) + chrome
        if height != self.height() or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def event(self, event: QEvent) -> bool:
        """
        Refit after a font or style change.

        Args:
            event: The event.

        Returns:
            Whether the event was handled.

        """
        handled = super().event(event)
        if event.type() in self._REFIT_EVENTS:
            self._fit()
        return handled

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Refit once the box has real geometry.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        self._fit()

    def resizeEvent(self, event: object) -> None:  # noqa: N802
        """
        Refit after a resize; the width decides how the text wraps.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._fit()
