"""Tests for the Log entry dialog (ADR 0038 D10)."""
# ruff: noqa: S101, PLR2004

import time

import pytest
from oeapp.models.log_entry import LogEntry
from oeapp.ui.dialogs.log_entry_dialog import LogEntryDialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QScrollArea

TRACE = (
    "Traceback (most recent call last):\n"
    '  File "a.py", line 1, in <module>\n'
    "    boom()\n"
    "ValueError: nope"
)


def entry(**extra):
    record = {
        "timestamp": "2026-01-01T10:00:00Z",
        "level": "error",
        "event": "Save failed",
        "logger": "oeapp.db",
        **extra,
    }
    return LogEntry.from_record(record)


def make(qtbot, log_entry, **kwargs):
    dialog = LogEntryDialog(log_entry, **kwargs)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def label_texts(dialog):
    return [label.text() for label in dialog.findChildren(QLabel)]


def test_dialog_shows_full_traceback_text(qtbot):
    dialog = make(qtbot, entry(exception=TRACE))
    assert dialog.detail_views["exception"].toPlainText() == TRACE
    assert dialog.objectName() == "log_entry_dialog"
    assert dialog.windowTitle() == "Log entry"


def test_two_details_get_two_views_and_copy_joins_them(qtbot):
    dialog = make(qtbot, entry(exception=TRACE, stack="a\nb"))
    assert set(dialog.detail_views) == {"exception", "stack"}
    assert dialog.copy_text() == f"{TRACE}\n\na\nb"


def test_header_shows_level_timestamp_logger_and_event(qtbot):
    log_entry = entry(exception=TRACE)
    texts = label_texts(make(qtbot, log_entry))
    assert log_entry.timestamp_text() in texts
    assert "oeapp.db" in texts
    assert "Save failed" in texts


def test_local_time_flag_changes_timestamp_text(qtbot, monkeypatch):
    monkeypatch.setenv("TZ", "Pacific/Auckland")

    time.tzset()
    log_entry = entry()
    utc = label_texts(make(qtbot, log_entry))
    local = label_texts(make(qtbot, log_entry, local_time=True))
    assert log_entry.timestamp_text(local=False) in utc
    assert log_entry.timestamp_text(local=True) in local
    assert log_entry.timestamp_text(local=True) != log_entry.timestamp_text(local=False)


def test_long_lines_scroll_instead_of_wrapping(qtbot):
    long_line = "x" * 5000
    dialog = make(qtbot, entry(exception=f"{long_line}\nend"))
    view = dialog.detail_views["exception"]
    assert view.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap
    assert view.isReadOnly()
    assert view.horizontalScrollBar().maximum() > 0
    assert view.document().blockCount() == 2


def test_copy_button_puts_detail_text_on_the_clipboard(qtbot):
    dialog = make(qtbot, entry(exception=TRACE))
    assert dialog.copy_button.property("variant") == "secondary"
    QGuiApplication.clipboard().setText("")
    qtbot.mouseClick(dialog.copy_button, Qt.MouseButton.LeftButton)
    assert QGuiApplication.clipboard().text() == TRACE


def test_dialog_fits_1280x720(qtbot):
    dialog = make(qtbot, entry(exception=TRACE, stack="a\nb"))
    available = dialog.screen().availableGeometry()
    assert dialog.width() <= available.width()
    assert dialog.height() <= available.height()
    assert dialog.width() <= 1280
    assert dialog.height() <= 720


def test_close_button_closes(qtbot):
    dialog = make(qtbot, entry(exception=TRACE))
    assert dialog.close_button.property("variant") == "primary"
    qtbot.mouseClick(dialog.close_button, Qt.MouseButton.LeftButton)
    assert not dialog.isVisible()


def test_escape_closes(qtbot):
    dialog = make(qtbot, entry(exception=TRACE))
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_entry_without_details_shows_fields_only(qtbot):
    dialog = make(qtbot, entry(user="alice"))
    assert dialog.detail_views == {}
    assert "alice" in label_texts(dialog)
    assert dialog.copy_text() == dialog.entry.export_line()


def test_old_english_text_in_a_field_and_detail(qtbot):
    text = "Þā cwæþ ǣlċ ƿiġ ġēar"
    dialog = make(qtbot, entry(word=text, exception=f"{text}\nend"))
    assert text in label_texts(dialog)
    assert dialog.detail_views["exception"].toPlainText().startswith(text)


HTML_LOOKING = "<b>event</b> <i>x</i> <img src='x'>"


def test_every_label_shows_log_text_as_plain_text(qtbot):
    dialog = make(
        qtbot,
        entry(event=HTML_LOOKING, logger="<u>lg</u>", note=HTML_LOOKING),
    )
    labels = dialog.findChildren(QLabel)
    assert labels
    for label in labels:
        assert label.textFormat() == Qt.TextFormat.PlainText, label.text()
    assert HTML_LOOKING in [label.text() for label in labels]
    assert "<u>lg</u>" in [label.text() for label in labels]


def test_long_entry_scrolls_inside_the_window(qtbot):
    text = "\n".join(f"line {i}" for i in range(60))
    dialog = make(qtbot, entry(text_oe=text, exception=TRACE))
    area = dialog.findChild(QScrollArea)
    assert area is not None
    assert dialog.minimumSizeHint().height() <= LogEntryDialog.DIALOG_HEIGHT
    dialog.resize(760, 520)
    qtbot.waitUntil(lambda: area.verticalScrollBar().maximum() > 0)
    joined = "\n".join(label_texts(dialog))
    assert "line 0" in joined or text in joined
    assert "line 59" in joined
    assert dialog.detail_views["exception"].toPlainText() == TRACE


def test_long_entry_escape_still_closes(qtbot):
    dialog = make(qtbot, entry(text_oe="\n".join("x" * 5 for _ in range(60))))
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


@pytest.mark.parametrize("size", [300, 100_000])
def test_unbreakable_field_value_stays_within_the_viewport(qtbot, size):
    value = "ab12" * (size // 4)
    dialog = make(qtbot, entry(blob=value, exception=TRACE))
    dialog.resize(760, 520)
    area = dialog.findChild(QScrollArea)
    qtbot.wait(50)
    viewport_width = area.viewport().width()
    assert area.widget().width() <= viewport_width
    for view in dialog.detail_views.values():
        assert view.width() <= viewport_width
    assert value in label_texts(dialog)
    assert value in dialog.entry.export_line()
    assert dialog.detail_views["exception"].toPlainText() == TRACE
