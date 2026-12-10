"""The "Highlight" menu button that selects the inline highlight mode."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QToolButton, QWidget

from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.theming import set_style_property


class HighlightControl(QToolButton):
    """
    A menu button offering the four exclusive highlight modes.

    Args:
        parent: Optional parent widget.

    """

    #: Height shared with the "Mark as" pill, so the two sit level.
    PILL_HEIGHT: ClassVar[int] = 24

    #: Emitted with the chosen :class:`HighlightMode` when the user picks one.
    mode_selected = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the button and its exclusive mode menu.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setText("Highlight ▾")
        # The same pill look as the card's "Mark as" button, in both themes.
        set_style_property(self, "variant", "pill")
        self.setFixedHeight(self.PILL_HEIGHT)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        #: The current highlight mode.
        self._mode: HighlightMode = HighlightMode.NONE
        #: Actions keyed by the mode they select.
        self._actions: dict[HighlightMode, QAction] = {}
        menu = QMenu(self)
        group = QActionGroup(menu)
        group.setExclusive(True)
        for mode in HighlightMode:
            action = menu.addAction(mode.label)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(
                lambda _checked=False, m=mode: self._on_triggered(m)
            )
            self._actions[mode] = action
        self._actions[self._mode].setChecked(True)
        self.setMenu(menu)

    @property
    def mode(self) -> HighlightMode:
        """
        Return the current highlight mode.

        Returns:
            The selected mode.

        """
        return self._mode

    def set_mode(self, mode: HighlightMode) -> None:
        """
        Check the action for ``mode`` without emitting a signal.

        Args:
            mode: The mode to show as selected.

        Side Effects:
            Updates the checked menu action.

        """
        self._mode = mode
        self._actions[mode].setChecked(True)

    def _on_triggered(self, mode: HighlightMode) -> None:
        """
        Record a user choice and announce it.

        Args:
            mode: The mode the user picked.

        Side Effects:
            Emits ``mode_selected``.

        """
        self._mode = mode
        self.mode_selected.emit(mode)
