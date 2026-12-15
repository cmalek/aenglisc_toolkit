"""The ``check`` command: validate the Shot List against docs and files."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PIL import Image

from qtscreenshotter.docrefs import DocReferenceScanner
from qtscreenshotter.log import get_logger
from qtscreenshotter.scenes import scene_names
from qtscreenshotter.shotlist import ShotList, ShotListError

#: The module logger.
log = get_logger(__name__)

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from qtscreenshotter.shotlist import Shot

#: Directory, relative to the repo root, holding the documentation images.
STATIC_DIR = "doc/source/_static"

#: Device pixel ratio of captured images.
_SCALE = 2


@dataclass(frozen=True)
class Finding:
    """
    One problem found by :class:`ShotListChecker`.

    Args:
        code: Machine-readable finding code.
        shot_id: Shot the finding concerns, if any.
        message: Human-readable description.

    """

    #: Machine-readable finding code.
    code: str
    #: Shot the finding concerns, if any.
    shot_id: str | None
    #: Human-readable description.
    message: str


class ShotListChecker:
    """
    Cross-check the Shot List, the documentation and the image files.

    Args:
        repo_root: Repository root directory.
        shotlist: The loaded Shot List.
        scene_names: Names of the registered scenes.

    """

    def __init__(
        self, repo_root: Path, shotlist: ShotList, scene_names: frozenset[str]
    ) -> None:
        """
        Store collaborators.

        Args:
            repo_root: Repository root directory.
            shotlist: The loaded Shot List.
            scene_names: Names of the registered scenes.

        """
        #: Repository root directory.
        self.repo_root = repo_root
        #: The Shot List under check.
        self.shotlist = shotlist
        #: Registered scene names.
        self.scene_names = scene_names
        #: Documentation image files keyed by name, to repo-relative docs.
        self._refs: dict[str, tuple[str, ...]] = {}

    def run(self) -> list[Finding]:
        """
        Run every check.

        Returns:
            All findings, in a stable order.

        """
        self._refs = DocReferenceScanner(self.repo_root).scan()
        findings = self._check_references() + self._check_orphans()
        for shot in self.shotlist.shots:
            findings += self._check_shot(shot)
        return findings

    def _static(self) -> Path:
        """
        Return the documentation image directory.

        Returns:
            The ``_static`` directory path.

        """
        return self.repo_root / STATIC_DIR

    def _check_references(self) -> list[Finding]:
        """
        Find referenced images that no Shot produces.

        Returns:
            One finding per unregistered reference.

        """
        return [
            Finding(
                "unregistered-reference",
                None,
                f"{name} is referenced by {', '.join(docs)} but has no Shot",
            )
            for name, docs in sorted(self._refs.items())
            if self.shotlist.by_file(name) is None
        ]

    def _check_orphans(self) -> list[Finding]:
        """
        Find screenshot files with neither a Shot nor a reference.

        Returns:
            One finding per orphan file.

        """
        return [
            Finding("orphan-file", None, f"{path.name} has no Shot and no reference")
            for path in sorted(self._static().glob("screenshot-*.png"))
            if self.shotlist.by_file(path.name) is None and path.name not in self._refs
        ]

    def _check_shot(self, shot: Shot) -> list[Finding]:
        """
        Run the per-Shot checks.

        Args:
            shot: The Shot to check.

        Returns:
            Findings for this Shot.

        """
        found = [
            self._unreferenced(shot),
            self._unknown_scene(shot),
            self._image_problem(shot),
        ]
        return [f for f in found if f is not None]

    def _unreferenced(self, shot: Shot) -> Finding | None:
        """
        Flag a Shot nothing references and no composite consumes.

        Args:
            shot: The Shot to check.

        Returns:
            A finding, or None.

        """
        if shot.file in self._refs:
            return None
        if any(shot.id in other.inputs for other in self.shotlist.shots):
            return None
        return Finding(
            "unreferenced-entry", shot.id, f"{shot.id}: no doc references {shot.file}"
        )

    def _unknown_scene(self, shot: Shot) -> Finding | None:
        """
        Flag a Shot naming a scene that is not registered.

        Args:
            shot: The Shot to check.

        Returns:
            A finding, or None.

        """
        if shot.kind != "window" or shot.scene is None:
            return None
        if shot.scene in self.scene_names:
            return None
        return Finding(
            "unknown-scene", shot.id, f"{shot.id}: no scene named '{shot.scene}'"
        )

    def _image_problem(self, shot: Shot) -> Finding | None:
        """
        Flag a missing image or one of the wrong pixel size.

        Args:
            shot: The Shot to check.

        Returns:
            A finding, or None.

        """
        path = self._static() / shot.file
        if not path.is_file():
            return Finding("missing-image", shot.id, f"{shot.id}: {shot.file} missing")
        if shot.kind == "manual" or shot.width is None or shot.height is None:
            return None
        expected = (shot.width * _SCALE, shot.height * _SCALE)
        with Image.open(path) as image:  # reads the header only
            actual = image.size
        slack = _SCALE * shot.size_tolerance
        if all(abs(a - e) <= slack for a, e in zip(actual, expected, strict=True)):
            return None
        return Finding(
            "size-mismatch",
            shot.id,
            f"{shot.id}: {shot.file} is {actual[0]}x{actual[1]}px, "
            f"expected {expected[0]}x{expected[1]}px",
        )


def run_check(args: argparse.Namespace) -> int:
    """
    Run the ``check`` command.

    Args:
        args: Parsed arguments with ``repo`` and ``shotlist``.

    Returns:
        ``1`` if any finding was reported, else ``0``.

    Side Effects:
        Prints one line per finding to standard output.

    """
    shotlist_path = args.shotlist
    if not shotlist_path.is_absolute():
        shotlist_path = args.repo / shotlist_path
    try:
        shotlist = ShotList.load(shotlist_path)
    except ShotListError as exc:
        log.error("shot list not loaded", command="check", error=str(exc))  # noqa: TRY400 - expected failure, no traceback
        return 1
    findings = ShotListChecker(args.repo, shotlist, scene_names()).run()
    for finding in findings:
        log.warning(finding.message, code=finding.code, shot=finding.shot_id)
    return 1 if findings else 0
