"""Tests for the Remembered Annotations dialog (table view over a proxy)."""
# ruff: noqa: S101, PLR2004, ARG001, ARG005

from __future__ import annotations

import pytest
from oeapp.db import get_runtime_session
from oeapp.models import RememberedAnnotation
from oeapp.services.glossary import Glossary
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.dialogs.remembered_annotations_dialog import RememberedAnnotationsDialog
from oeapp.ui.screen_fit import ScreenFit
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox

NO_ENTRIES = "No remembered annotations in this scope."
NO_MATCH = "No entries match the filter."


def _save(token: str, **fields: str) -> RememberedAnnotation:
    return RememberedAnnotationService().save_entry(
        token_text=token, project_id=None, field_data={"pos": "N", **fields}
    )


@pytest.fixture
def three(db_session):
    """Three global entries with distinct spellings."""
    _save("ġiefu", modern_english_meaning="gift")
    _save("god", modern_english_meaning="GOOD")
    _save("þing", modern_english_meaning="thing")


def _dialog(qtbot) -> RememberedAnnotationsDialog:
    dialog = RememberedAnnotationsDialog(None)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog


def _tokens(dialog) -> list[str]:
    proxy = dialog.proxy
    return [proxy.index(r, 0).data() for r in range(proxy.rowCount())]


def _click_token_header(dialog) -> None:
    header = dialog.table.horizontalHeader()
    x = header.sectionViewportPosition(0) + header.sectionSize(0) // 2
    QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, 5))


def test_filter_matches_any_column_case_insensitively(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.setText("GIEFU")
    assert _tokens(dialog) == ["ġiefu"]
    dialog.filter_edit.setText("giefu")
    assert _tokens(dialog) == ["ġiefu"]
    # Stored column text is upper case ("GOOD"); a lower-case query still hits.
    dialog.filter_edit.setText("good")
    assert _tokens(dialog) == ["god"]


def test_filter_folds_old_english(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.setText("gōd")
    assert _tokens(dialog) == ["god"]


@pytest.mark.parametrize("text", ["(", "*", "["])
def test_filter_with_regex_metacharacters_is_literal(qtbot, three, text) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.setText(text)
    assert dialog.proxy.rowCount() == 0


def test_empty_states(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    assert dialog.empty_label.text() == NO_ENTRIES
    assert dialog.empty_label.isVisible()
    assert not dialog.table.isVisible()

    entry = _save("god")
    dialog._reload_entries()
    assert not dialog.empty_label.isVisible()
    assert dialog.table.isVisible()

    dialog.filter_edit.setText("zzz")
    assert dialog.empty_label.text() == NO_MATCH
    assert dialog.empty_label.isVisible()
    assert not dialog.table.isVisible()
    assert dialog.filter_edit.isVisible()

    dialog.filter_edit.clear()
    assert dialog.table.isVisible()
    assert not dialog.empty_label.isVisible()

    # Filter matches the only entry, then it is deleted: no entries remain.
    dialog.filter_edit.setText("god")
    dialog.table.setCurrentIndex(dialog.proxy.index(0, 0))
    entry.delete()
    db_session.commit()
    dialog._reload_entries()
    assert dialog.empty_label.text() == NO_ENTRIES
    assert dialog.empty_label.isVisible()


def test_sort_by_token_uses_oe_collation(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    tokens = ["ġiefu", "god", "þing"]
    expected = sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))
    assert _tokens(dialog) == expected  # default: Token ascending
    _click_token_header(dialog)
    assert _tokens(dialog) == expected[::-1]
    _click_token_header(dialog)
    assert _tokens(dialog) == expected


def _filtered_descending(dialog) -> None:
    dialog.filter_edit.setText("i")  # ġiefu + þing, not god
    dialog.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)


def test_selected_entry_maps_through_proxy(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    _filtered_descending(dialog)
    assert dialog.proxy.rowCount() == 2
    dialog.table.setCurrentIndex(dialog.proxy.index(0, 0))
    assert dialog._selected_entry().token_text == dialog.proxy.index(0, 0).data()
    dialog.table.setCurrentIndex(dialog.proxy.index(1, 0))
    assert dialog._selected_entry().token_text == dialog.proxy.index(1, 0).data()


def test_delete_selected_acts_on_clicked_row_when_filtered_and_sorted(
    qtbot, three, monkeypatch
) -> None:
    dialog = _dialog(qtbot)
    _filtered_descending(dialog)
    clicked = dialog.proxy.index(0, 0).data()
    dialog.table.setCurrentIndex(dialog.proxy.index(0, 0))
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    dialog._delete_selected()
    left = {
        e.token_text
        for e in RememberedAnnotation.list_for_scope(
            None, session=get_runtime_session()
        )
    }
    assert left == {"ġiefu", "god", "þing"} - {clicked}
    assert clicked in {"ġiefu", "þing"}


def test_selected_entry_after_reload_is_none(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.table.setCurrentIndex(dialog.proxy.index(0, 0))
    assert dialog._selected_entry() is not None
    dialog._reload_entries()
    assert dialog._selected_entry() is None


def test_edit_while_filtered_keeps_filter_and_sort(qtbot, three, monkeypatch) -> None:
    dialog = _dialog(qtbot)
    _filtered_descending(dialog)
    order_before = _tokens(dialog)
    edited = dialog.proxy.index(0, 0).data()
    dialog.table.setCurrentIndex(dialog.proxy.index(0, 0))

    def fake_exec(self) -> bool:
        self.remembered_annotation.modern_english_meaning = "changed"
        return True

    monkeypatch.setattr(AnnotationModal, "exec", fake_exec)
    dialog._edit_selected()
    header = dialog.table.horizontalHeader()
    assert dialog.filter_edit.text() == "i"
    assert header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
    assert _tokens(dialog) == order_before
    assert dialog.proxy.rowCount() == 2
    # The edit was saved and the table reloaded: the edited row shows the new
    # meaning, and the other row is untouched.
    meaning = {
        dialog.proxy.index(r, 0).data(): dialog.proxy.index(r, 4).data()
        for r in range(dialog.proxy.rowCount())
    }
    assert meaning[edited] == "changed"
    assert [v for k, v in meaning.items() if k != edited] != ["changed"]


def test_escape_clears_filter_then_closes(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.setText("giefu")
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.filter_edit.text() == ""
    assert dialog.isVisible()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert not dialog.isVisible()


def test_filter_box_first_in_focus_chain(qtbot, three) -> None:
    dialog = RememberedAnnotationsDialog(None)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    qtbot.waitUntil(lambda: dialog.focusWidget() is dialog.filter_edit)
    assert dialog.filter_edit.accessibleName() == "Filter remembered annotations"


def test_dialog_geometry_is_clamped_to_screen(qtbot, three, monkeypatch) -> None:
    monkeypatch.setattr(
        ScreenFit,
        "for_widget",
        classmethod(lambda cls, widget: ScreenFit(QRect(0, 0, 600, 400))),
    )
    dialog = _dialog(qtbot)
    assert dialog.width() <= int(600 * 0.9)
    assert dialog.height() <= int(400 * 0.9)
