"""Table model for the Remembered Annotations dialog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt

from oeapp.services.glossary import Glossary
from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from collections.abc import Sequence

    from oeapp.models.remembered_annotation import RememberedAnnotation

#: Shared collation helper (stateless).
_GLOSSARY: Final[Glossary] = Glossary()

#: Index of the POS column.
_POS_COLUMN: Final[int] = 1

#: Columns (Summary, Modern English) whose full text is the tooltip.
_TOOLTIP_COLUMNS: Final[frozenset[int]] = frozenset({2, 4})

#: Columns whose sort role uses Old English collation (Token, Root).
_COLLATED_COLUMNS: Final[frozenset[int]] = frozenset({0, 3})

#: Short display names for POS codes (keys mirror the highlight categories).
POS_SHORT_NAMES: Final[dict[str, str]] = {
    "N": "Noun",
    "V": "Verb",
    "A": "Adj",
    "R": "Pron",
    "D": "Det",
    "B": "Adv",
    "C": "Conj",
    "E": "Prep",
    "I": "Interj",
    "L": "Num",
}


@dataclass(frozen=True)
class RememberedRow:
    """Immutable snapshot of one remembered entry for display."""

    #: Database id of the entry.
    id: int
    #: Spelling the entry applies to.
    token_text: str
    #: Part-of-speech code or empty.
    pos: str
    #: One-line grammar summary.
    summary: str
    #: Root or empty.
    root: str
    #: Modern English meaning or empty.
    meaning: str

    def values(self) -> tuple[str, str, str, str, str]:
        """
        Return the five column texts in display order.

        Returns:
            Token, POS, summary, root and meaning.

        """
        return (self.token_text, self.pos, self.summary, self.root, self.meaning)


class RememberedAnnotationTableModel(QAbstractTableModel):
    """
    Read-only table of remembered annotations backed by row snapshots.

    Rows are detached from the ORM so the view never touches the session.

    Args:
        parent: Optional Qt parent.

    """

    #: Column headers.
    COLUMNS: Final[list[str]] = ["Token", "POS", "Summary", "Root", "Modern English"]
    #: Role returning the entry's database id.
    ENTRY_ID_ROLE: Final = Qt.ItemDataRole.UserRole
    #: Role returning Old English-folded text of the requested column.
    FILTER_ROLE: Final = Qt.ItemDataRole.UserRole + 1
    #: Role returning a scalar the stock proxy can order.
    SORT_ROLE: Final = Qt.ItemDataRole.UserRole + 2
    #: Role returning the stored POS letter (any column).
    POS_CODE_ROLE: Final = Qt.ItemDataRole.UserRole + 3

    def __init__(self, parent: Any = None) -> None:
        """
        Create an empty model.

        Args:
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        #: Current row snapshots.
        self._rows: list[RememberedRow] = []

    def reload(self, entries: Sequence[RememberedAnnotation]) -> None:
        """
        Replace all rows from ORM entries.

        Args:
            entries: Entries in any order; the view sorts.

        """
        self.reload_rows(
            [
                RememberedRow(
                    id=entry.id,
                    token_text=entry.token_text,
                    pos=entry.pos or "",
                    summary=entry.summary,
                    root=entry.root or "",
                    meaning=entry.modern_english_meaning or "",
                )
                for entry in entries
            ]
        )

    def reload_rows(self, rows: Sequence[RememberedRow]) -> None:
        """
        Replace all rows and reset the model once.

        Args:
            rows: New row snapshots.

        """
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def row_id(self, source_row: int) -> int | None:
        """
        Return the entry id for a source row.

        Args:
            source_row: Row in this (source) model.

        Returns:
            The database id, or ``None`` when the row is out of range.

        """
        if 0 <= source_row < len(self._rows):
            return self._rows[source_row].id
        return None

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Return the number of rows.

        Args:
            parent: Parent index; a valid parent has no children.

        Returns:
            Row count.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        """
        Return the number of columns.

        Args:
            parent: Parent index; a valid parent has no children.

        Returns:
            Column count.

        """
        if parent is not None and parent.isValid():
            return 0
        return len(self.COLUMNS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return column header text.

        Args:
            section: Column number.
            orientation: Header orientation.
            role: Item data role.

        Returns:
            The header string for horizontal display headers, else ``None``.

        """
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
            and 0 <= section < len(self.COLUMNS)
        ):
            return self.COLUMNS[section]
        return None

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return display, tooltip, id, POS-code, filter or sort data for a cell.

        Args:
            index: Cell index.
            role: Item data role.

        Returns:
            The value for ``role``, or ``None``.

        """
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        column = index.column()
        raw = row.values()[column]
        text = POS_SHORT_NAMES.get(raw, "") if column == _POS_COLUMN else raw
        if role == Qt.ItemDataRole.DisplayRole:
            return text
        if role == Qt.ItemDataRole.ToolTipRole:
            return text if column in _TOOLTIP_COLUMNS else None
        if role == self.SORT_ROLE:
            return self._sort_value(column, text)
        if role == self.FILTER_ROLE:
            return normalize_old_english(raw) or ""
        return {self.ENTRY_ID_ROLE: row.id, self.POS_CODE_ROLE: row.pos}.get(role)

    @staticmethod
    def _sort_value(column: int, text: str) -> str:
        """
        Return the scalar a stock proxy can order for one cell.

        Args:
            column: Column number.
            text: Display text of the cell.

        Returns:
            Fixed-width collation string for Token and Root, else the text.

        """
        if column not in _COLLATED_COLUMNS:
            return text
        # Fixed width 7 covers the 999 escape and any ord(); a stock proxy
        # cannot order tuples, but it orders these strings.
        return "".join(f"{n:07d}" for n in _GLOSSARY.sort_key(text, ""))
