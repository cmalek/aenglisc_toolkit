"""Unmocked dialogs inherit the application stylesheet template (ADR 0026)."""

from unittest.mock import patch

import pytest
from oeapp.ui.dialogs.new_project import NewProjectDialog
from oeapp.ui.dialogs.note_dialog import NoteDialog
from oeapp.ui.dialogs.restore import RestoreDialog
from oeapp.ui.dialogs.settings import SettingsDialog
from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    Palette,
    apply_theme,
    contrast_ratio,
)
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
    QWidget,
)

from tests.conftest import create_test_project
from tests.support.pixels import _pixel

#: Per-channel tolerance used by the repo's pixel tests.
TOLERANCE = 40


def _near(a: QColor, b: QColor) -> bool:
    return all(abs(x - y) <= TOLERANCE for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True))


def _dist(a: QColor, b: QColor) -> int:
    return sum(abs(x - y) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True))


def _assert_is_theme_colour(
    got: QColor, expected: str, other: str, what: str
) -> None:
    """Assert ``got`` is within tolerance of ``expected`` and closer to it than ``other``."""
    want = QColor(expected)
    assert _near(got, want), f"{what}: {got.name()} not near {expected}"
    assert _dist(got, want) < _dist(got, QColor(other)), (
        f"{what}: {got.name()} is closer to the other theme's {other}"
    )


class _Holder:
    """Keeps the builder object (which owns the dialog) alive with the dialog."""


def _keep(dialog, owner):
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
    question_message_box,
]

SCHEMES = [("dark", DARK_PALETTE, LIGHT_PALETTE), ("light", LIGHT_PALETTE, DARK_PALETTE)]


@pytest.mark.parametrize(("scheme", "pal", "other"), SCHEMES, ids=["dark", "light"])
@pytest.mark.parametrize("make", DIALOG_FACTORIES, ids=lambda f: f.__name__)
def test_dialog_inherits_background_and_inputs(
    make, scheme, pal: Palette, other: Palette, qapp, qtbot, mock_main_window, db_session
):
    apply_theme(scheme)
    dlg = make(mock_main_window, db_session)
    qtbot.addWidget(dlg)
    dlg.show()
    img = dlg.grab().toImage()
    # (2, 2) sits inside the client area for these dialogs: Qt grabs only the
    # widget's own surface, with no native frame, and the template draws no
    # dialog border.
    _assert_is_theme_colour(img.pixelColor(2, 2), pal.dialog, other.dialog, "dialog bg")
    for edit in dlg.findChildren(QLineEdit):
        if not edit.isVisible() or edit.height() < 8:
            continue
        assert edit.styleSheet() == ""
        # The line edit inside a spin box / combo box is drawn by its parent
        # control, so sample the control's own surface instead. Sampled near the
        # top edge (10, 4): clear of the border, corner radius and glyphs.
        host = edit.parentWidget()
        target = host if isinstance(host, QAbstractSpinBox | QComboBox) else edit
        _assert_is_theme_colour(
            _pixel(target, 10, 4), pal.input, other.input, "input bg"
        )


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
    ok = dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    img, origin = _ok_rect_pixels(dlg, ok)
    fill = img.pixelColor(origin.x() + ok.width() // 2, origin.y() + 3)
    _assert_is_theme_colour(fill, pal.accent, other.accent, "default button fill")
    text = _text_colour(img, origin, ok, fill)
    assert contrast_ratio(text, fill) >= floor
    QApplication.processEvents()
