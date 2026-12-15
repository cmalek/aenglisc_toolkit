"""Scenes that capture a modal dialog (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, focus_card, visible_card

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

    from qtscreenshotter.worker.context import SceneContext

#: Points of background kept around the dialog's frame.
DIALOG_MARGIN = 12


@scene("refused_move_warning")
def refused_move_warning(ctx: SceneContext) -> None:
    """
    Run Add Sentence -> Before on a chapter heading and capture the warning.

    The command refuses (a chapter heading must stay first), so nothing is
    added; the scene checks the role first so it never adds a sentence.

    Args:
        ctx: The scene context; its location must name a chapter heading.

    Raises:
        CardSceneError: If the located sentence is not a chapter heading.

    Side Effects:
        Selects the card, opens and closes the warning and records the image
        as ``ctx.captured``.

    """
    from oeapp.ui.sentence_actions import SentenceAction  # noqa: PLC0415

    card = focus_card(ctx)
    role = card.sentence.heading_role
    if role != "chapter":
        msg = (
            "refused_move_warning needs a chapter-heading sentence; the located "
            f"sentence's heading role is {role!r}"
        )
        raise CardSceneError(msg)

    def rect() -> QRect:
        dialog = ctx.closer.active()
        area = visible_card(ctx, card)
        if dialog is None:
            return area
        # The frame (title bar, rounded corners) is part of the dialog's look.
        frame = dialog.frameGeometry().adjusted(
            -DIALOG_MARGIN, -DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN
        )
        return area.united(frame)

    ctx.capture_while_open(lambda: card.perform_action(SentenceAction.ADD_BEFORE), rect)
