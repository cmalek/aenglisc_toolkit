"""Filter and sort proxy for the Remembered Annotations dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
)

from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
)
from oeapp.utils import fold_for_search

if TYPE_CHECKING:
    from collections.abc import Sequence

#: Index of the POS column.
_POS_COLUMN: Final[int] = 1

#: Columns (Token, Root, Modern English) the text filter searches.
_SEARCH_COLUMNS: Final[tuple[int, ...]] = (0, 3, 4)

#: Header suffix for the ascending sort column.
_ASC_GLYPH: Final[str] = " ▴"

#: Header suffix for the descending sort column.
_DESC_GLYPH: Final[str] = " ▾"


class RememberedAnnotationProxy(QSortFilterProxyModel):
    """
    Filters remembered rows by folded text and POS and sorts them.

    The text filter is a literal, Old English-folded substring match on
    Token, Root and Modern English. The POS filter compares the stored POS
    letter. A blank POS sorts after every other value when ascending (and so
    first when descending). The header of the sorted column carries a glyph.

    Args:
        parent: Optional Qt parent.

    """

    def __init__(self, parent: Any = None) -> None:
        """
        Create an unfiltered proxy sorting by ``SORT_ROLE``.

        Args:
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        #: Folded query text.
        self._text: str = ""
        #: POS letter to keep, or ``None`` for all.
        self._pos: str | None = None
        #: Folded searchable text per source row, built lazily.
        self._folded: dict[int, tuple[str, ...]] = {}
        self.setSortRole(RememberedAnnotationTableModel.SORT_ROLE)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def setSourceModel(self, source_model: QAbstractItemModel) -> None:  # noqa: N802
        """
        Set the source model and track resets so the fold cache stays valid.

        Args:
            source_model: Model to wrap.

        """
        super().setSourceModel(source_model)
        self._folded.clear()
        for signal in (
            source_model.modelAboutToBeReset,
            source_model.modelReset,
            source_model.layoutChanged,
            source_model.rowsInserted,
            source_model.rowsRemoved,
            source_model.dataChanged,
        ):
            signal.connect(self._folded.clear)

    def set_text(self, text: str) -> None:
        """
        Set the text query and refilter.

        Args:
            text: Raw query; folded here. Empty matches everything.

        """
        self.beginFilterChange()
        self._text = fold_for_search(text)
        self.endFilterChange()

    def set_pos(self, code: str | None) -> None:
        """
        Set the POS filter and refilter.

        Args:
            code: POS letter to keep, or ``None`` for all.

        """
        self.beginFilterChange()
        self._pos = code or None
        self.endFilterChange()

    def filterAcceptsRow(  # noqa: N802
        self,
        source_row: int,
        source_parent: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Accept rows matching both the POS and the text filter.

        Args:
            source_row: Row in the source model.
            source_parent: Parent index in the source model.

        Returns:
            Whether the row is shown.

        """
        source = self.sourceModel()
        if source is None:
            return True
        if self._pos is not None:
            index = source.index(source_row, _POS_COLUMN, source_parent)
            if index.data(RememberedAnnotationTableModel.POS_CODE_ROLE) != self._pos:
                return False
        if not self._text:
            return True
        return any(self._text in s for s in self._folded_row(source_row, source))

    def _folded_row(self, source_row: int, source: QAbstractItemModel) -> Sequence[str]:
        """
        Return the folded searchable strings of a source row.

        Args:
            source_row: Row in the source model.
            source: The source model.

        Returns:
            Folded Token, Root and Modern English text.

        """
        cached = self._folded.get(source_row)
        if cached is None:
            cached = tuple(
                fold_for_search(source.index(source_row, c).data())
                for c in _SEARCH_COLUMNS
            )
            self._folded[source_row] = cached
        return cached

    def lessThan(  # noqa: N802
        self,
        left: QModelIndex | QPersistentModelIndex,
        right: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """
        Order two rows, keeping a blank POS after all others.

        Args:
            left: Left source index.
            right: Right source index.

        Returns:
            Whether ``left`` sorts before ``right`` (ascending).

        """
        if left.column() == _POS_COLUMN:
            role = RememberedAnnotationTableModel.POS_CODE_ROLE
            left_blank = not left.data(role)
            right_blank = not right.data(role)
            if left_blank or right_blank:
                return right_blank and not left_blank
        return super().lessThan(left, right)

    def sort(
        self,
        column: int,
        order: Qt.SortOrder = Qt.SortOrder.AscendingOrder,
    ) -> None:
        """
        Sort and repaint the header glyph.

        Args:
            column: Column to sort by.
            order: Sort direction.

        """
        super().sort(column, order)
        self.headerDataChanged.emit(
            Qt.Orientation.Horizontal, 0, self.columnCount() - 1
        )

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """
        Return the header, with a glyph on the sorted column.

        Args:
            section: Column number.
            orientation: Header orientation.
            role: Item data role.

        Returns:
            The header text (with sort glyph when sorted), or other data.

        """
        value = super().headerData(section, orientation, role)
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
            and isinstance(value, str)
            and section == self.sortColumn()
        ):
            ascending = self.sortOrder() == Qt.SortOrder.AscendingOrder
            return value + (_ASC_GLYPH if ascending else _DESC_GLYPH)
        return value
