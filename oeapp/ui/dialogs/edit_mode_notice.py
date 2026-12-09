"""Notice shown after repeated attempts to leave a sentence mid-edit."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction
from oeapp.ui.theming import set_style_property


class EditModeNoticeDialog(QDialog):
    """
    Explain Old English edit mode and how to leave it.

    Args:
        parent: Optional parent widget.

    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """
        Build the dialog with its text and one OK button.

        Args:
            parent: Optional parent widget.

        """
        super().__init__(parent)
        self.setWindowTitle("Finish editing first")
        self.setModal(True)
        layout = QVBoxLayout(self)
        #: Explanation text.
        self.body = QLabel(self.body_text(), self)
        self.body.setWordWrap(True)
        self.body.setMinimumWidth(360)
        layout.addWidget(self.body)
        buttons = QDialogButtonBox(self)
        #: The OK button.
        self.ok_button = buttons.addButton(QDialogButtonBox.StandardButton.Ok)
        set_style_property(self.ok_button, "variant", "primary")
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    @staticmethod
    def body_text() -> str:
        """
        Return the explanation, with the platform's own key names.

        Returns:
            Text naming the Save and Cancel controls and their keys.

        """
        save_key = SENTENCE_SHORTCUTS[SentenceAction.SAVE_OE] or ""
        native = QKeySequence(save_key).toString(QKeySequence.SequenceFormat.NativeText)
        return (
            "A sentence is still in Old English edit mode.\n\n"
            "While you edit the Old English text, moving to another section or "
            "chapter, searching, and changing word annotations are paused, so "
            "your unsaved changes are not lost.\n\n"
            f"To leave edit mode, click Save on the sentence card (or press "
            f"{native}) to keep your changes, or click Cancel (or press "
            "Escape) to discard them."
        )
