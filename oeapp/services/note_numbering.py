"""Project-wide note numbering for the Full Translation views."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from oeapp.models.note import Note
    from oeapp.models.project import Project


class NoteNumbering:
    """
    Number every note in a project, one number per note.

    Numbers run in sentence then note order.

    Args:
        project: The project whose notes are numbered.

    """

    def __init__(self, project: "Project") -> None:
        """
        Number the project's notes.

        Args:
            project: The project whose notes are numbered.

        """
        #: ``(number, note)`` pairs, project-wide, starting at 1.
        self.numbered: list[tuple[int, Note]] = []
        number = 1
        for sentence in project.sentences:
            for note in sentence.sorted_notes:
                self.numbered.append((number, note))
                number += 1

    def end_token_numbers(self, sentence_id: int) -> dict[int, list[int]]:
        """
        Group a sentence's note numbers by the token each note ends on.

        Args:
            sentence_id: The sentence to look up.

        Returns:
            ``note.end_token`` to note numbers; notes without an end token are
            omitted.

        """
        grouped: dict[int, list[int]] = {}
        for number, note in self.numbered:
            if note.sentence_id == sentence_id and note.end_token:
                grouped.setdefault(note.end_token, []).append(number)
        return grouped
