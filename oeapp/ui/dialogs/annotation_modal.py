"""Annotation modal dialog."""

import math
from typing import TYPE_CHECKING, ClassVar, Final, cast

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from oeapp.db import get_runtime_session
from oeapp.models import Annotation, Idiom
from oeapp.models.annotation_preset import AnnotationPreset
from oeapp.services.annotation_preset_service import AnnotationPresetService
from oeapp.ui.annotation_form_state import AnnotationFormState
from oeapp.ui.dialogs.pos_form_system import (
    CLEAR_SENTINEL,
    AdjectiveFields,
    AdverbFields,
    AnnotationPosFormManager,
    ArticleFields,
    ConjunctionFields,
    InterjectionFields,
    NoneFields,
    NounFields,
    NumberFields,
    PartOfSpeechFieldsBase,
    PrepositionFields,
    PronounFields,
    VerbFields,
)
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import oe_word_font
from oeapp.ui.wrapped_line_edit import WrappedLineEdit

if TYPE_CHECKING:
    from oeapp.models.remembered_annotation import RememberedAnnotation
    from oeapp.models.token import Token
    from oeapp.types import PresetPos
    from oeapp.ui.main_window import MainWindow

__all__ = [
    "CLEAR_SENTINEL",
    "AdjectiveFields",
    "AdverbFields",
    "AnnotationModal",
    "AnnotationPosFormManager",
    "ArticleFields",
    "ConjunctionFields",
    "InterjectionFields",
    "NoneFields",
    "NounFields",
    "NumberFields",
    "PartOfSpeechFieldsBase",
    "PrepositionFields",
    "PronounFields",
    "VerbFields",
]


