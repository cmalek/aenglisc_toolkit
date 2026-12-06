from oeapp.ui.theming import apply_theme
from oeapp.ui.widgets import ColorSwatch


def test_filter_swatch_follows_theme(qapp, qtbot):
    apply_theme("dark")
    swatch = ColorSwatch("pos", "N")
    qtbot.addWidget(swatch)
    swatch.show()
    assert (swatch.width(), swatch.height()) == (20, 20)
    dark = swatch.grab().toImage().pixelColor(10, 10)
    apply_theme("light")
    assert swatch.grab().toImage().pixelColor(10, 10) != dark
