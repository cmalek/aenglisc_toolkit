"""Token details sidebar widget."""

from typing import TYPE_CHECKING, Any, Final, cast

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm.exc import DetachedInstanceError

from oeapp.exc import NoAnnotationAvailable
from oeapp.services.logs import get_logger
from oeapp.ui.mixins import AnnotationLookupsMixin, ThemedWidgetMixin
from oeapp.ui.pos_field_catalog import PosFieldCatalog
from oeapp.ui.theming import Palette, theme, ui_font
from oeapp.utils import clear_layout, open_bosworth_toller, render_svg

if TYPE_CHECKING:
    from oeapp.models.annotation import Annotation
    from oeapp.models.idiom import Idiom
    from oeapp.models.sentence import Sentence
    from oeapp.models.token import Token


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
    Field Renderer for this module.
    """

    @classmethod
    def format_field(
        cls,
        label: str,
        value: Any,
        parent_layout: QVBoxLayout | QHBoxLayout,
        spacing: int = 10,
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
        label_widget = QLabel(f"{label}: ", parent_widget)
        label_widget.setProperty("role", "label")
        label_widget.setFont(_font(bold=True))
        container.addWidget(label_widget)
        container.addSpacing(spacing)
        if isinstance(value, QWidget):
            container.addWidget(value)
        else:
            if value is None:
                value = "?"
            value_widget = QLabel(str(value), parent_widget)
            value_widget.setProperty("role", "value")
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
        pos_text = self.PART_OF_SPEECH_MAP[self.annotation.pos]
        if self.annotation.idiom_id:
            pos_text += " (idiom)"
        if pos_text:
            pos_label = QLabel(pos_text, parent_widget)
            pos_label.setProperty("role", "muted")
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

    Args:
        parent: Parent.

    """

    #: Emitted after every ``render_token`` or ``render_idiom`` call.
    rendered = Signal()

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

    #: Font for line labels (e.g. [1] ¶:1 S:1)
    LINE_LABEL_FONT: Final[QFont] = ui_font(12, bold=True)

    #: Font for label text (e.g. Part of Speech: Noun)
    LABEL_FONT: Final[QFont] = ui_font(12, bold=True)

    @staticmethod
    def script_style() -> str:
        """
        Return the inline style for superscript and subscript annotation text.

        The accent color is read from the active theme at call time.

        Returns:
            CSS declarations for a ``<sup>`` or ``<sub>`` tag.

        """
        accent = theme().current().accent
        return f"color: {accent}; font-weight: normal;"

    #: Style for the token text (e.g. Dog) for the surface form
    TOKEN_STYLE: Final[str] = "color: palette(text); font-weight: normal;"  # noqa: S105
    #: Token font.
    TOKEN_FONT: Final[QFont] = QFont("DOE", 18)
    #: Narrowest width, in pixels, that keeps every field and button visible.
    MIN_WIDTH: Final[int] = 260

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Initialize the base token details sidebar.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        self.setMinimumWidth(self.MIN_WIDTH)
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
        Re-render the shown token or idiom so rich-text marks take the new accent.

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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Scroll area for content
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # Content widget
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        scroll_area.setWidget(self.content_widget)
        layout.addWidget(scroll_area)

        # Show empty state initially
        self.show_empty()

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

        Args:
            layout: Layout.

        """
        if not layout:
            layout = self.content_layout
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

    def surface_form(self, token: "Token") -> None:
        """
        Display the surface form of the token.  This is the word plus
        annotations as superscript and subscript.

        Args:
            token: "Token" to display

        """
        annotation = cast("Annotation", token.annotation)
        if annotation is None:
            return
        gender_str = ""
        context_str = ""
        if annotation is not None:
            pos_str = annotation.format_pos(annotation)
            gender_str = annotation.format_gender(annotation)
            context_str = annotation.format_context(annotation)
        script = self.script_style()
        token_text = ""
        if pos_str:
            token_text += f"<sup style='{script}'>{pos_str}</sup>"
        if gender_str:
            token_text += f"<sub style='{script}'>{gender_str}</sub>"
        token_text += f"{token.surface}"
        if context_str:
            token_text += f"<sub style='{script}'>{context_str}</sub>"
        token_label = QLabel(token_text, self.content_widget)
        token_label.setFont(self.TOKEN_FONT)
        token_label.setWordWrap(True)
        self.content_layout.addWidget(token_label)
        self.content_layout.addSpacing(30)

    def line_label(self, sentence: "Sentence") -> None:
        """
        Display the line label for the given sentence.  The line label is
        displayed on its own line, and is used to identify the paragraph and
        sentence line of text in the source text.

        Example: [1] ¶:1 S:1

        Args:
            sentence: Sentence to display given sentence.

        """
        number_label = QLabel(
            (
                f"[{sentence.display_order}] "
                f"¶:{sentence.paragraph.order if sentence.paragraph else 0} "
                f"{sentence.reference_label}"
            ),
            self.content_widget,
        )
        number_label.setFont(self.LINE_LABEL_FONT)
        number_label.setProperty("role", "label")
        self.content_layout.addWidget(number_label)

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
            value_widget.setProperty("role", "value")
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
        Display the root-word definition field.

        Args:
            annotation: Annotation to display

        """
        # Root-word definition label

        mod_e_label = QLabel("Definition of root word:", self.content_widget)
        mod_e_label.setWordWrap(True)
        mod_e_label.setFont(ui_font(14, bold=True))
        if not annotation.modern_english_meaning:
            mod_e_label.setProperty("role", "muted")
            container = QHBoxLayout()
            container.setContentsMargins(0, 0, 0, 0)
            container.addWidget(mod_e_label)
            container.addSpacing(30)
            mod_e_value_label = QLabel("?", self.content_widget)
            container.addWidget(mod_e_value_label)
            self.content_layout.addLayout(container)
            return
        mod_e_label.setProperty("role", "label")
        self.content_layout.addWidget(mod_e_label)

        # Root-word definition value
        mod_e_value_text = annotation.modern_english_meaning or "?"
        mod_e_value_label = QLabel(mod_e_value_text, self.content_widget)
        mod_e_value_label.setWordWrap(True)
        self.content_layout.addWidget(mod_e_value_label)
        if not annotation.modern_english_meaning:
            mod_e_value_label.setProperty("role", "muted")
            mod_e_value_label.setFont(_font(italic=True))
        else:
            mod_e_value_label.setProperty("role", "note")
            mod_e_value_label.setSizePolicy(
                mod_e_value_label.sizePolicy().horizontalPolicy(),
                mod_e_value_label.sizePolicy().verticalPolicy(),
            )
            # No setMaximumWidth() clamp here: it used to snapshot the
            # sidebar's width at render time (`parentWidget().width()`),
            # which was correct under the old fixed-width sidebar but goes
            # stale the moment the dock (see main_window.py) makes the
            # sidebar resizable -- widening it left the label clamped
            # narrow, and narrowing it could leave the label's maximum
            # wider than its container. Word wrap plus the layout is enough
            # to keep this label sized to its container.
            mod_e_value_label.setMinimumWidth(0)
            mod_e_value_label.setMaximumHeight(16777215)

    def sense(self, annotation: "Annotation") -> None:
        """
        Display the contextual sense field.

        Args:
            annotation: Annotation to display

        """
        sense_label = QLabel("Sense in this instance:", self.content_widget)
        sense_label.setWordWrap(True)
        sense_label.setFont(ui_font(14, bold=True))
        if not annotation.sense:
            sense_label.setProperty("role", "muted")
            container = QHBoxLayout()
            container.setContentsMargins(0, 0, 0, 0)
            container.addWidget(sense_label)
            container.addSpacing(30)
            sense_value_label = QLabel("?", self.content_widget)
            container.addWidget(sense_value_label)
            self.content_layout.addLayout(container)
            return
        sense_label.setProperty("role", "label")
        self.content_layout.addWidget(sense_label)

        sense_value_text = annotation.sense or "?"
        sense_value_label = QLabel(sense_value_text, self.content_widget)
        sense_value_label.setWordWrap(True)
        self.content_layout.addWidget(sense_value_label)
        if not annotation.sense:
            sense_value_label.setProperty("role", "muted")
            sense_value_label.setFont(_font(italic=True))
        else:
            sense_value_label.setProperty("role", "note")
            sense_value_label.setSizePolicy(
                sense_value_label.sizePolicy().horizontalPolicy(),
                sense_value_label.sizePolicy().verticalPolicy(),
            )
            # See the matching comment in mod_e_meaning() above: no
            # setMaximumWidth() clamp here, since it snapshotted the
            # sidebar's width at render time and goes stale now that the
            # sidebar is resizable as a dock. Word wrap plus the
            # layout keeps this label sized to its container.
            sense_value_label.setMinimumWidth(0)
            sense_value_label.setMaximumHeight(16777215)

    def confidence(self, annotation: "Annotation") -> None:
        """
        Display the confidence field.

        Args:
            annotation: Annotation to display

        """
        # Confidence Value
        confidence_value = (
            f"{annotation.confidence}%" if annotation.confidence is not None else "?"
        )
        self.field_renderer.format_field(
            "Confidence", confidence_value, parent_layout=self.content_layout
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

        self.line_label(sentence)
        self.rule()
        self.surface_form(token)
        self.rule()
        self.content_layout.addSpacing(10)
        try:
            self.part_of_speech(annotation)
        except NoAnnotationAvailable:
            return
        self.root(annotation)
        self.confidence(annotation)
        self.content_layout.addSpacing(30)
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

        self.line_label(sentence)
        self.rule()

        # Idiom surface form (all tokens in the idiom)
        tokens, _ = sentence.sorted_tokens
        idiom_tokens = [
            t
            for t in tokens
            if idiom.start_token.order_index
            <= t.order_index
            <= idiom.end_token.order_index
        ]
        surface = " ".join(t.surface for t in idiom_tokens)

        # Similar to surface_form, but for idioms
        pos_str = ""
        gender_str = ""
        context_str = ""
        if annotation is not None:
            pos_str = annotation.format_pos(annotation)
            gender_str = annotation.format_gender(annotation)
            context_str = annotation.format_context(annotation)

        script = self.script_style()
        text = ""
        if pos_str:
            text += f"<sup style='{script}'>{pos_str}</sup>"
        if gender_str:
            text += f"<sub style='{script}'>{gender_str}</sub>"
        text += f"{surface}"
        if context_str:
            text += f"<sub style='{script}'>{context_str}</sub>"

        label = QLabel(text, self.content_widget)
        label.setFont(self.TOKEN_FONT)
        label.setWordWrap(True)
        self.content_layout.addWidget(label)

        self.rule()
        self.content_layout.addSpacing(10)

        if annotation:
            try:
                self.part_of_speech(annotation)
            except NoAnnotationAvailable:
                return
            self.root(annotation)
            self.confidence(annotation)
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
    """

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
