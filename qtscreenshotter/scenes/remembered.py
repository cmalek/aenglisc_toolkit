"""Scenes for remembered annotations and annotation presets (ADR 0036, D3)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast

from oeapp.commands.undo_command import undo_step
from oeapp.db import get_runtime_session
from oeapp.models.remembered_annotation import RememberedAnnotation
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QListWidget, QPushButton, QTabWidget

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import (
    CardSceneError,
    focus_card,
    shot_text,
    token_named,
)
from qtscreenshotter.scenes.annotation import choose_pos
from qtscreenshotter.scenes.dialogs import DIALOG_MARGIN, capture_modal
from qtscreenshotter.scenes.menus import capture_menu

if TYPE_CHECKING:
    from collections.abc import Iterator

    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget

    from qtscreenshotter.worker.context import SceneContext

#: Pause after a nested popup opens, so it finishes drawing, in milliseconds.
NESTED_SETTLE_MS = 250
#: Space between the Annotate dialog and the save window, in points.
SAVE_WINDOW_GAP = 16


def _window(ctx: SceneContext) -> Any:
    """
    Return the main window, typed loosely for its many attributes.

    Args:
        ctx: The scene context.

    Returns:
        The window.

    """
    return cast("Any", ctx.window)


@contextmanager
def undone_afterwards(ctx: SceneContext) -> Iterator[None]:
    """
    Undo whatever commands the block pushes, so later Shots see the same project.

    Every Shot of a run shares one Snapshot and one undo stack, so a scene that
    applies annotations must put them back.

    Args:
        ctx: The scene context.

    Yields:
        Nothing; the block runs at the yield.

    Side Effects:
        Undoes and clears the commands pushed inside the block, then reloads
        the project view at the located sentence.

    """
    window = _window(ctx)
    stack = window.app_context.undo_stack
    before = stack.count()
    try:
        yield
    finally:
        pushed = stack.count() - before
        if pushed > 0:
            for _ in range(pushed):
                undo_step(stack)
            stack.clear()
            window.reload_project(sentence_id=ctx.location.sentence_id)
            ctx.pump.wait_idle()


@scene("remembered_dialog_global")
def remembered_dialog_global(ctx: SceneContext) -> None:
    """
    Capture the Global Remembered Annotations dialog from the Tools menu.

    Args:
        ctx: The scene context.

    """
    tools = _window(ctx).main_menu.tools_menu
    capture_modal(ctx, tools._show_global_remembered_annotations_dialog)


@scene("remembered_dialog_project")
def remembered_dialog_project(ctx: SceneContext) -> None:
    """
    Capture the Project Remembered Annotations dialog.

    When ``text.pos`` holds a part-of-speech letter the filter menu is set to
    it, and ``text.filter`` fills the search field.

    Args:
        ctx: The scene context.

    """
    tools = _window(ctx).main_menu.tools_menu

    def prepare(dialog: QWidget) -> None:
        modal = cast("Any", dialog)
        pos = ctx.text.get("pos")
        if pos:
            modal.filter_bar.pos_actions[pos].trigger()
        text = ctx.text.get("filter")
        if text:
            modal.filter_edit.setText(text)

    opener = tools._show_project_remembered_annotations_dialog
    capture_modal(ctx, opener, prepare=prepare)


@scene("apply_remembered_menu")
def apply_remembered_menu(ctx: SceneContext) -> None:
    """
    Capture the Tools menu, which holds Apply Remembered Annotations.

    Args:
        ctx: The scene context.

    """
    capture_menu(ctx, _window(ctx).main_menu.tools_menu.tools_menu)


@scene("apply_remembered_result")
def apply_remembered_result(ctx: SceneContext) -> None:
    """
    Run Apply Remembered Annotations and capture the summary dialog.

    Args:
        ctx: The scene context.

    Side Effects:
        Applies the annotations to the Snapshot, then undoes them.

    """
    with undone_afterwards(ctx):
        capture_modal(ctx, _window(ctx).action_service.apply_remembered_annotations)


def _propagating_token(ctx: SceneContext) -> Any:
    """
    Find a token in the project whose annotation Propagate would copy somewhere.

    Args:
        ctx: The scene context.

    Returns:
        The first token with at least one matching word elsewhere.

    Raises:
        CardSceneError: If no token in the project has a match.

    """
    from oeapp.services.annotation_propagation import (  # noqa: PLC0415
        AnnotationPropagationService,
    )

    project_id = ctx.location.project.id
    service = AnnotationPropagationService()
    for sentence in ctx.location.project.sentences:
        for token in sentence.tokens:
            if token.annotation is None:
                continue
            if service.plan_surface_propagation(project_id, token).updated_count > 0:
                return token
    msg = "No token in the project has a word that Propagate would update"
    raise CardSceneError(msg)


@scene("propagate_result_dialog")
def propagate_result_dialog(ctx: SceneContext) -> None:
    """
    Run Propagate annotation and capture the summary dialog.

    The scene picks the first token in the project whose annotation would
    reach other words, so the dialog reports a real count.

    Args:
        ctx: The scene context.

    Side Effects:
        Propagates the annotation in the Snapshot, then undoes it.

    """
    token = _propagating_token(ctx)
    actions = _window(ctx).action_service
    with undone_afterwards(ctx):
        capture_modal(ctx, lambda: actions.propagate_token_annotation(token))


@scene("remember_mode_dialog")
def remember_mode_dialog(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog in Remember mode for a global entry.

    Args:
        ctx: The scene context; ``text.token`` names the remembered spelling.

    Raises:
        CardSceneError: If no global entry has that spelling.

    """
    from oeapp.ui.dialogs.annotation_modal import AnnotationModal  # noqa: PLC0415

    spelling = shot_text(ctx, "token")
    entry = RememberedAnnotation.get_for_scope(
        spelling, None, session=get_runtime_session()
    )
    if entry is None:
        msg = f"No global remembered annotation for {spelling!r}"
        raise CardSceneError(msg)
    modal = AnnotationModal(remembered_annotation=entry, parent=_window(ctx))
    capture_modal(ctx, modal.exec)


