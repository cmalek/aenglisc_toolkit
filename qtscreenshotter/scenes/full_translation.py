"""Scenes that capture the Full Translation window (ADR 0036, D3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, shot_text
from qtscreenshotter.scenes.dialogs import PLACEHOLDER_NAME

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.worker.context import SceneContext

#: How long to wait for the window to show, in milliseconds.
OPEN_TIMEOUT_MS = 5000
#: Pause after search text is typed, so the debounce fires and hits paint.
SEARCH_SETTLE_MS = 700


def _capture(
    ctx: SceneContext,
    prepare: Callable[[Any], None] | None = None,
    *,
    target: Callable[[Any], QWidget] | None = None,
    region: Callable[[Any], QRect] | None = None,
) -> None:
    """
    Open the Full Translation window, prepare it and capture a window.

    Args:
        ctx: The scene context.

    Keyword Args:
        prepare: Adjusts the open window (type a search, expand Notes).
        target: Returns the window to grab, such as the Project info dialog
            opened from it. The Full Translation window itself by default.
        region: Returns the rectangle to grab for the window, such as its
            toolbar. The window's whole frame by default.

    Raises:
        CardSceneError: If the window does not open.

    Side Effects:
        Opens and closes the window and anything opened from it, and records
        the image as ``ctx.captured``.

    """
    menu = cast("Any", ctx.window).main_menu.view_menu_obj
    opened: list[Any] = []
    shown: list[QWidget] = []

    def show() -> QWidget:
        menu._show_full_translation()
        window = menu._full_window
        opened.append(window)
        if not ctx.pump.wait_until(window.isVisible, OPEN_TIMEOUT_MS):
            msg = "The Full Translation window did not open"
            raise CardSceneError(msg)
        ctx.pump.wait_idle()
        if prepare is not None:
            prepare(window)
        shown.append(target(window) if target is not None else window)
        return shown[0]

    def crop(widget: QWidget) -> QRect:
        return region(widget) if region is not None else widget.frameGeometry()

    # The header and Project info read the translator from the project, so the
    # name is swapped there (in the Snapshot only) and put back afterwards.
    project = ctx.location.project
    translator = project.translator
    project.translator = PLACEHOLDER_NAME
    try:
        # The lambda defers the lookup: ``shown`` is filled when the window opens.
        ctx.capture_visible(show, lambda: crop(shown[0]))
    finally:
        for window in opened:
            window.close()
        project.translator = translator


@scene("full_translation_window")
def full_translation_window(ctx: SceneContext) -> None:
    """
    Capture the Full Translation window on the located project.

    Args:
        ctx: The scene context.

    """
    _capture(ctx)


@scene("full_translation_search")
def full_translation_search(ctx: SceneContext) -> None:
    """
    Capture the Full Translation window with a search typed and the second match shown.

    Args:
        ctx: The scene context; ``text.query`` is the search text.

    """
    query = shot_text(ctx, "query")

    def prepare(window: Any) -> None:
        window.toolbar.search_input.setText(query)
        ctx.pump.settle(SEARCH_SETTLE_MS)
        window._on_step(1)
        ctx.pump.settle(SEARCH_SETTLE_MS)

    _capture(ctx, prepare)


@scene("full_translation_notes")
def full_translation_notes(ctx: SceneContext) -> None:
    """
    Capture the Full Translation window with the Notes section open and a note chosen.

    Args:
        ctx: The scene context; ``text.note`` is the note number to select.

    """
    number = int(shot_text(ctx, "note"))

    def prepare(window: Any) -> None:
        window.notes_section.set_expanded(True)
        ctx.pump.settle(SEARCH_SETTLE_MS)
        window._on_note_row_clicked(number)
        ctx.pump.settle(SEARCH_SETTLE_MS)

    _capture(ctx, prepare)


@scene("project_info_dialog")
def project_info_dialog(ctx: SceneContext) -> None:
    """
    Capture the Project info dialog opened from the Full Translation window.

    Args:
        ctx: The scene context.

    """

    def prepare(window: Any) -> None:
        window._show_project_info()
        ctx.pump.wait_idle()

    _capture(ctx, prepare, target=lambda window: window.project_info_dialog)


@scene("full_translation_toolbar")
def full_translation_toolbar(ctx: SceneContext) -> None:
    """
    Capture the Full Translation toolbar alone.

    Args:
        ctx: The scene context.

    """
    _capture(ctx, region=lambda window: ctx.region(window.toolbar))
