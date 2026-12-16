"""Shared helpers for scenes that work on the located sentence card."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import Qt

if TYPE_CHECKING:
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.worker.context import SceneContext

#: Pause after selecting and scrolling to a card, in milliseconds.
CARD_SETTLE_MS = 200


class CardSceneError(RuntimeError):
    """Raised when the located sentence has no card or the wrong role."""


def focus_card(ctx: SceneContext) -> Any:
    """
    Select the located sentence's card and scroll it into view.

    Args:
        ctx: The scene context; its location must name a sentence.

    Returns:
        The ``SentenceCard`` of the located sentence.

    Raises:
        CardSceneError: If the location names no sentence or its card is
            not loaded.

    Side Effects:
        Scrolls the main column, focuses and selects the card and runs the
        event loop.

    """
    location = ctx.location
    if location.sentence_id is None:
        msg = "The Shot's locator names no sentence"
        raise CardSceneError(msg)
    return focus_sentence_card(ctx, location.sentence_id)


def focus_sentence_card(ctx: SceneContext, sentence_id: int) -> Any:
    """
    Select the card of any sentence and scroll it into view.

    Args:
        ctx: The scene context.
        sentence_id: The sentence's id.

    Returns:
        The ``SentenceCard`` of that sentence.

    Raises:
        CardSceneError: If the sentence's card is not loaded.

    Side Effects:
        Scrolls the main column, focuses and selects the card and runs the
        event loop.

    """
    window = cast("Any", ctx.window)
    card = window.project_ui.find_sentence_card(sentence_id)
    if card is None:
        msg = f"No sentence card is loaded for sentence id {sentence_id}"
        raise CardSceneError(msg)
    window.ensure_visible(card)
    # Focus the card the way a click does: the app's SelectionTracker selects
    # the owning card on a (non-popup, non-window-activation) focus-in, which
    # shows the header's pill. Selecting directly covers a refused focus.
    card.oe_text_edit.setFocus(Qt.FocusReason.MouseFocusReason)
    ctx.pump.wait_idle()
    window.project_ui.selection.select(card)
    ctx.pump.wait_idle()
    # Selecting shows the header pills, which can grow the card; scroll again.
    window.ensure_visible(card)
    ctx.pump.wait_idle()
    ctx.pump.settle(CARD_SETTLE_MS)
    return card


def visible_card(ctx: SceneContext, card: QWidget) -> QRect:
    """
    Return the part of a card the main column's viewport shows, globally.

    Args:
        ctx: The scene context.
        card: The sentence card.

    Returns:
        The card's global rectangle clipped to the scroll viewport.

    """
    viewport = cast("Any", ctx.window).main_column.viewport()
    return ctx.region(card).intersected(ctx.region(viewport))


def token_named(card: Any, surface: str) -> Any:
    """
    Return the card's sentence token with the given surface form.

    Args:
        card: The sentence card.
        surface: The token's surface text.

    Returns:
        The token.

    Raises:
        CardSceneError: If the sentence has no such token.

    """
    for token in card.sentence.tokens:
        if token.surface == surface:
            return token
    msg = f"The located sentence has no token {surface!r}"
    raise CardSceneError(msg)


def shot_text(ctx: SceneContext, key: str) -> str:
    """
    Return a required entry of the Shot's ``text`` table.

    Args:
        ctx: The scene context.
        key: The entry's name.

    Returns:
        The entry's value.

    Raises:
        CardSceneError: If the Shot does not provide it.

    """
    try:
        return ctx.text[key]
    except KeyError:
        msg = f"The Shot's text table has no {key!r} entry"
        raise CardSceneError(msg) from None
