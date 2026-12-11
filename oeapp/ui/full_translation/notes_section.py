"""The collapsible Notes section of the Full Translation window (ADR 0030 D5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QKeyEvent, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QVBoxLayout, QWidget

from oeapp.ui.full_translation.constants import (
    NOTES_ANIMATION_MS,
    NOTES_BAR_HEIGHT_PX,
    NOTES_FOOTER_MAX_HEIGHT_PX,
)
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import theme, ui_font

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent

    from oeapp.ui.full_translation.notes_footer import NotesFooter

#: Settings key holding whether the section is expanded.
SETTINGS_KEY: Final[str] = "full_translation/notes_expanded"
#: Padding at either side of the bar, in pixels.
BAR_SIDE_PADDING_PX: Final[int] = 24
#: Gap between the bar's parts, in pixels.
BAR_GAP_PX: Final[int] = 12
#: Gap between two pills, in pixels.
PILL_GAP_PX: Final[int] = 4
#: Chevron size in pixels.
CHEVRON_PX: Final[int] = 14
#: Bar text size in pixels.
BAR_FONT_PX: Final[int] = 13
#: Width of the bar's top rule and focus ring, in pixels.
RULE_PX: Final[int] = 1


@dataclass
class BarLayout:
    """Where the parts of the collapsed bar are drawn."""

    #: Chevron box.
    chevron: QRectF
    #: Box of the "Notes" title.
    title: QRectF
    #: Pill boxes with their labels.
    pills: list[tuple[QRectF, str]] = field(default_factory=list)
    #: Box of the "in view" label, when shown.
    in_view: QRectF | None = None
    #: Box of the trailing text (first note's text or the count).
    trailing: QRectF = field(default_factory=QRectF)
    #: The trailing text, elided to its box.
    trailing_text: str = ""


class NotesBar(ThemedWidgetMixin, QAbstractButton):
    """
    The Notes bar: chevron, title, the notes in view and the count.

    It is checkable; checked means the section is expanded. It paints from the
    active palette at paint time, so a theme switch only needs a repaint.

    Args:
        parent: Parent widget.

    """

    def __init__(self, parent: QWidget | None = None):
        """
        Initialize the instance.

        Args:
            parent: Parent widget.

        """
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedHeight(NOTES_BAR_HEIGHT_PX)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Notes")
        #: Numbers of the notes in view.
        self.numbers: list[int] = []
        #: Text of the first note in view.
        self.first_text = ""
        #: Total number of notes.
        self.total = 0
        self._refresh_description()

    def set_notes_in_view(
        self, numbers: list[int], first_text: str, total: int
    ) -> None:
        """
        Set the notes the bar shows.

        Args:
            numbers: Numbers of the notes in view.
            first_text: Text of the first of them.
            total: Total number of notes.

        Side Effects:
            Repaints the bar and updates its accessible description.

        """
        self.numbers = list(numbers)
        self.first_text = first_text
        self.total = total
        self._refresh_description()
        self.update()

    def set_expanded(self, expanded: bool) -> None:
        """
        Set the checked state, which flips the chevron.

        Args:
            expanded: Whether the section is expanded.

        Side Effects:
            Checks or unchecks the bar and updates its accessible description.

        """
        self.setChecked(expanded)
        self._refresh_description()
        self.update()

    def count_text(self) -> str:
        """
        Return the count label.

        Returns:
            For example ``"46 notes"`` (``"1 note"`` for one).

        """
        return f"{self.total} note" + ("" if self.total == 1 else "s")

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Return the bar's preferred size.

        Returns:
            Wide enough for the fixed parts, one bar high.

        """
        return QSize(2 * BAR_SIDE_PADDING_PX + 200, NOTES_BAR_HEIGHT_PX)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Toggle on Enter and Return as well as Space.

        Args:
            event: The key event.

        """
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def bar_font(self, *, semibold: bool = False) -> QFont:
        """
        Return the bar's text font.

        Keyword Args:
            semibold: Whether to use the semibold weight.

        Returns:
            The UI face at :data:`BAR_FONT_PX`.

        """
        font = ui_font(10)
        font.setPixelSize(BAR_FONT_PX)
        if semibold:
            font.setWeight(QFont.Weight.DemiBold)
        return font

    def layout_parts(self) -> BarLayout:
        """
        Work out where each part of the bar is drawn.

        Returns:
            The boxes of the chevron, title, pills, label and trailing text.

        """
        height = float(self.height())
        mid = height / 2
        x = float(BAR_SIDE_PADDING_PX)
        chevron = QRectF(x, mid - CHEVRON_PX / 2, CHEVRON_PX, CHEVRON_PX)
        x += CHEVRON_PX + BAR_GAP_PX
        title_width = QFontMetricsF(self.bar_font(semibold=True)).horizontalAdvance(
            "Notes"
        )
        title = QRectF(x, 0, title_width, height)
        x += title_width + BAR_GAP_PX
        parts = BarLayout(chevron=chevron, title=title)
        metrics = QFontMetricsF(self.bar_font())
        for number in self.numbers:
            label = str(number)
            width = NoteBadge.width_for(label)
            box = QRectF(x, mid - NoteBadge.HEIGHT / 2, width, NoteBadge.HEIGHT)
            parts.pills.append((box, label))
            x += width + PILL_GAP_PX
        if self.numbers:
            x += BAR_GAP_PX - PILL_GAP_PX
        if len(self.numbers) > 1:
            label_width = metrics.horizontalAdvance("in view")
            parts.in_view = QRectF(x, 0, label_width, height)
            x += label_width + BAR_GAP_PX
        right = float(self.width() - BAR_SIDE_PADDING_PX)
        parts.trailing = QRectF(x, 0, max(0.0, right - x), height)
        text = self.first_text if self.numbers else self.count_text()
        parts.trailing_text = metrics.elidedText(
            text, Qt.TextElideMode.ElideRight, parts.trailing.width()
        )
        return parts

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802, ARG002
        """
        Paint the bar from the active palette.

        Args:
            event: The paint event.

        """
        palette = theme().current()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(palette.toolbar))
        painter.fillRect(0, 0, self.width(), RULE_PX, QColor(palette.divider))
        parts = self.layout_parts()
        self._paint_chevron(painter, parts.chevron, QColor(palette.text_secondary))
        painter.setFont(self.bar_font(semibold=True))
        painter.setPen(QColor(palette.text_body))
        painter.drawText(parts.title, Qt.AlignmentFlag.AlignVCenter, "Notes")
        for box, label in parts.pills:
            NoteBadge.paint(painter, box, label)
        painter.setFont(self.bar_font())
        painter.setPen(QColor(palette.muted))
        if parts.in_view is not None:
            painter.drawText(parts.in_view, Qt.AlignmentFlag.AlignVCenter, "in view")
        painter.drawText(
            parts.trailing, Qt.AlignmentFlag.AlignVCenter, parts.trailing_text
        )
        if self.hasFocus():
            painter.setPen(QPen(QColor(palette.accent), RULE_PX))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def _paint_chevron(self, painter: QPainter, box: QRectF, color: QColor) -> None:
        """
        Draw the chevron: up when collapsed, down when expanded.

        Args:
            painter: Painter to draw with.
            box: The chevron's box.
            color: Stroke color.

        """
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx, cy = box.center().x(), box.center().y()
        reach = box.width() * 0.3
        sign = 1.0 if self.isChecked() else -1.0
        painter.drawPolyline(
            [
                QPointF(cx - reach, cy - sign * reach / 2),
                QPointF(cx, cy + sign * reach / 2),
                QPointF(cx + reach, cy - sign * reach / 2),
            ]
        )
        painter.restore()

    def _refresh_description(self) -> None:
        """Update the accessible description to the state and count."""
        state = "expanded" if self.isChecked() else "collapsed"
        self.setAccessibleDescription(f"{state}, {self.count_text()}")


class NotesSection(QWidget):
    """
    The Notes bar with the notes list under it, collapsible and animated.

    Collapsed it is :data:`NOTES_BAR_HEIGHT_PX` high; expanded it is the bar
    plus the list, capped at :data:`NOTES_FOOTER_MAX_HEIGHT_PX`, with the rows
    scrolling inside the footer. The expanded state is saved in settings.

    Args:
        footer: The notes list.
        settings: Where the state is saved; the application's when omitted.
        parent: Parent widget.

    """

    #: Emitted with the new state when the section expands or collapses.
    expanded_changed = Signal(bool)
    #: Emitted with the note number when a note's row is clicked.
    note_clicked = Signal(int)

    def __init__(
        self,
        footer: NotesFooter,
        settings: QSettings | None = None,
        parent: QWidget | None = None,
    ):
        """
        Initialize the instance.

        Args:
            footer: The notes list.
            settings: Where the state is saved; the application's when omitted.
            parent: Parent widget.

        """
        super().__init__(parent)
        #: Where the expanded state is saved.
        self.settings = settings if settings is not None else QSettings()
        #: The notes list.
        self.footer = footer
        #: The bar.
        self.bar = NotesBar(self)
        #: Total number of sentence notes.
        self.note_count = len(footer.note_widgets)
        #: Whether the section is expanded.
        self._expanded = False
        #: Note whose row is scrolled into view when the animation ends.
        self._pending_reveal: int | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.bar)
        layout.addWidget(footer)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        #: Animation of the section's height.
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(NOTES_ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._apply_height)
        self._animation.finished.connect(self._animation_finished)
        self.bar.set_notes_in_view([], "", self.note_count)
        self.bar.toggled.connect(self.set_expanded)
        footer.note_clicked.connect(self._on_row_clicked)
        footer.setVisible(False)
        self._apply_height(NOTES_BAR_HEIGHT_PX)
        self.setHidden(self.note_count == 0)
        self.set_expanded(self._saved_state(), animate=False)

    def is_expanded(self) -> bool:
        """
        Return whether the section is expanded.

        Returns:
            ``True`` when expanded.

        """
        return self._expanded

    def accessible_label(self) -> str:
        """
        Return the name for the toolbar's Notes button.

        Returns:
            For example ``"Notes, 3 notes"``.

        """
        return f"Notes, {self.bar.count_text()}"

    def toggle(self) -> None:
        """Expand when collapsed, collapse when expanded."""
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        """
        Expand or collapse the section.

        Args:
            expanded: Whether to expand.
            animate: Whether to animate the height; ``False`` is instant.

        Side Effects:
            Saves the state in settings, syncs the bar and emits
            :attr:`expanded_changed` when the state changes.

        """
        running = self._animation.state() == QVariantAnimation.State.Running
        if expanded == self._expanded and not running:
            return
        changed = expanded != self._expanded
        self._expanded = expanded
        self.bar.set_expanded(expanded)
        if expanded:
            self.footer.setVisible(True)
        self._animation.stop()
        target = self._target(expanded)
        if animate and self.isVisible():
            self._animation.setStartValue(self.maximumHeight())
            self._animation.setEndValue(target)
            self._animation.start()
        else:
            self._apply_height(target)
            self._animation_finished()
        if changed:
            self.settings.setValue(SETTINGS_KEY, expanded)
            self.expanded_changed.emit(expanded)

    def set_notes_in_view(
        self, numbers: list[int], first_text: str, total: int
    ) -> None:
        """
        Pass the notes in view to the bar.

        Args:
            numbers: Numbers of the notes in view.
            first_text: Text of the first of them.
            total: Total number of notes.

        """
        self.bar.set_notes_in_view(numbers, first_text, total)

    def reveal_note(self, number: int) -> None:
        """
        Expand the section, select a note's row and scroll it into view.

        Args:
            number: The note number; unknown numbers only expand.

        Side Effects:
            Expands the section and selects the row.

        """
        self.footer.clear_selection()
        self.footer.set_note_selected(number, True)  # noqa: FBT003
        self._pending_reveal = number
        self.set_expanded(True)
        if self._animation.state() != QVariantAnimation.State.Running:
            self._finish_reveal()

    def _target(self, expanded: bool) -> int:
        """
        Return the section height for a state.

        Args:
            expanded: Whether the section is expanded.

        Returns:
            The height in pixels.

        """
        if not expanded:
            return NOTES_BAR_HEIGHT_PX
        return min(
            NOTES_BAR_HEIGHT_PX + self.footer.content_height(),
            NOTES_FOOTER_MAX_HEIGHT_PX,
        )

    def _apply_height(self, height: object) -> None:
        """
        Fix the section's height.

        Args:
            height: Height in pixels.

        """
        value = int(height)  # type: ignore[call-overload]
        self.setMinimumHeight(value)
        self.setMaximumHeight(value)

    def _animation_finished(self) -> None:
        """Hide the list when collapsed and finish a pending reveal."""
        if not self._expanded:
            self.footer.setVisible(False)
        self._finish_reveal()

    def _finish_reveal(self) -> None:
        """Scroll a pending note's row into view."""
        number, self._pending_reveal = self._pending_reveal, None
        if number is not None:
            self.footer.ensure_note_visible(number)

    def _on_row_clicked(self, number: int) -> None:
        """
        Select the clicked row and pass the click on.

        Args:
            number: The note number.

        """
        self.footer.clear_selection()
        self.footer.set_note_selected(number, True)  # noqa: FBT003
        self.note_clicked.emit(number)

    def _saved_state(self) -> bool:
        """
        Read the saved state.

        Returns:
            ``True`` only for a saved true; a bad or missing value is ``False``.

        """
        value = self.settings.value(SETTINGS_KEY, defaultValue="false")
        return str(value).lower() in ("true", "1")
