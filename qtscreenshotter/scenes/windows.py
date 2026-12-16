"""Scenes that capture a whole window (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._structure import CHAPTERS_FOR_NAVIGATION, ensure_chapters

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

    from qtscreenshotter.worker.context import SceneContext


@scene("main_window")
def main_window(ctx: SceneContext) -> QRect:
    """
    Capture the main window's client area at the located project.

    Args:
        ctx: The scene context.

    Returns:
        The main window's global client rectangle (its declared size).

    """
    return ctx.region(ctx.window)


@scene("main_toolbar")
def main_toolbar(ctx: SceneContext) -> QRect:
    """
    Capture the header toolbar of a project with several chapters.

    Args:
        ctx: The scene context.

    Returns:
        The header toolbar's global rectangle.

    Side Effects:
        Splits chapters in the Snapshot until the project has three, so the
        breadcrumb shows its Chapter segment.

    """
    ensure_chapters(ctx, CHAPTERS_FOR_NAVIGATION)
    return ctx.region(cast("Any", ctx.window).header_toolbar)
