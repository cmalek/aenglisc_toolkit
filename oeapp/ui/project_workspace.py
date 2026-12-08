"""Project workspace UI workflow for chapter/section navigation and reload."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.highlight_store import HighlightStore
from oeapp.ui.sentence_card import SentenceCard
from oeapp.ui.sentence_selection import SelectionTracker, SentenceSelection

if TYPE_CHECKING:
    from oeapp.models.annotation import Annotation
    from oeapp.models.chapter import Chapter
    from oeapp.models.idiom import Idiom
    from oeapp.models.sentence import Sentence
    from oeapp.models.token import Token
    from oeapp.services import AutosaveService
    from oeapp.ui.main_window import MainWindow


class ProjectUI:
    """
    Build out the UI for a particular project inside the main window.

    Important:
        Only run ``ProjectUI(main_window).load(project_id)`` once the main
        window has been built, because it needs to access the main window's
        content+layout.

    Args:
        main_window: Main window hosting project navigation and sentence cards.

    """

    def __init__(self, main_window: MainWindow) -> None:
        """
        Initialize project workspace UI workflow.

        Args:
            main_window: Main window hosting project widgets.

        """
        #: Main window hosting navigation combos and sentence cards.
        self.main_window = main_window
        #: Shared app context for current ids and the undo stack.
        self.app_context = main_window.app_context
        #: Main window actions for token-level workflows.
        self.action_service = main_window.action_service
        #: Sentence cards currently loaded for the active section.
        self.sentence_cards: list[SentenceCard] = []
        #: Paragraph separator widgets currently loaded for the active
        #: section, kept so their palette-derived colors can be recomputed
        #: when the theme changes.
        self.paragraph_separators: list[QWidget] = []
        #: Which sentence cards are selected or pinned in this workspace.
        self.selection = SentenceSelection(parent=main_window)
        #: Session memory of each sentence's highlight mode, shared by the
        #: cards so a section reload keeps it (ADR 0028).
        self.highlight_store = HighlightStore(parent=main_window)
        #: Selects a card when anything inside it is clicked or focused.
        self.selection_tracker = SelectionTracker(self.selection, main_window)
        self.selection_tracker.install()
        #: Layout hosting sentence cards in the main scroll area.
        self.content_layout: QVBoxLayout = cast(
            "QVBoxLayout", self.main_window.content_layout
        )
        #: Token details sidebar on the main window.
        self.token_details_sidebar = main_window.token_details_sidebar
        #: Status message helper bound to the main window.
        self.show_message = main_window.messages.show_message
        #: Warning message helper bound to the main window.
        self.show_warning = main_window.messages.show_warning
        #: Error message helper bound to the main window.
        self.show_error = main_window.messages.show_error
        #: Information message helper bound to the main window.
        self.show_information = main_window.messages.show_information

    @property
    def autosave_service(self) -> AutosaveService | None:
        """
        Get the autosave service owned by the main window.

        Returns:
            Autosave service when configured, else ``None``.

        """
        return self.main_window.autosave_service

    def load(
        self,
        project: Project,
        clear_search: bool = True,
        *,
        sentence_id: int | None = None,
    ) -> None:
        """
        Build the project.

        Args:
            project: Project to load
            clear_search: Whether to clear the search toolbar

        Keyword Args:
            sentence_id: When set, open this sentence's section instead of the
                first section of the first chapter.

        """
        # Clear or re-apply search
        if clear_search:
            self.main_window._clear_search_without_focus_restore()
        else:
            self.main_window.search_controller.perform_search(
                self.main_window.search_input.text(),
                self.main_window.search_scope_combo.currentText(),
                keep_current=project.id == self.app_context.current_project_id,
                project_id=project.id,
            )

        if self.main_window.autosave_service:
            self.main_window.autosave_service.cancel()

        self.app_context.current_project_id = project.id

        # Update chapter dropdown
        self.main_window.chapter_combo.blockSignals(True)  # noqa: FBT003
        self.main_window.chapter_combo.clear()
        for chapter in project.chapters:
            self.main_window.chapter_combo.addItem(chapter.display_title, chapter.id)
        self.main_window.chapter_combo.blockSignals(False)  # noqa: FBT003

        location = (
            self._chapter_and_section_ids(sentence_id)
            if sentence_id is not None
            else None
        )
        if location is not None and self._open_at(*location):
            return
        self._open_first_section(project)

    def _open_first_section(self, project: Project) -> None:
        """
        Show the first section of the first chapter.

        Args:
            project: Project whose chapters were just listed in the combo.

        Side Effects:
            Selecting the chapter runs the chapter-change handler, which loads
            the first section and focuses its first sentence.

        """
        if project.chapters:
            self.main_window.chapter_combo.setCurrentIndex(0)
            chapter_id = project.chapters[0].id
            self.app_context.current_chapter_id = chapter_id
            self.update_sections_for_chapter(chapter_id)
            return
        self.main_window.section_combo.clear()
        self._clear_content()

    def _open_at(self, chapter_id: int, section_id: int) -> bool:
        """
        Show one section without focusing its first sentence.

        Args:
            chapter_id: Chapter to select.
            section_id: Section to load.

        Side Effects:
            Moves the chapter combo with its signal blocked, so the
            chapter-change handler does not load the first section.

        Returns:
            ``False`` when ``chapter_id`` is not in the chapter combo.

        """
        combo = self.main_window.chapter_combo
        combo.blockSignals(True)  # noqa: FBT003
        found = self._set_combo_to_data(combo, chapter_id)
        combo.blockSignals(False)  # noqa: FBT003
        if not found:
            return False
        self.app_context.current_chapter_id = chapter_id
        self.update_sections_for_chapter(chapter_id, section_id=section_id)
        return True

    def _chapter_and_section_ids(self, sentence_id: int) -> tuple[int, int] | None:
        """
        Get the chapter and section that contain a sentence.

        Args:
            sentence_id: Sentence to locate.

        Returns:
            ``(chapter_id, section_id)``, or ``None`` when the sentence or its
            section is missing.

        """
        session = get_runtime_session()
        from oeapp.models.sentence import Sentence  # noqa: PLC0415

        sentence = Sentence.get(sentence_id, session=session)
        paragraph = sentence.paragraph if sentence is not None else None
        section = paragraph.section if paragraph is not None else None
        chapter = section.chapter if section is not None else None
        if (
            section is None
            or chapter is None
            or section.id is None
            or chapter.id is None
        ):
            return None
        return chapter.id, section.id

    def update_sections_for_chapter(
        self, chapter_id: int, section_id: int | None = None
    ) -> None:
        """
        Update section dropdown for the given chapter.

        Args:
            chapter_id: Chapter whose sections should populate the combo.
            section_id: Section to show. The first section is shown when this
                is omitted or not in the chapter.

        """
        session = get_runtime_session()
        # Import here to avoid circular import
        from oeapp.models.chapter import Chapter  # noqa: PLC0415

        chapter = Chapter.get(chapter_id, session=session)
        if not chapter:
            return

        self._fill_section_combo(chapter)

        if section_id is not None and self._open_section(section_id):
            return
        if chapter.sections:
            self.main_window.section_combo.setCurrentIndex(0)
            first_id = chapter.sections[0].id
            self.app_context.current_section_id = first_id
            self.load_section(first_id)
        else:
            self._clear_content()

    def _open_section(self, section_id: int) -> bool:
        """
        Load a section that is already listed in the section combo.

        Args:
            section_id: Section to show.

        Side Effects:
            Moves the section combo with its signal blocked, so the
            section-change handler does not focus the first sentence.

        Returns:
            ``False`` when ``section_id`` is not in the combo.

        """
        combo = self.main_window.section_combo
        combo.blockSignals(True)  # noqa: FBT003
        found = self._set_combo_to_data(combo, section_id)
        combo.blockSignals(False)  # noqa: FBT003
        if not found:
            return False
        self.app_context.current_section_id = section_id
        self.load_section(section_id)
        return True

    def _fill_section_combo(self, chapter: Chapter) -> None:
        """
        List a chapter's sections in the section combo without loading one.

        Args:
            chapter: Chapter whose sections should populate the combo.

        """
        self.main_window.section_combo.blockSignals(True)  # noqa: FBT003
        self.main_window.section_combo.clear()
        for section in chapter.sections:
            self.main_window.section_combo.addItem(section.display_title, section.id)
        self.main_window.section_combo.blockSignals(False)  # noqa: FBT003

    def show_section_of(self, sentence: Sentence) -> SentenceCard | None:
        """
        Load the section that contains a sentence and return its card.

        The chapter and section combos are moved to that section with their
        signals blocked, so the change neither ends a Typed Run nor moves
        focus the way a user's chapter or section change does.

        Args:
            sentence: Sentence whose section should be shown.

        Side Effects:
            Sets the current chapter and section ids, updates both combos, and
            replaces the loaded sentence cards.

        Returns:
            The sentence's card, or ``None`` when its section cannot be found.

        """
        section = sentence.paragraph.section if sentence.paragraph else None
        if section is None or not self._show_section(section.chapter, section.id):
            return None
        return self.find_sentence_card(cast("int", sentence.id))

    def _show_section(self, chapter: Chapter, section_id: int) -> bool:
        """
        Load a section without going through the combo change handlers.

        Args:
            chapter: Chapter that contains the section.
            section_id: Section to load.

        Side Effects:
            Moves both combos with their signals blocked, sets the current
            chapter and section ids, and replaces the loaded sentence cards.

        Returns:
            ``False`` when the chapter or section is not in its combo.

        """
        combo = self.main_window.chapter_combo
        combo.blockSignals(True)  # noqa: FBT003
        found = self._set_combo_to_data(combo, chapter.id)
        combo.blockSignals(False)  # noqa: FBT003
        if not found:
            return False
        self._fill_section_combo(chapter)
        combo = self.main_window.section_combo
        combo.blockSignals(True)  # noqa: FBT003
        found = self._set_combo_to_data(combo, section_id)
        combo.blockSignals(False)  # noqa: FBT003
        if not found:
            return False
        self.app_context.current_chapter_id = chapter.id
        self.app_context.current_section_id = section_id
        self.load_section(section_id)
        return True

    def load_section(self, section_id: int) -> None:
        """
        Load sentences for the given section.

        Args:
            section_id: Section whose sentences should be shown.

        """
        session = get_runtime_session()
        # Import here to avoid circular import
        from oeapp.models.section import Section  # noqa: PLC0415

        section = Section.get(section_id, session=session)
        if not section:
            return

        self.selection.reset()
        self._clear_content()
        self.sentence_cards = []
        self.main_window.sentence_cards = []

        for paragraph in section.paragraphs:
            # Add paragraph separator if not the first paragraph in section
            if paragraph.order > 1:
                self._add_paragraph_separator()

            for sentence in paragraph.sentences:
                card = SentenceCard(
                    sentence,
                    undo_stack=self.app_context.undo_stack,
                    main_window=self.main_window,
                    selection=self.selection,
                    highlight_store=self.highlight_store,
                )
                self.sentence_cards.append(card)
                self.main_window.sentence_cards.append(card)
                self.content_layout.addWidget(card)
                self._connect_card_signals(card)

    def clear_highlighting(self) -> None:
        """
        Return every sentence to no highlighting (View > Clear Highlighting).

        Does not end the Typed Run.

        Side Effects:
            Empties :attr:`highlight_store`; loaded cards reset themselves.

        """
        self.highlight_store.clear_all()

    def find_sentence_card(self, sentence_id: int) -> SentenceCard | None:
        """
        Find a loaded sentence card by sentence id.

        Args:
            sentence_id: Target sentence id.

        Returns:
            Matching sentence card when loaded, else ``None``.

        """
        for card in self.sentence_cards:
            if card.sentence.id == sentence_id:
                return card
        return None

    def get_selected_sentence_card(self) -> SentenceCard | None:
        """
        Get the workspace-local selected sentence card.

        Returns:
            Current sentence card, or ``None`` when no card is selected.

        """
        return self.selection.current

    def _set_combo_to_data(self, combo: QComboBox, target_id: int) -> bool:
        """
        Set combo current index by item data id.

        Args:
            combo: Combo box to update.
            target_id: Item data id to activate.

        Returns:
            ``True`` when target exists in combo, else ``False``.

        """
        for index in range(combo.count()):
            if combo.itemData(index) == target_id:
                combo.setCurrentIndex(index)
                return True
        return False

    def navigate_to_sentence(
        self, chapter_id: int, section_id: int, sentence_id: int
    ) -> SentenceCard | None:
        """
        Load chapter/section for a sentence and return its sentence card.

        Args:
            chapter_id: Target chapter id.
            section_id: Target section id.
            sentence_id: Target sentence id.

        Side Effects:
            When the section is not the one shown, ends the open Typed Run and
            loads the section without moving focus.

        Returns:
            Loaded sentence card when found, else ``None``.

        """
        session = get_runtime_session()
        # Import here to avoid circular import
        from oeapp.models.chapter import Chapter  # noqa: PLC0415

        if self.main_window.section_combo.currentData() != section_id:
            chapter = Chapter.get(chapter_id, session=session)
            if chapter is None:
                return None
            self.app_context.typed_run.end()
            if not self._show_section(chapter, section_id):
                return None
        return self.find_sentence_card(sentence_id)

    def _clear_content(self) -> None:
        """Clear existing content from the layout."""
        for i in reversed(range(self.content_layout.count())):
            item = self.content_layout.itemAt(i)
            if item and item.widget():
                widget = item.widget()
                if widget:
                    widget.deleteLater()
        self.paragraph_separators = []

    def _add_paragraph_separator(self) -> None:
        """Add a paragraph separator to the layout."""
        separator = QWidget()
        separator.setObjectName("paragraph_separator")
        # QSS only paints a plain QWidget's background with this attribute.
        separator.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        separator.setFixedHeight(20)
        self.content_layout.addWidget(separator)
        self.paragraph_separators.append(separator)

    def _connect_card_signals(self, card: SentenceCard) -> None:
        """
        Connect signals for a sentence card.

        Args:
            card: Sentence card whose signals should be wired.

        """
        card.translation_edit.textChanged.connect(self._on_translation_changed)
        card.oe_text_edit.textChanged.connect(self._on_sentence_text_changed)
        card.sentence_merged.connect(self._on_sentence_merged)
        card.sentence_added.connect(self._on_sentence_added)
        card.sentence_deleted.connect(self._on_sentence_deleted)
        card.structure_changed.connect(self._on_structure_changed)
        card.token_selected_for_details.connect(self._on_token_selected_for_details)
        card.idiom_selected_for_details.connect(self._on_idiom_selected_for_details)
        card.annotation_applied.connect(self._on_annotation_applied)
        card.edit_mode_started.connect(
            lambda: self.main_window.update_search_ui_state(True)  # noqa: FBT003
        )
        card.edit_mode_finished.connect(
            lambda: self.main_window.update_search_ui_state(False)  # noqa: FBT003
        )
        card.edit_mode_started.connect(
            self.main_window._clear_search_without_focus_restore
        )

    def _can_reload_current_project(self) -> bool:
        """
        Return whether the workspace can reload the active project.

        Returns:
            ``True`` when session and current project id are available.

        """
        return bool(self.app_context.session) and self.app_context.has_current_project()

    def _reload_after_structure_change(
        self,
        *,
        clear_search: bool,
        message: str | None = None,
        sentence_id: int | None = None,
        select_id: int | None = None,
        keep_selection: bool = True,
    ) -> bool:
        """
        Reload project structure after merge/add/delete while preserving undo.

        Keyword Args:
            clear_search: Whether to clear search state before reload.
            message: Optional status message shown after reload.
            sentence_id: When set, reopen this sentence's section.
            select_id: Sentence whose rebuilt card is selected afterwards.
            keep_selection: When ``select_id`` is not given, re-select the
                sentence that was current before the reload. ``False`` leaves
                the selection empty (delete, add).

        Side Effects:
            Rebuilds every card and, on the next event-loop turn, selects the
            rebuilt card of the acted-on sentence.

        Returns:
            ``True`` when reload completed, else ``False``.

        """
        session = get_runtime_session()
        if not self._can_reload_current_project():
            return False

        project_id = self.app_context.current_project_id
        if project_id is None:
            return False

        project = Project.get(project_id, session=session)
        if project is None:
            return False

        current = self.selection.current
        prior_id = current.sentence.id if current is not None else None
        self.load(project, clear_search=clear_search, sentence_id=sentence_id)

        self.main_window.reload_main_window()
        target_id = select_id
        if target_id is None and keep_selection:
            target_id = prior_id
        if target_id is not None:
            self._reselect_later(target_id)

        if message:
            self.show_message(message, duration=2000)
        return True

    def _reselect_later(self, sentence_id: int) -> None:
        """
        Select the rebuilt card of a sentence once the reload has settled.

        Args:
            sentence_id: Sentence whose card is selected; a sentence that no
                longer exists leaves the selection empty.

        Side Effects:
            Schedules a zero-delay selection; never pins the card.

        """

        def _select() -> None:
            card = self.find_sentence_card(sentence_id)
            if card is not None and self.selection.current is None:
                self.selection.select(cast("SentenceCard", card))

        QTimer.singleShot(0, _select)

    def reload(self, sentence_id: int | None = None) -> None:
        """
        Reload the entire project structure from database.

        This is needed after structural changes like merge/undo merge
        that change the number of sentences.

        Args:
            sentence_id: When set, reopen this sentence's section instead of
                the first section.

        """
        self._reload_after_structure_change(clear_search=False, sentence_id=sentence_id)

    def refresh(self) -> None:
        """
        Refresh all sentence cards from database.

        - If there is no database or the current project ID is not set, do nothing.
        - Reload annotations for all sentence cards.
        """
        if not self._can_reload_current_project():
            return
        # Reload annotations for all cards
        for card in self.sentence_cards:
            if card.sentence.id:
                card.set_tokens()

        # Re-apply search highlighting after refresh
        self.main_window.search_controller.perform_search(
            self.main_window.search_input.text(),
            self.main_window.search_scope_combo.currentText(),
            keep_current=True,
        )

    def save(self) -> None:
        """
        Save current project.
        """
        if not self._can_reload_current_project():
            self.show_warning("No project open")
            return
        if self.autosave_service:
            # A failure is reported through the autosave service's signal.
            if self.autosave_service.save_now():
                self.show_message("Project saved")
        else:
            self.show_information("Project saved (autosave enabled)", title="Info")

    def _on_translation_changed(self) -> None:
        """
        Handle translation text change by autosaving.
        """
        if self.autosave_service:
            self.show_message("Saving...", duration=500)
            self.autosave_service.trigger()

    def _on_sentence_text_changed(self) -> None:
        """
        Handle sentence text change by autosaving.
        """
        if self.autosave_service:
            self.show_message("Saving...", duration=500)
            self.autosave_service.trigger()

    def _on_sentence_merged(self, sentence_id: int) -> None:
        """
        Handle sentence merge signal.

        Reloads the project from the database to refresh all sentence cards
        after a merge operation and selects the surviving sentence's card.

        Args:
            sentence_id: ID of the surviving (current) sentence

        """
        self._reload_after_structure_change(
            clear_search=False,
            message="Sentences merged",
            select_id=sentence_id,
        )

    def _on_sentence_added(self, sentence_id: int) -> None:
        """
        Handle sentence added signal.

        Reloads the project from the database to refresh all sentence cards
        after adding a new sentence, then puts the new sentence card in edit mode.

        Args:
            sentence_id: ID of the newly added sentence

        """
        # The new card is pinned for editing; never re-select the old one.
        if not self._reload_after_structure_change(
            clear_search=True, keep_selection=False
        ):
            return

        new_card = self.find_sentence_card(sentence_id)

        if new_card:
            # Defer focus to the next event-loop cycle so it is not overridden
            # by immediate post-load UI updates.
            _new_card = cast("SentenceCard", new_card)

            def _focus_new_card(card: SentenceCard = _new_card) -> None:
                self.main_window.ensure_visible(card)
                card.enter_edit_mode()
                card.flash_added()

            QTimer.singleShot(0, _focus_new_card)

        self.show_message("Sentence added", duration=2000)

    def _on_structure_changed(self, sentence_id: int) -> None:
        """
        Handle hierarchy structure changed signal.

        Reloads the project from the database to refresh all sentence cards
        after a paragraph/section/chapter split or merge, then scrolls back
        to the same sentence card — but does not enter edit mode or flash it,
        since nothing was "added".

        Args:
            sentence_id: ID of the sentence whose hierarchy context changed

        """
        if not self._reload_after_structure_change(
            clear_search=True, sentence_id=sentence_id, select_id=sentence_id
        ):
            return

        card = self.find_sentence_card(sentence_id)

        if card:
            _card = cast("SentenceCard", card)

            def _scroll_to_card(card: SentenceCard = _card) -> None:
                self.main_window.ensure_visible(card)

            QTimer.singleShot(0, _scroll_to_card)

    def _on_sentence_deleted(self, sentence_id: int) -> None:  # noqa: ARG002
        """
        Handle sentence deleted signal.

        Reloads the project from the database to refresh all sentence cards
        after a deletion operation.

        Args:
            sentence_id: ID of the deleted sentence

        """
        # Deliberately leave the selection EMPTY: the acted-on sentence is gone
        # and picking a neighbour would be a guess (controller Ruling 11).
        self._reload_after_structure_change(
            clear_search=False,
            message="Sentence deleted",
            keep_selection=False,
        )

    def _on_token_selected_for_details(
        self, token: Token, sentence: Sentence, sentence_card: SentenceCard
    ) -> None:
        """
        Handle token selection for details sidebar.

        Args:
            token: Selected token
            sentence: Sentence containing the token
            sentence_card: Sentence card containing the token

        Side Effects:
            Ends a Typed Run open on any other sentence.

        """
        self.app_context.typed_run.end_unless(sentence.id)
        # Clear selection on all other sentence cards to ensure only one selection
        # exists across the entire project view
        for other_card in self.sentence_cards:
            if other_card != sentence_card:
                other_card.clear_token_selection()

        # Check if token is being deselected (selected_token_index is None)
        if sentence_card.oe_text_edit.current_token_index() is None:
            # Clear sidebar
            self.token_details_sidebar.clear_sidebar()
        else:
            # Update sidebar with token details
            self.token_details_sidebar.render_token(token, sentence)

            # Store reference to currently selected sentence card
            self.selection.select(sentence_card)

    def _on_idiom_selected_for_details(
        self, idiom: Idiom, sentence: Sentence, sentence_card: SentenceCard
    ) -> None:
        """
        Handle idiom selection for details sidebar.

        Args:
            idiom: Selected idiom
            sentence: Sentence containing the idiom
            sentence_card: Sentence card containing the idiom

        Side Effects:
            Ends a Typed Run open on any other sentence.

        """
        self.app_context.typed_run.end_unless(sentence.id)
        # Clear selection on all other sentence cards
        for other_card in self.sentence_cards:
            if other_card != sentence_card:
                other_card.clear_token_selection()

        # Update sidebar with idiom details
        self.token_details_sidebar.render_idiom(idiom, sentence)

        # Store reference to currently selected sentence card
        self.selection.select(sentence_card)

    def _on_annotation_applied(self, annotation: Annotation) -> None:
        """
        Handle annotation applied signal.

        If the annotation is for the currently selected token in the sidebar,
        refresh the sidebar.

        Args:
            annotation: Applied annotation

        """
        # Check if this annotation is for the currently selected token
        if not self.app_context.has_current_project():
            return
        card = self.get_selected_sentence_card()
        if card is None:
            return
        order_index = card.oe_text_edit.current_token_index()
        if order_index is None:
            return
        token = card.oe_text_edit.tokens_by_index.get(order_index)
        if token and token.id == annotation.token_id:
            # Refresh sidebar with updated annotation
            # Refresh token from database to ensure annotation relationship
            # is up-to-date
            session = self.app_context.session
            if session:
                session.refresh(token)
            self.token_details_sidebar.render_token(token, card.sentence)
