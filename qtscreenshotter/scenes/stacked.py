"""Scenes whose Shot is several grabs joined into one image (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import (
    CardSceneError,
    focus_sentence_card,
    shot_text,
)
from qtscreenshotter.scenes._stack import join_images
from qtscreenshotter.scenes.full_translation import _capture

if TYPE_CHECKING:
    from PySide6.QtGui import QImage

    from qtscreenshotter.worker.context import SceneContext

#: Pause after a window changes, so it finishes laying out, in milliseconds.
SETTLE_MS = 500
#: Space between the two views of the details dock, in pixels.
DOCK_GAP_PX = 48
#: Sentences whose card headers make up the pill-states image.
PILL_SENTENCES = 3


@scene("full_translation_modes")
def full_translation_modes(ctx: SceneContext) -> None:
    """
    Capture the Full Translation toolbar in each view mode, stacked.

    Args:
        ctx: The scene context.

    Side Effects:
        Switches the window's view mode three times and records the stacked
        image as ``ctx.captured``.

    """
    from oeapp.ui.full_translation.view_mode import ViewMode  # noqa: PLC0415

    grabs: list[QImage] = []

    def prepare(window: Any) -> None:
        for mode in (
            ViewMode.OLD_ENGLISH,
            ViewMode.SIDE_BY_SIDE,
            ViewMode.MODERN_ENGLISH,
        ):
            window.set_view_mode(mode)
            ctx.pump.settle(SETTLE_MS)
            grabs.append(ctx.grabber.grab(ctx.region(window.toolbar)))

    _capture(ctx, prepare, region=lambda window: ctx.region(window.toolbar))
    ctx.captured = join_images(grabs)


@scene("full_translation_details_dock")
def full_translation_details_dock(ctx: SceneContext) -> None:
    """
    Capture the Word details dock docked beside the text, then detached.

    Args:
        ctx: The scene context; ``text.token`` names a token of the located
            sentence.

    Raises:
        CardSceneError: If the located sentence has no such token.

    Side Effects:
        Selects the token, floats the dock and records the two views side by
        side as ``ctx.captured``.

    """
    surface = shot_text(ctx, "token")
    sentence = next(
        s for s in ctx.location.project.sentences if s.id == ctx.location.sentence_id
    )
    token = next((t for t in sentence.tokens if t.surface == surface), None)
    if token is None:
        msg = f"The located sentence has no token {surface!r}"
        raise CardSceneError(msg)
    grabs: list[QImage] = []

    def prepare(window: Any) -> None:
        window.details_dock.show()
        window._on_token_selected(token)
        ctx.pump.settle(SETTLE_MS)
        grabs.append(ctx.grabber.grab(window.frameGeometry()))
        window.details_dock.setFloating(True)
        ctx.pump.settle(SETTLE_MS)
        grabs.append(ctx.grabber.grab(window.details_dock.frameGeometry()))

    _capture(ctx, prepare, region=lambda window: window.frameGeometry())
    ctx.captured = join_images(grabs, vertical=False, gap_px=DOCK_GAP_PX)


@scene("mark_as_pill_states")
def mark_as_pill_states(ctx: SceneContext) -> None:
    """
    Capture the headers of the project's first three cards, stacked.

    In The Institutes of Polity these show the pills Chapter heading, Section
    heading and Mark as.

    Args:
        ctx: The scene context.

    Side Effects:
        Selects each of the three cards and records the stacked image as
        ``ctx.captured``.

    """
    sentences = sorted(ctx.location.project.sentences, key=lambda s: s.display_order)
    grabs: list[QImage] = []
    for sentence in sentences[:PILL_SENTENCES]:
        card = focus_sentence_card(ctx, sentence.id)
        grabs.append(ctx.grabber.grab(ctx.region(card.header)))
    ctx.captured = join_images(grabs)
