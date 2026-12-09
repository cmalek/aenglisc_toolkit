"""Token details sidebar widget."""

import re
from typing import TYPE_CHECKING, Any, Final, cast

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm.exc import DetachedInstanceError

from oeapp.exc import NoAnnotationAvailable
from oeapp.services.logs import get_logger
from oeapp.ui.mixins import AnnotationLookupsMixin, ThemedWidgetMixin
from oeapp.ui.pos_field_catalog import PosFieldCatalog
from oeapp.ui.theming import OE_FAMILY, Palette, theme, ui_font
from oeapp.utils import clear_layout, open_bosworth_toller, render_svg

if TYPE_CHECKING:
    from oeapp.models.annotation import Annotation
    from oeapp.models.idiom import Idiom
    from oeapp.models.sentence import Sentence
    from oeapp.models.token import Token
    from oeapp.ui.token_actions import TokenActionMenu


#: Module logger.
logger = get_logger(__name__)


def _font(
    *, bold: bool = False, italic: bool = False, pixel_size: int | None = None
) -> QFont:
    """
    Build a font from the application font with the given emphasis.

    Keyword Args:
        bold: Whether to embolden the font.
        italic: Whether to italicize the font.
        pixel_size: Optional pixel size.

    Returns:
        The font; no family is named so the application font applies.

    """
    font = QFont(QApplication.font())
    font.setBold(bold)
    font.setItalic(italic)
    if pixel_size is not None:
        font.setPixelSize(pixel_size)
    return font


class FieldRenderer(AnnotationLookupsMixin):
    """
    Lays out one ``Label: value`` row, the shared row style of every renderer.

    Rows carry ``role`` properties that ``default.qss`` styles, so no row
    sets its own style.
    """

    #: Role of a field's label.
    LABEL_ROLE: Final[str] = "field-label"
    #: Role of a set field's value.
    VALUE_ROLE: Final[str] = "field-value"
    #: Role of an unset field (its ``?`` value, or a long field's title).
    UNSET_ROLE: Final[str] = "field-unset"
    #: Role of the plain part-of-speech label under the word.
    POS_ROLE: Final[str] = "pos-label"
    #: Text shown for an unset value.
    UNSET_TEXT: Final[str] = "?"
    #: Minimum width of a field's label, so the values line up.
    LABEL_WIDTH: Final[int] = 84

    @classmethod
    def format_field(
        cls,
        label: str,
        value: Any,
        parent_layout: QVBoxLayout | QHBoxLayout,
        spacing: int = 8,
    ) -> None:
        """
        Format a field label based on whether value is set.

        Args:
            label: Label to format
            value: Field value (None or empty means unset)
            parent_layout: Parent layout to add the label widget to

        Keyword Args:
            spacing: Spacing between the label and the value

        """
        parent_widget = parent_layout.parentWidget()
        container = QHBoxLayout()
        container.setContentsMargins(0, 0, 0, 0)
        label_widget = QLabel(label, parent_widget)
        label_widget.setProperty("role", cls.LABEL_ROLE)
        label_widget.setFont(_font())
        label_widget.setMinimumWidth(cls.LABEL_WIDTH)
        container.addWidget(label_widget)
        container.addSpacing(spacing)
        if isinstance(value, QWidget):
            container.addWidget(value)
        else:
            text = cls.UNSET_TEXT if value is None else str(value)
            value_widget = QLabel(text, parent_widget)
            unset = text == cls.UNSET_TEXT
            value_widget.setProperty(
                "role", cls.UNSET_ROLE if unset else cls.VALUE_ROLE
            )
            container.addWidget(value_widget)
        parent_layout.addLayout(container)


