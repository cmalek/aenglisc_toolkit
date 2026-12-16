"""Scenes that capture a modal dialog (ADR 0036, D3)."""

from __future__ import annotations

import getpass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from PySide6.QtWidgets import QLineEdit, QTableWidget, QTextEdit

from qtscreenshotter.scenes import scene
from qtscreenshotter.scenes._cards import CardSceneError, focus_card, visible_card

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget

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


def _window(ctx: SceneContext) -> Any:
    """
    Return the main window, typed loosely for its many attributes.

    Args:
        ctx: The scene context.

    Returns:
        The window.

    """
    return cast("Any", ctx.window)


#: Stand-in shown where a dialog would display the person's name or login.
PLACEHOLDER_NAME = "Translator Name"

#: Pause after preparing a dialog before grabbing it, in milliseconds.
PREPARE_SETTLE_MS = 150


def mask_names(dialog: QWidget, names: list[str]) -> None:
    """
    Replace personal names in a dialog's text fields with a placeholder.

    Documentation images are published, so a name or login that the app fills
    in from the machine or the project must not appear in them.

    Args:
        dialog: The open dialog.
        names: Strings to replace; empty ones are ignored.

    Side Effects:
        Changes the text of matching line and text edits in the dialog.

    """
    wanted = {name for name in names if name}
    for edit in dialog.findChildren(QLineEdit):
        if edit.text().strip() in wanted:
            edit.setText(PLACEHOLDER_NAME)
    for text_edit in dialog.findChildren(QTextEdit):
        if text_edit.toPlainText().strip() in wanted:
            text_edit.setPlainText(PLACEHOLDER_NAME)


def capture_modal(
    ctx: SceneContext,
    opener: Callable[[], object],
    *,
    prepare: Callable[[QWidget], None] | None = None,
) -> None:
    """
    Run ``opener``, which blocks in a modal dialog, and capture the dialog.

    The grab covers the dialog's frame, so the title bar and rounded corners
    are part of the image.

    Args:
        ctx: The scene context.
        opener: Opens the dialog and blocks in its ``exec()``.

    Keyword Args:
        prepare: Adjusts the open dialog (select a row, mask a name) before
            the grab.

    Raises:
        CardSceneError: If no dialog is open when the grab is due.

    Side Effects:
        Opens and closes the dialog and records the image as ``ctx.captured``.

    """

    def rect() -> QRect:
        dialog = ctx.closer.active()
        if dialog is None:
            msg = "No dialog was open when the capture was due"
            raise CardSceneError(msg)
        if prepare is not None:
            prepare(dialog)
            ctx.pump.settle(PREPARE_SETTLE_MS)
        return dialog.frameGeometry()

    def run() -> None:
        opener()

    ctx.capture_while_open(run, rect)


def capture_window(ctx: SceneContext, show: Callable[[], QWidget]) -> None:
    """
    Show a non-modal window and capture it, frame included.

    Args:
        ctx: The scene context.
        show: Opens the window and returns it.

    Side Effects:
        Opens and closes the window and records the image as ``ctx.captured``.

    """
    shown: list[QWidget] = []

    def open_window() -> QWidget:
        shown.append(show())
        return shown[0]

    # The lambda defers the lookup: ``shown`` is filled when the window opens.
    ctx.capture_visible(open_window, lambda: shown[0].frameGeometry())  # noqa: PLW0108


@scene("open_project_dialog")
def open_project_dialog(ctx: SceneContext) -> None:
    """
    Capture the Open Project dialog.

    Args:
        ctx: The scene context.

    """
    capture_modal(ctx, _window(ctx).main_menu.file_menu_obj._show_open_project_dialog)


@scene("new_project_dialog")
def new_project_dialog(ctx: SceneContext) -> None:
    """
    Capture the New Project dialog.

    Args:
        ctx: The scene context.

    """
    capture_modal(
        ctx,
        _window(ctx).main_menu.file_menu_obj._show_new_project_dialog,
        prepare=lambda dialog: mask_names(dialog, [getpass.getuser()]),
    )


