"""
Targeted text edits of the Shot List file (ADR 0036, D7).

``tomllib`` only reads, and re-dumping would destroy comments, so the
editor changes only the lines it must.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

#: Matches a ``[[shot]]`` header line.
_HEADER_RE = re.compile(r"^\s*\[\[shot\]\]\s*(#.*)?$")

#: Matches any table header line.
_TABLE_RE = re.compile(r"^\s*\[")


class ShotListEditor:
    """
    Rewrite the declared size of a Shot in place.

    Args:
        path: The Shot List file.

    """

    def __init__(self, path: Path) -> None:
        """
        Store the file path.

        Args:
            path: The Shot List file.

        """
        #: The Shot List file.
        self.path = path

    def set_size(self, shot_id: str, width: int, height: int) -> None:
        """
        Set ``width`` and ``height`` in one Shot's ``[[shot]]`` block.

        Args:
            shot_id: The exact Shot id.
            width: New width in points.
            height: New height in points.

        Raises:
            KeyError: If no block has exactly that id.

        Side Effects:
            Rewrites the Shot List file; every other line is preserved.

        """
        lines = self.path.read_text(encoding="utf-8").splitlines(keepends=True)
        start, end = self._block(lines, shot_id)
        values = {"width": width, "height": height}
        newline = "\n"
        for i in range(start, end):
            for key in list(values):
                if re.match(rf"^\s*{key}\s*=", lines[i]):
                    lines[i] = f"{key} = {values.pop(key)}\n"
        if values:
            at = self._insert_point(lines, start, end)
            lines[at:at] = [f"{k} = {v}{newline}" for k, v in values.items()]
        tmp = self.path.with_name(f".{self.path.name}.tmp")
        try:
            tmp.write_text("".join(lines), encoding="utf-8")
            tmp.replace(self.path)
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _block(lines: list[str], shot_id: str) -> tuple[int, int]:
        """
        Find the line range of a Shot's block.

        Args:
            lines: The file's lines.
            shot_id: The exact Shot id.

        Returns:
            ``(start, end)`` where ``start`` is the line after the header
            and ``end`` is the line of the next table header or the end.

        Raises:
            KeyError: If no block declares exactly that id.

        """
        id_re = re.compile(rf'^\s*id\s*=\s*"{re.escape(shot_id)}"\s*(#.*)?$')
        header = None
        for i, line in enumerate(lines):
            if _HEADER_RE.match(line):
                header = i
            elif header is not None and id_re.match(line.rstrip("\r\n")):
                end = next(
                    (j for j in range(i + 1, len(lines)) if _TABLE_RE.match(lines[j])),
                    len(lines),
                )
                return header + 1, end
        raise KeyError(shot_id)

    @staticmethod
    def _insert_point(lines: list[str], start: int, end: int) -> int:
        """
        Choose where to add missing keys: after the last key/value line.

        Args:
            lines: The file's lines.
            start: First line of the block.
            end: End of the block.

        Returns:
            The index to insert at.

        """
        last = start
        for i in range(start, end):
            if re.match(r"^\s*[A-Za-z_]\w*\s*=", lines[i]):
                last = i
        if lines[last].endswith("\n") is False:
            lines[last] += "\n"
        return last + 1
