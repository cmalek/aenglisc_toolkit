"""Search scope selection for the main window search bar."""

from __future__ import annotations

from enum import Enum


class SearchScope(Enum):
    """Which text a search covers; the value is the user-facing label."""

    #: Search the Old English text.
    OE_TEXT = "OE Text"
    #: Search the modern English translation text.
    MODERN_ENGLISH_TEXT = "ModE text"
    #: Search notes.
    NOTES = "Notes"
    #: Search everything.
    ALL = "All"

    @property
    def label(self) -> str:
        """
        Return the user-facing label.

        Returns:
            The label string shown in the scope selector.

        """
        return self.value

    @property
    def includes_old_english(self) -> bool:
        """
        Return whether this scope searches Old English text.

        Returns:
            True for OE text, notes and all.

        """
        return self in (SearchScope.OE_TEXT, SearchScope.NOTES, SearchScope.ALL)

    @property
    def includes_modern_english(self) -> bool:
        """
        Return whether this scope searches modern English text.

        Returns:
            True for modern English text and all.

        """
        return self in (SearchScope.MODERN_ENGLISH_TEXT, SearchScope.ALL)

    @classmethod
    def from_label(cls, label: str) -> SearchScope:
        """
        Look up a scope by its label.

        Args:
            label: The exact label string.

        Raises:
            ValueError: If no scope has that label.

        Returns:
            The matching scope.

        """
        return cls(label)
