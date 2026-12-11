"""The Full Translation toolbar: search, view switch and window actions."""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QResizeEvent  # noqa: TC002
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from oeapp.ui.full_translation.constants import SEARCH_DEBOUNCE_MS, TOOLBAR_HEIGHT_PX
from oeapp.ui.full_translation.view_mode import ViewMode
from oeapp.ui.header_icons import HeaderIconTinter
from oeapp.ui.search_field import SearchLineEdit
from oeapp.ui.theming import set_style_property, ui_font

#: Width of the search field in pixels (the mockup's 320 px).
SEARCH_FIELD_WIDTH_PX: Final[int] = 320

#: Narrowest the search field gets, in pixels, when the window is tight.
SEARCH_FIELD_MIN_WIDTH_PX: Final[int] = 300

#: Height of the search field in pixels (the mockup's 34 px).
SEARCH_FIELD_HEIGHT_PX: Final[int] = 34

#: Point size of the toolbar button text.
BUTTON_POINT_SIZE: Final[int] = 10

#: Gap in pixels between the badge and the Notes button's right edge.
BADGE_MARGIN_PX: Final[int] = 8


class _NotesButton(QPushButton):
    """
    The checkable Notes button with a count badge at its right end.

    Args:
        badge: The badge label, a child of this button.
        parent: Optional parent widget.

    """

    def __init__(self, badge: QLabel, parent: QWidget | None = None) -> None:
        """
        Create the button for a badge.

        Args:
            badge: The badge label to place at the right end.
            parent: Optional parent widget.

        """
        super().__init__("Notes", parent)
        #: The badge label shown at the right end.
        self._badge = badge
        badge.setParent(self)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # noqa: FBT003

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Add room for the badge to the button's natural size.

        Returns:
            The size hint including the badge's width.

        """
        base = super().sizeHint()
        if self._badge.isHidden():
            return base
        return QSize(base.width() + self._badge.sizeHint().width() + 6, base.height())

    def place_badge(self) -> None:
        """
        Put the badge at the right end, centred vertically.

        Side Effects:
            Moves and sizes the badge.

        """
        hint = self._badge.sizeHint()
        self._badge.setGeometry(
            self.width() - hint.width() - BADGE_MARGIN_PX,
            (self.height() - hint.height()) // 2,
            hint.width(),
            hint.height(),
        )

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Keep the badge at the right end.

        Args:
            event: The resize event.

        Side Effects:
            Moves the badge.

        """
        super().resizeEvent(event)
        self.place_badge()


