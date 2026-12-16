"""The ``status`` command: which screenshots are stale or missing (ADR 0036, D8)."""

from __future__ import annotations

import inspect
import subprocess
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from qtscreenshotter.log import get_logger
from qtscreenshotter.scenes import get_scene
from qtscreenshotter.shotlist import ShotList, ShotListError

#: The module logger.
log = get_logger(__name__)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Sequence

    from qtscreenshotter.shotlist import Shot

#: Directory, relative to the repo root, holding the documentation images.
STATIC_DIR = "doc/source/_static"

#: Stamp file, inside :data:`STATIC_DIR`, written by ``accept``. Images count
#: as no older than its last change, so a person's review clears "stale".
ACCEPT_STAMP = "screenshots.accepted"

#: Source trees whose change makes every window Shot stale.
_WATCHED = ("oeapp/ui", "oeapp/themes")

#: Default Shot List location, relative to the repo root.
_SHOTLIST_REL = "doc/screenshots.toml"


class ShotStatus(StrEnum):
    """The freshness of one Shot's image."""

    #: Image is newer than everything it depends on.
    FRESH = "fresh"
    #: Image is older than a source it depends on.
    STALE = "stale"
    #: Image file does not exist.
    MISSING = "missing"
    #: Window Shot with no registered scene to retake it.
    NEEDS_SCENE = "needs-scene"
    #: Hand-made image that is never retaken.
    MANUAL = "manual"


