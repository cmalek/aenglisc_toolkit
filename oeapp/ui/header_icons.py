"""Palette-tinted icons for the sentence card header's icon buttons."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QObject, QSize
from PySide6.QtGui import QIcon

from oeapp.ui.theming import theme
from oeapp.utils import render_svg

if TYPE_CHECKING:
    from PySide6.QtWidgets import QPushButton

#: Logical icon size in pixels.
ICON_SIZE: Final[int] = 16
#: Render scale so the icons stay sharp on high-DPI screens.
RENDER_SCALE: Final[int] = 2
#: SVG body (24x24 grid, stroke only) per icon name.
ICON_PATHS: Final[dict[str, str]] = {
    "pen": (
        '<path d="M3 21l3.5-1 11-11a2.1 2.1 0 0 0-3-3l-11 11L3 21z"/>'
        '<path d="M13.5 7.5l3 3"/>'
    ),
    "note": ('<path d="M4 4h16v12H9l-5 4z"/><path d="M12 7v6"/><path d="M9 10h6"/>'),
}
#: SVG document template; ``{color}`` is the stroke color.
SVG_TEMPLATE: Final[str] = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="{color}" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round">{body}</svg>'
)


def tinted_icon(name: str, *, normal: str, active: str, disabled: str) -> QIcon:
    """
    Draw one icon in a color per button state.

    Args:
        name: Key of :data:`ICON_PATHS`.

    Keyword Args:
        normal: Hex color of the resting icon.
        active: Hex color while hovered.
        disabled: Hex color while the button is disabled.

    Returns:
        An icon with Normal, Active and Disabled pixmaps.

    """
    icon = QIcon()
    size = ICON_SIZE * RENDER_SCALE
    for mode, color in (
        (QIcon.Mode.Normal, normal),
        (QIcon.Mode.Active, active),
        (QIcon.Mode.Disabled, disabled),
    ):
        svg = SVG_TEMPLATE.format(color=color, body=ICON_PATHS[name])
        icon.addPixmap(render_svg(svg, size).pixmap(size, size), mode)
    return icon


class HeaderIconTinter(QObject):
    """
    Keeps icon buttons tinted with the current palette.

    Args:
        icons: Button to icon-name map.
        parent: Owner; the tinter lives and dies with it.

    """

    def __init__(
        self, icons: dict[QPushButton, str], parent: QObject | None = None
    ) -> None:
        """
        Initialize the tinter and tint once.

        Args:
            icons: Button to icon-name map.
            parent: Owner of the tinter.

        Side Effects:
            Connects to the theme's ``changed`` signal.

        """
        super().__init__(parent)
        #: Button to icon-name map.
        self._icons = icons
        theme().changed.connect(self.retint)
        self.retint()

    def retint(self, _palette: object = None) -> None:
        """
        Redraw every icon in the current palette.

        Args:
            _palette: The new palette from the ``changed`` signal (unused).

        Side Effects:
            Replaces the icon of every button.

        """
        pal = theme().current()
        for button, name in self._icons.items():
            button.setIcon(
                tinted_icon(
                    name, normal=pal.muted, active=pal.accent, disabled=pal.faint
                )
            )
            button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
