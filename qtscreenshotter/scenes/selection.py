"""Scenes that capture a token or idiom selected on a card (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import (
    focus_card,
    shot_text,
    token_named,
    visible_card,
)

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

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
