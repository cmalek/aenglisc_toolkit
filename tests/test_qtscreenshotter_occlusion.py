"""Tests for the qtscreenshotter window-overlap check (ADR 0036, D1)."""
# ruff: noqa: S101

from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import QRect
from qtscreenshotter.worker.occlusion import WindowOcclusion

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS window list")

RECT = QRect(0, 0, 1000, 800)
OURS = 7


def win(pid: int, x: int = 0, *, layer: int = 0, width: int = 1000) -> dict:
    """Return a window-list entry."""
    return {
        "pid": pid,
        "layer": layer,
        "alpha": 1,
        "b": {"X": x, "Y": 0, "Width": width, "Height": 800},
    }


def problems(windows: list[dict]) -> list[str]:
    """Run the check over a fixed window list."""
    return WindowOcclusion(OURS).problems(RECT, windows)


def test_clear_when_only_our_window_is_in_view():
    """Nothing else overlapping means no problems."""
    assert problems([win(OURS), win(9, 5000)]) == []


def test_other_app_in_front_is_reported():
    """A foreign window listed above ours that overlaps the region blocks."""
    assert len(problems([win(9), win(OURS)])) == 1


def test_other_app_behind_ours_is_fine():
    """A foreign window below ours does not reach the image."""
    assert problems([win(OURS), win(9)]) == []


def test_other_app_in_front_but_elsewhere_is_fine():
    """A foreign window that does not overlap the region is ignored."""
    assert problems([win(9, 3000), win(OURS)]) == []


def test_menu_bar_and_dock_layers_are_ignored():
    """Only normal windows count, not system layers."""
    assert problems([win(9, layer=25), win(OURS)]) == []


def test_our_window_missing_means_another_space():
    """No window of ours on screen reports the Space case."""
    [reason] = problems([win(9)])
    assert "another Space" in reason
