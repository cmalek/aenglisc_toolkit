"""Scenes that capture an open popup menu (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import QPoint

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, focus_card, visible_card
from qtscreenshotter.scenes._structure import (
    CHAPTERS_FOR_NAVIGATION,
    split_into_chapters,
)

if TYPE_CHECKING:
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QMenu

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


#: Offset from the window's top-left where a menu is opened, in points.
MENU_OFFSET = QPoint(24, 24)

#: Pause for a submenu to open before grabbing, in milliseconds.
SUBMENU_SETTLE_MS = 400


def capture_menu(ctx: SceneContext, menu: QMenu, submenu: QMenu | None = None) -> None:
    """
    Open a menu bar menu as a free-standing popup and capture it.

    macOS draws the menu bar's menus itself, out of reach of a grab tied to
    the window, so the same ``QMenu`` is opened as a popup near the window's
    top-left corner. A popup hides keyboard shortcuts by default, so they are
    turned on, as the menu bar shows them.

    Args:
        ctx: The scene context.
        menu: The menu to open.
        submenu: A submenu of ``menu`` to open as well; the image then covers
            both.

    Side Effects:
        Opens and closes the menu and records the image as ``ctx.captured``.

    """
    for target in (menu, submenu):
        if target is not None:
            for action in target.actions():
                action.setShortcutVisibleInContextMenu(True)
    window = cast("Any", ctx.window)
    origin = window.mapToGlobal(MENU_OFFSET)

    def region() -> QRect:
        if submenu is None:
            return ctx.region(menu)
        menu.setActiveAction(submenu.menuAction())
        ctx.pump.settle(SUBMENU_SETTLE_MS)
        return ctx.region(menu).united(ctx.region(submenu))

    def opener() -> None:
        menu.exec(origin)

    ctx.capture_while_open(opener, region)


@scene("go_menu")
def go_menu(ctx: SceneContext) -> None:
    """
    Capture the Go menu on the second of three chapters.

    Args:
        ctx: The scene context.

    Side Effects:
        Splits chapters in the Snapshot until the project has three and moves
        to the second, so every item is enabled; then see
        :func:`capture_menu`.

    """
    window = cast("Any", ctx.window)
    with split_into_chapters(ctx, CHAPTERS_FOR_NAVIGATION):
        window.navigator.next_chapter()
        ctx.pump.wait_idle()
        capture_menu(ctx, window.main_menu.go_menu.go_menu)


@scene("file_menu")
def file_menu(ctx: SceneContext) -> None:
    """
    Capture the File menu with its Export submenu open.

    Args:
        ctx: The scene context.

    Side Effects:
        See :func:`capture_menu`.

    """
    menus = cast("Any", ctx.window).main_menu
    capture_menu(ctx, menus.file_menu, menus.file_menu_obj.export_submenu)


@scene("edit_menu")
def edit_menu(ctx: SceneContext) -> None:
    """
    Capture the Edit menu with the located sentence selected.

    Selecting a sentence enables the sentence actions the menu lists.

    Args:
        ctx: The scene context; a locator sentence is selected when given.

    Side Effects:
        Selects the located card; see :func:`capture_menu`.

    """
    if ctx.location.sentence_id is not None:
        focus_card(ctx)
    capture_menu(ctx, cast("Any", ctx.window).main_menu.edit_menu.edit_menu)


@scene("view_menu")
def view_menu(ctx: SceneContext) -> None:
    """
    Capture the View menu.

    Args:
        ctx: The scene context.

    Side Effects:
        See :func:`capture_menu`.

    """
    capture_menu(ctx, cast("Any", ctx.window).main_menu.view_menu_obj.view_menu)
