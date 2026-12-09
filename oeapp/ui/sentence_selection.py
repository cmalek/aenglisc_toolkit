"""Selection and pinning state for sentence cards (ADR 0027)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QFocusEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

if TYPE_CHECKING:
    from collections.abc import Callable

    from oeapp.ui.sentence_card import SentenceCard

#: Focus reasons that never select a card (popups, window activation).
_IGNORED_FOCUS_REASONS = frozenset(
    {Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason}
)


class SentenceSelection(QObject):
    """
    Track which sentence cards are selected or pinned.

    A card is selected when it is the last selected card, the current card,
    or pinned. Cards deleted on the C++ side are dropped lazily before every
    answer.

    Args:
        parent: Optional parent object.

    """

    #: Emitted when which cards count as selected, or ``current``, changes.
    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Create an empty selection.

        Args:
            parent: Optional parent object.

        """
        super().__init__(parent)
        #: The last plainly selected card.
        self._selected: SentenceCard | None = None
        #: Pinned cards, oldest first.
        self._pinned: list[SentenceCard] = []

    def _prune(self) -> None:
        """Drop cards whose C++ object has been deleted."""
        if self._selected is not None and not isValid(self._selected):
            self._selected = None
        self._pinned = [c for c in self._pinned if isValid(c)]

    def _current(self) -> SentenceCard | None:
        """
        Return the current card after pruning.

        Returns:
            The most recently pinned card, else the selected card, else None.

        """
        self._prune()
        if self._pinned:
            return self._pinned[-1]
        return self._selected

    def _snapshot(self) -> tuple[int | None, frozenset[int]]:
        """
        Capture the observable selection state.

        Returns:
            The identity of the current card and of every selected card.

        """
        current = self._current()
        ids = {id(c) for c in self._pinned}
        if self._selected is not None:
            ids.add(id(self._selected))
        return (None if current is None else id(current)), frozenset(ids)

    @property
    def current(self) -> SentenceCard | None:
        """
        Return the current card.

        Returns:
            The most recently pinned live card, else the last selected one.

        """
        return self._current()

    def is_selected(self, card: SentenceCard) -> bool:
        """
        Report whether a card counts as selected.

        Args:
            card: The card to test.

        Returns:
            True for the current, last selected, or any pinned card.

        """
        self._prune()
        return card is self._selected or any(card is c for c in self._pinned)

    def _mutate(self, apply: Callable[[], None]) -> None:
        """
        Run a mutation and emit ``changed`` if observable state moved.

        Args:
            apply: Zero-argument callable performing the mutation.

        Side Effects:
            Emits ``changed`` when the snapshot differs.

        """
        before = self._snapshot()
        apply()
        if self._snapshot() != before:
            self.changed.emit()

    def select(self, card: SentenceCard) -> None:
        """
        Make a card the plain selection.

        Args:
            card: The card to select.

        Side Effects:
            May emit ``changed``.

        """
        self._mutate(lambda: setattr(self, "_selected", card))

    def clear(self) -> None:
        """
        Drop the plain selection, keeping pins.

        Side Effects:
            May emit ``changed``.
        """
        self._mutate(lambda: setattr(self, "_selected", None))

    def pin(self, card: SentenceCard) -> None:
        """
        Pin a card and select it.

        Args:
            card: The card to pin.

        Side Effects:
            May emit ``changed``.

        """

        def apply() -> None:
            self._pinned = [c for c in self._pinned if c is not card]
            self._pinned.append(card)
            self._selected = card

        self._mutate(apply)

    def unpin(self, card: SentenceCard) -> None:
        """
        Unpin a card; an unknown card is a no-op.

        Args:
            card: The card to unpin.

        Side Effects:
            May emit ``changed``.

        """
        self._mutate(
            lambda: setattr(self, "_pinned", [c for c in self._pinned if c is not card])
        )

    def reset(self) -> None:
        """
        Drop the selection and all pins (for section reloads).

        Side Effects:
            May emit ``changed``.
        """

        def apply() -> None:
            self._selected = None
            self._pinned = []

        self._mutate(apply)


class SelectionTracker(QObject):
    """
    Select a sentence card on a left click or focus-in anywhere inside it.

    Installed as an application-wide event filter; it observes events and
    never consumes them. Widgets outside the main window (dialogs, popup
    menus) never select. Selection is never cleared from focus changes.

    Args:
        selection: The selection to update.
        main_window: The window whose cards are tracked; also the parent.

    """

    #: Emitted with the card the user just clicked or focused into.
    card_activated = Signal(object)

    def __init__(self, selection: SentenceSelection, main_window: QWidget) -> None:
        """
        Create the tracker.

        Args:
            selection: The selection to update.
            main_window: The window whose cards are tracked; also the parent.

        """
        super().__init__(main_window)
        #: The selection updated on clicks and focus-ins.
        self._selection = selection
        #: Only widgets whose window is this one can select a card.
        self._main_window = main_window

    def install(self) -> None:
        """
        Install this tracker as an application-wide event filter.

        Side Effects:
            Registers the filter on the running ``QApplication``.
        """
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def owning_card(self, widget: QWidget) -> SentenceCard | None:
        """
        Find the sentence card containing a widget.

        Args:
            widget: The widget to look up.

        Returns:
            The first ``SentenceCard`` in the parent chain, or None when there
            is none or the widget lives in another window.

        """
        from oeapp.ui.sentence_card import SentenceCard  # noqa: PLC0415

        if widget.window() is not self._main_window:
            return None
        node: QWidget | None = widget
        while node is not None:
            if isinstance(node, SentenceCard):
                return node
            node = node.parentWidget()
        return None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Select the owning card for qualifying clicks and focus-ins.

        Args:
            watched: The object receiving the event.
            event: The event.

        Returns:
            Always False so the event is never consumed.

        """
        kind = event.type()
        if not isinstance(watched, QWidget):
            return False
        if kind == QEvent.Type.MouseButtonPress:
            if (
                not isinstance(event, QMouseEvent)
                or event.button() != Qt.MouseButton.LeftButton
            ):
                return False
        elif kind == QEvent.Type.FocusIn:
            if (
                not isinstance(event, QFocusEvent)
                or event.reason() in _IGNORED_FOCUS_REASONS
            ):
                return False
        else:
            return False
        card = self.owning_card(watched)
        if card is not None:
            self._selection.select(card)
            self.card_activated.emit(card)
        return False