class FullTranslationToolbar(QWidget):
    """
    The window's toolbar: search field, view-mode switch and actions.

    Left to right: the search field (query, hit counter and previous/next
    inside it), the mode switch, a spacer, Notes, Word details and Export PDF.
    Typing emits :attr:`search_changed` once after :data:`SEARCH_DEBOUNCE_MS`
    of quiet; Escape in the field clears it.

    Args:
        parent: Optional parent widget.

    """

    #: Emitted with the query text after the typing pause.
    search_changed = Signal(str)
    #: Emitted with ``1`` (next) or ``-1`` (previous).
    step_requested = Signal(int)
    #: Emitted with the view mode the user chose.
    mode_changed = Signal(object)
    #: Emitted with the Notes button's checked state when the user toggles it.
    notes_toggled = Signal(bool)
    #: Emitted with the Word details button's checked state.
    details_toggled = Signal(bool)
    #: Emitted when Export PDF is clicked.
    export_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the toolbar with Side by side selected.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("full_toolbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        self.setFixedHeight(TOOLBAR_HEIGHT_PX)
        #: Fires :attr:`search_changed` after the typing pause.
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(SEARCH_DEBOUNCE_MS)
        self._debounce.timeout.connect(self._emit_search)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(4)
        #: The rounded control holding the query, counter and chevrons.
        self.search_field = self._build_search_field()
        layout.addWidget(self.search_field, 3)
        #: The three view-mode buttons, in :class:`ViewMode` order.
        self.mode_switch_buttons = self._build_mode_switch(layout)
        layout.addStretch(1)
        #: Count badge inside the Notes button.
        self.notes_badge = QLabel("0")
        self.notes_badge.setObjectName("full_notes_badge")
        self.notes_badge.setFont(ui_font(BUTTON_POINT_SIZE - 1, bold=True))
        self.notes_badge.hide()
        #: Checkable Notes button with the count badge.
        self.notes_btn = _NotesButton(self.notes_badge)
        self.notes_btn.setObjectName("full_notes_btn")
        #: Checkable Word details button.
        self.details_btn = QPushButton("Word details")
        #: Primary Export PDF button.
        self.export_btn = QPushButton("Export PDF")
        self._build_actions(layout)

    def set_counter_text(self, text: str) -> None:
        """
        Show the hit counter.

        Args:
            text: The counter text, for example ``"2 / 7"``.

        Side Effects:
            Sets the counter label.

        """
        self.hit_counter.setText(text)

    def cancel_pending_search(self) -> None:
        """
        Drop a query still waiting out the typing pause.

        Side Effects:
            Stops the debounce timer, so ``search_changed`` does not fire.

        """
        self._debounce.stop()

    def set_mode(self, mode: ViewMode) -> None:
        """
        Check a mode's button without emitting :attr:`mode_changed`.

        Args:
            mode: The mode to show as selected.

        Side Effects:
            Checks one button with signals blocked.

        """
        for view_mode, button in zip(ViewMode, self.mode_switch_buttons, strict=True):
            button.blockSignals(True)  # noqa: FBT003
            button.setChecked(view_mode is mode)
            button.blockSignals(False)  # noqa: FBT003

    def set_note_count(self, count: int) -> None:
        """
        Show the total number of sentence notes on the Notes button.

        Args:
            count: The project's total sentence notes; the badge hides at 0.

        Side Effects:
            Sets and shows or hides the badge.

        """
        self.notes_badge.setText(str(count))
        self.notes_badge.setVisible(count > 0)
        self.notes_btn.updateGeometry()
        self.notes_btn.place_badge()

    def set_notes_checked(self, checked: bool) -> None:
        """
        Sync the Notes button with the Notes section without emitting.

        Args:
            checked: Whether the section is expanded.

        Side Effects:
            Sets the checked state with signals blocked.

        """
        self.notes_btn.blockSignals(True)  # noqa: FBT003
        self.notes_btn.setChecked(checked)
        self.notes_btn.blockSignals(False)  # noqa: FBT003

    def set_details_checked(self, checked: bool) -> None:
        """
        Sync the Word details button with the dock without emitting.

        Args:
            checked: Whether the dock is shown.

        Side Effects:
            Sets the checked state with signals blocked.

        """
        self.details_btn.blockSignals(True)  # noqa: FBT003
        self.details_btn.setChecked(checked)
        self.details_btn.blockSignals(False)  # noqa: FBT003

    def _build_search_field(self) -> QWidget:
        """
        Build the search field: icon, query, counter and chevrons.

        Returns:
            The rounded control.

        """
        field = QWidget()
        field.setObjectName("full_search_field")
        field.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        field.setFixedHeight(SEARCH_FIELD_HEIGHT_PX)
        field.setMaximumWidth(SEARCH_FIELD_WIDTH_PX)
        field.setMinimumWidth(SEARCH_FIELD_MIN_WIDTH_PX)
        row = QHBoxLayout(field)
        row.setContentsMargins(8, 2, 4, 2)
        row.setSpacing(4)
        icon = self._icon_button("search", "Search", field)
        icon.setEnabled(False)
        #: The query box.
        self.search_input = SearchLineEdit(field)
        self.search_input.setPlaceholderText("Search full translation...")
        self.search_input.setMinimumWidth(180)
        self.search_input.textChanged.connect(lambda _text: self._debounce.start())
        self.search_input.returnPressed.connect(lambda: self.step_requested.emit(1))
        self.search_input.previous_match_requested.connect(
            lambda: self.step_requested.emit(-1)
        )
        self.search_input.escape_pressed.connect(self.search_input.clear)
        self.search_input.focus_changed.connect(
            lambda focused: set_style_property(
                field, "focused", "true" if focused else None
            )
        )
        #: The ``position / results`` counter.
        self.hit_counter = QLabel("")
        self.hit_counter.setObjectName("full_hit_counter")
        self.hit_counter.setFont(ui_font(BUTTON_POINT_SIZE))
        self.hit_counter.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred
        )
        #: Previous-match button.
        self.prev_btn = self._icon_button("chevron_up", "Previous match", field)
        #: Next-match button.
        self.next_btn = self._icon_button("chevron_down", "Next match", field)
        self.prev_btn.clicked.connect(lambda: self.step_requested.emit(-1))
        self.next_btn.clicked.connect(lambda: self.step_requested.emit(1))
        for widget in (icon, self.search_input, self.hit_counter):
            row.addWidget(widget)
        row.addWidget(self.prev_btn)
        row.addWidget(self.next_btn)
        row.setStretch(1, 1)
        #: Keeps the field's icons tinted with the palette.
        self._tinter = HeaderIconTinter(
            {
                icon: "search",
                self.prev_btn: "chevron_up",
                self.next_btn: "chevron_down",
            },
            self,
        )
        return field

    @staticmethod
    def _icon_button(icon_name: str, name: str, parent: QWidget) -> QToolButton:
        """
        Create a flat icon button.

        Args:
            icon_name: Key of the icon (tinted later by the tinter).
            name: Accessible name and tooltip.
            parent: The widget that owns the button.

        Returns:
            The configured button.

        """
        button = QToolButton(parent)
        button.setProperty("variant", "icon")
        button.setProperty("icon_name", icon_name)
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _build_mode_switch(self, layout: QHBoxLayout) -> list[QPushButton]:
        """
        Build the three-way view-mode switch.

        Args:
            layout: The toolbar layout to add the buttons to.

        Returns:
            The buttons, in :class:`ViewMode` order.

        """
        group = QButtonGroup(self)
        group.setExclusive(True)
        buttons: list[QPushButton] = []
        for mode in ViewMode:
            button = QPushButton(mode.label)
            button.setCheckable(True)
            button.setProperty("variant", "segment")
            button.setFont(ui_font(BUTTON_POINT_SIZE))
            button.setChecked(mode is ViewMode.SIDE_BY_SIDE)
            button.clicked.connect(lambda _=False, m=mode: self.mode_changed.emit(m))
            group.addButton(button)
            layout.addWidget(button)
            buttons.append(button)
        #: The exclusive group of the mode buttons.
        self._mode_group = group
        return buttons

    def _build_actions(self, layout: QHBoxLayout) -> None:
        """
        Add Notes, Word details and Export PDF at the right end.

        Args:
            layout: The toolbar layout.

        """
        self.notes_btn.setCheckable(True)
        self.details_btn.setCheckable(True)
        self.notes_btn.setProperty("variant", "secondary")
        self.details_btn.setProperty("variant", "secondary")
        self.export_btn.setProperty("variant", "primary")
        for button in (self.notes_btn, self.details_btn, self.export_btn):
            button.setFont(ui_font(BUTTON_POINT_SIZE))
            layout.addWidget(button)
        self.notes_btn.toggled.connect(self.notes_toggled)
        self.details_btn.toggled.connect(self.details_toggled)
        self.export_btn.clicked.connect(self.export_requested)

    def _emit_search(self) -> None:
        """
        Emit the settled query.

        Side Effects:
            Emits :attr:`search_changed`.

        """
        self.search_changed.emit(self.search_input.text())
