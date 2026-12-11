"""The pinned document header of the Full Translation window (ADR 0030 D5)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPalette
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from oeapp.models.full_translation_rows import RowKind
from oeapp.ui.full_translation.constants import COLUMN_GAP_PX, GUTTER_WIDTH_PX
from oeapp.ui.full_translation.view_mode import Column, ViewMode
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from collections.abc import Iterable

    from PySide6.QtGui import QResizeEvent

    from oeapp.ui.theming import Palette

#: Inset of the table inside a chapter (QTextDocument's default margin).
TABLE_INSET_PX: Final[int] = 4
#: Title size in pixels.
TITLE_FONT_PX: Final[int] = 20
#: Meta line size in pixels.
META_FONT_PX: Final[int] = 13
#: Column strip label size in pixels.
STRIP_FONT_PX: Final[int] = 11
#: Column strip label letter spacing: .08em of the label size, in pixels.
STRIP_SPACING_PX: Final[float] = 0.88
#: Height of the column strip in pixels.
STRIP_HEIGHT_PX: Final[int] = 24
#: Horizontal padding of the title row in pixels.
HEADER_PADDING_PX: Final[int] = 24


class ColumnStrip(ThemedWidgetMixin, QWidget):
    """
    The column header strip under the title: a gutter label and one label per
    content column, placed over the table's columns.

    Args:
        parent: Optional parent widget.

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the three labels.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setFixedHeight(STRIP_HEIGHT_PX)
        #: The gutter, Old English and Modern English labels, in that order.
        self.labels: tuple[QLabel, QLabel, QLabel] = (
            QLabel("¶", self),
            QLabel(ViewMode.OLD_ENGLISH.label, self),
            QLabel(ViewMode.MODERN_ENGLISH.label, self),
        )
        font = QFont()
        font.setPixelSize(STRIP_FONT_PX)
        font.setWeight(QFont.Weight.DemiBold)
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, STRIP_SPACING_PX)
        for label in self.labels:
            label.setFont(font)
        #: The content columns currently shown.
        self._columns: tuple[Column, ...] = ViewMode.SIDE_BY_SIDE.columns
        #: Pixels kept free at the left edge (an editor's style padding).
        self._left_inset = 0
        #: Pixels kept free at the right edge (a scrollbar, style padding).
        self._right_inset = 0
        self.on_theme_changed(theme().current())
        self._place()

    def set_columns(self, columns: tuple[Column, ...], gutter: str) -> None:
        """
        Show the labels for the given columns.

        Args:
            columns: The content columns to label.
            gutter: The gutter label text.

        Side Effects:
            Changes label text and visibility, and repositions the labels.

        """
        self._columns = columns
        self.labels[0].setText(gutter)
        self._place()

    def set_insets(self, left: int, right: int) -> None:
        """
        Keep the edges free, so the labels sit over a table that starts and
        ends inside them.

        Args:
            left: Pixels at the left edge the table does not use.
            right: Pixels at the right edge the table does not use.

        Side Effects:
            Repositions the labels.

        """
        if (left, right) != (self._left_inset, self._right_inset):
            self._left_inset, self._right_inset = left, right
            self._place()

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Colour the labels with the muted role.

        Args:
            palette: The new palette.

        Side Effects:
            Updates the labels' palettes.

        """
        for label in self.labels:
            colours = label.palette()
            colours.setColor(QPalette.ColorRole.WindowText, QColor(palette.muted))
            label.setPalette(colours)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Reposition the labels over the table columns.

        Args:
            event: The resize event.

        Side Effects:
            Moves the labels.

        """
        super().resizeEvent(event)
        self._place()

    def _place(self) -> None:
        """
        Put each label over its table column, from the table's constants.

        Side Effects:
            Moves, resizes and shows or hides the labels.

        """
        gutter, old, modern = self.labels
        height = self.height()
        start = self._left_inset + TABLE_INSET_PX
        gutter.setGeometry(start, 0, GUTTER_WIDTH_PX, height)
        gutter.show()
        content = (
            self.width() - self._left_inset - self._right_inset - 2 * TABLE_INSET_PX
        )
        share = (content - GUTTER_WIDTH_PX) / max(len(self._columns), 1)
        for label, column in (
            (old, Column.OLD_ENGLISH),
            (modern, Column.MODERN_ENGLISH),
        ):
            if column not in self._columns:
                label.hide()
                continue
            index = self._columns.index(column)
            left = start + GUTTER_WIDTH_PX + index * share
            # Side by side, the table pads the Modern English cell's left by
            # half the column gap (ColumnStyles.cell), so its text starts there.
            padded = (
                column is Column.MODERN_ENGLISH and Column.OLD_ENGLISH in self._columns
            )
            pad = COLUMN_GAP_PX / 2 if padded else 0
            label.setGeometry(round(left + pad), 0, max(round(share - pad), 1), height)
            label.show()


