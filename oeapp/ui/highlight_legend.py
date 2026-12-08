"""Inline legend for the highlight modes: category chips and confidence key."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QSizePolicy,
    QWidget,
)

from oeapp.ui.flow_layout import FlowLayout
from oeapp.ui.highlight_categories import HighlightCategories, HighlightMode
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from collections.abc import Iterable

    from PySide6.QtGui import QPaintEvent

#: Edge length of a chip swatch in pixels.
SWATCH_SIZE: Final[int] = 12
#: Horizontal padding inside a chip.
CHIP_PAD_X: Final[int] = 8
#: Vertical padding inside a chip.
CHIP_PAD_Y: Final[int] = 4
#: Gap between swatch and label.
SWATCH_GAP: Final[int] = 6
#: Alpha used for dimmed (hidden-category) labels.
DIMMED_ALPHA: Final[int] = 0x80
#: Tooltip of the low-confidence key.
LOW_CONFIDENCE_TOOLTIP: Final[str] = "Annotation confidence below 50"


class LegendChip(ThemedWidgetMixin, QAbstractButton):
    """
    A painted legend chip: colour swatch plus label.

    Category chips are checkable; an unchecked chip draws a hollow swatch
    and a dimmed label. Chips built with ``color=None`` (All/None) draw no
    swatch and are not checkable.

    Args:
        label: Chip text.
        color: Opaque swatch colour, or ``None`` for a plain action chip.
        parent: Optional parent widget.

    """

    def __init__(
        self, label: str, color: QColor | None, parent: QWidget | None = None
    ) -> None:
        """
        Initialise the chip.

        Args:
            label: Chip text.
            color: Opaque swatch colour, or ``None`` for a plain chip.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        #: Swatch colour; ``None`` when the chip has no swatch.
        self._color: QColor | None = color
        self.setText(label)
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if color is not None:
            self.setCheckable(True)
            self.setChecked(True)

    @property
    def is_hollow(self) -> bool:
        """
        Return whether the swatch is drawn as an outline only.

        Returns:
            ``True`` for an unchecked category chip.

        """
        return self._color is not None and not self.isChecked()

    @property
    def is_dimmed(self) -> bool:
        """
        Return whether the label is drawn dimmed.

        Returns:
            ``True`` for an unchecked category chip.

        """
        return self._color is not None and not self.isChecked()

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size needed for swatch, label and padding.

        Returns:
            The preferred size.

        """
        fm = self.fontMetrics()
        width = fm.horizontalAdvance(self.text()) + 2 * CHIP_PAD_X
        if self._color is not None:
            width += SWATCH_SIZE + SWATCH_GAP
        return QSize(width, max(fm.height(), SWATCH_SIZE) + 2 * CHIP_PAD_Y)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size hint as the minimum.

        Returns:
            The minimum size.

        """
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        """
        Paint the chip from the current palette.

        Args:
            event: The paint event.

        """
        palette = theme().current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self.rect().adjusted(0, 0, -1, -1)
        if self.underMouse() or self.hasFocus():
            edge = QColor(palette.accent if self.hasFocus() else palette.divider)
            painter.setPen(QPen(edge, 1))
            painter.drawRoundedRect(body, 4, 4)
        x = CHIP_PAD_X
        if self._color is not None:
            self._paint_swatch(painter, x, QColor(palette.text_primary))
            x += SWATCH_SIZE + SWATCH_GAP
        text_color = QColor(palette.text_primary)
        if self.is_dimmed:
            text_color.setAlpha(DIMMED_ALPHA)
        painter.setPen(text_color)
        painter.drawText(
            QRect(x, 0, self.width() - x, self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self.text(),
        )
        painter.end()

    def _paint_swatch(self, painter: QPainter, x: int, outline: QColor) -> None:
        """
        Paint the swatch, filled when checked and outlined when hollow.

        Args:
            painter: Active painter.
            x: Left edge of the swatch.
            outline: Outline colour for the hollow state.

        """
        if self._color is None:
            return
        top = (self.height() - SWATCH_SIZE) // 2
        rect = QRect(x, top, SWATCH_SIZE - 1, SWATCH_SIZE - 1)
        if self.is_hollow:
            outline.setAlpha(DIMMED_ALPHA)
            painter.setPen(QPen(outline, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        else:
            painter.setPen(QPen(QColor(theme().current().divider), 1))
            painter.setBrush(self._color)
        painter.drawRoundedRect(rect, 2, 2)


class LowConfidenceKey(ThemedWidgetMixin, QWidget):
    """
    Key explaining the dashed outline used for low-confidence annotations.

    Args:
        parent: Optional parent widget.

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialise the key.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setToolTip(LOW_CONFIDENCE_TOOLTIP)
        self.setAccessibleName("Low confidence")

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size for swatch, text and padding.

        Returns:
            The preferred size.

        """
        fm = self.fontMetrics()
        width = fm.horizontalAdvance("Low confidence") + 2 * CHIP_PAD_X
        width += SWATCH_SIZE + SWATCH_GAP
        return QSize(width, max(fm.height(), SWATCH_SIZE) + 2 * CHIP_PAD_Y)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """
        Return the size hint as the minimum.

        Returns:
            The minimum size.

        """
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        """
        Paint the dashed swatch and the label.

        Args:
            event: The paint event.

        """
        palette = theme().current()
        painter = QPainter(self)
        pen = QPen(QColor(palette.muted), 1, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        top = (self.height() - SWATCH_SIZE) // 2
        painter.drawRoundedRect(
            QRect(CHIP_PAD_X, top, SWATCH_SIZE - 1, SWATCH_SIZE - 1), 2, 2
        )
        x = CHIP_PAD_X + SWATCH_SIZE + SWATCH_GAP
        painter.setPen(QColor(palette.text_primary))
        painter.drawText(
            QRect(x, 0, self.width() - x, self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            "Low confidence",
        )
        painter.end()


class HighlightLegend(QWidget):
    """
    Legend for the active highlight mode.

    Shows one toggle chip per category (then All and None) and the Low
    confidence key. Visible only when the mode is not ``NONE`` and the
    legend is not collapsed.

    Args:
        parent: Optional parent widget.

    """

    #: Emitted with the ``frozenset`` of hidden category keys after a change.
    toggled = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialise the legend (hidden until a mode is shown).

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        #: Current highlight mode.
        self._mode: HighlightMode = HighlightMode.NONE
        #: Whether the legend is collapsed by the user.
        self._collapsed: bool = False
        #: Category chips by category key.
        self.chips: dict[str, LegendChip] = {}
        #: The All chip.
        self.all_chip: LegendChip = LegendChip("All", None)
        #: The None chip.
        self.none_chip: LegendChip = LegendChip("None", None)
        #: Low confidence key.
        self.key_widget: LowConfidenceKey = LowConfidenceKey(self)
        #: Container of the chips.
        self._chips_widget: QWidget = QWidget(self)
        #: Flow layout holding the chips.
        self._flow: FlowLayout = FlowLayout(self._chips_widget, spacing=4)
        self._flow.setContentsMargins(0, 0, 0, 0)
        self._chips_widget.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum
        )
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        outer.addWidget(self._chips_widget, 1)
        outer.addWidget(self.key_widget, 0, Qt.AlignmentFlag.AlignTop)
        self.hide()

    def show_mode(self, mode: HighlightMode, hidden: Iterable[str]) -> None:
        """
        Rebuild the chips for ``mode``.

        Args:
            mode: The highlight mode.
            hidden: Category keys currently hidden.

        Side Effects:
            Replaces the chips and updates visibility.

        """
        self._mode = mode
        hidden_set = set(hidden)
        self._flow.clear()
        self.chips = {}
        for cat in HighlightCategories.categories(mode):
            color = theme().current().category_color(mode.value, cat.color_code)  # type: ignore[arg-type]
            chip = LegendChip(cat.name, color)
            chip.setChecked(cat.key not in hidden_set)
            chip.clicked.connect(self._on_chip_clicked)
            self.chips[cat.key] = chip
            self._flow.addWidget(chip)
        self.all_chip = LegendChip("All", None)
        self.none_chip = LegendChip("None", None)
        self.all_chip.clicked.connect(self._on_all)
        self.none_chip.clicked.connect(self._on_none)
        if self.chips:
            self._flow.addWidget(self.all_chip)
            self._flow.addWidget(self.none_chip)
        self._flow.invalidate()
        self.updateGeometry()
        self._sync_visibility()

    def refresh(self) -> None:
        """
        Rebuild the chips in the current palette, keeping mode and hidden set.

        Side Effects:
            Replaces the chips when a mode is active.

        """
        if self._mode is not HighlightMode.NONE:
            self.show_mode(self._mode, self.hidden_keys())

    def set_collapsed(self, collapsed: bool) -> None:
        """
        Collapse or expand the legend.

        Args:
            collapsed: Whether the legend is collapsed.

        """
        self._collapsed = collapsed
        self._sync_visibility()

    def hidden_keys(self) -> frozenset[str]:
        """
        Return the keys of the categories currently hidden.

        Returns:
            Keys of unchecked chips.

        """
        return frozenset(k for k, c in self.chips.items() if not c.isChecked())

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        """
        Report that height depends on width.

        Returns:
            Always ``True``.

        """
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """
        Return the height needed at ``width`` (chips wrap beside the key).

        Args:
            width: Available width in pixels.

        Returns:
            The required height in pixels.

        """
        layout = self.layout()
        spacing = layout.spacing() if layout is not None else 0
        chips_width = max(1, width - self.key_widget.sizeHint().width() - spacing)
        return max(
            self._flow.heightForWidth(chips_width), self.key_widget.sizeHint().height()
        )

    def _sync_visibility(self) -> None:
        """Show the legend only when a mode is active and not collapsed."""
        self.setVisible(self._mode != HighlightMode.NONE and not self._collapsed)

    def _on_chip_clicked(self) -> None:
        """Emit the new hidden set after a category chip is toggled."""
        self.toggled.emit(self.hidden_keys())

    def _on_all(self) -> None:
        """Show every category."""
        for chip in self.chips.values():
            chip.setChecked(True)
        self.toggled.emit(self.hidden_keys())

    def _on_none(self) -> None:
        """Hide every category."""
        for chip in self.chips.values():
            chip.setChecked(False)
        self.toggled.emit(self.hidden_keys())
