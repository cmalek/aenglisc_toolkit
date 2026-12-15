"""The Application Logs window for Ænglisc Toolkit (ADR 0038)."""

import math
from pathlib import Path
from typing import Any, Final

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetricsF, QHideEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHeaderView,
    QVBoxLayout,
)

from oeapp.models.log_entry import LogEntry
from oeapp.models.qt.log_table_model import LogFilterProxy, LogTableModel
from oeapp.services.log_tail import LogTail
from oeapp.services.logs import get_log_file_path
from oeapp.ui.dialogs.log_entry_dialog import LogEntryDialog
from oeapp.ui.dialogs.log_message_layout import MessageLayout, build_fonts, mono_font
from oeapp.ui.dialogs.log_row_delegate import LogRowDelegate
from oeapp.ui.dialogs.log_row_height_sync import RowHeightSync
from oeapp.ui.dialogs.log_row_painters import TimestampPainter
from oeapp.ui.dialogs.log_scroll_anchor import ScrollAnchor
from oeapp.ui.dialogs.log_table_view import LogTableView
from oeapp.ui.dialogs.log_toolbar import LogStatusBar, LogToolbar
from oeapp.ui.mixins import ThemedWidgetMixin
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import Palette

#: Widest timestamp text the Timestamp column must hold.
TIMESTAMP_SAMPLE: Final = "2026-12-11 19:14:33.015599"
#: Content widths of the fixed columns in the mockup (ADR 0038 D6).
TIMESTAMP_CONTENT: Final = 190
#: Content width of the Level column.
LEVEL_CONTENT: Final = 70
#: Content width of the Logger column.
LOGGER_CONTENT: Final = 170
#: Smallest Message column width the minimum dialog width keeps.
MESSAGE_MINIMUM: Final = 240
#: Space added to an outer column: the row edge padding plus half a gap.
OUTER_PAD: Final = 16 + LogRowDelegate.GAP // 2
#: Width of the vertical scroll bar, in pixels. Must equal the ``width`` of
#: ``QDialog#logs_dialog QScrollBar:vertical`` in ``themes/default.qss``
#: (pinned by ``test_logs_qss_leaves_self_painted_widgets_and_fonts_alone``).
SCROLLBAR_WIDTH: Final = 10
#: Polling interval of the live tail, in milliseconds.
POLL_MS: Final = 2000


