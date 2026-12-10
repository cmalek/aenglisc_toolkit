"""The sentence card header: reference, role pill and per-state actions (ADR 0027)."""

from __future__ import annotations

import itertools
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)

from oeapp.ui.header_icons import HeaderIconTinter
from oeapp.ui.highlight_control import HighlightControl
from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from PySide6.QtGui import QShowEvent

    from oeapp.models.sentence import Sentence
    from oeapp.ui.sentence_card_menus import MarkAsMenuBuilder, MoreMenuBuilder

#: Tooltip of the Add Note button when no token range is selected.
ADD_NOTE_DISABLED_TIP = "Shift-click a token range first"
#: Tooltip of the Add Note button when a token range is selected.
ADD_NOTE_ENABLED_TIP = "Add a note to the selected words"
#: Tooltip of the Edit button (the shortcut is appended).
EDIT_TIP = "Edit Old English"


def with_shortcut(tip: str, action: SentenceAction) -> str:
    """
    Append an action's platform shortcut to a tooltip.

    Args:
        tip: Tooltip text.
        action: Action whose shortcut to show.

    Returns:
        ``"tip (⌘E)"`` on macOS, ``"tip (Ctrl+E)"`` elsewhere.

    """
    keys = SENTENCE_SHORTCUTS.get(action)
    if keys is None:
        return tip
    return (
        f"{tip} ({QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)})"
    )


def reference_text(sentence: Sentence) -> str:
    """
    Build the header reference text for a sentence.

    Args:
        sentence: The sentence to describe.

    Returns:
        ``"5 · ¶3 S5"`` for prose, ``"1 · Lines 1-5"`` (en dash) or ``"1 · Line 3"``
        for verse.

    """
    if sentence.is_verse:
        start = sentence.verse_line_start
        end = sentence.verse_line_end
        if start == end:
            return f"{sentence.display_order} · Line {start}"
        return f"{sentence.display_order} · Lines {start}\u2013{end}"
    return (
        f"{sentence.display_order} · ¶{sentence.paragraph.order} "
        f"S{sentence.sentence_number_in_paragraph}"
    )


