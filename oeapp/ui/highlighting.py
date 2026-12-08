from collections.abc import Iterable
from typing import TYPE_CHECKING, ClassVar, cast

from PySide6.QtGui import QColor, QTextCursor, QTextDocument
from PySide6.QtWidgets import QTextEdit

from oeapp.ui.highlight_categories import HighlightCategories, HighlightMode
from oeapp.ui.highlight_layers import (
    CURRENT_SEARCH_STYLE,
    SEARCH_STYLE,
    SELECTION_STYLE,
    SPAN_STYLE,
    HighlightEntry,
    HighlightLayer,
    HighlightStyle,
)
from oeapp.ui.highlight_store import HighlightStore

from .mixins import AnnotationLookupsMixin

if TYPE_CHECKING:
    from oeapp.models.annotation import Annotation
    from oeapp.models.idiom import Idiom
    from oeapp.models.token import Token
    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.oe_text_edit import OldEnglishTextEdit
    from oeapp.ui.sentence_card import SentenceCard


class SelectTokensMixin(AnnotationLookupsMixin):
    """
    Mixin for selecting tokens in the Old English text edit.

    Args:
        card: Card.

    """

    def __init__(self, card: "SentenceCard"):
        """
        Initialize the mixin.

        Args:
            card: Card.

        """
        #: The sentence card
        self.card = card
        #: The Old English text edit
        self.oe_text_edit: OldEnglishTextEdit = card.oe_text_edit
        #: The tokens in the sentence
        self.tokens: list[Token] = []
        #: The token positions in the sentence
        self.token_positions: dict[int, tuple[int, int]] = {}
        #: The tokens by index
        self.tokens_by_index: dict[int, Token] = {}
        self.refresh_token_views()

    def refresh_token_views(self) -> None:
        """
        Refresh token mappings from the live text edit state.
        """
        self.tokens = self.card.oe_text_edit.tokens
        self.token_positions = self.card.oe_text_edit.token_to_position
        self.tokens_by_index = self.card.oe_text_edit.tokens_by_index

    def get_token_positions(
        self, start_order: int, end_order: int
    ) -> list[tuple[int, int]]:
        """
        Get the token positions in the sentence for the range of tokens.

        A position in this case is a tuple of the start and end positions of the
        token in the sentence.

        Returns:
            List of token positions in the sentence


        Args:
            start_order: Start order.
            end_order: End order.

        """
        # Build list of token positions
        token_positions: list[tuple[int, int]] = []  # (start_pos, end_pos)
        for order_idx in range(start_order, end_order + 1):
            token = self.tokens_by_index.get(order_idx)
            if token and token.id in self.token_positions:
                token_positions.append(self.token_positions[token.id])
        return token_positions


class HighlighterCommandBase(SelectTokensMixin):
    """
    Base class for highlighting tokens in the Old English text edit.  This is
    used as the base class for the various highlighting modes: POS, Case,
    and Number.

    Subclasses of this base class are used by
    :class:`~oeapp.ui.highlighting.WholeSentenceHighlighter` to fill the mode
    layer from the sentence's annotations.  Each annotated token whose value
    belongs to a known, visible category of :attr:`MODE` gets one entry,
    marked low confidence when its annotation is.

    Args:
        highlighter: The sentence highlighter this command draws for.

    """

    #: The highlight mode this command draws; ``MODE.value`` is the style kind.
    MODE: ClassVar[HighlightMode] = HighlightMode.NONE

    def __init__(self, highlighter: "WholeSentenceHighlighter"):
        """
        Initialize the instance.

        Args:
            highlighter: Highlighter.

        """
        super().__init__(cast("SentenceCard", highlighter.card))
        #: The highlighter
        self.highlighter = highlighter
        #: The idioms in the sentence
        self.idioms: list[Idiom] = highlighter.idioms
        #: The annotations for the tokens
        self.annotations: dict[int, Annotation | None] = highlighter.annotations

    def refresh_command_views(self) -> None:
        """
        Refresh cached references from the current highlighter state.
        """
        self.refresh_token_views()
        self.idioms = self.highlighter.idioms
        self.annotations = self.highlighter.annotations

    def highlight(self) -> None:
        """
        Fill the mode layer with one entry per visible annotated token.

        Tokens without an annotation, without a value for this mode, with a
        value outside the mode's categories, or in a hidden category are
        skipped.  Entries are token-anchored, so this works before the first
        render.

        Side Effects:
            Replaces the card editor's mode layer.

        """
        self.refresh_command_views()
        hidden = self.highlighter.hidden
        entries: list[HighlightEntry] = []
        for token in self.tokens:
            if not token.id:
                continue
            annotation = self.annotations.get(cast("int", token.id))
            if not annotation:
                continue
            value = self.get_value(annotation)
            key = HighlightCategories.key_for_code(self.MODE, value)
            if key is None or key in hidden:
                continue
            entries.append(
                HighlightEntry(
                    token.id,
                    token.id,
                    HighlightStyle(self.MODE.value, value),
                    low_confidence=annotation.is_low_confidence,
                )
            )
        self.highlighter.set_highlights(entries)

    def get_value(self, annotation: "Annotation") -> str | None:
        """
        Get the value of the annotation for the command.

        This is implemented by the subclasses.

        Args:
            annotation: Annotation to get the value from

        Returns:
            Value from the annotation for the command, or None if the token
            should not be highlighted, or has no value for the required
            attribute.

        """
        msg = "Subclasses must implement this method"
        raise NotImplementedError(msg)

    def unhighlight(self) -> None:
        """
        Clear the card editor's mode layer.

        Side Effects:
            Clears and recomposes the mode layer.

        """
        self.oe_text_edit.clear_layer(HighlightLayer.MODE)


