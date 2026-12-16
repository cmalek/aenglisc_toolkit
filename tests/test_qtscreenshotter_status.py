"""Tests for the qtscreenshotter ``status`` command."""

from __future__ import annotations

import os
import subprocess
import time
from typing import TYPE_CHECKING

from qtscreenshotter.cli import main
from qtscreenshotter.scenes import scene
from qtscreenshotter.shotlist import Shot, ShotList
from qtscreenshotter.status import GitChangeClock, ShotStatus, StatusReporter

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import pytest

_STATIC = "doc/source/_static"


@scene("status-test-scene")
def _status_test_scene(ctx: object) -> None:
    return None


def _png(root: Path, name: str, mtime: float) -> None:
    path = root / _STATIC / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"png")
    os.utime(path, (mtime, mtime))


def _clock(value: float):  # noqa: ANN202
    def clock(paths: Sequence[Path]) -> float:
        return value

    return clock


def _report(root: Path, shot: Shot, clock_value: float) -> ShotStatus:
    reporter = StatusReporter(root, ShotList((shot,)), _clock(clock_value))
    return reporter.report()[0][1]


def test_missing_png_is_missing(tmp_path: Path) -> None:
    shot = Shot(id="a", file="screenshot-a.png", scene="status-test-scene")
    assert _report(tmp_path, shot, 100.0) is ShotStatus.MISSING


def test_no_scene_needs_scene(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png", 50.0)
    shot = Shot(id="a", file="screenshot-a.png")
    assert _report(tmp_path, shot, 100.0) is ShotStatus.NEEDS_SCENE
    unknown = Shot(id="a", file="screenshot-a.png", scene="nope")
    assert _report(tmp_path, unknown, 100.0) is ShotStatus.NEEDS_SCENE


def test_manual_is_manual(tmp_path: Path) -> None:
    shot = Shot(id="a", file="screenshot-a.png", kind="manual")
    assert _report(tmp_path, shot, 100.0) is ShotStatus.MANUAL


def test_png_older_than_clock_is_stale(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png", 50.0)
    shot = Shot(id="a", file="screenshot-a.png", scene="status-test-scene")
    assert _report(tmp_path, shot, 100.0) is ShotStatus.STALE


def test_png_newer_than_clock_is_fresh(tmp_path: Path) -> None:
    _png(tmp_path, "screenshot-a.png", 200.0)
    shot = Shot(id="a", file="screenshot-a.png", scene="status-test-scene")
    assert _report(tmp_path, shot, 100.0) is ShotStatus.FRESH


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_git_change_clock_uses_mtime_for_dirty_files(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    file = tmp_path / "a.txt"
    file.write_text("one", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-m", "x")
    clock = GitChangeClock(tmp_path)
    committed = clock.latest([file])
    assert committed > 0
    later = time.time() + 1000
    file.write_text("two", encoding="utf-8")
    os.utime(file, (later, later))
    assert clock.latest([file]) == later


def test_git_change_clock_untracked_path_is_zero(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    assert GitChangeClock(tmp_path).latest([tmp_path / "missing"]) == 0.0


def test_status_command_without_shotlist(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--repo", str(tmp_path), "status"]) == 1
    err = capsys.readouterr().err
    assert "doc/screenshots.toml" in err
    assert "bootstrap" in err


def test_image_clock_decides_image_age(tmp_path: Path) -> None:
    """An image committed after its sources is fresh whatever its mtime."""
    _png(tmp_path, "screenshot-a.png", 1.0)
    shot = Shot(id="a", file="screenshot-a.png", scene="status-test-scene")
    reporter = StatusReporter(
        tmp_path, ShotList((shot,)), _clock(50.0), lambda _png: 100.0
    )
    assert reporter.report()[0][1] is ShotStatus.FRESH
