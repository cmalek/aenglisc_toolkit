"""Tests for the Remembered Annotations dialog (table view over a proxy)."""
# ruff: noqa: S101, PLR2004, ARG001, ARG005

from __future__ import annotations

import re
from pathlib import Path

import oeapp
import pytest
from oeapp.db import get_runtime_session
from oeapp.models import RememberedAnnotation
from oeapp.models.qt.remembered_annotation_proxy import RememberedAnnotationProxy
from oeapp.models.qt.remembered_annotation_table_model import RememberedRow
from oeapp.services.glossary import Glossary
from oeapp.services.remembered_annotation_service import RememberedAnnotationService
from oeapp.ui.dialogs.annotation_modal import AnnotationModal
from oeapp.ui.dialogs.remembered_annotations_dialog import RememberedAnnotationsDialog
from oeapp.ui.dialogs.remembered_cell_delegate import RememberedCellDelegate
from oeapp.ui.highlight_categories import POS_CATEGORIES
from oeapp.ui.screen_fit import ScreenFit
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, composite
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QTableView,
)

from tests.support.pixels import _pixel

NO_ENTRIES = "No remembered annotations in this scope."
NO_MATCH = "No entries match the filter."
GLOBAL_HELP = (
    "Shared by every project. Applied when you choose Tools → Apply "
    "Remembered Annotations."
)
PROJECT_HELP = (
    "All remembered annotations (Project and Global) are applied when you "
    "choose Tools → Apply Remembered Annotations."
)
QSS = Path(oeapp.__file__).parent / "themes" / "default.qss"
PALETTES = {"dark": DARK_PALETTE, "light": LIGHT_PALETTE}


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


def _dialog(qtbot, project_id: int | None = None) -> RememberedAnnotationsDialog:
    dialog = RememberedAnnotationsDialog(project_id)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog


def _tokens(dialog) -> list[str]:
    proxy = dialog.proxy
    return [proxy.index(r, 0).data() for r in range(proxy.rowCount())]


def _click_header(dialog, section: int = 0) -> None:
    header = dialog.table.horizontalHeader()
    x = header.sectionViewportPosition(section) + header.sectionSize(section) // 2
    QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, 5))


def _near(a: QColor, b: QColor, tol: int = 4) -> bool:
    return (
        abs(a.red() - b.red()) <= tol
        and abs(a.green() - b.green()) <= tol
        and abs(a.blue() - b.blue()) <= tol
    )


def _dialog_pixel(dialog, widget, point: QPoint) -> QColor:
    """Sample the dialog's own rendering at a point of a child widget."""
    return dialog.grab().toImage().pixelColor(widget.mapTo(dialog, point))


def _rows(count: int) -> list[RememberedRow]:
    return [
        RememberedRow(i + 1, f"word{i:03d}", "N", "strong m", "root", "meaning")
        for i in range(count)
    ]


def _pos_action(dialog, name: str):
    return next(a for a in dialog.filter_bar.pos_menu.actions() if a.text() == name)


# Filtering ------------------------------------------------------------------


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