class NoneHighlighterCommand(HighlighterCommandBase):
    """
    Highlighter for no highlighting.  This is the default highlighting mode.
    """

    #: The mode drawn: nothing.
    MODE: ClassVar[HighlightMode] = HighlightMode.NONE

    def highlight(self) -> None:
        """
        Clear the mode layer; nothing is drawn, not even low confidence.

        Side Effects:
            Clears and recomposes the mode layer.

        """
        self.unhighlight()


class POSHighlighterCommand(HighlighterCommandBase):
    """
    Highlighter command for POS highlighting.
    """

    #: The mode drawn: part of speech.
    MODE: ClassVar[HighlightMode] = HighlightMode.POS

    def get_value(self, annotation: "Annotation") -> str | None:
        """
        Get the value of the annotation for the command.

        Args:
            annotation: Annotation to get the value from

        Returns:
            The part of speech code, or None if the token should not be
            highlighted, or has no value for the part of speech.

        """
        return annotation.pos


class CaseHighlighterCommand(HighlighterCommandBase):
    """
    Highlighter for highlighting cases in the Old English text edit.
    """

    #: The mode drawn: case.
    MODE: ClassVar[HighlightMode] = HighlightMode.CASE

    def get_value(self, annotation: "Annotation") -> str | None:
        """
        Get the value of the case for the token.

        We only highlight articles (D), nouns (N), pronouns (R), and adjectives (A)
        and prepositions (E), because these are the only tokens that can have a case.

        - For prepositions, use the :attr:`~oeapp.models.Annotation.prep_case`
          attribute.
        - For other tokens, use the :attr:`~oeapp.models.Annotation.case` attribute.

        Args:
            annotation: Annotation to get the value from

        Returns:
            The case code, or None if the token should not be highlighted, or
            has no value for the case.

        """
        pos = annotation.pos
        # Only highlight articles (D), nouns (N), pronouns (R),
        # adjectives (A), and prepositions (E)
        if pos not in ["D", "N", "R", "A", "E"]:
            return None

        # For prepositions, use prep_case; for others, use case
        return annotation.prep_case if pos == "E" else annotation.case


class NumberHighlighterCommand(HighlighterCommandBase):
    """
    Highlighter for number highlighting in the Old English text edit:
    singular, dual, and plural.
    """

    #: The mode drawn: number.
    MODE: ClassVar[HighlightMode] = HighlightMode.NUMBER

    def get_value(self, annotation: "Annotation") -> str | None:
        """
        Get the value of the number for the token.

        We only highlight articles (D), nouns (N), pronouns (R), and adjectives
        (A) and verbs (V), because these are the only tokens that can have a
        number.

        - For nouns, verbs, and adjectives, highlight based on the
          :attr:`~oeapp.models.Annotation.number` attribute.
        - For pronouns, highlight based on the
          :attr:`~oeapp.models.Annotation.pronoun_number` attribute.

        Args:
            annotation: Annotation to get the value from

        Returns:
            The number code, or None if the token should not be highlighted, or
            has no value for the number.

        """
        if annotation.pos not in ["D", "N", "R", "A", "V"]:
            return None
        if annotation.pos == "R":
            return annotation.pronoun_number
        return annotation.number


