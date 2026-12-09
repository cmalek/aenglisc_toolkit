"""Breadcrumb bar showing project, chapter and section with navigation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFontMetrics
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QToolButton,
    QWidget,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtGui import QResizeEvent

    from oeapp.ui.section_navigator import NavEntry, SectionNavigator

#: Suffix marking a segment as a drop-down.
_ARROW = " ▾"


class BreadcrumbBar(QWidget):
    """
    Display ``Project / Chapter / Section`` with menus and step arrows.

    The bar reads all state from a :class:`SectionNavigator` and refreshes on
    its ``location_changed`` signal. Long titles are elided to a pixel budget
    and the full text is kept in each tooltip.

    Args:
        navigator: Navigation state this bar displays and drives.
        parent: Optional parent widget.

    Keyword Args:
        blocked: Edit-mode guard; called with the attempted action's name and
            returns ``True`` when navigation must not happen.

    """

    #: Elision budget for the project name, in pixels.
    PROJECT_MAX_WIDTH = 220
    #: Elision budget for the chapter and section segments, in pixels.
    SEGMENT_MAX_WIDTH = 180

    def __init__(
        self,
        navigator: SectionNavigator,
        parent: QWidget | None = None,
        *,
        blocked: Callable[[str], bool] | None = None,
    ) -> None:
        """
        Build the bar and connect it to the navigator.

        Args:
            navigator: Navigation state this bar displays and drives.
            parent: Optional parent widget.

        Keyword Args:
            blocked: Edit-mode guard; ``True`` means do not navigate.

        """
        super().__init__(parent)
        self.setObjectName("breadcrumb_bar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        #: Navigation state.
        self._navigator = navigator
        #: Returns ``True`` when navigation is blocked by an edit in progress.
        self._blocked: Callable[[str], bool] = blocked or (lambda _what: False)
        #: Full, unelided project name.
        self._project_name = ""
        #: Project name label.
        self.project_label = QLabel(self)
        #: Chapter drop-down.
        self.chapter_button = self._segment_button("Chapter")
        #: Section drop-down.
        self.section_button = self._segment_button("Section")
        #: Step to the previous section.
        self.previous_button = self._arrow_button("\u2039", "Previous section")
        #: Step to the next section.
        self.next_button = self._arrow_button("\u203a", "Next section")
        self._build_layout()
        self._wire()
        self._refresh()

    def set_project_name(self, name: str) -> None:
        """
        Set the project name shown first.

        Args:
            name: Full project name.

        """
        self._project_name = name
        self._refresh()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _segment_button(self, name: str) -> QToolButton:
        """
        Create a drop-down segment button with an empty menu.

        Args:
            name: Accessible name of the segment.

        Returns:
            The configured button.

        """
        button = QToolButton(self)
        button.setObjectName("breadcrumb_segment")
        button.setAccessibleName(name)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(QMenu(button))
        button.setMaximumWidth(self.SEGMENT_MAX_WIDTH + 24)
        return button

    def _arrow_button(self, text: str, tooltip: str) -> QToolButton:
        """
        Create a step arrow button.

        Args:
            text: Arrow glyph.
            tooltip: Tooltip text.

        Returns:
            The configured button.

        """
        button = QToolButton(self)
        button.setObjectName("breadcrumb_segment")
        button.setText(text)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        return button

    def _separator(self) -> QLabel:
        """
        Create a ``/`` separator label.

        Returns:
            The label.

        """
        label = QLabel("/", self)
        label.setObjectName("breadcrumb_separator")
        return label

    def _build_layout(self) -> None:
        """Arrange the segments in a single row."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(6)
        layout.addWidget(self.project_label)
        layout.addWidget(self._separator())
        layout.addWidget(self.chapter_button)
        layout.addWidget(self._separator())
        layout.addWidget(self.section_button)
        layout.addStretch(1)
        layout.addWidget(self.previous_button)
        layout.addWidget(self.next_button)

    def _wire(self) -> None:
        """Connect menus, arrows and the navigator."""
        self.chapter_button.menu().aboutToShow.connect(self._rebuild_chapter_menu)
        self.section_button.menu().aboutToShow.connect(self._rebuild_section_menu)
        self.previous_button.clicked.connect(
            lambda: self._guarded("previous section", self._navigator.previous_section)
        )
        self.next_button.clicked.connect(
            lambda: self._guarded("next section", self._navigator.next_section)
        )
        self._navigator.location_changed.connect(self._refresh)

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------

    def _rebuild_chapter_menu(self) -> None:
        """Repopulate the chapter menu from the navigator."""
        self._fill_menu(
            self.chapter_button.menu(),
            self._navigator.chapters,
            self._navigator.current_chapter_id,
            self._navigator.select_chapter,
        )

    def _rebuild_section_menu(self) -> None:
        """Repopulate the section menu from the navigator."""
        self._fill_menu(
            self.section_button.menu(),
            self._navigator.sections,
            self._navigator.current_section_id,
            self._navigator.select_section,
        )

    def _guarded(self, what: str, move: Callable[[], object]) -> None:
        """
        Run ``move`` unless an edit in progress blocks navigation.

        Args:
            what: Name of the attempted move.
            move: Navigation to perform.

        """
        if not self._blocked(what):
            move()

    def _fill_menu(
        self,
        menu: QMenu,
        entries: list[NavEntry],
        current: int | None,
        select: Callable[[int], bool],
    ) -> None:
        """
        Replace a menu's actions with checkable entries.

        Args:
            menu: Menu to repopulate.
            entries: ``(id, title)`` entries.
            current: Id of the entry to check.
            select: Callable invoked with the chosen id.

        """
        menu.clear()
        for entry_id, title in entries:
            action = QAction(title, menu)
            action.setCheckable(True)
            action.setChecked(entry_id == current)
            # Choosing the entry that is already current changes nothing.
            action.triggered.connect(
                lambda _=False, i=entry_id: (
                    self._guarded("go to another section", lambda: select(i))
                    if i != current
                    else None
                )
            )
            menu.addAction(action)

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def _title_of(self, entries: list[NavEntry], entry_id: int | None) -> str:
        """
        Look up a title by id.

        Args:
            entries: ``(id, title)`` entries.
            entry_id: Id to find.

        Returns:
            The title, or an empty string.

        """
        return next((t for i, t in entries if i == entry_id), "")

    def _refresh(self) -> None:
        """Update labels, tooltips and arrow state from the navigator."""
        nav = self._navigator
        chapter = self._title_of(nav.chapters, nav.current_chapter_id)
        section = self._title_of(nav.sections, nav.current_section_id)
        self._set_label(self.project_label, self._project_name, self.PROJECT_MAX_WIDTH)
        self._set_segment(self.chapter_button, chapter)
        self._set_segment(self.section_button, section)
        self.previous_button.setEnabled(nav.has_previous_section)
        self.next_button.setEnabled(nav.has_next_section)

    def _set_label(self, label: QLabel, text: str, budget: int) -> None:
        """
        Set an elided label text with the full text as tooltip.

        Args:
            label: Label to update.
            text: Full text.
            budget: Maximum width in pixels.

        """
        metrics = QFontMetrics(label.font())
        label.setText(metrics.elidedText(text, Qt.TextElideMode.ElideRight, budget))
        label.setToolTip(text)

    def _set_segment(self, button: QToolButton, title: str) -> None:
        """
        Set a segment button's elided text and full-text tooltip.

        Args:
            button: Button to update.
            title: Full title.

        """
        metrics = QFontMetrics(button.font())
        budget = self.SEGMENT_MAX_WIDTH - metrics.horizontalAdvance(_ARROW)
        elided = metrics.elidedText(title, Qt.TextElideMode.ElideRight, budget)
        button.setText(elided + _ARROW)
        button.setToolTip(title)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-elide on resize.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        self._refresh()
