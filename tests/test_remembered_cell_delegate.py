"""Tests for RememberedCellDelegate."""
# ruff: noqa: S101, PLR2004

from __future__ import annotations

import pytest
from oeapp.models.qt.remembered_annotation_table_model import (
    RememberedAnnotationTableModel,
    RememberedRow,
)
from oeapp.ui.dialogs.open_project_list import ProjectRowDelegate
from oeapp.ui.dialogs.remembered_cell_delegate import RememberedCellDelegate
from oeapp.ui.theming import OE_FAMILY, composite, theme
from PySide6.QtCore import QEvent, QPoint, QRect
from PySide6.QtGui import QColor, QFont, QHelpEvent, QImage, QPainter
from PySide6.QtWidgets import QListView, QStyle, QStyleOptionViewItem, QToolTip

#: Qt needs the shared application fixture.
pytestmark = pytest.mark.usefixtures("qapp")

#: Cell widths used by the render helper, one per column.
WIDTHS = (110, 70, 140, 110, 240)


def _model(*rows: RememberedRow) -> RememberedAnnotationTableModel:
    """Build a model with the given rows (two defaults when none)."""
    model = RememberedAnnotationTableModel()
    model.reload_rows(
        rows
        or (
            RememberedRow(1, "cyning", "N", "m. a-stem", "cyn", "king"),
            RememberedRow(2, "wesan", "V", "anomalous", "", "to be"),
        )
    )
    return model


def _option(
    column: int, widths: tuple[int, ...] = WIDTHS, *, selected: bool = False
) -> QStyleOptionViewItem:
    """Build a style option covering one cell."""
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, widths[column], RememberedCellDelegate.ROW_HEIGHT)
    option.font = QFont()
    if selected:
        option.state |= QStyle.StateFlag.State_Selected
    return option


def _render(  # noqa: PLR0913
    delegate: RememberedCellDelegate,
    model: RememberedAnnotationTableModel,
    row: int,
    column: int,
    *,
    selected: bool = False,
    widths: tuple[int, ...] = WIDTHS,
) -> QImage:
    """Paint one cell over the dialog background and return the image."""
    option = _option(column, widths, selected=selected)
    image = QImage(option.rect.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor(theme().current().dialog))
    painter = QPainter(image)
    delegate.paint(painter, option, model.index(row, column))
    painter.end()
    return image


def _near(a: QColor, b: QColor, tol: int = 2) -> bool:
    """Return whether two colours match within ``tol`` per channel."""
    return (
        abs(a.red() - b.red()) <= tol
        and abs(a.green() - b.green()) <= tol
        and abs(a.blue() - b.blue()) <= tol
    )


@pytest.fixture(params=["dark", "light"])
def themed(request, use_theme) -> str:
    """Run the test in both themes."""
    use_theme(request.param)
    return request.param


@pytest.mark.usefixtures("themed")
def test_badge_fill_matches_token_highlight() -> None:
    """The badge padding equals the tint composited on the row background."""
    delegate = RememberedCellDelegate()
    model = _model()
    image = _render(delegate, model, 0, 1)
    palette = theme().current()
    badge = delegate.badge_rect(image.rect(), 30)
    outside = image.pixelColor(image.width() - 2, 2)
    expected = composite(outside, palette.tint(palette.category_color("pos", "N")))
    sample = image.pixelColor(badge.left() + 3, badge.center().y())
    assert _near(sample, expected)


@pytest.mark.parametrize("code", ["Z", ""])
@pytest.mark.usefixtures("themed")
def test_unknown_pos_code_paints_no_badge(code) -> None:
    """Unknown or empty POS codes paint nothing over the background."""
    delegate = RememberedCellDelegate()
    model = _model(RememberedRow(1, "x", code, "", "", ""))
    image = _render(delegate, model, 0, 1)
    badge = delegate.badge_rect(image.rect(), 30)
    background = QColor(theme().current().dialog)
    assert _near(image.pixelColor(badge.left() + 3, badge.center().y()), background)
    assert _near(image.pixelColor(badge.center().x(), badge.bottom() - 1), background)


@pytest.mark.usefixtures("themed")
def test_selected_row_has_accent_bar_in_first_column_only() -> None:
    """A selected row's accent bar is only in column 0."""
    delegate = RememberedCellDelegate()
    model = _model()
    accent = QColor(theme().current().accent)
    first = _render(delegate, model, 0, 0, selected=True)
    other = _render(delegate, model, 0, 2, selected=True)
    assert _near(first.pixelColor(1, 19), accent)
    assert not _near(other.pixelColor(1, 19), accent)
    assert not _near(first.pixelColor(5, 19), accent)


