import itertools
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import (
    QFont,
    QKeySequence,
    QShortcut,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.ui.change_failure import dialog_not_saved_text
from oeapp.ui.line_height import apply_line_height
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import OE_FAMILY, set_style_property

if TYPE_CHECKING:
    from oeapp.ui.main_window import MainWindow

#: Fixed floor for the dialog's minimum width (ADR 0035 D2).
MIN_WIDTH: Final[int] = 540

#: A line break or tab with the blanks around it (see :func:`single_line`).
_LINE_BREAK: Final[re.Pattern[str]] = re.compile(r"\s*[\r\n\t]\s*")


def single_line(text: str) -> str:
    """
    Turn text into one trimmed line.

    Each line break or tab, with the blanks around it, becomes one space.

    Args:
        text: Text that may hold line breaks or tabs.

    Returns:
        The text on one line, stripped at both ends.

    """
    return _LINE_BREAK.sub(" ", text).strip()


class _AfterShow(QObject):
    """
    Run a callback once, after the watched widget is first shown.

    Qt selects the whole text of a line edit that gets focus as the dialog
    opens; the callback runs on the next event-loop turn, after that.  Later
    shows (restore after minimise, re-show) are ignored, so they never move
    the caret or drop a selection the user made.

    Args:
        widget: The widget to watch.
        callback: Called once, after the first show.

    """

    def __init__(self, widget: QWidget, callback: Callable[[], None]) -> None:
        """
        Install the filter on ``widget``.

        Args:
            widget: The widget to watch.
            callback: Called once, after the first show.

        """
        super().__init__(widget)
        #: Called once, after the first show.
        self._callback = callback
        widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """
        Schedule the callback on the first show, then stop watching.

        Args:
            watched: The watched object.
            event: The event.

        Side Effects:
            On the first show, removes this filter from ``watched``.

        Returns:
            False, so the event is handled as usual.

        """
        if event.type() == QEvent.Type.Show:
            watched.removeEventFilter(self)
            # The filter is a child of the widget: a destroyed widget
            # cancels the pending call instead of running it.
            QTimer.singleShot(0, self, self._callback)
        return super().eventFilter(watched, event)


class EditProjectDialog:
    """
    Edit project dialog. This gets opened when the user clicks the "Edit Project..."
    menu item from the Edit menu.

    This dialog allows the user to edit the project title, source, translator,
    and notes. It follows the Scriptorium design (ADR 0035): a heading, four
    label-above fields, a Notes field that takes the spare height, and a footer
    with Cancel and Save.

    Args:
        main_window: Main window instance
        project: Project instance to edit

    """

    #: Dialog width
    DIALOG_WIDTH: Final[int] = 640
    #: Dialog height
    DIALOG_HEIGHT: Final[int] = 640
    #: Height of the one-line fields and the footer buttons.
    CONTROL_HEIGHT: Final[int] = 36
    #: Lines of text the Source field shows without scrolling.
    SOURCE_LINES: Final[int] = 3
    #: Vertical padding of the Source field (from the QSS block).
    SOURCE_PADDING: Final[int] = 9
    #: Border width of a field (from the QSS block).
    FIELD_BORDER: Final[int] = 1
    #: Line height of Source, as a multiple of the font height.
    SOURCE_LINE_HEIGHT: Final[float] = 1.5
    #: Line height of Notes, as a multiple of the font height.
    NOTES_LINE_HEIGHT: Final[float] = 1.55
    #: Gap between a label and its field.
    LABEL_GAP: Final[int] = 6
    #: Help text shown under the Source field.
    SOURCE_HELP: Final[str] = (
        "Shown under the title in the full translation and in exported PDFs."
    )

    def __init__(self, main_window: "MainWindow", project: Project) -> None:
        """
        Initialize edit project dialog.

        Args:
            main_window: Main window.
            project: Project.

        """
        #: Main window.
        self.main_window = main_window
        #: Project.
        self.project = project
        #: App context.
        self.app_context = main_window.app_context

    def build(self) -> None:
        """
        Build the edit project dialog.

        The minimum size is set last, once every widget exists.
        """
        fit = self._create_layout()
        self._build_heading()
        self._build_title_block()
        self._build_source_block()
        self._build_translator_block()
        self._build_notes_block()
        self._build_footer()
        self._wire_behaviour()
        hint = QSize(MIN_WIDTH, self.outer.minimumSize().height())
        self.dialog.setMinimumSize(
            fit.bound_minimum(hint).boundedTo(self.dialog.size())
        )

    def _wire_behaviour(self) -> None:
        """
        Wire the Save state, Ctrl+Enter, the tab order and the initial focus.

        Side Effects:
            Connects signals, creates two shortcuts on the dialog, gives the
            title field focus and installs a show filter on the dialog.
        """
        self.title_edit.textChanged.connect(self._update_save_state)
        self._update_save_state()
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            shortcut = QShortcut(QKeySequence(keys), self.dialog)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._try_save)
        for button in (self.cancel_button, self.save_button):
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        chain = (
            self.title_edit,
            self.source_edit,
            self.translator_edit,
            self.notes_edit,
            self.cancel_button,
            self.save_button,
        )
        for first, second in itertools.pairwise(chain):
            QWidget.setTabOrder(first, second)
        self.title_edit.setFocus(Qt.FocusReason.OtherFocusReason)
        _AfterShow(self.dialog, self._caret_to_title_end)

    def _caret_to_title_end(self) -> None:
        """Put the title caret at the end with nothing selected."""
        self.title_edit.deselect()
        self.title_edit.setCursorPosition(len(self.title_edit.text()))

    def _update_save_state(self) -> None:
        """Enable Save only while the title holds something other than blanks."""
        self.save_button.setEnabled(bool(self.title_edit.text().strip()))

    def _try_save(self) -> None:
        """Save when Save is enabled; used by the Ctrl+Enter shortcuts."""
        if self.save_button.isEnabled():
            self.save_project()

    def _create_layout(self) -> ScreenFit:
        """
        Create the dialog, size it to the screen and make the layouts.

        Returns:
            The screen fit the dialog was sized with.

        """
        #: The dialog.
        self.dialog = QDialog(self.main_window)
        self.dialog.setObjectName("edit_project_dialog")
        self.dialog.setWindowTitle("Edit Project")
        fit = ScreenFit.for_widget(self.main_window)
        self.dialog.resize(
            fit.default_geometry(self.DIALOG_WIDTH, self.DIALOG_HEIGHT).size()
        )
        #: Outer layout: the body above the footer.
        self.outer = QVBoxLayout(self.dialog)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        #: Body layout holding the heading and the four blocks.
        self.body = QVBoxLayout()
        self.body.setContentsMargins(24, 20, 24, 20)
        self.body.setSpacing(16)
        self.outer.addLayout(self.body, 1)
        return fit

    @staticmethod
    def _font(
        *,
        px: int | None = None,
        pt: float | None = None,
        weight: QFont.Weight | None = None,
        family: str | None = None,
    ) -> QFont:
        """
        Build a font; with no family the application font (Inter) applies.

        Keyword Args:
            px: Whole pixel size; give this or ``pt``.
            pt: Point size, which may be fractional (1 pt is 1 px on macOS).
            weight: Optional weight.
            family: Optional family.

        Raises:
            ValueError: Unless exactly one of ``px`` and ``pt`` is given.

        Returns:
            The font.

        """
        if (px is None) == (pt is None):
            msg = "Give exactly one of px or pt."
            raise ValueError(msg)
        font = QFont(family) if family else QFont()
        if px is not None:
            font.setPixelSize(px)
        elif pt is not None:
            font.setPointSizeF(pt)
        if weight is not None:
            font.setWeight(weight)
        return font

    def _build_heading(self) -> None:
        """Add the "Edit project" heading."""
        heading = QLabel("Edit project", self.dialog)
        heading.setObjectName("edit_heading")
        font = QFont()
        font.setPixelSize(18)
        font.setWeight(QFont.Weight.DemiBold)
        heading.setFont(font)
        self.body.addWidget(heading)

    def _label(self, text: str, field: QWidget) -> QLabel:
        """
        Make a field label that is the field's buddy and accessible name.

        Args:
            text: Label text.
            field: The field the label names.

        Returns:
            The label.

        """
        label = QLabel(text, self.dialog)
        label.setObjectName("edit_label")
        label.setFont(self._font(pt=12.5))
        label.setBuddy(field)
        field.setAccessibleName(text)
        return label

    def _block(self, text: str, field: QWidget, stretch: int = 0) -> QVBoxLayout:
        """
        Add a block of label, gap and field to the body.

        Args:
            text: Label text.
            field: The field.
            stretch: Stretch factor of the block in the body.

        Returns:
            The block layout, so a caller can append to it.

        """
        block = QVBoxLayout()
        block.setContentsMargins(0, 0, 0, 0)
        block.setSpacing(0)
        block.addWidget(self._label(text, field))
        block.addSpacing(self.LABEL_GAP)
        block.addWidget(field)
        self.body.addLayout(block, stretch)
        return block

    def _build_title_block(self) -> None:
        """Add the Title field, in the Old English face."""
        #: Project title field.
        self.title_edit = QLineEdit(self.dialog)
        self.title_edit.setText(self.project.name)
        self.title_edit.setFont(self._font(px=17, family=OE_FAMILY))
        self.title_edit.setFixedHeight(self.CONTROL_HEIGHT)
        self._block("Title", self.title_edit)

    def _build_source_block(self) -> None:
        """Add the Source field (three lines tall) and its help line."""
        #: Bibliographic source field.
        self.source_edit = QTextEdit(self.dialog)
        self._configure_text_edit(
            self.source_edit, "edit_source", self.SOURCE_LINE_HEIGHT
        )
        if self.project.source:
            self.source_edit.setPlainText(self.project.source)
        self.source_edit.setPlaceholderText("Enter bibliographic source...")
        self.source_edit.setFixedHeight(self._source_height())
        block = self._block("Source", self.source_edit)
        block.addSpacing(self.LABEL_GAP)
        #: Help line under the Source field.
        self.source_help = QLabel(self.SOURCE_HELP, self.dialog)
        self.source_help.setObjectName("edit_help")
        self.source_help.setFont(self._font(pt=12))
        self.source_help.setWordWrap(True)
        self.source_edit.setAccessibleDescription(self.source_help.text())
        block.addWidget(self.source_help)

    def _build_translator_block(self) -> None:
        """Add the Translator field."""
        #: Translator field.
        self.translator_edit = QLineEdit(self.dialog)
        self.translator_edit.setText(self.project.translator or "")
        self.translator_edit.setPlaceholderText("Enter translator name...")
        self.translator_edit.setFont(self._font(pt=13.5))
        self.translator_edit.setFixedHeight(self.CONTROL_HEIGHT)
        self._block("Translator", self.translator_edit)

    def _build_notes_block(self) -> None:
        """Add the Notes field, which takes all spare height."""
        #: Project notes field.
        self.notes_edit = QTextEdit(self.dialog)
        self._configure_text_edit(self.notes_edit, "edit_notes", self.NOTES_LINE_HEIGHT)
        if self.project.notes:
            self.notes_edit.setPlainText(self.project.notes)
        self.notes_edit.setPlaceholderText("Enter project notes...")
        self._block("Notes", self.notes_edit, stretch=1)

    def _configure_text_edit(
        self, edit: QTextEdit, name: str, line_height: float
    ) -> None:
        """
        Apply the settings Source and Notes share.

        Args:
            edit: The text edit.
            name: Object name for the QSS rules.
            line_height: Line height as a multiple of the font height.

        Side Effects:
            Sets the font, flags and an undo-safe line height on ``edit``.

        """
        edit.setObjectName(name)
        edit.setFont(self._font(pt=13.5))
        edit.setAcceptRichText(False)
        edit.setTabChangesFocus(True)
        edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        apply_line_height(edit, line_height)

    def _source_height(self) -> int:
        """
        Measure the height of a Source field that shows three lines.

        The lines are laid out in a scratch document with the field's font and
        line height; the field's padding, border and the document margin are
        added.

        Returns:
            The field height in pixels.

        """
        doc = QTextDocument()
        doc.setDefaultFont(self.source_edit.font())
        doc.setPlainText("\n".join("Ag" for _ in range(self.SOURCE_LINES)))
        block_format = QTextBlockFormat()
        block_format.setLineHeight(
            self.SOURCE_LINE_HEIGHT * 100,
            QTextBlockFormat.LineHeightTypes.ProportionalHeight.value,
        )
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(block_format)
        text_height = int(doc.documentLayout().documentSize().height() + 0.999)
        return text_height + 2 * (self.SOURCE_PADDING + self.FIELD_BORDER)

    def _build_footer(self) -> None:
        """Add the footer with Cancel and Save."""
        #: Footer frame.
        self.footer = QFrame(self.dialog)
        self.footer.setObjectName("edit_project_footer")
        row = QHBoxLayout(self.footer)
        row.setContentsMargins(20, 12, 20, 12)
        row.setSpacing(8)
        row.addStretch(1)
        #: Cancel button.
        self.cancel_button = self._footer_button("Cancel", "secondary")
        self.cancel_button.clicked.connect(self.dialog.reject)
        #: Save button; the dialog's default.
        self.save_button = self._footer_button("Save", "primary")
        self.save_button.clicked.connect(self.save_project)
        row.addWidget(self.cancel_button)
        row.addWidget(self.save_button)
        self.save_button.setDefault(True)
        self.outer.addWidget(self.footer)

    def _footer_button(self, text: str, variant: str) -> QPushButton:
        """
        Make one 36 px footer button.

        Args:
            text: Button label.
            variant: QSS ``variant`` property value.

        Returns:
            The button.

        """
        button = QPushButton(text, self.footer)
        button.setAutoDefault(False)
        button.setFont(self._font(pt=13.5))
        button.setFixedHeight(self.CONTROL_HEIGHT)
        set_style_property(button, "variant", variant)
        return button

    def save_project(self) -> None:
        """
        Save project changes.

        This means:

        - Check if the title is empty
        - Check if the title already exists
        - Commit any other pending edits, so they are safe whatever happens next
        - Update the project with the new title, source, translator, and notes
        - Set the window title and breadcrumb to the new project name
        - Show a success message
        - If saving fails, roll the session back and report it; the dialog
          stays open with the user's text

        """
        session = get_runtime_session()
        title = single_line(self.title_edit.text())
        if not title:
            self.app_context.show_error("Please enter a project title.")
            return

        source = self.source_edit.toPlainText().strip() or None
        translator = single_line(self.translator_edit.text()) or None
        notes = self.notes_edit.toPlainText().strip() or None

        # Check if title changed and if new title already exists
        if title != self.project.name and Project.exists(title, session=session):
            self.app_context.show_error(f'Project with title "{title}" already exists.')
            return

        try:
            # Commit other pending edits first, so a failure below rolls back
            # only these details and cannot discard unrelated work.
            session.commit()
            self.project.name = title
            self.project.source = source
            self.project.translator = translator
            self.project.notes = notes
            self.project.save()
            session.commit()
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            self.app_context.failure_reporter.report(
                error=exc,
                action="Edit project",
                text=dialog_not_saved_text("project details"),
                reload=False,
            )
        else:
            self.main_window.setWindowTitle(f"Ænglisc Toolkit - {self.project.name}")
            self.main_window.breadcrumb.set_project_name(self.project.name)
            self.app_context.show_message("Project updated")
            self.dialog.accept()

    def execute(self) -> None:
        """Execute dialog."""
        self.build()
        self.dialog.exec()
