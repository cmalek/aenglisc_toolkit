"""Toolbar and status bar of the Logs window (ADR 0038 D8)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QIcon,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)

from oeapp.ui.header_icons import tinted_icon
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import Palette, set_style_property, theme, ui_font
from oeapp.ui.toggle_switch import ToggleSwitch

if TYPE_CHECKING:
    from PySide6.QtGui import QPalette

#: Height of the level button and the search field in pixels.
CONTROL_HEIGHT: Final[int] = 36
#: Height of the status bar in pixels.
STATUS_HEIGHT: Final[int] = 30
#: Diameter of the live dot in pixels.
DOT_SIZE: Final[int] = 6
#: Horizontal padding inside the level button in pixels.
BUTTON_PAD: Final[int] = 12
#: Width of the chevron in the level button in pixels.
CHEVRON_WIDTH: Final[int] = 10


class LevelMenuButton(ThemedWidgetMixin, QToolButton):
    """
    Menu button choosing the minimum level shown.

    It paints a muted ``Level:`` caption, the current level name in the
    primary text colour and a chevron. The menu holds four exclusive entries
    ("Debug and above" ... "Error and above").

    Args:
        parent: Optional parent widget.

    """

    #: Level names, lowest first.
    LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR")

    #: Emitted with the upper-case level name when the choice changes.
    level_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the button with its menu; the level starts at ``INFO``.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("log_level_button")
        self.setAccessibleName("Minimum log level")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(ui_font(13))
        self.setFixedHeight(CONTROL_HEIGHT)
        #: Currently chosen level name.
        self._level: str = "INFO"
        #: Menu actions keyed by level name.
        self._actions: dict[str, QAction] = {}
        self.setMenu(self._build_menu())

    def _build_menu(self) -> QMenu:
        """
        Build the exclusive menu of the four levels.

        Returns:
            The menu with ``INFO`` checked.

        """
        menu = QMenu(self)
        group = QActionGroup(menu)
        group.setExclusive(True)
        for name in self.LEVELS:
            action = menu.addAction(self._option_text(name))
            action.setCheckable(True)
            action.setActionGroup(group)
            action.triggered.connect(lambda _c=False, n=name: self.set_level(n))
            self._actions[name] = action
        self._actions[self._level].setChecked(True)
        return menu

    @staticmethod
    def _option_text(name: str) -> str:
        """
        Return the visible text of a level.

        Args:
            name: Upper-case level name.

        Returns:
            For example "Info and above".

        """
        return f"{name.capitalize()} and above"

    def label_text(self) -> str:
        """
        Return the value text painted after "Level:".

        Returns:
            For example "Info and above".

        """
        return self._option_text(self._level)

    def level(self) -> str:
        """
        Return the chosen level.

        Returns:
            Upper-case level name.

        """
        return self._level

    def set_level(self, name: str) -> None:
        """
        Choose a level; unknown names are ignored.

        Args:
            name: Level name, any case.

        Side Effects:
            Checks the menu entry, repaints and emits :attr:`level_changed`
            when the level changes.

        """
        upper = name.upper()
        if upper not in self._actions:
            return
        self._actions[upper].setChecked(True)
        if upper == self._level:
            return
        self._level = upper
        self.updateGeometry()
        self.update()
        self.level_changed.emit(upper)

    def _caption_width(self) -> int:
        """
        Measure the ``Level:`` caption plus the gap after it.

        Returns:
            Width in pixels.

        """
        return self.fontMetrics().horizontalAdvance("Level:") + 6

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size for caption, value and chevron.

        Returns:
            The size hint at the control height.

        """
        value = max(
            self.fontMetrics().horizontalAdvance(self._option_text(n))
            for n in self.LEVELS
        )
        width = 2 * BUTTON_PAD + self._caption_width() + value + 8 + CHEVRON_WIDTH
        return QSize(width, CONTROL_HEIGHT)

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Repaint with the new palette.

        Args:
            palette: Ignored; colours are read at paint time.

        """
        del palette
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Paint the frame, the caption, the value and the chevron.

        Args:
            event: Paint event (unused).

        """
        del event
        palette = theme().current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        border = palette.hover_border if self.underMouse() else palette.input_border
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(palette.button))
        painter.drawRoundedRect(frame, 8, 8)
        align = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        x = BUTTON_PAD
        caption = QRectF(x, 0, self._caption_width(), self.height())
        painter.setPen(QColor(palette.muted))
        painter.drawText(caption, align, "Level:")
        value = QRectF(x + self._caption_width(), 0, self.width(), self.height())
        painter.setPen(QColor(palette.text_primary))
        painter.drawText(value, align, self.label_text())
        self._paint_chevron(painter, QColor(palette.muted))
        painter.end()

    def _paint_chevron(self, painter: QPainter, color: QColor) -> None:
        """
        Draw the downward chevron at the right edge.

        Args:
            painter: Active painter.
            color: Stroke colour.

        """
        cx = self.width() - BUTTON_PAD - CHEVRON_WIDTH / 2
        cy = self.height() / 2
        painter.setPen(QPen(color, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPolyline(
            [
                QPointF(cx - 3.5, cy - 1.5),
                QPointF(cx, cy + 2),
                QPointF(cx + 3.5, cy - 1.5),
            ]
        )


class _VerticalDivider(ThemedWidgetMixin, QWidget):
    """
    Thin vertical rule painted in the divider colour.

    Args:
        parent: Optional parent widget.

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Create a 1 by 20 px rule.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setFixedSize(1, 20)

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Repaint with the new palette.

        Args:
            palette: Ignored; colours are read at paint time.

        """
        del palette
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Fill the rule.

        Args:
            event: Paint event (unused).

        """
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme().current().divider))
        painter.end()


class LogToolbar(ThemedWidgetMixin, QFrame):
    """
    Filter row of the Logs window.

    Holds the search field, the level menu, a divider, the Live and Local time
    switches and a right-aligned Export button. Colours are painted from the
    theme (no stylesheet).

    Args:
        parent: Optional parent widget.

    """

    #: Emitted with the search text and the level name on either change.
    filter_changed = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the toolbar.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("log_toolbar")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(10)
        #: Message filter field with a leading search icon.
        self.search_input = self._build_search()
        #: Minimum-level menu button.
        self.level_button = LevelMenuButton(self)
        #: Switch following new entries.
        self.live_btn = ToggleSwitch("Live", self)
        self.live_btn.setChecked(True)
        #: Switch showing local instead of UTC time.
        self.local_time_btn = ToggleSwitch("Local time", self)
        #: Export button.
        self.export_btn = QPushButton("Export…", self)
        # Not a dialog default: Return in the filter field must not export.
        self.export_btn.setAutoDefault(False)
        set_style_property(self.export_btn, "variant", "secondary")
        row.addWidget(self.search_input, 1)
        row.addWidget(self.level_button)
        row.addWidget(_VerticalDivider(self))
        row.addWidget(self.live_btn)
        row.addWidget(self.local_time_btn)
        row.addStretch(1)
        row.addWidget(self.export_btn)
        self.search_input.textChanged.connect(self._emit_filter)
        self.level_button.level_changed.connect(self._emit_filter)
        self.on_theme_changed(theme().current())

    def _build_search(self) -> QLineEdit:
        """
        Build the search field.

        Returns:
            The 36 px field, at most 360 px wide.

        """
        field = QLineEdit(self)
        field.setObjectName("log_search")
        field.setPlaceholderText("Filter messages…")
        field.setAccessibleName("Filter log messages")
        field.setClearButtonEnabled(True)
        field.setFixedHeight(CONTROL_HEIGHT)
        field.setMaximumWidth(360)
        field.setFont(ui_font(13))
        #: Leading magnifier icon inside the field.
        self.search_icon_action = field.addAction(
            QIcon(), QLineEdit.ActionPosition.LeadingPosition
        )
        return field

    def _emit_filter(self, *_args: object) -> None:
        """
        Announce the current text and level.

        Args:
            *_args: Ignored signal arguments.

        Side Effects:
            Emits :attr:`filter_changed`.

        """
        self.filter_changed.emit(self.search_input.text(), self.level_button.level())

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Retint the search icon and repaint.

        Args:
            palette: The newly active palette; a ``QPalette`` means "read the
                theme".

        Side Effects:
            Replaces the icon of the search action.

        """
        current = palette if isinstance(palette, Palette) else theme().current()
        self.search_icon_action.setIcon(
            tinted_icon(
                "search",
                normal=current.muted,
                disabled=current.faint,
                ratio=self.devicePixelRatioF(),
            )
        )
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Paint the toolbar background and its 1 px bottom divider.

        Args:
            event: Paint event (unused).

        """
        del event
        palette = theme().current()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(palette.toolbar))
        painter.fillRect(
            QRectF(0, self.height() - 1, self.width(), 1), QColor(palette.divider)
        )
        painter.end()


class LogStatusBar(ThemedWidgetMixin, QFrame):
    """
    One-line status strip under the table.

    Args:
        parent: Optional parent widget.

    """

    #: Text shown while live.
    LIVE_TEXT: Final = "Live — new entries appear at the top"
    #: Text shown while paused.
    PAUSED_TEXT: Final = "Paused"

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the bar in its live state.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("log_status_bar")
        self.setFixedHeight(STATUS_HEIGHT)
        self.setFont(ui_font(12))
        #: Whether the dot and live text are shown.
        self._live: bool = True

    def text(self) -> str:
        """
        Return the shown text.

        Returns:
            The live or the paused text.

        """
        return self.LIVE_TEXT if self._live else self.PAUSED_TEXT

    def set_live(self, live: bool) -> None:
        """
        Switch between the live and the paused display.

        Args:
            live: ``True`` for the dot and live text, ``False`` for "Paused".

        Side Effects:
            Repaints the bar.

        """
        self._live = live
        self.update()

    def on_theme_changed(self, palette: QPalette | Palette) -> None:
        """
        Repaint with the new palette.

        Args:
            palette: Ignored; colours are read at paint time.

        """
        del palette
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Paint the background, the top divider, the dot and the text.

        Args:
            event: Paint event (unused).

        """
        del event
        palette = theme().current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(palette.toolbar))
        painter.fillRect(QRectF(0, 0, self.width(), 1), QColor(palette.divider))
        x = 16.0
        if self._live:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette.positive))
            top = (self.height() - DOT_SIZE) / 2
            painter.drawEllipse(QRectF(x, top, DOT_SIZE, DOT_SIZE))
            x += DOT_SIZE + 8
        painter.setPen(QColor(palette.muted))
        painter.drawText(
            QRectF(x, 0, self.width() - x, self.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self.text(),
        )
        painter.end()
