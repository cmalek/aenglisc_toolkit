"""Remembered annotation management dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import (
    QEvent,
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QSize,
    Qt,
)
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import object_session

from oeapp.db import get_runtime_session
from oeapp.models import RememberedAnnotation
from oeapp.models.qt.remembered_annotation_proxy import RememberedAnnotationProxy
from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
)
from oeapp.models.remembered_annotation import AmbiguousRememberedSpellingError
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.ui.bottom_fade import BottomFade
from oeapp.ui.change_failure import dialog_not_saved_text
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.dialogs.remembered_cell_delegate import RememberedCellDelegate
from oeapp.ui.dialogs.remembered_filter_bar import RememberedFilterBar
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtGui import QPalette, QShowEvent

    from oeapp.ui.theming import Palette

#: Default column widths (Token, POS, Summary, Root); Modern English stretches.
COLUMN_WIDTHS: Final[tuple[int, ...]] = (110, 70, 140, 110)
#: Height of the table header in pixels.
HEADER_HEIGHT: Final[int] = 34
#: Horizontal padding of the heading, help line and filter row, in pixels.
SIDE_PAD: Final[int] = 20


class RememberedAnnotationsDialog(ThemedWidgetMixin, QDialog):
    """
    Manage remembered annotations for one scope.

    A heading and a scope-dependent help line sit above a filter row (search
    field and part-of-speech menu), a frameless table painted by
    :class:`RememberedCellDelegate` and a footer with New, Edit, Delete and
    Close. Return or Enter in the table or the search field edits the
    selected row and never closes the dialog; Up and Down in the search
    field move the selection.

    The selected entry is the table's current row, mapped through the proxy.
    It is kept by id across filter changes and reloads; when the filter hides
    it, the top visible row is selected instead. Edit and Delete are enabled
    only while an entry is selected.

    Args:
        project_id: Project scope to edit, or ``None`` for global entries.
        parent: Parent widget for the dialog.

    """

    #: Default dialog width in pixels.
    DIALOG_WIDTH: Final[int] = 920
    #: Default dialog height in pixels.
    DIALOG_HEIGHT: Final[int] = 600
    #: Smallest size the dialog asks for (still bounded by the screen).
    MINIMUM_SIZE: Final[QSize] = QSize(640, 420)
    #: In-dialog heading, the same for both scopes.
    HEADING_TEXT: Final[str] = "Remembered annotations"
    #: Help line of the global scope.
    GLOBAL_HELP_TEXT: Final[str] = (
        "Shared by every project. Applied when you choose Tools → Apply "
        "Remembered Annotations."
    )
    #: Help line of a project scope.
    PROJECT_HELP_TEXT: Final[str] = (
        "All remembered annotations (Project and Global) are applied when you "
        "choose Tools → Apply Remembered Annotations."
    )
    #: Empty-state text when the scope has no entries.
    NO_ENTRIES_TEXT: Final[str] = "No remembered annotations in this scope."
    #: Empty-state text when the filter hides every entry.
    NO_MATCH_TEXT: Final[str] = "No entries match the filter."

    def __init__(self, project_id: int | None, parent: QWidget | None = None) -> None:
        """
        Initialize the remembered-annotation management dialog.

        Args:
            project_id: Project scope to edit, or ``None`` for global entries.
            parent: Parent widget for the dialog.

        """
        super().__init__(parent)
        #: Project scope being managed, or ``None`` for global remembered entries.
        self.project_id = project_id
        #: Service used to persist remembered annotation edits.
        self.service = RememberedAnnotationService()
        #: Whether the first-show geometry has been applied.
        self._geometry_applied = False
        self._build()
        self._reload_entries()

    @property
    def title(self) -> str:
        """
        Return the dialog title for the current scope.

        Returns:
            The title string shown in the window chrome.

        """
        if self.project_id is None:
            return "Global Remembered Annotations"
        return "Project Remembered Annotations"

    def _build(self) -> None:
        """Build the heading, filter row, table area and footer."""
        self.setObjectName("remembered_dialog")
        self.setWindowTitle(self.title)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        layout.addWidget(self._build_filter_bar())
        layout.addWidget(self._build_table_area(), 1)
        layout.addWidget(self._build_footer())
        self.setTabOrder(self.filter_edit, self.filter_bar.pos_button)
        self.setTabOrder(self.filter_bar.pos_button, self.table)
        self.setTabOrder(self.table, self.new_button)

    def _build_header(self) -> QWidget:
        """
        Build the heading and the scope's help line.

        Returns:
            The header widget.

        """
        header = QWidget(self)
        box = QVBoxLayout(header)
        box.setContentsMargins(SIDE_PAD, 20, SIDE_PAD, 0)
        box.setSpacing(4)
        #: In-dialog heading.
        self.heading_label = QLabel(self.HEADING_TEXT, header)
        self.heading_label.setObjectName("remembered_heading")
        heading_font = QFont()
        heading_font.setPixelSize(18)
        heading_font.setWeight(QFont.Weight.DemiBold)
        self.heading_label.setFont(heading_font)
        box.addWidget(self.heading_label)
        help_text = (
            self.GLOBAL_HELP_TEXT if self.project_id is None else self.PROJECT_HELP_TEXT
        )
        #: Muted line saying how the scope's entries are applied.
        self.help_label = QLabel(help_text, header)
        self.help_label.setObjectName("remembered_help")
        self.help_label.setWordWrap(True)
        help_font = QFont()
        help_font.setPixelSize(12)
        self.help_label.setFont(help_font)
        box.addWidget(self.help_label)
        return header

    def _build_filter_bar(self) -> QWidget:
        """
        Build the filter row: search field and part-of-speech menu.

        Returns:
            The padded row holding the filter bar.

        """
        row = QWidget(self)
        box = QHBoxLayout(row)
        box.setContentsMargins(SIDE_PAD, 16, SIDE_PAD, 14)
        #: Search field and POS menu.
        self.filter_bar = RememberedFilterBar(row)
        #: The search field (kept name; an alias of ``filter_bar.search``).
        self.filter_edit = self.filter_bar.search
        self.filter_bar.text_changed.connect(self._on_filter_changed)
        self.filter_bar.pos_changed.connect(self._on_pos_changed)
        self.filter_edit.installEventFilter(self)
        box.addWidget(self.filter_bar)
        return row

    def _build_table_area(self) -> QWidget:
        """
        Build the table, the empty-state label and the bottom fade.

        Returns:
            The container holding them.

        """
        area = QWidget(self)
        box = QVBoxLayout(area)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self._build_table(area)
        box.addWidget(self.table, 1)
        self._build_empty_state(area)
        box.addWidget(self.empty_label, 1)
        #: Fade over the table's bottom edge while rows are hidden below.
        self.fade = BottomFade(area)
        self.fade.hide()
        self.fade.attach(self.table)
        return area

    def _build_table(self, parent: QWidget) -> None:
        """
        Build the table view over the filter/sort proxy and the source model.

        Args:
            parent: Container the table (and its fade) sit in.

        """
        #: Source model holding row snapshots.
        self.source_model = RememberedAnnotationTableModel(self)
        #: Proxy filtering by folded text and POS, sorting with OE collation.
        self.proxy = RememberedAnnotationProxy(self)
        self.proxy.setSourceModel(self.source_model)
        #: The frameless, gridless table of entries.
        self.table = QTableView(parent)
        self.table.setObjectName("remembered_table")
        self.table.setModel(self.proxy)
        #: Delegate painting every cell from the palette.
        self.delegate = RememberedCellDelegate(self.table)
        self.table.setItemDelegate(self.delegate)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._configure_headers()
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setMouseTracking(True)
        self.table.entered.connect(self._on_row_entered)
        self.table.viewportEntered.connect(self._clear_hover)
        self.table.viewport().installEventFilter(self)
        # A filter, sort or reload moves rows under a resting pointer.
        for signal in (
            self.proxy.layoutChanged,
            self.proxy.modelReset,
            self.proxy.rowsInserted,
            self.proxy.rowsRemoved,
        ):
            signal.connect(self._clear_hover)
        # Not ``activated``: it fires with ``doubleClicked`` (ADR 0034 D5).
        self.table.doubleClicked.connect(self._on_double_clicked)
        selection = self.table.selectionModel()
        selection.currentChanged.connect(self._on_current_changed)
        selection.selectionChanged.connect(self._on_selection_changed)

    def _configure_headers(self) -> None:
        """Fix the row height and style the column header's size and font."""
        rows = self.table.verticalHeader()
        rows.setVisible(False)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        rows.setMinimumSectionSize(RememberedCellDelegate.ROW_HEIGHT)
        rows.setDefaultSectionSize(RememberedCellDelegate.ROW_HEIGHT)
        header = self.table.horizontalHeader()
        self._apply_header_font()
        header.setFixedHeight(HEADER_HEIGHT)
        header.setHighlightSections(False)
        header.setSortIndicatorShown(True)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        for column, width in enumerate(COLUMN_WIDTHS):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(column, width)
        header.setSectionResizeMode(len(COLUMN_WIDTHS), QHeaderView.ResizeMode.Stretch)

    def _apply_header_font(self) -> None:
        """
        Set the column header's 11 px semibold, uppercase, spaced font.

        Side Effects:
            Sets the font on the header and on its viewport. The sections
            paint with the viewport's font, which a stylesheet polish fixes
            and a theme change resets, so this runs again on every theme
            change.

        """
        font = QFont()
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        header = self.table.horizontalHeader()
        header.setFont(font)
        header.viewport().setFont(font)

    def _build_empty_state(self, parent: QWidget) -> None:
        """
        Build the centered message shown in place of an empty table.

        Args:
            parent: Container the label sits in.

        """
        #: Message shown when there are no entries or the filter hides all.
        self.empty_label = QLabel(self.NO_ENTRIES_TEXT, parent)
        self.empty_label.setObjectName("remembered_empty")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont()
        font.setPointSizeF(13)
        self.empty_label.setFont(font)

    def _build_footer(self) -> QFrame:
        """
        Build the footer: New, Edit and Delete at the left, Close at the right.

        Returns:
            The footer frame.

        """
        #: Footer frame holding the action buttons.
        self.footer = QFrame(self)
        self.footer.setObjectName("remembered_footer")
        row = QHBoxLayout(self.footer)
        row.setContentsMargins(20, 12, 20, 12)
        row.setSpacing(8)
        #: Creates a new entry.
        self.new_button = self._footer_button("+ New", "primary", self._create_new)
        #: Edits the selected entry.
        self.edit_button = self._footer_button(
            "Edit…", "secondary", self._edit_selected
        )
        #: Deletes the selected entry after confirmation.
        self.delete_button = self._footer_button(
            "Delete", "danger-text", self._delete_selected
        )
        #: Closes the dialog; the dialog's default button.
        self.close_button = self._footer_button("Close", "secondary", self.accept)
        for button in (self.new_button, self.edit_button, self.delete_button):
            row.addWidget(button)
        row.addStretch(1)
        row.addWidget(self.close_button)
        self.close_button.setDefault(True)
        return self.footer

    def _footer_button(
        self, text: str, variant: str, slot: Callable[[], object]
    ) -> QPushButton:
        """
        Create one 36 px footer button.

        Args:
            text: Button label.
            variant: QSS ``variant`` property value.
            slot: Callable run when the button is clicked.

        Returns:
            The button, parented to the footer.

        """
        button = QPushButton(text, self.footer)
        font = QFont()
        font.setPointSizeF(13.5)
        # Font first: a later polish by the stylesheet restores the old font.
        button.setFont(font)
        set_style_property(button, "variant", variant)
        button.setFixedHeight(36)
        button.clicked.connect(slot)
        return button

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Size the dialog to the screen once, and focus the filter box.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        if not self._geometry_applied:
            self._geometry_applied = True
            fit = ScreenFit.for_widget(self)
            geometry = fit.default_geometry(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
            self.setMinimumSize(
                fit.bound_minimum(self.MINIMUM_SIZE).boundedTo(geometry.size())
            )
            self.setGeometry(geometry)
        self.filter_edit.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """
        Handle Esc (clear the filter first) and Return or Enter (edit).

        Return or Enter with the table or the search field focused edits the
        selected row, or does nothing when there is none; it never presses
        the default button. A focused footer button handles its own Return
        (``autoDefault``), so the event does not reach here.

        Args:
            event: The key event.

        """
        if event.key() == Qt.Key.Key_Escape and self.filter_edit.text():
            self.filter_edit.clear()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            self.focusWidget() in (self.table, self.filter_edit)
        ):
            # ``_edit_selected`` reads the current index, as ``_selected_entry``
            # does, and does nothing when there is none.
            self._edit_selected()
            event.accept()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Move the selection on Up/Down in the search field; clear hover on leave.

        Args:
            watched: The object the event is for.
            event: The event.

        Returns:
            ``True`` when an Up or Down key press in the search field was
            consumed, otherwise ``False``.

        """
        if (
            watched is self.filter_edit
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
        ):
            self._move_selection(-1 if event.key() == Qt.Key.Key_Up else 1)
            return True
        if watched is self.table.viewport() and event.type() == QEvent.Type.Leave:
            self._clear_hover()
        return super().eventFilter(watched, event)

    def _move_selection(self, step: int) -> None:
        """
        Move the selection up or down, staying within the visible rows.

        With nothing selected, Down selects the first row and Up the last.

        Args:
            step: ``-1`` for up, ``+1`` for down.

        """
        count = self.proxy.rowCount()
        if count == 0:
            return
        index = self.table.currentIndex()
        current = index.row() if index.isValid() else (-1 if step > 0 else count)
        self._select_row(max(0, min(count - 1, current + step)))

    def _clear_hover(self, *_args: object) -> None:
        """
        Forget the hovered row and repaint.

        Runs when the pointer leaves the rows (the viewport, or into its empty
        space below the last row) and when the proxy's rows change.

        Args:
            *_args: Ignored signal arguments.

        """
        self.delegate.set_hover_row(-1)
        self.table.viewport().update()

    def _on_row_entered(self, index: QModelIndex) -> None:
        """
        Record the row under the mouse so the whole row paints hovered.

        Args:
            index: The cell the mouse entered.

        """
        self.delegate.set_hover_row(index.row())
        self.table.viewport().update()

    def on_theme_changed(self, palette: QPalette | Palette) -> None:  # noqa: ARG002
        """
        Restore the header font and repaint the cells and the fade.

        Args:
            palette: The newly active palette (unused; painters read the theme).

        """
        self._apply_header_font()
        self.table.viewport().update()
        self.fade.update()

    def _on_filter_changed(self, text: str) -> None:
        """
        Apply the filter text to the proxy.

        Args:
            text: Raw text from the filter box; the proxy folds it.

        """
        self._refilter(lambda: self.proxy.set_text(text))

    def _on_pos_changed(self, code: str | None) -> None:
        """
        Apply the part-of-speech filter to the proxy.

        Args:
            code: Stored POS letter to keep, or ``None`` for every POS.

        """
        self._refilter(lambda: self.proxy.set_pos(code))

    def _refilter(self, apply: Callable[[], None]) -> None:
        """
        Change the filter and choose the selection explicitly afterwards.

        The selected entry stays selected while it is visible (found by id);
        otherwise the top visible row is selected, or nothing when no row
        shows. Qt's own choice of a "next" row is never kept.

        Args:
            apply: Changes the proxy's filter.

        """
        kept = self._current_entry_id()
        apply()
        self._update_empty_state()
        row = self._row_for_id(kept)
        if row is None and self.proxy.rowCount() > 0:
            row = 0
        self._select_row(row)

    def _update_empty_state(self) -> None:
        """Show the right empty-state label and hide the table when nothing shows."""
        total = self.source_model.rowCount()
        shown = self.proxy.rowCount()
        self.empty_label.setText(
            self.NO_ENTRIES_TEXT if total == 0 else self.NO_MATCH_TEXT
        )
        self.empty_label.setVisible(shown == 0)
        self.table.setVisible(shown > 0)

    def _reload_entries(self) -> None:
        """
        Reload remembered entries for the current scope into the table.

        Side Effects:
            Re-selects the previously selected entry by id (and scrolls it into
            view), or clears the selection when it is gone.

        """
        kept = self._current_entry_id()
        session = get_runtime_session()
        self.source_model.reload(
            RememberedAnnotation.list_for_scope(self.project_id, session=session)
        )
        self._update_empty_state()
        self._select_entry_by_id(kept)

    def _row_entry_id(self, row: int) -> int | None:
        """
        Return the entry id shown in a proxy row.

        Args:
            row: Row in the proxy (view) model.

        Returns:
            The entry id, or ``None`` when the row does not exist.

        """
        source = self.proxy.mapToSource(self.proxy.index(row, 0))
        if not source.isValid():
            return None
        return self.source_model.row_id(source.row())

    def _row_for_id(self, entry_id: int | None) -> int | None:
        """
        Return the visible proxy row showing an entry.

        Args:
            entry_id: Entry to look for, or ``None``.

        Returns:
            The proxy row, or ``None`` when the entry is not visible.

        """
        if entry_id is None:
            return None
        for row in range(self.proxy.rowCount()):
            if self._row_entry_id(row) == entry_id:
                return row
        return None

    def _current_entry_id(self) -> int | None:
        """
        Return the id of the selected entry: the current row via the proxy.

        Returns:
            The entry id, or ``None`` when no row is current.

        """
        index = self.table.currentIndex()
        if not index.isValid():
            return None
        return self._row_entry_id(index.row())

    def _select_row(self, row: int | None) -> None:
        """
        Select one proxy row and scroll it into view, or clear the selection.

        Args:
            row: Proxy row to select, or ``None`` to select nothing.

        """
        selection = self.table.selectionModel()
        if row is None:
            selection.clear()
        else:
            index = self.proxy.index(row, 0)
            selection.setCurrentIndex(
                index,
                QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows,
            )
            self.table.scrollTo(index)
        self._update_action_state()

    def _select_entry_by_id(self, entry_id: int | None) -> None:
        """
        Select an entry's row by id and scroll it into view.

        Args:
            entry_id: Entry to select; ``None``, or an entry that is not
                visible, clears the selection.

        """
        self._select_row(self._row_for_id(entry_id))

    def _on_current_changed(self, current: QModelIndex, *_args: object) -> None:
        """
        Keep the current row selected, so the highlight shows what Edit uses.

        Qt can move the current index without selecting (for example when the
        table first takes keyboard focus); the row is selected then.

        Args:
            current: The new current index.
            *_args: The previous index (ignored).

        """
        selection = self.table.selectionModel()
        if current.isValid() and not selection.isRowSelected(current.row()):
            selection.select(
                current,
                QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._update_action_state()

    def _on_selection_changed(self, *_args: object) -> None:
        """
        Drop the current index when its row is deselected.

        In single selection, Ctrl-click or Ctrl+Space deselects a row but
        leaves it current; clearing the current index keeps "the selected
        entry" (the current row) in step with the highlight. Clearing to an
        invalid index does not re-select anything in
        :meth:`_on_current_changed`.

        Args:
            *_args: Ignored signal arguments.

        """
        selection = self.table.selectionModel()
        current = selection.currentIndex()
        if current.isValid() and not selection.isRowSelected(current.row()):
            selection.setCurrentIndex(
                QModelIndex(), QItemSelectionModel.SelectionFlag.NoUpdate
            )
        self._update_action_state()

    def _update_action_state(self, *_args: object) -> None:
        """
        Enable Edit and Delete only while an entry is selected.

        Args:
            *_args: Ignored signal arguments.

        """
        selected = self._current_entry_id() is not None
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def _on_double_clicked(self, index: QModelIndex) -> None:
        """
        Select the double-clicked row and edit it.

        Args:
            index: The double-clicked cell.

        """
        self._select_row(index.row())
        self._edit_selected()

    def _selected_entry(self) -> RememberedAnnotation | None:
        """
        Return the currently selected remembered entry.

        Returns:
            The selected remembered annotation, or ``None`` when nothing valid
            is selected.

        """
        session = get_runtime_session()
        entry_id = self._current_entry_id()
        if entry_id is None:
            return None
        return RememberedAnnotation.get(entry_id, session=session)

    def _create_new(self) -> None:
        """Create a new remembered annotation entry."""
        session = get_runtime_session()
        token_text, accepted = QInputDialog.getText(
            self,
            "Remembered Token",
            "Token spelling:",
            text="",
        )
        if not accepted:
            return
        token_text = token_text.strip()
        if not token_text:
            QMessageBox.warning(self, "Invalid Token", "Token text cannot be empty.")
            return
        matches = RememberedAnnotation.matches_in_scope(
            token_text, self.project_id, session=session
        )
        if len(matches) > 1:
            spellings = " / ".join(entry.token_text for entry in matches)
            QMessageBox.warning(
                self,
                "Ambiguous Remembered Annotation",
                "These remembered annotations conflict, so a new one was not created:\n"
                f"{spellings}\n\nDelete one of them first.",
            )
            return
        if len(matches) == 1:
            QMessageBox.information(
                self,
                "Remembered Annotation",
                "A remembered annotation for this spelling already exists in this "
                "scope. Opening it for editing. The saved spelling stays as it is.",
            )
            self._open_editor(matches[0])
            return
        self._open_editor(RememberedAnnotation(token_text=token_text))

    def _edit_selected(self) -> None:
        """Edit the currently selected remembered annotation."""
        entry = self._selected_entry()
        if entry is None:
            return
        self._open_editor(entry)

    def _open_editor(self, entry: RememberedAnnotation) -> None:
        """
        Open the remembered entry editor modal.

        Args:
            entry: Remembered annotation entry to edit and persist on save.

        """
        modal = AnnotationModal(remembered_annotation=entry, parent=self)
        if modal.exec():
            try:
                saved = self.service.save_entry(
                    token_text=entry.token_text,
                    project_id=self.project_id,
                    field_data=entry.annotation_payload(),
                )
            except AmbiguousRememberedSpellingError as exc:
                QMessageBox.warning(
                    self,
                    "Ambiguous Remembered Annotation",
                    (
                        "These remembered annotations conflict, "
                        "so this one was not saved:\n"
                        f"{exc}\n\nDelete one of them first."
                    ),
                )
                return
            self._reload_entries()
            self._select_entry_by_id(saved.id)

    def _delete_selected(self) -> None:
        """
        Delete the currently selected remembered annotation with confirmation.

        Side Effects:
            Deletes and commits the entry, then selects the next row (the
            previous one when it was last; nothing when none is left). If the
            delete fails, rolls the session back and reports it without
            reloading; the entry stays listed and selected.

        Raises:
            Exception: The delete failed and there is no main window to report
                it through.

        """
        entry = self._selected_entry()
        if entry is None:
            return
        confirmed = QMessageBox.question(
            self,
            "Delete Remembered Annotation",
            f"Delete remembered annotation for '{entry.token_text}'?",
        )
        if confirmed != QMessageBox.StandardButton.Yes:
            return
        row = self.table.currentIndex().row()
        neighbour = self._row_entry_id(
            row + 1 if row + 1 < self.proxy.rowCount() else row - 1
        )
        session = object_session(entry)
        assert session is not None  # noqa: S101
        try:
            entry.delete()
            session.commit()
        except Exception as exc:
            session.rollback()
            app_context = getattr(self.parent(), "app_context", None)
            if app_context is None:
                raise
            app_context.failure_reporter.report(
                error=exc,
                action="Delete remembered annotation",
                text=dialog_not_saved_text("remembered annotation"),
                reload=False,
            )
            return
        self._reload_entries()
        self._select_entry_by_id(neighbour)
