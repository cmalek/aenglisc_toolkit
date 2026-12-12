"""Search field and part-of-speech menu of the Remembered Annotations dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QToolButton,
    QWidget,
)

from oeapp.ui.header_icons import tinted_icon
from oeapp.ui.highlight_categories import POS_CATEGORIES
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import Palette, set_style_property, theme

if TYPE_CHECKING:
    from PySide6.QtGui import QPalette

#: Menu text of the entry that shows every part of speech.
ALL_TEXT: Final[str] = "All"
#: Edge length of a POS swatch icon in pixels.
SWATCH_SIZE: Final[int] = 12


def pos_swatch(color: QColor, ratio: float = 1.0) -> QIcon:
    """
    Draw a rounded colour square for a POS menu entry.

    Args:
        color: Solid swatch colour.
        ratio: Device pixel ratio of the screen.

    Returns:
        An icon holding the swatch.

    """
    pixels = round(SWATCH_SIZE * ratio)
    pixmap = QPixmap(pixels, pixels)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(QRectF(0, 0, SWATCH_SIZE, SWATCH_SIZE), 3.0, 3.0)
    painter.end()
    return QIcon(pixmap)


class RememberedFilterBar(ThemedWidgetMixin, QWidget):
    """
    Filter row: a search field and a "Part of speech:" menu button.

    The search field emits :attr:`text_changed` as the user types. The menu
    holds "All" and the ten parts of speech (full names, colour swatches);
    choosing one emits :attr:`pos_changed` with the stored POS letter, or
    ``None`` for "All". The swatches and the search icon follow the theme.

    Args:
        parent: Optional parent widget.

    """

    #: Emitted with the raw search text whenever it changes.
    text_changed = Signal(str)
    #: Emitted with the chosen POS letter, or ``None`` for every POS.
    pos_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the search field and the POS control.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_search(), 1)
        row.addSpacing(18)
        row.addWidget(self._build_pos_label())
        row.addSpacing(6)
        row.addWidget(self._build_pos_button())
        self._set_pos_value(ALL_TEXT)
        self.on_theme_changed(theme().current())

    def _build_search(self) -> QLineEdit:
        """
        Build the search field.

        Returns:
            The 36 px line edit with a leading search icon.

        """
        #: Search field; typing filters the table live.
        self.search = QLineEdit(self)
        self.search.setObjectName("remembered_search")
        self.search.setPlaceholderText("Filter by token, root or meaning…")
        self.search.setAccessibleName("Filter remembered annotations")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(36)
        font = QFont()
        font.setPointSizeF(13.5)
        self.search.setFont(font)
        #: Leading magnifier icon inside the search field.
        self.search_icon_action = self.search.addAction(
            QIcon(), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.textChanged.connect(self.text_changed)
        return self.search

    def _build_pos_label(self) -> QLabel:
        """
        Build the muted "Part of speech:" label.

        Returns:
            The label (its buddy is set once the button exists).

        """
        #: Muted caption in front of the POS button.
        self.pos_label = QLabel("Part of speech:", self)
        self.pos_label.setObjectName("remembered_pos_label")
        self.pos_label.setFont(self._control_font())
        return self.pos_label

    def _build_pos_button(self) -> QToolButton:
        """
        Build the POS menu button and its menu.

        Returns:
            The flat button showing "<value> ▾".

        """
        #: Flat button opening the POS menu.
        self.pos_button = QToolButton(self)
        self.pos_button.setObjectName("remembered_pos_button")
        self.pos_button.setAccessibleName("Filter by part of speech")
        self.pos_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.pos_button.setCursor(Qt.CursorShape.PointingHandCursor)
        # Font first: a later polish by the stylesheet restores the old font.
        self.pos_button.setFont(self._control_font())
        set_style_property(self.pos_button, "variant", "sort")
        self.pos_button.setMenu(self._build_pos_menu())
        self.pos_label.setBuddy(self.pos_button)
        return self.pos_button

    def _build_pos_menu(self) -> QMenu:
        """
        Build the exclusive menu: "All", then the ten parts of speech.

        Returns:
            The menu; "All" is checked.

        """
        #: The part-of-speech menu.
        self.pos_menu = QMenu(self)
        group = QActionGroup(self.pos_menu)
        group.setExclusive(True)
        #: Menu actions keyed by POS letter (``None`` for "All").
        self.pos_actions: dict[str | None, QAction] = {}
        entries: list[tuple[str | None, str]] = [(None, ALL_TEXT)]
        entries += [(cat.color_code, cat.name) for cat in POS_CATEGORIES]
        for code, name in entries:
            action = self.pos_menu.addAction(name)
            action.setCheckable(True)
            action.setActionGroup(group)
            action.triggered.connect(
                lambda _checked=False, c=code, n=name: self._choose(c, n)
            )
            self.pos_actions[code] = action
        self.pos_actions[None].setChecked(True)
        return self.pos_menu

    @staticmethod
    def _control_font() -> QFont:
        """
        Return the font of the POS label and button.

        Returns:
            Inter 13 pt.

        """
        font = QFont()
        font.setPointSizeF(13)
        return font

    def _choose(self, code: str | None, name: str) -> None:
        """
        Show the chosen POS on the button and announce it.

        Args:
            code: Stored POS letter, or ``None`` for every POS.
            name: Menu text of the choice.

        Side Effects:
            Changes the button text and emits :attr:`pos_changed`.

        """
        self._set_pos_value(name)
        self.pos_changed.emit(code)

    def _set_pos_value(self, name: str) -> None:
        """
        Write "<name> ▾" on the POS button.

        Args:
            name: Text of the current choice.

        """
        self.pos_button.setText(f"{name} ▾")

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Redraw the search icon and the POS swatches for the new palette.

        Args:
            palette: The newly active palette; a ``QPalette`` means "read the
                theme".

        Side Effects:
            Replaces the icons of the search action and the POS actions.

        """
        current = palette if isinstance(palette, Palette) else theme().current()
        ratio = self.devicePixelRatioF()
        self.search_icon_action.setIcon(
            tinted_icon(
                "search", normal=current.muted, disabled=current.faint, ratio=ratio
            )
        )
        for code, action in self.pos_actions.items():
            if code is not None:
                action.setIcon(pos_swatch(current.category_color("pos", code), ratio))
        self.update()
