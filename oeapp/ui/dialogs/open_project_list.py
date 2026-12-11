"""Scriptorium project picker for the Open Project dialog (search, sort, list)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRectF,
    QSize,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.models.qt.project_table_model import ProjectTableModel
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.theming import Palette, set_style_property, theme
from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from PySide6.QtGui import QPalette


def fold_for_search(text: str | None) -> str:
    """
    Fold text so plain letters match Old English ones.

    Args:
        text: Text to fold.

    Returns:
        Lowercase text without diacritics, with ``æ`` as ``ae`` and ``þ`` as ``th``.

    """
    folded = normalize_old_english(text) or ""
    return folded.replace("æ", "ae").replace("þ", "th")


class SortMode(Enum):
    """
    How the project list is ordered.

    Args:
        menu_text: Text of the menu entry.
        header: Text of the list header (shown uppercase).
        short: Word in "Sorted by ...".
        column: Model column the proxy sorts on.
        order: Direction of the sort.

    """

    #: Newest modification first.
    MODIFIED = (
        "Date modified",
        "Recently modified",
        "date",
        1,
        Qt.SortOrder.DescendingOrder,
    )
    #: Newest creation first.
    CREATED = (
        "Date created",
        "Recently created",
        "created",
        2,
        Qt.SortOrder.DescendingOrder,
    )
    #: A to Z.
    NAME = ("Name", "Alphabetical", "name", 0, Qt.SortOrder.AscendingOrder)

    def __init__(
        self,
        menu_text: str,
        header: str,
        short: str,
        column: int,
        order: Qt.SortOrder,
    ) -> None:
        """
        Describe one ordering.

        Args:
            menu_text: Text of the menu entry.
            header: Text of the list header (shown uppercase).
            short: Word in "Sorted by ...".
            column: Model column the proxy sorts on.
            order: Direction of the sort.

        """
        #: Text of the menu entry.
        self.menu_text = menu_text
        #: Text of the list header.
        self.header = header
        #: Word in "Sorted by ...".
        self.short = short
        #: Model column the proxy sorts on.
        self.column = column
        #: Direction of the sort.
        self.order = order


class ProjectSearchProxy(QSortFilterProxyModel):
    """
    Sorted proxy that keeps rows whose name contains the folded query.

    Both the name and the query go through :func:`fold_for_search`, so
    ``aelfric`` finds ``Ælfric`` and ``seo`` finds ``Sēo``.

    Args:
        parent: Optional Qt parent.

    """

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Create the proxy.

        Args:
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        #: Folded query; empty keeps every row.
        self._query = ""
        self.setSortRole(ProjectTableModel.SORT_ROLE)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def set_query(self, text: str) -> None:
        """
        Filter by ``text``.

        Args:
            text: Raw text from the search field.

        Side Effects:
            Re-filters the rows.

        """
        self._query = fold_for_search(text.strip())
        self.invalidate()

    def filterAcceptsRow(  # noqa: N802
        self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex
    ) -> bool:
        """
        Accept a row whose folded name contains the query.

        Args:
            source_row: Row in the source model.
            source_parent: Parent in the source model.

        Returns:
            Whether the row stays visible.

        """
        index = self.sourceModel().index(source_row, 0, source_parent)
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        return self._query in fold_for_search(name)


@dataclass(frozen=True)
class RowMetrics:
    """Pixel geometry of one project row."""

    #: Row height including padding.
    height: int = 44
    #: Horizontal padding inside a row.
    pad_x: int = 14
    #: Corner radius of the hover and selection shapes.
    radius: int = 10


class ProjectRowDelegate(QStyledItemDelegate):
    """Paint a project as title left, dates right, with hover and selection."""

    #: Geometry shared by painting and ``sizeHint``.
    METRICS: Final[RowMetrics] = RowMetrics()
    #: Alpha (0-255) of the selected row's accent fill (about 12%).
    FILL_ALPHA: Final[int] = 31
    #: Alpha (0-255) of the selected row's accent ring (about 40%).
    RING_ALPHA: Final[int] = 102

    def sizeHint(  # noqa: N802
        self,
        option: QStyleOptionViewItem,  # noqa: ARG002
        index: QModelIndex | QPersistentModelIndex,  # noqa: ARG002
    ) -> QSize:
        """
        Return the fixed row size.

        Args:
            option: Style option (unused).
            index: Row index (unused).

        Returns:
            Width 0 (the view stretches it) and the row height.

        """
        return QSize(0, self.METRICS.height)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """
        Paint one row from the current palette.

        Args:
            painter: Painter to draw with.
            option: Style option carrying rect, state and font.
            index: Row index in the proxy.

        """
        palette = theme().current()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = float(self.METRICS.radius)
        if selected:
            fill = QColor(palette.accent)
            fill.setAlpha(self.FILL_ALPHA)
            ring = QColor(palette.accent)
            ring.setAlpha(self.RING_ALPHA)
            painter.setBrush(fill)
            painter.setPen(QPen(ring, 1))
            painter.drawRoundedRect(shape, radius, radius)
        elif hovered:
            painter.setBrush(QColor(palette.row_hover))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(shape, radius, radius)
        self._draw_texts(painter, option, index, palette, selected=selected)
        painter.restore()

    def _draw_texts(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        palette: Palette,
        *,
        selected: bool,
    ) -> None:
        """
        Draw the title at the left and the dates at the right.

        Args:
            painter: Painter to draw with.
            option: Style option carrying the row rect.
            index: Row index in the proxy.
            palette: Active palette.

        Keyword Args:
            selected: Whether the row is selected.

        """
        area = option.rect.adjusted(self.METRICS.pad_x, 0, -self.METRICS.pad_x, 0)
        dates_font = QFont(option.font)
        dates_font.setPointSizeF(12.5)
        painter.setFont(dates_font)
        painter.setPen(QColor(palette.muted))
        dates = str(index.data(ProjectTableModel.DATES_ROLE) or "")
        dates_width = painter.fontMetrics().horizontalAdvance(dates)
        painter.drawText(
            area, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, dates
        )
        title_font = QFont(option.font)
        title_font.setPointSizeF(14)
        title_font.setWeight(QFont.Weight.Medium if selected else QFont.Weight.Normal)
        painter.setFont(title_font)
        painter.setPen(QColor(palette.text_primary))
        title_area = area.adjusted(0, 0, -(dates_width + 16), 0)
        title = painter.fontMetrics().elidedText(
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            Qt.TextElideMode.ElideRight,
            title_area.width(),
        )
        painter.drawText(
            title_area,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )


class BottomFade(ThemedWidgetMixin, QWidget):
    """
    Soft fade into the dialog color, shown while more rows are hidden below.

    Args:
        parent: Widget the fade sits over.

    """

    #: Height of the fade in pixels.
    HEIGHT: Final[int] = 36

    def __init__(self, parent: QWidget) -> None:
        """
        Create the fade, transparent to the mouse.

        Args:
            parent: Widget the fade sits over.

        """
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(self.HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802, ARG002
        """
        Paint a gradient from clear to the dialog color.

        Args:
            event: The paint event (unused).

        """
        clear = QColor(theme().current().dialog)
        solid = QColor(clear)
        clear.setAlpha(0)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, clear)
        gradient.setColorAt(1, solid)
        painter = QPainter(self)
        painter.fillRect(self.rect(), gradient)
        painter.end()


class OpenProjectPicker(ThemedWidgetMixin, QWidget):
    """
    Title, search field, sort control and project list of the Open dialog.

    The most recent project is selected by default and the selection follows
    the filter: when the selected project is hidden, the top visible row is
    selected. Up and Down move the selection from the search field; Enter or a
    double-click on a row emits :attr:`open_requested`.

    Args:
        empty_text: Message shown when there are no projects at all.

    Keyword Args:
        parent: Optional parent widget.

    """

    #: Message when projects exist but the search hides all of them.
    NO_MATCH_TEXT: Final[str] = "No projects match"

    #: Emitted whenever the selected project may have changed.
    selection_changed = Signal()
    #: Emitted when the user asks to open the selected project.
    open_requested = Signal()

    def __init__(self, empty_text: str, *, parent: QWidget | None = None) -> None:
        """
        Build the header, list header and list.

        Args:
            empty_text: Message shown when there are no projects at all.

        Keyword Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        #: Message shown when there are no projects at all.
        self._empty_text = empty_text
        #: Current ordering.
        self._sort_mode = SortMode.MODIFIED
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 22, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        layout.addWidget(self._build_list_header())
        layout.addWidget(self._build_list_area(), 1)
        self.setTabOrder(self.filter_edit, self.view)
        self._apply_sort(SortMode.MODIFIED)
        self._update_empty_state()

    def _build_header(self) -> QWidget:
        """
        Build the title and search field.

        Returns:
            The header widget.

        """
        header = QWidget(self)
        box = QVBoxLayout(header)
        box.setContentsMargins(24, 0, 24, 0)
        box.setSpacing(14)
        title = QLabel("Open project", header)
        title.setObjectName("open_title")
        font = QFont()
        font.setPixelSize(18)
        font.setWeight(QFont.Weight.DemiBold)
        title.setFont(font)
        box.addWidget(title)
        #: Search field; typing filters the list live.
        self.filter_edit = QLineEdit(header)
        self.filter_edit.setObjectName("open_search")
        self.filter_edit.setPlaceholderText("Search projects…")
        self.filter_edit.setAccessibleName("Search projects")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setFixedHeight(38)
        field_font = QFont()
        field_font.setPointSizeF(13.5)
        self.filter_edit.setFont(field_font)
        self.filter_edit.textChanged.connect(self._on_filter_changed)
        self.filter_edit.returnPressed.connect(self._request_open)
        self.filter_edit.installEventFilter(self)
        box.addWidget(self.filter_edit)
        return header

    def _build_list_header(self) -> QWidget:
        """
        Build the "RECENTLY MODIFIED" label and the sort menu button.

        Returns:
            The list header widget.

        """
        row = QWidget(self)
        box = QHBoxLayout(row)
        box.setContentsMargins(24, 16, 24, 6)
        small = QFont()
        small.setPixelSize(11)
        small.setWeight(QFont.Weight.DemiBold)
        small.setCapitalization(QFont.Capitalization.AllUppercase)
        small.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.9)
        #: Left label naming the ordering.
        self.header_label = QLabel(row)
        self.header_label.setObjectName("open_list_header")
        self.header_label.setFont(small)
        box.addWidget(self.header_label)
        box.addStretch()
        #: Flat button opening the sort menu.
        self.sort_button = QToolButton(row)
        self.sort_button.setObjectName("open_sort_button")
        self.sort_button.setFont(small)
        self.sort_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.sort_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_button.setAccessibleName("Sort projects")
        set_style_property(self.sort_button, "variant", "sort")
        self.sort_button.setMenu(self._build_sort_menu())
        box.addWidget(self.sort_button)
        return row

    def _build_sort_menu(self) -> QMenu:
        """
        Build the exclusive sort menu.

        Returns:
            The menu, one checkable action per :class:`SortMode`.

        """
        menu = QMenu(self)
        group = QActionGroup(menu)
        group.setExclusive(True)
        #: Menu actions by sort mode.
        self.sort_actions: dict[SortMode, QAction] = {}
        for mode in SortMode:
            action = menu.addAction(mode.menu_text)
            action.setCheckable(True)
            action.setActionGroup(group)
            action.triggered.connect(lambda _checked=False, m=mode: self._apply_sort(m))
            self.sort_actions[mode] = action
        return menu

    def _build_list_area(self) -> QWidget:
        """
        Build the list, the empty-state label and the bottom fade.

        Returns:
            The container holding them.

        """
        area = QWidget(self)
        box = QVBoxLayout(area)
        box.setContentsMargins(10, 0, 10, 0)
        #: Source model holding project row snapshots.
        self.source_model = ProjectTableModel(self)
        #: Filter and sort proxy over the source model.
        self.proxy = ProjectSearchProxy(self)
        self.proxy.setSourceModel(self.source_model)
        #: The list of projects.
        self.view = QListView(area)
        self.view.setObjectName("open_project_list")
        self.view.setModel(self.proxy)
        self.view.setItemDelegate(ProjectRowDelegate(self.view))
        self.view.setFrameShape(QListView.Shape.NoFrame)
        self.view.setSpacing(2)
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setAlternatingRowColors(False)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.selectionModel().selectionChanged.connect(self.selection_changed)
        self.view.activated.connect(lambda _index: self._request_open())
        self.view.doubleClicked.connect(lambda _index: self._request_open())
        scrollbar = self.view.verticalScrollBar()
        scrollbar.valueChanged.connect(self._update_fade)
        scrollbar.rangeChanged.connect(self._update_fade)
        box.addWidget(self.view)
        #: Quiet message shown in place of the list when it has no rows.
        self.empty_label = QLabel(self._empty_text, area)
        self.empty_label.setObjectName("open_empty")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.empty_label)
        #: Fade over the list's bottom edge.
        self.fade = BottomFade(area)
        self.fade.hide()
        self._area = area
        area.installEventFilter(self)
        return area

    def reload(self) -> None:
        """
        Reload all projects and select the top row.

        Side Effects:
            Reads the runtime session, resets the model and the selection.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: From ``Project.list``; the previous
                rows stay as they were.

        """
        self.source_model.reload(Project.list(session=get_runtime_session()))
        self._ensure_selection()
        self._update_empty_state()
        self.selection_changed.emit()

    def selected_project_id(self) -> int | None:
        """
        Return the id of the selected project.

        Returns:
            The selected project's id, or ``None`` when no row is selected.

        """
        rows = self.view.selectionModel().selectedIndexes()
        if not rows:
            return None
        return self.source_model.row_id(self.proxy.mapToSource(rows[0]).row())

    def visible_count(self) -> int:
        """
        Return the number of rows the search lets through.

        Returns:
            The proxy row count.

        """
        return self.proxy.rowCount()

    def focus_filter(self) -> None:
        """
        Give the search field keyboard focus.

        Side Effects:
            Moves keyboard focus.

        """
        self.filter_edit.setFocus()

    def select_row(self, row: int) -> None:
        """
        Select a visible row.

        Args:
            row: Row in the proxy.

        Side Effects:
            Replaces the selection and current index, and scrolls to the row.

        """
        index = self.proxy.index(row, 0)
        if not index.isValid():
            return
        self.view.setCurrentIndex(index)
        self.view.selectionModel().select(
            index, self.view.selectionModel().SelectionFlag.ClearAndSelect
        )
        self.view.scrollTo(index)

    def _apply_sort(self, mode: SortMode) -> None:
        """
        Order the list by ``mode`` and update the labels.

        Args:
            mode: The new ordering.

        Side Effects:
            Re-sorts the proxy, rewrites both labels and checks the menu entry.

        """
        self._sort_mode = mode
        self.proxy.sort(mode.column, mode.order)
        self.header_label.setText(mode.header)
        self.sort_button.setText(f"Sorted by {mode.short} ▾")
        self.sort_actions[mode].setChecked(True)
        self._ensure_selection()

    def _on_filter_changed(self, text: str) -> None:
        """
        Filter live and keep a visible project selected.

        Args:
            text: Raw text from the search field.

        """
        self.proxy.set_query(text)
        self._ensure_selection()
        self._update_empty_state()
        self.selection_changed.emit()

    def _ensure_selection(self) -> None:
        """Select the top row unless a still-visible project is selected."""
        if self.selected_project_id() is None and self.proxy.rowCount() > 0:
            self.select_row(0)

    def _request_open(self) -> None:
        """Ask to open the selected project; does nothing with no selection."""
        if self.selected_project_id() is not None:
            self.open_requested.emit()

    def _move_selection(self, step: int) -> None:
        """
        Move the selection up or down, staying within the visible rows.

        Args:
            step: ``-1`` for up, ``+1`` for down.

        """
        count = self.proxy.rowCount()
        if count == 0:
            return
        rows = self.view.selectionModel().selectedIndexes()
        current = rows[0].row() if rows else (0 if step > 0 else count - 1) - step
        self.select_row(max(0, min(count - 1, current + step)))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Move the selection with Up/Down from the search field; keep the fade placed.

        Args:
            watched: The object the event is for.
            event: The event.

        Returns:
            Whether the event was consumed.

        """
        if (
            watched is self.filter_edit
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
        ):
            self._move_selection(-1 if event.key() == Qt.Key.Key_Up else 1)
            return True
        if watched is self._area and event.type() == QEvent.Type.Resize:
            self._place_fade()
        return super().eventFilter(watched, event)

    def _place_fade(self) -> None:
        """Put the fade over the bottom edge of the list."""
        geometry = self.view.geometry()
        self.fade.setGeometry(
            geometry.left(),
            geometry.bottom() + 1 - BottomFade.HEIGHT,
            geometry.width(),
            BottomFade.HEIGHT,
        )
        self.fade.raise_()

    def _update_fade(self) -> None:
        """Show the fade only while more rows are hidden below."""
        bar = self.view.verticalScrollBar()
        self._place_fade()
        self.fade.setVisible(
            self.view.isVisible() and bar.maximum() > 0 and bar.value() < bar.maximum()
        )

    def _update_empty_state(self) -> None:
        """Show the right message in place of the list when no row shows."""
        shown = self.proxy.rowCount()
        self.empty_label.setText(
            self._empty_text
            if self.source_model.rowCount() == 0
            else self.NO_MATCH_TEXT
        )
        self.empty_label.setVisible(shown == 0)
        self.view.setVisible(shown > 0)
        self._update_fade()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-place the fade when the dialog is resized.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        self._update_fade()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Place the fade once the layout has real geometry.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        self._update_fade()

    def on_theme_changed(self, palette: QPalette | Palette) -> None:  # noqa: ARG002
        """
        Repaint the list and the fade for the new palette.

        Args:
            palette: The newly active palette (unused; painters read the theme).

        """
        self.view.viewport().update()
        self.fade.update()
