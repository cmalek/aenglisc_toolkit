"""Delegate painting the cells of the Remembered Annotations table."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QAbstractItemView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
)

from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
)
from oeapp.ui.dialogs.open_project_list import ProjectRowDelegate
from oeapp.ui.theming import OE_FAMILY, Palette, theme

if TYPE_CHECKING:
    from PySide6.QtGui import QHelpEvent

#: Token column index.
_TOKEN: Final[int] = 0
#: POS column index.
_POS: Final[int] = 1
#: Summary column index.
_SUMMARY: Final[int] = 2
#: Root column index.
_ROOT: Final[int] = 3
#: Modern English column index.
_MEANING: Final[int] = 4
#: Last column index.
_LAST: Final[int] = 4

#: Columns whose text is elided on the right and shown in full as a tooltip.
_ELIDED_COLUMNS: Final[frozenset[int]] = frozenset({_SUMMARY, _MEANING})


class RememberedCellDelegate(QStyledItemDelegate):
    """
    Paint every cell of the Remembered Annotations table from the palette.

    One delegate serves all columns and switches on the column. Hover is by
    row (``set_hover_row``) because Qt marks one cell only. Colours and fonts
    are read at paint time, so a theme switch needs only a repaint.

    Args:
        parent: Optional Qt parent (normally the table view).

    """

    #: Fixed row height in pixels.
    ROW_HEIGHT: Final[int] = 38
    #: Side padding of the first and last column, in pixels.
    PAD_X: Final[int] = 16
    #: Gap kept between columns inside the text rect, in pixels.
    GAP: Final[int] = 14
    #: Alpha (0-255) of the selected row's accent fill, as in the Open dialog.
    FILL_ALPHA: Final[int] = ProjectRowDelegate.FILL_ALPHA
    #: Width of the selected row's accent bar in column 0, in pixels.
    BAR_WIDTH: Final[int] = 3
    #: POS badge height in pixels.
    BADGE_HEIGHT: Final[int] = 20
    #: POS badge corner radius in pixels.
    BADGE_RADIUS: Final[int] = 5
    #: POS badge horizontal padding in pixels.
    BADGE_PAD_X: Final[int] = 8
    #: Height of the POS badge's underline in pixels.
    BADGE_UNDERLINE: Final[int] = 2

    def __init__(self, parent: QAbstractItemView | None = None) -> None:
        """
        Create the delegate with no hovered row.

        Args:
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        #: Row (in the proxy) under the mouse, or ``-1``.
        self._hover_row: int = -1

    def set_hover_row(self, row: int) -> None:
        """
        Record the hovered row.

        Args:
            row: Proxy row under the mouse; ``-1`` clears it.

        Side Effects:
            Changes what ``paint`` draws; the view must repaint.

        """
        self._hover_row = row

    def sizeHint(  # noqa: N802
        self,
        option: QStyleOptionViewItem,  # noqa: ARG002
        index: QModelIndex | QPersistentModelIndex,  # noqa: ARG002
    ) -> QSize:
        """
        Return the fixed row size.

        Args:
            option: Style option (unused).
            index: Cell index (unused).

        Returns:
            Width 0 (the view sets column widths) and the row height.

        """
        return QSize(0, self.ROW_HEIGHT)

    def font_for(self, column: int) -> QFont:
        """
        Build the font a column is painted in.

        Args:
            column: Column number.

        Returns:
            Junicode 17 px for Token and Root; Inter 11.5 pt semibold for POS;
            Inter 12 pt with ``tnum`` for Summary; Inter 13 pt otherwise.

        """
        if column in {_TOKEN, _ROOT}:
            font = QFont(OE_FAMILY)
            font.setPixelSize(17)
            return font
        font = QFont()
        if column == _POS:
            font.setPointSizeF(11.5)
            font.setWeight(QFont.Weight.DemiBold)
        elif column == _SUMMARY:
            font.setPointSizeF(12)
            font.setFeature(QFont.Tag("tnum"), 1)
        else:
            font.setPointSizeF(13)
        return font

    def badge_rect(self, option_rect: QRect, text_width: int) -> QRect:
        """
        Return the POS badge rectangle inside a cell.

        Args:
            option_rect: The POS cell rectangle.
            text_width: Width of the badge text in pixels.

        Returns:
            The badge, vertically centred at the cell's left edge.

        """
        width = text_width + 2 * self.BADGE_PAD_X
        top = option_rect.top() + (option_rect.height() - self.BADGE_HEIGHT) // 2
        return QRect(option_rect.left(), top, width, self.BADGE_HEIGHT)

    def text_rect(self, option_rect: QRect, column: int) -> QRect:
        """
        Return the rectangle a column's text may use.

        Args:
            option_rect: The cell rectangle.
            column: Column number.

        Returns:
            The cell inset by the side padding or the column gap.

        """
        left = self.PAD_X if column == _TOKEN else 0
        right = self.PAD_X if column == _LAST else self.GAP
        return option_rect.adjusted(left, 0, -right, 0)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """
        Paint one cell from the current palette.

        Args:
            painter: Painter to draw with.
            option: Style option carrying rect and state.
            index: Cell index in the proxy.

        """
        palette = theme().current()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        self._paint_background(painter, option, index, palette, selected=selected)
        self._paint_cell(painter, option, index, palette)
        self._paint_divider(painter, option, index, palette)
        painter.restore()

    def _paint_background(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        palette: Palette,
        *,
        selected: bool,
    ) -> None:
        """
        Paint the hover or selected fill and the selected row's accent bar.

        Args:
            painter: Painter to draw with.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.
            palette: Active palette.

        Keyword Args:
            selected: Whether the row is selected.

        """
        rect = option.rect
        if selected:
            fill = QColor(palette.accent)
            fill.setAlpha(self.FILL_ALPHA)
            painter.fillRect(rect, fill)
            if index.column() == _TOKEN:
                bar = QRect(rect.left(), rect.top(), self.BAR_WIDTH, rect.height())
                painter.fillRect(bar, QColor(palette.accent))
        elif index.row() == self._hover_row:
            painter.fillRect(rect, QColor(palette.row_hover))

    def _paint_divider(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        palette: Palette,
    ) -> None:
        """
        Paint the 1 px line under the row, except under the last row.

        Args:
            painter: Painter to draw with.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.
            palette: Active palette.

        """
        model = index.model()
        if model is None or index.row() >= model.rowCount() - 1:
            return
        rect = option.rect
        line = QRect(rect.left(), rect.bottom(), rect.width(), 1)
        painter.fillRect(line, QColor(palette.divider))

    def _paint_cell(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        palette: Palette,
    ) -> None:
        """
        Paint the cell's content for its column.

        Args:
            painter: Painter to draw with.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.
            palette: Active palette.

        """
        column = index.column()
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = self.font_for(column)
        painter.setFont(font)
        if column == _POS:
            self._paint_badge(painter, option, index, palette, text)
            return
        color = {
            _TOKEN: palette.text_primary,
            _ROOT: palette.text_secondary,
            _SUMMARY: palette.muted,
            _MEANING: palette.text_secondary,
        }[column]
        painter.setPen(QColor(color))
        area = self.text_rect(option.rect, column)
        if column in _ELIDED_COLUMNS:
            text = QFontMetrics(font).elidedText(
                text, Qt.TextElideMode.ElideRight, area.width()
            )
        painter.drawText(
            area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text
        )

    def _paint_badge(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        palette: Palette,
        text: str,
    ) -> None:
        """
        Paint the POS badge; paints nothing for an unknown POS code.

        Args:
            painter: Painter to draw with.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.
            palette: Active palette.
            text: Short POS name to show.

        """
        code = str(index.data(RememberedAnnotationTableModel.POS_CODE_ROLE) or "")
        try:
            hue = palette.category_color("pos", code)
        except KeyError:
            return
        width = QFontMetrics(painter.font()).horizontalAdvance(text)
        badge = self.badge_rect(option.rect, width)
        shape = QPainterPath()
        radius = float(self.BADGE_RADIUS)
        shape.addRoundedRect(QRectF(badge), radius, radius)
        painter.save()
        painter.setClipPath(shape)
        painter.fillPath(shape, palette.tint(hue))
        underline = QRect(
            badge.left(),
            badge.bottom() + 1 - self.BADGE_UNDERLINE,
            badge.width(),
            self.BADGE_UNDERLINE,
        )
        painter.fillRect(underline, hue)
        painter.restore()
        painter.setPen(QColor(palette.text_primary))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)

    def helpEvent(  # noqa: N802
        self,
        event: QHelpEvent,
        view: QAbstractItemView,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Show the full text as a tooltip only when the cell elided it.

        Args:
            event: The tooltip help event.
            view: The view asking.
            option: Style option carrying the cell rect.
            index: Cell index in the proxy.

        Returns:
            Always ``True`` so the base class never shows its own tooltip.

        Side Effects:
            Shows or hides the global tooltip.

        """
        column = index.column()
        tip = str(index.data(Qt.ItemDataRole.ToolTipRole) or "")
        if column in _ELIDED_COLUMNS and tip:
            area = self.text_rect(option.rect, column)
            full = QFontMetrics(self.font_for(column)).horizontalAdvance(tip)
            if full > area.width():
                QToolTip.showText(event.globalPos(), tip, view)
                return True
        QToolTip.hideText()
        return True