class GitChangeClock:
    """
    Report when paths last changed, by commit time or working-tree mtime.

    Args:
        repo_root: Root of the git repository.

    """

    def __init__(self, repo_root: Path) -> None:
        """
        Store the repository root.

        Args:
            repo_root: Root of the git repository.

        """
        #: Root of the git repository.
        self.repo_root = repo_root

    def __call__(self, paths: Sequence[Path]) -> float:
        """
        Return the latest change time of ``paths``.

        Args:
            paths: Files or directories to inspect.

        Returns:
            Epoch seconds; ``0.0`` if nothing changed or git is unavailable.

        """
        return self.latest(paths)

    def latest(self, paths: Sequence[Path]) -> float:
        """
        Return the latest change time of ``paths``.

        Args:
            paths: Files or directories to inspect.

        Returns:
            The newest of the last commit time and the mtime of any path
            with uncommitted changes; ``0.0`` if there is neither.

        """
        specs = [str(p) for p in paths]
        times = [self._last_commit(specs)]
        times += [self._mtime(p) for p in self._dirty(specs)]
        return max(times)

    def _git(self, *args: str) -> str | None:
        """
        Run a git command in the repository.

        Args:
            *args: Arguments after ``git``.

        Returns:
            Standard output, or None if git failed or is missing.

        """
        try:
            done = subprocess.run(
                ["git", *args],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None
        return done.stdout if done.returncode == 0 else None

    def _last_commit(self, specs: list[str]) -> float:
        """
        Return the newest commit time touching ``specs``.

        Args:
            specs: Path specifications.

        Returns:
            Epoch seconds, or ``0.0`` if none.

        """
        out = self._git("log", "-1", "--format=%ct", "--", *specs)
        return float(out.strip()) if out and out.strip() else 0.0

    def _dirty(self, specs: list[str]) -> list[Path]:
        """
        List files with uncommitted changes under ``specs``.

        Args:
            specs: Path specifications.

        Returns:
            Absolute paths of changed or untracked files.

        """
        top = self._git("rev-parse", "--show-toplevel")
        out = self._git("status", "--porcelain", "-z", "-uall", "--", *specs)
        if not top or not out:
            return []
        root = Path(top.strip())
        entries = out.split("\0")
        found: list[Path] = []
        skip = False
        for entry in entries:
            if skip:
                skip = False
                continue
            if len(entry) < 4:  # noqa: PLR2004
                continue
            skip = "R" in entry[:2] or "C" in entry[:2]
            found.append(root / entry[3:])
        return found

    @staticmethod
    def _mtime(path: Path) -> float:
        """
        Return a file's mtime.

        Args:
            path: File to stat.

        Returns:
            Epoch seconds, or ``0.0`` if the file is gone.

        """
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0


class StatusReporter:
    """
    Classify each Shot as fresh, stale, missing, manual or lacking a scene.

    Args:
        repo_root: Repository root directory.
        shotlist: The loaded Shot List.
        clock: Returns the latest change time of the given paths.
        image_clock: Returns when an image last changed; defaults to its
            mtime. Pass the git clock so a fresh checkout, which resets
            mtimes, does not make every committed image look old.

    """

    def __init__(
        self,
        repo_root: Path,
        shotlist: ShotList,
        clock: Callable[[Sequence[Path]], float],
        image_clock: Callable[[Path], float] | None = None,
    ) -> None:
        """
        Store collaborators.

        Args:
            repo_root: Repository root directory.
            shotlist: The loaded Shot List.
            clock: Returns the latest change time of the given paths.
            image_clock: Returns when an image last changed; defaults to its
                mtime.

        """
        #: Repository root directory.
        self.repo_root = repo_root
        #: The Shot List being reported on.
        self.shotlist = shotlist
        #: Latest-change-time function.
        self.clock = clock
        #: When an image last changed.
        self.image_clock = image_clock or (lambda png: png.stat().st_mtime)

    def report(self) -> list[tuple[Shot, ShotStatus]]:
        """
        Classify every Shot.

        Returns:
            Each Shot with its status, in Shot List order.

        """
        return [(shot, self._status(shot)) for shot in self.shotlist.shots]

    def _status(self, shot: Shot) -> ShotStatus:
        """
        Classify one Shot.

        Args:
            shot: The Shot to classify.

        Returns:
            The Shot's status.

        """
        if shot.kind == "manual":
            return ShotStatus.MANUAL
        png = self.repo_root / STATIC_DIR / shot.file
        if not png.is_file():
            return ShotStatus.MISSING
        scene_file = self._scene_file(shot)
        if shot.kind == "window" and scene_file is None:
            return ShotStatus.NEEDS_SCENE
        sources = [
            self.repo_root / _SHOTLIST_REL,
            *(self.repo_root / rel for rel in _WATCHED),
        ]
        if scene_file is not None:
            sources.insert(0, scene_file)
        if self.image_clock(png) < self.clock(sources):
            return ShotStatus.STALE
        return ShotStatus.FRESH

    @staticmethod
    def _scene_file(shot: Shot) -> Path | None:
        """
        Find the source file of a Shot's scene.

        Args:
            shot: The Shot whose scene to locate.

        Returns:
            The scene's source path, or None if there is no such scene.

        """
        if shot.scene is None:
            return None
        try:
            source = inspect.getsourcefile(get_scene(shot.scene))
        except KeyError:
            return None
        return Path(source) if source else None


def run_status(args: argparse.Namespace) -> int:
    """
    Run the ``status`` command.

    Args:
        args: Parsed arguments with ``repo`` and ``shotlist``.

    Returns:
        ``0`` on success, ``1`` if the Shot List cannot be loaded.

    Side Effects:
        Prints one line per Shot to standard output.

    """
    shotlist_path = args.shotlist
    if not shotlist_path.is_absolute():
        shotlist_path = args.repo / shotlist_path
    try:
        shotlist = ShotList.load(shotlist_path)
    except ShotListError as exc:
        hint = ""
        if not shotlist_path.is_file():
            hint = f" (run 'qtscreenshotter bootstrap' to create {_SHOTLIST_REL})"
        log.error("shot list not loaded", command="status", error=f"{exc}{hint}")  # noqa: TRY400 - expected failure, no traceback
        return 1
    git_clock = GitChangeClock(args.repo)
    reporter = StatusReporter(
        args.repo,
        shotlist,
        git_clock,
        lambda png: max(
            git_clock.latest([png]) or png.stat().st_mtime,
            git_clock.latest([args.repo / STATIC_DIR / ACCEPT_STAMP]),
        ),
    )
    for shot, status in reporter.report():
        log.info("status", shot=shot.id, status=status.value, file=shot.file)
    return 0


def run_accept(args: argparse.Namespace) -> int:
    """
    Run the ``accept`` command: record that a person reviewed every image.

    Args:
        args: Parsed arguments with ``repo``.

    Returns:
        ``0``.

    Side Effects:
        Rewrites the stamp file in the documentation image directory; commit
        it for ``status`` to treat every image as current.

    """
    stamp = args.repo / STATIC_DIR / ACCEPT_STAMP
    stamp.write_text(
        "Written by 'qtscreenshotter accept'. Images are treated as no older "
        "than this file's last commit.\n"
        f"Accepted: {datetime.now(tz=UTC).isoformat(timespec='seconds')}\n",
        encoding="utf-8",
    )
    log.info("accepted", stamp=str(stamp))
    return 0