@pytest.mark.usefixtures("themed")
def test_hover_row_paints_all_cells() -> None:
    """Every column of the hovered row shows the hover colour."""
    delegate = RememberedCellDelegate()
    model = _model()
    delegate.set_hover_row(0)
    hover = QColor(theme().current().row_hover)
    for column in range(5):
        image = _render(delegate, model, 0, column)
        assert _near(image.pixelColor(image.width() - 3, 3), hover)
    other = _render(delegate, model, 1, 0)
    assert not _near(other.pixelColor(other.width() - 3, 3), hover)
    delegate.set_hover_row(-1)
    cleared = _render(delegate, model, 0, 0)
    assert not _near(cleared.pixelColor(cleared.width() - 3, 3), hover)


@pytest.mark.usefixtures("themed")
def test_elided_cell_has_tooltip_only_when_elided(monkeypatch) -> None:
    """The tooltip shows only for elided Summary text; always returns True."""
    delegate = RememberedCellDelegate()
    model = _model(
        RememberedRow(1, "a", "N", "a very long summary that cannot fit", "", "m")
    )
    shown: list[str] = []
    hidden: list[bool] = []
    monkeypatch.setattr(QToolTip, "showText", lambda *a: shown.append(a[1]))
    monkeypatch.setattr(QToolTip, "hideText", lambda: hidden.append(True))
    view = QListView()
    index = model.index(0, 2)

    def fire(width: int) -> bool:
        widths = (110, 70, width, 110, 240)
        event = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5))
        return delegate.helpEvent(event, view, _option(2, widths), index)

    assert fire(60) is True
    assert shown == ["a very long summary that cannot fit"]
    assert not hidden
    shown.clear()
    assert fire(600) is True
    assert not shown
    assert hidden


@pytest.mark.usefixtures("themed")
def test_fonts_by_column() -> None:
    """Each column uses its documented family and size."""
    delegate = RememberedCellDelegate()
    for column in (0, 3):
        font = delegate.font_for(column)
        assert font.family() == OE_FAMILY
        assert font.pixelSize() == 17
    pos = delegate.font_for(1)
    assert pos.pointSizeF() == 11.5
    assert pos.weight() == QFont.Weight.DemiBold
    summary = delegate.font_for(2)
    assert summary.pointSizeF() == 12
    assert summary.isFeatureSet(QFont.Tag("tnum"))
    assert delegate.font_for(4).pointSizeF() == 13


@pytest.mark.usefixtures("themed")
def test_selected_fill_alpha_matches_open_dialog() -> None:
    """The selected fill uses the Open dialog's alpha."""
    delegate = RememberedCellDelegate()
    assert delegate.FILL_ALPHA == ProjectRowDelegate.FILL_ALPHA
    model = _model()
    image = _render(delegate, model, 0, 2, selected=True)
    palette = theme().current()
    fill = QColor(palette.accent)
    fill.setAlpha(ProjectRowDelegate.FILL_ALPHA)
    expected = composite(QColor(palette.dialog), fill)
    assert _near(image.pixelColor(image.width() - 3, 3), expected)


@pytest.mark.usefixtures("themed")
def test_last_row_has_no_divider() -> None:
    """Every row but the last has a divider on its bottom pixel row."""
    delegate = RememberedCellDelegate()
    model = _model()
    divider = QColor(theme().current().divider)
    first = _render(delegate, model, 0, 2)
    last = _render(delegate, model, 1, 2)
    bottom = RememberedCellDelegate.ROW_HEIGHT - 1
    assert _near(first.pixelColor(first.width() - 3, bottom), divider)
    assert not _near(last.pixelColor(last.width() - 3, bottom), divider)


def test_theme_switch_repaints_with_new_colours(use_theme) -> None:
    """The same delegate paints new colours after a theme switch."""
    delegate = RememberedCellDelegate()
    model = _model()
    delegate.set_hover_row(0)
    use_theme("dark")
    dark = _render(delegate, model, 0, 2).pixelColor(130, 3)
    use_theme("light")
    light = _render(delegate, model, 0, 2).pixelColor(130, 3)
    assert _near(light, QColor(theme().current().row_hover))
    assert not _near(dark, light)


def test_size_hint_is_row_height() -> None:
    """The row height is fixed."""
    delegate = RememberedCellDelegate()
    hint = delegate.sizeHint(_option(0), _model().index(0, 0))
    assert hint.height() == 38
    assert hint.width() == 0
