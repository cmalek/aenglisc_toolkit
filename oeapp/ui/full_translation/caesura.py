"""Caesura gaps for verse lines, rendered by letter spacing (ADR 0030 D3)."""

import re

from PySide6.QtGui import QFont, QFontInfo, QFontMetricsF, QTextCharFormat

from oeapp.ui.full_translation.constants import (
    B_ONLY_INDENT_EM,
    CAESURA_EM,
    CAESURA_MIN_RUN,
)


class CaesuraSpacer:
    """
    Split verse lines at caesuras and format the gaps to a fixed em width.

    The source text keeps every space; only the letter spacing of a run changes
    so the run totals ``CAESURA_EM`` ems of the column font.

    Args:
        font: The pixel-sized font of the column the lines are shown in.

    """

    def __init__(self, font: QFont) -> None:
        """
        Measure the font's em and natural space width.

        Args:
            font: The pixel-sized font of the column.

        """
        #: Column font the gaps are measured in.
        self._font = font
        #: Em size in pixels.
        self._em: float = float(QFontInfo(font).pixelSize())
        #: Natural advance of one space in pixels.
        self._space: float = QFontMetricsF(font).horizontalAdvance(" ")
        #: Pattern for a caesura: a run of spaces between two non-spaces.
        self._pattern = re.compile(rf"(?<=\S)( {{{CAESURA_MIN_RUN},}})(?=\S)")

    def split(self, line: str) -> list[tuple[str, bool]]:
        """
        Split a line into plain and gap segments.

        Args:
            line: Verse line text.

        Returns:
            Ordered ``(text, is_gap)`` segments; gaps are caesura space runs.

        """
        segments: list[tuple[str, bool]] = []
        pos = 0
        for match in self._pattern.finditer(line):
            if match.start() > pos:
                segments.append((line[pos : match.start()], False))
            segments.append((match.group(1), True))
            pos = match.end()
        if pos < len(line):
            segments.append((line[pos:], False))
        return segments

    def gap_format(self, run_length: int) -> QTextCharFormat:
        """
        Build the format that makes a caesura run total ``CAESURA_EM`` ems.

        Args:
            run_length: Number of spaces in the run.

        Returns:
            A format with absolute letter spacing (negative for long runs).

        """
        return self._format(run_length, CAESURA_EM)

    def leading_format(self, run_length: int) -> QTextCharFormat:
        """
        Build the format that makes a leading run total ``B_ONLY_INDENT_EM`` ems.

        Args:
            run_length: Number of spaces in the run.

        Returns:
            A format with absolute letter spacing.

        """
        return self._format(run_length, B_ONLY_INDENT_EM)

    def _format(self, run_length: int, target_em: float) -> QTextCharFormat:
        """
        Build a letter-spacing format for a run.

        Args:
            run_length: Number of spaces in the run.
            target_em: Wanted total width in ems.

        Returns:
            The character format.

        """
        n = max(run_length, 1)
        per_char = (target_em * self._em - n * self._space) / n
        fmt = QTextCharFormat()
        fmt.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
        fmt.setFontLetterSpacing(per_char)
        return fmt