class AbstractPartOfSpeechRenderer(AnnotationLookupsMixin):
    """
    Abstract Part Of Speech Renderer for this module.

    Args:
        annotation: Annotation.

    """

    def __init__(self, annotation: "Annotation | None") -> None:
        """
        Initialize the part of speech renderer.

        Args:
            annotation: Annotation to render

        """
        super().__init__()
        #: Annotation.
        self.annotation: Annotation | None = annotation
        #: Field renderer.
        self.field_renderer = FieldRenderer

    def render(self, parent_layout: QVBoxLayout) -> None:
        """
        Render the part of speech.  This renders the part of speech label and
        the fields for the part of speech.  It also raises an error if no
        annotation is available.

        Args:
            parent_layout: Parent layout to add the fields to

        Raises:
            NoAnnotationAvailable: If no annotation is available

        """
        parent_widget = parent_layout.parentWidget()
        if not self.annotation or not self.annotation.pos:
            # No annotation or POS set
            no_pos_label = QLabel("No annotation available", parent_widget)
            no_pos_label.setProperty("role", "muted")
            no_pos_label.setFont(_font(italic=True))
            parent_layout.addWidget(no_pos_label)
            raise NoAnnotationAvailable
        # The dropdown's shortcut letter, " (V)", is not shown here.
        pos_text = re.sub(
            r"\s*\([A-Z]\)$", "", self.PART_OF_SPEECH_MAP[self.annotation.pos]
        )
        if self.annotation.idiom_id:
            pos_text += " (idiom)"
        if pos_text:
            pos_label = QLabel(pos_text, parent_widget)
            pos_label.setProperty("role", FieldRenderer.POS_ROLE)
            pos_label.setFont(_font(pixel_size=18))
            parent_layout.addWidget(pos_label)
            parent_layout.addSpacing(23)
        self._render_fields(parent_layout)

    def _render_fields(self, parent_layout: QVBoxLayout) -> None:
        """
        Render one labelled row per catalog field for the annotation's POS.

        Args:
            parent_layout: Parent layout to add the rows to

        """
        annotation = cast("Annotation", self.annotation)
        for field in PosFieldCatalog.fields(annotation.pos):
            value = getattr(annotation, field.attr)
            text = "?" if value is None else field.lookup_map.get(value, "?")
            self.field_renderer.format_field(field.label, text, parent_layout)


class NounRenderer(AbstractPartOfSpeechRenderer):
    """
    Noun Renderer for this module.
    """


class VerbRenderer(AbstractPartOfSpeechRenderer):
    """
    Verb Renderer for this module.
    """


class AdjectiveRenderer(AbstractPartOfSpeechRenderer):
    """
    Adjective Renderer for this module.
    """


class PronounRenderer(AbstractPartOfSpeechRenderer):
    """
    Pronoun Renderer for this module.
    """


class ArticleRenderer(AbstractPartOfSpeechRenderer):
    """
    Article Renderer for this module.
    """


class PrepositionRenderer(AbstractPartOfSpeechRenderer):
    """
    Preposition Renderer for this module.
    """


class AdverbRenderer(AbstractPartOfSpeechRenderer):
    """
    Adverb Renderer for this module.
    """


class ConjunctionRenderer(AbstractPartOfSpeechRenderer):
    """
    Conjunction Renderer for this module.
    """


class InterjectionRenderer(AbstractPartOfSpeechRenderer):
    """
    Interjection Renderer for this module.
    """

    pass


class NumberRenderer(AbstractPartOfSpeechRenderer):
    """
    Number Renderer for this module.
    """

    pass


class NoneRenderer(AbstractPartOfSpeechRenderer):
    """
    None Renderer for this module.
    """

    pass


