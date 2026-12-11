"""Breadcrumb bar showing project, chapter and section with navigation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QAction, QFontMetrics
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLayout,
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
    its ``location_changed`` signal. It is width-aware: its size hint is the
    natural width of the full titles, its minimum size hint is a few characters
    per segment (independent of title length), and on every resize the room it
    actually has is shared between the three titles, shorter ones keeping their
    full text and longer ones eliding. The full text stays in each tooltip.

    Args:
        navigator: Navigation state this bar displays and drives.
        parent: Optional parent widget.

    Keyword Args:
        blocked: Edit-mode guard; called with the attempted action's name and
            returns ``True`` when navigation must not happen.

    """

    #: Smallest text each segment may be squeezed to: one letter and an ellipsis.
    FLOOR_TEXT = "M\u2026"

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
        #: Full, unelided chapter title.
        self._chapter = ""
        #: Full, unelided section title.
        self._section = ""
        #: The single row holding every segment.
        self._row: QHBoxLayout
        #: True once the bar has been given a size, so elision can use it.
        self._sized = False
        #: Separator labels between the three segments.
        self._separators: list[QLabel] = []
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
            name: Accessible name of the segment until :meth:`_refresh` adds
                its title.

        Returns:
            The configured button.

        """
        button = QToolButton(self)
        button.setObjectName("breadcrumb_segment")
        button.setAccessibleName(name)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(QMenu(button))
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
        self._separators.append(label)
        return label

    def _build_layout(self) -> None:
        """Arrange the segments in a single row."""
        layout = self._row = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(6)
        # The minimum size comes from minimumSizeHint, not from the children,
        # or the bar could never shrink below its last elided text.
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        layout.addWidget(self.project_label)
        layout.addWidget(self._separator())
        layout.addWidget(self.chapter_button)
        #: Separator after the chapter segment; hidden with it.
        self.chapter_separator = self._separator()
        layout.addWidget(self.chapter_separator)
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
        """Update titles, tooltips, accessible names and arrow state."""
        nav = self._navigator
        self._chapter = self._title_of(nav.chapters, nav.current_chapter_id)
        # A single chapter adds nothing to the path, so its segment is hidden.
        show_chapter = len(nav.chapters) > 1
        self.chapter_button.setVisible(show_chapter)
        self.chapter_separator.setVisible(show_chapter)
        self._section = self._title_of(nav.sections, nav.current_section_id)
        self.previous_button.setEnabled(nav.has_previous_section)
        self.next_button.setEnabled(nav.has_next_section)
        self.project_label.setToolTip(self._project_name)
        self.chapter_button.setToolTip(self._chapter)
        self.section_button.setToolTip(self._section)
        # Screen readers get the full titles, never the elided text.
        self.project_label.setAccessibleName(self._project_name)
        self.chapter_button.setAccessibleName(f"Chapter: {self._chapter}")
        self.section_button.setAccessibleName(f"Section: {self._section}")
        self._elide()
        self.updateGeometry()

    def _segments(self) -> list[tuple[QWidget, str, str]]:
        """
        List the visible title segments.

        Returns:
            ``(widget, full title, suffix)`` for project, chapter (only when the
            project has more than one) and section.

        """
        segments: list[tuple[QWidget, str, str]] = [
            (self.project_label, self._project_name, "")
        ]
        if not self.chapter_button.isHidden():
            segments.append((self.chapter_button, self._chapter, _ARROW))
        segments.append((self.section_button, self._section, _ARROW))
        return segments

    def _text_width(self, widget: QWidget, text: str) -> int:
        """
        Measure a text in a segment's font.

        Args:
            widget: Segment whose font to use.
            text: Text to measure.

        Returns:
            Advance width in pixels.

        """
        return QFontMetrics(widget.font()).horizontalAdvance(text)

    def _chrome(self, widget: QWidget) -> int:
        """
        Measure what a segment needs besides its text (padding, frame).

        Args:
            widget: A label or tool button.

        Returns:
            Pixels, independent of the text shown.

        """
        text = widget.text()  # type: ignore[attr-defined]
        return widget.sizeHint().width() - self._text_width(widget, text)

    def _fixed_width(self) -> int:
        """
        Measure the parts that never shrink: margins, gaps, separators, arrows.

        Returns:
            Pixels.

        """
        layout = self._row
        margins = layout.contentsMargins()
        separators = [w for w in self._separators if not w.isHidden()]
        fixed = [*separators, self.previous_button, self.next_button]
        gaps = len(fixed) + len(self._segments()) - 1
        return (
            margins.left()
            + margins.right()
            + layout.spacing() * gaps
            + sum(w.sizeHint().width() for w in fixed)
        )

    def _floor(self, widget: QWidget, suffix: str) -> int:
        """
        Measure the least text width a segment may be squeezed to.

        Args:
            widget: The segment.
            suffix: Its drop-down suffix, if any.

        Returns:
            Pixels.

        """
        return self._text_width(widget, self.FLOOR_TEXT + suffix)

    def sizeHint(self) -> QSize:  # noqa: N802
        """
        Report the width that shows every title in full.

        Returns:
            The natural size; it follows the titles, not the elided text.

        """
        width = self._fixed_width()
        for widget, title, suffix in self._segments():
            width += self._chrome(widget) + self._text_width(widget, title + suffix)
        return QSize(
            max(width, self.minimumSizeHint().width()), super().sizeHint().height()
        )

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """
        Report the width at which every title is squeezed to a letter.

        Returns:
            A size that does not depend on how long the titles are.

        """
        width = self._fixed_width()
        for widget, _title, suffix in self._segments():
            width += self._chrome(widget) + self._floor(widget, suffix)
        return QSize(width, super().minimumSizeHint().height())

    def _share(self, wanted: list[int], floors: list[int], room: int) -> list[int]:
        """
        Share ``room`` pixels between the segments.

        Shorter titles keep their full width; what they leave over goes to the
        longer ones, so the longest titles elide first.

        Args:
            wanted: Each segment's full text width.
            floors: Each segment's smallest text width.
            room: Pixels available for text.

        Returns:
            The text width allotted to each segment.

        """
        result = list(floors)
        remaining = room
        order = sorted(range(len(wanted)), key=wanted.__getitem__)
        for position, i in enumerate(order):
            share = remaining // (len(order) - position)
            result[i] = min(wanted[i], max(share, floors[i]))
            remaining -= result[i]
        return result

    def _elide(self) -> None:
        """
        Elide the titles to the width the bar actually has.

        Side Effects:
            Sets the text of the project label and both segment buttons.

        """
        segments = self._segments()
        wanted = [self._text_width(w, t + sfx) for w, t, sfx in segments]
        floors = [self._floor(w, sfx) for w, _t, sfx in segments]
        if self._sized:
            room = self.width() - self._fixed_width()
            room -= sum(self._chrome(w) for w, _t, _s in segments)
            allotted = self._share(wanted, floors, room)
        else:
            allotted = wanted
        for (widget, title, suffix), width, full in zip(
            segments, allotted, wanted, strict=True
        ):
            shown = title
            if width < full:
                metrics = QFontMetrics(widget.font())
                room = width - metrics.horizontalAdvance(suffix)
                shown = metrics.elidedText(title, Qt.TextElideMode.ElideRight, room)
            widget.setText(shown + suffix)  # type: ignore[attr-defined]

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Re-elide to the new width.

        Args:
            event: The resize event.

        """
        super().resizeEvent(event)
        self._sized = True
        self._elide()

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        """
        Re-elide when the font or the style changes.

        Args:
            event: The change event.

        Side Effects:
            Re-elides the titles and updates the geometry on a font or style
            change, because the text widths depend on the font.

        """
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()
            self.updateGeometry()
