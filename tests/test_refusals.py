"""Commands that decline a move say so instead of reporting a failure."""

from oeapp.commands import (
    MergeParagraphCommand,
    SetHeadingCommand,
    SplitParagraphCommand,
)
from oeapp.models.headings import allowed_role

from tests.test_headings import _build


def test_split_at_the_first_sentence_is_a_refusal(command_setup):
    command = SplitParagraphCommand(sentence_id=command_setup["sentence_id"])
    assert command.execute() is False
    assert command.refused is True


def test_split_of_a_missing_sentence_is_a_failure_not_a_refusal(command_setup):
    command = SplitParagraphCommand(sentence_id=999_999)
    assert command.execute() is False
    assert command.refused is False


def test_merge_of_the_first_paragraph_is_a_refusal(command_setup):
    command = MergeParagraphCommand(sentence_id=command_setup["sentence_id"])
    assert command.execute() is False
    assert command.refused is True


def test_a_heading_the_slot_forbids_is_a_refusal(db_session):
    _, sections = _build(db_session, [[False, False, False]])
    second = sections[0][1]
    assert allowed_role(second) is None
    command = SetHeadingCommand(sentence_id=second.id, role=None)
    assert command.execute() is False
    assert command.refused is True
