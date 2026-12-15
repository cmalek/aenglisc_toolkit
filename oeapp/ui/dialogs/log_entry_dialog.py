"""
Read-only view of one log entry (ADR 0038 D10).

The Logs window shows a multi-line ``exception`` or ``stack`` as a summary;
this dialog shows the whole text, unwrapped and scrollable.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import (
    QClipboard,
    QColor,
    QFontMetrics,
    QGuiApplication,
    QPainter,
    QPalette,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from oeapp.ui.dialogs.log_message_layout import mono_font
from oeapp.ui.dialogs.log_row_painters import LevelBadgePainter
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import set_style_property, theme

if TYPE_CHECKING:
    from oeapp.models.log_entry import LogEntry
    from oeapp.ui.theming import Palette


class _LevelBadge(ThemedWidgetMixin, QWidget):
    """
    The entry's level drawn as the Logs window's level badge.

    Args:
        entry: The log entry whose level is shown.
        parent: Parent widget.

    """

    def __init__(self, entry: LogEntry, parent: QWidget | None = None) -> None:
        """
        Size the badge to its text.

        Args:
            entry: The log entry whose level is shown.
            parent: Parent widget.

        """
        super().__init__(parent)
        #: The entry whose level is painted.
        self._entry = entry
        #: Painter shared with the table's level column.
        self._painter = LevelBadgePainter()
        probe = self._painter.badge_rect(QRect(0, 0, 0, 0), entry, 0.0)
        height = self._painter.font().pointSize() * 2 + 2 * self._painter.PAD_Y + 6
        self.setFixedSize(QSize(probe.width(), max(height, 22)))

    def paintEvent(self, event: object) -> None:  # noqa: N802, ARG002
        """
        Paint the badge centred in the widget.

        Args:
            event: The paint event (unused).

        """
        painter = QPainter(self)
        self._painter.paint(painter, self.rect(), self._entry, theme().current())
        painter.end()


class _WrapAnywhereLabel(QLabel):
    """
    A plain-text label that breaks lines anywhere, even inside one long word.

    A stock wrapping :class:`QLabel` breaks only at word boundaries, so an
    unbroken run (hex, base64) forces the label, and the scroll content
    around it, wider than the window. This label never asks for more than
    the width it is given and keeps its full text, so :meth:`text` returns
    the original. It is painted by hand and so is not mouse-selectable.

    Args:
        text: The plain text to show.
        parent: Parent widget.

    """

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        """
        Make the label ignore its text's width and wrap anywhere.

        Args:
            text: The plain text to show.
            parent: Parent widget.

        """
        super().__init__(text, parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        """
        Report that the height depends on the width.

        Returns:
            Always ``True``.

        """
        return True

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """
        Allow the label to shrink to any width.

        Returns:
            A zero-width size one line tall.

        """
        return QSize(0, QFontMetrics(self.font()).lineSpacing())

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Prefer a one-line height; the layout supplies the width.

        Returns:
            A size with a modest width and one wrapped line of height.

        """
        return QSize(200, self.heightForWidth(200))

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """
        Get the height the wrapped text needs.

        Args:
            width: The available width in pixels.

        Returns:
            The wrapped text's height, including the label margins.

        """
        margins = self.contentsMargins()
        inner = max(1, width - margins.left() - margins.right())
        height = self._layout_text(inner)
        return int(height) + margins.top() + margins.bottom()

    def paintEvent(self, event: object) -> None:  # noqa: N802, ARG002
        """
        Paint the wrapped text in the label's foreground colour.

        Args:
            event: The paint event (unused).

        """
        margins = self.contentsMargins()
        width = max(1, self.width() - margins.left() - margins.right())
        layout = QTextLayout(self._layout_source(), self.font())
        self._wrap(layout, width)
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        layout.draw(painter, QPointF(margins.left(), margins.top()))
        painter.end()

    def _layout_source(self) -> str:
        """
        Get the text with newlines as layout line separators.

        Returns:
            The text with each newline turned into a forced line break.

        """
        return self.text().replace("\r\n", "\n").replace("\n", "\u2028")

    def _layout_text(self, width: int) -> float:
        """
        Lay the text out at a width.

        Args:
            width: The wrap width in pixels.

        Returns:
            The laid-out height in pixels.

        """
        layout = QTextLayout(self._layout_source(), self.font())
        return self._wrap(layout, width)

    @staticmethod
    def _wrap(layout: QTextLayout, width: int) -> float:
        """
        Break a text layout into lines no wider than ``width``.

        Args:
            layout: The layout to fill with lines.
            width: The wrap width in pixels.

        Returns:
            The total height of the lines.

        """
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        y = 0.0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
            line.setPosition(QPointF(0.0, y))
            y += line.height()
        layout.endLayout()
        return y


