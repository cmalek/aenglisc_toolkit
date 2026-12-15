"""Staged-image validation and promotion into the docs (ADR 0036, D7)."""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PIL import Image

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from qtscreenshotter.shotlist import Shot, ShotList

#: Device pixel ratio of captured images.
_SCALE = 2


class StagedImageValidator:
    """
    Decide whether a staged image is acceptable for a Shot.

    Only pixel size and blankness are checked; DPI metadata is ignored.

    Args:
        shot: The Shot the image was captured for.

    """

    def __init__(self, shot: Shot) -> None:
        """
        Store the Shot.

        Args:
            shot: The Shot the image was captured for.

        """
        #: The Shot the image was captured for.
        self.shot = shot

    def validate(self, path: Path) -> str | None:
        """
        Check one staged image.

        Args:
            path: The staged PNG.

        Returns:
            ``None`` when the image is valid, else the problem.

        """
        if not path.is_file():
            return f"staged image {path.name} does not exist"
        return (
            self.read_problem(path)
            or self.size_problem(path)
            or self.blank_problem(path)
        )

    @staticmethod
    def read_problem(path: Path) -> str | None:
        """
        Check that the image decodes completely.

        Args:
            path: The staged PNG.

        Returns:
            A message when it cannot be read (not an image, truncated), else
            ``None``.

        """
        try:
            with Image.open(path) as img:
                img.load()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            return f"cannot read staged image: {exc}"
        return None

    def size_problem(self, path: Path) -> str | None:
        """
        Compare the image size with the declared size.

        Args:
            path: The staged PNG.

        Returns:
            The size mismatch, or ``None`` when it is within tolerance.

        """
        width, height = self.shot.width, self.shot.height
        if width is None or height is None:
            return None
        problem = self.read_problem(path)
        if problem:
            return problem
        with Image.open(path) as img:
            actual = img.size
        want = (width * _SCALE, height * _SCALE)
        slack = self.shot.size_tolerance * _SCALE
        if abs(actual[0] - want[0]) > slack or abs(actual[1] - want[1]) > slack:
            return (
                f"size {actual[0]}x{actual[1]} px, expected "
                f"{want[0]}x{want[1]} px (declared {width}x{height} pt)"
            )
        return None

    @staticmethod
    def blank_problem(path: Path) -> str | None:
        """
        Detect an image made of one single colour.

        Args:
            path: The staged PNG.

        Returns:
            A message when blank, else ``None``.

        """
        problem = StagedImageValidator.read_problem(path)
        if problem:
            return problem
        with Image.open(path) as img:
            colours = img.convert("RGBA").getcolors(maxcolors=1)
        if colours is not None:
            return "image is blank (a single colour)"
        return None

    @staticmethod
    def pixel_size(path: Path) -> tuple[int, int]:
        """
        Return the image size in pixels.

        Args:
            path: The staged PNG.

        Returns:
            Width and height in pixels.

        """
        with Image.open(path) as img:
            return img.size


@dataclass
class PromoteReport:
    """
    What a promotion did, by Shot id.

    Args:
        copied: Shots whose docs image was replaced.
        unchanged: Shots whose pixels already matched.
        skipped: Shots that were not valid or have no staged image.

    """

    #: Shots whose docs image was replaced.
    copied: list[str] = field(default_factory=list)
    #: Shots whose pixels already matched.
    unchanged: list[str] = field(default_factory=list)
    #: Shots that were not valid or have no staged image.
    skipped: list[str] = field(default_factory=list)


class Promoter:
    """
    Copy valid staged images into the docs when their pixels changed.

    Args:
        staged_dir: Directory of ``<id>.png`` staged images.
        static_dir: The documentation image directory.
        shotlist: Maps Shot ids to documentation file names.

    """

    def __init__(self, staged_dir: Path, static_dir: Path, shotlist: ShotList) -> None:
        """
        Store the directories.

        Args:
            staged_dir: Directory of ``<id>.png`` staged images.
            static_dir: The documentation image directory.
            shotlist: Maps Shot ids to documentation file names.

        """
        #: Directory of staged images.
        self.staged_dir = staged_dir
        #: The documentation image directory.
        self.static_dir = static_dir
        #: Maps Shot ids to documentation file names.
        self.shotlist = shotlist

    def promote(self, ids: Sequence[str], valid: Mapping[str, bool]) -> PromoteReport:
        """
        Promote the valid staged images among ``ids``.

        Args:
            ids: Shot ids to consider.
            valid: Whether each Shot's staged image may be promoted.

        Returns:
            Which Shots were copied, left unchanged, or skipped.

        Side Effects:
            Copies changed images into the static directory and sets the
            mtime of unchanged ones to now. A skipped Shot's file is never
            touched.

        """
        report = PromoteReport()
        for shot_id in ids:
            src = self.staged_dir / f"{shot_id}.png"
            if not valid.get(shot_id, False) or not src.is_file():
                report.skipped.append(shot_id)
                continue
            dst = self.static_dir / self.shotlist.get(shot_id).file
            if dst.is_file() and self._same_pixels(src, dst):
                os.utime(dst)
                report.unchanged.append(shot_id)
                continue
            self._replace(src, dst)
            report.copied.append(shot_id)
        return report

    def _same_pixels(self, src: Path, dst: Path) -> bool:
        """
        Compare two images' pixels; an unreadable file counts as different.

        Args:
            src: The staged image.
            dst: The existing docs image.

        Returns:
            Whether the pixels match.

        """
        try:
            return self._pixel_hash(src) == self._pixel_hash(dst)
        except (OSError, ValueError, Image.DecompressionBombError):
            return False

    def _replace(self, src: Path, dst: Path) -> None:
        """
        Copy ``src`` over ``dst`` through a temporary file and a rename.

        Args:
            src: The staged image.
            dst: The docs image to replace.

        Side Effects:
            Creates the static directory; writes and removes a temporary
            file beside ``dst``; the original survives a failed copy.

        """
        self.static_dir.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.tmp")
        try:
            shutil.copyfile(src, tmp)
            tmp.replace(dst)
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _pixel_hash(path: Path) -> str:
        """
        Hash an image's RGBA pixels, ignoring PNG metadata.

        Args:
            path: The image.

        Returns:
            The hex digest.

        """
        with Image.open(path) as img:
            rgba = img.convert("RGBA")
            digest = hashlib.sha256(f"{rgba.size}{rgba.mode}".encode())
            digest.update(rgba.tobytes())
            return digest.hexdigest()
