"""Scenes that capture the Annotate dialog (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from PySide6.QtWidgets import QScrollArea

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import focus_card, shot_text, token_named
from qtscreenshotter.scenes.dialogs import capture_modal

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.worker.context import SceneContext

#: Confidence the review scene sets, in percent, so the slider is mid-range.
REVIEW_CONFIDENCE = 60


def _choose_pos(dialog: QWidget, ctx: SceneContext) -> None:
    """
    Pick the part of speech the Shot asks for, if it names one.

    Args:
        dialog: The open Annotate dialog.
        ctx: The scene context.

    Side Effects:
        Sets the dialog's part-of-speech combo, which builds its form.

    """
    pos = ctx.text.get("pos")
    if pos:
        cast("Any", dialog).pos_combo.setCurrentText(pos)


def _open_token_dialog(ctx: SceneContext, *, review: bool) -> None:
    """
    Open the Annotate dialog on the Shot's token and capture it.

    Args:
        ctx: The scene context; ``text`` names the ``token`` and optional ``pos``.

    Keyword Args:
        review: Scroll to Meaning and Review and fill in the review controls.

    Side Effects:
        Selects the card, opens and closes the dialog and records the image as
        ``ctx.captured``.

    """
    card = focus_card(ctx)
    token = token_named(card, shot_text(ctx, "token"))

    def prepare(dialog: QWidget) -> None:
        _choose_pos(dialog, ctx)
        if review:
            modal = cast("Any", dialog)
            modal.confidence_slider.setValue(REVIEW_CONFIDENCE)
            modal.todo_check.setChecked(True)
            bar = cast("QScrollArea", dialog.findChild(QScrollArea)).verticalScrollBar()
            bar.setValue(bar.maximum())

    capture_modal(ctx, lambda: card.controller.open_token_modal(token), prepare=prepare)


@scene("annotate_dialog")
def annotate_dialog(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog on a token, with its part of speech chosen.

    Args:
        ctx: The scene context; ``text`` names the ``token`` and ``pos``.

    """
    _open_token_dialog(ctx, review=False)


@scene("annotate_dialog_review")
def annotate_dialog_review(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog scrolled to Meaning and Review.

    The confidence slider is set to 60% and TODO is ticked, so the review
    controls show a state.

    Args:
        ctx: The scene context; ``text`` names the ``token`` and ``pos``.

    """
    _open_token_dialog(ctx, review=True)


@scene("annotate_dialog_idiom")
def annotate_dialog_idiom(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog for an idiom over two of the card's tokens.

    Args:
        ctx: The scene context; ``text`` names the ``start`` and ``end``
            tokens.

    Side Effects:
        Selects the card, opens and closes the dialog and records the image as
        ``ctx.captured``.

    """
    card = focus_card(ctx)
    start = token_named(card, shot_text(ctx, "start"))
    end = token_named(card, shot_text(ctx, "end"))
    capture_modal(
        ctx,
        lambda: card.controller.open_new_idiom_modal(
            start.order_index, end.order_index
        ),
    )
