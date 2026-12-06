"""Unit tests for the Scriptorium palette."""

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

from oeapp.ui.theming import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    THEME_KEY,
    migrate_theme_setting,
    normalize_theme_setting,
)

CORE = {  # field: (dark, light)
    "window": ("#14161b", "#f6f3ec"), "title_bar": ("#0f1115", "#e9e5dc"),
    "toolbar": ("#171a20", "#efebe3"), "card": ("#191c22", "#fffdf8"),
    "dialog": ("#1b1e25", "#fbf9f4"), "input": ("#1d2128", "#ffffff"),
    "button": ("#1a1d24", "#ffffff"), "chip": ("#262b35", "#ece7dd"),
    "divider": ("#23272f", "#e3ded3"), "input_border": ("#2c313b", "#d8d2c5"),
    "hover_border": ("#434b5a", "#b9b1a2"), "text_primary": ("#f0ece2", "#24211c"),
    "text_body": ("#e7e4dc", "#2a2722"), "text_secondary": ("#d6d2c8", "#3b3832"),
    "text_modern": ("#c4c9d2", "#4a4740"), "muted": ("#8a919d", "#7d786e"),
    "faint": ("#6f7684", "#9a958b"), "accent": ("#e0a458", "#b06a22"),
    "on_accent": ("#1b1407", "#ffffff"), "positive": ("#6cc4b8", "#2f9488"),
    "danger": ("#e58a7e", "#c0453a"),
}
BLUE, GREEN, YELLOW = ("#4ea8f0", "#2f80c9"), ("#5ec46e", "#3a9a4f"), ("#e6cf3c", "#c9a400")
ORANGE, PINK = ("#f39a3c", "#e07b1f"), ("#ef6f8e", "#d64f73")
CATS = {  # kind: {code: (dark, light)}
    "case": {"n": BLUE, "a": GREEN, "g": YELLOW, "d": ORANGE, "i": PINK},
    "number": {"s": BLUE, "d": GREEN, "pl": PINK, "p": PINK},
    "pos": {"N": BLUE, "A": GREEN, "E": YELLOW, "R": ORANGE, "V": PINK,
            "D": ("#b08cf0", "#8a63d6"), "B": ("#3fc6c6", "#1f9d9d"),
            "C": ("#e05ad0", "#c43ab5"), "I": ("#ff8a7a", "#e0604f"),
            "L": ("#a6d23c", "#7fa81c")},
}


@pytest.mark.parametrize("i,pal", [(0, DARK_PALETTE), (1, LIGHT_PALETTE)])
def test_palette_values(i, pal):
    for field, pair in CORE.items():
        assert getattr(pal, field) == pair[i], field
    for kind, codes in CATS.items():
        for code, pair in codes.items():
            assert pal.category_color(kind, code) == QColor(pair[i])
    assert pal.tint_alpha == (0x80, 0x4D)[i]


def test_is_dark_and_unknown_key():
    assert DARK_PALETTE.is_dark and not LIGHT_PALETTE.is_dark
    with pytest.raises(KeyError):
        DARK_PALETTE.category_color("pos", "X")


def test_tint_keeps_hue_sets_alpha():
    c = DARK_PALETTE.tint(DARK_PALETTE.category_color("case", "n"))
    assert c.alpha() == 0x80 and c.rgb() == QColor("#4ea8f0").rgb()


@pytest.mark.parametrize("stored,want", [
    ("nord", "dark"), ("modern_light", "light"), ("dark", "dark"), ("light", "light"),
    ("system", "system"), ("Dark", "dark"), (" light ", "light"), ("", "system"), ("chartreuse", "system"),
])
def test_normalize(stored, want):
    assert normalize_theme_setting(stored) == want


def test_migrate_rewrites_legacy_value(tmp_path):
    s = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    s.setValue(THEME_KEY, "nord")
    assert migrate_theme_setting(s) == "dark" and s.value(THEME_KEY) == "dark"


def test_migrate_fresh_install_defaults_to_system_without_writing(tmp_path):
    s = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    assert migrate_theme_setting(s) == "system" and not s.contains(THEME_KEY)
