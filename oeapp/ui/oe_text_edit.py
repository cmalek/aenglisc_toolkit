from typing import TYPE_CHECKING, ClassVar, Final, cast

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QHelpEvent,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QTextEdit, QToolTip, QWidget

from oeapp.db import get_runtime_session
from oeapp.models import Idiom
from oeapp.ui.highlight_layers import HighlightEntry, HighlightLayer, HighlightLayers
from oeapp.ui.highlighting import (
    SingleInstanceHighlighter,
    WholeSentenceHighlighter,
)
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.note_badge import NoteBadge
from oeapp.ui.theming import Palette
from oeapp.ui.token_decorations import TokenDecorations

if TYPE_CHECKING:
    from oeapp.models.note import Note
    from oeapp.models.sentence import Sentence
    from oeapp.models.token import Token
    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.sentence_card import SentenceCard


class OldEnglishTextSelector:
    """
    Selector for tokens, ranges, and idioms in the Old English text edit.

    Args:
        text_edit: Old English text edit

    """

    def __init__(self, text_edit: "OldEnglishTextEdit"):
        """
        Initialize the selector.

        Args:
            text_edit: Text edit.

        """
        assert text_edit.sentence_card is not None, "Sentence card is required"  # noqa: S101
        #: Text edit associated with the selector
        self.text_edit = text_edit
        #: Sentence card associated with the text edit
        self.sentence_card: SentenceCard = cast("SentenceCard", text_edit.sentence_card)
        #: The sentence associated with the sentence card
        self.sentence: Sentence = cast("Sentence", text_edit.sentence)
        #: Tokens associated with the text edit
        self.tokens: list[Token] = text_edit.tokens

        #: Mapping of token order_index to index in self.tokens list
        self.order_to_list_index: dict[int, int] = text_edit.order_to_list_index
        #: Mapping of token order_index to Token object
        self.tokens_by_index: dict[int, Token] = text_edit.tokens_by_index
        #: Span highlighter for the sentence card
        self.span_highlighter = cast(
            "SingleInstanceHighlighter", text_edit.span_highlighter
        )

        #: Timer to delay deselection to allow double-click to cancel it
        self._deselect_timer = QTimer(self.text_edit)
        #: Whether the selected token range is pending deselection
        self._pending_deselect_token_range: tuple[int, int] | None = None
        #: The token index that is pending deselection
        self._pending_deselect_token_index: int | None = None
        #: The deselection timer
        self._deselect_timer.setSingleShot(True)
        self._deselect_timer.timeout.connect(self.deselect)

        #: Selected token index
        self.selected_token_index: int | None = None
        #: The selected token range
        self.selected_token_range: tuple[int, int] | None = None
        #: First Shift+click of a note span still waiting for its second
        self._note_anchor: int | None = None

    def refresh_token_views(self) -> None:
        """
        Refresh token mappings from the live text edit state.
        """
        self.tokens = self.text_edit.tokens
        self.tokens_by_index = self.text_edit.tokens_by_index
        self.order_to_list_index = self.text_edit.order_to_list_index

    def stop_deselect_timer(self) -> None:
        """
        Stop the deselection timer.
        """
        if self._deselect_timer.isActive():
            self._deselect_timer.stop()
            self._pending_deselect_token_index = None

    def current_range(self) -> tuple[int, int] | None:
        """
        Get the current selected token range.

        Returns:
            The computed value.

        """
        return self.selected_token_range

    def get_selected_tokens(self) -> tuple["Token", "Token"] | None:
        """
        Return the tokens that are the start and end tokens of the current
        selected range or token.

        - If a range is selected, return the start and end tokens of the range.
        - If a token is selected, return the token and itself.
        - If nothing is selected, return None.

        Raises:
            ValueError: If the start or end token is not in this sentence
            ValueError: If the start or end token has no ID
            ValueError: If the token is not in this sentence
            ValueError: If the token has no ID

        Returns:
            Tuple of start and end tokens if a range is selected, or the token
            and itself if a token is selected, or None if nothing is selected.

        """
        if self.selected_token_range is not None:
            start_token = self.tokens_by_index.get(self.selected_token_range[0])
            end_token = self.tokens_by_index.get(self.selected_token_range[1])
            if start_token is None:
                msg = (
                    f"Start token {self.selected_token_range[0]} is not in this "
                    "sentence"
                )
                raise ValueError(msg)
            if not start_token.id:
                msg = f"Start token {self.selected_token_range[0]} has no ID"
                raise ValueError(msg)
            if end_token is None:
                msg = (
                    f"End token {self.selected_token_range[1]} is not in this sentence"
                )
                raise ValueError(msg)
            if not end_token.id:
                msg = f"End token {self.selected_token_range[1]} has no ID"
                raise ValueError(msg)
            return (start_token, end_token)
        if self.selected_token_index is not None:
            token = self.tokens_by_index.get(self.selected_token_index)
            if token is None:
                msg = f"Token {self.selected_token_index} is not in this sentence"
                raise ValueError(msg)
            if not token.id:
                msg = f"Token {self.selected_token_index} has no ID"
                raise ValueError(msg)
            return (token, token)
        return None

    def current_token_index(self) -> int | None:
        """
        Get the current selected token index.

        Returns:
            The computed value.

        """
        return self.selected_token_index

    def set_selected_token_index(self, index: int) -> None:
        """
        Set the selected token index.

        - Stop the deselection timer
        - Set the selected token index
        - Clear the selected token range

        Args:
            index: Index.

        """
        self.stop_deselect_timer()
        self.selected_token_index = index
        self.selected_token_range = None
        self._note_anchor = None

    def reset_selection(self) -> None:
        """
        Reset the selected token index and range.

        - Stop the deselection timer
        - Set the selected token index to None
        - Set the selected token range to None
        """
        self.stop_deselect_timer()
        self.selected_token_index = None
        self.selected_token_range = None
        self._note_anchor = None

    def select_tokens(self, position: QPoint, modifiers: Qt.KeyboardModifier) -> None:
        """
        Handle click on Old English text to select corresponding token.

        Args:
            position: Position of the click in the Old English text edit
            modifiers: Modifiers pressed (Ctrl, Shift, etc.)

        """
        if not self.sentence_card:
            return
        self.refresh_token_views()
        # If in edit mode, don't handle clicks for selection
        if self.text_edit.in_edit_mode:
            return

        # Get the cursor position from the click position
        cursor = self.text_edit.cursorForPosition(position)
        cursor_pos = cursor.position()

        if not self.text_edit.toPlainText() or not self.tokens:
            return

        order_index = self.text_edit.find_token_at_position(cursor_pos)
        if order_index is None:
            return

        # Cancel any pending deselection
        self.stop_deselect_timer()

        if modifiers & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
        ):
            # Cmd/Ctrl+Click for idiom selection
            self._note_anchor = None
            self.idiom_selection(order_index)
        elif modifiers & Qt.KeyboardModifier.ShiftModifier:
            # Shift+click for range selection (notes)
            self.range_selection(order_index)
        else:
            # Normal click
            self._note_anchor = None
            self.token_selection(order_index)

    def idiom_selection(self, order_index: int) -> None:
        """
        Handle Cmd/Ctrl+Click for idiom selection.  This will start a new idiom
        selection or extend the existing idiom selection.

        Args:
            order_index: Order index of the token that was clicked

        """
        if not self.sentence_card:
            return
        highlighter = cast("SingleInstanceHighlighter", self.span_highlighter)
        # Un-highlight and deselect any currently selected or highlighted tokens
        # if we are starting a new idiom selection or if it's already selected
        # Check if we are starting a new idiom selection
        if self.selected_token_range is None:
            # Start new idiom selection
            self.selected_token_index = order_index
            self.selected_token_range = (order_index, order_index)
            # Emit signal to clear other cards and update sidebar
            token = self.tokens_by_index.get(order_index)
            if token:
                self.sentence_card.token_selected_for_details.emit(
                    token, self.sentence_card.sentence, self.sentence_card
                )
        else:
            # Extend idiom selection
            start_order, end_order = self.selected_token_range
            new_start = min(start_order, order_index)
            new_end = max(end_order, order_index)
            self.selected_token_range = (new_start, new_end)
            self.selected_token_index = new_start

        highlighter.highlight(
            self.selected_token_range[0],
            self.selected_token_range[1],
            color_name="idiom",
        )
        self.text_edit.new_idiom_selection.emit(
            self.selected_token_range[0], self.selected_token_range[1]
        )

    def range_selection(self, order_index: int) -> None:
        """
        Handle Shift+Click for range selection for Note creation and management.

        A note span always starts with a Shift+click of its own: the first one
        drops whatever was selected (a token open in the details panel
        included), empties the panel and anchors the span there; the second
        ends it. Either click may land anywhere inside a token.

        Args:
            order_index: Order index of the token that was clicked

        Side Effects:
            Emits ``range_selection`` and, on a start, ``token_selected_for_details``
            so the details panel empties.

        """
        if not self.sentence_card:
            return
        anchor = self._note_anchor
        if anchor is None:
            self._start_note_span(order_index)
            return
        start_order, end_order = min(anchor, order_index), max(anchor, order_index)
        self._note_anchor = None
        self.selected_token_range = (start_order, end_order)
        self.selected_token_index = None
        self.span_highlighter.highlight(start_order, end_order)
        self.text_edit.range_selection.emit(start_order, end_order)

    def _start_note_span(self, order_index: int) -> None:
        """
        Begin a note span at a token, dropping any earlier selection.

        Args:
            order_index: Order index of the token the span starts on.

        Side Effects:
            Clears the highlight and selection, empties the details panel and
            highlights the anchor token.

        """
        shown = self.tokens_by_index.get(self.selected_token_index or order_index)
        self.text_edit.reset_selection()
        if shown is not None:
            # Nothing is selected now, so the workspace empties the panel.
            self.sentence_card.token_selected_for_details.emit(
                shown, self.sentence, self.sentence_card
            )
        self._note_anchor = order_index
        self.selected_token_index = order_index
        self.span_highlighter.highlight(order_index, color_name="note")
        self.text_edit.range_selection.emit(order_index, order_index)

    def token_selection(self, order_index: int) -> None:
        """
        Handle normal click for single token selection.  This will select a
        single token.

        Processing order:

        1. If click is within existing range selection, don't clear it yet.
           This allows double-click to work on the selection. Emit the range
           selection signal.
        2. Check if clicking a SAVED idiom token.  If so, select the whole idiom
           and emit the idiom selection signal. Emit the token selected signal.
        3. Standard single token selection

           a. If the clicked token is already selected, start deselection timer
              so double-click can cancel it.
           b. If the clicked token is not selected, select it and highlight it
              in the text.
           c. Emit the token selected signal.
           d. Enable the add note button.

        Args:
            order_index: Order index of the token that was clicked

        """
        if not self.sentence_card:
            return
        self.refresh_token_views()
        # 1. If click is within existing range selection, don't clear it yet.
        # This allows double-click to work on the selection.
        if self.selected_token_range:
            start, end = self.selected_token_range
            if start <= order_index <= end:
                # Clicked inside active range.
                # Start deselection timer so double-click can cancel it.
                self._pending_deselect_token_index = order_index
                self._deselect_timer.start(100)
                self.text_edit.range_selection.emit(start, end)
                return
            # Clicked outside range, clear it
            self.selected_token_range = None

        # 2. Check if clicking a SAVED idiom token
        idiom = self.text_edit.find_idiom(order_index)
        if idiom:
            self.text_edit.reset_selection()
            # Select the whole idiom
            self.selected_token_range = (
                idiom.start_token.order_index,
                idiom.end_token.order_index,
            )
            self.span_highlighter.highlight(
                self.selected_token_range[0],
                self.selected_token_range[1],
                color_name="idiom",
            )
            self.text_edit.idiom_selection.emit(idiom)
            return

        # 3. Standard single token selection
        if self.selected_token_index == order_index:
            # click on the token again to deselect it
            self._pending_deselect_token_index = order_index
            self._deselect_timer.start(100)
        else:
            self.selected_token_index = order_index
            token = self.tokens_by_index.get(order_index)
            if token:
                self.span_highlighter.highlight(order_index)
                self.sentence_card.token_selected_for_details.emit(
                    token, self.sentence, self.sentence_card
                )
                list_index = self.order_to_list_index.get(order_index)
                if list_index is not None:
                    self.sentence_card.token_table.select_token(list_index)
                self.text_edit.token_selected.emit(token)

    def deselect(self) -> None:
        """
        Perform deselection if still pending. Called by timer after delay.

        This means:

        - Deselect the token if the selected token index still matches
        - Clear the selected token range if it exists and the click was inside it
        - Clear the highlight
        - Disable the add note button
        - Emit signal to clear sidebar (main window will handle it)
        """
        if not self.sentence_card:
            return
        self.refresh_token_views()
        if self._pending_deselect_token_index is not None:
            order_index = self._pending_deselect_token_index
            # Only deselect if the token index still matches or click was in range
            # Case 1: Single token selection matches
            if self.selected_token_index == order_index:
                self.text_edit.reset_selection()
                # Emit signal to clear sidebar
                token = self.tokens_by_index.get(order_index)
                if token:
                    self.sentence_card.token_selected_for_details.emit(
                        token, self.sentence_card.sentence, self.sentence_card
                    )

            # Case 2: Range selection exists and click was inside it
            elif self.selected_token_range:
                start, end = self.selected_token_range
                if start <= order_index <= end:
                    self.text_edit.reset_selection()
                    # Emit signal to clear sidebar
                    token = self.tokens_by_index.get(order_index)
                    if token:
                        self.sentence_card.token_selected_for_details.emit(
                            token, self.sentence_card.sentence, self.sentence_card
                        )

            self._pending_deselect_token_index = None


