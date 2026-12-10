"""View modes and column identities of the Full Translation table."""

from enum import Enum


class Column(Enum):
    """A column of the Full Translation table."""

    #: The paragraph-number gutter.
    GUTTER = "gutter"
    #: The Old English column.
    OLD_ENGLISH = "old_english"
    #: The Modern English column.
    MODERN_ENGLISH = "modern_english"


class ViewMode(Enum):
    """
    Which content columns the table shows.

    Each member's value is its stable settings key.
    """

    #: Old English only.
    OLD_ENGLISH = "old_english"
    #: Old English beside Modern English.
    SIDE_BY_SIDE = "side_by_side"
    #: Modern English only.
    MODERN_ENGLISH = "modern_english"

    @property
    def columns(self) -> tuple[Column, ...]:
        """
        Return the content columns this mode shows, left to right.

        Returns:
            The content columns, without the gutter.

        """
        return {
            ViewMode.OLD_ENGLISH: (Column.OLD_ENGLISH,),
            ViewMode.SIDE_BY_SIDE: (Column.OLD_ENGLISH, Column.MODERN_ENGLISH),
            ViewMode.MODERN_ENGLISH: (Column.MODERN_ENGLISH,),
        }[self]

    @property
    def label(self) -> str:
        """
        Return the user-facing name of this mode.

        Returns:
            The label shown on the mode control.

        """
        return {
            ViewMode.OLD_ENGLISH: "Old English",
            ViewMode.SIDE_BY_SIDE: "Side by side",
            ViewMode.MODERN_ENGLISH: "Modern English",
        }[self]
