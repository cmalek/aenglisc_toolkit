"""Scenes for headings and plain sentence cards (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import focus_card, visible_card
from qtscreenshotter.scenes.dialogs import capture_modal
from qtscreenshotter.scenes.remembered import undone_afterwards

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

    from qtscreenshotter.worker.context import SceneContext


@scene("heading_cleared_dialog")
def heading_cleared_dialog(ctx: SceneContext) -> None:
    """
    Run Not a heading on a chapter heading and capture the dialog it shows.

    The located sentence must be a chapter heading whose next sentence is a
    section heading, so the clear also drops that section heading and the
    app says so.

    Args:
        ctx: The scene context.

    Side Effects:
        Clears the heading in the Snapshot, then undoes it, and records the
        image as ``ctx.captured``.

    """
    card = focus_card(ctx)
    with undone_afterwards(ctx):
        capture_modal(ctx, cast("Any", card)._on_clear_heading_clicked)


@scene("sentence_card")
def sentence_card(ctx: SceneContext) -> QRect:
    """
    Capture the located sentence card with its notes.

    Args:
        ctx: The scene context; its location must name a sentence.

    Returns:
        The visible part of the card.

    """
    return visible_card(ctx, focus_card(ctx))
