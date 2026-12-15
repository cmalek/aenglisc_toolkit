"""Scenes that capture an open popup menu (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, focus_card, visible_card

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