class WholeSentenceHighlighter:
    """
    Draw one sentence's highlight mode, remembering it in a :class:`HighlightStore`.

    The mode and hidden categories live in the store keyed by sentence id, so a
    rebuilt card for the same sentence restores them.

    Args:
        store: Session highlight memory; a private store when ``None``.

    """

    #: Command class drawing each highlight mode, in menu order.
    COMMANDS: ClassVar[dict[HighlightMode, type[HighlighterCommandBase]]] = {
        HighlightMode.NONE: NoneHighlighterCommand,
        HighlightMode.POS: POSHighlighterCommand,
        HighlightMode.CASE: CaseHighlighterCommand,
        HighlightMode.NUMBER: NumberHighlighterCommand,
    }

    def __init__(self, store: HighlightStore | None = None) -> None:
        """
        Initialize the instance.

        Args:
            store: Session highlight memory; a private store when ``None``.

        """
        #: Session memory of each sentence's mode and hidden categories
        self.store: HighlightStore = store if store is not None else HighlightStore()
        #: The sentence card
        self.card: SentenceCard | None = None
        #: The tokens in the sentence
        self.tokens: list[Token] = []
        #: The idioms in the sentence
        self.idioms: list[Idiom] = []
        #: The annotations for the tokens
        self.annotations: dict[int, Annotation | None] = {}
        #: The command drawing the current mode
        self.active_command: HighlighterCommandBase | None = None

    @property
    def sentence_card(self) -> "SentenceCard | None":
        """
        Get the sentence card this highlighter draws for.

        Returns:
            The computed value.

        """
        return self.card

    @sentence_card.setter
    def sentence_card(self, value: "SentenceCard") -> None:
        """
        Set the sentence card and restore its stored mode.

        A stored ``NONE`` leaves no active command, so nothing is drawn or
        cleared until a mode is chosen.

        Args:
            value: Value.

        Side Effects:
            Refreshes token views and draws the stored mode.

        """
        self.card = value
        self.refresh_token_views()
        if self.mode is not HighlightMode.NONE:
            self._activate(self.mode)

    @property
    def _sentence_id(self) -> int | None:
        """
        Return the id of the card's sentence.

        Returns:
            The sentence id, or ``None`` without a card or saved sentence.

        """
        if self.card is None:
            return None
        return self.card.sentence.id

    @property
    def mode(self) -> HighlightMode:
        """
        Return the stored mode of this card's sentence.

        Returns:
            The mode, or ``HighlightMode.NONE`` without a card.

        """
        sentence_id = self._sentence_id
        if sentence_id is None:
            return HighlightMode.NONE
        return self.store.mode(sentence_id)

    @property
    def hidden(self) -> frozenset[str]:
        """
        Return the hidden categories of the current mode.

        Returns:
            The hidden category keys, empty without a card.

        """
        sentence_id = self._sentence_id
        if sentence_id is None:
            return frozenset()
        return self.store.hidden(sentence_id, self.mode)

    def set_mode(self, mode: HighlightMode) -> None:
        """
        Store and draw a highlight mode for this sentence.

        Args:
            mode: The mode to draw.

        Side Effects:
            Updates the store, rebuilds :attr:`active_command` and redraws the
            mode layer.

        """
        sentence_id = self._sentence_id
        if sentence_id is not None:
            self.store.set_mode(sentence_id, mode)
        self._activate(mode)

    def set_hidden(self, hidden: Iterable[str]) -> None:
        """
        Store the hidden categories of the current mode and redraw.

        Args:
            hidden: Category keys to hide.

        Side Effects:
            Updates the store and redraws the mode layer.

        """
        sentence_id = self._sentence_id
        if sentence_id is not None:
            self.store.set_hidden(sentence_id, self.mode, hidden)
        self.highlight()

    def reset(self) -> None:
        """
        Return this sentence to no highlighting (Edit OE, Clear highlighting).

        Side Effects:
            Stores ``HighlightMode.NONE`` and clears the mode layer.

        """
        sentence_id = self._sentence_id
        if sentence_id is not None:
            self.store.set_mode(sentence_id, HighlightMode.NONE)
        self.active_command = NoneHighlighterCommand(self)
        self.unhighlight()

    def _activate(self, mode: HighlightMode) -> None:
        """
        Make the command for ``mode`` active and draw it.

        Args:
            mode: The mode to draw.

        Side Effects:
            Replaces :attr:`active_command` and redraws the mode layer.

        """
        self.active_command = self.COMMANDS[mode](self)
        self.active_command.highlight()

    def refresh_token_views(self) -> None:
        """
        Refresh cached token/idiom/annotation references from the text edit.
        """
        if not self.card:
            return
        self.tokens = self.card.oe_text_edit.tokens
        self.idioms = self.card.oe_text_edit.idioms
        self.annotations = self.card.oe_text_edit.annotations
        if self.active_command:
            self.active_command.refresh_command_views()

    def get_oe_text(self) -> str:
        """
        Get the live Old English text from our sentence card.

        Returns:
            The computed value.

        """
        assert self.card, "Sentence card is required"  # noqa: S101
        return self.card.oe_text_edit.live_text

    def unhighlight(self) -> None:
        """
        Clear the mode layer of our sentence card's OE text edit.

        Internal to :meth:`reset`; the stored mode is left unchanged.
        """
        assert self.card, "Sentence card is required"  # noqa: S101
        self.card.oe_text_edit.clear_layer(HighlightLayer.MODE)

    def set_highlights(self, entries: list[HighlightEntry]) -> None:
        """
        Set the mode layer for the sentence.

        Args:
            entries: Entries for the mode layer

        """
        assert self.card, "Sentence card is required"  # noqa: S101
        self.card.oe_text_edit.set_layer(HighlightLayer.MODE, entries)

    def highlight(self) -> None:
        """
        Highlight the tokens in the sentence based on the active command.

        If there is no active command, do nothing.
        """
        if not self.active_command:
            return
        self.active_command.highlight()


