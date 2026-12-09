"""The main window's search field: scope chip, query box, counter and clear."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QToolButton,
    QWidget,
)

from oeapp.ui.search_scope import SearchScope
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from PySide6.QtGui import QFocusEvent

#: Suffix marking the scope chip as a drop-down.
_ARROW = " ▾"

#: Keys that run or step through a search.
_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class SearchLineEdit(QLineEdit):
    """
    Query box that adds Shift+Enter and owns Escape while it has focus.

    Plain Return or Enter emits ``returnPressed`` as usual. Shift+Return and
    Shift+keypad Enter emit :attr:`previous_match_requested` instead. Escape
    emits :attr:`escape_pressed`; the box claims Escape before window
    shortcuts see it, so a single Escape gives a single clear.

    Args:
        parent: Optional parent widget.

    """

    #: Emitted for Shift+Return or Shift+keypad Enter.
    previous_match_requested = Signal()
    #: Emitted when Escape is pressed in the box.
    escape_pressed = Signal()
    #: Emitted with ``True`` on focus in and ``False`` on focus out.
    focus_changed = Signal(bool)

    def event(self, event: QEvent) -> bool:
        """
        Claim Escape so the window's Escape shortcut does not also fire.

        Args:
            event: The event to handle.

        Returns:
            Whether the event was handled.

        """
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Route Shift+Enter and Escape to signals; leave other keys to Qt.

        Args:
            event: The key event.

        Side Effects:
            Emits :attr:`previous_match_requested` or :attr:`escape_pressed`
            and accepts the event for those keys.

        """
        shifted = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if event.key() in _ENTER_KEYS and shifted:
            event.accept()
            self.previous_match_requested.emit()
            return
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.escape_pressed.emit()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        """
        Report focus in.

        Args:
            event: The focus event.

        Side Effects:
            Emits :attr:`focus_changed` with ``True``.

        """
        super().focusInEvent(event)
        self.focus_changed.emit(True)  # noqa: FBT003

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        """
        Report focus out.

        Args:
            event: The focus event.

        Side Effects:
            Emits :attr:`focus_changed` with ``False``.

        """
        super().focusOutEvent(event)
        self.focus_changed.emit(False)  # noqa: FBT003


class SearchField(QWidget):
    """
    One rounded search control: scope chip, query box, counter and clear.

    The chip's menu lists every :class:`SearchScope` with the current one
    checked. The widget carries a ``focused`` dynamic property, ``"true"``
    while the query box has focus, so the stylesheet can draw a focus ring
    around the whole control.

    Args:
        parent: Optional parent widget.

    """

    #: Width of the control, in pixels. It is fixed (minimum equals maximum) so
    #: that only the breadcrumb gives way when the window is narrow.
    MAX_WIDTH = 430
    #: Narrowest the control gets, in pixels; equal to :attr:`MAX_WIDTH`.
    MIN_WIDTH = MAX_WIDTH
    #: Height of the control, in pixels; the toolbar centres it.
    HEIGHT = 34

    #: Emitted with the new :class:`SearchScope` when the scope changes.
    scope_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the control with the Old English text scope selected.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("search_field")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        self.setMinimumWidth(self.MIN_WIDTH)
        self.setMaximumWidth(self.MAX_WIDTH)
        self.setFixedHeight(self.HEIGHT)
        #: The selected scope.
        self._scope = SearchScope.OE_TEXT
        #: Drop-down chip choosing the scope.
        self.scope_button = self._build_scope_button()
        #: Query box.
        self.line_edit = SearchLineEdit(self)
        self.line_edit.setPlaceholderText("Enter tokens or phrases...")
        self.line_edit.focus_changed.connect(self._on_focus_changed)
        #: ``position / results`` counter.
        self.counter_label = QLabel("0 / 0", self)
        self.counter_label.setObjectName("search_counter")
        counter_font = self.counter_label.font()
        counter_font.setBold(True)
        self.counter_label.setFont(counter_font)
        #: Button that clears the search.
        self.clear_button = QToolButton(self)
        self.clear_button.setObjectName("search_clear")
        self.clear_button.setText("Clear")
        self.clear_button.setToolTip("Clear search (Esc)")
        self._build_layout()
        self._show_scope()

    @property
    def scope(self) -> SearchScope:
        """
        Return the selected scope.

        Returns:
            The scope searches cover.

        """
        return self._scope

    def set_scope(self, scope: SearchScope) -> None:
        """
        Select a scope.

        Args:
            scope: The scope to select.

        Side Effects:
            Updates the chip text and checked menu entry, and emits
            :attr:`scope_changed` when the scope differs from the current one.

        """
        if scope is self._scope:
            return
        self._scope = scope
        self._show_scope()
        self.scope_changed.emit(scope)

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Prefer the widest width; the layout shrinks it down to the minimum.

        Returns:
            ``MAX_WIDTH`` by ``HEIGHT``.

        """
        return QSize(self.MAX_WIDTH, self.HEIGHT)

    def _build_scope_button(self) -> QToolButton:
        """
        Create the scope chip and its menu of scopes.

        Returns:
            The configured chip.

        """
        button = QToolButton(self)
        button.setObjectName("scope_chip")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setToolTip("Choose what to search")
        menu = QMenu(button)
        group = QActionGroup(menu)
        group.setExclusive(True)
        for scope in SearchScope:
            action = QAction(scope.label, menu)
            action.setCheckable(True)
            action.triggered.connect(lambda _=False, s=scope: self.set_scope(s))
            group.addAction(action)
            menu.addAction(action)
        button.setMenu(menu)
        return button

    def _build_layout(self) -> None:
        """Lay the chip, query box, counter and clear button out in a row."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)
        layout.addWidget(self.scope_button)
        layout.addWidget(self.line_edit, stretch=1)
        layout.addWidget(self.counter_label)
        layout.addWidget(self.clear_button)

    def _show_scope(self) -> None:
        """
        Show the selected scope on the chip and in its menu.

        Side Effects:
            Sets the chip text and checks the matching menu entry.

        """
        self.scope_button.setText(self._scope.label + _ARROW)
        menu = self.scope_button.menu()
        for action in menu.actions():
            action.setChecked(action.text() == self._scope.label)

    def _on_focus_changed(self, focused: bool) -> None:
        """
        Toggle the focus ring.

        Args:
            focused: Whether the query box now has focus.

        Side Effects:
            Sets or clears the ``focused`` property and re-polishes.

        """
        set_style_property(self, "focused", "true" if focused else None)