class LogViewerDialog(ThemedWidgetMixin, QDialog):
    """
    Non-modal window showing the application log, newest entry first.

    A toolbar (filter, level menu, Live and Local time switches, Export)
    sits above a frameless table painted by :class:`LogRowDelegate`, and a
    status bar below it. :class:`LogTail` reads the file; a timer polls it
    while Live is on.

    Args:
        parent: The parent widget.

    """

    #: Preferred dialog width in pixels.
    DIALOG_WIDTH: Final = 920
    #: Preferred dialog height in pixels.
    DIALOG_HEIGHT: Final = 620
    #: Smallest dialog height in pixels.
    MINIMUM_HEIGHT: Final = 360

    def __init__(self, parent: Any = None) -> None:
        """
        Build the window, load the log tail and start polling.

        Args:
            parent: Parent.

        """
        super().__init__(parent)
        self.setObjectName("logs_dialog")
        self.setWindowTitle("Application Logs")
        self.setModal(False)
        # Closing deletes the window, so hidden copies never pile up under
        # the main window (the View menu makes a new one on the next open).
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        #: Whether the first-show geometry has been applied.
        self._geometry_applied = False
        #: Reader following the log file.
        self._tail = LogTail(get_log_file_path())

        self.build()

        #: Timer polling the log file; runs only while shown with Live on.
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self.update_logs)

        self.load_initial_logs()

    # -------------------------------------------------------------------------
    # Building
    # -------------------------------------------------------------------------

    def build(self) -> None:
        """
        Build the toolbar, the table and the status bar.

        Side Effects:
            Creates the child widgets, the model and proxy, and connects
            their signals.
        """
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        #: Filter row: search, level menu, switches and Export.
        self.toolbar = LogToolbar(self)
        #: Message filter field.
        self.search_input = self.toolbar.search_input
        #: Live switch.
        self.live_btn = self.toolbar.live_btn
        #: Local time switch.
        self.local_time_btn = self.toolbar.local_time_btn
        #: Export button.
        self.export_btn = self.toolbar.export_btn
        layout.addWidget(self.toolbar)
        self._build_table()
        layout.addWidget(self.table_view, 1)
        #: One-line live or paused status.
        self.status_bar = LogStatusBar(self)
        layout.addWidget(self.status_bar)
        self._connect_controls()

    def _build_table(self) -> None:
        """
        Build the model, proxy, view, delegate and their collaborators.

        Side Effects:
            Attaches the row height sync before the scroll anchor, so the
            anchor sees measured heights of inserted rows.
        """
        #: Log entries in file order.
        self.model = LogTableModel(self)
        #: Filter and ordering proxy over ``model``.
        self.proxy = LogFilterProxy(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.set_filter("", "INFO")
        #: The log table.
        self.table_view = LogTableView(self)
        self.table_view.setModel(self.proxy)
        message = LogTableModel.COLUMN_INDEXES["Message"]
        #: Keeps row heights in step with the wrapped Message cells.
        self.row_heights = RowHeightSync(
            self.table_view, self.proxy, MessageLayout(build_fonts()), message
        )
        #: Paints every cell.
        self.delegate = LogRowDelegate(self.table_view, self.row_heights)
        self.table_view.setItemDelegate(self.delegate)
        self.row_heights.attach()
        #: Holds the view still when live rows arrive while scrolled.
        self.scroll_anchor = ScrollAnchor(self.table_view, self.proxy)
        self.scroll_anchor.attach()
        self._configure_columns()
        self._apply_header_font()

    def _configure_columns(self) -> None:
        """
        Fix the Timestamp, Level and Logger widths; Message stretches.

        Side Effects:
            Sets the header's resize modes and section sizes.
        """
        header = self.table_view.horizontalHeader()
        header.setMinimumSectionSize(0)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        for column, width in enumerate(self.column_widths()):
            if width is None:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
                continue
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(column, width)

    @staticmethod
    def column_widths() -> tuple[int, int, None, int]:
        """
        Get the Qt widths of the columns, content width plus row padding.

        Returns:
            Timestamp, Level, ``None`` for the stretching Message, Logger.

        """
        advance = QFontMetricsF(mono_font(TimestampPainter.POINT_SIZE))
        stamp = max(
            TIMESTAMP_CONTENT, math.ceil(advance.horizontalAdvance(TIMESTAMP_SAMPLE))
        )
        return (
            stamp + OUTER_PAD,
            LEVEL_CONTENT + LogRowDelegate.GAP,
            None,
            LOGGER_CONTENT + OUTER_PAD,
        )

    def minimum_width(self) -> int:
        """
        Get the narrowest window that keeps Message ``MESSAGE_MINIMUM`` wide.

        Returns:
            The fixed columns, the Message minimum and the scroll bar.

        """
        fixed = sum(width for width in self.column_widths() if width is not None)
        return fixed + MESSAGE_MINIMUM + SCROLLBAR_WIDTH

    def _apply_header_font(self) -> None:
        """
        Set the header's 11 px semibold, uppercase, spaced font.

        Side Effects:
            Sets the font on the header and its viewport; a stylesheet
            polish resets the viewport's, so this runs on theme changes too.
        """
        font = QFont()
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        header = self.table_view.horizontalHeader()
        header.setFont(font)
        header.viewport().setFont(font)

    def _connect_controls(self) -> None:
        """
        Connect the toolbar and the view to the dialog's slots.

        Side Effects:
            Connects signals.
        """
        self.toolbar.filter_changed.connect(self.on_filter_changed)
        self.live_btn.toggled.connect(self.on_live_toggled)
        self.local_time_btn.toggled.connect(self.on_local_time_toggled)
        self.export_btn.clicked.connect(self.on_export_clicked)
        self.table_view.detail_requested.connect(self.on_detail_requested)
        self.table_view.hover_row_changed.connect(self._on_hover_row)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """
        Size the dialog once on first show; resume polling while Live.

        Args:
            event: The show event.

        Side Effects:
            Sets the geometry on first show. With Live on, polls once to
            catch up and starts the poll timer.

        """
        super().showEvent(event)
        self._sync_polling(catch_up=True)
        if not self._geometry_applied:
            self._geometry_applied = True
            fit = ScreenFit.for_widget(self)
            geometry = fit.default_geometry(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
            minimum = fit.bound_minimum(
                QSize(self.minimum_width(), self.MINIMUM_HEIGHT)
            )
            self.setMinimumSize(minimum.boundedTo(geometry.size()))
            self.setGeometry(geometry)

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802
        """
        Stop polling while the window is hidden or closed.

        Args:
            event: The hide event.

        Side Effects:
            Stops the poll timer.

        """
        self._timer.stop()
        super().hideEvent(event)

    # -------------------------------------------------------------------------
    # Reading the log
    # -------------------------------------------------------------------------

    def _sync_polling(self, *, catch_up: bool) -> None:
        """
        Run the poll timer only while the window is shown and Live is on.

        Keyword Args:
            catch_up: Poll once now when polling (re)starts.

        Side Effects:
            Starts or stops the poll timer; may add rows.

        """
        if not (self.isVisible() and self.live_btn.isChecked()):
            self._timer.stop()
            return
        if catch_up:
            self.update_logs()
        if not self._timer.isActive():
            self._timer.start()

    def load_initial_logs(self) -> None:
        """
        Load the last records of the log file.

        Side Effects:
            Replaces the model's rows.
        """
        self.model.set_logs(self._tail.load_initial())

    def update_logs(self) -> None:
        """
        Add records appended since the last poll, while Live is on.

        A truncated, shrunk or replaced file is reloaded in full.

        Side Effects:
            Adds rows to, or replaces the rows of, the model.
        """
        if not self.live_btn.isChecked():
            return
        records, reloaded = self._tail.poll()
        if reloaded:
            self.model.set_logs(records)
        elif records:
            self.model.add_logs(records)

    def _write_log_line(self, f: Any, entry: LogEntry) -> None:
        """
        Write a log line to the file.

        Args:
            f: The file object.
            entry: The log entry.

        """
        f.write(f"{entry.export_line()}\n")

    # -------------------------------------------------------------------------
    # Level
    # -------------------------------------------------------------------------

    @property
    def level_name(self) -> str:
        """
        The minimum level shown.

        Returns:
            Upper-case level name, for example ``"INFO"``.

        """
        return self.toolbar.level_button.level()

    def set_level(self, name: str) -> None:
        """
        Show entries at this level and above.

        Args:
            name: ``DEBUG``, ``INFO``, ``WARNING`` or ``ERROR``, any case;
                other names are ignored.

        Side Effects:
            Re-filters the table and scrolls to the top when it changes.

        """
        self.toolbar.level_button.set_level(name)

    # -------------------------------------------------------------------------
    # Event handlers
    # -------------------------------------------------------------------------

    def on_filter_changed(self, *_args: object) -> None:
        """
        Apply the filter text and level, then scroll to the top.

        Args:
            *_args: Ignored signal arguments.

        Side Effects:
            Re-filters the proxy and scrolls the table to the top.

        """
        self.proxy.set_filter(self.search_input.text(), self.level_name)
        self.table_view.scrollToTop()

    def on_live_toggled(self, checked: bool) -> None:
        """
        Show the live state; catch up and poll when Live is turned on.

        Args:
            checked: The new Live state.

        Side Effects:
            Updates the status bar, may add rows, and starts or stops the
            poll timer (it runs only while the window is shown).

        """
        self.status_bar.set_live(checked)
        if checked:
            self.update_logs()
        self._sync_polling(catch_up=False)

    def on_local_time_toggled(self, checked: bool) -> None:
        """
        Show timestamps in local time or UTC.

        Args:
            checked: Whether to show local time.

        """
        self.model.set_display_local_time(checked)

    def on_detail_requested(self, entry: LogEntry) -> None:
        """
        Open the Log entry dialog for an entry's details.

        Args:
            entry: The entry to show.

        Side Effects:
            Opens a modal :class:`LogEntryDialog`, blocks until it closes, then
            schedules it for deletion.

        """
        dialog = LogEntryDialog(entry, self, local_time=self.local_time_btn.isChecked())
        dialog.exec()
        dialog.deleteLater()

    def on_theme_changed(self, palette: Palette) -> None:
        """
        Re-measure and repaint the table for the new theme.

        Args:
            palette: The newly active palette.

        Side Effects:
            Drops cached fonts and row geometry, re-measures every row and
            re-applies the header font.

        """
        self.delegate.refresh()
        self.row_heights.clear_cache()
        self.row_heights.remeasure_all()
        self._apply_header_font()
        self.table_view.viewport().update()
        super().on_theme_changed(palette)

    def _on_hover_row(self, row: int) -> None:
        """
        Paint the hovered row.

        Args:
            row: Proxy row under the mouse, or ``-1``.

        """
        self.delegate.set_hover_row(row)
        self.table_view.viewport().update()

    # -------------------------------------------------------------------------
    # Export
    # -------------------------------------------------------------------------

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
        entries = [
            entry
            for row in self._export_source_rows(selected)
            if (entry := self.model.get_log_at(row)) is not None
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
                for entry in entries:
                    self._write_log_line(f, entry)
        except OSError as e:
            app = QApplication.instance()
            if app and hasattr(app, "main_window"):
                app.main_window.messages.show_error(f"Failed to export logs: {e!s}")
