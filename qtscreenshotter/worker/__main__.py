"""
Worker entry point: ``python -m qtscreenshotter.worker`` (ADR 0036, D2, D6).

The worker isolates itself in scratch before any other ``oeapp`` code runs,
so every ``oeapp`` and Qt UI import is inside a function, after
:meth:`~qtscreenshotter.worker.isolation.IsolationGuard.redirect_settings`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from qtscreenshotter.log import configure_logging, get_logger
from qtscreenshotter.scratch import ScratchArea
from qtscreenshotter.shotlist import THEMES, ShotList, ShotListError
from qtscreenshotter.worker.isolation import (
    EXIT_ISOLATION,
    EXIT_NEWER_DB,
    IsolationError,
    IsolationGuard,
    NewerDatabaseError,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from qtscreenshotter.shotlist import Shot

#: PNG resolution in dots per metre for 144 dpi, the docs' retina images.
DOTS_PER_METER_144_DPI = 5669

#: Longest wait for the startup backup before the first Shot, in milliseconds.
STARTUP_QUIET_MS = 30_000


class CaptureWorker:
    """
    Takes the requested window Shots of one theme in the real app.

    Each Shot's outcome is appended to ``results-<theme>.jsonl`` in the
    staged directory as soon as it finishes; one failing Shot never stops
    the others.

    Args:
        scratch: The scratch area the worker runs in.
        shotlist: The Shot List.
        theme: The theme every Shot of this worker uses.
        ids: The Shot ids to take, in order.

    """

    def __init__(
        self, scratch: ScratchArea, shotlist: ShotList, theme: str, ids: Sequence[str]
    ) -> None:
        """
        Store the run's inputs.

        Args:
            scratch: The scratch area the worker runs in.
            shotlist: The Shot List.
            theme: The theme every Shot of this worker uses.
            ids: The Shot ids to take, in order.

        """
        #: The scratch area the worker runs in.
        self.scratch = scratch
        #: The Shot List.
        self.shotlist = shotlist
        #: The theme every Shot of this worker uses.
        self.theme = theme
        #: The Shot ids to take, in order.
        self.ids = list(ids)
        #: Closes unexpected dialogs for the whole run; set by capture_all.
        self.guard: Any = None

    @property
    def results_file(self) -> Path:
        """
        The JSON-lines file each finished Shot is appended to.

        Returns:
            ``<staged>/results-<theme>.jsonl``.

        """
        return self.scratch.staged_dir / f"results-{self.theme}.jsonl"

    def capture_all(self) -> None:
        """
        Build the app, take every Shot and stop the app's background timers.

        Side Effects:
            Creates the ``QApplication`` and main window, stops its backup
            timer and autosave before the first Shot, drives the window,
            closes any dialog no scene asked for (failing the Shot it
            interrupted, or the next one), writes staged images and appends
            results and heartbeats to :attr:`results_file`.

        """
        from oeapp.db import ui_db_busy  # noqa: PLC0415
        from oeapp.ui.application import build_app_for_capture  # noqa: PLC0415

        from qtscreenshotter.worker.pump import (  # noqa: PLC0415
            EventPump,
            ModalGuard,
            PopupCloser,
        )

        self.scratch.staged_dir.mkdir(parents=True, exist_ok=True)
        self.heartbeat("worker-started")
        _, window = build_app_for_capture(self.theme)
        pump = EventPump()
        self.guard = ModalGuard(PopupCloser())
        self.guard.start()
        try:
            pump.wait_until(lambda: not ui_db_busy(), STARTUP_QUIET_MS)
            # The scratch DB is throwaway: no backup or autosave may run (or
            # post "Saved" / "Backing up…") while Shots are taken.
            self.stop_background(window)
            self.heartbeat("startup-done")
            for shot_id in self.ids:
                self.heartbeat("shot-started", shot_id)
                ok, message = self.take(window, pump, shot_id)
                self.record(shot_id, ok=ok, message=message)
        finally:
            self.guard.stop()
            self.stop_background(window)

    def take(self, window: Any, pump: Any, shot_id: str) -> tuple[bool, str]:
        """
        Take one Shot and stage its image, turning any failure into a result.

        Args:
            window: The main window.
            pump: The event pump the scene waits with.
            shot_id: The Shot id.

        Returns:
            ``(True, "")`` when the image was staged, else ``(False, reason)``.

        Side Effects:
            Drives the window and writes ``<staged>/<id>.png`` on success.

        """
        try:
            shot = self._window_shot(shot_id)
            image = self._capture(window, pump, shot)
            image.setDotsPerMeterX(DOTS_PER_METER_144_DPI)
            image.setDotsPerMeterY(DOTS_PER_METER_144_DPI)
            path = self.scratch.staged_dir / f"{shot.id}.png"
            if not image.save(str(path), "PNG"):
                return False, f"Could not write {path}"
        except Exception as exc:  # noqa: BLE001 - one Shot never ends the run
            return False, str(exc) or type(exc).__name__
        return True, ""

    def _window_shot(self, shot_id: str) -> Shot:
        """
        Look up a Shot this worker can take.

        Args:
            shot_id: The Shot id.

        Returns:
            The Shot.

        Raises:
            ShotListError: If the id is unknown, the Shot is not a ``window``
                Shot of this theme, or it has no registered scene or project.

        """
        from qtscreenshotter.scenes import scene_names  # noqa: PLC0415

        shot = self.shotlist.get(shot_id)
        if shot.kind != "window" or shot.theme != self.theme:
            msg = f"Shot {shot_id!r} is not a {self.theme} window Shot"
            raise ShotListError(msg)
        if shot.scene is None or shot.scene not in scene_names():
            msg = f"Shot {shot_id!r}: no scene registered named {shot.scene!r}"
            raise ShotListError(msg)
        if shot.project is None:
            msg = f"Shot {shot_id!r} names no project"
            raise ShotListError(msg)
        return shot

    def _capture(self, window: Any, pump: Any, shot: Shot) -> Any:
        """
        Resolve the Shot's location and run its scene.

        Args:
            window: The main window.
            pump: The event pump the scene waits with.
            shot: The Shot.

        Returns:
            The captured ``QImage``.

        """
        from oeapp.db import get_runtime_session  # noqa: PLC0415

        from qtscreenshotter.worker.context import SceneContext  # noqa: PLC0415
        from qtscreenshotter.worker.grab import ScreenGrabber  # noqa: PLC0415
        from qtscreenshotter.worker.locator import LocatorResolver  # noqa: PLC0415
        from qtscreenshotter.worker.runner import SceneRunner  # noqa: PLC0415

        assert shot.project is not None  # noqa: S101 - checked in _window_shot
        location = LocatorResolver(get_runtime_session()).resolve(
            shot.project, shot.locator
        )
        grabber = ScreenGrabber.for_window(window)
        context = SceneContext(
            window, location, shot, shot.text, grabber, pump=pump, guard=self.guard
        )
        runner = SceneRunner(
            context,
            default_window=self.shotlist.default_window,
            on_stage=lambda stage: self.heartbeat(stage, shot.id),
        )
        return runner.run()

    def heartbeat(self, stage: str, shot_id: str | None = None) -> None:
        """
        Append a progress line the parent's stall clock resets on.

        The line has no ``ok`` key, so result readers skip it.

        Args:
            stage: What just happened, such as ``project-loaded``.
            shot_id: The Shot in progress, if any.

        Side Effects:
            Appends a JSON line to :attr:`results_file`.

        """
        line = json.dumps({"heartbeat": shot_id, "stage": stage})
        with self.results_file.open("a", encoding="utf-8") as out:
            out.write(line + "\n")
            out.flush()

    def record(self, shot_id: str, *, ok: bool, message: str) -> None:
        """
        Append one Shot's result and force it to disk.

        Args:
            shot_id: The Shot id.

        Keyword Args:
            ok: Whether the image was staged.
            message: The failure reason, or empty.

        Side Effects:
            Appends a JSON line to :attr:`results_file` and syncs it.

        """
        line = json.dumps({"id": shot_id, "ok": ok, "message": message})
        with self.results_file.open("a", encoding="utf-8") as out:
            out.write(line + "\n")
            out.flush()
            os.fsync(out.fileno())

    @staticmethod
    def stop_background(window: Any) -> None:
        """
        Stop the backup timer and autosave without closing the window.

        ``MainWindow.close`` is never called: it can raise the unsaved-changes
        prompt and block the exit.

        Args:
            window: The main window.

        Side Effects:
            Stops the window's backup timer and cancels its autosave service.

        """
        if window.backup_timer is not None:
            window.backup_timer.stop()
        if window.autosave_service is not None:
            window.autosave_service.cancel()


#: The module logger.
log = get_logger(__name__)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """
    Parse the worker's command line.

    Args:
        argv: The arguments, or ``None`` for ``sys.argv``.

    Returns:
        The parsed arguments.

    """
    parser = argparse.ArgumentParser(prog="python -m qtscreenshotter.worker")
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--shotlist", type=Path, required=True)
    parser.add_argument("--theme", choices=THEMES, required=True)
    parser.add_argument("--ids", required=True, help="comma-separated Shot ids")
    return parser.parse_args(argv)


def isolate(guard: IsolationGuard) -> int | None:
    """
    Redirect settings, verify every path, then check the database revision.

    The order is fixed: ``check_revision`` opens the database, so it runs
    only after every path is known to be in scratch.

    Args:
        guard: The isolation guard for the scratch area.

    Returns:
        ``None`` when the worker may go on, else the exit code to use.

    Side Effects:
        Redirects ``QSettings``; writes a one-line reason to standard error
        on failure.

    """
    guard.redirect_settings()
    try:
        guard.verify_paths()
        guard.check_revision()
    except IsolationError as exc:
        log.error(" ".join(str(exc).split()))  # noqa: TRY400 - expected failure, no traceback
        return EXIT_ISOLATION
    except NewerDatabaseError as exc:
        log.error(" ".join(str(exc).split()))  # noqa: TRY400 - expected failure, no traceback
        return EXIT_NEWER_DB
    return None


def main(argv: Sequence[str] | None = None) -> int:
    """
    Run the worker: isolate, capture, and exit without closing the window.

    Args:
        argv: The arguments, or ``None`` for ``sys.argv``.

    Returns:
        The exit code when the worker stops before capturing; after a
        capture the process ends with ``os._exit(0)`` instead.

    Side Effects:
        See :func:`isolate` and :meth:`CaptureWorker.capture_all`.

    """
    args = parse_args(argv)
    # The parent parses this stream, so the worker always logs JSON.
    configure_logging("json")
    scratch = ScratchArea(args.scratch)
    code = isolate(IsolationGuard(scratch.root))
    if code is not None:
        return code
    shotlist = ShotList.load(args.shotlist)
    ids = [i for i in args.ids.split(",") if i]
    CaptureWorker(scratch, shotlist, args.theme, ids).capture_all()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
