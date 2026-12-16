"""Scenes that capture a token or idiom selected on a card (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import QPoint
from PySide6.QtGui import QContextMenuEvent

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import (
    CardSceneError,
    focus_card,
    shot_text,
    token_named,
    visible_card,
)

if TYPE_CHECKING:
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.worker.context import SceneContext


def _select_token(ctx: SceneContext) -> Any:
    """
    Select the token named by the Shot's ``text.token`` as a click would.

    Args:
        ctx: The scene context.

    Returns:
        The sentence card.

    Side Effects:
        Selects the card and the token, which fills the Word details dock.

    """
    card = focus_card(ctx)
    token = token_named(card, shot_text(ctx, "token"))
    card.oe_text_edit.selector.token_selection(token.order_index)
    ctx.pump.wait_idle()
    ctx.pump.settle(200)
    return card


@scene("token_selected_window")
def token_selected_window(ctx: SceneContext) -> QRect:
    """
    Capture the whole window with a token selected and its details shown.

    Args:
        ctx: The scene context; ``text.token`` names the token.

    Returns:
        The main window's global rectangle.

    """
    _select_token(ctx)
    return ctx.region(ctx.window)


@scene("idiom_selection_card")
def idiom_selection_card(ctx: SceneContext) -> QRect:
    """
    Capture the card with a run of words selected for a new idiom.

    The selection is made as Cmd-click then Cmd-click on the last word, so the
    range between them is highlighted.

    Args:
        ctx: The scene context; ``text.start`` and ``text.end`` name the words.

    Returns:
        The visible part of the card.

    """
    card = focus_card(ctx)
    selector = card.oe_text_edit.selector
    selector.idiom_selection(token_named(card, shot_text(ctx, "start")).order_index)
    selector.idiom_selection(token_named(card, shot_text(ctx, "end")).order_index)
    ctx.pump.wait_idle()
    ctx.pump.settle(200)
    return visible_card(ctx, card)


@scene("details_dock_menu")
def details_dock_menu(ctx: SceneContext) -> None:
    """
    Select a token and open the Word details dock's ⋯ menu.

    The image covers the dock and the open menu.

    Args:
        ctx: The scene context; ``text.token`` names the token.

    Side Effects:
        Opens and closes the menu and records the image as ``ctx.captured``.

    """
    _select_token(ctx)
    window = cast("Any", ctx.window)
    button = window.token_details_sidebar.more_button
    menu = button.menu()
    ctx.capture_while_open(
        button.showMenu,
        lambda: ctx.region(window.token_details_dock).united(ctx.region(menu)),
    )


def _token_point(edit: Any, order_index: int) -> QPoint:
    """
    Find a point inside a token's rendered text.

    Args:
        edit: The card's text editor.
        order_index: The token's order index.

    Returns:
        A viewport point on the token.

    Raises:
        CardSceneError: If no position of the document belongs to the token.

    """
    size = edit.document().characterCount()
    for position in range(size):
        if edit.find_token_at_position(position) != order_index:
            continue
        cursor = edit.textCursor()
        cursor.setPosition(position)
        rect = edit.cursorRect(cursor)
        return QPoint(rect.right() + 2, rect.center().y())
    msg = f"No text position belongs to token {order_index}"
    raise CardSceneError(msg)


@scene("token_context_menu")
def token_context_menu(ctx: SceneContext) -> None:
    """
    Right-click a token and capture the context menu, cropped to the menu.

    The click is a real context-menu event on the token's text, so the menu
    holds the same entries as in the app.

    Args:
        ctx: The scene context; ``text.token`` names the token.

    Side Effects:
        Opens and closes the menu and records the image as ``ctx.captured``.

    """
    card = focus_card(ctx)
    token = token_named(card, shot_text(ctx, "token"))
    edit = card.oe_text_edit
    point = _token_point(edit, token.order_index)

    def rect() -> QRect:
        menu = cast("QWidget", ctx.closer.active())
        return ctx.region(menu)

    def opener() -> None:
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, point, edit.mapToGlobal(point)
        )
        edit.contextMenuEvent(event)

    ctx.capture_while_open(opener, rect)
