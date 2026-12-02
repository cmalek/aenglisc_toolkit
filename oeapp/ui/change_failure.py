"""Tell the user a change failed, after rebuilding the screen (ADR 0023 D9)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QThread, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from oeapp.commands.sentence import EditSentenceCommand
from oeapp.models.failure_report import FailureReport
from oeapp.services.failure_report import UNKNOWN, FailureReportBuilder
from oeapp.services.logs import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from PySide6.QtWidgets import QAbstractButton

    from oeapp.commands.abstract import Command
    from oeapp.state import AppContext
    from oeapp.ui.main_window import MainWindow

#: Title of the warning shown when a change fails.
CHANGE_NOT_SAVED_TITLE: Final[str] = "Change not saved"
#: Warning for a failed edit or command.
CHANGE_NOT_SAVED_TEXT: Final[str] = (
    "That change could not be saved, so it was not made. What you see now is "
    "exactly what is saved. If you typed text for this change, it is under "
    "Show Details so you can copy it. Please try again. If it keeps happening, "
    "close the project and open it again."
)
#: Warning for a project deletion that failed; the project is still listed.
PROJECT_NOT_DELETED_TEXT: Final[str] = (
    "The project could not be deleted. It is still listed in this window; "
    "nothing was changed."
)
#: Warning for a failed autosave.
SAVE_FAILED_TEXT: Final[str] = (
    "Your changes could not be saved. What you see now is exactly what is "
    "saved. Please try again."
)
#: Warning for a failed Undo.
UNDO_NOT_DONE_TEXT: Final[str] = (
    "That could not be undone. Your work is as it was before you pressed Undo."
)
#: Warning for a failed Redo.
REDO_NOT_DONE_TEXT: Final[str] = (
    "That could not be redone. Your work is as it was before you pressed Redo."
)
#: Line under the Error ID asking the user to read the report before posting.
REPORT_NOTE: Final[str] = (
    "The report is designed to leave out your project text. "
    "Please read it before you post it."
)
#: Label of the button that copies the report.
COPY_BUTTON_TEXT: Final[str] = "Copy Error Report"
#: Label of the copy button once the report is on the clipboard.
COPIED_TEXT: Final[str] = "Copied"
#: Title of the question shown when the close-time save fails.
QUIT_UNSAVED_TITLE: Final[str] = "Changes not saved"
#: Question shown when the close-time save fails (ADR 0023 D10).
QUIT_UNSAVED_TEXT: Final[str] = (
    "Your changes could not be saved. If you quit now they will be lost."
)
#: Default button: stay in the app with the saved state reloaded.
KEEP_WORKING_TEXT: Final[str] = "Keep Working"
#: Button that closes the window and loses the unsaved changes.
QUIT_WITHOUT_SAVING_TEXT: Final[str] = "Quit Without Saving"


def dialog_not_saved_text(what: str) -> str:
    """
    Build the warning for a dialog whose own write failed.

    Args:
        what: What the dialog saves, such as ``note``.

    Returns:
        The warning text; the dialog stays open with the user's text in it.

    """
    return (
        f"Your {what} could not be saved. It is still in this window; "
        "nothing was changed."
    )


def confirm_quit_with_unsaved(parent: QWidget) -> bool:
    """
    Ask whether to quit after the close-time save failed.

    Args:
        parent: The window being closed.

    Side Effects:
        Runs a modal question; "Keep Working" is the default and the
        Escape choice.

    Returns:
        ``True`` if the user chose to quit without saving.

    """
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(QUIT_UNSAVED_TITLE)
    box.setText(QUIT_UNSAVED_TEXT)
    keep = box.addButton(KEEP_WORKING_TEXT, QMessageBox.ButtonRole.RejectRole)
    quit_button = box.addButton(
        QUIT_WITHOUT_SAVING_TEXT, QMessageBox.ButtonRole.DestructiveRole
    )
    box.setDefaultButton(keep)
    box.setEscapeButton(keep)
    box.exec()
    chosen = box.clickedButton()
    box.deleteLater()
    return chosen is quit_button


class ChangeFailureReporter:
    """
    Report one failed change: rebuild the screen, log it, and warn the user.

    One reporter belongs to each :class:`~oeapp.state.AppContext`. A failure
    that happens while a report is running (for example during the rebuild)
    is logged and not shown, so the user sees one warning.

    Args:
        app_context: Supplies the main window, the Typed Run and the ids.

    """

    def __init__(self, app_context: AppContext) -> None:
        """
        Initialize the reporter.

        Args:
            app_context: Supplies the main window, the Typed Run and the ids.

        """
        #: Supplies the main window, the Typed Run and the ids.
        self.app_context = app_context
        #: Builds the report the user can copy.
        self.builder = FailureReportBuilder(app_context)
        #: Whether a report is running now.
        self._reporting = False

    def report(  # noqa: PLR0913
        self,
        command: Command | None = None,
        *,
        error: BaseException | None = None,
        action: str | None = None,
        detail: str | None = None,
        text: str = CHANGE_NOT_SAVED_TEXT,
        reload: bool = True,
        sentence_id: int | None = None,
    ) -> None:
        """
        Report a failed change.

        Args:
            command: The command that failed, if any.

        Keyword Args:
            error: The exception; defaults to ``command.last_error``.
            action: What the user was doing, for the report.
            detail: Text the user typed that was not saved.
            text: The warning's main text.
            reload: Whether to rebuild the project view from the database.
            sentence_id: Where to reopen the view; defaults to the lowest
                loaded sentence among the command's locators.

        Side Effects:
            Ends the Typed Run, writes one ``change.failed`` log record,
            finishes Old English edit mode and reloads the project when
            ``reload`` is set, and shows a modal warning. Clears
            ``command.last_error``.

        """
        app = QApplication.instance()
        assert app is not None  # noqa: S101
        assert QThread.currentThread() is app.thread()  # noqa: S101
        try:
            if self._reporting:
                get_logger(__name__).warning(
                    "change.failed.during_report", action=action
                )
                return
            self._reporting = True
            try:
                self.app_context.typed_run.end()
                if error is None and command is not None:
                    error = command.last_error
                self._run(command, error, action, detail, text, reload, sentence_id)
            finally:
                self._reporting = False
        finally:
            if command is not None:
                command.last_error = None

    def _run(  # noqa: PLR0913, PLR0917
        self,
        command: Command | None,
        error: BaseException | None,
        action: str | None,
        detail: str | None,
        text: str,
        reload: bool,
        sentence_id: int | None,
    ) -> None:
        """
        Run steps 4 to 7 of a report; a failing step never stops the warning.

        Args:
            command: The command that failed, if any.
            error: The exception, if any.
            action: What the user was doing.
            detail: Text the user typed that was not saved.
            text: The warning's main text.
            reload: Whether to rebuild the project view.
            sentence_id: Where to reopen the view.

        """
        report = self._build_and_log(command, error, action)
        details = self._guard(lambda: self._unsaved_text(command, detail, reload))
        if reload:
            self._guard(lambda: self._reload(command, sentence_id))
        self._show(text, report, details if isinstance(details, str) else detail)

    def _guard(self, step: Callable[[], object]) -> object:
        """
        Run one step of a report, logging instead of raising.

        Args:
            step: The step.

        Returns:
            The step's result, or ``None`` when it raised.

        """
        try:
            return step()
        except Exception:  # noqa: BLE001
            get_logger(__name__).exception("change.failed.report_step_failed")
            return None

    def _build_and_log(
        self,
        command: Command | None,
        error: BaseException | None,
        action: str | None,
    ) -> FailureReport:
        """
        Build the report and write the matching ``change.failed`` record.

        Args:
            command: The command that failed, if any.
            error: The exception, if any.
            action: What the user was doing.

        Returns:
            The report, or a minimal one with a fresh Error ID when building
            it failed.

        """
        try:
            report = self.builder.build(command=command, error=error, action=action)
        except Exception:  # noqa: BLE001
            get_logger(__name__).exception("change.failed.report_build_failed")
            report = _minimal_report()
        self._guard(
            lambda: get_logger(__name__).error(
                "change.failed",
                error_id=report.error_id,
                action=report.action,
                ids=report.ids,
                recent_actions=report.recent_actions,
                versions=report.versions,
                exc_info=error,
            )
        )
        return report

    def _unsaved_text(
        self,
        command: Command | None,
        detail: str | None,
        reload: bool,
    ) -> str:
        """
        Collect the text the user typed that the rebuild will take off screen.

        Args:
            command: The command that failed, if any.
            detail: Text the caller passed.
            reload: Whether the screen is about to be rebuilt.

        Side Effects:
            When ``reload`` is set, finishes each card's Old English edit mode
            in the main window's count, so search is not left disabled.

        Returns:
            The texts, one per paragraph, without repeats.

        """
        parts: list[str] = [detail] if detail else []
        main_window = self.app_context.main_window
        if reload and isinstance(command, EditSentenceCommand) and command.after:
            parts.append(command.after)
        if reload and main_window is not None:
            for card in list(main_window.sentence_cards):
                if card.oe_text_edit.in_edit_mode:
                    parts.append(card.oe_text_edit.live_text)
                    main_window.update_search_ui_state(False)  # noqa: FBT003
        return "\n\n".join(dict.fromkeys(part for part in parts if part))

    def _reload(self, command: Command | None, sentence_id: int | None) -> None:
        """
        Rebuild the project view from the database and scroll to the change.

        Args:
            command: The command that failed, if any.
            sentence_id: Where to reopen the view, if the caller knows.

        Side Effects:
            Calls ``MainWindow.reload_project`` now, and scrolls the reopened
            card into view once the event loop runs.

        """
        main_window = self.app_context.main_window
        if main_window is None:
            return
        target: object = sentence_id
        if target is None:
            target = self._guard(lambda: _lowest_loaded(command, main_window))
        target_id = target if isinstance(target, int) else None
        main_window.reload_project(sentence_id=target_id)
        if target_id is not None and isinstance(main_window, QWidget):
            QTimer.singleShot(
                0, main_window, lambda: _scroll_to(main_window, target_id)
            )

    def _show(self, text: str, report: FailureReport, details: str | None) -> None:
        """
        Show the warning until the user leaves it with anything but Copy.

        Args:
            text: The warning's main text.
            report: The report the copy button puts on the clipboard.
            details: Unsaved text for Show Details, if any.

        Side Effects:
            Runs a modal message box; Copy puts the report on the clipboard
            and shows the box again with the button reading "Copied".

        """
        main_window = self.app_context.main_window
        parent = main_window if isinstance(main_window, QWidget) else None
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(CHANGE_NOT_SAVED_TITLE)
        box.setText(f"{text}\n\nError ID: {report.error_id}\n\n{REPORT_NOTE}")
        if details:
            box.setDetailedText(details)
        copy = box.addButton(COPY_BUTTON_TEXT, QMessageBox.ButtonRole.ActionRole)
        ok = box.addButton(QMessageBox.StandardButton.Ok)
        box.setDefaultButton(ok)
        box.setEscapeButton(ok)
        clicked: list[QAbstractButton] = []
        box.buttonClicked.connect(clicked.append)
        while True:
            clicked.clear()
            box.exec()
            if not clicked or clicked[-1] is not copy:
                break
            QGuiApplication.clipboard().setText(_clipboard_text(report))
            copy.setText(COPIED_TEXT)
        box.deleteLater()


def _minimal_report() -> FailureReport:
    """
    Build a report with only an Error ID, for when building the real one failed.

    Returns:
        A report whose other fields read ``"unknown"``.

    """
    return FailureReport(
        error_id=uuid.uuid4().hex[:8],
        occurred_at=datetime.now(UTC),
        action=UNKNOWN,
        recent_actions=[],
        ids={},
        versions={},
        error_chain=[(UNKNOWN, "")],
        traceback_text=UNKNOWN,
        log_file_name=UNKNOWN,
    )


def _clipboard_text(report: FailureReport) -> str:
    """
    Render the report, falling back to its Error ID.

    Args:
        report: The report.

    Returns:
        The report's clipboard text, or just its Error ID if rendering failed.

    """
    try:
        return report.to_clipboard_text()
    except Exception:  # noqa: BLE001
        get_logger(__name__).exception("change.failed.report_render_failed")
        return f"Error ID: {report.error_id}\n"


def _lowest_loaded(command: Command | None, main_window: MainWindow) -> int | None:
    """
    Pick the sentence to reopen: the lowest loaded one the command acts on.

    Args:
        command: The command that failed, if any.
        main_window: The window whose cards are loaded.

    Returns:
        The lowest sentence id that is both in the command's locators and on
        screen, or ``None``.

    """
    if command is None:
        return None
    loaded = {card.sentence.id for card in main_window.sentence_cards}
    candidates = command.locators().sentence_ids & loaded
    return min(candidates) if candidates else None


def _scroll_to(main_window: MainWindow, sentence_id: int) -> None:
    """
    Scroll a reloaded sentence's card into view.

    Args:
        main_window: The window that was reloaded.
        sentence_id: The sentence to show.

    """
    try:
        card = main_window.project_ui.find_sentence_card(sentence_id)
        if card is not None:
            main_window.ensure_visible(card)
    except Exception:  # noqa: BLE001
        get_logger(__name__).exception("change.failed.scroll_failed")