class LogEntryDialog(ThemedWidgetMixin, QDialog):
    """
    Show one log entry with each multi-line detail in full.

    A header holds the level badge, timestamp, logger and event; ordinary
    fields follow as muted keys with monospace values, then one read-only,
    non-wrapping monospace view per detail, keyed by the detail's name in
    :attr:`detail_views`. Header, fields and details scroll together in one
    area so a long entry never outgrows the window; Copy and Close stay
    fixed below it. Log text is always shown as plain text. Copy puts the
    detail text on the clipboard and Close, or Escape, closes the dialog.

    Args:
        entry: The log entry to show.
        parent: Parent widget.

    Keyword Args:
        local_time: Show the timestamp in local time instead of UTC.

    """

    #: Preferred dialog width in pixels.
    DIALOG_WIDTH: Final[int] = 760
    #: Preferred dialog height in pixels.
    DIALOG_HEIGHT: Final[int] = 520
    #: Smallest size the dialog asks for (still bounded by the screen).
    MINIMUM_SIZE: Final[QSize] = QSize(420, 300)
    #: Point size of the monospace text.
    MONO_POINT_SIZE: Final[float] = 12.0
    #: Smallest height of a detail view, so it stays usable inside the scroll area.
    DETAIL_MIN_HEIGHT: Final[int] = 160

    def __init__(
        self,
        entry: LogEntry,
        parent: QWidget | None = None,
        *,
        local_time: bool = False,
    ) -> None:
        """
        Build the dialog.

        Args:
            entry: The log entry to show.
            parent: Parent widget.

        Keyword Args:
            local_time: Show the timestamp in local time instead of UTC.

        """
        super().__init__(parent)
        #: The entry shown.
        self.entry = entry
        #: Whether the timestamp is local time.
        self.local_time = local_time
        #: Read-only detail views keyed by detail name.
        self.detail_views: dict[str, QPlainTextEdit] = {}
        #: Labels whose colour follows the palette: (label, palette attribute).
        self._tinted: list[tuple[QLabel, str]] = []
        self.setObjectName("log_entry_dialog")
        self.setWindowTitle("Log entry")
        self.setMinimumSize(self.MINIMUM_SIZE)
        layout = QVBoxLayout(self)
        layout.addWidget(self._build_scroll_area(), 1)
        #: Copy the detail text to the clipboard.
        self.copy_button = QPushButton("Copy")
        #: Close the dialog.
        self.close_button = QPushButton("Close")
        layout.addLayout(self._build_footer())
        self.setGeometry(
            ScreenFit.for_widget(self).default_geometry(
                self.DIALOG_WIDTH, self.DIALOG_HEIGHT
            )
        )
        self._apply_palette(theme().current())

    def copy_text(self) -> str:
        """
        Get the text Copy puts on the clipboard.

        Returns:
            Each detail's full text joined by a blank line; the exported
            line when the entry has no details.

        """
        if not self.entry.details:
            return self.entry.export_line()
        return "\n\n".join(text for _key, text in self.entry.details)

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Recolour the labels and repaint the badge.

        Args:
            palette: The newly active palette.

        """
        self._apply_palette(palette)
        super().on_theme_changed(palette)

    def _copy(self) -> None:
        """
        Copy :meth:`copy_text` to the clipboard.

        Side Effects:
            Replaces the clipboard text.

        """
        QGuiApplication.clipboard().setText(self.copy_text(), QClipboard.Mode.Clipboard)

    def _apply_palette(self, palette: Palette) -> None:
        """
        Colour each tinted label from the palette.

        Args:
            palette: The palette to use.

        """
        for label, name in self._tinted:
            colours = label.palette()
            colours.setColor(
                QPalette.ColorRole.WindowText, QColor(getattr(palette, name))
            )
            label.setPalette(colours)

    def _tinted_label(
        self, text: str, role: str, *, mono: bool = False, selectable: bool = False
    ) -> QLabel:
        """
        Make a label coloured by a palette attribute.

        Args:
            text: The label text.
            role: Palette attribute name, such as ``"muted"``.

        Keyword Args:
            mono: Use the monospace font.
            selectable: Let the user select the text with the mouse.

        Returns:
            The label, registered for recolouring.

        """
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        if mono:
            label.setFont(mono_font(self.MONO_POINT_SIZE))
        if selectable:
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._tinted.append((label, role))
        return label

    def _build_scroll_area(self) -> QScrollArea:
        """
        Build the scrolling region holding header, fields and details.

        Returns:
            A frameless, vertically scrolling area.

        """
        content = QWidget()
        content.setObjectName("log_entry_content")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.addLayout(self._build_header())
        body.addLayout(self._build_fields())
        for key, text in self.entry.details:
            body.addWidget(self._tinted_label(key, "muted"))
            body.addWidget(self._build_view(key, text), 1)
        body.addStretch(0)
        area = QScrollArea()
        area.setObjectName("log_entry_scroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(content)
        area.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        return area

    def _build_header(self) -> QHBoxLayout:
        """
        Build the badge, timestamp, logger and event row.

        Returns:
            The header layout.

        """
        row = QHBoxLayout()
        row.addWidget(_LevelBadge(self.entry), 0, Qt.AlignmentFlag.AlignVCenter)
        stamp = self.entry.timestamp_text(self.local_time)
        row.addWidget(self._tinted_label(stamp, "text_secondary", mono=True))
        if self.entry.logger:
            row.addWidget(self._tinted_label(self.entry.logger, "muted", mono=True))
        event = self._tinted_label(self.entry.event, "text_primary", selectable=True)
        event.setObjectName("log_entry_event")
        event.setWordWrap(True)
        row.addWidget(event, 1)
        return row

    def _build_fields(self) -> QGridLayout:
        """
        Build the ordinary fields as muted keys beside monospace values.

        Returns:
            The grid of field rows.

        """
        grid = QGridLayout()
        for row, (key, value) in enumerate(self.entry.fields):
            grid.addWidget(
                self._tinted_label(key, "muted"), row, 0, Qt.AlignmentFlag.AlignTop
            )
            val = _WrapAnywhereLabel(value)
            val.setFont(mono_font(self.MONO_POINT_SIZE))
            self._tinted.append((val, "text_secondary"))
            grid.addWidget(val, row, 1)
        grid.setColumnStretch(1, 1)
        return grid

    def _build_view(self, key: str, text: str) -> QPlainTextEdit:
        """
        Build the read-only, non-wrapping view of one detail.

        Args:
            key: The detail's name.
            text: The detail's full text.

        Returns:
            The view, also stored in :attr:`detail_views`.

        """
        view = QPlainTextEdit()
        view.setObjectName(f"log_entry_detail_{key}")
        view.setReadOnly(True)
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        view.setFont(mono_font(self.MONO_POINT_SIZE))
        view.setPlainText(text)
        view.setMinimumHeight(self.DETAIL_MIN_HEIGHT)
        self.detail_views[key] = view
        return view

    def _build_footer(self) -> QHBoxLayout:
        """
        Build the Copy and Close buttons.

        Returns:
            The footer layout.

        Side Effects:
            Connects the buttons.

        """
        set_style_property(self.copy_button, "variant", "secondary")
        set_style_property(self.close_button, "variant", "primary")
        self.copy_button.clicked.connect(self._copy)
        self.close_button.clicked.connect(self.close)
        self.close_button.setDefault(True)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.copy_button)
        row.addWidget(self.close_button)
        return row