class SingleInstanceHighlighter(SelectTokensMixin):
    """
    Highlighter for a a kind of highlight that can only appear once in the
    sentence.

    Used by :class:`~oeapp.ui.sentence_card.SentenceCard` to highlight a single
    token, idiom span or note span.

    Args:
        card: :class:`~oeapp.ui.sentence_card.SentenceCard` instance

    """

    #: Highlight style for each color name (a lone selected token gets
    #: ``SELECTION_STYLE`` instead; see :meth:`highlight`)
    STYLES: ClassVar[dict[str, HighlightStyle]] = {
        "default": SPAN_STYLE,
        "idiom": SPAN_STYLE,
    }

    def __init__(self, card: "SentenceCard"):
        """
        Initialize the instance.

        Args:
            card: Card.

        """
        super().__init__(card)
        #: The main window
        self.main_window: MainWindow = cast("MainWindow", card.main_window)
        #: The current highlight start position
        self._current_highlight_start: int | None = None
        #: The current highlight length
        self._current_highlight_length: int | None = None

    @property
    def is_highlighted(self) -> bool:
        """
        Check if the tokens in the sentence are highlighted.

        Returns:
            The computed value.

        """
        return (
            self._current_highlight_start is not None
            and self._current_highlight_length is not None
        )

    def unhighlight(self) -> None:
        """
        Unhighlight the tokens in the sentence by clearing the span layer.
        """
        self.oe_text_edit.clear_layer(HighlightLayer.SPAN)
        self.reset()

    def reset(self) -> None:
        """
        Reset the current highlight to None.
        """
        self._current_highlight_start = None
        self._current_highlight_length = None

    def highlight(
        self,
        start_order: int,
        end_order: int | None = None,
        color_name: str = "default",
    ) -> None:
        """
        Highlight the token(s) in the sentence.

        Args:
            start_order: Starting token order_index (inclusive)

        Keyword Args:
            end_order: Ending token order_index (inclusive)
            color_name: Color to use for highlighting. Defaults to "default".

        """
        assert color_name in self.STYLES, "Invalid color name"  # noqa: S101
        style = self.STYLES[color_name]

        if end_order is None:
            end_order = start_order
        if color_name == "default" and start_order == end_order:
            style = SELECTION_STYLE

        assert start_order is not None, "Start order must be provided"  # noqa: S101
        assert start_order <= end_order, (  # noqa: S101
            "Start order must be less or equal to end order"
        )
        assert start_order >= 0, "Start order must be greater than 0"  # noqa: S101

        self.unhighlight()

        if not self.tokens:
            return

        # Build list of token positions
        token_positions = self.get_token_positions(start_order, end_order)
        if not token_positions:
            return

        # One entry per token, so note superscripts between tokens stay unhighlighted
        entries = [
            HighlightEntry(cast("int", token.id), cast("int", token.id), style)
            for order_idx in range(start_order, end_order + 1)
            if (token := self.tokens_by_index.get(order_idx))
            and token.id in self.token_positions
        ]
        self.oe_text_edit.set_layer(HighlightLayer.SPAN, entries)

        # Store range for is_highlighted
        first_start = token_positions[0][0]
        last_end = token_positions[-1][1]
        self._current_highlight_start = first_start
        self._current_highlight_length = last_end - first_start


