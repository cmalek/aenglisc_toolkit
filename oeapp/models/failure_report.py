"""The plain-text report of one failed change (ADR 0023 D9)."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

#: Line used in place of an exception when the command only returned ``False``.
NO_EXCEPTION_LINE = "No exception: the command reported failure."


def redact_home(text: str) -> str:
    """
    Replace the home directory with ``~``.

    Args:
        text: Text that may contain file paths.

    Returns:
        ``text`` with the home directory, as given and as resolved, shown as
        ``~``.

    """
    homes = {str(Path.home()), str(Path.home().resolve())}
    for home in sorted(homes, key=len, reverse=True):
        text = text.replace(home, "~")
    return text


@dataclass
class FailureReport:
    """
    What a user can paste into an issue about one failed change.

    The report is built from an allowlist: ids, versions, class names and
    menu texts, exception type names, and stack frames. It never holds
    project names, sentence, note or annotation text, or SQL parameters.

    Args:
        error_id: Eight hex digits shown in the warning and written to the log.
        occurred_at: When the failure was reported, in UTC.
        action: What the user was doing, such as ``AddNoteCommand (Add note)``.
        recent_actions: Class and menu text of the last undo-stack commands.
        ids: Open project, chapter and section ids, and the command's row ids.
        versions: Application, schema and library versions, by label.
        error_chain: ``(qualified type name, message)`` for each exception in
            the chain; the message is empty unless the driver's own error.
        traceback_text: Stack frames and chain lines, home directory as ``~``.
        log_file_name: The log file's name, without its directory.

    """

    #: Eight hex digits shown in the warning and written to the log.
    error_id: str
    #: When the failure was reported, in UTC.
    occurred_at: datetime
    #: What the user was doing.
    action: str
    #: Class and menu text of the last undo-stack commands.
    recent_actions: list[str]
    #: Open project, chapter and section ids, and the command's row ids.
    ids: dict[str, int | None]
    #: Application, schema and library versions, by label.
    versions: dict[str, str]
    #: ``(qualified type name, message)`` for each exception in the chain.
    error_chain: list[tuple[str, str]]
    #: Stack frames and chain lines, home directory replaced by ``~``.
    traceback_text: str
    #: The log file's name, without its directory.
    log_file_name: str

    def to_clipboard_text(self) -> str:
        """
        Render the report as plain text for pasting into an issue.

        Returns:
            A heading, one ``Label: value`` line per field (one per version),
            and the traceback in a fenced block, with the home directory
            shown as ``~``.

        """
        ids = ", ".join(f"{key}={value}" for key, value in self.ids.items())
        lines = [
            "Ænglisc Toolkit error report",
            "",
            f"Error ID: {self.error_id}",
            f"Time (UTC): {self.occurred_at.isoformat(timespec='seconds')}",
            f"Action: {self.action}",
            f"Recent actions: {'; '.join(self.recent_actions) or 'none'}",
            f"IDs: {ids or 'none'}",
        ]
        lines.extend(f"{label}: {value}" for label, value in self.versions.items())
        lines.append(f"Errors: {self._chain_text()}")
        lines.append(f"Log file: {self.log_file_name} (search it for {self.error_id})")
        lines.extend(["", "```", self.traceback_text or NO_EXCEPTION_LINE, "```"])
        return redact_home("\n".join(lines) + "\n")

    def _chain_text(self) -> str:
        """
        Render the exception chain on one line.

        Returns:
            The chain's type names (and driver messages), or
            :data:`NO_EXCEPTION_LINE` when there was no exception.

        """
        if not self.error_chain:
            return NO_EXCEPTION_LINE
        return " <- ".join(
            f"{name}: {message}" if message else name
            for name, message in self.error_chain
        )
