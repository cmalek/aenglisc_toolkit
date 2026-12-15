"""Scenes that capture an open popup menu (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import focus_card, visible_card

if TYPE_CHECKING:
    from qtscreenshotter.worker.context import SceneContext


@scene("mark_as_menu")
def mark_as_menu(ctx: SceneContext) -> None:
    """
    Open the located card's "Mark as" pill menu and capture card and menu.

    Args:
        ctx: The scene context; its location must name a sentence.

    Side Effects:
        Selects the card, opens and closes its menu and records the image
        as ``ctx.captured``.

    """
    card = focus_card(ctx)
    header = card.header
    ctx.capture_while_open(
        header.pill_button.showMenu,
        lambda: visible_card(ctx, card).united(ctx.region(header.mark_as_menu)),
    )
