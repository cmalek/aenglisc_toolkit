"""Shared helpers for scenes that need a project with more structure."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast

from oeapp.commands.hierarchy import SplitChapterCommand
from oeapp.commands.undo_command import undo_step
from oeapp.db import get_runtime_session
from oeapp.models.chapter import Chapter
from oeapp.models.section import Section

if TYPE_CHECKING:
    from collections.abc import Iterator

    from qtscreenshotter.worker.context import SceneContext


#: Chapters the toolbar and Go menu Shots need, so every breadcrumb part shows.
CHAPTERS_FOR_NAVIGATION = 3


class StructureSceneError(RuntimeError):
    """Raised when a project cannot be given the structure a scene needs."""


def ensure_chapters(ctx: SceneContext, count: int) -> int:
    """
    Split the project's chapters until it has at least ``count``.

    Each step splits the last chapter that has two or more sections, at the
    section nearest its middle that the app accepts. The app refuses a split
    whose new chapter would open with a heading that cannot open a chapter, so
    candidates are tried outward from the middle. The first chapter, where
    Shots usually locate their sentence, keeps its leading sections. Only the
    Snapshot is changed; the worker never touches the live database.

    Args:
        ctx: The scene context; its location names the project.
        count: The number of chapters the project must have.

    Returns:
        How many splits were made, so a caller can undo exactly those.

    Raises:
        StructureSceneError: If no accepted split exists, so the project cannot
            reach ``count`` chapters.

    Side Effects:
        Runs :class:`SplitChapterCommand` on the window's undo stack and
        reloads the project view at the located sentence.

    """
    window = cast("Any", ctx.window)
    project_id = ctx.location.project.id
    session = get_runtime_session()
    splits = 0
    while len(Chapter.list(project_id=project_id, session=session)) < count:
        if not _split_once(window, project_id, session):
            msg = (
                f"Project {ctx.location.project.name!r} cannot be split into "
                f"{count} chapters: no section can open a new chapter"
            )
            raise StructureSceneError(msg)
        splits += 1
    if splits:
        window.reload_project(sentence_id=ctx.location.sentence_id)
        ctx.pump.wait_idle()
    return splits


@contextmanager
def split_into_chapters(ctx: SceneContext, count: int) -> Iterator[None]:
    """
    Give the project ``count`` chapters for the block, then put it back.

    Every Shot of a run shares one Snapshot and one undo stack, so a scene that
    leaves its splits behind changes later images (the Edit menu would read
    "Undo Split chapter"). The splits are undone on the way out and the undo
    stack is cleared, which drops the Redo entry the undo leaves.

    Args:
        ctx: The scene context; its location names the project.
        count: The number of chapters the project must have in the block.

    Yields:
        Nothing; the project has ``count`` chapters inside the block.

    Side Effects:
        See :func:`ensure_chapters`; on exit undoes those splits and reloads
        the project view.

    """
    splits = ensure_chapters(ctx, count)
    try:
        yield
    finally:
        window = cast("Any", ctx.window)
        stack = window.app_context.undo_stack
        for _ in range(splits):
            undo_step(stack)
        if splits:
            # An undone command stays on the stack as a Redo entry.
            stack.clear()
            window.reload_project(sentence_id=ctx.location.sentence_id)
            ctx.pump.wait_idle()


def _split_once(window: Any, project_id: int, session: Any) -> bool:
    """
    Split the last splittable chapter at the first section the app accepts.

    Args:
        window: The main window.
        project_id: The project's id.
        session: The runtime session.

    Returns:
        ``True`` if a chapter was split, ``False`` if every candidate was
        refused or no chapter has two sections.

    """
    chapters = sorted(
        Chapter.list(project_id=project_id, session=session), key=lambda c: c.number
    )
    for chapter in reversed(chapters):
        sections = sorted(
            Section.list(chapter_id=chapter.id, session=session),
            key=lambda s: s.number,
        )
        middle = len(sections) // 2
        # Index 0 cannot be a split point: it would leave the chapter empty.
        candidates = sorted(range(1, len(sections)), key=lambda i: abs(i - middle))
        for index in candidates:
            command = SplitChapterCommand(section_id=sections[index].id)
            if window.app_context.push_command(command):
                return True
    return False
