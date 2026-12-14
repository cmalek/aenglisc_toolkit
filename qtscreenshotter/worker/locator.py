"""Resolve a Shot's locator to real project content (ADR 0036, D4)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from oeapp.models.project import Project

if TYPE_CHECKING:
    from oeapp.models.chapter import Chapter
    from oeapp.models.section import Section
    from oeapp.models.sentence import Sentence
    from sqlalchemy.orm import Session

    from qtscreenshotter.shotlist import Locator


class LocatorError(RuntimeError):
    """Raised when a locator does not match the project's content."""


@dataclass(frozen=True)
class ResolvedLocation:
    """
    The project content a locator points at.

    Args:
        project: The project.
        sentence: The located sentence, if any.
        chapter_id: Located chapter id, if a locator was given.
        section_id: Located section id, if a locator was given.
        sentence_id: Located sentence id, if any.

    """

    #: The project.
    project: Project
    #: The located sentence, if any.
    sentence: Sentence | None
    #: Located chapter id, if a locator was given.
    chapter_id: int | None
    #: Located section id, if a locator was given.
    section_id: int | None
    #: Located sentence id, if any.
    sentence_id: int | None


class LocatorResolver:
    """
    Resolve locators against a session, failing loudly on any mismatch.

    Args:
        session: The session the application window also uses.

    """

    def __init__(self, session: Session) -> None:
        """
        Store the session.

        Args:
            session: The session the application window also uses.

        """
        #: The session projects are read from.
        self.session = session

    def resolve(self, project_name: str, locator: Locator | None) -> ResolvedLocation:
        """
        Resolve a project name and optional locator.

        Args:
            project_name: Name of the project to open.
            locator: Where in the project, or None for the project alone.

        Returns:
            The resolved project and content ids.

        Raises:
            LocatorError: If the project, position, or expected text is missing.

        """
        project = self._project(project_name)
        if locator is None:
            return ResolvedLocation(project, None, None, None, None)
        chapter = self._chapter(project, locator.chapter)
        section = self._section(chapter, locator.section)
        sentence = self._sentence(section, locator.sentence)
        self._check_expect(sentence, locator.expect)
        return ResolvedLocation(
            project,
            sentence,
            chapter.id,
            section.id,
            sentence.id if sentence is not None else None,
        )

    def _project(self, name: str) -> Project:
        """
        Find a project by name.

        Args:
            name: The project name.

        Returns:
            The project.

        Raises:
            LocatorError: If absent; the message lists existing names.

        """
        projects = Project.list(session=self.session)
        for project in projects:
            if project.name == name:
                return project
        names = ", ".join(repr(p.name) for p in projects) or "(none)"
        msg = f"Project {name!r} not found. Existing projects: {names}"
        raise LocatorError(msg)

    @staticmethod
    def _chapter(project: Project, number: int | None) -> Chapter:
        """
        Pick a chapter by number (first when omitted).

        Args:
            project: The project to search.
            number: Chapter number, or None for the first.

        Returns:
            The chapter.

        Raises:
            LocatorError: If no such chapter exists.

        """
        chapters = sorted(project.chapters, key=lambda c: c.number)
        if number is None and chapters:
            return chapters[0]
        for chapter in chapters:
            if chapter.number == number:
                return chapter
        existing = ", ".join(str(c.number) for c in chapters) or "(none)"
        msg = (
            f"Project {project.name!r} has no chapter {number}. "
            f"Existing chapters: {existing}"
        )
        raise LocatorError(msg)

    @staticmethod
    def _section(chapter: Chapter, number: int | None) -> Section:
        """
        Pick a section by number (first when omitted).

        Args:
            chapter: The chapter to search.
            number: Section number, or None for the first.

        Returns:
            The section.

        Raises:
            LocatorError: If no such section exists.

        """
        sections = sorted(chapter.sections, key=lambda s: s.number)
        if number is None and sections:
            return sections[0]
        for section in sections:
            if section.number == number:
                return section
        existing = ", ".join(str(s.number) for s in sections) or "(none)"
        msg = (
            f"Chapter {chapter.number} has no section {number}. "
            f"Existing sections: {existing}"
        )
        raise LocatorError(msg)

    @staticmethod
    def _sentence(section: Section, index: int | None) -> Sentence | None:
        """
        Pick the 1-based n-th sentence of a section in display order.

        Args:
            section: The section to search.
            index: 1-based sentence index, or None for the first.

        Returns:
            The sentence, or None if the section is empty and no index was given.

        Raises:
            LocatorError: If the index is out of range.

        """
        sentences = sorted(
            (s for p in section.paragraphs for s in p.sentences),
            key=lambda s: s.display_order,
        )
        if index is None:
            return sentences[0] if sentences else None
        if 1 <= index <= len(sentences):
            return sentences[index - 1]
        msg = (
            f"Section {section.number} has no sentence {index}. "
            f"It has {len(sentences)} sentence(s)"
        )
        raise LocatorError(msg)

    @staticmethod
    def _check_expect(sentence: Sentence | None, expect: str | None) -> None:
        """
        Fail unless the sentence's Old English contains ``expect``.

        Args:
            sentence: The located sentence, if any.
            expect: Required substring, or None to skip the check.

        Raises:
            LocatorError: If the text is absent.

        """
        if expect is None:
            return
        found = sentence.text_oe if sentence is not None else None
        if found is None or expect not in found:
            msg = f"Expected sentence text containing {expect!r}, found {found!r}"
            raise LocatorError(msg)
