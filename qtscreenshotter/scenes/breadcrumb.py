"""Scenes that capture the breadcrumb in the main toolbar (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from qtscreenshotter.scenes import scene

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

    from qtscreenshotter.worker.context import SceneContext


def _toolbar(ctx: SceneContext) -> Any:
    """
    Return the main window's header toolbar.

    Args:
        ctx: The scene context.

    Returns:
        The toolbar.

    """
    return cast("Any", ctx.window).header_toolbar


@scene("breadcrumb_toolbar")
def breadcrumb_toolbar(ctx: SceneContext) -> QRect:
    """
    Capture the header toolbar as the project is, with no chapters added.

    Args:
        ctx: The scene context; the project should have one chapter, so the
            Chapter segment is hidden.

    Returns:
        The toolbar's global rectangle.

    """
    return ctx.region(_toolbar(ctx))


@scene("breadcrumb_section_menu")
def breadcrumb_section_menu(ctx: SceneContext) -> None:
    """
    Capture the toolbar with the Section drop-down open.

    Args:
        ctx: The scene context.

    Side Effects:
        Opens and closes the menu and records the image as ``ctx.captured``.

    """
    toolbar = _toolbar(ctx)
    button = cast("Any", ctx.window).breadcrumb.section_button

    def rect() -> QRect:
        return ctx.region(toolbar).united(ctx.region(button.menu()))

    ctx.capture_while_open(button.showMenu, rect)
