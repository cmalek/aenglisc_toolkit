"""
Detect when the app window is not what the screen is showing (ADR 0036, D1).

``QScreen.grabWindow`` reads whatever the display shows. If the app's window is
on another macOS Space, or another application's window covers it, the image
holds that other content, which may be private. macOS lists the windows on the
visible Space front to back, so the check is made from that list.
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PySide6.QtCore import QRect

#: JXA that prints the on-screen windows, front to back, as JSON.
WINDOW_LIST_SCRIPT = """
ObjC.import('CoreGraphics');
var raw = $.CGWindowListCopyWindowInfo(17, 0);
var list = ObjC.deepUnwrap(ObjC.castRefToObject(raw));
JSON.stringify(list.map(function (w) {
  return {pid: w.kCGWindowOwnerPID, layer: w.kCGWindowLayer,
          alpha: w.kCGWindowAlpha, b: w.kCGWindowBounds};
}));
"""

#: Seconds to wait for ``osascript`` to list the windows.
LIST_TIMEOUT_S = 10


class OcclusionError(RuntimeError):
    """Raised when the window list cannot be read."""


class WindowOcclusion:
    """
    Report what keeps this process's window from showing in a screen region.

    Args:
        pid: The process id whose windows should be visible.

    """

    def __init__(self, pid: int) -> None:
        """
        Store the process id.

        Args:
            pid: The process id whose windows should be visible.

        """
        #: The process id whose windows should be visible.
        self.pid = pid

    @staticmethod
    def list_windows() -> list[dict[str, Any]]:
        """
        Return the on-screen windows, frontmost first.

        Returns:
            One dict per window with ``pid``, ``layer``, ``alpha`` and ``b``
            (bounds in points: ``X``, ``Y``, ``Width``, ``Height``).

        Raises:
            OcclusionError: If ``osascript`` fails or prints something else.

        """
        try:
            result = subprocess.run(
                ["/usr/bin/osascript", "-l", "JavaScript", "-e", WINDOW_LIST_SCRIPT],
                capture_output=True,
                text=True,
                timeout=LIST_TIMEOUT_S,
                check=True,
            )
            windows = json.loads(result.stdout)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            msg = f"Cannot list the on-screen windows to check for overlap: {exc}"
            raise OcclusionError(msg) from exc
        return list(windows)

    def problems(
        self, rect: QRect, windows: list[dict[str, Any]] | None = None
    ) -> list[str]:
        """
        Return why ``rect`` would not show only this app, or an empty list.

        Only normal windows (layer 0) count; the menu bar and Dock do not.

        Args:
            rect: The region to capture, in global points.

        Args:
            windows: Window list to use; defaults to the live one.

        Returns:
            Human-readable reasons, empty when the region shows only this app.

        """
        if sys.platform != "darwin":
            return []
        found = self.list_windows() if windows is None else windows
        normal = [w for w in found if w.get("layer") == 0 and w.get("alpha", 1) > 0]
        ours = [i for i, w in enumerate(normal) if w.get("pid") == self.pid]
        if not ours:
            return [
                (
                    "The app window is not on the visible desktop (it is probably "
                    "on another Space or a full-screen app is showing)"
                )
            ]
        # Anything in front of our rearmost window that overlaps the region.
        rearmost = ours[-1]
        return [
            f"a window of process {w['pid']} is in front of the app"
            for w in normal[:rearmost]
            if w.get("pid") != self.pid and self._overlaps(w["b"], rect)
        ]

    @staticmethod
    def _overlaps(bounds: dict[str, float], rect: QRect) -> bool:
        """
        Return whether window bounds intersect ``rect``.

        Args:
            bounds: ``X``, ``Y``, ``Width``, ``Height`` in points.
            rect: The region in global points.

        Returns:
            True if they share any area.

        """
        return (
            bounds["X"] < rect.x() + rect.width()
            and bounds["X"] + bounds["Width"] > rect.x()
            and bounds["Y"] < rect.y() + rect.height()
            and bounds["Y"] + bounds["Height"] > rect.y()
        )
