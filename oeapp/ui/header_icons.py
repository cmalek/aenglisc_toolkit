"""Palette-tinted icons for the sentence card header's icon buttons."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from oeapp.ui.theming import theme

if TYPE_CHECKING:
    from PySide6.QtWidgets import QToolButton

#: Logical icon size in pixels.
ICON_SIZE: Final[int] = 16
#: SVG body (24x24 grid, stroke only) per icon name.
ICON_PATHS: Final[dict[str, str]] = {
    "pen": (
        '<path d="M3 21l3.5-1 11-11a2.1 2.1 0 0 0-3-3l-11 11L3 21z"/>'
        '<path d="M13.5 7.5l3 3"/>'
    ),
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/>',
    "chevron_up": '<path d="M6 15l6-6 6 6"/>',
    "chevron_down": '<path d="M6 9l6 6 6-6"/>',
    "note": ('<path d="M4 4h16v12H9l-5 4z"/><path d="M12 7v6"/><path d="M9 10h6"/>'),
}
#: SVG document template; ``{color}`` is the stroke color.
SVG_TEMPLATE: Final[str] = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="{color}" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round">{body}</svg>'
)


def tinted_icon(name: str, *, normal: str, disabled: str, ratio: float = 1.0) -> QIcon:
    """
    Draw one icon in a color for the enabled and the disabled state.

    Args:
        name: Key of :data:`ICON_PATHS`.

    Keyword Args:
        normal: Hex color of the enabled icon.
        disabled: Hex color while the button is disabled.
        ratio: Device pixel ratio of the screen; the pixmaps carry it so the
            icon stays sharp on Retina and fractional-scaling screens.

    Returns:
        An icon with Normal and Disabled pixmaps.

    """
    icon = QIcon()
    pixels = round(ICON_SIZE * ratio)
    for mode, color in (
        (QIcon.Mode.Normal, normal),
        (QIcon.Mode.Disabled, disabled),
    ):
        svg = SVG_TEMPLATE.format(color=color, body=ICON_PATHS[name])
        renderer = QSvgRenderer(svg.encode("utf-8"))
        pixmap = QPixmap(pixels, pixels)
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter, QRectF(0, 0, ICON_SIZE, ICON_SIZE))
        painter.end()
        icon.addPixmap(pixmap, mode)
    return icon


class HeaderIconTinter(QObject):
    """
    Keeps icon buttons tinted with the current palette, hover and screen.

    The icon is muted at rest and accent while the mouse is over the button;
    keyboard focus does not tint it. Buttons are redrawn on a theme change,
    on hover changes, when shown and when the screen's device pixel ratio
    changes.

    Args:
        icons: Button to icon-name map.
        parent: Owner; the tinter lives and dies with it.

    """

    def __init__(
        self, icons: dict[QToolButton, str], parent: QObject | None = None
    ) -> None:
        """
        Initialize the tinter and tint once.

        Args:
            icons: Button to icon-name map.
            parent: Owner of the tinter.

        Side Effects:
            Connects to the theme's ``changed`` signal and installs this
            object as an event filter on every button.

        """
        super().__init__(parent)
        #: Button to icon-name map.
        self._icons = icons
        #: Buttons the mouse is currently over.
        self._hovered: set[QToolButton] = set()
        theme().changed.connect(self.retint)
        for button in icons:
            button.installEventFilter(self)
        self.retint()

    def is_hovered(self, button: QToolButton) -> bool:
        """
        Report whether the mouse is over a button.

        Args:
            button: A button of this tinter.

        Returns:
            True while the icon shows the hover tint.

        """
        return button in self._hovered

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Follow the mouse and the screen to keep each icon right.

        Args:
            watched: The object the event is for.
            event: The event.

        Returns:
            ``False``; events are never consumed.

        Side Effects:
            Redraws the button's icon on hover, leave, show and a change of
            the screen's device pixel ratio.

        """
        if watched in self._icons:
            button = cast("QToolButton", watched)
            kind = event.type()
            if kind == QEvent.Type.Enter:
                self._hovered.add(button)
            elif kind in (QEvent.Type.Leave, QEvent.Type.Hide):
                self._hovered.discard(button)
            if kind in (
                QEvent.Type.Enter,
                QEvent.Type.Leave,
                QEvent.Type.Hide,
                QEvent.Type.Show,
                QEvent.Type.DevicePixelRatioChange,
            ):
                self._tint(button)
        return False

    def _tint(self, button: QToolButton) -> None:
        """
        Redraw one button's icon.

        Args:
            button: A button of this tinter.

        Side Effects:
            Replaces the button's icon.

        """
        pal = theme().current()
        resting = pal.accent if button in self._hovered else pal.muted
        button.setIcon(
            tinted_icon(
                self._icons[button],
                normal=resting,
                disabled=pal.faint,
                ratio=button.devicePixelRatioF(),
            )
        )
        button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))

    def retint(self, _palette: object = None) -> None:
        """
        Redraw every icon in the current palette.

        Args:
            _palette: The new palette from the ``changed`` signal (unused).

        Side Effects:
            Replaces the icon of every button.

        """
        for button in self._icons:
            self._tint(button)
