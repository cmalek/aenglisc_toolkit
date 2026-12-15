"""Incremental reader for the JSON-lines application log."""

import json
import os
from collections import deque
from typing import TYPE_CHECKING, Any

from oeapp.models.log_entry import MAX_LOG_ROWS

if TYPE_CHECKING:
    from pathlib import Path


class LogTail:
    """
    Read a JSON-lines log file, then follow it as it grows.

    Only complete (newline-terminated) lines are consumed, so a line being
    written when :meth:`poll` runs is picked up by the next poll. Truncation,
    shrinkage and rotation (changed inode) trigger a full reload.

    Args:
        path: The log file to read.

    """

    def __init__(self, path: "Path") -> None:
        """
        Initialize the tail reader.

        Args:
            path: The log file to read.

        """
        #: The log file being followed.
        self.path: Path = path
        #: Byte offset of the first unconsumed byte.
        self._offset: int = 0
        #: Inode of the file at the last read, if known.
        self._inode: int | None = None

    @staticmethod
    def _parse(raw: bytes) -> dict[str, Any] | None:
        """
        Parse one raw line into a JSON object.

        Args:
            raw: The raw line bytes.

        Returns:
            The decoded dict, or ``None`` for blank, invalid or non-object lines.

        """
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            return None
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return None
        return data if isinstance(data, dict) else None

    def _parse_all(self, lines: "list[bytes] | deque[bytes]") -> list[dict[str, Any]]:
        """
        Parse many raw lines, dropping the unparseable ones.

        Args:
            lines: Raw lines.

        Returns:
            The parsed records, in order.

        """
        parsed = (self._parse(line) for line in lines)
        return [p for p in parsed if p is not None]

    def load_initial(self) -> list[dict[str, Any]]:
        """
        Load the last ``MAX_LOG_ROWS`` records and remember the file position.

        Side Effects:
            Updates the remembered byte offset and inode.

        Returns:
            Parsed records, oldest first; empty if the file is missing or
            unreadable.

        """
        tail: deque[bytes] = deque(maxlen=MAX_LOG_ROWS)
        offset = 0
        try:
            with self.path.open("rb") as fh:
                inode = os.fstat(fh.fileno()).st_ino
                for line in fh:
                    if not line.endswith(b"\n"):
                        break
                    offset += len(line)
                    tail.append(line)
        except OSError:
            return []
        self._offset = offset
        self._inode = inode
        return self._parse_all(tail)

    def poll(self) -> tuple[list[dict[str, Any]], bool]:
        """
        Return records appended since the previous call.

        Side Effects:
            Advances the remembered byte offset; may update the inode.

        Returns:
            ``(records, reset)``. ``reset`` is ``True`` when the file was
            truncated, shrank or was replaced, in which case ``records`` is a
            full reload of the last ``MAX_LOG_ROWS`` records.

        """
        try:
            st = self.path.stat()
            if st.st_ino != self._inode or st.st_size < self._offset:
                return self.load_initial(), True
            if st.st_size == self._offset:
                return [], False
            with self.path.open("rb") as fh:
                fh.seek(self._offset)
                data = fh.read()
        except OSError:
            return [], False
        end = data.rfind(b"\n")
        if end < 0:
            return [], False
        self._offset += end + 1
        return self._parse_all(data[: end + 1].splitlines()), False
