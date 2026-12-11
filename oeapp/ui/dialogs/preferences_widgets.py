"""Building blocks for the Scriptorium Preferences dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QFocusEvent, QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from collections.abc import Sequence


def section_label(text: str, parent: QWidget | None = None) -> QLabel:
    """
    Build an uppercase, letter-spaced section heading.

    Args:
        text: Heading text, stored as given (capitalised only when painted).
        parent: Optional parent widget.

    Returns:
        A label with object name ``prefs_section``.

    """
    label = QLabel(text, parent)
    label.setObjectName("prefs_section")
    font = QFont(label.font())
    font.setPointSizeF(11)
    font.setWeight(QFont.Weight.DemiBold)
    font.setCapitalization(QFont.Capitalization.AllUppercase)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
    label.setFont(font)
    return label


class SettingRow(QWidget):
    """
    One preference: a title and help text on the left, a control on the right.

    The row paints a divider along its bottom edge through the dialog QSS.

    Args:
        label: Setting title.
        help_text: Explanatory text shown under the title.
        control: Widget that edits the setting.
        parent: Optional parent widget.

    """

    def __init__(
        self,
        label: str,
        help_text: str,
        control: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        """
        Lay out the title, help text and control.

        Args:
            label: Setting title.
            help_text: Explanatory text shown under the title.
            control: Widget that edits the setting.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("setting_row")
        # A plain QWidget paints no QSS border without this.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        #: Setting title label.
        self.label = QLabel(label, self)
        #: Wrapped help text label.
        self.help_label = QLabel(help_text, self)
        #: Widget that edits the setting.
        self.control = control

        title_font = QFont(self.label.font())
        title_font.setPointSizeF(13.5)
        self.label.setFont(title_font)
        help_font = QFont(self.help_label.font())
        help_font.setPointSizeF(12)
        self.help_label.setFont(help_font)
        self.help_label.setObjectName("setting_help")
        self.help_label.setWordWrap(True)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(3)
        text_column.addWidget(self.label)
        text_column.addWidget(self.help_label)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 14, 0, 14)
        row.setSpacing(16)
        row.addLayout(text_column, 1)
        row.addWidget(
            control,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

    def set_help(self, text: str) -> None:
        """
        Replace the help text.

        Args:
            text: New help text.

        """
        self.help_label.setText(text)


class SegmentedControl(QFrame):
    """
    Exclusive row of checkable segments choosing one string value.

    Args:
        options: ``(value, label)`` pairs, in display order.
        parent: Optional parent widget.

    """

    #: Emitted with the new value whenever the selection changes.
    value_changed = Signal(str)

    def __init__(
        self,
        options: Sequence[tuple[str, str]],
        parent: QWidget | None = None,
    ) -> None:
        """
        Build one checkable button per option.

        Args:
            options: ``(value, label)`` pairs, in display order.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("segmented_control")
        #: Segment buttons keyed by option value.
        self.buttons: dict[str, QPushButton] = {}
        #: Exclusive group enforcing a single checked segment.
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        for value, label in options:
            button = QPushButton(label, self)
            button.setObjectName("segment_button")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setFixedHeight(30)
            button.setAccessibleName(label)
            font = QFont(button.font())
            font.setPixelSize(13)
            button.setFont(font)
            set_style_property(button, "variant", "segment")
            self._group.addButton(button)
            self.buttons[value] = button
            layout.addWidget(button)
            button.toggled.connect(
                lambda checked, v=value: self._on_toggled(v, checked)
            )

    def _on_toggled(self, value: str, checked: bool) -> None:
        """
        Forward a newly checked segment as ``value_changed``.

        Args:
            value: Value of the toggled segment.
            checked: Whether the segment is now checked.

        """
        if checked:
            self.value_changed.emit(value)

    def value(self) -> str:
        """
        Return the selected value.

        Returns:
            The checked segment's value, or an empty string if none.

        """
        for value, button in self.buttons.items():
            if button.isChecked():
                return value
        return ""

    def set_value(self, value: str) -> None:
        """
        Select a segment; unknown values are ignored.

        Args:
            value: Value of the segment to check.

        """
        button = self.buttons.get(value)
        if button is not None and not button.isChecked():
            button.setChecked(True)


class _FocusWatcher(QObject):
    """
    Mirror focus on a widget onto a ``focused`` property of another.

    Args:
        source: Widget whose focus events are watched.
        target: Widget that receives the ``focused`` property.

    """

    def __init__(self, source: QWidget, target: QWidget) -> None:
        """
        Install the filter.

        Args:
            source: Widget whose focus events are watched.
            target: Widget that receives the ``focused`` property.

        """
        super().__init__(target)
        #: Widget that receives the ``focused`` property.
        self._target = target
        source.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Update the target's ``focused`` property on focus changes.

        Args:
            watched: Object that received the event.
            event: The event.

        Returns:
            Always ``False`` so the event is processed normally.

        """
        if event.type() == QEvent.Type.FocusIn:
            set_style_property(self._target, "focused", "true")
        elif event.type() == QEvent.Type.FocusOut:
            set_style_property(self._target, "focused", None)
        return super().eventFilter(watched, event)


class _CommitSpinBox(QSpinBox):
    """
    Spin box that clamps typed out-of-range text on Enter or focus loss.

    Qt reverts such text before the dialog's default button fires, and when
    a click on a button moves focus away, so the typed value is applied
    through ``setValue`` first.
    """

    def commit_text(self) -> None:
        """
        Apply any typed text, clamping to the range.

        Side Effects:
            May change the value and emit ``valueChanged``.

        """
        text = self.lineEdit().text().strip()
        try:
            typed = int(text)
        except ValueError:
            self.interpretText()
        else:
            self.setValue(typed)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        """
        Clamp typed text before Qt reverts it on focus loss.

        Args:
            event: The focus event.

        """
        self.commit_text()
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Commit typed text before Enter reaches the dialog.

        Args:
            event: The key event.

        """
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commit_text()
        super().keyPressEvent(event)


class Stepper(QFrame):
    """
    Integer entry with minus and plus buttons around a numeric field.

    Args:
        minimum: Lowest allowed value.
        maximum: Highest allowed value.
        parent: Optional parent widget.

    """

    #: Emitted with the new value whenever it changes.
    value_changed = Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        parent: QWidget | None = None,
    ) -> None:
        """
        Build the field and its two buttons.

        Args:
            minimum: Lowest allowed value.
            maximum: Highest allowed value.
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setObjectName("stepper")
        self.setFixedHeight(36)
        #: Numeric field.
        self.spin = _CommitSpinBox(self)
        self.spin.setObjectName("stepper_spin")
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setMinimumWidth(44)
        self.spin.setRange(minimum, maximum)
        spin_font = QFont(self.spin.font())
        spin_font.setFeature(QFont.Tag("tnum"), 1)
        self.spin.setFont(spin_font)
        #: Decrease button.
        self.minus = self._make_button("\u2212", "Decrease")
        #: Increase button.
        self.plus = self._make_button("+", "Increase")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.minus)
        layout.addWidget(self.spin)
        layout.addWidget(self.plus)

        self.minus.clicked.connect(self.spin.stepDown)
        self.plus.clicked.connect(self.spin.stepUp)
        self.spin.valueChanged.connect(self.value_changed)
        #: Keeps the spin focus filter alive.
        self._focus_watcher = _FocusWatcher(self.spin, self)

    def _make_button(self, text: str, name: str) -> QToolButton:
        """
        Build one flat stepper button.

        Args:
            text: Button glyph.
            name: Accessible name.

        Returns:
            The configured button.

        """
        button = QToolButton(self)
        button.setObjectName("stepper_button")
        button.setText(text)
        button.setAccessibleName(name)
        button.setAutoRepeat(True)
        button.setAutoRaise(True)
        button.setFixedWidth(34)
        return button

    def value(self) -> int:
        """
        Return the current value.

        Returns:
            The field's value.

        """
        return self.spin.value()

    def set_value(self, value: int) -> None:
        """
        Set the value, clamped to the range.

        Args:
            value: New value.

        """
        self.spin.setValue(value)

    def set_range(self, minimum: int, maximum: int) -> None:
        """
        Change the range, re-clamping the current value.

        Args:
            minimum: Lowest allowed value.
            maximum: Highest allowed value.

        """
        self.spin.setRange(minimum, maximum)

    def commit(self) -> None:
        """
        Apply any text typed into the field, clamping to the range.

        Qt reverts out-of-range typed text instead of clamping it, so a
        parsable integer is applied through ``setValue`` first.

        Side Effects:
            May change the value and emit ``value_changed``.

        """
        self.spin.commit_text()
