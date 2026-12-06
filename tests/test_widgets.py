from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme
from oeapp.ui.widgets import ColorSwatch, HorizontalSeparatorWidget
from PySide6.QtGui import QColor

from tests.support.pixels import _pixel


def test_filter_swatch_follows_theme(qapp, qtbot):
    apply_theme("dark")
    swatch = ColorSwatch("pos", "N")
    qtbot.addWidget(swatch)
    swatch.show()
    assert (swatch.width(), swatch.height()) == (20, 20)
    dark = swatch.grab().toImage().pixelColor(10, 10)
    apply_theme("light")
    assert swatch.grab().toImage().pixelColor(10, 10) != dark


def test_horizontal_separator_has_no_stylesheet(qapp):
    """The separator is styled by the template, not an inline sheet."""
    sep = HorizontalSeparatorWidget()
    assert sep.styleSheet() == ""
    assert sep.objectName() == "separator"


def test_horizontal_separator_follows_theme_divider(qapp):
    """The separator paints the divider color in dark then light."""
    sep = HorizontalSeparatorWidget()
    sep.resize(60, 10)
    sep.show()
    a, b = QColor(DARK_PALETTE.divider), QColor(LIGHT_PALETTE.divider)
    assert max(abs(x - y) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])) > 40
    for name, pal in (("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)):
        apply_theme(name)
        got = _pixel(sep, 30, sep.height() // 2)
        want = QColor(pal.divider)
        assert all(
            abs(x - y) <= 40 for x, y in zip(got.getRgb()[:3], want.getRgb()[:3])
        )