class BaseTokenDetailsSidebar(ThemedWidgetMixin, AnnotationLookupsMixin, QWidget):
    """
    Base sidebar widget displaying detailed token information.

    The widget has no main-window coupling: it only emits
    ``edit_annotation_requested`` and, given a :class:`TokenActionMenu`,
    fills its ⋯ menu from it.

    Args:
        parent: Parent.

    Keyword Args:
        show_actions: Whether to show the Edit annotation button and ⋯ menu
            under the word; ``False`` gives the read-only variant.

    """

    #: Emitted after every ``render_token`` or ``render_idiom`` call.
    rendered = Signal()
    #: Emitted with the shown ``Token`` or ``Idiom`` when Edit annotation is
    #: clicked.
    edit_annotation_requested = Signal(object)

    #: Size of the book icon in pixels.
    BOOK_ICON_SIZE: Final[int] = 16
    #: SVG data for the book icon.
    BOOK_ICON_SVG: Final[str] = """
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
<path stroke="none" d="M0 0h24v24H0z" fill="none"/>
<path d="M3 19a9 9 0 0 1 9 0a9 9 0 0 1 9 0" />
<path d="M3 6a9 9 0 0 1 9 0a9 9 0 0 1 9 0" />
<path d="M3 6l0 13" />
<path d="M12 6l0 13" />
<path d="M21 6l0 13" />
</svg>"""  # noqa: E501

    #: A lookup map for POS codes to their render method.
    POS_RENDER_MAP: Final[dict[str | None, type[AbstractPartOfSpeechRenderer]]] = {
        "N": NounRenderer,
        "V": VerbRenderer,
        "A": AdjectiveRenderer,
        "R": PronounRenderer,
        "D": ArticleRenderer,
        "E": PrepositionRenderer,
        "B": AdverbRenderer,
        "C": ConjunctionRenderer,
        "I": InterjectionRenderer,
        "L": NumberRenderer,
        "": NoneRenderer,
        None: NoneRenderer,
    }

    #: Text shown, in italics, for an unset free-text section.
    NOT_SET_TEXT: Final[str] = "Not set"

    #: Font for label text (e.g. Part of Speech: Noun)
    LABEL_FONT: Final[QFont] = ui_font(12, bold=True)

    @staticmethod
    def script_style() -> str:
        """
        Return the inline style for superscript and subscript annotation text.

        The accent color is read from the active theme at call time. The
        propagation summary uses it; the sidebar's own header has no marks.

        Returns:
            CSS declarations for a ``<sup>`` or ``<sub>`` tag.

        """
        accent = theme().current().accent
        return f"color: {accent}; font-weight: normal;"

    #: Pixel size of the word header.
    HEADER_PIXEL_SIZE: Final[int] = 32
    #: Narrowest width, in pixels, that keeps every field and button visible.
    MIN_WIDTH: Final[int] = 260

    def __init__(
        self, parent: QWidget | None = None, *, show_actions: bool = False
    ) -> None:
        """
        Initialize the base token details sidebar.

        Args:
            parent: Parent.

        Keyword Args:
            show_actions: Whether to show the Edit annotation button and ⋯ menu.

        """
        super().__init__(parent)
        self.setMinimumWidth(self.MIN_WIDTH)
        #: Whether the Edit annotation button and ⋯ menu are shown.
        self._show_actions = show_actions
        #: Source of the ⋯ menu's token actions; ``None`` hides the menu.
        self._token_actions: TokenActionMenu | None = None
        #: Current token.
        self._current_token: Token | None = None
        #: Current idiom.
        self._current_idiom: Idiom | None = None
        #: Current sentence.
        self._current_sentence: Sentence | None = None
        #: Field renderer.
        self.field_renderer = FieldRenderer
        self.build()

    def on_theme_changed(self, palette: Palette) -> None:  # noqa: ARG002
        """
        Re-render the shown token or idiom so it takes the new palette.

        Args:
            palette: The newly active palette.

        Side Effects:
            Rebuilds the sidebar content; does not emit ``rendered``. Falls
            back to the empty state when the shown object was deleted or
            detached since it was rendered.

        """
        if self._current_sentence is None:
            return
        try:
            if self._current_token is not None:
                self._render_token(self._current_token, self._current_sentence)
            elif self._current_idiom is not None:
                self._render_idiom(self._current_idiom, self._current_sentence)
        except (InvalidRequestError, DetachedInstanceError):
            logger.warning("Shown token or idiom is gone; clearing word details")
            self.show_empty()

    def build(self) -> None:
        """Set up the UI layout."""
        # QSS only paints a custom QWidget's background with this attribute.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # noqa: FBT003
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Scroll area for content; transparent so the panel surface shows.
        scroll_area = QScrollArea()
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.viewport().setAutoFillBackground(False)  # noqa: FBT003
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # Content widget
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        scroll_area.setWidget(self.content_widget)
        self.content_widget.setAutoFillBackground(False)  # noqa: FBT003
        layout.addWidget(scroll_area)

        #: Edit annotation button and ⋯ menu; pinned below the scrolling
        #: content, at the bottom of the panel.
        self.action_row = self._build_action_row()
        layout.addWidget(self.action_row)

        # Show empty state initially
        self.show_empty()

    def _build_action_row(self) -> QWidget:
        """
        Build the Edit annotation button and the ⋯ menu button, hidden.

        Returns:
            The row; it stays hidden until a token or idiom is shown.

        """
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        #: Opens the annotation modal for the shown token or idiom.
        self.edit_button = QPushButton("Edit annotation…", row)
        self.edit_button.setObjectName("details_edit")
        self.edit_button.setProperty("variant", "primary")
        self.edit_button.clicked.connect(self._on_edit_clicked)
        layout.addWidget(self.edit_button, stretch=1)
        #: Repeats the right-click remember/propagate actions.
        self.more_button = QToolButton(row)
        self.more_button.setObjectName("details_more")
        self.more_button.setText("⋯")
        self.more_button.setToolTip("More word actions")
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more_button)
        menu.aboutToShow.connect(self._populate_more_menu)
        self.more_button.setMenu(menu)
        self.more_button.setVisible(False)
        layout.addWidget(self.more_button)
        row.hide()
        return row

    def set_token_actions(self, actions: "TokenActionMenu | None") -> None:
        """
        Set where the ⋯ menu gets its actions; ``None`` hides the ⋯ button.

        Args:
            actions: The shared token action menu, or ``None``.

        """
        self._token_actions = actions
        self._sync_more_button()

    def _sync_more_button(self) -> None:
        """Show ⋯ only with actions; enable it only for a token, not an idiom."""
        self.more_button.setVisible(self._token_actions is not None)
        self.more_button.setEnabled(self._current_token is not None)

    def _show_action_row(self) -> None:
        """
        Show the action row pinned at the bottom of the panel.

        Side Effects:
            Shows the row when this sidebar shows actions.

        """
        if not self._show_actions:
            return
        self._sync_more_button()
        self.action_row.show()

    def _on_edit_clicked(self) -> None:
        """
        Ask for the annotation modal of the shown token or idiom.

        Side Effects:
            Emits ``edit_annotation_requested`` when something is shown.

        """
        target: Token | Idiom | None = self._current_token
        if target is None:
            target = self._current_idiom
        if target is not None:
            self.edit_annotation_requested.emit(target)

    def _populate_more_menu(self) -> None:
        """
        Rebuild the ⋯ menu for the shown token just before it opens.

        Side Effects:
            Replaces the menu's actions. A token gone stale since it was
            shown gets the actions disabled instead of an error.

        """
        menu = cast("QMenu", self.more_button.menu())
        menu.clear()
        if self._token_actions is None:
            return
        try:
            self._token_actions.populate(menu, self._current_token)
        except (InvalidRequestError, DetachedInstanceError):
            logger.warning("Shown token is gone; disabling word actions")
            menu.clear()
            self._token_actions.populate(menu, None)

    def show_empty(self) -> None:
        """Show empty state with centered 'Word details' text."""
        self.clear_sidebar()
        self._current_token = None
        self._current_idiom = None
        self._current_sentence = None

        empty_label = QLabel("Word details", self.content_widget)
        empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_label.setFont(ui_font(16))
        empty_label.setProperty("role", "muted")

        self.content_layout.addStretch()
        self.content_layout.addWidget(empty_label)
        self.content_layout.addStretch()

    def clear_sidebar(self, layout: QVBoxLayout | QHBoxLayout | None = None) -> None:
        """
        Clear all content from the sidebar.

        The action row lives outside the content layout; it is hidden here
        and shown again by the next token or idiom render.

        Args:
            layout: Layout.

        """
        if not layout:
            layout = self.content_layout
        if layout is self.content_layout:
            self.action_row.hide()
        clear_layout(cast("QLayout", layout))

    def part_of_speech(self, annotation: "Annotation") -> None:
        """
        Display the part of speech field and its associated fields.
        If the annotation has no part of speech, display a label indicating that
        no part of speech is available.

        Args:
            annotation: The Annotation to display

        """
        if annotation is None:
            renderer = NoneRenderer(annotation)
            renderer.render(self.content_layout)
            return
        renderer = self.POS_RENDER_MAP[annotation.pos](annotation)
        renderer.render(self.content_layout)

    def rule(self) -> None:
        """Display a horizontal rule."""
        # A QFrame line stretches to any width; a run of "─" characters
        # would pin the sidebar's minimum width.
        separator = QFrame(self.content_widget)
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Plain)
        separator.setProperty("role", "rule")
        self.content_layout.addWidget(separator)
        self.content_layout.addSpacing(10)

    def word_header(self, text: str) -> None:
        """
        Display the word (or idiom) as plain Old English text at 32 px.

        The part of speech is shown below it as a plain label by the POS
        renderer; there is no superscript or subscript summary.

        Args:
            text: The token surface, or the idiom's words.

        """
        label = QLabel(text, self.content_widget)
        label.setObjectName("details_word")
        label.setTextFormat(Qt.TextFormat.PlainText)
        font = QFont(OE_FAMILY)
        font.setPixelSize(self.HEADER_PIXEL_SIZE)
        label.setFont(font)
        label.setWordWrap(True)
        self.content_layout.addWidget(label)

    def selected_header(self, title: str, location: str) -> None:
        """
        Display the header row: the small uppercase title and the location.

        Example: ``SELECTED WORD`` at the left, ``Line 4 · Lines 1-5`` at the
        right.

        Args:
            title: Section title, shown uppercase and letter-spaced.
            location: Where the word is, shown muted at the right.

        """
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.section_heading(title))
        row.addStretch()
        place = QLabel(location, self.content_widget)
        place.setProperty("role", "muted")
        place.setFont(_font())
        row.addWidget(place)
        self.content_layout.addLayout(row)
        self.content_layout.addSpacing(10)

    def section_heading(self, text: str) -> QLabel:
        """
        Build a small uppercase, letter-spaced, muted heading label.

        The caps and spacing are set on the font, not in a style sheet.

        Args:
            text: Heading text; displayed uppercase.

        Returns:
            The label, not yet added to a layout.

        """
        label = QLabel(text, self.content_widget)
        label.setProperty("role", "muted")
        font = ui_font(12, bold=True)
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        label.setFont(font)
        return label

    def root(self, annotation: "Annotation") -> None:
        """
        Display the root field and its associated dictionary icon button.

        Args:
            annotation: "Annotation" to display
        field.

        """
        root_value = annotation.root or "?"
        if root_value == "?":
            self.field_renderer.format_field(
                "Root", root_value, parent_layout=self.content_layout
            )
        else:
            root_layout = QHBoxLayout()
            root_layout.setContentsMargins(0, 0, 0, 0)
            value_widget = QLabel(str(root_value), self.content_widget)
            value_widget.setProperty("role", FieldRenderer.VALUE_ROLE)
            # The label may clip an unbreakable root, so keep it recoverable.
            value_widget.setToolTip(str(root_value))
            # Wrap so a long root shrinks instead of pushing the button out.
            value_widget.setWordWrap(True)
            # A wrapped label's minimum is its longest word; the themed font
            # is wider than the old Helvetica, so let the label go below that
            # rather than push the button out of view at MIN_WIDTH.
            value_widget.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            root_layout.addWidget(value_widget)
            dict_button = QPushButton(self.content_widget)
            icon_color = (
                dict_button.palette().color(QPalette.ColorRole.WindowText).name()
            )
            dict_button.setIcon(
                render_svg(
                    self.BOOK_ICON_SVG.replace("white", icon_color), self.BOOK_ICON_SIZE
                )
            )
            dict_button.setMaximumWidth(25)
            dict_button.setToolTip("Open in Bosworth-Toller dictionary")
            dict_button.setProperty("role", "link")
            dict_button.clicked.connect(
                lambda _checked=False, rv=annotation.root: open_bosworth_toller(rv)
            )
            root_layout.addWidget(dict_button)
            root_widget = QWidget(self.content_widget)
            root_widget.setLayout(root_layout)
            self.field_renderer.format_field(
                "Root", root_widget, parent_layout=self.content_layout
            )

    def modern_english_meaning(self, annotation: "Annotation") -> None:
        """
        Display the root definition section.

        Args:
            annotation: Annotation to display

        """
        self._section("Root definition", annotation.modern_english_meaning, boxed=False)

    def sense(self, annotation: "Annotation") -> None:
        """
        Display the in-context sense section, in an inset box.

        Args:
            annotation: Annotation to display

        """
        self._section("Sense here", annotation.sense, boxed=True)

    def _section(self, title: str, value: str | None, *, boxed: bool) -> None:
        """
        Display a free-text section: an uppercase heading, then the text.

        An unset value reads *Not set* in italics. A boxed value sits in an
        inset, input-like box.

        Args:
            title: Section heading, e.g. ``Root definition``.
            value: Section text, or ``None``/empty when unset.

        Keyword Args:
            boxed: Whether the text sits in the inset box.

        """
        self.content_layout.addWidget(self.section_heading(title))
        label = QLabel(value or self.NOT_SET_TEXT, self.content_widget)
        label.setWordWrap(True)
        label.setFont(_font(italic=not value))
        if boxed:
            label.setProperty("role", "note" if value else "note-unset")
        else:
            label.setProperty("role", "field-value" if value else "field-unset")
        # No setMaximumWidth() clamp: a width snapshotted at render time goes
        # stale once the dock is resized. Word wrap plus the layout keeps the
        # label sized to its container.
        label.setMinimumWidth(0)
        self.content_layout.addWidget(label)
        self.content_layout.addSpacing(10)

    def confidence(self, annotation: "Annotation") -> None:
        """
        Display the confidence field: a teal bar and the percentage.

        Args:
            annotation: Annotation to display

        """
        value = annotation.confidence
        bar = QProgressBar(self.content_widget)
        bar.setObjectName("confidence_bar")
        bar.setRange(0, 100)
        bar.setValue(value or 0)
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        percent = QLabel(f"{value}%" if value is not None else "?", self.content_widget)
        percent.setProperty(
            "role",
            FieldRenderer.VALUE_ROLE if value is not None else FieldRenderer.UNSET_ROLE,
        )
        holder = QWidget(self.content_widget)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(bar, stretch=1)
        row.addWidget(percent)
        self.field_renderer.format_field(
            "Confidence", holder, parent_layout=self.content_layout
        )

    def render_token(self, token: "Token", sentence: "Sentence") -> None:
        """
        Update the sidebar with token details.

        Side Effects:
            Emits ``rendered``.

        Args:
            token: Token to display
            sentence: Sentence to display

        """
        self._render_token(token, sentence)
        self.rendered.emit()

    def _render_token(self, token: "Token", sentence: "Sentence") -> None:
        """
        Build the token details; ``render_token`` announces the result.

        Args:
            token: Token to display
            sentence: Sentence to display

        """
        self._current_token = token
        self._current_idiom = None
        self._current_sentence = sentence
        self.clear_sidebar()

        annotation = cast("Annotation", token.annotation)

        self.selected_header("Selected word", sentence.location_label(token))
        self.word_header(token.surface)
        self._show_action_row()
        try:
            self.part_of_speech(annotation)
        except NoAnnotationAvailable:
            return
        self.root(annotation)
        self.confidence(annotation)
        self.content_layout.addSpacing(10)
        self.rule()
        self.modern_english_meaning(annotation)
        self.sense(annotation)
        self.content_layout.addStretch()

    def render_idiom(self, idiom: "Idiom", sentence: "Sentence") -> None:
        """
        Update the sidebar with idiom details.

        Side Effects:
            Emits ``rendered``.

        Args:
            idiom: Idiom to display
            sentence: Sentence to display

        """
        self._render_idiom(idiom, sentence)
        self.rendered.emit()

    def _render_idiom(self, idiom: "Idiom", sentence: "Sentence") -> None:
        """
        Build the idiom details; ``render_idiom`` announces the result.

        Args:
            idiom: Idiom to display
            sentence: Sentence to display

        """
        self._current_token = None
        self._current_idiom = idiom
        self._current_sentence = sentence
        self.clear_sidebar()

        annotation = cast("Annotation", idiom.annotation)

        self.selected_header(
            "Selected idiom", sentence.location_label(idiom.start_token)
        )

        # Idiom surface form (all tokens in the idiom)
        tokens, _ = sentence.sorted_tokens
        idiom_tokens = [
            t
            for t in tokens
            if idiom.start_token.order_index
            <= t.order_index
            <= idiom.end_token.order_index
        ]
        self.word_header(" ".join(t.surface for t in idiom_tokens))
        self._show_action_row()

        if annotation:
            try:
                self.part_of_speech(annotation)
            except NoAnnotationAvailable:
                return
            self.root(annotation)
            self.confidence(annotation)
            self.rule()
            self.modern_english_meaning(annotation)
            self.sense(annotation)
        else:
            no_ann_label = QLabel(
                "No annotation available for this idiom.", self.content_widget
            )
            no_ann_label.setProperty("role", "muted")
            no_ann_label.setFont(_font(italic=True))
            self.content_layout.addWidget(no_ann_label)

        self.content_layout.addStretch()


