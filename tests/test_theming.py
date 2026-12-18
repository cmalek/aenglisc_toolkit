"""Unit tests for the Scriptorium palette."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from string import Template

import pytest
from oeapp.ui.mixins import AnnotationLookupsMixin
from oeapp.ui.theming import (
    DARK_PALETTE,
    DIM_PALETTE,
    LIGHT_PALETTE,
    THEME_KEY,
    QPaletteBuilder,
    StyleSheetRenderer,
    Theme,
    ThemeAssets,
    apply_theme,
    composite,
    contrast_ratio,
    default_assets_dir,
    migrate_theme_setting,
    normalize_theme_setting,
    set_style_property,
    theme,
)
from PySide6.QtCore import QEvent, QSettings, QStandardPaths, Qt, qInstallMessageHandler
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QPushButton, QWidget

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
    assert pal.tint_alpha == (0x70, 0x4D)[i]


DIM_VALUES = {
    "window": "#2e2b27", "title_bar": "#24221f", "toolbar": "#292723",
    "card": "#34312c", "dialog": "#2e2b27", "input": "#26241f",
    "button": "#34312c", "chip": "#3d3933", "divider": "#3d3934",
    "input_border": "#4a453d", "hover_border": "#6b6458", "row_hover": "#3a3631",
    "text_primary": "#eee8dc", "text_body": "#e6e0d4", "text_secondary": "#d4cdbf",
    "text_modern": "#c9c2b4", "muted": "#a59d8f", "faint": "#8e8679",
    "raised_segment": "#4a453e", "text_heading": "#f4efe4",
    "card_active_outline": "#9a8b73", "tint_alpha": 0x5B,
}


def test_palette_values_dim():
    assert DIM_PALETTE.name == "dim"
    for field, want in DIM_VALUES.items():
        assert getattr(DIM_PALETTE, field) == want, field
    for field in ("accent", "on_accent", "positive", "danger", "categories"):
        assert getattr(DIM_PALETTE, field) == getattr(DARK_PALETTE, field), field


def test_new_fields_match_current_dark_light_rendering():
    for pal in (DARK_PALETTE, LIGHT_PALETTE):
        assert pal.raised_segment == pal.chip
        assert pal.text_heading == pal.text_primary


def test_is_dark_and_unknown_key():
    assert DARK_PALETTE.is_dark and not LIGHT_PALETTE.is_dark
    assert DIM_PALETTE.is_dark
    with pytest.raises(KeyError):
        DARK_PALETTE.category_color("pos", "X")


def test_tint_keeps_hue_sets_alpha():
    c = DARK_PALETTE.tint(DARK_PALETTE.category_color("case", "n"))
    assert c.alpha() == DARK_PALETTE.tint_alpha == 0x70 and c.rgb() == QColor("#4ea8f0").rgb()


@pytest.mark.parametrize("stored,want", [
    ("nord", "dark"), ("modern_light", "light"), ("dark", "dark"), ("light", "light"),
    ("system", "system"), ("dim", "dim"), ("Dim", "dim"), (" DIM ", "dim"), ("Dark", "dark"), (" light ", "light"), ("", "system"), ("chartreuse", "system"),
])
def test_normalize(stored, want):
    assert normalize_theme_setting(stored) == want


def test_migrate_rewrites_legacy_value(tmp_path):
    s = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    s.setValue(THEME_KEY, "nord")
    assert migrate_theme_setting(s) == "dark" and s.value(THEME_KEY) == "dark"


def test_migrate_keeps_dim(tmp_path):
    s = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    s.setValue(THEME_KEY, "dim")
    assert migrate_theme_setting(s) == "dim" and s.value(THEME_KEY) == "dim"


def test_migrate_fresh_install_defaults_to_system_without_writing(tmp_path):
    s = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    assert migrate_theme_setting(s) == "system" and not s.contains(THEME_KEY)


@pytest.mark.parametrize("scheme,want", [
    (Qt.ColorScheme.Light, "light"),
    (Qt.ColorScheme.Dark, "dark"),
    (Qt.ColorScheme.Unknown, "dark"),
])
def test_system_never_resolves_to_dim(qapp, monkeypatch, scheme, want):
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: None)
    monkeypatch.setattr(Theme, "system_scheme", lambda self: scheme)
    assert apply_theme("system") == want


def test_dim_requests_dark_scheme(qapp, monkeypatch):
    asked = []
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: asked.append(s))
    assert apply_theme("dim") == "dim"
    assert asked[-1] == Qt.ColorScheme.Dark
    assert theme().current() is DIM_PALETTE


def test_os_scheme_change_keeps_dim(qapp, monkeypatch):
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: None)
    apply_theme("dim")
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    theme()._on_scheme_changed()
    assert theme().current() is DIM_PALETTE
    assert theme().setting == "dim"


def test_dim_renders_and_writes_own_assets(tmp_path):
    css = StyleSheetRenderer(
        Path("oeapp/themes/default.qss"), ThemeAssets(tmp_path)
    ).render(DIM_PALETTE)
    assert "#4a453e" in css and "#f4efe4" in css
    for name in ("combo-arrow-dim", "check-dim", "spin-up-dim", "spin-down-dim"):
        assert (tmp_path / f"{name}.svg").exists(), name


def test_apply_sets_fusion_palette_and_requests_scheme(qapp, monkeypatch):
    asked = []
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: asked.append(s))
    assert apply_theme("dark") == "dark"
    # With the app-wide sheet installed style().name() is the QStyleSheetStyle
    # proxy's "". Never clear the sheet here: that leaves widgets polished under
    # the old proxy and crashes the next app-wide setStyleSheet.
    assert qapp.styleSheet()
    assert theme()._fusion_set
    assert qapp.palette().color(QPalette.ColorRole.Window) == QColor("#14161b")
    assert qapp.palette().color(QPalette.ColorRole.Highlight) == QColor("#e0a458")
    assert asked[-1] == Qt.ColorScheme.Dark
    apply_theme("light")
    assert asked[-1] == Qt.ColorScheme.Light
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    apply_theme("system")
    assert asked[-1] == Qt.ColorScheme.Unknown


def test_apply_installs_fusion_exactly_once(qapp, monkeypatch):
    """Fusion is requested when not yet set, and not again on later applies."""
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: None)
    calls = []
    real = QApplication.setStyle
    monkeypatch.setattr(
        QApplication, "setStyle", staticmethod(lambda s: (calls.append(s), real(s))[1])
    )
    monkeypatch.setattr(theme(), "_fusion_set", False)
    apply_theme("dark")
    assert calls == ["Fusion"]
    apply_theme("light")
    apply_theme("dark")
    assert calls == ["Fusion"]


def test_palette_builder_maps_roles_and_disabled_group():
    pal = QPaletteBuilder().build(LIGHT_PALETTE)
    assert pal.color(QPalette.ColorRole.Base) == QColor(LIGHT_PALETTE.input)
    assert pal.color(QPalette.ColorRole.AlternateBase) == QColor(LIGHT_PALETTE.toolbar)
    assert pal.color(QPalette.ColorRole.HighlightedText) == QColor(LIGHT_PALETTE.on_accent)
    assert pal.color(QPalette.ColorRole.PlaceholderText) == QColor(LIGHT_PALETTE.faint)
    disabled = pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
    assert disabled == QColor(LIGHT_PALETTE.muted)


def test_apply_light_then_changed_signal_carries_palette(qapp, qtbot):
    apply_theme("dark")
    with qtbot.waitSignal(theme().changed) as sig:
        apply_theme("light")
    assert sig.args[0] is LIGHT_PALETTE and theme().current() is LIGHT_PALETTE


def test_reapplying_same_theme_does_not_emit(qapp, qtbot):
    apply_theme("dark")
    with qtbot.assertNotEmitted(theme().changed):
        apply_theme("dark")


def test_system_follows_scheme_and_unknown_falls_back_to_dark(qapp, monkeypatch):
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    assert apply_theme("system") == "light"
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Unknown)
    assert apply_theme("system") == "dark"


def test_explicit_scheme_change_is_ignored_and_does_not_recurse(qapp, qtbot):
    apply_theme("light")
    with qtbot.assertNotEmitted(theme().changed):
        qapp.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert theme().current() is LIGHT_PALETTE


def test_system_setting_reapplies_on_scheme_change(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    apply_theme("system")
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Dark)
    with qtbot.waitSignal(theme().changed):
        qapp.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)


def test_theme_change_event_reapplies_for_system(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    apply_theme("system")
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Dark)
    with qtbot.waitSignal(theme().changed, timeout=2000):
        QApplication.sendEvent(qapp, QEvent(QEvent.Type.ThemeChange))
    assert theme().current() is DARK_PALETTE


def test_theme_change_on_windows_coalesces_to_one_reapply(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    apply_theme("system")
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Dark)
    calls = []
    real = Theme.apply
    monkeypatch.setattr(Theme, "apply", lambda self, s: calls.append(s) or real(self, s))
    w1, w2 = QWidget(), QWidget()
    qtbot.addWidget(w1)
    qtbot.addWidget(w2)
    with qtbot.waitSignal(theme().changed, timeout=2000):
        for w in (w1, w2):
            QApplication.sendEvent(w, QEvent(QEvent.Type.ThemeChange))
        QApplication.sendEvent(w1, QEvent(QEvent.Type.ThemeChange))
    qtbot.wait(20)
    assert calls == ["system"]
    assert theme().current() is DARK_PALETTE


@pytest.mark.parametrize("pal", [DARK_PALETTE, LIGHT_PALETTE])
def test_palette_builder_derives_chrome_roles(pal):
    qt = QPaletteBuilder().build(pal)
    role = QPalette.ColorRole
    stale = {  # system defaults seen on macOS before the fix
        role.Light: "#ffffff", role.Mid: "#b8b8b8", role.Dark: "#9f9f9f",
        role.Shadow: "#767676", role.Link: "#0000ff", role.BrightText: "#ffffff",
    }
    for r, hex_ in stale.items():
        if pal is DARK_PALETTE:
            assert qt.color(r) != QColor(hex_)
    assert qt.color(role.Mid) != QColor("#b8b8b8")
    assert qt.color(role.Link) != QColor("#0000ff")
    button = qt.color(role.Button)
    assert qt.color(role.Light).lightness() >= button.lightness()
    assert qt.color(role.Dark).lightness() < button.lightness()
    assert qt.color(role.Link) == QColor(pal.accent)


def test_theme_change_event_for_explicit_setting_resets_palette_silently(
    qapp, qtbot
):
    apply_theme("light")
    qapp.setPalette(QPalette(QColor("#123456")))  # simulate OS clobbering it
    with qtbot.assertNotEmitted(theme().changed):
        QApplication.sendEvent(qapp, QEvent(QEvent.Type.ThemeChange))
        qtbot.wait(20)
    assert qapp.palette().color(QPalette.ColorRole.Window) == QColor("#f6f3ec")
    assert theme().current() is LIGHT_PALETTE


def test_migrate_theme_setting_is_idempotent_and_rewrites(tmp_path):
    path = tmp_path / "t.ini"
    store = QSettings(str(path), QSettings.Format.IniFormat)
    store.setValue(THEME_KEY, "chartreuse")
    assert migrate_theme_setting(store) == "system"
    assert store.value(THEME_KEY) == "system"
    store.sync()
    before = (path.read_text(), path.stat().st_mtime_ns)
    assert migrate_theme_setting(store) == "system"
    store.sync()
    assert (path.read_text(), path.stat().st_mtime_ns) == before
    store.setValue(THEME_KEY, "Dark")
    assert migrate_theme_setting(store) == "dark"
    assert store.value(THEME_KEY) == "dark"


def test_qt_themes_is_gone():
    assert "qt-themes" not in Path("pyproject.toml").read_text()
    assert "qt_themes" not in Path("aenglisc_toolkit.spec").read_text()
    assert not [p for p in Path("oeapp").rglob("*.py") if "qt_themes" in p.read_text()]


def test_assets_are_per_theme_and_use_palette_colors(tmp_path):
    a = ThemeAssets(tmp_path)
    dark, light = a.write(DARK_PALETTE), a.write(LIGHT_PALETTE)
    assert dark["arrow_down"] != light["arrow_down"]
    assert DARK_PALETTE.muted in Path(dark["arrow_down"]).read_text()
    assert LIGHT_PALETTE.muted in Path(light["arrow_down"]).read_text()
    assert set(dark) == {"arrow_down", "check", "spin_up", "spin_down"}
    assert "combo-arrow-dark" in dark["arrow_down"]
    assert DARK_PALETTE.accent in Path(dark["check"]).read_text()
    assert DARK_PALETTE.on_accent in Path(dark["check"]).read_text()


def test_write_is_idempotent_and_path_with_spaces_works(tmp_path):
    d = tmp_path / "Ænglisc Toolkit" / "theme cache"
    first = ThemeAssets(d).write(DARK_PALETTE)
    assert ThemeAssets(d).write(DARK_PALETTE) == first
    assert all(Path(p).exists() for p in first.values())


def test_assets_are_valid_xml_and_rewrite_repairs_truncation(tmp_path):
    tokens = ThemeAssets(tmp_path).write(LIGHT_PALETTE)
    for path in tokens.values():
        assert ET.parse(path).getroot().tag.endswith("svg")
    Path(tokens["check"]).write_text("<svg")
    ThemeAssets(tmp_path).write(LIGHT_PALETTE)
    assert ET.parse(tokens["check"]).getroot().tag.endswith("svg")
    assert not [p for p in tmp_path.iterdir() if p.suffix != ".svg"]


def _combo_pixels(widget_dir: Path, palette, qapp) -> bytes:
    arrow = ThemeAssets(widget_dir).write(palette)["arrow_down"]
    combo = QComboBox()
    combo.setFixedSize(120, 32)
    combo.setStyleSheet(
        "QComboBox { border: 1px solid #888; background: #808080; }"
        "QComboBox::drop-down { width: 24px; border: none; }"
        f'QComboBox::down-arrow {{ image: url("{arrow}"); width: 12px; height: 12px; }}'
    )
    combo.show()
    qapp.processEvents()
    image = combo.grab().toImage()
    combo.close()
    ptr = image.copy(90, 0, 30, 32)
    return bytes(ptr.constBits())


def test_qss_url_renders_arrow_for_spaced_non_ascii_directory(tmp_path, qapp):
    d = tmp_path / "Ænglisc Toolkit" / "theme cache"
    dark = _combo_pixels(d, DARK_PALETTE, qapp)
    light = _combo_pixels(d, LIGHT_PALETTE, qapp)
    dark_again = _combo_pixels(d, DARK_PALETTE, qapp)
    assert dark != light
    assert dark_again == dark


TEMPLATE = Path("oeapp/themes/default.qss")


def test_every_placeholder_is_supplied(tmp_path):
    ids = set(Template(TEMPLATE.read_text()).get_identifiers())
    renderer = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path))
    for palette in (DARK_PALETTE, LIGHT_PALETTE):
        assert ids <= set(renderer.tokens(palette)), ids - set(renderer.tokens(palette))


def test_template_has_no_font_rules():
    assert not re.search(r"\bfont(-[a-z]+)?\s*:", TEMPLATE.read_text())


def test_render_fills_palette_and_variants(tmp_path):
    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(DARK_PALETTE)
    assert "$" not in css and DARK_PALETTE.dialog in css
    for v in ("primary", "secondary", "danger-text"):
        assert f'QPushButton[variant="{v}"]' in css


def test_unknown_token_raises(tmp_path):
    bad = tmp_path / "bad.qss"
    bad.write_text("QDialog { background: $nope; }")
    with pytest.raises(KeyError):
        StyleSheetRenderer(bad, ThemeAssets(tmp_path / "a")).render(DARK_PALETTE)


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_rendered_sheet_parses(qapp, tmp_path, palette):
    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(palette)
    messages: list[str] = []
    previous = qInstallMessageHandler(lambda _t, _c, msg: messages.append(msg))
    try:
        widget = QWidget()
        widget.setStyleSheet(css)
        widget.ensurePolished()
        old = qapp.styleSheet()
        qapp.setStyleSheet(css)
        qapp.setStyleSheet(old)
    finally:
        qInstallMessageHandler(previous)
    assert not [m for m in messages if "parse" in m.lower()], messages


def test_apply_sets_one_application_stylesheet(qapp):
    apply_theme("light")
    assert LIGHT_PALETTE.dialog in qapp.styleSheet()
    apply_theme("dark")
    assert DARK_PALETTE.dialog in qapp.styleSheet()
    assert LIGHT_PALETTE.dialog not in qapp.styleSheet()
    apply_theme("light")
    assert LIGHT_PALETTE.dialog in qapp.styleSheet()


def test_apply_same_theme_does_not_reset_stylesheet(qapp, monkeypatch):
    apply_theme("dark")
    calls = []
    monkeypatch.setattr(qapp, "setStyleSheet", lambda css: calls.append(css))
    apply_theme("dark")
    assert calls == []


def test_variant_property_change_repaints(qapp, qtbot):
    apply_theme("dark")
    b = QPushButton("OK")
    qtbot.addWidget(b)
    b.show()

    def px():
        return b.grab().toImage().pixelColor(b.width() // 2, 3)

    before = px()
    set_style_property(b, "variant", "primary")
    assert px() != before


@pytest.mark.parametrize("name", ["dark", "dim", "light"])
def test_checkbox_indicator_is_stable_and_draws_check(qapp, qtbot, name):
    apply_theme(name)
    box = QCheckBox("Label")
    qtbot.addWidget(box)
    box.show()
    unchecked_hint = box.sizeHint()
    unchecked = box.grab().toImage().copy(0, 0, 18, box.height())
    box.setChecked(True)
    assert box.sizeHint() == unchecked_hint
    assert box.grab().toImage().copy(0, 0, 18, box.height()) != unchecked


def test_default_assets_dir_is_per_user_cache_location():
    QStandardPaths.setTestModeEnabled(True)
    try:
        cache = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.CacheLocation
        )
        assert cache
        assert default_assets_dir() == Path(cache) / "theme"
    finally:
        QStandardPaths.setTestModeEnabled(False)


def test_default_assets_dir_falls_back_to_temp_when_cache_is_empty(monkeypatch):
    monkeypatch.setattr(
        QStandardPaths, "writableLocation", staticmethod(lambda _loc: "")
    )
    assert default_assets_dir().name == "aenglisc-toolkit-theme"



def test_contrast_ratio_known_values():
    assert contrast_ratio(QColor("#000000"), QColor("#ffffff")) == pytest.approx(21.0)
    assert contrast_ratio(QColor("#777777"), QColor("#777777")) == pytest.approx(1.0)


def test_composite_source_over_known_values():
    white, black = QColor("#ffffff"), QColor(0, 0, 0, 128)
    out = composite(white, black)
    assert abs(out.red() - 127) <= 1 and out.red() == out.green() == out.blue()
    assert out.alpha() == 255
    assert composite(white, QColor(10, 20, 30, 255)) == QColor(10, 20, 30)
    assert composite(white, QColor(10, 20, 30, 0)) == white


def test_composite_does_not_mutate_arguments():
    base, tint = QColor("#102030"), QColor(200, 100, 50, 90)
    composite(base, tint)
    assert base == QColor("#102030")
    assert tint.getRgb() == (200, 100, 50, 90)


@pytest.mark.parametrize(
    "pal", [DARK_PALETTE, DIM_PALETTE, LIGHT_PALETTE], ids=["dark", "dim", "light"]
)
def test_category_tint_over_card_meets_aa_with_default_text(pal):
    card, text = QColor(pal.card), QColor(pal.text_primary)
    failing = []
    for kind, codes in pal.categories.items():
        for code in codes:
            ratio = contrast_ratio(
                composite(card, pal.tint(pal.category_color(kind, code))), text
            )
            if ratio < 4.5:
                failing.append((kind, code, round(ratio, 2)))
    assert failing == []


_PALETTES = [DARK_PALETTE, DIM_PALETTE, LIGHT_PALETTE]
_PALETTE_IDS = ["dark", "dim", "light"]
_DIM_SPAN_XFAIL = pytest.mark.xfail(
    strict=True,
    reason=(
        "SPAN_COLOR/SPAN_IDIOM_COLOR are theme-independent and give "
        "3.8/3.7:1 with text_primary over the Dim card; open decision, "
        "see ADR 0039 D6 accepted gaps"
    ),
)


def _assert_aa_on_card(pal, bg, fg):
    ratio = contrast_ratio(composite(QColor(pal.card), bg), fg)
    assert ratio >= 4.5, (bg.name(), round(ratio, 2))


@pytest.mark.parametrize("pal", _PALETTES, ids=_PALETTE_IDS)
def test_accent_and_search_styles_meet_aa(pal):
    mixin = AnnotationLookupsMixin
    _assert_aa_on_card(pal, pal.tint(QColor(pal.accent)), QColor(pal.text_primary))
    _assert_aa_on_card(pal, mixin.SEARCH_COLOR, mixin.SEARCH_TEXT_COLOR)
    _assert_aa_on_card(pal, mixin.CURRENT_SEARCH_COLOR, mixin.SEARCH_TEXT_COLOR)


@pytest.mark.parametrize(
    "pal",
    [DARK_PALETTE, pytest.param(DIM_PALETTE, marks=_DIM_SPAN_XFAIL), LIGHT_PALETTE],
    ids=_PALETTE_IDS,
)
@pytest.mark.parametrize("name", ["SPAN_COLOR", "SPAN_IDIOM_COLOR"])
def test_constant_and_accent_styles_meet_aa(pal, name):
    bg = getattr(AnnotationLookupsMixin, name)
    _assert_aa_on_card(pal, bg, QColor(pal.text_primary))


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
def test_tint_tokens_present(tmp_path, palette):
    tokens = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).tokens(palette)
    accent = palette.tint(QColor(palette.accent))
    assert tokens["accent_tint"] == (
        f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, {accent.alpha()})"
    )
    danger = palette.tint(QColor(palette.danger))
    assert tokens["danger_tint"] == (
        f"rgba({danger.red()}, {danger.green()}, {danger.blue()}, {danger.alpha()})"
    )


def test_theme_guessing_helpers_are_gone():
    root = Path(__file__).resolve().parent.parent / "oeapp"
    pattern = r"ThemeMixin|is_dark_theme|\.reddish|theme_base_color|darken_color"
    hits = [p.name for p in root.rglob("*.py") if re.search(pattern, p.read_text())]
    assert hits == []


def _ring_pixel(widget: QWidget) -> QColor:
    """Return the color of the middle of the widget's top border row."""
    image = widget.grab().toImage()
    return image.pixelColor(image.width() // 2, 0)


@pytest.mark.parametrize("palette", [DARK_PALETTE, LIGHT_PALETTE])
@pytest.mark.parametrize("variant", ["icon", "ghost"])
def test_header_buttons_show_an_accent_focus_ring(
    qtbot, tmp_path, palette, variant
):
    from PySide6.QtWidgets import QHBoxLayout, QToolButton  # noqa: PLC0415

    css = StyleSheetRenderer(TEMPLATE, ThemeAssets(tmp_path)).render(palette)
    host = QWidget()
    qtbot.addWidget(host)
    host.setStyleSheet(css)
    layout = QHBoxLayout(host)
    button = QToolButton() if variant == "icon" else QPushButton("⋯")
    button.setProperty("variant", variant)
    button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    other = QPushButton("other")
    layout.addWidget(button)
    layout.addWidget(other)
    host.show()
    host.activateWindow()
    qtbot.waitExposed(host)
    other.setFocus()
    qtbot.waitUntil(other.hasFocus)
    assert _ring_pixel(button) != QColor(palette.accent)
    button.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(button.hasFocus)
    assert _ring_pixel(button) == QColor(palette.accent)


def test_theme_setting_property_tracks_applied_setting(qapp):
    apply_theme("light")
    assert theme().setting == "light"
    apply_theme("nord")
    assert theme().setting == "dark"
