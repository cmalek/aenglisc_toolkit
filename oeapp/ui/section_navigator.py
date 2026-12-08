"""Chapter and section navigation state with cross-chapter stepping."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal

if TYPE_CHECKING:
    from collections.abc import Iterable

    from oeapp.models.chapter import Chapter

#: A navigation entry: ``(id, display title)``.
NavEntry = tuple[int, str]


class SectionNavigator(QObject):
    """
    Track the current chapter and section and step through them.

    The navigator holds only ids and display titles, snapshotted by
    :meth:`set_project`. Stepping past a chapter's last (first) section carries
    into the next (previous) chapter that has sections. State is updated
    before any signal fires.

    Args:
        parent: Optional parent object.

    """

    #: Emitted when the user selects or steps to another chapter.
    chapter_changed = Signal(int)
    #: Emitted when the user selects or steps to another section.
    section_changed = Signal(int)
    #: Emitted on every state change, including silent ones.
    location_changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        """
        Initialise empty navigation state.

        Args:
            parent: Optional parent object.

        """
        super().__init__(parent)
        #: Chapters in order.
        self._chapters: list[NavEntry] = []
        #: Sections per chapter id, in order.
        self._sections: dict[int, list[NavEntry]] = {}
        #: Currently selected chapter id.
        self._chapter_id: int | None = None
        #: Currently selected section id.
        self._section_id: int | None = None

    def set_project(self, chapters: Iterable[Chapter]) -> None:
        """
        Snapshot ids and titles of chapters and sections and clear selection.

        Side Effects:
            Emits ``location_changed`` only.

        Args:
            chapters: The project's chapters, in order.

        """
        self._chapters = []
        self._sections = {}
        for chapter in chapters:
            self._chapters.append((chapter.id, chapter.display_title))
            self._sections[chapter.id] = [
                (s.id, s.display_title) for s in chapter.sections
            ]
        self._chapter_id = None
        self._section_id = None
        self.location_changed.emit()

    # ------------------------------------------------------------------
    # Read-only state
    # ------------------------------------------------------------------

    @property
    def chapters(self) -> list[NavEntry]:
        """
        Return all chapters as ``(id, title)`` entries.

        Returns:
            The chapter entries.

        """
        return list(self._chapters)

    @property
    def sections(self) -> list[NavEntry]:
        """
        Return the current chapter's sections as ``(id, title)`` entries.

        Returns:
            The section entries.

        """
        if self._chapter_id is None:
            return []
        return list(self._sections.get(self._chapter_id, []))

    @property
    def current_chapter_id(self) -> int | None:
        """
        Return the current chapter id, if any.

        Returns:
            The chapter id or None.

        """
        return self._chapter_id

    @property
    def current_section_id(self) -> int | None:
        """
        Return the current section id, if any.

        Returns:
            The section id or None.

        """
        return self._section_id

    @property
    def has_previous_section(self) -> bool:
        """
        Return whether a previous section exists.

        Returns:
            True if a previous section exists.

        """
        return self._neighbour_section(-1) is not None

    @property
    def has_next_section(self) -> bool:
        """
        Return whether a next section exists.

        Returns:
            True if a next section exists.

        """
        return self._neighbour_section(1) is not None

    @property
    def has_previous_chapter(self) -> bool:
        """
        Return whether a previous chapter exists.

        Returns:
            True if a previous chapter exists.

        """
        return self._neighbour_chapter(-1) is not None

    @property
    def has_next_chapter(self) -> bool:
        """
        Return whether a next chapter exists.

        Returns:
            True if a next chapter exists.

        """
        return self._neighbour_chapter(1) is not None

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    def select_chapter(self, chapter_id: int) -> bool:
        """
        Select a chapter and its first section.

        Side Effects:
            Emits ``chapter_changed``, ``section_changed`` and
            ``location_changed``.

        Args:
            chapter_id: Chapter to select.

        Returns:
            False if the chapter is unknown.

        """
        if chapter_id not in self._sections:
            return False
        entries = self._sections[chapter_id]
        return self._move(chapter_id, entries[0][0] if entries else None)

    def select_section(self, section_id: int) -> bool:
        """
        Select a section in any chapter.

        Side Effects:
            Emits ``chapter_changed`` (if the chapter differs),
            ``section_changed`` and ``location_changed``.

        Args:
            section_id: Section to select.

        Returns:
            False if the section is unknown.

        """
        chapter_id = self._chapter_of(section_id)
        if chapter_id is None:
            return False
        return self._move(chapter_id, section_id)

    def show(self, chapter_id: int, section_id: int) -> bool:
        """
        Set the location silently, for display sync.

        Side Effects:
            Emits ``location_changed`` only.

        Args:
            chapter_id: Chapter to show.
            section_id: Section to show.

        Returns:
            False, leaving state unchanged, for unknown ids.

        """
        if self._chapter_of(section_id) != chapter_id:
            return False
        return self._move(chapter_id, section_id, announce=False)

    def next_section(self) -> bool:
        """
        Step to the next section, carrying into the next chapter.

        Returns:
            False at the end of the project.

        """
        return self._step_section(1)

    def previous_section(self) -> bool:
        """
        Step to the previous section, carrying into the previous chapter.

        Returns:
            False at the start of the project.

        """
        return self._step_section(-1)

    def next_chapter(self) -> bool:
        """
        Step to the next chapter's first section.

        Returns:
            False at the last chapter.

        """
        return self._step_chapter(1)

    def previous_chapter(self) -> bool:
        """
        Step to the previous chapter's first section.

        Returns:
            False at the first chapter.

        """
        return self._step_chapter(-1)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _chapter_of(self, section_id: int) -> int | None:
        """
        Find the chapter holding a section.

        Args:
            section_id: Section to look up.

        Returns:
            The chapter id, or None if unknown.

        """
        for chapter_id, entries in self._sections.items():
            if any(sid == section_id for sid, _ in entries):
                return chapter_id
        return None

    def _chapter_index(self) -> int | None:
        """
        Locate the current chapter in the chapter list.

        Returns:
            The index, or None if no chapter is selected.

        """
        for index, (chapter_id, _) in enumerate(self._chapters):
            if chapter_id == self._chapter_id:
                return index
        return None

    def _neighbour_chapter(self, direction: int) -> int | None:
        """
        Find the adjacent chapter.

        Args:
            direction: 1 for next, -1 for previous.

        Returns:
            The chapter id, or None at the ends.

        """
        index = self._chapter_index()
        if index is None:
            return None
        target = index + direction
        if 0 <= target < len(self._chapters):
            return self._chapters[target][0]
        return None

    def _neighbour_section(self, direction: int) -> tuple[int, int] | None:
        """
        Find the adjacent section, carrying across chapters.

        Args:
            direction: 1 for next, -1 for previous.

        Returns:
            ``(chapter_id, section_id)``, or None at the ends.

        """
        index = self._chapter_index()
        if index is None:
            return None
        entries = self._sections[self._chapters[index][0]]
        ids = [sid for sid, _ in entries]
        if self._section_id in ids:
            pos = ids.index(self._section_id) + direction
            if 0 <= pos < len(ids):
                return self._chapters[index][0], ids[pos]
        indices = (
            range(index + 1, len(self._chapters))
            if direction > 0
            else range(index - 1, -1, -1)
        )
        for i in indices:
            chapter_id = self._chapters[i][0]
            other = self._sections[chapter_id]
            if other:
                return chapter_id, other[0][0] if direction > 0 else other[-1][0]
        return None

    def _step_section(self, direction: int) -> bool:
        """
        Move to the adjacent section.

        Args:
            direction: 1 for next, -1 for previous.

        Returns:
            False at the project ends.

        """
        target = self._neighbour_section(direction)
        if target is None:
            return False
        return self._move(*target)

    def _step_chapter(self, direction: int) -> bool:
        """
        Move to the adjacent chapter's first section.

        Args:
            direction: 1 for next, -1 for previous.

        Returns:
            False at the project ends.

        """
        chapter_id = self._neighbour_chapter(direction)
        if chapter_id is None:
            return False
        return self.select_chapter(chapter_id)

    def _move(
        self, chapter_id: int, section_id: int | None, *, announce: bool = True
    ) -> bool:
        """
        Set state, then emit signals so slots read the new state.

        Side Effects:
            Emits ``chapter_changed``, ``section_changed`` and
            ``location_changed``.

        Args:
            chapter_id: New chapter id.
            section_id: New section id, or None for an empty chapter.

        Keyword Args:
            announce: Whether to emit ``chapter_changed``/``section_changed``.

        Returns:
            Always True.

        """
        chapter_differs = chapter_id != self._chapter_id
        self._chapter_id = chapter_id
        self._section_id = section_id
        if announce:
            if chapter_differs:
                self.chapter_changed.emit(chapter_id)
            if section_id is not None:
                self.section_changed.emit(section_id)
        self.location_changed.emit()
        return True
