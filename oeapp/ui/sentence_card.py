"""Sentence card UI component."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import (
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QFont,
    QTextCursor,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from oeapp.commands import push_command
from oeapp.mixins import TokenOccurrenceMixin
from oeapp.models import Annotation
from oeapp.models.headings import HeadingRole, allowed_role
from oeapp.models.sentence import Sentence
from oeapp.ui.dialogs import NoteDialog
from oeapp.ui.highlighting import SearchHighlighter, WholeSentenceHighlighter
from oeapp.ui.mixins import AnnotationLookupsMixin, ThemedWidgetMixin
from oeapp.ui.notes_panel import NotesPanel
from oeapp.ui.oe_text_edit import OldEnglishTextEdit
from oeapp.ui.search_controller import normalized_oe_query
from oeapp.ui.sentence_actions import SentenceAction
from oeapp.ui.sentence_card_controller import HierarchyPosition, SentenceCardController
from oeapp.ui.sentence_selection import SentenceSelection
from oeapp.ui.theming import Palette, set_style_property
from oeapp.ui.token_table import TokenTable
from oeapp.ui.translation_undo_filter import TranslationUndoFilter
from oeapp.ui.typed_run import TypedRun

if TYPE_CHECKING:
    from oeapp.commands.abstract import Command
    from oeapp.models.search_result import SearchResult
    from oeapp.models.token import Token
    from oeapp.ui.main_window import MainWindow

#: Handler method name per action, looked up at call time.
_ACTION_HANDLERS: Final[dict[SentenceAction, str]] = {
    SentenceAction.EDIT_OE: "_on_edit_oe_clicked",
    SentenceAction.SAVE_OE: "_on_save_oe_clicked",
    SentenceAction.CANCEL_EDIT: "_on_cancel_edit_clicked",
    SentenceAction.ADD_NOTE: "_on_add_note_clicked",
    SentenceAction.ADD_BEFORE: "_on_add_sentence_before_clicked",
    SentenceAction.ADD_AFTER: "_on_add_sentence_after_clicked",
    SentenceAction.MERGE_NEXT: "_on_merge_clicked",
    SentenceAction.TOGGLE_TABLE: "_toggle_token_table",
    SentenceAction.DELETE: "_on_delete_clicked",
}


class SentenceCard(
    ThemedWidgetMixin, AnnotationLookupsMixin, TokenOccurrenceMixin, QWidget
):
    """
    Widget representing a sentence card with annotations.

    Args:
        sentence: Sentence model instance

    Keyword Args:
        undo_stack: Project-scoped undo stack for undoable edits
        main_window: Main window this card belongs to
        parent: Parent widget

    """

    #: Signal emitted when a sentence is merged
    sentence_merged = Signal(int)  # Emits current sentence ID
    #: Signal emitted when a sentence is added
    sentence_added = Signal(int)  # Emits new sentence ID
    #: Signal emitted when the paragraph/section/chapter hierarchy changes
    #: around this sentence (split/merge). Distinct from sentence_added:
    #: no new sentence exists, so listeners must not enter edit mode or
    #: flash the card.
    structure_changed = Signal(int)  # Emits current sentence ID
    #: Signal emitted when a sentence is deleted
    sentence_deleted = Signal(int)  # Emits deleted sentence ID
    # Signal emitted when a token is selected for details sidebar
    #: Note: Using object for SentenceCard to avoid circular import
    token_selected_for_details = Signal(
        object, object, object
    )  # Token, Sentence, SentenceCard
    #: Idiom selected for details.
    idiom_selected_for_details = Signal(
        object, object, object
    )  # Idiom, Sentence, SentenceCard
    #: Signal emitted when an annotation is applied
    annotation_applied = Signal(Annotation)
    #: Signal emitted when entering edit mode
    edit_mode_started = Signal()
    #: Signal emitted when exiting edit mode
    edit_mode_finished = Signal()
    #: Emitted when the enabled state of any :class:`SentenceAction` may have
    #: changed (edit mode, selection, token table).
    actions_changed = Signal()

    def __init__(
        self,
        sentence: Sentence,
        undo_stack: QUndoStack,
        main_window: "MainWindow | None" = None,
        parent: QWidget | None = None,
        *,
        selection: SentenceSelection | None = None,
    ):
        """
        Initialize the instance.

        Args:
            sentence: Sentence.
            undo_stack: Project-scoped undo stack. Required — SentenceCard has
                no ORM-direct fallback for persistence.
            main_window: Main window.
            parent: Parent.

        Keyword Args:
            selection: Workspace selection state; a private one is created
                when omitted so a card works outside a workspace.

        """
        super().__init__(parent)
        #: Selection and pinning state shared with the workspace.
        self.selection = selection if selection is not None else SentenceSelection()
        #: True while a token range is selected and a note may be added.
        self._note_range_ready = False
        #: The sentence this card represents
        self.sentence = sentence
        #: The project-scoped undo stack this card pushes commands onto
        self.undo_stack = undo_stack
        #: The main window this card belongs to
        self.main_window = main_window
        #: The token table for this card
        self.token_table = TokenTable()
        #: The sentence highlighter for this card
        self.sentence_highlighter: WholeSentenceHighlighter = WholeSentenceHighlighter()
        #: The timer for the flash restore after a new sentence is added
        self._flash_restore_timer = QTimer(self)
        self._flash_restore_timer.setSingleShot(True)
        self._flash_restore_timer.timeout.connect(self._clear_added_flash)
        #: True while :meth:`set_translation_text` writes the editor.
        self._writing_translation = False
        self.setObjectName("sentence-card")
        #: Controller for command execution and annotation modal routing.
        self.controller = SentenceCardController(self)
        self.build()
        #: Controller for command execution and annotation modal routing.
        self.controller = SentenceCardController(self)
        self.edit_oe_button.clicked.connect(
            self.sentence_highlighter._on_edit_oe_clicked
        )
        self.edit_mode_finished.connect(self.reapply_search)
        self.edit_mode_started.connect(self.actions_changed)
        self.edit_mode_finished.connect(self.actions_changed)
        self.set_tokens()
        # We need to do this here because it has to come after
        # :meth:`set_tokens()` is called to set up all the lookups
        # and mappings for the tokens on OldEnglishTextEdit.
        self.sentence_highlighter.sentence_card = self

    @property
    def typed_run(self) -> TypedRun | None:
        """
        Get the application Typed Run.

        Returns:
            The main window's Typed Run, or ``None`` without a main window.

        """
        if self.main_window is None:
            return None
        return self.main_window.app_context.typed_run

    def push(self, command: "Command", *, detail: str | None = None) -> bool:
        """
        Run a command on this card's undo stack, reporting a failure.

        Args:
            command: The command to run and record.

        Keyword Args:
            detail: Text the user typed, for the warning's details.

        Side Effects:
            Runs ``command``. With a main window, a failure that is not a
            refusal is reported and the view reopens at this sentence.

        Returns:
            ``True`` if ``command`` succeeded.

        """
        if self.main_window is None:
            return push_command(self.undo_stack, command)
        return self.main_window.app_context.push_command(
            command,
            stack=self.undo_stack,
            sentence_id=self.sentence.id,
            detail=detail,
        )

    def end_typed_run(self) -> None:
        """
        Close the open Typed Run, if any.

        Side Effects:
            Later translation edits start a new undo step.

        """
        if self.typed_run is not None:
            self.typed_run.end()

    @property
    def has_focus(self) -> bool:
        """
        Check if this sentence card has focus.

        Returns:
            The computed value.

        """
        return any(
            [
                self.hasFocus(),
                self.token_table.has_focus,
                self.translation_edit.hasFocus(),
                self.oe_text_edit.hasFocus(),
            ]
        )

    def focus_translation(self) -> None:
        """
        Focus translation field.
        """
        self.translation_edit.setFocus()

    def clear_token_selection(self) -> None:
        """
        Clear token selection and highlight.

        This means:

        - Cancel any pending deselection timer
        - Clear the selected token index
        - Clear the selected token range
        """
        self.oe_text_edit.reset_selection()

    def set_tokens(self) -> None:
        """
        Set tokens for this sentence card.  This will also load the annotations
        for the tokens.

        Args:
            _tokens: List of tokens (optional, ignored in favor of
                self.sentence.sorted_tokens)

        """
        self.oe_text_edit.set_tokens()
        self.token_table.set_tokens(self.oe_text_edit.tokens)

    def reset_selected_token(self) -> None:
        """
        Disable the add note button when we have deselected tokens.
        """
        self.add_note_button.setEnabled(False)
        self._note_range_ready = False
        self.actions_changed.emit()

    def action_enabled(self, action: SentenceAction) -> bool:
        """
        Report whether an action is currently available.

        Args:
            action: The action to test.

        Returns:
            True if the action can be performed now.

        """
        editing = self.oe_text_edit.in_edit_mode
        if action is SentenceAction.EDIT_OE:
            return not editing
        if action in {SentenceAction.SAVE_OE, SentenceAction.CANCEL_EDIT}:
            return editing
        if action is SentenceAction.ADD_NOTE:
            return (
                not editing
                and self._note_range_ready
                and (
                    self.oe_text_edit.current_range() is not None
                    or self.oe_text_edit.current_token_index() is not None
                )
            )
        if action is SentenceAction.MARK_AS:
            return False
        return self.sentence.id is not None

    def perform_action(self, action: SentenceAction) -> None:
        """
        Run an action through its existing handler.

        Args:
            action: The action to perform.

        """
        if action is SentenceAction.MARK_AS:
            return  # Opens the header pill menu once the header lands (Task 9).
        getattr(self, _ACTION_HANDLERS[action])()

    def enter_edit_mode(self) -> bool:
        """
        Programmatically enter edit mode and focus the Old English text box.

        Returns:
            True if successful, False otherwise

        """
        if self.oe_text_edit.in_edit_mode:
            # Already in edit mode, just focus
            self.oe_text_edit.setFocus()
            return True

        # Enter edit mode
        self._on_edit_oe_clicked()
        # Set focus on OE text edit
        self.oe_text_edit.setFocus()
        return True

    def flash_added(self) -> None:
        """
        Briefly flash the card background to indicate a new sentence was added.

        Side Effects:
            Sets the ``flash`` style property and starts the restore timer.
        """
        set_style_property(self, "flash", "true")
        self._flash_restore_timer.start(550)

    def _clear_added_flash(self) -> None:
        """
        Clear the flash style property after the temporary add flash.

        Side Effects:
            Clears the ``flash`` style property.
        """
        set_style_property(self, "flash", None)

    def reapply_search(self) -> int:
        """
        Re-run the main window's active search against this card.

        Called after edit mode ends, because saving re-tokenizes the sentence
        and the search layer is a cache that is not trusted across a token
        change.

        Returns:
            Number of matches found, or 0 when there is no active search.

        """
        search_input = getattr(self.main_window, "search_input", None)
        scope_combo = getattr(self.main_window, "search_scope_combo", None)
        if search_input is None or scope_combo is None:
            return 0
        pattern = search_input.text()
        if not pattern:
            return 0
        scope = scope_combo.currentText()
        current, ordinal = self._current_match_from_controller()
        return self.highlight_search(
            pattern, scope, normalized_oe_query(pattern, scope), None, current, ordinal
        )

    def _current_match_from_controller(
        self,
    ) -> tuple["SearchResult | None", int | None]:
        """
        Ask the search controller for the Current Match and its note ordinal.

        Returns:
            The Current Match and, for a note result, its ordinal among the
            sentence's note results; ``(None, None)`` without a controller.

        """
        controller = getattr(self.main_window, "search_controller", None)
        if controller is None:
            return None, None
        current = controller.current_result()
        if current is None or current.sentence_id != self.sentence.id:
            return None, None
        if current.match_kind != "note_text":
            return current, None
        return current, controller.current_note_ordinal(current)

    def highlight_search(  # noqa: PLR0913, PLR0917
        self,
        pattern: str,
        scope: str,
        normalized_oe: str | None = None,
        oe_token_ids: set[int] | None = None,
        current: "SearchResult | None" = None,
        current_note_ordinal: int | None = None,
    ) -> int:
        """
        Highlight matches in OE text, translation, and notes.

        Args:
            pattern: Search pattern
            scope: Search scope ("OE Text", "ModE text", "Notes", "All")
            normalized_oe: Normalized OE query for token/root matching.
            oe_token_ids: Optional precomputed token ids to highlight.
            current: The Current Match; painted orange only if it belongs to
                this card's sentence.
            current_note_ordinal: Ordinal of the Current Match among this
                sentence's matching notes, when it is a note result.

        Returns:
            int: Number of matches found

        """
        total_matches = 0
        if current is None or current.sentence_id != self.sentence.id:
            current = None

        # OE Text scope
        if scope in ["OE Text", "Notes", "All"]:
            total_matches += self._highlight_oe_search(
                pattern, normalized_oe, oe_token_ids, current
            )
        else:
            SearchHighlighter.clear_highlight(self.oe_text_edit)

        # ModE text scope
        if scope in ["ModE text", "All"]:
            total_matches += SearchHighlighter.highlight_text(
                self.translation_edit, pattern
            )
            if current is not None and current.match_kind == "mode_text":
                self._mark_current_mode_text(pattern)
        else:
            SearchHighlighter.clear_highlight(self.translation_edit)

        # Notes scope
        if scope in ["Notes", "All"]:
            ordinal = (
                current_note_ordinal
                if current is not None and current.match_kind == "note_text"
                else None
            )
            total_matches += self.notes_panel.highlight_search(
                pattern, current_note_ordinal=ordinal
            )
        else:
            self.notes_panel.highlight_search("")

        # Make translation_edit read-only when search is active to allow
        # N/Shift-N shortcuts
        self.translation_edit.setReadOnly(bool(pattern))

        return total_matches

    def _highlight_oe_search(
        self,
        pattern: str,
        normalized_oe: str | None,
        oe_token_ids: set[int] | None,
        current: "SearchResult | None" = None,
    ) -> int:
        """
        Highlight OE token matches for search.

        Args:
            pattern: Raw search query.
            normalized_oe: Normalized OE query, if enabled.
            oe_token_ids: Optional precomputed token id set.
            current: This sentence's Current Match, if it is an OE result.

        Returns:
            Number of OE matches highlighted.

        """
        if not pattern:
            return SearchHighlighter.highlight_text(self.oe_text_edit, pattern)
        token_ids = oe_token_ids if oe_token_ids is not None else set()
        if not token_ids and normalized_oe:
            token_ids = self._matching_oe_token_ids(normalized_oe)
        if token_ids:
            current_token_id = (
                current.token_id
                if current is not None
                and current.match_kind in {"oe_surface", "oe_root"}
                else None
            )
            return SearchHighlighter.highlight_token_ids(
                self.oe_text_edit, token_ids, current_token_id=current_token_id
            )
        return SearchHighlighter.highlight_text(self.oe_text_edit, pattern)

    def _mark_current_mode_text(self, pattern: str) -> None:
        """
        Mark the first ModE occurrence of ``pattern`` as the Current Match.

        Args:
            pattern: Raw search query.

        """
        found = SearchHighlighter.first_match_range(self.translation_edit, pattern)
        if found is not None:
            SearchHighlighter.mark_current_range(self.translation_edit, *found)

    def _matching_oe_token_ids(self, normalized_oe: str) -> set[int]:
        """
        Return token ids that match normalized surface/root fields.

        Args:
            normalized_oe: Normalized OE query.

        Returns:
            Set of matching token ids.

        """
        token_ids: set[int] = set()
        for token in self.oe_text_edit.tokens:
            if token.id is None:
                continue
            if normalized_oe in (token.surface_normalized or ""):
                token_ids.add(token.id)
                continue
            root = token.annotation.root_normalized if token.annotation else None
            if root and normalized_oe in root:
                token_ids.add(token.id)
        return token_ids

    def focus_token_by_id(self, token_id: int | None) -> None:
        """
        Focus a token selection by token id.

        Args:
            token_id: Token id to focus.

        """
        if token_id is None:
            self.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        token = next(
            (item for item in self.oe_text_edit.tokens if item.id == token_id), None
        )
        if token is None:
            self.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self.oe_text_edit.set_selected_token_index(token.order_index)
        self.oe_text_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    # -------------------------------------------------------------------------
    # Build methods
    # -------------------------------------------------------------------------

    def build_paragraph_header(self) -> QLabel:
        """
        Add the paragraph header to the layout and return the sentence number label.

        - Add Display Order
        - Add Paragraph Number
        - Add Sentence Number

        Args:
            layout: Layout to add the paragraph header to


        Returns:
            The computed value.

        """
        self.sentence_number_label = QLabel(self._line_reference_text())
        self.sentence_number_label.setFont(QFont("Helvetica", 14, QFont.Weight.Bold))
        return self.sentence_number_label

    def build_sentence_actions(self) -> QHBoxLayout:
        """
        Add the sentence actions (menus and buttons) to the layout and return
        the layout.

        - Add Sentence Button with menu for adding a sentence before or after
        - Toggle Paragraph Start button with menu for toggling the paragraph start
        - Merge with next button
        - Delete button

        Returns:
            Layout with the sentence actions (menus and buttons)

        """
        layout = QHBoxLayout()
        self.add_sentence_button = QPushButton("Add Sentence")
        # Create menu for Add Sentence button
        add_sentence_menu = QMenu(self)
        before_action = add_sentence_menu.addAction("Before")
        before_action.triggered.connect(self._on_add_sentence_before_clicked)
        after_action = add_sentence_menu.addAction("After")
        after_action.triggered.connect(self._on_add_sentence_after_clicked)
        self.add_sentence_button.setMenu(add_sentence_menu)
        self.toggle_paragraph_button = QPushButton("Mark as ...")
        self.paragraph_menu = QMenu(self)
        self.toggle_paragraph_button.setMenu(self.paragraph_menu)
        self._update_paragraph_button_state()
        self.merge_button = QPushButton("Merge with next")
        self.merge_button.clicked.connect(self._on_merge_clicked)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._on_delete_clicked)
        layout.addStretch()
        layout.addWidget(self.add_sentence_button)
        layout.addWidget(self.toggle_paragraph_button)
        layout.addWidget(self.merge_button)
        layout.addWidget(self.delete_button)
        return layout

    def build_oe_text_label_line(self) -> QHBoxLayout:
        """
        Add the OE text label line to the layout.

        - Add "Old English:" label
        - Add Add Note button
        - Add Edit OE button
        - Add Save OE button
        - Add Cancel Edit button
        - Add Dropdown for highlighting options

            - Part of Speech
            - Case
            - Number
            - Idioms

        Returns:
            Layout with the OE text label line

        """
        layout = QHBoxLayout()
        # Add "Old English:" label
        self.oe_label = QLabel("Old English:")
        self.oe_label.setFont(QFont("DOE", 18))
        layout.addWidget(self.oe_label)
        layout.addStretch()

        # Add Note button
        self.add_note_button = QPushButton("Add Note")
        self.add_note_button.clicked.connect(self._on_add_note_clicked)
        self.add_note_button.setEnabled(False)  # Disabled until tokens are selected
        layout.addWidget(self.add_note_button)

        # Edit OE button
        self.edit_oe_button = QPushButton("Edit OE")
        self.edit_oe_button.clicked.connect(self._on_edit_oe_clicked)
        layout.addWidget(self.edit_oe_button)

        # Save OE and Cancel Edit buttons (initially hidden)
        self.save_oe_button = QPushButton("Save OE")
        self.save_oe_button.clicked.connect(self._on_save_oe_clicked)
        self.save_oe_button.setVisible(False)
        layout.addWidget(self.save_oe_button)

        self.cancel_edit_button = QPushButton("Cancel Edit")
        self.cancel_edit_button.clicked.connect(self._on_cancel_edit_clicked)
        self.cancel_edit_button.setVisible(False)
        layout.addWidget(self.cancel_edit_button)

        highlighting_label = QLabel("Highlighting:")
        layout.addWidget(highlighting_label)
        highlighter = cast("WholeSentenceHighlighter", self.sentence_highlighter)
        self.highlighting_combo = highlighter.build_combo_box()
        layout.addWidget(self.highlighting_combo)

        return layout

    def build_oe_text_edit(self) -> OldEnglishTextEdit:
        """
        Build the OE text edit widget.

        Returns:
            OE text edit widget

        """
        oe_text_edit = OldEnglishTextEdit()
        oe_text_edit.setPlainText(self.sentence.text_oe)
        oe_text_edit.setFont(QFont("DOE", 18))
        oe_text_edit.setPlaceholderText("Enter Old English text...")
        return oe_text_edit

    def build_token_table(self) -> QPushButton:
        """
        Build the token table widget.

        Returns:
            Button to toggle the token table

        """
        # Token annotation grid (hidden by default)
        self.token_table.annotation_requested.connect(self._open_annotation_modal)
        self.token_table.token_selected.connect(self._on_token_table_token_selected)
        self.token_table.setVisible(False)
        self.set_tokens()
        button = QPushButton("Show Token Table")
        button.clicked.connect(self._toggle_token_table)
        return button

    def build_translation_edit(self) -> tuple[QHBoxLayout, QTextEdit]:
        """
        Build the translation edit widget.

        Returns:
            Tuple with the layout and the translation edit widget

        """
        layout = QHBoxLayout()
        # Label for the translation edit
        translation_label = QLabel("Modern English Translation:")
        translation_label.setFont(QFont("Helvetica", 16))
        layout.addWidget(translation_label)
        layout.addStretch()

        # Toggle button for token table
        layout.addWidget(self.token_table_toggle_button)

        # Translation edit
        edit = QTextEdit()
        edit.setPlainText(self.sentence.text_modern or "")
        edit.setFont(QFont("Helvetica", 16))
        edit.setPlaceholderText("Enter Modern English translation...")
        edit.setMaximumHeight(100)
        edit.setUndoRedoEnabled(False)
        edit.installEventFilter(TranslationUndoFilter(edit))
        edit.textChanged.connect(self._on_translation_changed)
        typed_run = self.typed_run
        sentence_id = self.sentence.id
        if typed_run is not None and sentence_id is not None:
            edit.destroyed.connect(lambda *_: typed_run.end_for(sentence_id))
        return layout, edit

    def set_translation_text(self, text: str) -> None:
        """
        Show ``text`` in the Modern English editor without pushing an edit.

        Args:
            text: Translation text to show.

        Side Effects:
            Replaces the editor text, moves the cursor to the end, and sets
            ``sentence.text_modern`` to ``text``. ``textChanged`` fires but
            pushes no command.

        """
        self.sentence.text_modern = text
        self._writing_translation = True
        try:
            self.translation_edit.setPlainText(text)
        finally:
            self._writing_translation = False
        self.translation_edit.moveCursor(QTextCursor.MoveOperation.End)

    def build_notes_panel(self) -> tuple[QLabel, NotesPanel]:
        """
        Build the notes panel widget.  This is the panel below the translation edit
        that shows the notes for the sentence.

        Returns:
            Notes panel widget

        """
        notes_label = QLabel("Notes:")
        notes_label.setFont(QFont("Helvetica", 10))

        notes_panel = NotesPanel(sentence=self.sentence, parent=self)
        return notes_label, notes_panel

    def build(self) -> None:
        """
        Build the sentence card widget.

        - Paragraph header: [Display Order] ¶:Paragraph Number S:Sentence Number
        - Sentence actions (menus and buttons):

            - Add Sentence Button with menu for adding a sentence before or after
            - Toggle Paragraph Start button with menu for toggling the paragraph start
            - Merge with next button
            - Delete button

        - The label for the Old English text edit, and related buttons and
          highlighting options:

            - Old English: label
            - Add Note button: button to add a note to the sentence
            - Edit OE button: button to edit the Old English text
            - Save OE button: button to save the Old English text
            - Cancel Edit button: button to cancel the edit of the Old English text
            - Dropdown for highlighting options: Part of Speech, Case, Number, Idioms

        - Old English text edit itself
        - Token annotation grid (hidden by default)
        - Modern English translation edit with toggle button for token table
        - Notes panel

        Returns:
            Sentence card widget

        """
        # QSS only paints a custom QWidget's background with this attribute.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Add paragraph header: [Display Order] ¶:Paragraph Number S:Sentence Number
        layout.addWidget(self.build_paragraph_header())
        # Action buttons
        layout.addLayout(self.build_sentence_actions())
        # Old English text line (editable) its buttons and highlighting dropdown
        layout.addLayout(self.build_oe_text_label_line())
        # Old English text edit
        self.oe_text_edit = self.build_oe_text_edit()
        self.oe_text_edit.sentence_card = self
        layout.addWidget(self.oe_text_edit)
        # Token annotation grid (hidden by default)
        self.token_table_toggle_button = self.build_token_table()
        layout.addWidget(self.token_table)
        # Modern English translation edit
        translation_label_layout, self.translation_edit = self.build_translation_edit()
        layout.addLayout(translation_label_layout)
        layout.addWidget(self.translation_edit)
        # Notes section
        notes_label, self.notes_panel = self.build_notes_panel()
        layout.addWidget(notes_label)
        layout.addWidget(self.notes_panel)
        # Update notes display on initialization
        self.notes_panel.update_notes()

        layout.addStretch()
        self._apply_verse_background_style()

    def _line_reference_text(self) -> str:
        """
        Build the sentence/verse reference label used in card headers.

        Returns:
            The formatted reference label.

        """
        paragraph_order = (
            self.sentence.paragraph.order if self.sentence.paragraph else 0
        )
        return (
            f"[{self.sentence.display_order}] ¶:{paragraph_order} "
            f"{self.sentence.reference_label}"
        )

    def _apply_verse_background_style(self) -> None:
        """
        Mark stanza sentences so the template paints the verse background.

        Side Effects:
            Sets the ``verse`` style property for verse sentences.
        """
        if self.sentence.is_verse:
            set_style_property(self, "verse", "true")

    def on_theme_changed(self, palette: Palette) -> None:  # noqa: ARG002
        """
        Recompose token highlighting after the application palette changes.

        The verse and flash backgrounds follow the application stylesheet on
        their own. The highlight layers resolve their styles at compose time,
        so recomposing them recolours the mode, span and search layers.

        Args:
            palette: The newly active palette.

        Side Effects:
            Re-applies the sentence highlighter and recomposes the layers.

        """
        self.sentence_highlighter.highlight()
        self.oe_text_edit.recompose_highlights()

    # ========================================================================
    # Annotation related methods
    # ========================================================================

    def _open_annotation_modal(self) -> None:
        """
        Open annotation modal for selected token or idiom.

        Delegates routing to
        :class:`~oeapp.ui.sentence_card_controller.SentenceCardController`.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.open_annotation_modal()

    def show_applied_annotation(self, annotation: Annotation) -> None:
        """
        Paint an annotation that has already been saved.

        Args:
            annotation: Annotation to show.

        Side Effects:
            Updates the token cache and token table, or re-renders the idiom.
            Emits ``annotation_applied`` and refreshes sentence highlighting.

        """
        if annotation.token_id:
            self.oe_text_edit.annotations[annotation.token_id] = annotation
            self.token_table.update_annotation(annotation)
        elif annotation.idiom_id:
            self.oe_text_edit.set_tokens()
            self.oe_text_edit.render_readonly_text()
        self.annotation_applied.emit(annotation)
        self.sentence_highlighter.highlight()

    # -------------------------------------------------------------------------
    # Note related event handlers
    # -------------------------------------------------------------------------

    def _on_add_note_clicked(self) -> None:
        """
        Handle Add Note button click - open note dialog.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        if not self.sentence.id:
            return

        try:
            selected_tokens = self.oe_text_edit.selected_tokens
        except ValueError:
            return
        if selected_tokens is None:
            return
        start_token, end_token = selected_tokens
        # Open dialog for creating new note
        dialog = NoteDialog(
            sentence=self.sentence,
            start_token_id=start_token.id,
            end_token_id=end_token.id,
            parent=self,
        )
        dialog.note_saved.connect(self.notes_panel._on_note_saved)
        dialog.note_saved.connect(self._on_note_saved)
        dialog.exec()

    def _on_note_saved(self, note_id: int) -> None:  # noqa: ARG002
        """
        Handle note saved signal - re-render OE text.

        :class:`~oeapp.ui.notes_panel.NotesPanel` will re-render the notes display.

        Args:
            note_id: ID of saved/deleted note (may be deleted note ID)

        """
        # Re-render OE text with updated note numbers in superscripts
        self.oe_text_edit.render_readonly_text()

    # ========================================================================
    # Token table related methods
    # ========================================================================

    def _toggle_token_table(self) -> None:
        """Toggle token table visibility."""
        is_visible = not self.token_table.isHidden()
        self.token_table.setVisible(not is_visible)
        self.token_table_toggle_button.setText(
            "Hide Token Table" if not is_visible else "Show Token Table"
        )
        self.actions_changed.emit()

    # -------------------------------------------------------------------------
    # Token table related event handlers
    # -------------------------------------------------------------------------

    def _on_token_table_token_selected(self, token: "Token") -> None:
        """
        Handle token selection from the token table.

        Args:
            token: Selected token

        """
        # Resolve against live token mappings in case token table row still
        # references a stale token instance from before retokenization.
        current = self.oe_text_edit.tokens_by_id.get(token.id) if token.id else None
        selected = current or token
        if selected.order_index < 0:
            return
        self.oe_text_edit.set_selected_token_index(selected.order_index, emit=False)
        self.token_selected_for_details.emit(selected, self.sentence, self)

    # ========================================================================
    # Paragraph related methods
    # ========================================================================

    def _update_paragraph_button_state(self) -> None:
        """
        Update the toggle paragraph button text and visibility based on current state.
        """
        if not self.sentence.paragraph:
            self.toggle_paragraph_button.setVisible(False)
            return

        offered = allowed_role(self.sentence)
        is_first = self.sentence.display_order == 1
        if is_first and offered is None and self.sentence.heading_role is None:
            self.toggle_paragraph_button.setVisible(False)
            return

        self.paragraph_menu.clear()
        position = self.controller.get_hierarchy_position(self.sentence)
        self.toggle_paragraph_button.setVisible(True)
        if not is_first:
            self._build_paragraph_menu(position)
        self._build_heading_actions(offered)

    def _build_paragraph_menu(self, position: HierarchyPosition) -> None:
        """
        Populate the paragraph dropdown menu for a given hierarchy position.

        Args:
            position: Hierarchy position of the current sentence.

        """
        if not position.is_paragraph_start:
            # Case A: Middle of paragraph
            action = self.paragraph_menu.addAction("Paragraph Start")
            action.triggered.connect(self._on_split_paragraph_clicked)
        elif not position.is_section_start:
            # Case B: Paragraph start, but not section start
            action_not_p = self.paragraph_menu.addAction("Not Paragraph Start")
            action_not_p.triggered.connect(self._on_merge_paragraph_clicked)
            action_section = self.paragraph_menu.addAction("Section Start")
            action_section.triggered.connect(self._on_split_section_clicked)
        elif not position.is_chapter_start:
            # Case C: Section start, but not chapter start
            action_not_p = self.paragraph_menu.addAction("Not Paragraph Start")
            action_not_p.triggered.connect(self._on_merge_paragraph_clicked)
            action_not_s = self.paragraph_menu.addAction("Not Section Start")
            action_not_s.triggered.connect(self._on_merge_section_clicked)
            action_chapter = self.paragraph_menu.addAction("Chapter Start")
            action_chapter.triggered.connect(self._on_split_chapter_clicked)
        else:
            # Case D: Chapter start
            action_not_p = self.paragraph_menu.addAction("Not Paragraph Start")
            action_not_p.triggered.connect(self._on_merge_paragraph_clicked)
            action_not_s = self.paragraph_menu.addAction("Not Section Start")
            action_not_s.triggered.connect(self._on_merge_section_clicked)
            action_not_c = self.paragraph_menu.addAction("Not Chapter Start")
            action_not_c.triggered.connect(self._on_merge_chapter_clicked)

    def _build_heading_actions(self, offered: HeadingRole | None) -> None:
        """
        Add the heading actions to the paragraph dropdown menu.

        Args:
            offered: The role this sentence's slot allows, or ``None``.

        Side Effects:
            Adds a ``<Role> heading`` action when ``offered`` is not ``None``
            and the sentence does not already hold that role, and a
            ``Not a heading`` action when the sentence has a heading role.

        """
        if offered is not None and self.sentence.heading_role != offered.value:
            label = f"{offered.value.capitalize()} heading"
            action = self.paragraph_menu.addAction(label)
            action.triggered.connect(self._on_set_heading_clicked)
        if self.sentence.heading_role is not None:
            action_clear = self.paragraph_menu.addAction("Not a heading")
            action_clear.triggered.connect(self._on_clear_heading_clicked)

    # -------------------------------------------------------------------------
    # Paragraph related event handlers
    # -------------------------------------------------------------------------

    def _on_set_heading_clicked(self) -> None:
        """Handle the ``<Role> heading`` action."""
        offered = allowed_role(self.sentence)
        if offered is None:
            return
        self._run_hierarchy_action(
            lambda: self.controller.on_set_heading_clicked(offered.value)
        )

    def _on_clear_heading_clicked(self) -> None:
        """
        Handle the ``Not a heading`` action.

        Side Effects:
            Shows an information dialog when the clear also dropped the
            section heading below a chapter heading.

        """
        self.end_typed_run()
        executed = self.controller.on_clear_heading_clicked()
        command = self.controller.last_clear_heading
        if (
            executed
            and command is not None
            and command.cleared_section_heading_id is not None
        ):
            QMessageBox.information(
                self,
                "Heading cleared",
                f'The section heading on "{command.cleared_section_text_oe}" was '
                f"also cleared. That section is now named Section "
                f"{command.cleared_section_number}.",
            )
        self._finish_hierarchy_action(executed)

    def _on_split_paragraph_clicked(self) -> None:
        """Handle Split Paragraph action."""
        self._run_hierarchy_action(self.controller.on_split_paragraph_clicked)

    def _on_merge_paragraph_clicked(self) -> None:
        """Handle Merge Paragraph action."""
        self._run_hierarchy_action(self.controller.on_merge_paragraph_clicked)

    def _on_split_section_clicked(self) -> None:
        """Handle Split Section action."""
        self._run_hierarchy_action(self.controller.on_split_section_clicked)

    def _on_merge_section_clicked(self) -> None:
        """Handle Merge Section action."""
        self._run_hierarchy_action(self.controller.on_merge_section_clicked)

    def _on_split_chapter_clicked(self) -> None:
        """Handle Split Chapter action."""
        self._run_hierarchy_action(self.controller.on_split_chapter_clicked)

    def _on_merge_chapter_clicked(self) -> None:
        """Handle Merge Chapter action."""
        self._run_hierarchy_action(self.controller.on_merge_chapter_clicked)

    def _run_hierarchy_action(self, action: Callable[[], bool]) -> None:
        """
        End the Typed Run, run a controller hierarchy action, and update the UI.

        Args:
            action: Controller method that pushes the hierarchy command and
                reports whether it succeeded.

        Side Effects:
            Ends the open Typed Run before ``action`` runs.

        """
        self.end_typed_run()
        self._finish_hierarchy_action(action())

    def _finish_hierarchy_action(self, executed: bool) -> None:
        """
        Update UI after a hierarchy command dispatched via the controller.

        Args:
            executed: Whether the controller reported successful execution.

        Side Effects:
            On success, updates the card and emits :attr:`structure_changed`.
            A failure was already reported by :meth:`push`; a refusal already
            showed the refused-move warning.

        """
        if executed:
            self._update_paragraph_button_state()
            self.sentence_number_label.setText(self._line_reference_text())
            if self.sentence.id:
                self.structure_changed.emit(self.sentence.id)
        else:
            self.controller.take_move_refusal()

    # ========================================================================
    # Event handlers
    # ========================================================================

    def _on_idiom_selection(self, *args) -> None:  # noqa: ARG002
        """
        Event handler for idiom selection.

        Args:
            args: Args.

        """
        self.add_note_button.setEnabled(False)
        self._note_range_ready = False
        self.actions_changed.emit()

    def _on_range_selection(self, start_order: int, end_order: int) -> None:  # noqa: ARG002
        """
        Event handler for range selection.

        Args:
            start_order: Start order index of the range
            end_order: End order index of the range

        """
        self.add_note_button.setEnabled(True)
        self._note_range_ready = True
        self.actions_changed.emit()

    def _on_token_selection(self, token: "Token") -> None:
        """
        Event handler for single token selection.

        Args:
            token: Token that was selected

        """
        self.token_table.select_token_by_id(token.id)
        self.add_note_button.setEnabled(False)
        self._note_range_ready = False
        self.actions_changed.emit()

    # -------------------------------------------------------------------------
    # Edit mode related event handlers
    # -------------------------------------------------------------------------

    def _on_edit_oe_clicked(self) -> None:
        """
        Handle Edit OE button click - enter edit mode.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.on_edit_oe_clicked()

    def _on_save_oe_clicked(self) -> None:
        """
        Handle Save OE button click - save changes and exit edit mode.
        """
        self.controller.on_save_oe_clicked()

    def _on_cancel_edit_clicked(self) -> None:
        """
        Handle "Cancel Edit" button click - discard changes and exit edit mode.
        """
        self.controller.on_cancel_edit_clicked()

    # -------------------------------------------------------------------------
    # Translation text edit related event handlers
    # -------------------------------------------------------------------------

    def _on_translation_changed(self) -> None:
        """
        Handle translation text change.
        """
        if self._writing_translation:
            return
        self.controller.on_translation_changed()

    # -------------------------------------------------------------------------
    # Sentence related event handlers
    # -------------------------------------------------------------------------

    def _on_merge_clicked(self) -> None:
        """
        Handle merge button click.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.on_merge_clicked()

    def _on_add_sentence_before_clicked(self) -> None:
        """
        Handle "Add Sentence: Before" button click.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.on_add_sentence_before_clicked()

    def _on_add_sentence_after_clicked(self) -> None:
        """
        Handle "Add Sentence: After" button click.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.on_add_sentence_after_clicked()

    def _on_delete_clicked(self) -> None:
        """
        Handle Delete button click.

        Side Effects:
            Ends the open Typed Run.

        """
        self.end_typed_run()
        self.controller.on_delete_clicked()