def _show_preset_menu(ctx: SceneContext, dialog: QWidget) -> QRect:
    """
    Open the Apply preset menu inside the Annotate dialog and cover both.

    Args:
        ctx: The scene context.
        dialog: The open Annotate dialog.

    Returns:
        The rectangle covering the dialog and the menu.

    """
    choose_pos(dialog, ctx)
    modal = cast("Any", dialog)
    button = cast("QPushButton", modal.apply_preset_button)
    modal.preset_menu.popup(button.mapToGlobal(QPoint(0, button.height())))
    ctx.pump.settle(NESTED_SETTLE_MS)
    frame = dialog.frameGeometry().adjusted(
        -DIALOG_MARGIN, -DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN
    )
    return frame.united(ctx.region(modal.preset_menu))


@scene("apply_preset_menu")
def apply_preset_menu(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog with the Apply preset menu open.

    Args:
        ctx: The scene context; ``text`` names the ``token`` and its ``pos``.

    """
    card = focus_card(ctx)
    token = token_named(card, shot_text(ctx, "token"))

    def rect() -> QRect:
        dialog = ctx.closer.active()
        if dialog is None:
            msg = "No dialog was open when the capture was due"
            raise CardSceneError(msg)
        return _show_preset_menu(ctx, dialog)

    ctx.capture_while_open(lambda: card.controller.open_token_modal(token), rect)


@scene("presets_manage_edit")
def presets_manage_edit(ctx: SceneContext) -> None:
    """
    Capture the POS Presets window with a preset chosen and Edit clicked.

    Args:
        ctx: The scene context; ``text.pos`` is the tab's part-of-speech name
            and ``text.preset`` the preset's name.

    Raises:
        CardSceneError: If the tab or preset is missing.

    """
    tools = _window(ctx).main_menu.tools_menu
    tab_name = shot_text(ctx, "pos")
    preset = shot_text(ctx, "preset")

    def prepare(dialog: QWidget) -> None:
        modal = cast("Any", dialog)
        tabs = cast("QTabWidget", modal.tab_widget)
        names = [tabs.tabText(i) for i in range(tabs.count())]
        if tab_name not in names:
            msg = f"No preset tab {tab_name!r}; tabs are {names}"
            raise CardSceneError(msg)
        tabs.setCurrentIndex(names.index(tab_name))
        page = tabs.currentWidget()
        presets = page.findChildren(QListWidget)[0]
        matches = presets.findItems(preset, Qt.MatchFlag.MatchExactly)
        if not matches:
            msg = f"No preset {preset!r} on the {tab_name} tab"
            raise CardSceneError(msg)
        presets.setCurrentItem(matches[0])
        edit = next(b for b in page.findChildren(QPushButton) if b.text() == "Edit")
        edit.click()

    capture_modal(ctx, tools._show_pos_presets_dialog, prepare=prepare)


@scene("save_as_preset_dialog")
def save_as_preset_dialog(ctx: SceneContext) -> None:
    """
    Capture the Annotate dialog and the POS Presets save window beside it.

    The button opens its window with ``exec()``, which would block the
    capture, so the same window is built with the same arguments and shown
    without blocking.

    Args:
        ctx: The scene context; ``text`` names the ``token`` and its ``pos``.

    Side Effects:
        Opens and closes both windows and records the image as
        ``ctx.captured``.

    """
    from oeapp.ui.dialogs.annotation_preset_management import (  # noqa: PLC0415
        AnnotationPresetManagementDialog,
    )

    card = focus_card(ctx)
    token = token_named(card, shot_text(ctx, "token"))
    saved: list[Any] = []

    def rect() -> QRect:
        dialog = ctx.closer.active()
        if dialog is None:
            msg = "No dialog was open when the capture was due"
            raise CardSceneError(msg)
        choose_pos(dialog, ctx)
        modal = cast("Any", dialog)
        window = _window(ctx)
        save = AnnotationPresetManagementDialog(
            save_mode=True,
            initial_pos=modal._chosen_pos(),
            initial_field_values=modal.part_of_speech_manager.extract_values(),
            parent=window,
        )
        saved.append(save)
        # Centred on the window, the pair would run past the screen's edge.
        dialog.move(window.frameGeometry().left() + SAVE_WINDOW_GAP, dialog.y())
        frame = dialog.frameGeometry()
        save.move(frame.right() + SAVE_WINDOW_GAP, frame.top())
        save.show()
        ctx.pump.settle(NESTED_SETTLE_MS)
        margin = DIALOG_MARGIN
        return frame.united(save.frameGeometry()).adjusted(
            -margin, -margin, margin, margin
        )

    try:
        ctx.capture_while_open(lambda: card.controller.open_token_modal(token), rect)
    finally:
        for window in saved:
            window.close()