class AnnotationModal(AnnotationLookupsMixin, QDialog):
    """
    Modal dialog for annotating tokens with prompt-based entry.

    Args:
        token: Token to annotate (exclusive with idiom)
        idiom: Idiom to annotate (exclusive with token)
        annotation: Existing annotation (if any)
        parent: Parent widget

    """

    # -------------------------------------------------------------------------
    # Signals
    # -------------------------------------------------------------------------

    #: Signal emitted when annotation is applied
    annotation_applied = Signal(object)

    # -------------------------------------------------------------------------
    # Constants
    # -------------------------------------------------------------------------

    #: Size the dialog asks for before the screen caps it.
    DIALOG_PREFERRED: Final[QSize] = QSize(560, 760)
    #: Widest the dialog may ever be, however wide the screen.
    DIALOG_CEILING_WIDTH: Final[int] = 820
    #: Object name of the Grammar, Meaning and Review headings (``default.qss``).
    SECTION_HEADING: Final[str] = "section_heading"
    #: Space between two sections of the scrolling body.
    SECTION_SPACING: Final[int] = 12
    #: Inset between the body's edge and its text, also applied to the title
    #: and the footer so every text line keeps one shared left edge.
    CONTENT_PADDING: Final[int] = 12
    #: Part-of-speech codes presets can be saved for (the preset dialog's).
    PRESET_POS_CODES: Final[tuple[str, ...]] = ("N", "V", "A", "R", "D")
    #: Text of the button that pops up the preset menu.
    APPLY_PRESET_TEXT: Final[str] = "Apply preset ▾"
    #: Text of the preset menu's last entry.
    MANAGE_PRESETS_TEXT: Final[str] = "Manage presets…"

    # -------------------------------------------------------------------------
    # Class-level state
    # -------------------------------------------------------------------------

    #: Class-level state to remember last used values per POS type
    _last_values: ClassVar[dict[str, dict[str, int]]] = {}

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        token: "Token | None" = None,
        idiom: Idiom | None = None,
        remembered_annotation: "RememberedAnnotation | None" = None,
        annotation: Annotation | None = None,
        parent: QWidget | None = None,
        main_window: "MainWindow | None" = None,
    ) -> None:
        """
        Initialize annotation modal.

        Args:
            token: Token to annotate (exclusive with idiom)
            idiom: Idiom to annotate (exclusive with token)
            remembered_annotation: Remembered annotation to edit (exclusive with
                token and idiom)

        Keyword Args:
            annotation: Existing annotation (if any)
            parent: Parent widget
            main_window: Main window used as preset-management dialog parent

        """
        # We need this here to avoid circular import
        from oeapp.ui.shortcuts import AnnotationModalShortcuts  # noqa: PLC0415

        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        #: Token.
        self.token = token
        #: Idiom.
        self.idiom = idiom
        #: Remembered annotation.
        self.remembered_annotation = remembered_annotation
        self.main_window = main_window  #: Main window for preset-management parenting
        if (
            self.main_window is None
            and parent is not None
            and hasattr(parent, "main_window")
        ):
            self.main_window = parent.main_window  #: Inherited from parent widget
        #: Annotation.
        self.annotation: Annotation | RememberedAnnotation

        if self.remembered_annotation is not None:
            #: Annotation.
            self.annotation = self.remembered_annotation
        elif self.token:
            self._init_token_annotation(annotation)
        elif self.idiom:
            self._init_idiom_annotation(annotation)
        else:
            msg = "Neither token nor idiom was provided"
            raise ValueError(msg)

        #: Preset service.
        self.preset_service = AnnotationPresetService()
        self.build()
        #: Part of speech manager.
        self.part_of_speech_manager = AnnotationPosFormManager(
            cast("QVBoxLayout", self.fields_group.layout()), self.fields_group
        )
        self._align_label_columns()
        AnnotationModalShortcuts(self).execute()
        self.load()

    def _init_token_annotation(self, annotation: Annotation | None) -> None:
        """
        Initialize annotation for a single token.  If we've been called,
        :attr:`token` is already set.

        Args:
            annotation: Existing annotation (if any)

        """
        # Put an assert here to help with debugging when we call this
        # method without setting :attr:`token` first.
        assert self.token is not None, (  # noqa: S101
            "_init_token_annotation called without self.token being set"
        )
        token = cast("Token", self.token)
        if annotation is not None:
            self.annotation = annotation
        elif token.annotation:
            self.annotation = token.annotation
        else:
            self.annotation = Annotation(token_id=cast("int", token.id))

    def _init_idiom_annotation(self, annotation: Annotation | None) -> None:
        """
        Initialize annotation for an idiom.  If we've been called,
        :attr:`idiom` is already set.

        Args:
            annotation: Existing annotation (if any)

        """
        # Put an assert here to help with debugging when we call this
        # method without setting :attr:`idiom` first.
        assert self.idiom is not None, (  # noqa: S101
            "_init_idiom_annotation called without self.idiom being set"
        )
        idiom = cast("Idiom", self.idiom)
        if annotation is not None:
            self.annotation = annotation
        elif idiom.annotation:
            self.annotation = idiom.annotation
        else:
            self.annotation = Annotation(idiom_id=cast("int", idiom.id))

        # Link back for creation if needed
        cast("Annotation", self.annotation).idiom = idiom

    @property
    def title_text(self) -> str:
        """
        Get the title text for the dialog.

        Returns:
            The computed value.

        """
        if self.remembered_annotation is not None:
            return self.remembered_annotation.token_text
        return self.token.surface if self.token else "Idiom"

    def build(self):
        """
        Set up the UI layout.

        The header (the token or idiom) is pinned above
        and the footer buttons below; the Grammar, Meaning and Review sections
        sit between them in :attr:`body_scroll`, which scrolls instead of
        letting the dialog grow past the screen.

        Side Effects:
            Sets the window title, builds every widget, and sizes the dialog
            to fit the screen it is on.

        """
        title = "Remember Annotation" if self.remembered_annotation else "Annotate"
        self.setWindowTitle(f"{title}: {self.title_text}")
        self.setModal(True)

        layout = QVBoxLayout(self)
        self.build_header(layout)
        layout.addSpacing(10)
        layout.addWidget(self.build_body_scroll(), 1)
        self.build_action_buttons(layout)

        fit = ScreenFit.for_widget(self)
        self.resize(
            fit.dialog_size(
                self.DIALOG_PREFERRED, ceiling_width=self.DIALOG_CEILING_WIDTH
            )
        )
        self.setMinimumSize(fit.bound_minimum(self.minimumSizeHint()))

    def build_header(self, layout: QVBoxLayout) -> None:
        """
        Set up the header area with token/idiom info.

        A remembered annotation has no token or idiom here, so its header is
        empty; the window title carries the word.

        This is where :attr:`status_text` is set up.

        Args:
            layout: Layout to add the header to

        """
        if self.token:
            self.build_token_header(layout)
        elif self.idiom:
            self.build_idiom_header(layout)

        #: One-line summary (part of speech, gender, number) for the failure
        #: warning; not shown in the dialog, which has the dropdown for it.
        self.status_text = "POS: Not set"

    @staticmethod
    def _align_ink(label: QLabel, padding: int = 0) -> None:
        """
        Pull a big title left by its first glyph's side bearing.

        A large word has a visible gap between its box and its first stroke;
        shifting the text by that gap puts the stroke, not the box, on the same
        left edge as the form labels below. (A layout cannot do this: it clamps
        negative margins to zero, a label's contents margins do not.)

        Args:
            label: The title label, whose font and text are already set.
            padding: Inset to keep from the left and right edges.

        Side Effects:
            Sets the left and right contents margins on ``label``.

        """
        bearing = QFontMetricsF(label.font()).leftBearing(label.text()[:1] or " ")
        label.setContentsMargins(padding - max(math.floor(bearing), 0), 0, padding, 0)

    def build_token_header(self, layout: QVBoxLayout) -> None:
        """
        Set up the token header.

        Args:
            layout: Layout to add the header to

        """
        assert self.token is not None, (  # noqa: S101
            "build_token_header called without self.token being set"
        )
        header_label = QLabel(self.token.surface, self)
        header_label.setObjectName("annotate_token")
        header_label.setTextFormat(Qt.TextFormat.PlainText)
        header_label.setFont(oe_word_font())
        header_label.setAccessibleName(f"Token {self.token.surface}")
        self._align_ink(header_label, self.CONTENT_PADDING)
        layout.addWidget(header_label)

    def build_idiom_header(self, layout: QVBoxLayout) -> None:
        """
        Set up the idiom header with clickable tokens.

        Args:
            layout: Layout to add the header to

        """
        idiom = cast("Idiom", self.idiom)
        header_label = QLabel("Idiom: ", self)
        header_label.setFont(oe_word_font())

        tokens_layout = QHBoxLayout()
        self._align_ink(header_label, self.CONTENT_PADDING)
        tokens_layout.addWidget(header_label)

        # Get all tokens in idiom
        start_order = idiom.start_token.order_index
        end_order = idiom.end_token.order_index

        # We need access to all tokens in the sentence
        # Assuming parent is SentenceCard
        parent = cast("QObject", self.parent())
        if hasattr(parent, "oe_text_edit"):
            for token in parent.oe_text_edit.tokens:
                if start_order <= token.order_index <= end_order:
                    btn = QPushButton(token.surface, self)
                    btn.setFlat(True)
                    btn.setProperty("role", "link")
                    link_font = oe_word_font()
                    link_font.setUnderline(True)
                    btn.setFont(link_font)
                    btn.clicked.connect(
                        lambda _, t=token: self._on_token_link_clicked(t)
                    )
                    tokens_layout.addWidget(btn)

        tokens_layout.addStretch()
        layout.addLayout(tokens_layout)

    def build_body_scroll(self) -> QScrollArea:
        """
        Build the scrolling body holding the Grammar, Meaning and Review sections.

        This is where :attr:`body_scroll` is set up.

        Returns:
            The scroll area, for the caller to place between header and footer.

        """
        body = QWidget(self)
        body_layout = QVBoxLayout(body)
        # Padding inside the body's box; the title and footer use the same
        # inset, so the labels, headings and title still share one left edge.
        pad = self.CONTENT_PADDING
        body_layout.setContentsMargins(pad, pad, pad, pad)
        self.build_grammar_section(body_layout)
        body_layout.addSpacing(self.SECTION_SPACING)
        self.build_meaning_section(body_layout)
        body_layout.addSpacing(self.SECTION_SPACING)
        self.build_review_section(body_layout)
        body_layout.addStretch()

        #: Scroll area holding the sections; the dialog never grows past it.
        self.body_scroll = QScrollArea(self)
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.body_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.body_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.body_scroll.setWidget(body)
        return self.body_scroll

    def _section_heading(self, text: str) -> QLabel:
        """
        Build a section heading label.

        Args:
            text: Heading text.

        Returns:
            A label named :attr:`SECTION_HEADING`, in small bold capitals.

        """
        heading = QLabel(text, self)
        heading.setObjectName(self.SECTION_HEADING)
        # The style sheet's bottom border makes Qt indent the text by half an
        # "x" unless told otherwise; the text must start at the label edge.
        heading.setIndent(0)
        font = QFont(self.font())
        font.setBold(True)
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        heading.setFont(font)
        return heading

    @staticmethod
    def _new_form() -> QFormLayout:
        """
        Build an empty form styled like the grammar forms.

        Returns:
            The configured form.

        """
        form = QFormLayout()
        AnnotationPosFormManager.configure_form(form)
        return form

    def build_grammar_section(self, container: QVBoxLayout) -> None:
        """
        Set up the Grammar section: part of speech, preset and the POS form.

        The per-POS form inside :attr:`fields_group` changes with the selected
        part of speech; :meth:`_on_pos_changed` rebuilds it.

        This is where :attr:`fields_group` is set up.

        Args:
            container: Body layout to add the section to.

        """
        #: Form holding the Part of speech and Preset rows.
        self.grammar_form = self._new_form()
        self.grammar_form.addRow(self._section_heading("Grammar"))
        self.build_pos_combo(self.grammar_form)
        self.build_preset_selection(self.grammar_form)
        container.addLayout(self.grammar_form)

        #: Holder of the part-of-speech form the form manager rebuilds.
        self.fields_group = QWidget(self)
        fields_layout = QVBoxLayout(self.fields_group)
        fields_layout.setContentsMargins(0, 0, 0, 0)
        container.addWidget(self.fields_group)

    def build_pos_combo(self, form: QFormLayout) -> None:
        """
        Set up the POS selection row.

        This method adds the POS selection row to the given form, and
        connects the currentIndexChanged signal to the _on_pos_changed method.

        This is where :attr:`pos_combo` is set up.

        Args:
            form: Form to add the POS selection row to

        """
        self.pos_combo = QComboBox(self)
        self.pos_combo.addItem("")  # Empty option for "no selection"
        self.pos_combo.addItems(
            cast(
                "list[str]",
                [v for v in self.PART_OF_SPEECH_MAP.values() if v is not None],
            ),
        )
        # Set initial selection to empty (index 0) and block signals to prevent
        # _on_pos_changed from firing during initialization
        self.pos_combo.blockSignals(True)  # noqa: FBT003
        self.pos_combo.setCurrentIndex(0)  # Empty selection
        self.pos_combo.blockSignals(False)  # noqa: FBT003
        self.pos_combo.currentIndexChanged.connect(self._on_pos_changed)
        form.addRow("Part of speech", self.pos_combo)

    def build_preset_selection(self, form: QFormLayout) -> None:
        """
        Set up the Preset row: the "Apply preset" menu button.

        The button pops up :attr:`preset_menu`, which
        :meth:`_update_preset_menu` fills with the presets for the chosen part
        of speech and a "Manage presets…" entry. The button starts disabled:
        no part of speech is chosen yet.

        This is where :attr:`apply_preset_button` and :attr:`preset_menu` are
        set up.

        Args:
            form: Form to add the preset row to

        """
        #: Menu of the presets for the chosen part of speech, then
        #: "Manage presets…".
        self.preset_menu = QMenu(self)
        #: Button that pops up :attr:`preset_menu`.
        self.apply_preset_button = QToolButton(self)
        self.apply_preset_button.setObjectName("apply_preset_button")
        self.apply_preset_button.setText(self.APPLY_PRESET_TEXT)
        self.apply_preset_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.apply_preset_button.setMenu(self.preset_menu)
        self.apply_preset_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.apply_preset_button.setEnabled(False)
        layout = QHBoxLayout()
        layout.addWidget(self.apply_preset_button)
        layout.addStretch()
        form.addRow("Preset", layout)

    def build_meaning_section(self, container: QVBoxLayout) -> None:
        """
        Set up the Meaning section: root, root definition and sense.

        This is where :attr:`meaning_form` is set up.

        Args:
            container: Body layout to add the section to.

        """
        #: Form holding the Root, Root definition and Sense rows.
        self.meaning_form = self._new_form()
        self.meaning_form.addRow(self._section_heading("Meaning"))
        self.build_root_edit(self.meaning_form)
        self.build_modern_english_edit(self.meaning_form)
        self.build_sense_edit(self.meaning_form)
        container.addLayout(self.meaning_form)

    def build_review_section(self, container: QVBoxLayout) -> None:
        """
        Set up the Review section: confidence and the TODO toggle.

        Args:
            container: Body layout to add the section to.

        """
        #: Form holding the Confidence and TODO rows.
        self.review_form = self._new_form()
        self.review_form.addRow(self._section_heading("Review"))
        self.build_confidence_slider(self.review_form)
        self.build_todo_check(self.review_form)
        container.addLayout(self.review_form)

    def build_confidence_slider(self, form: QFormLayout) -> None:
        """
        Set up the confidence slider.

        This is where :attr:`confidence_slider` and :attr:`confidence_label` are set up.

        Args:
            form: Form to add the confidence row to

        """
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        self.confidence_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.confidence_slider.setRange(0, 100)
        self.confidence_slider.setValue(100)
        self.confidence_label = QLabel("100%", self)
        self.confidence_slider.valueChanged.connect(
            lambda v: self.confidence_label.setText(f"{v}%")
        )
        if self.remembered_annotation is not None:
            self.confidence_slider.setEnabled(False)
            self.confidence_label.setEnabled(False)
        layout.addWidget(self.confidence_slider, 1)
        layout.addWidget(self.confidence_label)
        # A widget row, like every other row: the QLayout overload left the
        # label and the nested layout without a parent widget.
        form.addRow(QLabel("Confidence", self), row)

    def build_todo_check(self, form: QFormLayout) -> None:
        """
        Set up the TODO check box.

        Args:
            form: Form to add the TODO check box to

        """
        self.todo_check = QCheckBox("TODO (needs review)", self)
        if self.remembered_annotation is not None:
            self.todo_check.setEnabled(False)
        form.addRow("", self.todo_check)

    def build_modern_english_edit(self, form: QFormLayout) -> None:
        """
        Set up the root-word definition edit.

        This is where :attr:`modern_english_edit` is set up.

        Args:
            form: Form to add the definition row to

        """
        self.modern_english_edit = WrappedLineEdit(self)
        self.modern_english_edit.setPlaceholderText("e.g., time, season")
        form.addRow("Root definition", self.modern_english_edit)

    def build_sense_edit(self, form: QFormLayout) -> None:
        """
        Set up the contextual sense edit.

        This is where :attr:`sense_edit` is set up.

        Args:
            form: Form to add the contextual sense row to

        """
        self.sense_edit = QLineEdit(self)
        self.sense_edit.setPlaceholderText("e.g., ruler in this passage")
        if self.remembered_annotation is not None:
            self.sense_edit.setEnabled(False)
            self.sense_edit.setPlaceholderText(
                "Sense is not stored for remembered annotations"
            )
        form.addRow("Sense in this instance", self.sense_edit)

    def build_root_edit(self, form: QFormLayout) -> None:
        """
        Set up the root edit.

        This is where :attr:`root_edit` is set up.

        Args:
            form: Form to add the root row to

        """
        self.root_edit = QLineEdit(self)
        self.root_edit.setPlaceholderText("e.g., bēon, hēof")
        form.addRow("Root", self.root_edit)

    def build_action_buttons(self, container: QVBoxLayout) -> None:
        """
        Set up the footer buttons, pinned below the scrolling body.

        This is where :attr:`footer_layout`, :attr:`clear_button`,
        :attr:`save_as_preset_button`, :attr:`cancel_button`, and
        :attr:`apply_button` are set up.

        Args:
            container: Container layout to add the footer to

        """
        #: Footer row: Clear all, Save as preset, stretch, Cancel, Apply.
        self.footer_layout = QHBoxLayout()
        self.footer_layout.setContentsMargins(
            self.CONTENT_PADDING, 0, self.CONTENT_PADDING, 0
        )
        self.clear_button = QPushButton("Clear all", self)
        self.clear_button.setProperty("variant", "danger-text")
        self.clear_button.clicked.connect(self._clear_all)
        self.footer_layout.addWidget(self.clear_button)

        self.save_as_preset_button = QPushButton("Save as preset", self)
        self.save_as_preset_button.setEnabled(False)
        self.save_as_preset_button.clicked.connect(self._on_save_as_preset)
        self.footer_layout.addWidget(self.save_as_preset_button)

        self.footer_layout.addStretch()

        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.setProperty("variant", "secondary")
        self.cancel_button.clicked.connect(self.reject)
        self.footer_layout.addWidget(self.cancel_button)

        self.apply_button = QPushButton("Apply", self)
        self.apply_button.setProperty("variant", "primary")
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self.save)
        self.footer_layout.addWidget(self.apply_button)

        container.addLayout(self.footer_layout)

    def _label_column_width(self) -> int:
        """
        Measure the one label column width every form of the dialog shares.

        Returns:
            The widest of :attr:`AnnotationPosFormManager.LABEL_COLUMN_WIDTH`,
            the dialog's own form labels and every part-of-speech field label,
            measured in the dialog's font.

        """
        texts = AnnotationPosFormManager.catalog_labels()
        for form in (self.grammar_form, self.meaning_form, self.review_form):
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if item is not None and isinstance(item.widget(), QLabel):
                    texts.append(cast("QLabel", item.widget()).text())
        # Unparented: a child of the dialog stays a visible stray label at the
        # top-left corner until its deferred delete runs.
        probe = QLabel()
        probe.setFont(self.font())
        widths = [AnnotationPosFormManager.LABEL_COLUMN_WIDTH]
        for text in texts:
            probe.setText(text)
            widths.append(probe.sizeHint().width())
        probe.deleteLater()
        return max(widths)

    def _align_label_columns(self) -> None:
        """
        Give every form the same label column so all fields share one left edge.

        Side Effects:
            Sets the minimum width of every label in the Grammar, Meaning and
            Review forms, and the width the form manager gives each new
            part-of-speech form.

        """
        width = self._label_column_width()
        for form in (self.grammar_form, self.meaning_form, self.review_form):
            AnnotationPosFormManager.pin_label_widths(form, width=width)
        self.part_of_speech_manager.label_width = width

    def _chain_grammar_tab_order(self) -> None:
        """
        Put the part-of-speech fields in the tab order where they appear.

        The fields are rebuilt on every part-of-speech change, after the
        footer exists, so Qt would otherwise tab to them last.

        Side Effects:
            Moves the part-of-speech combos between the "Apply preset" button
            and :attr:`root_edit` in the focus chain.

        """
        current = self.part_of_speech_manager.current
        previous: QWidget = self.apply_preset_button
        for combo in current.fields.values() if current is not None else ():
            QWidget.setTabOrder(previous, combo)
            previous = combo
        QWidget.setTabOrder(previous, self.root_edit)

    def _update_status_label(self):
        """
        Update status label with current annotation summary.

        - If the POS is not set, set the status label to "POS: Not set"
        - If the POS is set, add the POS to the summary parts
        - If the gender is set, add the gender to the summary parts
        - If the number is set, add the number to the summary parts
        - Join the summary parts with a comma and space
        - Set the status label to the summary
        """
        pos_text = self.pos_combo.currentText()
        if not pos_text:
            self.status_text = "POS: Not set"
            return
        summary_parts = [pos_text]
        values = self.part_of_speech_manager.extract_values()

        # Check for gender
        gender = values.get("gender")
        if gender:
            summary_parts.append(self.GENDER_MAP.get(gender, gender))

        # Check for number (could be 'number' or 'pronoun_number')
        number = values.get("number") or values.get("pronoun_number")
        if number:
            # Try PRONOUN_NUMBER_MAP first as it's more inclusive (has Dual)
            num_text = self.PRONOUN_NUMBER_MAP.get(number) or self.NUMBER_MAP.get(
                number
            )
            if num_text:
                summary_parts.append(num_text)
            else:
                summary_parts.append(number)

        parts = ", ".join(summary_parts)
        self.status_text = f"POS: {parts}"

    def summary_text(self) -> str:
        """
        Summarize what the user entered, for the warning if saving fails.

        Returns:
            The status line (part of speech, gender, number) and each filled
            text field, one per line.

        """
        self._update_status_label()
        lines = [self.status_text]
        for label, value in (
            ("Root definition", self.modern_english_edit.toPlainText()),
            ("Sense in this instance", self.sense_edit.text()),
            ("Root", self.root_edit.text()),
        ):
            if value.strip():
                lines.append(f"{label}: {value.strip()}")
        return "\n".join(lines)

    # -------------------------------------------------------------------------
    # Annotation related methods
    # -------------------------------------------------------------------------

    def load(self) -> None:
        """
        Load existing annotation values into the form.

        If there is a POS set on the annotation, then:

            - Build the Part of Speech form for the annotation's POS
            - Load the last used values for the POS
            - Load the preset dropdown
            - Load the annotation into the Part of Speech form
            - Load metadata

        Otherwise, set the POS combo to empty/None (index 0), clear
        the Part of Speech form, and clear the metadata.
        """
        form_state = AnnotationFormState.from_annotation(
            self.annotation,
            remembered=self.remembered_annotation is not None,
        )
        if not form_state.pos:
            # No annotation exists, ensure POS combo is set to empty/None (index 0)
            # Block signals temporarily to prevent _on_pos_changed from firing
            self.pos_combo.blockSignals(True)  # noqa: FBT003
            self.pos_combo.setCurrentIndex(0)  # Empty selection
            self.pos_combo.blockSignals(False)  # noqa: FBT003
            return

        # Set POS
        # Note: Index 0 is empty string, so POS options start at index 1
        pos_index = 0
        pos_text = self.PART_OF_SPEECH_MAP.get(form_state.pos)
        if pos_text:
            pos_index = self.pos_combo.findText(pos_text)

        # Block signals temporarily to prevent double-triggering
        self.pos_combo.blockSignals(True)  # noqa: FBT003
        self.pos_combo.setCurrentIndex(max(0, pos_index))
        self.pos_combo.blockSignals(False)  # noqa: FBT003

        # Trigger field creation
        self._on_pos_changed()

        self.part_of_speech_manager.load_from_annotation(
            cast("Annotation", self.annotation)
        )
        form_state.apply_metadata_to_modal(self)

    def save(self) -> None:
        """
        Save the annotation.

        - Get the current POS
        - If the POS is empty, set the annotation's POS to None
        - Otherwise, get the POS code from the POS combo box
        - Save the current values for future use
        - Update the annotation with the values from the Part of Speech form
        - Extract metadata
        - Save the annotation
        """
        form_state = AnnotationFormState.from_modal(self)

        # Save current values for future use
        if form_state.pos:
            self._last_values[form_state.pos] = (
                self.part_of_speech_manager.extract_indices()
            )
        # Update the annotation with the values from the Part of Speech form
        self.part_of_speech_manager.update_annotation(
            cast("Annotation", self.annotation)
        )
        form_state.apply_to(self.annotation)

        self.annotation_applied.emit(self.annotation)
        self.accept()

    # -------------------------------------------------------------------------
    # Preset menu methods
    # -------------------------------------------------------------------------

    def _chosen_pos(self) -> str | None:
        """
        Return the code of the chosen part of speech.

        Returns:
            The part-of-speech code, or ``None`` when none is chosen.

        """
        return self.PART_OF_SPEECH_REVERSE_MAP.get(self.pos_combo.currentText())

    def _update_preset_menu(self) -> None:
        """
        Rebuild :attr:`preset_menu` for the chosen part of speech.

        The menu lists the presets saved for the chosen part of speech only,
        then a separator and "Manage presets…", which is always last. The
        button is disabled with no part of speech chosen, in Remember mode,
        and when the presets cannot be read from the database.

        Side Effects:
            Clears and refills :attr:`preset_menu` and enables or disables
            :attr:`apply_preset_button`.

        """
        self.preset_menu.clear()
        pos = self._chosen_pos()
        if not pos or self.remembered_annotation is not None:
            self.apply_preset_button.setEnabled(False)
            return
        presets: list[AnnotationPreset] = []
        if pos in self.PRESET_POS_CODES:
            try:
                presets = self.preset_service.get_presets_for_pos(pos)
            except SQLAlchemyError:
                self.apply_preset_button.setEnabled(False)
                return
        for preset in presets:
            action = self.preset_menu.addAction(preset.name)
            preset_id = cast("int", preset.id)
            action.triggered.connect(
                lambda _checked=False, pid=preset_id: self._apply_preset_id(pid)
            )
        self.preset_menu.addSeparator()
        manage = self.preset_menu.addAction(self.MANAGE_PRESETS_TEXT)
        manage.triggered.connect(self._on_manage_presets)
        self.apply_preset_button.setEnabled(True)

    # -------------------------------------------------------------------------
    # Event handlers
    # -------------------------------------------------------------------------

    def _apply_preset_id(self, preset_id: int) -> None:
        """
        Apply the preset with id ``preset_id`` to the part-of-speech form.

        Called when a preset is chosen from :attr:`preset_menu`. Does nothing
        when the preset no longer exists.

        Side Effects:
            Loads the preset's values into the part-of-speech form and updates
            the status label.

        Args:
            preset_id: Id of the preset to apply.

        """
        session = get_runtime_session()
        preset = AnnotationPreset.get(preset_id, session=session)
        if not preset:
            return
        self.part_of_speech_manager.load_from_preset(preset)
        self._update_status_label()

    def _on_manage_presets(self) -> None:
        """
        Open the preset management dialog, then rebuild the preset menu.

        Called from the "Manage presets…" entry of :attr:`preset_menu`. Opens
        the same dialog as Tools > "POS Presets…", parented on the main window
        when there is one.

        Side Effects:
            Runs the preset management dialog modally and rebuilds
            :attr:`preset_menu`.

        """
        # We need these imports here to avoid circular imports
        from oeapp.ui.dialogs.annotation_preset_management import (  # noqa: PLC0415
            AnnotationPresetManagementDialog,
        )

        parent = self.main_window if self.main_window is not None else self
        dialog = AnnotationPresetManagementDialog(parent=parent)
        dialog.exec()
        self._update_preset_menu()

    def _on_token_link_clicked(self, token: "Token") -> None:
        """
        Signal callback for the ``clicked`` signal on the "Open Token Modal" button.

        Handle clicking a token link in an idiom modal.

        Args:
            token: Token to open the annotation modal for

        """
        # Close current modal and open a new one for the token
        self.accept()
        controller = getattr(self.parent(), "controller", None)
        if controller is not None:
            controller.open_token_modal(token)

    def _select_pos_by_key(self, pos_key: str):
        """
        Signal callback for the keyboard shortcut for the POS key.

        Select POS by keyboard shortcut.  This is an event handler for the
        keyboard shortcuts.

        Args:
            pos_key: POS key (N, V, A, R, D, B, C, E, I)

        """
        pos_text = self.PART_OF_SPEECH_MAP.get(pos_key)  # type: ignore[attr-defined]
        if pos_text:
            index = self.pos_combo.findText(pos_text)
            if index >= 0:
                self.pos_combo.setCurrentIndex(index)
                # _on_pos_changed will be triggered by setCurrentIndex

    def _on_pos_changed(self) -> None:
        """
        Signal callback for the ``currentIndexChanged`` signal on the POS combo box.

        Handle POS selection change.

        - Get the current POS
        - Update the Save as Preset button state based on the POS
        - Build the Part of Speech form for the new POS
        - Load the last used values for the new POS
        - Update the status label based on the new POS
        - Rebuild the preset menu for the new POS
        """
        pos = self._chosen_pos()

        # Update Save as Preset button state
        self.save_as_preset_button.setEnabled(
            self.remembered_annotation is None and pos in self.PRESET_POS_CODES
        )

        # Build the Part of Speech form
        self.part_of_speech_manager.select(pos)
        self._chain_grammar_tab_order()
        # Load the last used values for the new POS
        if pos in self._last_values:
            self.part_of_speech_manager.load_from_indices(self._last_values[pos])

        self._update_status_label()
        self._update_preset_menu()

    def _on_save_as_preset(self) -> None:
        """
        Signal callback for the ``clicked`` signal on the "Save as preset" button.

        Open preset management dialog in save mode with current form values
        preloaded.
        """
        # We need these imports here to avoid circular imports
        from oeapp.ui.dialogs.annotation_preset_management import (  # noqa: PLC0415
            AnnotationPresetManagementDialog,
        )

        pos = self._chosen_pos()
        if not pos or pos not in self.PRESET_POS_CODES:
            return

        field_values = self.part_of_speech_manager.extract_values()
        preset_parent = self.main_window if self.main_window is not None else self

        try:
            dialog = AnnotationPresetManagementDialog(
                save_mode=True,
                initial_pos=cast("PresetPos", pos),
                initial_field_values=field_values,
                parent=preset_parent,
            )
            dialog.exec()
            # Refresh the preset menu after the dialog closes
            self._update_preset_menu()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(
                self,
                "Error",
                f"Failed to open preset management dialog: {e}",
            )

    def showEvent(self, event) -> None:  # noqa: N802
        """
        Override showEvent to refresh the preset menu when dialog is shown.

        Args:
            event: Event.

        """
        super().showEvent(event)
        # Use QTimer.singleShot to ensure the dialog is fully shown and session
        # is available
        QTimer.singleShot(0, self._update_preset_menu)

    def _clear_all(self) -> None:
        """
        Signal callback for the ``clicked`` signal on the "Clear all" button.

        Clear all fields.

        - Set the POS combo box to index 0 (empty/None selection)
        - Clear the Part of Speech form
        - Clear the metadata fields:

            - Confidence slider to 100
            - Todo check to False
            - Modern English edit to empty string
            - Sense edit to empty string
            - Root edit to empty string
        """
        # Set to index 0 (empty/None selection)
        self.pos_combo.setCurrentIndex(0)
        # Clear the Part of Speech form
        self.part_of_speech_manager.reset()
        AnnotationFormState.cleared(
            remembered=self.remembered_annotation is not None,
        ).apply_metadata_to_modal(self)
