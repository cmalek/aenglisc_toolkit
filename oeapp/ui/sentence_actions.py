"""Sentence card actions and their keyboard shortcuts (ADR 0027 D6)."""

from __future__ import annotations

from enum import StrEnum
from typing import Final


class SentenceAction(StrEnum):
    """Actions available on a sentence card and in the Sentence menu."""

    #: Begin editing the Old English text.
    EDIT_OE = "edit_oe"
    #: Save the Old English edit.
    SAVE_OE = "save_oe"
    #: Cancel the Old English edit.
    CANCEL_EDIT = "cancel_edit"
    #: Add a note to the sentence.
    ADD_NOTE = "add_note"
    #: Insert a sentence before this one.
    ADD_BEFORE = "add_before"
    #: Insert a sentence after this one.
    ADD_AFTER = "add_after"
    #: Merge this sentence with the next.
    MERGE_NEXT = "merge_next"
    #: Show or hide the token table.
    TOGGLE_TABLE = "toggle_table"
    #: Open the "Mark as" pill menu.
    MARK_AS = "mark_as"
    #: Delete the sentence.
    DELETE = "delete"


#: Portable ``QKeySequence`` text per action (``Ctrl`` is Cmd on macOS).
#: ``None`` means no shortcut of its own: Cancel Edit is routed through the
#: global Escape handler, and Delete is deliberately unbound.
SENTENCE_SHORTCUTS: Final[dict[SentenceAction, str | None]] = {
    SentenceAction.EDIT_OE: "Ctrl+E",
    SentenceAction.SAVE_OE: "Ctrl+Return",
    SentenceAction.CANCEL_EDIT: None,
    SentenceAction.ADD_NOTE: "Ctrl+Shift+N",
    SentenceAction.ADD_BEFORE: "Ctrl+Alt+A",
    SentenceAction.ADD_AFTER: "Ctrl+Shift+A",
    SentenceAction.MERGE_NEXT: "Ctrl+Shift+M",
    SentenceAction.TOGGLE_TABLE: "Ctrl+T",
    SentenceAction.MARK_AS: "Ctrl+Shift+P",
    SentenceAction.DELETE: None,
}
