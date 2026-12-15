"""Scenes that capture a whole window (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from qtscreenshotter.scenes import scene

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
