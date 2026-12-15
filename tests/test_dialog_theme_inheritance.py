"""Unmocked dialogs inherit the application stylesheet template (ADR 0026)."""

from unittest.mock import patch

import pytest
from oeapp.models.log_entry import LogEntry
from oeapp.ui.dialogs.edit_project import EditProjectDialog
from oeapp.ui.dialogs.log_entry_dialog import LogEntryDialog
from oeapp.ui.dialogs.new_project import NewProjectDialog
from oeapp.ui.dialogs.note_dialog import NoteDialog
from oeapp.ui.dialogs.remembered_annotations_dialog import (
    RememberedAnnotationsDialog,
)
from oeapp.ui.dialogs.restore import RestoreDialog
from oeapp.ui.dialogs.settings import SettingsDialog
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    Palette,
    apply_theme,
    composite,
    contrast_ratio,
)
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from tests.conftest import create_test_project
from tests.support.pixels import _pixel

#: Per-channel tolerance used by the repo's pixel tests.
TOLERANCE = 40


def _near(a: QColor, b: QColor, tol: int = TOLERANCE) -> bool:
    return all(
        abs(x - y) <= tol for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True)
    )


def _dist(a: QColor, b: QColor) -> int:
    return sum(abs(x - y) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True))


def _assert_is_theme_colour(
    got: QColor, expected: str, other: str, what: str, tol: int = TOLERANCE
) -> None:
    """Assert ``got`` is within ``tol`` of ``expected`` and nearer it than ``other``."""
    want = QColor(expected)
    assert _near(got, want, tol), f"{what}: {got.name()} not near {expected}"
    assert _dist(got, want) < _dist(got, QColor(other)), (
        f"{what}: {got.name()} is closer to the other theme's {other}"
    )


def _keep(dialog, owner):
    # The builder object owns the dialog's widgets; pin it to the dialog so a
    # PySide temporary is not garbage-collected mid-test.
    dialog._owner = owner
    return dialog


def settings_dialog_built(mock_main_window, db_session):
    owner = SettingsDialog(mock_main_window)
    owner.build()
    return _keep(owner.dialog, owner)


def restore_dialog_built(mock_main_window, db_session):
    with patch("oeapp.ui.dialogs.restore.BackupService") as service_cls:
        service_cls.return_value.get_backup_list.return_value = []
        owner = RestoreDialog(mock_main_window)
        owner.build()
    return _keep(owner.dialog, owner)


def note_dialog_built(mock_main_window, db_session):
    project = create_test_project(db_session, name="Test", text="Se cyning")
    sentence = project.sentences[0]
    token = sentence.tokens[0]
    return NoteDialog(
        sentence=sentence,
        start_token_id=token.id,
        end_token_id=token.id,
        note=None,
        session=db_session,
    )


def new_project_dialog_built(mock_main_window, db_session):
    owner = NewProjectDialog(mock_main_window)
    owner.build()
    return _keep(owner.dialog, owner)


def edit_project_dialog_built(mock_main_window, db_session):
    project = create_test_project(db_session, name="Test")
    owner = EditProjectDialog(mock_main_window, project)
    owner.build()
    return _keep(owner.dialog, owner)


def remembered_dialog_built(mock_main_window, db_session):  # noqa: ARG001
    return RememberedAnnotationsDialog(None)


def log_entry_dialog_built(mock_main_window, db_session):  # noqa: ARG001
    return LogEntryDialog(
        LogEntry.from_record({"level": "error", "event": "x", "exception": "a\nb"})
    )


