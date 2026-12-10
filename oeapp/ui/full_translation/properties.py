"""Custom ``QTextFormat`` property ids used by the Full Translation views."""

from typing import Final

from PySide6.QtGui import QTextFormat

#: Custom property to store sentence ID in text fragments
SENTENCE_ID_PROPERTY: Final[int] = QTextFormat.UserProperty + 10  # type: ignore[attr-defined]
#: Note id property.
NOTE_ID_PROPERTY: Final[int] = QTextFormat.UserProperty + 13  # type: ignore[attr-defined]
#: Column a fragment belongs to (a ``Column`` value).
COLUMN_PROPERTY: Final[int] = QTextFormat.UserProperty + 15  # type: ignore[attr-defined]
#: Marks gutter text.
GUTTER_PROPERTY: Final[int] = QTextFormat.UserProperty + 16  # type: ignore[attr-defined]
#: The token's database id (``TOKEN_INDEX_PROPERTY`` holds only ``order_index``).
TOKEN_ID_PROPERTY: Final[int] = QTextFormat.UserProperty + 17  # type: ignore[attr-defined]