class TokenDetailsSidebar(BaseTokenDetailsSidebar):
    """
    Sidebar widget displaying detailed token information in the main window.

    ``show_actions=False`` gives the read-only variant (no Edit annotation
    button, no ⋯ menu); the selection slots work without a main window.

    Args:
        parent: Parent.

    Keyword Args:
        show_actions: Whether to show the Edit annotation button and ⋯ menu.

    """

    def __init__(
        self, parent: QWidget | None = None, *, show_actions: bool = True
    ) -> None:
        """
        Initialize the sidebar; actions are shown by default.

        Args:
            parent: Parent.

        Keyword Args:
            show_actions: Whether to show the Edit annotation button and ⋯ menu.

        """
        # The base constructor builds the layout, so the flag goes in there.
        super().__init__(parent, show_actions=show_actions)

    def _on_token_deselected(self) -> None:
        """
        Handle token deselection.
        """
        self.show_empty()

    def _on_token_selected(self, token: "Token") -> None:
        """
        Handle token selection.

        Args:
            token: Token.

        """
        self.render_token(token, token.sentence)

    def _on_idiom_selected(self, idiom: "Idiom") -> None:
        """
        Handle idiom selection.

        Args:
            idiom: Idiom.

        """
        self.render_idiom(idiom, idiom.sentence)


class FullTranslationSidebar(BaseTokenDetailsSidebar):
    """
    Sidebar widget displaying detailed token information in the full translation window.

    Args:
        parent: Parent widget

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        #: Is sidebar open.
        self._is_sidebar_open: bool = False

    def set_sidebar_open(self, is_open: bool) -> None:
        """
        Set whether the sidebar is currently open/visible.

        Args:
            is_open: Whether the sidebar is open/visible

        """
        self._is_sidebar_open = is_open

    # ------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------

    def _on_token_deselected(self) -> None:
        """
        Handle token deselection: Close the sidebar, and show the empty state.
        """
        if self._is_sidebar_open:
            self.show_empty()

    def _on_token_selected(self, token: "Token") -> None:
        """
        Handle token selection: Open the sidebar and render the token details.

        Args:
            token: Token to display

        """
        if self._is_sidebar_open:
            self.render_token(token, token.sentence)

    def _on_idiom_selected(self, idiom: "Idiom") -> None:
        """
        Handle idiom selection: Open the sidebar and render the idiom details.

        Args:
            idiom: Idiom to display

        """
        if self._is_sidebar_open:
            self.render_idiom(idiom, idiom.sentence)