class SentenceCardHeader(QWidget):
    """
    Dumb view for the card header row, driven by :meth:`apply`.

    Args:
        sentence: The sentence the header describes.
        mark_as: Builder that fills the "Mark as" pill menu.
        more: Builder that fills the overflow menu.

    Keyword Args:
        parent: Optional parent widget.

    """

    #: Emitted with a ``SentenceAction`` when a header button is clicked.
    action_requested = Signal(object)

    def __init__(
        self,
        sentence: Sentence,
        mark_as: MarkAsMenuBuilder,
        more: MoreMenuBuilder,
        parent: QWidget | None = None,
    ) -> None:
        """
        Initialize the header.

        Args:
            sentence: The sentence the header describes.
            mark_as: Builder that fills the "Mark as" pill menu.
            more: Builder that fills the overflow menu.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        #: Builder that fills the "Mark as" menu.
        self._mark_as = mark_as
        #: Builder that fills the overflow menu.
        self._more = more
        #: Reference text label.
        self.reference_label = QLabel(reference_text(sentence))
        #: Role pill button (opens ``mark_as_menu``).
        self.pill_button = QPushButton()
        #: Slot that hosts the card's highlight controls.
        self.highlight_slot = QWidget()
        #: Edit Old English icon button (pen).
        self.edit_oe_button = self._icon_button()
        #: Add Note icon button (note).
        self.add_note_button = self._icon_button()
        #: Save Old English edit button.
        self.save_oe_button = QPushButton("Save")
        #: Cancel Old English edit button.
        self.cancel_edit_button = QPushButton("Cancel")
        #: Overflow button (opens ``more_menu``).
        self.more_button = QPushButton("⋯")
        #: Marker shown while the token table is open.
        self.table_open_mark = QLabel("▤")
        #: The "Mark as" menu.
        self.mark_as_menu = QMenu(self)
        #: The overflow menu.
        self.more_menu = QMenu(self)
        #: Zero-margin layout of ``highlight_slot``.
        self._slot_layout: QHBoxLayout
        #: Last applied style property values, to avoid redundant repolish.
        self._applied: dict[tuple[int, str], str | None] = {}
        #: True once tab order was applied inside the card's window.
        self._tab_order_applied = False
        #: Chain last passed to ``setTabOrder`` (skips redundant reorders).
        self._tab_chain_applied: list[QWidget] = []
        self._build()
        self._reserve_height()

    def _build(self) -> None:
        """Lay out the controls and wire their signals."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._slot_layout = QHBoxLayout(self.highlight_slot)
        self._slot_layout.setContentsMargins(0, 0, 0, 0)
        self._style_controls()
        for widget in (
            self.reference_label,
            self.pill_button,
            self.table_open_mark,
            self.highlight_slot,
        ):
            layout.addWidget(widget)
        layout.addStretch(1)
        for widget in (
            self.edit_oe_button,
            self.add_note_button,
            self.save_oe_button,
            self.cancel_edit_button,
            self.more_button,
        ):
            layout.addWidget(widget)
        self.pill_button.setMenu(self.mark_as_menu)
        self.more_button.setMenu(self.more_menu)
        self.mark_as_menu.aboutToShow.connect(self._fill_mark_as)
        self._more.populate(self.more_menu)
        for button, action in (
            (self.edit_oe_button, SentenceAction.EDIT_OE),
            (self.add_note_button, SentenceAction.ADD_NOTE),
            (self.save_oe_button, SentenceAction.SAVE_OE),
            (self.cancel_edit_button, SentenceAction.CANCEL_EDIT),
        ):
            button.clicked.connect(
                lambda _checked=False, a=action: self.action_requested.emit(a)
            )

    @staticmethod
    def _icon_button() -> QToolButton:
        """
        Create an icon-only, flat header button.

        Returns:
            A tool button without text that shows no raised frame.

        """
        button = QToolButton()
        button.setAutoRaise(True)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        return button

    def _style_controls(self) -> None:
        """Set variants, roles, accessible names and tooltips."""
        self._set(self.reference_label, "role", "muted")
        self._set(self.table_open_mark, "role", "mark")
        self.table_open_mark.setToolTip("Token table is open")
        self.table_open_mark.setAccessibleName("Token table is open")
        variants = {
            self.pill_button: "pill",
            self.edit_oe_button: "icon",
            self.add_note_button: "icon",
            self.save_oe_button: "primary",
            self.cancel_edit_button: "secondary",
            self.more_button: "ghost",
        }
        for button, variant in variants.items():
            self._set(button, "variant", variant)
        self.pill_button.setFixedHeight(HighlightControl.PILL_HEIGHT)
        self.edit_oe_button.setAccessibleName("Edit Old English")
        self.edit_oe_button.setToolTip(with_shortcut(EDIT_TIP, SentenceAction.EDIT_OE))
        self.add_note_button.setAccessibleName("Add Note")
        #: Keeps the pen and note icons tinted with the palette.
        self._icon_tinter = HeaderIconTinter(
            {self.edit_oe_button: "pen", self.add_note_button: "note"}, self
        )
        self.more_button.setAccessibleName("More actions")
        self.more_button.setToolTip("More actions")
        self.add_note_button.setToolTip(ADD_NOTE_DISABLED_TIP)

    def _reserve_height(self) -> None:
        """Reserve the tallest control's height so selection never reflows."""
        tallest = max(
            w.sizeHint().height()
            for w in (
                self.pill_button,
                self.edit_oe_button,
                self.add_note_button,
                self.save_oe_button,
                self.cancel_edit_button,
                self.more_button,
            )
        )
        self.setMinimumHeight(tallest)

    def _set(self, widget: QWidget, name: str, value: str | None) -> None:
        """
        Set a style property only when its value changed.

        Args:
            widget: Widget to restyle.
            name: Dynamic property name.
            value: New value, or ``None`` to clear.

        Side Effects:
            Repolishes the widget when the value changed.

        """
        key = (id(widget), name)
        if key in self._applied and self._applied[key] == value:
            return
        self._applied[key] = value
        set_style_property(widget, name, value)

    def _fill_mark_as(self) -> None:
        """Rebuild the "Mark as" menu just before it is shown."""
        self._mark_as.populate(self.mark_as_menu)

    def apply(
        self,
        *,
        selected: bool,
        editing: bool,
        pill_label: str | None,
        add_note_enabled: bool,
        table_open: bool,
    ) -> None:
        """
        Show the controls appropriate to the card state.

        Keyword Args:
            selected: Whether the card is selected.
            editing: Whether the Old English text is being edited.
            pill_label: Role pill label, or ``None`` for no pill.
            add_note_enabled: Whether Add Note can act on a token range.
            table_open: Whether the token table is open.

        Side Effects:
            Changes visibility, enabled state, text and tooltips of controls,
            and reapplies tab order once the header has been shown.

        """
        self.pill_button.setVisible(pill_label is not None)
        if pill_label is not None:
            self.pill_button.setText(f"{pill_label} ▾")
        self.table_open_mark.setVisible(table_open)
        self.highlight_slot.setVisible(selected)
        self.more_button.setVisible(selected)
        browsing = selected and not editing
        self.edit_oe_button.setVisible(browsing)
        self.add_note_button.setVisible(browsing)
        self.save_oe_button.setVisible(selected and editing)
        self.cancel_edit_button.setVisible(selected and editing)
        self.add_note_button.setEnabled(add_note_enabled)
        self.add_note_button.setToolTip(
            with_shortcut(ADD_NOTE_ENABLED_TIP, SentenceAction.ADD_NOTE)
            if add_note_enabled
            else ADD_NOTE_DISABLED_TIP
        )
        if self._tab_order_applied:
            self._apply_tab_order()

    def mount_highlight(self, widget: QWidget) -> None:
        """
        Add a widget to the highlight slot, reapplying tab order once shown.

        Args:
            widget: Widget to mount.

        Side Effects:
            Adds ``widget`` to ``highlight_slot`` and resets tab order.

        """
        self._slot_layout.addWidget(widget)
        if self._tab_order_applied:
            self._apply_tab_order()

    def set_reference(self, text: str) -> None:
        """
        Set the reference label text.

        Args:
            text: New reference text.

        """
        self.reference_label.setText(text)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Apply tab order once the header shares a window with its controls.

        Args:
            event: The show event.

        Side Effects:
            Chains tab order on the first show.

        """
        super().showEvent(event)
        if not self._tab_order_applied:
            self._tab_order_applied = True
            self._apply_tab_order()

    def _slot_widgets(self) -> list[QWidget]:
        """
        Return the widgets mounted directly in the highlight slot.

        Returns:
            Slot widgets in layout order.

        """
        widgets = []
        for i in range(self._slot_layout.count()):
            item = self._slot_layout.itemAt(i)
            if item is not None and (w := item.widget()) is not None:
                widgets.append(w)
        return widgets

    def _all_stops(self) -> list[QWidget]:
        """
        Return every possible tab stop in walk order, visible or not.

        Returns:
            Pill, slot widgets, Edit/Add Note, Save/Cancel, overflow.

        """
        return [
            self.pill_button,
            *self._slot_widgets(),
            self.edit_oe_button,
            self.add_note_button,
            self.save_oe_button,
            self.cancel_edit_button,
            self.more_button,
        ]

    def tab_chain(self) -> list[QWidget]:
        """
        Return the header widgets Tab can reach, in walk order.

        Returns:
            Visible, enabled, tab-focusable widgets: pill, highlight slot
            contents, Edit/Add Note or Save/Cancel, then the overflow button.

        """
        return [
            w
            for w in self._all_stops()
            if w.isVisibleTo(self)
            and w.isEnabled()
            and w.focusPolicy() & Qt.FocusPolicy.TabFocus
        ]

    def _apply_tab_order(self) -> None:
        """
        Chain tab order over the reachable controls, then the hidden rest.

        Side Effects:
            Calls ``QWidget.setTabOrder`` and records the applied chain.

        """
        chain = self.tab_chain()
        if chain == self._tab_chain_applied:
            return
        self._tab_chain_applied = chain
        rest = [w for w in self._all_stops() if w not in chain]
        for first, second in itertools.pairwise([*chain, *rest]):
            QWidget.setTabOrder(first, second)