class SearchHighlighter:
    """
    Highlighter for search results in a QTextEdit.
    """

    #: Color for search highlighting (bright yellow)
    SEARCH_COLOR: ClassVar[QColor] = AnnotationLookupsMixin.SEARCH_COLOR
    #: Property ID for search highlight in ExtraSelection
    SEARCH_HIGHLIGHT_PROPERTY: ClassVar[int] = 1002

    @staticmethod
    def _uses_layers(text_edit: QTextEdit) -> bool:
        """
        Whether a text edit composes its highlights through highlight layers.

        Args:
            text_edit: Text edit to check.

        Returns:
            True for editors that opt in with ``uses_highlight_layers``.

        """
        return bool(getattr(text_edit, "uses_highlight_layers", False))

    @staticmethod
    def highlight_text(text_edit: QTextEdit, pattern: str) -> int:
        """
        Highlight all occurrences of pattern in text_edit.

        Args:
            text_edit: QTextEdit to highlight
            pattern: Search pattern

        Returns:
            int: Number of matches found

        """
        if SearchHighlighter._uses_layers(text_edit):
            editor = cast("OldEnglishTextEdit", text_edit)
            editor.set_search_pattern(pattern or None)
            return editor.highlight_layers.match_count(HighlightLayer.SEARCH)
        # First, remove existing search highlights
        selections = text_edit.extraSelections()
        selections = [
            s
            for s in selections
            if not s.format.property(SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY)  # type: ignore[attr-defined]
        ]

        if not pattern:
            text_edit.setExtraSelections(selections)
            return 0

        matches = 0
        doc = text_edit.document()
        cursor = QTextCursor(doc)

        while True:
            cursor = doc.find(
                pattern,
                cursor,
                QTextDocument.FindFlag.FindCaseSensitively
                if False
                else QTextDocument.FindFlag(0),
            )
            if cursor.isNull():
                break

            matches += 1

            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(SearchHighlighter.SEARCH_COLOR)  # type: ignore[attr-defined]
            selection.format.setForeground(  # type: ignore[attr-defined]
                AnnotationLookupsMixin.SEARCH_TEXT_COLOR
            )
            selection.format.setProperty(  # type: ignore[attr-defined]
                SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY,
                True,  # noqa: FBT003
            )
            selection.cursor = cursor  # type: ignore[attr-defined]
            selections.append(selection)

        text_edit.setExtraSelections(selections)
        return matches

    @staticmethod
    def first_match_range(text_edit: QTextEdit, pattern: str) -> tuple[int, int] | None:
        """
        Find the first occurrence of ``pattern`` in ``text_edit``.

        Matching is the same case-insensitive search as :meth:`highlight_text`.

        Args:
            text_edit: QTextEdit to search.
            pattern: Search pattern.

        Returns:
            ``(start, end)`` character offsets, or ``None`` without a match.

        """
        if not pattern:
            return None
        cursor = text_edit.document().find(pattern, QTextCursor(text_edit.document()))
        if cursor.isNull():
            return None
        return cursor.selectionStart(), cursor.selectionEnd()

    @staticmethod
    def mark_current_range(text_edit: QTextEdit, start: int, end: int) -> None:
        """
        Mark ``start:end`` as the Current Match, after the ordinary matches.

        The selection is tagged ``SEARCH_HIGHLIGHT_PROPERTY`` so
        :meth:`clear_highlight` removes it.

        Args:
            text_edit: QTextEdit to mark.
            start: Start character offset.
            end: End character offset.

        """
        cursor = QTextCursor(text_edit.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor  # type: ignore[attr-defined]
        selection.format.setBackground(AnnotationLookupsMixin.CURRENT_SEARCH_COLOR)  # type: ignore[attr-defined]
        selection.format.setForeground(AnnotationLookupsMixin.SEARCH_TEXT_COLOR)  # type: ignore[attr-defined]
        selection.format.setFontUnderline(True)  # type: ignore[attr-defined]
        selection.format.setProperty(  # type: ignore[attr-defined]
            SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY,
            True,  # noqa: FBT003
        )
        text_edit.setExtraSelections([*text_edit.extraSelections(), selection])

    @staticmethod
    def highlight_token_ids(
        text_edit: "OldEnglishTextEdit",
        token_ids: set[int],
        current_token_id: int | None = None,
    ) -> int:
        """
        Highlight tokens as search matches in a layered editor.

        Args:
            text_edit: Editor whose search layer to set.
            token_ids: Ids of the tokens that matched.
            current_token_id: Id of the Current Match token, painted last in
                the current-match style in place of its ordinary entry.

        Returns:
            Number of tokens that currently resolve to a position (ids not yet
            rendered, or no longer present, are kept but not counted).

        """
        positions = text_edit.token_to_position
        # Keep every id: the map is empty until the first render, and compose
        # skips ids that are missing at that time. Resolvable ids sort first.
        ordered = sorted(
            token_ids, key=lambda token_id: positions.get(token_id, (1 << 62,))[0]
        )
        entries = [
            HighlightEntry(token_id, token_id, SEARCH_STYLE)
            for token_id in ordered
            if token_id != current_token_id
        ]
        if current_token_id is not None and current_token_id in token_ids:
            entries.append(
                HighlightEntry(
                    current_token_id, current_token_id, CURRENT_SEARCH_STYLE
                )
            )
        text_edit.set_layer(HighlightLayer.SEARCH, entries)
        return text_edit.highlight_layers.match_count(HighlightLayer.SEARCH)

    @staticmethod
    def highlight_token_ranges(
        text_edit: QTextEdit,
        token_ranges: list[tuple[int, int]],
    ) -> int:
        """
        Highlight token ranges in ``text_edit`` as search matches.

        Args:
            text_edit: Target text edit.
            token_ranges: List of ``(start, end)`` character ranges.

        Returns:
            Number of highlighted ranges.

        """
        marker = SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY
        selections = [
            selection
            for selection in text_edit.extraSelections()
            if not selection.format.property(marker)  # type: ignore[attr-defined]
        ]
        for start, end in token_ranges:
            cursor = QTextCursor(text_edit.document())
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor  # type: ignore[attr-defined]
            selection.format.setBackground(SearchHighlighter.SEARCH_COLOR)  # type: ignore[attr-defined]
            selection.format.setForeground(  # type: ignore[attr-defined]
                AnnotationLookupsMixin.SEARCH_TEXT_COLOR
            )
            selection.format.setProperty(  # type: ignore[attr-defined]
                SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY,
                True,  # noqa: FBT003
            )
            selections.append(selection)
        text_edit.setExtraSelections(selections)
        return len(token_ranges)

    @staticmethod
    def clear_highlight(text_edit: QTextEdit) -> None:
        """
        Clear search highlights from ``text_edit``.

        Args:
            text_edit: QTextEdit to clear highlights from

        """
        if SearchHighlighter._uses_layers(text_edit):
            cast("OldEnglishTextEdit", text_edit).clear_layer(HighlightLayer.SEARCH)
            return
        selections = text_edit.extraSelections()
        selections = [
            s
            for s in selections
            if not s.format.property(SearchHighlighter.SEARCH_HIGHLIGHT_PROPERTY)  # type: ignore[attr-defined]
        ]
        text_edit.setExtraSelections(selections)
