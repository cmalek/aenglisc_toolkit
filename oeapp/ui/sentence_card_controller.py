"""Sentence card user-action workflow and annotation modal routing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from PySide6.QtWidgets import QMessageBox

from oeapp.commands import (
    AddSentenceCommand,
    ClearHeadingCommand,
    DeleteSentenceCommand,
    EditSentenceCommand,
    MergeSentenceCommand,
    SetHeadingCommand,
    UndoCommand,
)
from oeapp.commands.hierarchy import (
    MergeChapterCommand,
    MergeSectionCommand,
    SplitChapterCommand,
    SplitSectionCommand,
)
from oeapp.commands.paragraph import MergeParagraphCommand, SplitParagraphCommand
from oeapp.db import get_runtime_session
from oeapp.models import Annotation, Idiom
from oeapp.models.headings import RefusalMixin
from oeapp.models.sentence import Sentence
from oeapp.services.annotation_apply import AnnotationApplyService
from oeapp.ui.dialogs import AnnotationModal
from oeapp.utils import get_logo_pixmap

if TYPE_CHECKING:
    from oeapp.commands.abstract import Command
    from oeapp.models import AnnotationEdit
    from oeapp.models.token import Token
    from oeapp.ui.sentence_card import SentenceCard


#: Warning shown when a move would leave a heading outside its legal slot.
REFUSED_MOVE_TEXT = (
    "Clear the heading with Not a heading before changing the structure around it."
)

#: Menu label of each heading role, as used in the delete dialog.
_HEADING_LABELS = {
    "chapter": "Chapter heading",
    "section": "Section heading",
    "subsection": "Subsection heading",
}


@dataclass(frozen=True)
class HierarchyPosition:
    """Where a sentence sits in the paragraph/section/chapter hierarchy."""

    #: Whether the sentence is the first in its paragraph.
    is_paragraph_start: bool
    #: Whether the sentence's paragraph is the first in its section.
    is_section_start: bool
    #: Whether the sentence's paragraph's section is the first in its chapter.
    is_chapter_start: bool


class SentenceCardController:
    """
    Coordinate sentence-card command execution and annotation modal routing.

    Args:
        card: Sentence card widget whose user actions are handled.

    Keyword Args:
        annotation_apply: Builds annotation commands. A new service is
            created when none is given.

    """

    def __init__(
        self,
        card: SentenceCard,
        *,
        annotation_apply: AnnotationApplyService | None = None,
    ) -> None:
        """
        Initialize controller for a sentence card.

        Args:
            card: Sentence card widget whose user actions are handled.

        Keyword Args:
            annotation_apply: Builds annotation commands.

        """
        #: Sentence card widget whose user actions are handled.
        self.card = card
        #: Builds the undoable command for an annotation modal result.
        self.annotation_apply = annotation_apply or AnnotationApplyService()
        #: The last successful clear-heading command, for the card's dialog.
        self.last_clear_heading: ClearHeadingCommand | None = None
        #: Whether the last guarded command was refused to protect a heading.
        self.last_move_refused: bool = False

    def take_move_refusal(self) -> bool:
        """
        Read and reset :attr:`last_move_refused`.

        Side Effects:
            Sets :attr:`last_move_refused` to ``False``.

        Returns:
            ``True`` when the last guarded command was refused

        """
        refused = self.last_move_refused
        self.last_move_refused = False
        return refused

    def _push_guarded(self, command: Command) -> bool:
        """
        Push a command that refuses moves which would strand a heading.

        Args:
            command: A command that may refuse to protect a heading

        Side Effects:
            Sets :attr:`last_move_refused`. Shows the refused-move warning when
            the command refused; any other failure is reported by
            :meth:`SentenceCard.push`.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        self.last_move_refused = False
        executed = card.push(command)
        if not executed and isinstance(command, RefusalMixin) and command.refused:
            self.last_move_refused = True
            QMessageBox.warning(card, "Heading in the way", REFUSED_MOVE_TEXT)
        return executed

    def on_edit_oe_clicked(self) -> None:
        """
        Enter Old English edit mode; the card's header follows from the signals.
        """
        card = self.card
        card.oe_text_edit.in_edit_mode = True
        card.edit_mode_started.emit()
        # The Edit button and Ctrl+E do not move focus; a focused search box
        # would otherwise keep running searches against the open edit.
        card.oe_text_edit.setFocus()

    def on_save_oe_clicked(self) -> None:
        """
        Save Old English edits through the undo stack and exit edit mode.
        """
        card = self.card
        if not card.sentence.id:
            card.oe_text_edit.render_readonly_text()
            return

        new_text = card.oe_text_edit.live_text
        old_text = card.sentence.text_oe

        if new_text != old_text:
            command = EditSentenceCommand(
                sentence_id=card.sentence.id,
                field="text_oe",
                before=old_text,
                after=new_text,
            )
            if card.push(command):
                card.sentence.text_oe = new_text
                if hasattr(command, "messages") and command.messages:
                    for msg in command.messages:
                        if card.main_window:
                            card.main_window.messages.show_message(msg, duration=5000)

                get_runtime_session().refresh(card.sentence)
                card.set_tokens()
                card.notes_panel.update_notes()

        card.oe_text_edit.in_edit_mode = False
        card.edit_mode_finished.emit()

    def on_cancel_edit_clicked(self) -> None:
        """
        Discard Old English edits and exit edit mode.
        """
        card = self.card
        card.oe_text_edit.restore_original_text()
        card.oe_text_edit.in_edit_mode = False
        card.edit_mode_finished.emit()

    def on_translation_changed(self) -> None:
        """
        Save Modern English translation changes through the undo stack.

        The first edit of a closed Typed Run opens a run on the pushed
        command; later edits while that run is open merge into it.
        """
        card = self.card
        if not card.sentence.id:
            return

        new_text = card.translation_edit.toPlainText()
        old_text = card.sentence.text_modern or ""
        if new_text == old_text:
            return

        stack = card.undo_stack
        typed_run = card.typed_run
        continuing = typed_run is not None and typed_run.continues(
            card.sentence.id, stack.command(stack.index() - 1)
        )
        if typed_run is not None and not continuing:
            typed_run.end()
        command = EditSentenceCommand(
            sentence_id=card.sentence.id,
            field="text_modern",
            before=old_text,
            after=new_text,
        )
        if not card.push(command):
            return
        card.sentence.text_modern = new_text
        if typed_run is not None and not continuing:
            pushed = stack.command(stack.index() - 1)
            if isinstance(pushed, UndoCommand):
                typed_run.open_for(pushed)

    def on_merge_clicked(self) -> None:
        """
        Merge the current sentence with the next sentence after confirmation.
        """
        session = get_runtime_session()
        card = self.card
        if not card.sentence.id:
            return

        next_sentence = Sentence.get_next_sentence(
            card.sentence.project_id, card.sentence.display_order + 1, session=session
        )
        if next_sentence is None:
            QMessageBox.warning(
                card,
                "No Next Sentence",
                "There is no next sentence to merge with.",
            )
            return

        if not self._confirm_merge(next_sentence):
            return

        before_text_oe = card.sentence.text_oe
        before_text_modern = card.sentence.text_modern

        command = MergeSentenceCommand(
            current_sentence_id=card.sentence.id,
            next_sentence_id=next_sentence.id,
            before_text_oe=before_text_oe,
            before_text_modern=before_text_modern,
        )

        if self._push_guarded(command):
            if card.sentence.id:
                card.sentence_merged.emit(card.sentence.id)
        else:
            self.take_move_refusal()

    def _confirm_merge(self, next_sentence: Sentence) -> bool:
        """
        Ask the user to confirm merging with the next sentence.

        Args:
            next_sentence: The sentence that would be folded in.

        Returns:
            ``True`` when the user answered Yes.

        """
        card = self.card
        message = (
            f"Merge sentence {card.sentence.display_order} "
            f"with sentence {next_sentence.display_order}?\n\n"
            f"This will combine the Old English text, Modern English translation, "
            f"tokens, annotations, and notes from both sentences."
        )
        msg_box = QMessageBox(
            QMessageBox.Icon.Question,
            "Confirm Merge",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            card,
        )
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)
        logo_pixmap = get_logo_pixmap(75)
        if logo_pixmap:
            msg_box.setIconPixmap(logo_pixmap)
        reply = msg_box.exec()
        return reply == QMessageBox.StandardButton.Yes

    def on_add_sentence_before_clicked(self) -> None:
        """
        Add a new empty sentence before the current sentence.
        """
        self._add_sentence(position="before")

    def on_add_sentence_after_clicked(self) -> None:
        """
        Add a new empty sentence after the current sentence.
        """
        self._add_sentence(position="after")

    def _add_sentence(self, *, position: Literal["before", "after"]) -> None:
        """
        Execute an add-sentence command for the configured position.

        Keyword Args:
            position: Relative position ("before" or "after").

        """
        card = self.card
        if not card.sentence.id:
            return

        command = AddSentenceCommand(
            project_id=card.sentence.project_id,
            reference_sentence_id=card.sentence.id,
            position=position,
        )

        if self._push_guarded(command):
            if command.new_sentence_id:
                card.sentence_added.emit(command.new_sentence_id)
        else:
            self.take_move_refusal()

    def on_delete_clicked(self) -> None:
        """
        Delete the current sentence after confirmation.
        """
        card = self.card
        if not card.sentence.id:
            return

        message = (
            f"Delete sentence {card.sentence.display_order}?\n\n"
            f"This will permanently delete the sentence, including its "
            f"Old English text, Modern English translation, tokens, "
            f"annotations, and notes. This action can be undone."
        )
        msg_box = QMessageBox(
            QMessageBox.Icon.Question,
            "Confirm Delete",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            card,
        )
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)
        logo_pixmap = get_logo_pixmap(75)
        if logo_pixmap:
            msg_box.setIconPixmap(logo_pixmap)
        reply = msg_box.exec()

        if reply != QMessageBox.StandardButton.Yes:
            return

        command = DeleteSentenceCommand(
            sentence_id=card.sentence.id,
        )

        if card.push(command):
            self._show_cleared_headings(command)
            if card.sentence.id:
                card.sentence_deleted.emit(card.sentence.id)

    def _show_cleared_headings(self, command: DeleteSentenceCommand) -> None:
        """
        Tell the user which headings a delete cleared.

        Args:
            command: The delete command that just ran

        Side Effects:
            Shows an information dialog when ``command`` cleared any heading.

        """
        if not command.cleared_headings:
            return
        lines = [
            f'- {_HEADING_LABELS[role]} on "{text_oe}"'
            for _id, role, text_oe in command.cleared_headings
        ]
        header = "These headings no longer sit in a legal place, so they were cleared:"
        QMessageBox.information(
            self.card, "Headings cleared", "\n".join([header, *lines])
        )

    def get_hierarchy_position(self, sentence: Sentence) -> HierarchyPosition:
        """
        Classify where a sentence sits in the paragraph/section/chapter hierarchy.

        Args:
            sentence: Sentence to classify.

        Returns:
            The sentence's hierarchy position.

        """
        if not sentence.paragraph:
            return HierarchyPosition(
                is_paragraph_start=False,
                is_section_start=False,
                is_chapter_start=False,
            )

        sentences = sorted(sentence.paragraph.sentences, key=lambda s: s.display_order)
        is_paragraph_start = bool(sentences) and sentences[0].id == sentence.id

        is_section_start = False
        if is_paragraph_start:
            paragraphs = sorted(
                sentence.paragraph.section.paragraphs, key=lambda p: p.order
            )
            is_section_start = (
                bool(paragraphs) and paragraphs[0].id == sentence.paragraph.id
            )

        is_chapter_start = False
        if is_section_start:
            sections = sorted(
                sentence.paragraph.section.chapter.sections, key=lambda s: s.number
            )
            is_chapter_start = (
                bool(sections) and sections[0].id == sentence.paragraph.section.id
            )

        return HierarchyPosition(
            is_paragraph_start=is_paragraph_start,
            is_section_start=is_section_start,
            is_chapter_start=is_chapter_start,
        )

    def on_split_paragraph_clicked(self) -> bool:
        """
        Execute a split-paragraph command for the current sentence.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.id:
            return False
        return card.push(SplitParagraphCommand(sentence_id=card.sentence.id))

    def on_merge_paragraph_clicked(self) -> bool:
        """
        Execute a merge-paragraph command for the current sentence.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.id:
            return False
        return card.push(MergeParagraphCommand(sentence_id=card.sentence.id))

    def on_set_heading_clicked(self, role: str) -> bool:
        """
        Execute a mark-heading command for the current sentence.

        Args:
            role: The heading role the menu offered.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.id:
            return False
        return card.push(SetHeadingCommand(sentence_id=card.sentence.id, role=role))

    def on_clear_heading_clicked(self) -> bool:
        """
        Execute a clear-heading command for the current sentence.

        Side Effects:
            Sets :attr:`last_clear_heading` to the command on success, and to
            ``None`` otherwise.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        self.last_clear_heading = None
        if not card.sentence.id:
            return False
        command = ClearHeadingCommand(sentence_id=card.sentence.id)
        executed = card.push(command)
        if executed:
            self.last_clear_heading = command
        return executed

    def on_split_section_clicked(self) -> bool:
        """
        Execute a split-section command for the current sentence's paragraph.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.paragraph:
            return False
        return self._push_guarded(
            SplitSectionCommand(paragraph_id=card.sentence.paragraph.id)
        )

    def on_merge_section_clicked(self) -> bool:
        """
        Execute a merge-section command for the current sentence's paragraph.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.paragraph:
            return False
        return self._push_guarded(
            MergeSectionCommand(paragraph_id=card.sentence.paragraph.id)
        )

    def on_split_chapter_clicked(self) -> bool:
        """
        Execute a split-chapter command for the current sentence's section.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.paragraph or not card.sentence.paragraph.section:
            return False
        return self._push_guarded(
            SplitChapterCommand(section_id=card.sentence.paragraph.section.id)
        )

    def on_merge_chapter_clicked(self) -> bool:
        """
        Execute a merge-chapter command for the current sentence's section.

        Returns:
            True if the command executed successfully, else False.

        """
        card = self.card
        if not card.sentence.paragraph or not card.sentence.paragraph.section:
            return False
        return self._push_guarded(
            MergeChapterCommand(section_id=card.sentence.paragraph.section.id)
        )

    def _refused_by_other_edit(self) -> bool:
        """
        Say whether another card's Old English edit refuses an annotation.

        Returns:
            ``True`` when some other card is in edit mode and the window's
            edit guard has answered the attempt.

        Side Effects:
            When refused, the guard flashes the editing card and shows its
            status message (and, on the third attempt, its notice).

        """
        main_window = self.card.main_window
        if main_window is None:
            return False
        guard = main_window.edit_guard
        editing = guard.editing_cards()
        others = [c for c in editing if c is not self.card]
        return bool(others) and guard.blocked("annotate")

    def open_annotation_modal(self) -> None:
        """
        Resolve the current selection and open the appropriate annotation modal.

        Opens nothing while another card is in Old English edit mode; the
        window's edit guard answers instead, as it does for the right-click
        token actions.
        """
        card = self.card
        if self._refused_by_other_edit():
            return
        current_range = card.oe_text_edit.current_range()
        if current_range:
            start_order, end_order = current_range
            idiom = card.oe_text_edit.find_idiom(start_order, end_order)
            if idiom:
                self.open_idiom_modal(idiom)
                return

            self.open_new_idiom_modal(start_order, end_order)
            return

        token: Token | None = card.oe_text_edit.get_selected_token()
        card.oe_text_edit.current_token_index()
        if not token:
            token = card.token_table.get_selected_token()

        if not token:
            if card.oe_text_edit.tokens:
                token = card.oe_text_edit.tokens[0]
                card.token_table.select_token(0)
            else:
                return

        idiom = card.oe_text_edit.find_idiom(token.order_index)
        if idiom:
            self.open_idiom_modal(idiom)
            return

        self.open_token_modal(token)

    def apply_annotation(
        self,
        edit: AnnotationEdit,
        annotation: Annotation,
        *,
        detail: str | None = None,
    ) -> None:
        """
        Save one annotation modal result and paint it on the card.

        Args:
            edit: Edit started before the modal opened.
            annotation: Annotation the modal emitted.

        Keyword Args:
            detail: The modal's annotation summary, shown under Show Details
                if saving fails.

        Side Effects:
            Pushes one undo command. On success, records a created idiom's
            id on ``annotation`` and has the card paint it.

        """
        card = self.card
        command = self.annotation_apply.command_for(edit, annotation, card.sentence.id)
        if not card.push(command, detail=detail):
            return
        self.annotation_apply.finish(annotation, command)
        card.show_applied_annotation(annotation)

    def _run_modal(self, modal: AnnotationModal, edit: AnnotationEdit) -> None:
        """
        Run an annotation modal and save what it applies.

        Args:
            modal: The modal to run.
            edit: Edit started before the modal opened.

        Side Effects:
            Runs ``modal``; each applied annotation is saved through
            :meth:`apply_annotation` with the modal's summary as the detail.
            Afterwards the selection that opened it is dropped.

        """
        modal.annotation_applied.connect(
            lambda annotation: self.apply_annotation(
                edit, annotation, detail=modal.summary_text()
            )
        )
        modal.exec()
        self._drop_selection()

    def _drop_selection(self) -> None:
        """
        End the selection that opened an annotation modal, however it closed.

        Side Effects:
            Clears the card's token or idiom selection and highlight, disables
            Add Note and tells the workspace, which empties the details
            sidebar. Applied, cancelled and window-closed modals all end it.

        """
        card = self.card
        edit = card.oe_text_edit
        shown = edit.get_selected_token()
        if shown is None and (selected := edit.current_range()) is not None:
            shown = edit.get_token(selected[0])
        card.clear_token_selection()
        card.reset_selected_token()
        if shown is not None:
            card.token_selected_for_details.emit(shown, card.sentence, card)

    def open_idiom_modal(self, idiom: Idiom) -> None:
        """
        Open the annotation modal for an existing idiom.

        Args:
            idiom: Idiom to annotate.

        """
        card = self.card
        edit = self.annotation_apply.begin(idiom.annotation)
        annotation = idiom.annotation
        if annotation is None:
            annotation = Annotation(idiom_id=idiom.id)

        modal = AnnotationModal(
            idiom=idiom,
            annotation=annotation,
            parent=card,
            main_window=card.main_window,
        )
        self._run_modal(modal, edit)

    def open_new_idiom_modal(self, start_order: int, end_order: int) -> None:
        """
        Open the annotation modal for a newly selected idiom range.

        Args:
            start_order: Start token order index.
            end_order: End token order index.

        """
        card = self.card
        start_token = card.oe_text_edit.get_token(start_order)
        end_token = card.oe_text_edit.get_token(end_order)
        if not start_token or not end_token:
            return
        edit = self.annotation_apply.begin(None)

        idiom = Idiom(
            sentence_id=card.sentence.id,
            start_token_id=start_token.id,
            end_token_id=end_token.id,
        )
        idiom.start_token = start_token
        idiom.end_token = end_token

        annotation = Annotation()

        modal = AnnotationModal(
            idiom=idiom,
            annotation=annotation,
            parent=card,
            main_window=card.main_window,
        )
        self._run_modal(modal, edit)

    def open_token_modal(self, token: Token) -> None:
        """
        Open the annotation modal for a single token.

        Args:
            token: Token to annotate.

        """
        session = get_runtime_session()
        card = self.card
        annotation = token.annotation
        if annotation is None and token.id:
            annotation = Annotation.get_by_token(token.id, session=session)
        edit = self.annotation_apply.begin(annotation)

        modal = AnnotationModal(
            token=token,
            annotation=annotation,
            parent=card,
            main_window=card.main_window,
        )
        self._run_modal(modal, edit)
