"""
Real-screen smoke test for qtscreenshotter (ADR 0036, D10).

It opens the app on the real display against a read-only Snapshot of the
live database, so it runs only when ``QTSCREENSHOTTER_SMOKE=1`` is set.
"""
# ruff: noqa: S101

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image
from qtscreenshotter.shotlist import ShotList

#: The repository root (the CLI runs from here).
REPO = Path(__file__).resolve().parent.parent

#: Where the capture command stages its images.
STAGED = REPO / ".qtscreenshotter" / "staged"

#: Variables ``tests/conftest.py`` points at temporary paths for unit tests.
_TEST_PATH_VARS = ("AENGLISC_TOOLKIT_DB_PATH", "AENGLISC_TOOLKIT_DATA_PATH")


def real_env() -> dict[str, str]:
    """
    Return the environment without the unit-test overrides.

    ``QT_QPA_PLATFORM`` is dropped so Qt uses the real display, and data
    paths conftest set to temporary files are dropped so the capture
    snapshots the live database through its normal path.
    """
    temp = str(Path(tempfile.gettempdir()).resolve())
    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    for name in _TEST_PATH_VARS:
        value = env.get(name)
        if value and str(Path(value).resolve()).startswith(temp):
            del env[name]
    return env


@pytest.mark.screenshots
@pytest.mark.skipif(
    os.environ.get("QTSCREENSHOTTER_SMOKE") != "1",
    reason="needs a real display and Screen Recording permission",
)
def test_capture_light_on_real_screen() -> None:
    shot = ShotList.load(REPO / "doc" / "screenshots.toml").get("light")
    assert shot.width is not None
    assert shot.height is not None
    staged = STAGED / "light.png"
    staged.unlink(missing_ok=True)
    env = real_env()
    cli = Path(sys.executable).with_name("qtscreenshotter")
    result = subprocess.run(
        [str(cli), "capture", "--only", "light"],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert staged.is_file()
    with Image.open(staged) as image:
        assert image.size == (shot.width * 2, shot.height * 2)
