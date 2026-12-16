"""Scenes that capture an open popup menu (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import QPoint

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, focus_card, visible_card
from qtscreenshotter.scenes._structure import CHAPTERS_FOR_NAVIGATION, ensure_chapters

if TYPE_CHECKING:
    from qtscreenshotter.worker.context import SceneContext


@scene("mark_as_menu")
def mark_as_menu(ctx: SceneContext) -> None:
    """
    Open the located card's "Mark as" pill menu and capture card and menu.

    Args:
        ctx: The scene context; its location must name a sentence.

    Raises:
        CardSceneError: If the card shows no pill (no Mark as menu for this
            sentence, or the card did not become selected).

    Side Effects:
        Selects the card, opens and closes its menu and records the image
        as ``ctx.captured``.

    """
    card = focus_card(ctx)
    header = card.header
    if not header.pill_button.isVisible():
        msg = (
            "The located card shows no Mark as pill: the sentence has no "
            "Mark as menu or the card is not selected"
        )
        raise CardSceneError(msg)
    ctx.capture_while_open(
        header.pill_button.showMenu,
        lambda: visible_card(ctx, card).united(ctx.region(header.mark_as_menu)),
    )


#: Offset from the window's top-left where the Go menu is opened, in points.
GO_MENU_OFFSET = QPoint(24, 24)


@scene("go_menu")
def go_menu(ctx: SceneContext) -> None:
    """
    Open the Go menu as a free-standing popup and capture it.

    macOS draws the menu bar's menus itself, out of reach of a grab tied to the
    window, so the same ``QMenu`` is opened as a popup near the window's
    top-left corner instead.

    Args:
        ctx: The scene context.

    Side Effects:
        Splits chapters in the Snapshot until the project has three and moves
        to the second, so every item is enabled; shows the shortcuts; opens
        and closes the menu and records the image as ``ctx.captured``.

    """
    ensure_chapters(ctx, CHAPTERS_FOR_NAVIGATION)
    window = cast("Any", ctx.window)
    # Stand on the middle chapter so every item is enabled.
    window.navigator.next_chapter()
    ctx.pump.wait_idle()
    menu = window.main_menu.go_menu.go_menu
    # A popup QMenu hides shortcuts by default; the menu bar shows them.
    for action in menu.actions():
        action.setShortcutVisibleInContextMenu(True)
    origin = window.mapToGlobal(GO_MENU_OFFSET)
    ctx.capture_while_open(lambda: menu.exec(origin), lambda: ctx.region(menu))