class DocumentHeader(ThemedWidgetMixin, QWidget):
    """
    The header above the chapter stack: title, source line, Project info
    button and column strip. It is not scrollable, so it stays pinned.

    Args:
        title: The project title.
        source: The project source, or ``None``.
        translator: The project translator, or ``None``.
        parent: Optional parent widget.

    """

    #: Emitted when the Project info button is clicked.
    info_requested = Signal()

    def __init__(
        self,
        title: str,
        source: str | None,
        translator: str | None,
        parent: QWidget | None = None,
    ) -> None:
        """
        Build the header.

        Args:
            title: The project title.
            source: The project source, or ``None``.
            translator: The project translator, or ``None``.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("full_header")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        #: The untruncated project title.
        self._full_title = title
        #: The project title.
        self.title_label = QLabel(title)
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        title_font = QFont()
        title_font.setPixelSize(TITLE_FONT_PX)
        title_font.setWeight(QFont.Weight.DemiBold)
        self.title_label.setFont(title_font)
        #: The source and translator line.
        self.meta_label = QLabel()
        meta_font = QFont()
        meta_font.setPixelSize(META_FONT_PX)
        self.meta_label.setFont(meta_font)
        self.meta_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        #: Opens the read-only project info dialog.
        self.info_btn = QPushButton("Project info")
        self.info_btn.setProperty("variant", "secondary")
        self.info_btn.setAccessibleName("Project info")
        self.info_btn.clicked.connect(self.info_requested)
        #: The column header strip.
        self.column_strip = ColumnStrip()
        #: The current view mode.
        self._mode: ViewMode = ViewMode.SIDE_BY_SIDE
        #: The current gutter label.
        self._gutter_text: str = "¶"
        self.column_strip.set_columns(self._mode.columns, self._gutter_text)
        #: The untruncated meta line.
        self._full_meta = self._meta_text(source, translator)
        self._build_layout()
        self.setToolTip(self._full_meta)
        self.meta_label.setVisible(bool(self._full_meta))
        self._elide()
        self.on_theme_changed(theme().current())

    @staticmethod
    def _meta_text(source: str | None, translator: str | None) -> str:
        """
        Join the non-blank source and translator halves.

        Args:
            source: The project source, or ``None``.
            translator: The project translator, or ``None``.

        Returns:
            The meta line, or an empty string when both halves are blank.

        """
        parts = []
        if source and source.strip():
            parts.append(f"Source: {source.strip()}")
        if translator and translator.strip():
            parts.append(f"Translator: {translator.strip()}")
        return "  ·  ".join(parts)

    def _build_layout(self) -> None:
        """
        Lay out the title row, the meta line and the column strip.

        Side Effects:
            Installs the layout.

        """
        row = QHBoxLayout()
        row.addWidget(self.title_label, 1)
        row.addWidget(self.info_btn, 0, Qt.AlignmentFlag.AlignRight)
        text = QVBoxLayout()
        text.setContentsMargins(HEADER_PADDING_PX, 10, HEADER_PADDING_PX, 0)
        text.setSpacing(2)
        text.addLayout(row)
        text.addWidget(self.meta_label)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(text)
        layout.addWidget(self.column_strip)

    def set_mode(self, mode: ViewMode) -> None:
        """
        Show the column labels of a view mode.

        Args:
            mode: The view mode.

        Side Effects:
            Updates the column strip.

        """
        self._mode = mode
        self.column_strip.set_columns(mode.columns, self._gutter_text)

    def set_row_kinds(self, kinds: Iterable[RowKind]) -> None:
        """
        Choose the gutter label from the kinds of every chapter's rows.

        Args:
            kinds: Every row kind of the document.

        Side Effects:
            Updates the gutter label.

        """
        kind_list = list(kinds)
        all_stanzas = bool(kind_list) and all(k is RowKind.STANZA for k in kind_list)
        self._gutter_text = "Line" if all_stanzas else "¶"
        self.set_mode(self._mode)

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Colour the meta line with the muted role.

        Args:
            palette: The new palette.

        Side Effects:
            Updates the meta label's palette.

        """
        colours = self.meta_label.palette()
        colours.setColor(QPalette.ColorRole.WindowText, QColor(palette.muted))
        self.meta_label.setPalette(colours)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-elide the meta line to the new width.

        Args:
            event: The resize event.

        Side Effects:
            Updates the meta label text.

        """
        super().resizeEvent(event)
        self._elide()

    def set_insets(self, left: int, right: int) -> None:
        """
        Keep the column strip over the table, which a scrollbar or an editor's
        style padding insets.

        Args:
            left: Pixels the table beneath does not use at its left edge.
            right: Pixels the table beneath does not use at its right edge.

        Side Effects:
            Repositions the column strip's labels.

        """
        self.column_strip.set_insets(left, right)

    def _elide(self) -> None:
        """
        Elide the title and the meta line to the header's inner width.

        Side Effects:
            Sets the title and meta label texts; the title's tooltip holds
            the whole title while it is shortened.

        """
        width = max(self.width() - 2 * HEADER_PADDING_PX, 1)
        meta = QFontMetrics(self.meta_label.font())
        self.meta_label.setText(
            meta.elidedText(self._full_meta, Qt.TextElideMode.ElideRight, width)
        )
        # The Project info button sits beside the title.
        room = max(width - self.info_btn.sizeHint().width() - 12, 1)
        title = QFontMetrics(self.title_label.font()).elidedText(
            self._full_title, Qt.TextElideMode.ElideRight, room
        )
        self.title_label.setText(title)
        self.title_label.setToolTip(
            self._full_title if title != self._full_title else ""
        )
