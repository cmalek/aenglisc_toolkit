"""Catalog of inline-highlight modes and their categories (ADR 0028)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final


class HighlightMode(StrEnum):
    """
    The inline highlight modes.

    The value doubles as the palette ``kind`` for category colours.
    """

    #: No highlighting.
    NONE = "none"
    #: Colour by part of speech.
    POS = "pos"
    #: Colour by grammatical case.
    CASE = "case"
    #: Colour by grammatical number.
    NUMBER = "number"

    @property
    def label(self) -> str:
        """
        Return the human-readable mode name.

        Returns:
            The label shown in the UI.

        """
        return _MODE_LABELS[self]


#: Human-readable label for each mode.
_MODE_LABELS: Final[dict[HighlightMode, str]] = {
    HighlightMode.NONE: "None",
    HighlightMode.POS: "Part of speech",
    HighlightMode.CASE: "Case",
    HighlightMode.NUMBER: "Number",
}


@dataclass(frozen=True)
class HighlightCategory:
    """
    One legend/hide-able highlight category.

    Args:
        key: Stable category key used by the legend and the hidden set.
        name: Display name.
        codes: Stored annotation codes belonging to this category.
        color_code: The stored code whose palette hue the swatch shows.

    """

    #: Stable category key.
    key: str
    #: Display name.
    name: str
    #: Stored annotation codes in this category.
    codes: frozenset[str]
    #: Stored code whose palette hue is used for the swatch.
    color_code: str


def _cat(key: str, name: str, *codes: str) -> HighlightCategory:
    """
    Build a category whose swatch code is its first code.

    Args:
        key: Stable category key.
        name: Display name.
        *codes: Stored annotation codes; the first is the swatch code.

    Returns:
        The frozen category.

    """
    return HighlightCategory(key, name, frozenset(codes), codes[0])


#: Part-of-speech categories, in legend order.
POS_CATEGORIES: Final[tuple[HighlightCategory, ...]] = (
    _cat("noun", "Noun", "N"),
    _cat("verb", "Verb", "V"),
    _cat("adjective", "Adjective", "A"),
    _cat("pronoun", "Pronoun", "R"),
    _cat("determiner", "Determiner/Article", "D"),
    _cat("adverb", "Adverb", "B"),
    _cat("conjunction", "Conjunction", "C"),
    _cat("preposition", "Preposition", "E"),
    _cat("interjection", "Interjection", "I"),
    _cat("number", "Number", "L"),
)
#: Case categories, in legend order.
CASE_CATEGORIES: Final[tuple[HighlightCategory, ...]] = (
    _cat("nominative", "Nominative", "n"),
    _cat("accusative", "Accusative", "a"),
    _cat("genitive", "Genitive", "g"),
    _cat("dative", "Dative", "d"),
    _cat("instrumental", "Instrumental", "i"),
)
#: Number categories, in legend order (plural covers ``p`` and ``pl``).
NUMBER_CATEGORIES: Final[tuple[HighlightCategory, ...]] = (
    _cat("singular", "Singular", "s"),
    _cat("dual", "Dual", "d"),
    HighlightCategory("plural", "Plural", frozenset({"p", "pl"}), "p"),
)
#: Categories per mode.
_BY_MODE: Final[dict[str, tuple[HighlightCategory, ...]]] = {
    HighlightMode.POS.value: POS_CATEGORIES,
    HighlightMode.CASE.value: CASE_CATEGORIES,
    HighlightMode.NUMBER.value: NUMBER_CATEGORIES,
}


class HighlightCategories:
    """Lookups over the highlight category catalog."""

    @staticmethod
    def categories(mode: HighlightMode) -> tuple[HighlightCategory, ...]:
        """
        Return the categories of a mode (empty for ``NONE``).

        Args:
            mode: The highlight mode.

        Returns:
            The categories in legend order.

        """
        return _BY_MODE.get(mode.value, ())

    @staticmethod
    def find(kind: str, code: str | None) -> HighlightCategory | None:
        """
        Return the category of ``kind`` containing a stored code.

        Args:
            kind: Mode value (``"pos"``, ``"case"``, ``"number"``).
            code: Stored annotation code.

        Returns:
            The category, or ``None`` for an unknown kind or code.

        """
        if code is None:
            return None
        for category in _BY_MODE.get(kind, ()):
            if code in category.codes:
                return category
        return None

    @staticmethod
    def key_for_code(mode: HighlightMode, code: str | None) -> str | None:
        """
        Return the category key for a stored code in a mode.

        Args:
            mode: The highlight mode.
            code: Stored annotation code.

        Returns:
            The category key, or ``None``.

        """
        category = HighlightCategories.find(mode.value, code)
        return category.key if category else None