def question_message_box(mock_main_window, db_session):
    return QMessageBox(
        QMessageBox.Icon.Question,
        "Confirm",
        "Proceed?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )


DIALOG_FACTORIES = [
    settings_dialog_built,
    restore_dialog_built,
    note_dialog_built,
    new_project_dialog_built,
    edit_project_dialog_built,
    remembered_dialog_built,
    log_entry_dialog_built,
    question_message_box,
]

MIN_EDIT_HEIGHT = 8

# Restore has no line edit (table only), so it is not required to have one.
INPUT_DIALOGS = (
    settings_dialog_built,
    new_project_dialog_built,
    edit_project_dialog_built,
    remembered_dialog_built,
)

SCHEMES = [
    ("dark", DARK_PALETTE, LIGHT_PALETTE),
    ("light", LIGHT_PALETTE, DARK_PALETTE),
]


@pytest.mark.parametrize(("scheme", "pal", "other"), SCHEMES, ids=["dark", "light"])
@pytest.mark.parametrize("make", DIALOG_FACTORIES, ids=lambda f: f.__name__)
def test_dialog_inherits_background_and_inputs(
    make,
    scheme,
    pal: Palette,
    other: Palette,
    qapp,
    qtbot,
    mock_main_window,
    db_session,
):
    apply_theme(scheme)
    dlg = make(mock_main_window, db_session)
    qtbot.addWidget(dlg)
    dlg.show()
    img = dlg.grab().toImage()
    # (2, 2) sits inside the client area for these dialogs: Qt grabs only the
    # widget's own surface, with no native frame, and the template draws no
    # dialog border. Tight tolerance: QPalette Window differs from
    # palette.dialog by only ~10 per channel, so only the QSS rule yields it.
    _assert_is_theme_colour(
        img.pixelColor(2, 2), pal.dialog, other.dialog, "dialog bg", tol=3
    )
    checked = 0
    for edit in dlg.findChildren(QLineEdit):
        if not edit.isVisible() or edit.height() < MIN_EDIT_HEIGHT:
            continue
        assert edit.styleSheet() == ""
        # The line edit inside a spin box / combo box is drawn by its parent
        # control, so sample the control's own surface instead.
        host = edit.parentWidget()
        target = host if isinstance(host, QAbstractSpinBox | QComboBox) else edit
        if target.objectName() == "stepper_spin":
            # The Stepper frame, not its borderless spin box, draws the border.
            target = target.parentWidget()
        # The 1px border exists only through the QSS rule (QPalette Base ==
        # input paints the fill without it): sample the left edge, mid-height.
        target.clearFocus()  # a focused edit draws the accent border instead
        _assert_is_theme_colour(
            _pixel(target, 0, target.height() // 2),
            pal.input_border,
            other.input_border,
            "input border",
            tol=3,
        )
        # Fill sampled near the top edge: clear of border, radius and glyphs.
        _assert_is_theme_colour(
            _pixel(target, 10, 4), pal.input, other.input, "input bg"
        )
        checked += 1
    if make in INPUT_DIALOGS:
        assert checked >= 1, "no QLineEdit was actually checked"


def _ok_rect_pixels(dlg: QWidget, ok: QWidget) -> tuple[QImage, QPoint]:
    return dlg.grab().toImage(), ok.mapTo(dlg, QPoint(0, 0))


def _text_colour(img: QImage, origin: QPoint, ok: QWidget, fill: QColor) -> QColor:
    """Return the label colour: the inner-button pixel farthest from the fill."""
    # Inset so rounded-corner pixels (dialog background) and the border are
    # not mistaken for the label; the farthest pixel is fully-covered glyph ink.
    best = fill
    for x in range(6, ok.width() - 6):
        for y in range(4, ok.height() - 4):
            px = img.pixelColor(origin.x() + x, origin.y() + y)
            if _dist(px, fill) > _dist(best, fill):
                best = px
    return best


@pytest.mark.parametrize(
    ("scheme", "pal", "other", "floor"),
    [
        ("dark", DARK_PALETTE, LIGHT_PALETTE, 4.5),
        # Known sub-AA design pairing (accent/on_accent = 4.26 in light),
        # already flagged to the user: pinned with a floor, not fixed here.
        ("light", LIGHT_PALETTE, DARK_PALETTE, 4.2),
    ],
    ids=["dark", "light"],
)
def test_default_button_renders_primary(
    scheme, pal, other, floor, qapp, qtbot, mock_main_window, db_session
):
    apply_theme(scheme)
    dlg = settings_dialog_built(mock_main_window, db_session)
    qtbot.addWidget(dlg)
    dlg.show()
    ok = dlg.findChild(QPushButton, "prefs_save")
    img, origin = _ok_rect_pixels(dlg, ok)
    fill = img.pixelColor(origin.x() + ok.width() // 2, origin.y() + 3)
    _assert_is_theme_colour(fill, pal.accent, other.accent, "default button fill")
    text = _text_colour(img, origin, ok, fill)
    assert contrast_ratio(text, fill) >= floor


def _selected_fill(pal: Palette) -> QColor:
    """Expected selected-row colour: the template's accent tint over input."""
    return composite(QColor(pal.input), pal.tint(QColor(pal.accent)))


@pytest.mark.parametrize(("scheme", "pal", "other"), SCHEMES, ids=["dark", "light"])
def test_list_selection_uses_template_tint(scheme, pal, other, qapp, qtbot):
    apply_theme(scheme)
    dlg = QDialog()
    lst = QListWidget(dlg)
    lst.addItems(["one", "two", "three"])
    QVBoxLayout(dlg).addWidget(lst)
    qtbot.addWidget(dlg)
    dlg.show()
    lst.setCurrentRow(1)
    row = lst.visualItemRect(lst.item(1))
    img = lst.viewport().grab().toImage()
    # Right-hand part of the row: clear of the label glyphs.
    sel = img.pixelColor(row.right() - 10, row.center().y())
    assert _near(sel, _selected_fill(pal), 3), sel.name()
    other_sel = _selected_fill(other)
    assert _dist(sel, _selected_fill(pal)) < _dist(sel, other_sel)


@pytest.mark.parametrize(("scheme", "pal", "other"), SCHEMES, ids=["dark", "light"])
def test_table_gridlines_are_transparent(scheme, pal, other, qapp, qtbot):
    apply_theme(scheme)
    dlg = QDialog()
    model = QStandardItemModel(3, 3)
    for r in range(3):
        for c in range(3):
            model.setItem(r, c, QStandardItem(f"{r}{c}"))
    table = QTableView(dlg)
    table.setModel(model)
    QVBoxLayout(dlg).addWidget(table)
    qtbot.addWidget(dlg)
    dlg.show()
    img = table.viewport().grab().toImage()
    x = table.columnViewportPosition(1) - 1
    y = table.rowViewportPosition(0) + table.rowHeight(0) // 2 + 8
    line = img.pixelColor(x, y)
    # gridline-color: transparent leaves the gridline showing the view fill.
    _assert_is_theme_colour(line, pal.input, other.input, "grid line", tol=3)
    xr = table.columnViewportPosition(0) + 5
    yb = table.rowViewportPosition(1) - 1
    below = img.pixelColor(xr, yb)
    _assert_is_theme_colour(below, pal.input, other.input, "grid line", tol=3)
