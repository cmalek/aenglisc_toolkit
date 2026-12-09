"""The main window's single 56 px toolbar."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from collections.abc import Callable

    from oeapp.ui.breadcrumb_bar import BreadcrumbBar
    from oeapp.ui.search_field import SearchField


class MainToolbar(QWidget):
    """
    One fixed-height row: breadcrumb, search field and Full translation.

    The layout runs breadcrumb, search field (right beside it), stretch,
    Full translation button at the far right. The search field is a fixed
    :attr:`SearchField.MAX_WIDTH` wide and the breadcrumb is the only part that
    gives way, eliding its titles to the room left. The Full translation button runs a
    callable, so the toolbar does not know which window it opens.

    Args:
        breadcrumb: Breadcrumb bar shown at the left.
        search_field: Search control shown beside the button.
        on_full_translation: Called when the Full translation button is clicked.
        parent: Optional parent widget.

    """

    #: Fixed toolbar height, in pixels.
    HEIGHT: Final[int] = 56

    def __init__(
        self,
        breadcrumb: BreadcrumbBar,
        search_field: SearchField,
        on_full_translation: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        """
        Build the row and take ownership of the two child controls.

        Args:
            breadcrumb: Breadcrumb bar shown at the left.
            search_field: Search control shown beside the button.
            on_full_translation: Called when the button is clicked.
            parent: Optional parent widget.

        Side Effects:
            Reparents ``breadcrumb`` and ``search_field`` into this toolbar.

        """
        super().__init__(parent)
        self.setObjectName("main_toolbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        self.setFixedHeight(self.HEIGHT)
        #: Breadcrumb bar at the left.
        self.breadcrumb = breadcrumb
        #: Search control.
        self.search_field = search_field
        #: Button opening the Full translation window.
        self.full_translation_button = QPushButton("Full translation", self)
        set_style_property(self.full_translation_button, "variant", "secondary")
        self.full_translation_button.clicked.connect(
            lambda _checked=False: on_full_translation()
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)
        layout.addWidget(breadcrumb)
        layout.addWidget(search_field)
        layout.addStretch(1)
        layout.addWidget(self.full_translation_button)