def test_proxy_is_the_remembered_proxy(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    assert isinstance(dialog.proxy, RememberedAnnotationProxy)
    assert dialog.filter_edit is dialog.filter_bar.search


def test_filter_ignores_summary_and_pos_letter(qtbot, db_session) -> None:
    # No "n" in token or meaning, so "N" can only hit the stored POS letter.
    _save("god", modern_english_meaning="good", gender="m", case="a")
    dialog = _dialog(qtbot)
    summary = dialog.proxy.index(0, 2).data()
    assert summary  # the row has a summary to (not) match
    dialog.filter_edit.setText(summary.split()[0])
    assert dialog.proxy.rowCount() == 0
    dialog.filter_edit.setText("N")
    assert dialog.proxy.rowCount() == 0
    dialog.filter_edit.setText("good")
    assert _tokens(dialog) == ["god"]


def test_filter_folds_ae_thorn(qtbot, db_session) -> None:
    _save("ǣr", modern_english_meaning="before")
    _save("æþele", modern_english_meaning="noble")
    dialog = _dialog(qtbot)
    dialog.filter_edit.setText("aer")
    assert _tokens(dialog) == ["ǣr"]
    dialog.filter_edit.setText("aethele")
    assert _tokens(dialog) == ["æþele"]


# Header, help line, titles ----------------------------------------------------


@pytest.mark.parametrize(
    ("project_id", "title", "help_text"),
    [
        (None, "Global Remembered Annotations", GLOBAL_HELP),
        (1, "Project Remembered Annotations", PROJECT_HELP),
    ],
)
def test_titles_and_heading_by_scope(
    qtbot, db_session, project_id, title, help_text
) -> None:
    dialog = _dialog(qtbot, project_id)
    assert dialog.windowTitle() == title
    assert dialog.heading_label.text() == "Remembered annotations"
    assert dialog.help_label.text() == help_text
    assert dialog.objectName() == "remembered_dialog"


def test_help_line_text_global_exact(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    assert dialog.help_label.text() == GLOBAL_HELP


def test_fonts_set_in_code(qtbot, db_session, use_theme) -> None:
    dialog = _dialog(qtbot)

    def check() -> None:
        heading = dialog.heading_label.font()
        assert heading.pixelSize() == 18
        assert heading.weight() == QFont.Weight.DemiBold
        assert dialog.help_label.font().pixelSize() == 12
        assert dialog.filter_edit.font().pointSizeF() == 13.5
        assert dialog.filter_edit.height() == 36
        header = dialog.table.horizontalHeader()
        font = header.font()
        assert font.pixelSize() == 11
        assert font.weight() == QFont.Weight.DemiBold
        assert font.capitalization() == QFont.Capitalization.AllUppercase
        assert font.letterSpacingType() == QFont.SpacingType.PercentageSpacing
        assert font.letterSpacing() == 108
        # The sections paint with the viewport's font.
        painted = header.viewport().font()
        assert painted.capitalization() == QFont.Capitalization.AllUppercase
        assert painted.pixelSize() == 11
        assert painted.letterSpacing() == 108
        assert header.height() == 34
        assert header.minimumHeight() == header.maximumHeight() == 34

    check()
    use_theme("light")
    check()
    use_theme("dark")
    check()


# Table ----------------------------------------------------------------------


def test_table_is_frameless_gridless_with_fixed_38px_rows(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    table = dialog.table
    assert table.showGrid() is False
    assert table.alternatingRowColors() is False
    assert not table.verticalHeader().isVisible()
    assert table.verticalHeader().defaultSectionSize() == 38
    assert table.rowHeight(0) == 38
    assert table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert isinstance(table.itemDelegate(), RememberedCellDelegate)


def test_table_view_flags(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    table = dialog.table
    vertical = table.verticalHeader()
    assert table.frameShape() == QFrame.Shape.NoFrame
    assert vertical.minimumSectionSize() == 38
    assert vertical.sectionResizeMode(0) == QHeaderView.ResizeMode.Fixed
    assert table.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel
    assert table.wordWrap() is False
    assert table.hasMouseTracking()
    header = table.horizontalHeader()
    for column in range(4):
        assert header.sectionResizeMode(column) == QHeaderView.ResizeMode.Interactive


def test_column_widths_and_header_height(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    header = dialog.table.horizontalHeader()
    assert [header.sectionSize(c) for c in range(4)] == [110, 70, 140, 110]
    assert header.sectionResizeMode(4) == QHeaderView.ResizeMode.Stretch
    assert header.height() == 34
    used = sum(header.sectionSize(c) for c in range(5))
    assert used == header.viewport().width()


def test_default_sort_is_token_ascending(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    header = dialog.table.horizontalHeader()
    assert header.sortIndicatorSection() == 0
    assert header.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder
    assert dialog.proxy.headerData(0, Qt.Orientation.Horizontal) == "Token ▴"


def test_clicking_header_sorts_and_flips_glyph(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    _click_header(dialog, 0)
    assert dialog.proxy.headerData(0, Qt.Orientation.Horizontal) == "Token ▾"
    _click_header(dialog, 3)
    assert dialog.proxy.headerData(3, Qt.Orientation.Horizontal) == "Root ▴"
    assert dialog.proxy.headerData(0, Qt.Orientation.Horizontal) == "Token"


def test_sort_by_token_uses_oe_collation(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    tokens = ["ġiefu", "god", "þing"]
    expected = sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))
    assert _tokens(dialog) == expected  # default: Token ascending
    _click_header(dialog)
    assert _tokens(dialog) == expected[::-1]
    _click_header(dialog)
    assert _tokens(dialog) == expected


# Part of speech filter --------------------------------------------------------


def test_pos_menu_lists_all_plus_ten_with_full_names(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    actions = dialog.filter_bar.pos_menu.actions()
    names = [a.text() for a in actions]
    assert names == ["All"] + [c.name for c in POS_CATEGORIES]
    assert "Determiner/Article" in names
    assert all(a.isCheckable() for a in actions)
    assert actions[0].isChecked()
    assert all(a.actionGroup() is actions[0].actionGroup() for a in actions)
    assert actions[0].actionGroup().isExclusive()


def test_pos_menu_filters_and_combines_with_text(qtbot, db_session) -> None:
    _save("god", modern_english_meaning="good")
    _save("gān", pos="V", modern_english_meaning="go")
    _save("gold", modern_english_meaning="gold")
    dialog = _dialog(qtbot)
    _pos_action(dialog, "Verb").trigger()
    assert _tokens(dialog) == ["gān"]
    _pos_action(dialog, "Noun").trigger()
    assert sorted(_tokens(dialog)) == ["god", "gold"]
    dialog.filter_edit.setText("gol")
    assert _tokens(dialog) == ["gold"]
    _pos_action(dialog, "Adverb").trigger()
    assert dialog.proxy.rowCount() == 0
    assert dialog.empty_label.text() == NO_MATCH
    assert dialog.empty_label.isVisible()
    _pos_action(dialog, "All").trigger()
    assert _tokens(dialog) == ["gold"]


def test_pos_control(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    bar = dialog.filter_bar
    assert bar.pos_button.accessibleName() == "Filter by part of speech"
    assert bar.pos_label.text() == "Part of speech:"
    assert bar.pos_label.buddy() is bar.pos_button
    assert bar.pos_button.text() == "All ▾"
    assert bar.pos_button.property("variant") == "sort"
    assert bar.pos_button.popupMode() == bar.pos_button.ToolButtonPopupMode.InstantPopup
    assert bar.pos_button.isEnabled()  # no entries at all
    seen: list[object] = []
    bar.pos_changed.connect(seen.append)
    _pos_action(dialog, "Noun").trigger()
    assert bar.pos_button.text() == "Noun ▾"
    _pos_action(dialog, "All").trigger()
    assert seen == ["N", None]


@pytest.mark.parametrize(("start", "end"), [("dark", "light"), ("light", "dark")])
def test_pos_swatches_follow_theme(qtbot, db_session, use_theme, start, end) -> None:
    use_theme(start)
    dialog = _dialog(qtbot)

    def swatch(name: str) -> QColor:
        icon = _pos_action(dialog, name).icon()
        image = icon.pixmap(12, 12).toImage()
        return image.pixelColor(image.width() // 2, image.height() // 2)

    assert _near(swatch("Noun"), PALETTES[start].category_color("pos", "N"), 2)
    use_theme(end)
    assert _near(swatch("Noun"), PALETTES[end].category_color("pos", "N"), 2)
    assert _near(swatch("Verb"), PALETTES[end].category_color("pos", "V"), 2)


# Search field ---------------------------------------------------------------


def test_search_field_contract(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    search = dialog.filter_edit
    assert search.placeholderText() == "Filter by token, root or meaning…"
    assert search.accessibleName() == "Filter remembered annotations"
    assert search.isClearButtonEnabled()
    assert search.height() == 36
    assert search.actions()  # the leading search icon


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_search_focused_on_open_with_accent_border(
    qtbot, db_session, use_theme, scheme
) -> None:
    use_theme(scheme)
    dialog = RememberedAnnotationsDialog(None)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    qtbot.waitUntil(lambda: dialog.focusWidget() is dialog.filter_edit)
    edit = dialog.filter_edit
    qtbot.waitUntil(edit.hasFocus)
    border = _pixel(edit, 0, edit.height() // 2)
    assert _near(border, QColor(PALETTES[scheme].accent), 6), border.name()


def test_filter_box_first_in_focus_chain(qtbot, three) -> None:
    dialog = RememberedAnnotationsDialog(None)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    qtbot.waitUntil(lambda: dialog.focusWidget() is dialog.filter_edit)
    assert dialog.filter_edit.accessibleName() == "Filter remembered annotations"


# Footer ---------------------------------------------------------------------


def test_new_is_primary_edit_secondary_delete_danger_close_default(
    qtbot, db_session
) -> None:
    dialog = _dialog(qtbot)
    expected = {
        "new_button": ("+ New", "primary"),
        "edit_button": ("Edit…", "secondary"),
        "delete_button": ("Delete", "danger-text"),
        "close_button": ("Close", "secondary"),
    }
    for name, (text, variant) in expected.items():
        button = getattr(dialog, name)
        assert button.text() == text, name
        assert button.property("variant") == variant, name
        assert button.parentWidget() is dialog.footer, name
    assert dialog.close_button.isDefault()
    for name in ("new_button", "edit_button", "delete_button"):
        assert getattr(dialog, name).autoDefault(), name
        assert not getattr(dialog, name).isDefault(), name
    assert dialog.footer.objectName() == "remembered_footer"


def test_footer_padding_and_buttons_minimum_size_clamped(
    qtbot, db_session, monkeypatch
) -> None:
    dialog = _dialog(qtbot)
    layout = dialog.footer.layout()
    assert layout is not None
    margins = layout.contentsMargins()
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
        20,
        12,
        20,
        12,
    )
    for button in (
        dialog.new_button,
        dialog.edit_button,
        dialog.delete_button,
        dialog.close_button,
    ):
        assert button.height() == 36
        assert button.font().pointSizeF() == 13.5
    monkeypatch.setattr(
        ScreenFit,
        "for_widget",
        classmethod(lambda cls, widget: ScreenFit(QRect(0, 0, 600, 400))),
    )
    small = _dialog(qtbot)
    assert small.minimumWidth() <= 600
    assert small.minimumHeight() <= 400


def test_dialog_geometry_is_clamped_to_screen(qtbot, three, monkeypatch) -> None:
    monkeypatch.setattr(
        ScreenFit,
        "for_widget",
        classmethod(lambda cls, widget: ScreenFit(QRect(0, 0, 600, 400))),
    )
    dialog = _dialog(qtbot)
    assert dialog.width() <= int(600 * 0.9)
    assert dialog.height() <= int(400 * 0.9)


def test_dialog_default_size_is_920_by_600(qtbot, three, monkeypatch) -> None:
    monkeypatch.setattr(
        ScreenFit,
        "for_widget",
        classmethod(lambda cls, widget: ScreenFit(QRect(0, 0, 2000, 1400))),
    )
    dialog = _dialog(qtbot)
    assert (dialog.width(), dialog.height()) == (920, 600)


def test_return_in_search_field_never_closes_dialog(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Return)
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Enter)
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_return_in_search_field_edits_selected(qtbot, three, monkeypatch) -> None:
    dialog = _dialog(qtbot)
    opened: list[str] = []
    monkeypatch.setattr(
        dialog, "_open_editor", lambda entry: opened.append(entry.token_text)
    )
    dialog.table.selectRow(0)
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Return)
    assert opened == [dialog.proxy.index(0, 0).data()]
    assert dialog.isVisible()


# Empty states, fade, QSS, theme -------------------------------------------------


def test_empty_states_and_fade(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    assert dialog.empty_label.text() == NO_ENTRIES
    assert dialog.empty_label.isVisible()
    assert not dialog.table.isVisible()
    assert not dialog.fade.isVisible()
    assert dialog.filter_bar.isVisible()
    assert dialog.footer.isVisible()

    entry = _save("god")
    dialog._reload_entries()
    assert not dialog.empty_label.isVisible()
    assert dialog.table.isVisible()

    dialog.filter_edit.setText("zzz")
    assert dialog.empty_label.text() == NO_MATCH
    assert dialog.empty_label.isVisible()
    assert not dialog.table.isVisible()
    assert not dialog.fade.isVisible()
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


def test_long_list_shows_fade_until_scrolled_to_bottom(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    dialog.filter_edit.clear()
    dialog.source_model.reload_rows(_rows(500))
    dialog._update_empty_state()
    assert dialog.table.isVisible()
    qtbot.waitUntil(dialog.fade.isVisible)
    assert dialog.fade.parentWidget() is dialog.table.parentWidget()
    bar = dialog.table.verticalScrollBar()
    bar.setValue(bar.maximum())
    assert not dialog.fade.isVisible()
    bar.setValue(0)
    assert dialog.fade.isVisible()


def _qss_rules(text: str) -> list[tuple[str, str]]:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return [
        (m.group(1).strip(), m.group(2))
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text)
    ]


def test_dialog_qss_has_no_font_rules() -> None:
    rules = [
        (sel, body)
        for sel, body in _qss_rules(QSS.read_text())
        if "#remembered_dialog" in sel or "#remembered_footer" in sel
    ]
    assert len(rules) >= 10
    for selector, body in rules:
        assert "font" not in body, selector
    selectors = " ".join(sel for sel, _ in rules)
    for part in (
        "QDialog#remembered_dialog QTableView",
        "QDialog#remembered_dialog QHeaderView::section",
        "QDialog#remembered_dialog QHeaderView::up-arrow",
        "QDialog#remembered_dialog QScrollBar:vertical",
        "QFrame#remembered_footer",
    ):
        assert part in selectors, part
    for selector, _ in rules:
        for single in selector.split(","):
            assert single.strip().startswith("QDialog#remembered_dialog"), single


@pytest.mark.parametrize(("start", "end"), [("dark", "light"), ("light", "dark")])
def test_theme_toggle_restyles_dialog(qtbot, three, use_theme, start, end) -> None:
    use_theme(start)
    dialog = _dialog(qtbot)
    header = dialog.table.horizontalHeader()
    table: QTableView = dialog.table

    def header_fill() -> QColor:
        return _dialog_pixel(dialog, header, QPoint(header.width() - 6, 6))

    def badge_fill(name: str) -> QColor:
        rect = table.visualRect(dialog.proxy.index(0, 1))
        point = QPoint(rect.left() + 3, rect.center().y())
        return _dialog_pixel(dialog, table.viewport(), point)

    for scheme in (start, end):
        use_theme(scheme)
        palette = PALETTES[scheme]
        assert _near(header_fill(), QColor(palette.toolbar), 3), scheme
        hue = palette.category_color("pos", "N")
        expected = composite(QColor(palette.dialog), palette.tint(hue))
        assert _near(badge_fill(scheme), expected, 6), scheme
        assert header.font().pixelSize() == 11
        assert dialog.heading_label.font().pixelSize() == 18
        assert dialog.filter_edit.font().pointSizeF() == 13.5
        assert dialog.new_button.font().pointSizeF() == 13.5


# Selection and actions (kept behaviour) -------------------------------------------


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


def test_delete_still_acts_on_clicked_row_when_filtered_and_sorted(
    qtbot, three, monkeypatch
) -> None:
    dialog = _dialog(qtbot)
    _filtered_descending(dialog)
    clicked = dialog.proxy.index(0, 0).data()
    survivor = dialog.proxy.index(1, 0).data()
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
    # The filter and sort stay; the next visible row is now selected.
    assert dialog.filter_edit.text() == "i"
    assert _tokens(dialog) == [survivor]
    assert _selected_token(dialog) == survivor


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


# Hover ----------------------------------------------------------------------


def _hover_row_2(qtbot, dialog) -> QRect:
    dialog.source_model.reload_rows(_rows(3))
    dialog._update_empty_state()
    viewport = dialog.table.viewport()
    # Start on row 0: a move to where the cursor already is emits nothing.
    QTest.mouseMove(
        viewport, dialog.table.visualRect(dialog.proxy.index(0, 0)).center()
    )
    rect = dialog.table.visualRect(dialog.proxy.index(2, 0))
    QTest.mouseMove(viewport, rect.center())
    qtbot.waitUntil(lambda: dialog.delegate._hover_row == 2)
    return rect


def test_moving_below_last_row_clears_hover(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    rect = _hover_row_2(qtbot, dialog)
    QTest.mouseMove(
        dialog.table.viewport(), QPoint(rect.center().x(), rect.bottom() + 100)
    )
    qtbot.waitUntil(lambda: dialog.delegate._hover_row == -1)


def test_filter_change_clears_hover(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    _hover_row_2(qtbot, dialog)
    dialog.filter_edit.setText("word001")  # one row left
    assert dialog.proxy.rowCount() == 1
    assert dialog.delegate._hover_row == -1


def test_sort_change_clears_hover(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    _hover_row_2(qtbot, dialog)
    dialog.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    assert dialog.delegate._hover_row == -1


def test_return_uses_current_index_like_selected_entry(
    qtbot, three, monkeypatch
) -> None:
    dialog = _dialog(qtbot)
    opened: list[str] = []
    monkeypatch.setattr(
        dialog, "_open_editor", lambda entry: opened.append(entry.token_text)
    )
    # Qt moving the current row without selecting (as on first focus): the
    # dialog selects it, so the highlight is what Return and _selected_entry use.
    dialog.table.selectionModel().setCurrentIndex(
        dialog.proxy.index(1, 0),
        dialog.table.selectionModel().SelectionFlag.NoUpdate,
    )
    assert _selected_token(dialog) == dialog.proxy.index(1, 0).data()
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Return)
    assert opened == [dialog.proxy.index(1, 0).data()]
    assert dialog.isVisible()


# Keyboard, selection and actions ----------------------------------------------


def _selected_token(dialog) -> str | None:
    """Return the selected row's token; current index and selection agree."""
    index = dialog.table.currentIndex()
    rows = [i.row() for i in dialog.table.selectionModel().selectedRows()]
    if not index.isValid():
        assert rows == []
        return None
    assert rows == [index.row()]
    return dialog.proxy.index(index.row(), 0).data()


def _proxy_row(dialog, token: str) -> int:
    return _tokens(dialog).index(token)


def _actions_enabled(dialog) -> tuple[bool, bool]:
    return dialog.edit_button.isEnabled(), dialog.delete_button.isEnabled()


def _record_editor(dialog, monkeypatch) -> list[str]:
    opened: list[str] = []
    monkeypatch.setattr(
        dialog, "_open_editor", lambda entry: opened.append(entry.token_text)
    )
    return opened


def _answer_delete(monkeypatch, answer) -> list[str]:
    asked: list[str] = []

    def question(parent, title, text, *args, **kwargs):
        asked.append(text)
        return answer

    monkeypatch.setattr(QMessageBox, "question", question)
    return asked


def _row_in_view(dialog, token: str) -> bool:
    rect = dialog.table.visualRect(dialog.proxy.index(_proxy_row(dialog, token), 0))
    return dialog.table.viewport().rect().contains(rect)


def test_return_in_table_edits_selected(qtbot, three, monkeypatch) -> None:
    dialog = _dialog(qtbot)
    opened = _record_editor(dialog, monkeypatch)
    dialog.table.selectRow(1)
    dialog.table.setFocus()
    QTest.keyClick(dialog.table, Qt.Key.Key_Return)
    QTest.keyClick(dialog.table, Qt.Key.Key_Enter)
    token = dialog.proxy.index(1, 0).data()
    assert opened == [token, token]
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_return_with_no_selection_does_nothing(qtbot, three, monkeypatch) -> None:
    dialog = _dialog(qtbot)
    opened = _record_editor(dialog, monkeypatch)
    assert _selected_token(dialog) is None
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Return)
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Enter)
    assert opened == []
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_double_click_opens_editor_once(qtbot, three, monkeypatch) -> None:
    dialog = _dialog(qtbot)
    opened = _record_editor(dialog, monkeypatch)
    viewport = dialog.table.viewport()
    point = dialog.table.visualRect(dialog.proxy.index(1, 0)).center()
    # A real double-click: a click, then the double-click event on the same row.
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseDClick(viewport, Qt.MouseButton.LeftButton, pos=point)
    assert opened == [dialog.proxy.index(1, 0).data()]
    assert dialog.isVisible()


def test_return_on_focused_footer_button_activates_it(
    qtbot, three, monkeypatch
) -> None:
    asked = _answer_delete(monkeypatch, QMessageBox.StandardButton.No)
    created: list[str] = []

    def get_text(*args, **kwargs):
        created.append("asked")
        return "", False

    monkeypatch.setattr(QInputDialog, "getText", get_text)
    dialog = _dialog(qtbot)
    dialog.table.selectRow(0)
    dialog.activateWindow()
    qtbot.waitUntil(dialog.isActiveWindow)
    dialog.delete_button.setFocus()
    qtbot.waitUntil(dialog.delete_button.hasFocus)
    QTest.keyClick(dialog.delete_button, Qt.Key.Key_Return)
    assert len(asked) == 1
    assert dialog.isVisible()
    assert dialog.proxy.rowCount() == 3
    dialog.new_button.setFocus()
    qtbot.waitUntil(dialog.new_button.hasFocus)
    QTest.keyClick(dialog.new_button, Qt.Key.Key_Return)
    assert created == ["asked"]
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_up_down_in_search_field_moves_selection(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    tokens = _tokens(dialog)
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Down)
    assert _selected_token(dialog) == tokens[0]
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Down)
    assert _selected_token(dialog) == tokens[1]
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Down)
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Down)
    assert _selected_token(dialog) == tokens[2]
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Up)
    assert _selected_token(dialog) == tokens[1]
    assert dialog.filter_edit.text() == ""
    assert dialog.focusWidget() is dialog.filter_edit


def test_edit_and_delete_disabled_without_selection(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    assert _actions_enabled(dialog) == (False, False)
    assert dialog.new_button.isEnabled()
    assert dialog.close_button.isEnabled()
    dialog.table.selectRow(1)
    assert _actions_enabled(dialog) == (True, True)
    dialog._select_entry_by_id(None)
    assert _selected_token(dialog) is None
    assert _actions_enabled(dialog) == (False, False)


def test_edit_and_delete_disabled_in_empty_scope(qtbot, db_session) -> None:
    dialog = _dialog(qtbot)
    assert _actions_enabled(dialog) == (False, False)


def test_filter_keeps_visible_selection(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.table.selectRow(_proxy_row(dialog, "þing"))
    dialog.filter_edit.setText("i")  # ġiefu + þing; þing is not the top row
    assert _tokens(dialog)[0] != "þing"
    assert _selected_token(dialog) == "þing"


def test_filter_hiding_selection_selects_top_visible(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.table.selectRow(_proxy_row(dialog, "god"))
    dialog.filter_edit.setText("i")  # hides god
    assert _selected_token(dialog) == _tokens(dialog)[0]
    assert _actions_enabled(dialog) == (True, True)
    _pos_action(dialog, "Verb").trigger()  # hides everything
    assert _selected_token(dialog) is None
    _pos_action(dialog, "All").trigger()
    assert _selected_token(dialog) == _tokens(dialog)[0]


def test_filter_hiding_everything_clears_selection_and_disables_actions(
    qtbot, three
) -> None:
    dialog = _dialog(qtbot)
    dialog.table.selectRow(0)
    dialog.filter_edit.setText("zzz")
    assert dialog.proxy.rowCount() == 0
    assert _selected_token(dialog) is None
    assert _actions_enabled(dialog) == (False, False)
    dialog.filter_edit.clear()
    assert _selected_token(dialog) == _tokens(dialog)[0]
    assert _actions_enabled(dialog) == (True, True)


def _accept_editor(monkeypatch, meaning: str = "changed") -> None:
    def fake_exec(self) -> bool:
        self.remembered_annotation.modern_english_meaning = meaning
        return True

    monkeypatch.setattr(AnnotationModal, "exec", fake_exec)


def test_selection_survives_reload_by_id(qtbot, db_session, monkeypatch) -> None:
    for i in range(30):
        _save(f"word{i:02d}", modern_english_meaning="m")
    dialog = _dialog(qtbot)
    dialog.table.selectRow(_proxy_row(dialog, "word29"))
    dialog.table.verticalScrollBar().setValue(0)
    assert not _row_in_view(dialog, "word29")
    _accept_editor(monkeypatch)
    dialog._edit_selected()
    assert _selected_token(dialog) == "word29"
    row = _proxy_row(dialog, "word29")
    assert dialog.proxy.index(row, 4).data() == "changed"
    qtbot.waitUntil(lambda: _row_in_view(dialog, "word29"))
    assert _actions_enabled(dialog) == (True, True)


def test_selection_follows_new_entry_by_id(qtbot, db_session, monkeypatch) -> None:
    for i in range(30):
        _save(f"word{i:02d}", modern_english_meaning="m")
    dialog = _dialog(qtbot)
    dialog.table.selectRow(0)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("wordzz", True))
    _accept_editor(monkeypatch, "new")
    dialog._create_new()
    assert _selected_token(dialog) == "wordzz"
    qtbot.waitUntil(lambda: _row_in_view(dialog, "wordzz"))
    assert _actions_enabled(dialog) == (True, True)


def test_delete_selects_next_row(qtbot, three, monkeypatch) -> None:
    _answer_delete(monkeypatch, QMessageBox.StandardButton.Yes)
    dialog = _dialog(qtbot)
    first, _middle, last = _tokens(dialog)
    dialog.table.selectRow(1)
    dialog._delete_selected()
    assert _tokens(dialog) == [first, last]
    assert _selected_token(dialog) == last  # the next row
    dialog._delete_selected()
    assert _tokens(dialog) == [first]
    assert _selected_token(dialog) == first  # the previous: it was last
    dialog._delete_selected()
    assert _tokens(dialog) == []
    assert _selected_token(dialog) is None
    assert _actions_enabled(dialog) == (False, False)


def test_delete_asks_for_confirmation_and_cancel_keeps_entry(
    qtbot, three, monkeypatch
) -> None:
    asked = _answer_delete(monkeypatch, QMessageBox.StandardButton.No)
    dialog = _dialog(qtbot)
    dialog.table.selectRow(_proxy_row(dialog, "god"))
    dialog._delete_selected()
    assert asked == ["Delete remembered annotation for 'god'?"]
    assert sorted(_tokens(dialog)) == sorted(["ġiefu", "god", "þing"])
    assert _selected_token(dialog) == "god"


def _click_row(dialog, row: int, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    point = dialog.table.visualRect(dialog.proxy.index(row, 0)).center()
    QTest.mouseClick(
        dialog.table.viewport(), Qt.MouseButton.LeftButton, modifier, point
    )


def test_ctrl_click_deselect_disables_actions(qtbot, three, monkeypatch) -> None:
    asked = _answer_delete(monkeypatch, QMessageBox.StandardButton.Yes)
    dialog = _dialog(qtbot)
    opened = _record_editor(dialog, monkeypatch)
    # Settle activation and focus first: a table taking focus later would
    # (rightly) make its first row current, which is not what is tested here.
    dialog.activateWindow()
    qtbot.waitUntil(dialog.isActiveWindow)
    dialog.table.setFocus()
    qtbot.waitUntil(dialog.table.hasFocus)
    _click_row(dialog, 1)
    assert _selected_token(dialog) == _tokens(dialog)[1]
    _click_row(dialog, 1, Qt.KeyboardModifier.ControlModifier)
    # Deselected stays deselected: nothing current, nothing re-selected.
    qtbot.wait(50)
    assert _selected_token(dialog) is None
    assert not dialog.table.currentIndex().isValid()
    assert _actions_enabled(dialog) == (False, False)
    QTest.keyClick(dialog.table, Qt.Key.Key_Return)
    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Return)
    assert opened == []
    assert _selected_token(dialog) is None
    dialog._delete_selected()
    assert asked == []
    assert dialog.proxy.rowCount() == 3
    # Up/Down start afresh after a deselect.
    QTest.keyClick(dialog.filter_edit, Qt.Key.Key_Down)
    assert _selected_token(dialog) == _tokens(dialog)[0]


def test_ctrl_space_deselect_disables_actions(qtbot, three) -> None:
    dialog = _dialog(qtbot)
    dialog.table.selectRow(1)
    dialog.table.setFocus()
    QTest.keyClick(dialog.table, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
    assert _selected_token(dialog) is None
    assert _actions_enabled(dialog) == (False, False)
