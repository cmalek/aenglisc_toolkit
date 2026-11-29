"""Log viewer dialog for Ænglisc Toolkit."""

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
)

from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.services.logs import get_log_file_path
from oeapp.ui.screen_fit import ScreenFit


class LogViewerDialog(QDialog):
    """
    Non-modal dialog for viewing application logs.

    Args:
        parent: The parent widget.

    """

    def __init__(self, parent: Any = None) -> None:
        """
        Initialize the instance.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        self.setWindowTitle("Application Logs")
        self.setModal(False)
        #: Whether the first-show geometry has been applied.
        self._geometry_applied = False

        #: Log file.
        self._log_file: Path = get_log_file_path()
        #: Last position.
        self._last_position: int = 0

        self.build()

        #: Timer.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update_logs)
        self._timer.start(2000)  # Check every 2 seconds

        self.load_initial_logs()

    def build(self) -> None:
        """
        Build the UI for the log viewer dialog.

        This will create the layout and add the widgets to the dialog.
        """
        layout = QVBoxLayout(self)

        # Filters row
        filter_layout = QHBoxLayout()

        filter_layout.addWidget(QLabel("Filter:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search messages...")
        self.search_input.textChanged.connect(self.on_filter_changed)
        filter_layout.addWidget(self.search_input)

        filter_layout.addWidget(QLabel("Level:"))
        self.level_combo = QComboBox()
        self.level_combo.addItems(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        self.level_combo.setCurrentText("INFO")
        self.level_combo.currentTextChanged.connect(self.on_filter_changed)
        filter_layout.addWidget(self.level_combo)

        layout.addLayout(filter_layout)

        # Options row
        options_layout = QHBoxLayout()

        self.live_btn = QPushButton("Live: ON")
        self.live_btn.setCheckable(True)
        self.live_btn.setChecked(True)
        self.live_btn.toggled.connect(self.on_live_toggled)
        options_layout.addWidget(self.live_btn)

        self.local_time_btn = QPushButton("Local Time: OFF")
        self.local_time_btn.setCheckable(True)
        self.local_time_btn.toggled.connect(self.on_local_time_toggled)
        options_layout.addWidget(self.local_time_btn)

        options_layout.addStretch()

        self.export_btn = QPushButton("Export...")
        self.export_btn.clicked.connect(self.on_export_clicked)
        options_layout.addWidget(self.export_btn)

        layout.addLayout(options_layout)

        # Log table
        self.table_view = QTableView()
        self.model = LogTableModel(self)
        #: Filter and ordering proxy over ``model``.
        self.proxy = LogFilterProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.set_filter("", "INFO")
        self.table_view.setModel(self.proxy)
        self.table_view.setSortingEnabled(True)
        self.table_view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        self.table_view.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.table_view.horizontalHeader().setStretchLastSection(True)
        self.table_view.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.table_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setWordWrap(True)
        layout.addWidget(self.table_view)

        # Initial column widths: the timestamp column fits the full microsecond text
        sample = "2026-11-29 19:52:53.327359"
        self.table_view.setColumnWidth(
            0, self.table_view.fontMetrics().horizontalAdvance(sample) + 24
        )
        self.table_view.setColumnWidth(1, 80)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Size the dialog to the screen once on first show.

        Args:
            event: The show event.

        """
        super().showEvent(event)
        if not self._geometry_applied:
            self._geometry_applied = True
            self.setGeometry(ScreenFit.for_widget(self).default_geometry(800, 600))

    def load_initial_logs(self) -> None:
        """
        Load the initial logs from the log file.

        This will load the last 1000 logs from the log file.
        """
        if not self._log_file.exists():
            return

        logs = []
        try:
            with self._log_file.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        logs.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            self._last_position = self._log_file.stat().st_size
        except OSError:
            return

        # Limit to last 1000 logs
        self.model.set_logs(logs[-1000:])

    def update_logs(self) -> None:
        """
        Update the logs from the log file.  This will only update the logs if
        the "Live" toggle is enabled and the log file exists.

        This will read the log file and add the new logs to the model.
        """
        if not self.live_btn.isChecked() or not self._log_file.exists():
            return

        current_size = self._log_file.stat().st_size
        if current_size <= self._last_position:
            if current_size < self._last_position:
                # File was likely rotated or truncated, reset
                self._last_position = 0
                self.load_initial_logs()
            return

        new_logs = []
        try:
            with self._log_file.open(encoding="utf-8") as f:
                f.seek(self._last_position)
                for line in f:
                    try:
                        new_logs.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
                self._last_position = f.tell()

            if new_logs:
                self.model.add_logs(new_logs)
        except OSError:
            pass

    def _write_log_line(self, f: Any, log: dict[str, Any]) -> None:
        """
        Write a log line to the file.

        Args:
            f: The file object.
            log: The log line.

        """
        ts = log.get("timestamp", "")
        level = log.get("level", "").upper()
        message = self.model.format_message(log)
        f.write(f"[{ts}] {level:8} {message}\n")

    # -------------------------------------------------------------------------
    # Event handlers
    # -------------------------------------------------------------------------

    def on_filter_changed(self) -> None:
        """
        Handle the filter text and level changes.

        This will update the proxy with the new filter text and level.

        """
        self.proxy.set_filter(self.search_input.text(), self.level_combo.currentText())

    def on_live_toggled(self, checked: bool) -> None:
        """
        Handle the "Live" toggle.

        This will start or stop the live update of the logs.

        Args:
            checked: The new live toggle state.

        """
        if checked:
            self.live_btn.setText("Live: ON")
            self.update_logs()
        else:
            self.live_btn.setText("Live: OFF")

    def on_local_time_toggled(self, checked: bool) -> None:
        """
        Handle the "Local Time" toggle.

        This will toggle the display of the timestamp from UTC to local time and
        vice versa.

        Args:
            checked: The new local time toggle state.

        """
        if checked:
            self.local_time_btn.setText("Local Time: ON")
        else:
            self.local_time_btn.setText("Local Time: OFF")
        self.model.set_display_local_time(checked)

    def _export_source_rows(self, selected: list[Any]) -> list[int]:
        """
        Map the rows to export to source rows, in display order.

        Args:
            selected: Selected proxy indexes; empty exports every visible row.

        Returns:
            Source-model rows, one per proxy row, ordered as the table shows them.

        """
        if selected:
            proxy_rows = sorted({index.row() for index in selected})
        else:
            proxy_rows = list(range(self.proxy.rowCount()))
        return [
            self.proxy.mapToSource(self.proxy.index(row, 0)).row() for row in proxy_rows
        ]

    def on_export_clicked(self) -> None:
        """
        Export the selected rows, or all visible rows, in display order.
        """
        # Fix the lines to export now: the live tail can change the rows while
        # the save dialog is open.
        selected = self.table_view.selectionModel().selectedIndexes()
        logs = [
            self.model.get_log_at(row) for row in self._export_source_rows(selected)
        ]

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Logs",
            "aenglisc_toolkit_logs.txt",
            "Text Files (*.txt);;All Files (*)",
        )

        if not file_path:
            return

        _file_path = Path(file_path)

        try:
            with _file_path.open(mode="w", encoding="utf-8") as f:
                for log in logs:
                    self._write_log_line(f, log)
        except OSError as e:
            app = QApplication.instance()
            if app and hasattr(app, "main_window"):
                app.main_window.messages.show_error(f"Failed to export logs: {e!s}")
