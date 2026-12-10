"""Quiet outline around the whole sentence card while it is being edited."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFocusEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent


class CardActiveOutline(QWidget):
    """
    Transparent overlay that outlines its card while the card is being edited.

    The card counts as being worked in while its Old English editor is in edit
    mode or has the cursor (a click in the read-only text counts), or its
    Modern English box has the cursor. The outline is painted at paint
    time from ``Palette.card_active_outline`` (no style sheet, ADR 0026 D3),
    so it follows the theme. It sits under the edit-guard flash, which is
    raised above it when it plays.

    Args:
        card: The sentence card to outline; becomes the parent.
        oe_edit: The card's Old English editor; must emit ``edit_mode_changed``.
        translation_edit: The card's Modern English box.

    """

    #: Outline width in pixels.
    WIDTH: Final[int] = 2
    #: Corner radius, matching the card's stylesheet radius.
    RADIUS: Final[int] = 6
    #: Card padding as (left, top, right, bottom) in logical pixels, from the
    #: design. Every side is well over :attr:`WIDTH`, so the frame never
    #: touches the content.
    PADDING: Final[tuple[int, int, int, int]] = (20, 16, 20, 18)

    def __init__(
        self, card: QWidget, oe_edit: QWidget, translation_edit: QWidget
    ) -> None:
        """
        Build a hidden overlay and start watching both editors.

        Args:
            card: The sentence card to outline.
            oe_edit: The card's Old English editor.
            translation_edit: The card's Modern English box.

        Side Effects:
            Installs event filters on ``card``, ``oe_edit`` and
            ``translation_edit``,
            connects to the editor and theme signals, and sets the card's
            layout margins to :attr:`PADDING` (the card must already have
            its layout).

        """
        super().__init__(card)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # noqa: FBT003
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)  # noqa: FBT003
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        #: Whether the Old English editor is in edit mode.
        self._oe_editing = False
        #: Whether the Modern English box has the cursor.
        self._translation_focused = False
        #: Whether the Old English editor has the cursor (read-only clicks).
        self._oe_focused = False
        #: The Old English editor, watched for focus.
        self._oe_edit = oe_edit
        oe_edit.edit_mode_changed.connect(self._on_oe_edit_mode)  # type: ignore[attr-defined]
        theme().changed.connect(self._on_theme_changed)
        card_layout = card.layout()
        if card_layout is not None:
            card_layout.setContentsMargins(*self.PADDING)
        card.installEventFilter(self)
        translation_edit.installEventFilter(self)
        oe_edit.installEventFilter(self)
        self.hide()

    @property
    def is_active(self) -> bool:
        """
        Return whether the outline is showing.

        Returns:
            ``True`` while either editor counts as being worked in.

        """
        return self._oe_editing or self._oe_focused or self._translation_focused

    def _on_oe_edit_mode(self, editing: bool) -> None:
        """
        Track Old English edit mode.

        Args:
            editing: Whether the editor is now in edit mode.

        """
        self._oe_editing = editing
        self._sync()

    def _on_theme_changed(self, *_args: object) -> None:
        """
        Repaint in the new theme's outline color.

        Args:
            *_args: Ignored; lets the theme signal's argument through.

        """
        self.update()

    def _sync(self) -> None:
        """
        Show or hide the overlay to match :attr:`is_active`.

        Side Effects:
            Sizes the overlay to the card and shows or hides it.
        """
        parent = self.parentWidget()
        if self.is_active and parent is not None:
            self.setGeometry(parent.rect())
            self.show()
        else:
            self.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Follow the card's size and the Modern English box's focus.

        Args:
            watched: The card or the Modern English box.
            event: The event seen by the watched widget.

        Returns:
            ``False``; the watched widget still handles every event.

        """
        kind = event.type()
        if watched is self.parentWidget():
            if kind == QEvent.Type.Resize and self.isVisible():
                self.setGeometry(self.parentWidget().rect())  # type: ignore[union-attr]
        elif kind in {QEvent.Type.FocusIn, QEvent.Type.FocusOut}:
            popup = isinstance(event, QFocusEvent) and (
                event.reason() == Qt.FocusReason.PopupFocusReason
            )
            # Switching to the annotation dialog is not leaving the card.
            away = isinstance(event, QFocusEvent) and (
                event.reason() == Qt.FocusReason.ActiveWindowFocusReason
            )
            gained = kind == QEvent.Type.FocusIn
            if watched is self._oe_edit:
                if not (popup or (away and not gained)):
                    self._oe_focused = gained
                    self._sync()
            elif not popup:
                self._translation_focused = gained
                self._sync()
        return super().eventFilter(watched, event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        """
        Draw the rounded outline in the theme's card-outline color.

        Args:
            event: The paint event.

        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(theme().current().card_active_outline), self.WIDTH))
        half = self.WIDTH / 2
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(half, half, -half, -half),
            self.RADIUS,
            self.RADIUS,
        )
        painter.end()