class OldEnglishTextEdit(ThemedWidgetMixin, QTextEdit):
    """
    QTextEdit that is tailored editing, navigation, and annotating
    Old English text.

    This currently handles:

    - Mouse clicks
    - Double mouse clicks
    - Key presses for annotation copy/paste
    - Navigation by tokens


    Args:
        parent: Parent.

    """

    #: Whether this editor composes its highlights through
    #: :class:`~oeapp.ui.highlight_layers.HighlightLayers`. Subclasses that keep
    #: their own ExtraSelection writers set this to ``False``.
    uses_highlight_layers: ClassVar[bool] = True

    # =======================
    # Signals
    # =======================

    #: Signal emitted when a token is clicked
    clicked = Signal(QPoint, object)  # position, modifiers
    #: Signal emitted when a token is double-clicked
    double_clicked = Signal(QPoint)
    #: Signal emitted when a token is selected
    token_selected = Signal(object)
    #: Range selection signal
    range_selection = Signal(int, int)
    #: Idiom selection signal
    idiom_selection = Signal(Idiom)
    #: New Idiom selection signal
    new_idiom_selection = Signal(int, int)
    #: Signal emitted when a token is deselected
    token_deselected = Signal()
    #: Emitted with the new value when edit mode is entered or left.
    edit_mode_changed = Signal(bool)

    # =======================
    # Constants
    # =======================

    #: Property ID for token index in QTextCharFormat
    TOKEN_INDEX_PROPERTY: Final[int] = 1000

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        # Start read-only by default
        self.setReadOnly(True)
        #: Whether the text edit is in edit mode
        self._edit_mode: bool = False
        #: Sentence Card associated with this text edit
        self._sentence_card: SentenceCard | None = None
        #: Main Window associated with this text edit
        self._main_window: MainWindow | None = None

        #: The sentence associated with this text edit
        self.sentence: Sentence | None = None
        #: Tokens associated with this text edit
        self.tokens: list[Token] = []
        #: Idioms associated with this text edit
        self.idioms: list[Idiom] = []

        #: Mapping of token order_index to Token object
        self.tokens_by_index: dict[int, Token] = {}
        #: Mapping of token ID to Token object
        self.tokens_by_id: dict[int, Token] = {}
        #: Mapping of token order_index to index in self.tokens list
        self.order_to_list_index: dict[int, int] = {}
        #: Token to position in the text editor
        self.token_to_position: dict[int, tuple[int, int]] = {}
        #: Note badges drawn over their reserved gaps: (start, end, label)
        self.note_badges: list[tuple[int, int, str]] = []
        #: Layered highlight state; composed into this editor's ExtraSelections
        self.highlight_layers = HighlightLayers(self)
        #: Painted decoration layer
        self.decorations = TokenDecorations(self)
        self.document().documentLayout().documentSizeChanged.connect(
            lambda _size: self.decorations.invalidate()
        )

        #: Original Old English text
        self._original_oe_text: str | None = None
        #: Fixed line height in px for every block, or None for natural height
        self._line_height_px: int | None = None

        #: The span highlighter for the QTextEdit
        self.span_highlighter: SingleInstanceHighlighter | None = None
        #: The sentence highlighter for the QTextEdit
        self.sentence_highlighter: WholeSentenceHighlighter | None = None
        #: Token selector associated with this text edit
        self.selector: OldEnglishTextSelector | None = None

    @property
    def sentence_card(self) -> "SentenceCard | None":
        """
        Sentence Card associated with this text edit.

        Returns:
            The computed value.

        """
        return self._sentence_card

    @sentence_card.setter
    def sentence_card(self, value: "SentenceCard") -> None:
        """
        Set the sentence card associated with this text edit.

        Args:
            value: Sentence card

        """
        if value is self._sentence_card:
            return
        if self._sentence_card is not None:
            self.disconnect_signals()
        self._sentence_card = value
        self._main_window = value.main_window
        assert self._main_window is not None, "Main window is required"  # noqa: S101
        self.sentence_highlighter = value.sentence_highlighter
        self.sentence = value.sentence
        self.set_tokens()
        self.span_highlighter = SingleInstanceHighlighter(value)
        self.selector = OldEnglishTextSelector(self)
        self.clicked.connect(self.selector.select_tokens)
        QTimer.singleShot(0, self.initial_render)
        self.connect_signals()

    def disconnect_signals(self) -> None:
        """
        Disconnect signals from sentence card, token table, and token details
        sidebar.
        """
        if not self._sentence_card:
            return

        # Sentence card
        self.token_deselected.disconnect(self._sentence_card.reset_selected_token)
        self.new_idiom_selection.disconnect(self._sentence_card._on_idiom_selection)
        self.token_selected.disconnect(self._sentence_card._on_token_selection)
        self.range_selection.disconnect(self._sentence_card._on_range_selection)

        # Token table
        self.token_selected.disconnect(
            self._sentence_card.token_table._on_token_selected
        )
        self.token_deselected.disconnect(
            self._sentence_card.token_table._on_token_deselected
        )

        # Token details sidebar
        self.token_selected.disconnect(
            cast(
                "MainWindow", self._main_window
            ).token_details_sidebar._on_token_selected
        )
        self.token_deselected.disconnect(
            cast(
                "MainWindow", self._main_window
            ).token_details_sidebar._on_token_deselected
        )

    def connect_signals(self) -> None:
        """
        Connect signals to sentence card, token table, and token details
        sidebar.
        """
        if not self._sentence_card:
            return

        token_details_sidebar = cast(
            "MainWindow", self._main_window
        ).token_details_sidebar
        token_table = self._sentence_card.token_table

        # Sentence card
        self.token_selected.connect(self._sentence_card._on_token_selection)
        self.token_deselected.connect(self._sentence_card.reset_selected_token)
        self.idiom_selection.connect(self._sentence_card._on_idiom_selection)
        self.new_idiom_selection.connect(self._sentence_card._on_idiom_selection)
        self.range_selection.connect(self._sentence_card._on_range_selection)

        # Token table
        self.token_selected.connect(token_table._on_token_selected)
        self.token_deselected.connect(token_table._on_token_deselected)

        # Token details sidebar
        self.token_selected.connect(token_details_sidebar._on_token_selected)
        self.idiom_selection.connect(token_details_sidebar._on_idiom_selected)
        self.token_deselected.connect(token_details_sidebar._on_token_deselected)

    @property
    def in_edit_mode(self) -> bool:
        """
        Whether the text edit is in edit mode (read-only or editable).

        Returns:
            The computed value.

        """
        return self._edit_mode

    @in_edit_mode.setter
    def in_edit_mode(self, value: bool) -> None:
        """
        In edit mode.

        Args:
            value: Value.

        """
        assert self.sentence is not None, "Sentence is required"  # noqa: S101
        self._edit_mode = value
        self.edit_mode_changed.emit(value)
        self.decorations.invalidate()
        self.viewport().update()
        if value:
            self.setReadOnly(False)
            self.reset_selection()
            self._original_oe_text = self.sentence_text
            cast("SingleInstanceHighlighter", self.span_highlighter).unhighlight()
            cast("WholeSentenceHighlighter", self.sentence_highlighter).reset()
            self.clear_layer(HighlightLayer.SEARCH)
            self.render_editable_text(self._original_oe_text)
        else:
            self.setReadOnly(True)
            self._original_oe_text = None
            self.render_readonly_text()
            cast("WholeSentenceHighlighter", self.sentence_highlighter).highlight()

    @property
    def sentence_text(self) -> str:
        """
        The OE text of the sentence associated with this text edit.

        Returns:
            The computed value.

        """
        if self.sentence:
            return cast("Sentence", self.sentence).text_oe
        return ""

    @property
    def live_text(self) -> str:
        """
        The actual text in the text edit.

        Returns:
            The computed value.

        """
        return self.toPlainText()

    @property
    def selected_tokens(self) -> tuple["Token", "Token"] | None:
        """
        Get the selected tokens.

        Raises:
            ValueError: If the start or end token is not in this sentence
            ValueError: If the start or end token has no ID
            ValueError: If the token is not in this sentence
            ValueError: If the token has no ID

        Returns:
            Tuple of start and end tokens if a range is selected, or the token
            and itself if a token is selected, or None if nothing is selected.

        """
        if self.selector:
            return self.selector.get_selected_tokens()
        return None

    def highlight_span_by_token_ids(
        self, start_token_id: int, end_token_id: int
    ) -> None:
        """
        Highlight a span of tokens by their IDs.

        Raises:
            ValueError: If the start or end token is not in this sentence
            ValueError: If the start or end token has no ID

        Args:
            start_token_id: Start token ID
            end_token_id: End token ID

        """
        start_token = self.tokens_by_id.get(start_token_id)
        end_token = self.tokens_by_id.get(end_token_id)
        if start_token is None:
            msg = f"Start token {start_token_id} is not in this sentence"
            raise ValueError(msg)
        if end_token is None:
            msg = f"End token {end_token_id} is not in this sentence"
            raise ValueError(msg)
        if self.span_highlighter:
            # "note", not "default": a one-token note must show the span tint,
            # not the outline ring that marks the token open in the details panel.
            self.span_highlighter.highlight(
                start_token.order_index, end_token.order_index, color_name="note"
            )

    def highlight_note(self, note: "Note") -> None:
        """
        Highlight a note by its ID.

        If the note has no start or end token, do nothing.

        Raises:
            ValueError: If the start or end token is not in this sentence
            ValueError: If the start or end token has no ID

        Args:
            note: Note to highlight

        """
        if note.start_token and note.end_token:
            self.highlight_span_by_token_ids(note.start_token, note.end_token)

    def stop_deselect_timer(self) -> None:
        """
        Stop the deselection timer.
        """
        if self.selector:
            self.selector.stop_deselect_timer()

    def current_range(self) -> tuple[int, int] | None:
        """
        Get the current selected token range.

        Returns:
            The computed value.

        """
        if self.selector:
            return self.selector.current_range()
        return None

    def current_token_index(self) -> int | None:
        """
        Get the current selected token index.

        Returns:
            The computed value.

        """
        if self.selector:
            return self.selector.selected_token_index
        return None

    def set_selected_token_index(self, index: int, emit: bool = True) -> None:
        """
        Set the selected token index and highlight the token.

        If ``emit`` is ``True``, also emit the :attr:`token_selected` signal.
        Otherwise, only highlight the token.

        Args:
            index: Token index to set
            emit: Whether to emit the :attr:`token_selected` signal

        """
        if self.selector:
            self.selector.set_selected_token_index(index)
            cast("SingleInstanceHighlighter", self.span_highlighter).highlight(index)
            if emit:
                token = self.tokens_by_index.get(index)
                self.token_selected.emit(token)

    def has_selection(self) -> bool:
        """
        Report whether a token, a token range or an idiom is selected.

        Returns:
            True while the selector holds a selection (the span highlight).

        """
        selector = self.selector
        return selector is not None and (
            selector.selected_token_index is not None
            or selector.selected_token_range is not None
        )

    def reset_selection(self) -> None:
        """
        Reset the selected token.

        - Reset the selected token index and range
        - Clear the highlight
        - Collapse the word the mouse selected (a double-click leaves it
          painted in the selection color, like a stuck token highlight)
        """
        if self.span_highlighter:
            self.stop_deselect_timer()
            self.span_highlighter.unhighlight()
            if self.selector:
                self.selector.reset_selection()
        cursor = self.textCursor()
        if cursor.hasSelection() and not self.in_edit_mode:
            cursor.clearSelection()
            self.setTextCursor(cursor)

    def initial_render(self) -> None:
        """
        Render the read-only text for the first time.

        A card built while a search is active (navigation, section change) has
        no search layer yet, so the active search is re-applied afterwards.
        """
        self.render_readonly_text()
        if self.uses_highlight_layers and self.sentence_card:
            self.sentence_card.reapply_search()

    def set_layer(self, layer: HighlightLayer, entries: list[HighlightEntry]) -> None:
        """
        Replace a highlight layer and recompose.

        Args:
            layer: Layer to replace.
            entries: New entries for the layer.

        """
        self.highlight_layers.set_layer(layer, entries)
        self.recompose_highlights()

    def clear_layer(self, layer: HighlightLayer) -> None:
        """
        Clear a highlight layer and recompose.

        Args:
            layer: Layer to clear.

        """
        self.highlight_layers.clear_layer(layer)
        self.recompose_highlights()

    def set_search_pattern(self, pattern: str | None) -> None:
        """
        Make the search layer a text search and recompose.

        Args:
            pattern: Text to match, or ``None`` to clear the search layer.

        """
        self.highlight_layers.set_search_pattern(pattern)
        self.recompose_highlights()

    def find_pattern_ranges(self, pattern: str) -> "list[tuple[int, int]]":
        """
        Find a text pattern in the rendered document.

        Args:
            pattern: Text to match case-insensitively.

        Returns:
            ``(start, end)`` offsets of each match, in document order.

        """
        document = self.document()
        cursor = QTextCursor(document)
        ranges: list[tuple[int, int]] = []
        while True:
            cursor = document.find(pattern, cursor)
            if cursor.isNull():
                break
            ranges.append((cursor.selectionStart(), cursor.selectionEnd()))
        return ranges

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        """
        Paint the native text, then the editor-drawn decorations over it.

        Args:
            event: The paint event.

        """
        super().paintEvent(event)
        if self.uses_highlight_layers and not self.in_edit_mode:
            painter = QPainter(self.viewport())
            painter.setClipRegion(event.region())
            self.decorations.paint(painter)
            painter.end()
        if self.note_badges and not self.in_edit_mode:
            painter = QPainter(self.viewport())
            painter.setClipRegion(event.region())
            NoteBadge.paint_in_text(self, painter, self.note_badges)
            painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """
        Invalidate the decoration cache, since wrapping may change.

        Args:
            event: The resize event.

        """
        self.decorations.invalidate()
        super().resizeEvent(event)

    def viewportEvent(self, event: QEvent) -> bool:  # noqa: N802
        """
        Show the category label as a tooltip over a decorated token.

        Args:
            event: The viewport event.

        Returns:
            Whether the event was handled.

        """
        if event.type() == QEvent.Type.ToolTip:
            help_event = cast("QHelpEvent", event)
            label = self.decorations.label_at(help_event.pos())
            if label:
                QToolTip.showText(help_event.globalPos(), label, self.viewport())
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().viewportEvent(event)

    def on_theme_changed(self, palette: Palette) -> None:  # noqa: ARG002
        """
        Recompose highlights and repaint for the new palette.

        Subclasses that manage their own ExtraSelections
        (``uses_highlight_layers`` false) are left untouched.

        Args:
            palette: The newly active palette.

        """
        if not self.in_edit_mode and self.sentence_card and self.tokens:
            # Note badges are baked into the text in the palette's colors.
            self.render_readonly_text()
        if self.uses_highlight_layers:
            self.recompose_highlights()
        self.viewport().update()

    def recompose_highlights(self) -> None:
        """
        Write the composed layers as this editor's ExtraSelections.

        Side Effects:
            Repaints the viewport, since ring and low-confidence decorations
            are painted outside the ExtraSelections.
        """
        self.decorations.invalidate()
        self.setExtraSelections(self.highlight_layers.compose())
        self.viewport().update()

    def highlight_sentence(self) -> None:
        """
        Redraw the sentence's highlight mode.
        """
        if self.sentence_highlighter:
            self.sentence_highlighter.highlight()

    def unhighlight(self) -> None:
        """
        Drop the token and span selection (Esc).

        The highlight mode layer stays: only Clear highlighting or Edit OE
        resets a mode (ADR 0028 D3).
        """
        self.reset_selection()

    # -------------------------------------------------------------------------
    # Text rendering methods
    # -------------------------------------------------------------------------

    def restore_original_text(self) -> None:
        """
        Restore the original text.

        - Restore the original text to the sentence
        - Render the read-only text
        - Clear the saved original text
        - Emit the text changed signal
        """
        if self._original_oe_text is not None:
            cast("Sentence", self.sentence).text_oe = self._original_oe_text
            self.render_readonly_text()
            self._original_oe_text = None

    def set_typography(self, px: int, *, line_height_px: int | None) -> None:
        """
        Set the Old English font pixel size and line height.

        Args:
            px: Font pixel size.

        Keyword Args:
            line_height_px: Fixed line height in px, or None for natural height.

        Side Effects:
            Changes the font, stores the line height and re-applies it.

        """
        font = self.font()
        font.setPixelSize(px)
        self.setFont(font)
        self._line_height_px = line_height_px
        self._apply_line_height()

    def _apply_line_height(self) -> None:
        """
        Merge the fixed line height into every block of the document.

        ``clear()`` and ``setPlainText`` reset block formats, so this runs
        after every render, when undo history is empty anyway.  The default
        4 px document margin is kept so top diacritics are not clipped.

        Side Effects:
            Edits block formats silently: no undo step, change signals or
            modified flag, and the undo history is cleared.
        """
        if self._line_height_px is None:
            return
        fmt = QTextBlockFormat()
        fmt.setLineHeight(
            self._line_height_px,
            QTextBlockFormat.LineHeightTypes.FixedHeight.value,
        )
        doc = self.document()
        was_modified = doc.isModified()
        was_blocked = doc.blockSignals(True)  # noqa: FBT003
        doc.setUndoRedoEnabled(False)
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(fmt)
        doc.setUndoRedoEnabled(True)
        doc.setModified(was_modified)
        doc.blockSignals(was_blocked)

    def resize_to_fit_text(self) -> None:
        """
        Resize the text edit to fit the wrapped text and its superscripts.

        The height is the laid-out document height (which already includes the
        document margin and the fixed line pitch) plus the widget's top and
        bottom contents margins; no extra percentage is added.
        """
        # set the maximum height of the oe_text_edit to just fit the text
        # and its superscripts
        self.document().setTextWidth(self.viewport().width())
        margins = self.contentsMargins()
        height = int(self.document().size().height() + margins.top() + margins.bottom())
        self.setFixedHeight(int(height))

    def render_editable_text(self, text: str) -> None:
        """
        Render editable OE text.

        Args:
            text: Text to render

        """
        self.setPlainText(text)
        self._apply_line_height()

    def render_readonly_text(self) -> None:
        """
        Render OE text with note superscripts and idiom italics.

        This is the method we use to render the OE text with note superscripts
        and idiom italics, for reading.  We use a different method to render it
        for editing.

        Only renders superscripts when NOT in edit mode.
        """
        if self.in_edit_mode or not self.sentence_card:
            return

        sentence = cast("Sentence", self.sentence_card.sentence)

        # Ensure relationships are loaded
        try:
            if sentence.id:
                get_runtime_session().refresh(
                    self.sentence, ["notes", "idioms", "tokens"]
                )
        except Exception:  # noqa: BLE001
            return

        self.token_to_position.clear()
        self.note_badges.clear()
        self.clear()
        cursor = QTextCursor(self.document())

        tokens, token_id_to_start = sentence.sorted_tokens
        token_to_notes = sentence.token_to_note_map
        idiom_token_ids = self.get_all_idiom_token_ids()

        last_pos = 0
        text = self.sentence_text
        for token in tokens:
            token_id = cast("int", token.id)
            token_start = token_id_to_start[token_id]
            token_end = token_start + len(token.surface)

            if token_start < last_pos:
                continue

            # Insert text before token
            if token_start > last_pos:
                cursor.insertText(text[last_pos:token_start], QTextCharFormat())

            # Render token
            self.render_token(
                cursor, token, token_start, token_end, idiom_token_ids, token_to_notes
            )
            last_pos = token_end

        # Insert remaining text
        if last_pos < len(text):
            cursor.insertText(text[last_pos:], QTextCharFormat())

        # The document was rebuilt: layer entries are token-anchored, so drop
        # cached offsets and recompose against the fresh token_to_position map.
        self.highlight_layers.invalidate_search_cache()
        self.recompose_highlights()

        self._apply_line_height()
        self.resize_to_fit_text()

    def render_token(  # noqa: PLR0913, PLR0917
        self,
        cursor: QTextCursor,
        token: "Token",
        token_start: int,
        token_end: int,
        idiom_token_ids: set[int],
        token_to_notes: dict[int, list[int]],
    ) -> None:
        """
        Render a single token with its formatting and superscripts.

        Args:
            cursor: QTextCursor to render the token in
            token: Token to render
            token_start: Start position of the token in the text
            token_end: End position of the token in the text
            idiom_token_ids: Set of token IDs that are part of an idiom
            token_to_notes: Dictionary of token IDs to list of note IDs

        """
        if not self.sentence_card:
            return
        token_id = cast("int", token.id)
        text = self.sentence_text

        # Token format (italics if in idiom)
        token_format = QTextCharFormat()
        token_format.setProperty(self.TOKEN_INDEX_PROPERTY, token.order_index)
        if token_id in idiom_token_ids:
            token_format.setFontItalic(True)

        # Insert token text
        editor_token_start = cursor.position()
        cursor.insertText(text[token_start:token_end], token_format)
        self.token_to_position[token_id] = (
            editor_token_start,
            cursor.position(),
        )

        # Insert superscripts
        if token_id in token_to_notes:
            self.render_superscripts(cursor, token_to_notes[token_id])

    def render_superscripts(self, cursor: QTextCursor, note_numbers: list[int]) -> None:
        """
        Render note superscripts.

        Args:
            cursor: QTextCursor to render the superscripts in
            note_numbers: List of note numbers to render

        """
        self.insert_note_gap(cursor, ",".join(map(str, note_numbers)))

    def insert_note_gap(
        self,
        cursor: QTextCursor,
        label: str,
        properties: dict[int, object] | None = None,
    ) -> None:
        """
        Insert the room for a note pill, which is painted over it.

        The gap is transparent text in the pill's own font (a text background
        would fill the whole line, and a superscript is too small to read).

        Args:
            cursor: Cursor to insert at; left after the gap.
            label: The note number(s) the pill shows.
            properties: Extra character-format properties for the gap.

        Side Effects:
            Records the gap in :attr:`note_badges`.

        """
        start = cursor.position()
        cursor.insertText(NoteBadge.gap_text(label), NoteBadge.gap_format(properties))
        self.note_badges.append((start, cursor.position(), label))

    # -------------------------------------------------------------------------
    # Token related methods
    # -------------------------------------------------------------------------

    def set_tokens(self) -> None:
        """
        Set the tokens for the text edit, and highlight the sentence
        with the sentence highlighter.

        This populates the following attributes:

        - :attr:`tokens`
        - :attr:`idioms`
        - :attr:`tokens_by_index`
        - :attr:`order_to_list_index`
        - :attr:`annotations`

        """
        # Ensure tokens are sorted by their position in the text
        # We always use the sentence's sorted_tokens as the source of truth for order
        # as requested in the plan.
        sentence = cast("Sentence", self.sentence)
        sorted_tokens, _ = sentence.sorted_tokens
        self.tokens = sorted_tokens
        self.idioms = sentence.idioms

        self.tokens_by_index = {t.order_index: t for t in self.tokens}
        self.tokens_by_id = {t.id: t for t in self.tokens}
        self.order_to_list_index = {t.order_index: i for i, t in enumerate(self.tokens)}
        self.annotations = {
            cast("int", token.id): token.annotation for token in self.tokens if token.id
        }
        if self.selector:
            self.selector.refresh_token_views()
        if self.span_highlighter:
            self.span_highlighter.refresh_token_views()
        if self.sentence_highlighter:
            sentence_highlighter = cast(
                "WholeSentenceHighlighter", self.sentence_highlighter
            )
            sentence_highlighter.refresh_token_views()
            sentence_highlighter.highlight()

    def get_token(self, order_index: int) -> "Token | None":
        """
        Get a token by its order index.

        Args:
            order_index: Order index.

        Returns:
            The computed value.

        """
        assert self.tokens_by_index is not None, "Tokens by index is required"  # noqa: S101
        return self.tokens_by_index.get(order_index)

    def get_selected_token(self) -> "Token | None":
        """
        Get the selected token.

        Returns:
            The computed value.

        """
        if not self.sentence_card:
            return None
        current_token_index = self.current_token_index()
        if current_token_index is None:
            return None
        return self.tokens_by_index.get(current_token_index)

    def find_token_at_position(self, position: int) -> int | None:
        """
        Find the token index that contains the given character position.

        Uses the rendered token spans. A position one character before a token
        also matches, so the first word on a line is found when the hit lands
        on the preceding line break.

        Args:
            position: Character position in the document

        Returns:
            Token index if found, None otherwise

        """
        if not self.tokens:
            return None
        if not self._position_is_line_break(position):
            found = self._order_index_at_document_position(position)
            if found is not None:
                return found
        return self._order_index_at_document_position(position + 1)

    def _position_is_line_break(self, position: int) -> bool:
        """
        Return whether a document position is a line break.

        Args:
            position: Character position in the document.

        Returns:
            True when that character is a newline.

        """
        text = self.toPlainText()
        return 0 <= position < len(text) and text[position] == "\n"

    def _order_index_at_document_position(self, position: int) -> int | None:
        """
        Return the token whose rendered span covers a document position.

        A position just after the token still counts, so a click on the right
        edge of a word selects it. The following token starts later.

        Args:
            position: Character position in the document.

        Returns:
            Token order index, or ``None`` when the position is not in a token.

        """
        edge_match: int | None = None
        for token_id, (start, end) in self.token_to_position.items():
            if start <= position < end:
                token = self.tokens_by_id.get(token_id)
                if token is not None:
                    return token.order_index
            elif position == end:
                token = self.tokens_by_id.get(token_id)
                if token is not None:
                    edge_match = token.order_index
        return edge_match

    def find_idiom(
        self, start_index: int, end_index: int | None = None
    ) -> Idiom | None:
        """
        If ``end_index`` is ``None``, find an idiom that covers the given
        ``start_index``.  Otherwise, find an idiom that exactly matches the
        given range of tokens ``[start_index, end_index]``, inclusive.

        Args:
            start_index: Start order index of the token to check
            end_index: End order index of the token to check

        Returns:
            Idiom that covers the given token order index

        """
        if not self.idioms:
            return None
        if end_index is None:
            for idiom in self.idioms:
                if (
                    idiom.start_token.order_index
                    <= start_index
                    <= idiom.end_token.order_index
                ):
                    return idiom
            return None
        for idiom in self.idioms:
            if (
                idiom.start_token.order_index == start_index
                and idiom.end_token.order_index == end_index
            ):
                return idiom
        return None

    def get_all_idiom_token_ids(self) -> set[int]:
        """
        Get set of all token IDs that are part of an idiom.

        Returns:
            Set of all token IDs that are part of an idiom

        """
        idiom_token_ids = set()
        for idiom in self.idioms:
            # We need to find all tokens between start and end
            start_token = idiom.start_token
            end_token = idiom.end_token
            if not start_token or not end_token:
                continue

            # Find tokens in this range by order_index
            start_order = start_token.order_index
            end_order = end_token.order_index
            for token in self.tokens:
                if start_order <= token.order_index <= end_order:
                    idiom_token_ids.add(cast("int", token.id))
        return idiom_token_ids

    def next_token(self) -> None:
        """
        Navigate to next token in the sentence and in the token table.

        - If no token is selected, do nothing.
        - If the last token is selected, do nothing.
        """
        if not self.sentence_card:
            return
        selector = cast("OldEnglishTextSelector", self.selector)
        selected_token_index = selector.current_token_index()
        if not self.tokens or selected_token_index is None:
            return

        current_list_index = self.order_to_list_index.get(selected_token_index)
        if current_list_index is not None and current_list_index < len(self.tokens) - 1:
            next_list_index = current_list_index + 1
        else:
            # Already at last token or invalid index
            return

        token = self.tokens[next_list_index]
        self.set_selected_token_index(token.order_index)
        self.sentence_card.token_selected_for_details.emit(
            token, self.sentence_card.sentence, self.sentence_card
        )

    def prev_token(self) -> None:
        """
        Navigate to previous token in the sentence and in the token table.

        - If no token is selected, do nothing.
        - If the first token is selected, do nothing.
        """
        if not self.sentence_card:
            return
        selector = cast("OldEnglishTextSelector", self.selector)
        selected_token_index = selector.current_token_index()
        if not self.tokens or selected_token_index is None:
            return

        current_list_index = self.order_to_list_index.get(selected_token_index)
        if current_list_index is not None and current_list_index > 0:
            prev_list_index = current_list_index - 1
        else:
            # Already at first token or invalid index
            return

        token = self.tokens[prev_list_index]
        self.set_selected_token_index(token.order_index)
        self.sentence_card.token_selected_for_details.emit(
            token, self.sentence_card.sentence, self.sentence_card
        )

    # -------------------------------------------------------------------------
    # Annotation related methods
    # -------------------------------------------------------------------------

    def copy_annotation(self) -> None:
        """Handle copy annotation request from OE text edit."""
        selector = cast("OldEnglishTextSelector", self.selector)
        if (
            self.sentence_card
            and selector.current_token_index() is not None
            and self._main_window
        ):
            self._main_window.action_service.copy_annotation()

    def paste_annotation(self) -> None:
        """Handle paste annotation request from OE text edit."""
        selector = cast("OldEnglishTextSelector", self.selector)
        if (
            self.sentence_card
            and selector.current_token_index() is not None
            and self._main_window
        ):
            self._main_window.action_service.paste_annotation()

    def annotate_token(self, position: QPoint) -> None:
        """
        Annotate the token at the given position.

        Args:
            position: Mouse double-click position in the Old English text edit
                widget coordinates

        """
        if not self.sentence_card:
            return
        # If in edit mode, don't handle double-clicks for annotation
        if self.in_edit_mode:
            return
        token_selector = cast("OldEnglishTextSelector", self.selector)

        # Get cursor at click position
        cursor = self.cursorForPosition(position)
        cursor_pos = cursor.position()

        # Find which token contains this cursor position
        order_index = self.find_token_at_position(cursor_pos)
        if order_index is None:
            return

        # Cancel any pending deselection timer from the first click
        token_selector.stop_deselect_timer()

        # Check if click is already inside current selection
        current_range = token_selector.current_range()
        in_range = current_range and current_range[0] <= order_index <= current_range[1]
        current_token_index = token_selector.current_token_index()
        is_selected = current_token_index == order_index

        if not (in_range or is_selected):
            # Select the token/idiom first (e.g. if double-clicking an unselected token)
            cast("OldEnglishTextSelector", self.selector).token_selection(order_index)
            # Cancel the timer started by token selection
            token_selector.stop_deselect_timer()

        # Then open the annotation modal (handles both tokens and idioms correctly)
        self.sentence_card._open_annotation_modal()

    # -------------------------------------------------------------------------
    # Event handlers
    # -------------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Handle mouse press event and emit clicked signal.

        Args:
            event: Mouse press event

        """
        super().mousePressEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.clicked.emit(event.position().toPoint(), event.modifiers())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """
        Handle mouse double-click event and open the annotation modal.

        Args:
            event: Mouse double-click event

        """
        super().mouseDoubleClickEvent(event)
        self.annotate_token(event.position().toPoint())

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        """
        Show a token-aware context menu for remembered annotation actions.

        Args:
            event: Context menu event.

        """
        menu = self.createStandardContextMenu()
        if self.in_edit_mode or not self._main_window:
            menu.exec(event.globalPos())
            return

        self.stop_deselect_timer()
        order_index = self.find_token_at_position(
            self.cursorForPosition(event.pos()).position()
        )
        token = self.get_token(order_index) if order_index is not None else None
        current_range = self.current_range()
        single_range = (
            current_range is not None and current_range[0] == current_range[1]
        )
        range_blocks_remember = current_range is not None and not single_range

        if token is not None:
            self.set_selected_token_index(token.order_index, emit=False)

        menu.addSeparator()
        self._main_window.token_actions.populate(
            menu, token, range_blocks=range_blocks_remember
        )

        menu.exec(event.globalPos())

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802, PLR0911, PLR0912
        """
        Handle key press events.

        If we are in read-only mode, handle arrow keys and copy/paste shortcuts
        here so the user can navigate by tokens instead of by characters, and
        so the copy and paste shortcuts work.(Cmd/Ctrl+C and Cmd/Ctrl+V) copy/past
        annotations when a token is selected.

        If we are in edit mode, handle the keys normally.

        Args:
            event: Key event

        """
        # Shortcut handling (Copy/Paste)
        if self.isReadOnly():
            if event.matches(QKeySequence.StandardKey.Copy):
                self.copy_annotation()
                event.accept()
                return
            if event.matches(QKeySequence.StandardKey.Paste):
                self.paste_annotation()
                event.accept()
                return

        # Navigation and Annotation handling
        if self.isReadOnly():
            # Navigation and Annotation handling
            if event.key() in (
                Qt.Key.Key_Left,
                Qt.Key.Key_Right,
                Qt.Key.Key_Return,
                Qt.Key.Key_Enter,
            ):
                if self.current_token_index() is not None:
                    # If right arrow key is pressed, navigate to next token
                    if event.key() == Qt.Key.Key_Right:
                        self.next_token()
                        event.accept()
                        return
                    # If left arrow key is pressed, navigate to previous token
                    if event.key() == Qt.Key.Key_Left:
                        self.prev_token()
                        event.accept()
                        return
                    # If Enter/Return is pressed, open annotation modal
                    if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                        if self.sentence_card:
                            cast(
                                "SentenceCard", self.sentence_card
                            )._open_annotation_modal()
                        event.accept()
                        return
                    # Search navigation
                    if event.key() == Qt.Key.Key_N:
                        if self._main_window:
                            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                                self._main_window.search_controller.prev_match()
                            else:
                                self._main_window.search_controller.next_match()
                        event.accept()
                        return
                else:
                    # Search navigation even if no token is selected
                    if event.key() == Qt.Key.Key_N:
                        if self._main_window:
                            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                                self._main_window.search_controller.prev_match()
                            else:
                                self._main_window.search_controller.next_match()
                        event.accept()
                        return
                    # If no token is selected, ignore the key press so it bubbles up
                    event.ignore()
                    return

        # Default behavior for all other cases (including edit mode)
        super().keyPressEvent(event)