@scene("edit_project_dialog")
def edit_project_dialog(ctx: SceneContext) -> None:
    """
    Capture the Edit Project dialog for the located project.

    Args:
        ctx: The scene context.

    """
    translator = ctx.location.project.translator or ""
    capture_modal(
        ctx,
        _window(ctx).action_service.edit_project,
        prepare=lambda dialog: mask_names(dialog, [translator]),
    )


@scene("backups_dialog")
def backups_dialog(ctx: SceneContext) -> None:
    """
    Capture the Backups dialog.

    Args:
        ctx: The scene context.

    """
    capture_modal(ctx, _window(ctx).show_backups_dialog)


@scene("restore_dialog")
def restore_dialog(ctx: SceneContext) -> None:
    """
    Capture the Restore dialog with the first backup selected.

    Args:
        ctx: The scene context.

    """

    def select_first(dialog: QWidget) -> None:
        table = dialog.findChild(QTableWidget)
        if table is not None:
            table.selectRow(0)

    capture_modal(ctx, _window(ctx).show_restore_dialog, prepare=select_first)


@scene("settings_dialog")
def settings_dialog(ctx: SceneContext) -> None:
    """
    Capture the Settings dialog.

    Args:
        ctx: The scene context.

    """
    capture_modal(ctx, _window(ctx).show_settings_dialog)


@scene("pos_presets_dialog")
def pos_presets_dialog(ctx: SceneContext) -> None:
    """
    Capture the annotation presets management dialog.

    Args:
        ctx: The scene context.

    """
    capture_modal(ctx, _window(ctx).main_menu.tools_menu._show_pos_presets_dialog)


#: Sample log rows: (minutes ago, level, event, logger, extra fields).
_SAMPLE_LOGS: tuple[tuple[int, str, str, str, dict[str, str]], ...] = (
    (42, "info", "autosave.saved", "oeapp.services.autosave", {"project_id": "16"}),
    (38, "info", "backup.success", "oeapp.services.backup", {"kind": "scheduled"}),
    (31, "warning", "backup.cleanup.failed", "oeapp.services.backup", {"kept": "10"}),
    (27, "info", "autosave.saved", "oeapp.services.autosave", {"project_id": "16"}),
    (12, "error", "migration.restore.failed", "oeapp.db", {"revision": "head"}),
    (6, "info", "autosave.saved", "oeapp.services.autosave", {"project_id": "16"}),
)


def sample_log_records() -> list[dict[str, str]]:
    """
    Build the sample rows the View Logs Shot shows.

    Returns:
        Log records with timestamps counted back from now.

    """
    now = datetime.now(tz=UTC)
    return [
        {
            "timestamp": (now - timedelta(minutes=ago)).isoformat(),
            "level": level,
            "event": event,
            "logger": logger,
            **fields,
        }
        for ago, level, event, logger, fields in _SAMPLE_LOGS
    ]


@scene("log_viewer")
def log_viewer(ctx: SceneContext) -> None:
    """
    Capture the View Logs window.

    Args:
        ctx: The scene context.

    """
    view_menu = _window(ctx).main_menu.view_menu_obj

    def show() -> QWidget:
        view_menu._show_log_viewer()
        viewer = cast("Any", view_menu._log_viewer)
        # A fresh Snapshot has no log file to show, and a real one holds the
        # person's paths, so the window gets sample rows with the app's own
        # event names. Live is turned off so a poll does not replace them.
        viewer.live_btn.setChecked(False)
        viewer.model.set_logs(sample_log_records())
        return cast("QWidget", viewer)

    capture_window(ctx, show)


@scene("help_center")
def help_center(ctx: SceneContext) -> None:
    """
    Capture the Help Center window.

    Args:
        ctx: The scene context.

    """
    window = _window(ctx)

    def show() -> QWidget:
        window.show_help()
        return cast("QWidget", window._help_dialog)

    capture_window(ctx, show)
