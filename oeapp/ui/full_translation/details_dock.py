"""The Word details dock of the full translation window."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QMainWindow

from oeapp.ui.dock_title_bar import DockTitleBar
from oeapp.ui.full_translation.constants import SIDEBAR_WIDTH
from oeapp.ui.token_details_sidebar import TokenDetailsSidebar

if TYPE_CHECKING:
    from oeapp.models.idiom import Idiom
    from oeapp.models.token import Token


class FullTranslationDetailsDock(QDockWidget):
    """
    Read-only Word details dock, built like the main window's dock.

    Its visibility is the only state: closing it keeps it closed until the
    next ``open_for_token`` or ``open_for_idiom``. The embedded
    :class:`TokenDetailsSidebar` hides the editing controls.

    Args:
        parent: The main window that hosts the dock.

    """

    def __init__(self, parent: QMainWindow) -> None:
        """
        Build the dock, its title bar and the read-only sidebar.

        Args:
            parent: The main window that hosts the dock.

        """
        super().__init__(parent)
        self.setObjectName("full_translation_details_dock")
        self.toggleViewAction().setText("Word Details")
        self.setAccessibleName("Word Details")
        self.setTitleBarWidget(DockTitleBar(self, "Word details"))
        #: The shared sidebar, without Edit annotation or the ⋯ menu.
        self.sidebar: TokenDetailsSidebar = TokenDetailsSidebar(show_actions=False)
        self.sidebar.setObjectName("sidebar")
        self.setWidget(self.sidebar)
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        # A floating dock is a tool window, which macOS hides while another
        # application is active unless told otherwise.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, on=True)

    def open_for_token(self, token: Token) -> None:
        """
        Show the dock with the details of a token.

        Args:
            token: The token to show.

        Side Effects:
            Shows the dock and renders the token.

        """
        self.show()
        self.sidebar.render_token(token, token.sentence)

    def open_for_idiom(self, idiom: Idiom) -> None:
        """
        Show the dock with the details of an idiom.

        Args:
            idiom: The idiom to show.

        Side Effects:
            Shows the dock and renders the idiom.

        """
        self.show()
        self.sidebar.render_idiom(idiom, idiom.sentence)

    def show_empty(self) -> None:
        """
        Render the empty state.

        Side Effects:
            Clears the sidebar; the dock stays as it is.

        """
        self.sidebar.show_empty()

    def set_default_width(self, width: int = SIDEBAR_WIDTH) -> None:
        """
        Request a dock width before the window shows.

        The dock must already be added to a ``QMainWindow``; ``resizeDocks``
        silently ignores it otherwise.

        Args:
            width: The wanted width in pixels.

        Side Effects:
            Calls ``resizeDocks`` on the host window.

        """
        host = self.parent()
        if isinstance(host, QMainWindow):
            host.resizeDocks([self], [width], Qt.Orientation.Horizontal)
