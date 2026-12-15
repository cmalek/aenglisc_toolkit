"""
Parent-side capture orchestration (ADR 0036, D2, D6, D7).

This module never creates a ``QApplication`` and imports nothing from the
worker or the ``oeapp`` UI: the worker runs in its own subprocess.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from qtscreenshotter.log import message_of
from qtscreenshotter.snapshot import LiveFileWitness, Snapshot, WitnessReport

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from qtscreenshotter.scratch import ScratchArea
    from qtscreenshotter.shotlist import Shot, ShotList

#: Repository root; the worker runs from here so ``-m`` finds the package.
REPO_ROOT = Path(__file__).resolve().parent.parent

#: Worker exit code for a Snapshot newer than this build (``EXIT_NEWER_DB``).
_EXIT_NEWER_DB = 3

#: Worker exit code for a path outside scratch (``EXIT_ISOLATION``).
_EXIT_ISOLATION = 4

#: Repository-relative Shot List used when the Shot List has no source file.
_SHOTLIST_REL = "doc/screenshots.toml"

#: Variables removed from the worker's inherited environment.
_DROPPED_ENV: tuple[str, ...] = ("QT_QPA_PLATFORM",)

#: Seconds without a new result or heartbeat line before a worker counts as stalled.
DEFAULT_STALL_S = 90.0

#: How often the parent checks the worker for progress, in seconds.
_POLL_S = 0.25


@dataclass(frozen=True)
class ShotResult:
    """
    The outcome of one Shot in a capture run.

    Args:
        id: The Shot id.
        ok: Whether the Shot was captured and staged.
        message: Failure reason, or the worker's note on success.

    """

    #: The Shot id.
    id: str
    #: Whether the Shot was captured and staged.
    ok: bool
    #: Failure reason, or the worker's note on success.
    message: str


@dataclass(frozen=True)
class WorkerExit:
    """
    How one worker subprocess ended.

    Args:
        returncode: The exit code; ``None`` when it was killed on timeout.
        stderr: Everything the worker wrote to standard error.
        stalled: Whether it was killed for making no progress, rather than
            for reaching its total time limit.

    """

    #: The exit code; ``None`` when it was killed on timeout.
    returncode: int | None
    #: Everything the worker wrote to standard error.
    stderr: str
    #: Whether it was killed for making no progress.
    stalled: bool = False

    @property
    def last_line(self) -> str:
        """
        The worker's last non-empty standard-error line.

        Returns:
            The line, stripped, or an empty string.

        """
        lines = [line.strip() for line in self.stderr.splitlines() if line.strip()]
        return message_of(lines[-1]) if lines else ""


class WorkerProcess:
    """
    Runs one worker subprocess with a hard time limit and a stall limit.

    The worker starts in its own session so a timeout kills it and anything
    it spawned. Progress is the size of its results file, which grows with
    every result and every heartbeat the worker writes at each stage of a
    Shot: when that has not changed for ``stall_s`` seconds the worker is
    killed early.

    Args:
        command: The full command line.
        env: The complete child environment.
        cwd: The child's working directory.
        timeout_s: Seconds before the worker is killed.

    Keyword Args:
        progress_file: The file whose growth counts as progress.
        stall_s: Seconds without progress before the worker is killed;
            ``None`` disables the stall check.

    """

    def __init__(  # noqa: PLR0913
        self,
        command: Sequence[str],
        env: Mapping[str, str],
        cwd: Path,
        timeout_s: int,
        *,
        progress_file: Path | None = None,
        stall_s: float | None = None,
    ) -> None:
        """
        Store the launch parameters.

        Args:
            command: The full command line.
            env: The complete child environment.
            cwd: The child's working directory.
            timeout_s: Seconds before the worker is killed.

        Keyword Args:
            progress_file: The file whose growth counts as progress.
            stall_s: Seconds without progress before the worker is killed.

        """
        #: The full command line.
        self.command = list(command)
        #: The complete child environment.
        self.env = dict(env)
        #: The child's working directory.
        self.cwd = cwd
        #: Seconds before the worker is killed.
        self.timeout_s = timeout_s
        #: The file whose growth counts as progress.
        self.progress_file = progress_file
        #: Seconds without progress before the worker is killed.
        self.stall_s = stall_s

    def run(self) -> WorkerExit:
        """
        Start the worker and wait for it, killing it on timeout or stall.

        Returns:
            The exit code (``None`` after a kill), standard error and whether
            it stalled.

        Side Effects:
            Starts, and possibly kills, a subprocess.

        """
        proc = subprocess.Popen(
            self.command,
            env=self.env,
            cwd=self.cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        chunks: list[str] = []
        assert proc.stderr is not None  # noqa: S101 - stderr=PIPE
        stream = proc.stderr
        reader = threading.Thread(target=lambda: chunks.append(stream.read()))
        reader.start()
        killed: str | None = None
        try:
            killed = self._wait(proc)
        finally:
            if proc.poll() is None:
                self._kill(proc)
                proc.wait()
            reader.join()
        stderr = "".join(chunks)
        if killed is not None:
            return WorkerExit(None, stderr, stalled=killed == "stall")
        return WorkerExit(proc.returncode, stderr)

    def _wait(self, proc: subprocess.Popen[str]) -> str | None:
        """
        Wait for the worker, killing it at the time or stall limit.

        Args:
            proc: The running worker.

        Returns:
            ``None`` if it exited by itself, else ``"timeout"`` or ``"stall"``.

        Side Effects:
            May kill the worker's process group.

        """
        start = last_progress = time.monotonic()
        size = self._progress_size()
        while True:
            try:
                proc.wait(timeout=_POLL_S)
            except subprocess.TimeoutExpired:
                pass
            else:
                return None
            now = time.monotonic()
            current = self._progress_size()
            if current != size:
                size, last_progress = current, now
            reason = None
            if now - start >= self.timeout_s:
                reason = "timeout"
            elif self.stall_s is not None and now - last_progress >= self.stall_s:
                reason = "stall"
            if reason is not None:
                self._kill(proc)
                proc.wait()
                return reason

    def _progress_size(self) -> int:
        """
        Return the progress file's size.

        Returns:
            Its size in bytes, or ``-1`` when it does not exist.

        """
        if self.progress_file is None:
            return -1
        try:
            return self.progress_file.stat().st_size
        except OSError:
            return -1

    @staticmethod
    def _kill(proc: subprocess.Popen[str]) -> None:
        """
        Kill the worker's process group, or the worker alone without groups.

        Args:
            proc: The running worker.

        Side Effects:
            Sends ``SIGKILL``.

        """
        if hasattr(os, "killpg"):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
                return
        with contextlib.suppress(ProcessLookupError):
            proc.kill()


class ResultCollector:
    """
    Turns a theme's ``results-<theme>.jsonl`` and worker exit into results.

    Args:
        theme: The worker's theme.
        timeout_s: The worker's time limit, for the timeout message.

    Keyword Args:
        stall_s: The worker's stall limit, for the stall message.

    """

    def __init__(
        self, theme: str, timeout_s: int, *, stall_s: float | None = None
    ) -> None:
        """
        Store the theme and limits.

        Args:
            theme: The worker's theme.
            timeout_s: The worker's time limit.

        Keyword Args:
            stall_s: The worker's stall limit.

        """
        #: The worker's theme.
        self.theme = theme
        #: The worker's time limit in seconds.
        self.timeout_s = timeout_s
        #: The worker's stall limit in seconds.
        self.stall_s = stall_s

    def collect(
        self, shots: Sequence[Shot], results_file: Path, exit_: WorkerExit
    ) -> list[ShotResult]:
        """
        Return one result per Shot, in Shot order.

        Args:
            shots: The Shots the worker was asked to take.
            results_file: The worker's JSON-lines results file.
            exit_: How the worker ended.

        Returns:
            The recorded result for each Shot the worker finished, and a
            failure explaining the worker's exit for every other Shot.

        """
        recorded = self.read(results_file)
        missing = self.missing_message(exit_)
        return [
            recorded.get(shot.id) or ShotResult(shot.id, ok=False, message=missing)
            for shot in shots
        ]

    @staticmethod
    def read(results_file: Path) -> dict[str, ShotResult]:
        """
        Read the results the worker wrote, ignoring every other line.

        A line cut short by a kill is not valid JSON and is skipped, and a
        heartbeat line (``{"heartbeat": ..., "stage": ...}``) has no
        ``id``/``ok`` and is skipped too.

        Args:
            results_file: The worker's JSON-lines results file.

        Returns:
            Results keyed by Shot id; a later line for an id wins.

        """
        if not results_file.is_file():
            return {}
        recorded: dict[str, ShotResult] = {}
        for line in results_file.read_text(encoding="utf-8").splitlines():
            try:
                data = json.loads(line)
                result = ShotResult(
                    str(data["id"]), bool(data["ok"]), str(data.get("message", ""))
                )
            except (ValueError, KeyError, TypeError):
                continue
            recorded[result.id] = result
        return recorded

    def missing_message(self, exit_: WorkerExit) -> str:
        """
        Explain why a Shot has no result.

        Args:
            exit_: How the worker ended.

        Returns:
            The failure message for every Shot without a result.

        """
        detail = exit_.last_line
        if exit_.returncode is None and exit_.stalled:
            return (
                f"Worker for theme {self.theme!r} sent no heartbeat or result "
                f"for {self.stall_s:g} s and was killed (a Shot hung)"
            )
        if exit_.returncode is None:
            return (
                f"Worker for theme {self.theme!r} timed out after "
                f"{self.timeout_s} s and was killed"
            )
        if exit_.returncode == _EXIT_NEWER_DB:
            return f"Newer database than this build understands: {detail}"
        if exit_.returncode == _EXIT_ISOLATION:
            return f"Isolation check failed: {detail}"
        return (
            f"Worker for theme {self.theme!r} exited with code "
            f"{exit_.returncode} before reporting this Shot: {detail}"
        )


class CaptureRunner:
    """
    Snapshot the live database and run one worker per theme against it.

    Args:
        scratch: The scratch area the worker runs in.
        shotlist: The Shot List.
        live_db: The live project database; it is only ever read.

    Keyword Args:
        python: The interpreter that runs the worker.
        timeout_s: Seconds each worker may run before it is killed.
        worker_module: The module run with ``python -m``.
        extra_env: Variables added to the worker's environment last, so they
            win over the scratch variables and the removal of
            ``QT_QPA_PLATFORM``.
        stall_s: Seconds without a new result or heartbeat line before a
            worker is killed; ``timeout_s`` stays the outer bound.

    """

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        scratch: ScratchArea,
        shotlist: ShotList,
        live_db: Path,
        python: str = sys.executable,
        timeout_s: int = 300,
        worker_module: str = "qtscreenshotter.worker",
        extra_env: Mapping[str, str] | None = None,
        stall_s: float = DEFAULT_STALL_S,
    ) -> None:
        """
        Store the run's collaborators.

        Args:
            scratch: The scratch area the worker runs in.
            shotlist: The Shot List.
            live_db: The live project database.

        Keyword Args:
            python: The interpreter that runs the worker.
            timeout_s: Seconds each worker may run before it is killed.
            worker_module: The module run with ``python -m``.
            extra_env: Variables added to the worker's environment last.
            stall_s: Seconds without a new result or heartbeat line before a
                worker is killed.

        """
        #: The scratch area the worker runs in.
        self.scratch = scratch
        #: The Shot List.
        self.shotlist = shotlist
        #: The live project database.
        self.live_db = live_db
        #: The interpreter that runs the worker.
        self.python = python
        #: Seconds each worker may run before it is killed.
        self.timeout_s = timeout_s
        #: The module run with ``python -m``.
        self.worker_module = worker_module
        #: Variables added to the worker's environment last.
        self.extra_env: dict[str, str] = dict(extra_env or {})
        #: Seconds without a new result or heartbeat line before a worker is killed.
        self.stall_s = stall_s
        #: Whether the live files changed during the last run, once it ends.
        self.witness: WitnessReport | None = None

    def run(self, ids: Sequence[str] | None, themes: Sequence[str]) -> list[ShotResult]:
        """
        Capture the requested window Shots, one worker per theme.

        Args:
            ids: Shot ids to capture, or ``None`` for every Shot.
            themes: Themes to run, in order.

        Returns:
            One result per requested window Shot whose theme was run, grouped
            by theme in the order given and in Shot List order within one.

        Raises:
            ShotListError: If ``ids`` names an unknown Shot.
            SnapshotError: If the live database cannot be snapshotted.

        Side Effects:
            Replaces scratch, deletes stale staged images and results, writes
            staged images through the workers, removes scratch at the end and
            sets :attr:`witness`.

        """
        requested = self._requested(ids)
        witness = LiveFileWitness(self.live_db)
        witness.before()
        try:
            self._prepare(requested)
            Snapshot.take(self.live_db, self.scratch.db_path)
            results: list[ShotResult] = []
            for theme in themes:
                shots = [
                    s for s in requested if s.theme == theme and s.kind == "window"
                ]
                if shots:
                    results.extend(self._run_theme(theme, shots))
            return results
        finally:
            self.scratch.cleanup()
            self.witness = witness.after()

    def _requested(self, ids: Sequence[str] | None) -> list[Shot]:
        """
        Resolve the requested ids to Shots.

        Args:
            ids: Shot ids, or ``None`` for every Shot.

        Returns:
            The Shots, in Shot List order.

        """
        if ids is None:
            return list(self.shotlist.shots)
        wanted = {self.shotlist.get(shot_id).id for shot_id in ids}
        return [s for s in self.shotlist.shots if s.id in wanted]

    def _prepare(self, requested: Sequence[Shot]) -> None:
        """
        Make a fresh scratch and clear stale staged output.

        Args:
            requested: The Shots this run was asked for.

        Side Effects:
            Purges and recreates scratch, creates the staged directory and
            deletes each requested Shot's staged image and every results file.

        """
        self.scratch.purge_stale()
        self.scratch.create()
        staged = self.scratch.staged_dir
        staged.mkdir(parents=True, exist_ok=True)
        for shot in requested:
            (staged / f"{shot.id}.png").unlink(missing_ok=True)
        for stale in staged.glob("results-*.jsonl"):
            stale.unlink(missing_ok=True)

    def _run_theme(self, theme: str, shots: Sequence[Shot]) -> list[ShotResult]:
        """
        Run one worker for a theme and collect its results.

        Args:
            theme: The theme.
            shots: The Shots of that theme to take.

        Returns:
            One result per Shot.

        Side Effects:
            Runs a worker subprocess.

        """
        command = [
            self.python,
            "-m",
            self.worker_module,
            "--scratch",
            str(self.scratch.root),
            "--shotlist",
            str(self._shotlist_file()),
            "--theme",
            theme,
            "--ids",
            ",".join(s.id for s in shots),
        ]
        results_file = self.scratch.staged_dir / f"results-{theme}.jsonl"
        exit_ = WorkerProcess(
            command,
            self._child_env(),
            REPO_ROOT,
            self.timeout_s,
            progress_file=results_file,
            stall_s=self.stall_s,
        ).run()
        collector = ResultCollector(theme, self.timeout_s, stall_s=self.stall_s)
        return collector.collect(shots, results_file, exit_)

    def _shotlist_file(self) -> Path:
        """
        Return the Shot List file the worker loads.

        Returns:
            The file the Shot List was loaded from, else the repository's
            ``doc/screenshots.toml``.

        """
        return self.shotlist.source or REPO_ROOT / _SHOTLIST_REL

    def _child_env(self) -> dict[str, str]:
        """
        Build the worker's environment.

        Returns:
            The inherited environment without ``QT_QPA_PLATFORM``, plus the
            scratch variables, plus :attr:`extra_env`.

        """
        env = {k: v for k, v in os.environ.items() if k not in _DROPPED_ENV}
        env.update(self.scratch.environment())
        env.update(self.extra_env)
        return env
