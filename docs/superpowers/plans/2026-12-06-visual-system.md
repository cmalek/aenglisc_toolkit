# Visual System Implementation Plan (ADR 0026)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace `qt_themes` with an app-owned `Palette`, a `Theme` object (System/Light/Dark), one application-wide QSS template, registered DOE and Inter fonts, and highlight colors on the palette; migrate all 47 `setStyleSheet` calls into the theme module.

**Architecture:** `oeapp/ui/theming.py` gains a frozen `Palette` dataclass (dark and light instances), a `Theme` `QObject` (current palette, `changed` signal, owns Fusion, `QPalette`, color scheme), a `StyleSheetRenderer` that fills `oeapp/themes/default.qss` (a `string.Template`) from the palette and a `ThemeAssets` writer for per-theme arrow and indicator SVGs. Widgets get colors from QSS selectors on dynamic properties (`variant`, `role`, `verse`, `flash`, `invalid`, `blink`) or, when they paint, from `ThemedWidgetMixin.on_theme_changed`. `HighlightStyle` carries a palette key `(kind, name)`.

**Tech Stack:** Python 3.14, PySide6 6.12 (`QStyleHints.colorScheme`, `setColorScheme`, `colorSchemeChanged`), pytest + pytest-qt, ruff, mypy. Use `.venv/bin/...` tools.

**Spec:** `doc/source/architecture/adr_0026_visual_system.rst` (ADR 0026, Accepted), `CONTEXT.md`, `AGENTS.md`. Later plans (sentence card 0027, inline highlighting 0028, chrome/dock/dialogs 0029, full translation 0030) consume the names defined here.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Run pytest as `QT_QPA_PLATFORM=offscreen .venv/bin/pytest <target> -q -p no:cacheprovider`. Use `/usr/bin/cd`, never bare `cd`. Record the full-suite baseline count before Task 1; every task ends with the full suite green.
- Dependencies: `uv add <pkg>` / `uv remove <pkg>` only.
- After Python edits: `.venv/bin/ruff check` and `.venv/bin/mypy` on touched files, then `make napoleon-gate`; fix what you introduced, report pre-existing gate failures separately. Run `graphify update .` after the last code change of each task that touches code.
- Docstring contract: class docstrings describe the contract and include constructor `Args:`; function docstrings have a brief description plus only applicable `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`, `Side Effects:` (no empty or "None" sections); Napoleon `#:` comments on class attributes, `__init__` instance attributes and module globals.
- Methods and function bodies <= 60 lines; one job per class; constructor injection; thin facades.
- Fat ORM models; data models in `oeapp.models`; Qt-model-like classes in `oeapp.models.qt`; UI in `oeapp.ui`, dialogs in `oeapp.ui.dialogs`, services in `oeapp.services`. Inside ORM classes that define `list()` use `builtins.list[T]`. This series touches no SQLAlchemy model, so there is no Alembic migration. `Palette` stays in `oeapp.ui.theming` (ADR 0026 D1 records the exception).
- User-facing help lives in `oeapp.help` and must follow the UI (Task 24).
- Students use small screens on macOS: size any new UI from `availableGeometry`; check at about 1280x720.
- Implement the real change in the right file; no monkey-patching or startup hooks to dodge gate noise.
- Commits are conventional-commit style and end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

Failure modes the ADR implies that the headline tests would miss. Each has a pinning test in the owning task.

1. System with `colorScheme() == Unknown` (Linux without a portal, offscreen) must fall back to dark, and `setColorScheme` firing `colorSchemeChanged` during `apply` must not recurse or re-emit `changed`. (Task 6)
2. Stored legacy or garbage values (`"nord"`, `"modern_light"`, `""`, `"Dark"`, a typo) must resolve without raising, and legacy values must be rewritten in `QSettings`. (Task 5)
3. Qt caches QSS `url()` images by file name: dark to light to dark must show the right arrow, and a directory path with spaces and non-ASCII (`Ænglisc Toolkit`) must work in `url("...")`. (Task 9)
4. Dropping the `_foreground` inversion makes the opaque yellow search colors unreadable with light default text in the dark theme; every highlight style must meet 4.5:1 against its card in both themes. (Task 14)
5. A themed widget destroyed before the next theme change must not receive `changed` (no "Internal C++ object already deleted"). (Task 8)

## File Structure

| File | Responsibility |
|---|---|
| `oeapp/ui/theming.py` (modify) | `Palette`, palettes, setting resolution, `ThemeAssets`, `StyleSheetRenderer`, `Theme`, `theme()`, `apply_theme`, `set_style_property`, contrast helpers. The only file that calls `setStyleSheet`. |
| `oeapp/themes/default.qss` (rewrite) | `$token` QSS template. |
| `oeapp/ui/mixins.py` (modify) | Add `ThemedWidgetMixin`; later remove `ThemeMixin` and the color constants. |
| `assets/Inter-*.ttf`, `assets/licenses/*` (create) | Inter and license files. |
| `tests/test_theming.py` (rewrite), `tests/test_fonts.py`, `tests/test_no_inline_stylesheets.py` (create) | New coverage. |

---

### Task 1: Font assets, licenses, FONTS registration

**Files:**
- Modify: `oeapp/ui/application.py:18-23` (`FONTS`), `:111-119` (registration loop); `aenglisc_toolkit.spec` (datas)
- Create: `assets/Inter-Regular.ttf`, `assets/Inter-SemiBold.ttf`, `assets/licenses/Inter-OFL.txt`, `assets/licenses/DOE-LICENSE.txt`, `tests/test_fonts.py`
- Rename: none (the file is already `assets/Anvers-Semibold.ttf`; the `FONTS` string is wrong)

**Interfaces:**
- Consumes: `oeapp.utils.get_resource_path(relative_path: str) -> Path`.
- Produces: `oeapp.ui.application.FONTS: list[str]` (all exist case-sensitively); `register_fonts() -> dict[str, list[str]]` mapping each path to its families.

- [ ] **Step 1: Write the failing test** (`tests/test_fonts.py`)

```python
from oeapp.ui.application import FONTS, register_fonts
from oeapp.utils import get_resource_path

def test_every_font_name_matches_file_case(qapp):
    for entry in FONTS:
        path = get_resource_path(entry)
        assert path.name in {p.name for p in path.parent.iterdir()}, entry

def test_register_fonts_loads_doe_and_inter(qapp):
    families = {f for fams in register_fonts().values() for f in fams}
    assert {"DOE", "Inter"} <= families

def test_redistributed_fonts_ship_license_files():
    lic = get_resource_path("assets/licenses")
    assert (lic / "Inter-OFL.txt").read_text().startswith("Copyright")
    assert (lic / "DOE-LICENSE.txt").stat().st_size > 0
```

- [ ] **Step 2: Run to fail**
`QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_fonts.py -q -p no:cacheprovider` -> `ImportError: cannot import name 'register_fonts'`.

- [ ] **Step 3: Implement**
  - Download the Inter release zip (github.com/rsms/inter, latest v4) into a new empty directory under the scratchpad; copy only `Inter-Regular.ttf`, `Inter-SemiBold.ttf` and the OFL text (as `assets/licenses/Inter-OFL.txt`) into the repo.
  - DOE license: run `strings assets/DOE.ttf | grep -i -E "licen|copyright"` and read the Dictionary of Old English project's font terms. If redistribution is permitted, write the terms and source URL to `assets/licenses/DOE-LICENSE.txt`. If it is not clearly permitted, stop and ask the user (do not ship).
  - `FONTS = ["assets/DOE.ttf", "assets/Inter-Regular.ttf", "assets/Inter-SemiBold.ttf"]` plus the Anvers/Maranatha entries until Task 2 decides; correct `Anvers-SemiBold.ttf` to `Anvers-Semibold.ttf`.
  - Extract the loop into `register_fonts() -> dict[str, list[str]]` and call it from `create_application`.
  - `aenglisc_toolkit.spec`: add `('assets/licenses', 'assets/licenses')` to `datas` (`assets/*.ttf` already covers the new fonts).

- [ ] **Step 4: Run to pass**: same command -> 3 passed.
- [ ] **Step 5: Commit** `feat(fonts): register DOE and Inter, fix Semibold case, ship licenses`

---

### Task 2: Old English face audit (Anvers and Maranatha)

**Files:**
- Modify: `oeapp/ui/sentence_card.py:610` (`oe_label.setFont`), `:654` (`oe_text_edit.setFont`); `oeapp/ui/token_details_sidebar.py:289` (`TOKEN_FONT`); `oeapp/ui/application.py` (`FONTS`)
- Test: `tests/test_fonts.py`

**Interfaces:**
- Consumes: Task 1 `FONTS`.
- Produces: no `Anvers` or `Maranatha` family string remains in `oeapp/`; `apply_ui_font(app: QApplication) -> None` sets the application default family to Inter without changing its size.

- [ ] **Step 1: Failing test**

```python
import re
from pathlib import Path

from oeapp.ui.application import apply_ui_font

def test_no_retired_families_in_code():
    hits = [p for p in Path("oeapp").rglob("*.py")
            if re.search(r"\b(Anvers|Maranatha)\b", p.read_text())]
    assert hits == []

def test_apply_ui_font_sets_inter_and_keeps_size(qapp):
    before = qapp.font().pointSizeF()
    apply_ui_font(qapp)
    assert qapp.font().family() == "Inter" and qapp.font().pointSizeF() == before
```

- [ ] **Step 2: Run to fail** -> `AssertionError` listing `sentence_card.py`, `token_details_sidebar.py`, `application.py`.
- [ ] **Step 3: Implement.** The audit (verified by grep): Old English text uses (`sentence_card.py` x2, sidebar `TOKEN_FONT`) become `QFont("DOE", 18)` (pixel sizes are set by the sentence-card plan); Maranatha has no use in `oeapp/`, so drop it and the Anvers entries from `FONTS`; keep the asset files (deleting them is a separate decision). `apply_ui_font` is called from `create_application` after `register_fonts()`.
- [ ] **Step 4: Run to pass**, plus `tests/test_sentence_card.py tests/test_token_details_sidebar.py`.
- [ ] **Step 5: Commit** `refactor(fonts): move Old English text to DOE, UI to Inter, retire Anvers`

---

### Task 3: `Palette` dataclass and category lookup

**Files:**
- Modify: `oeapp/ui/theming.py` (add above `apply_theme`, line 41)
- Test: `tests/test_theming.py` (rewrite; delete the `qt_themes` tests at lines 1-60)

**Interfaces:**
- Produces:
  - `ThemeName = Literal["light", "dark"]`
  - `@dataclass(frozen=True) class Palette` with `str` hex fields `name, window, title_bar, toolbar, card, dialog, input, button, chip, divider, input_border, hover_border, text_primary, text_body, text_secondary, text_modern, muted, faint, accent, on_accent, positive, danger`, `tint_alpha: int`, `categories: Mapping[str, Mapping[str, str]]` (kind -> code -> hex; codes are the stored annotation codes)
  - `Palette.is_dark -> bool`; `Palette.category_color(kind: Literal["pos","case","number"], key: str) -> QColor` (solid hue; raises `KeyError` for an unknown key); `Palette.tint(color: QColor) -> QColor` (same color, alpha = `tint_alpha`)
  - `DARK_PALETTE`, `LIGHT_PALETTE`, `PALETTES: Final[Mapping[ThemeName, Palette]]`

- [ ] **Step 1: Failing test** (the table is the pin; copy it into the implementation unchanged)

```python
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
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'DARK_PALETTE'`.
- [ ] **Step 3: Implement** per the signature; field values exactly as the `CORE`/`CATS` tables; underline is solid and not a palette concern. `tint_alpha` dark `0x80`, light `0x4D` (Task 14 may lower dark).
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): add Palette with dark and light Scriptorium values`

---

### Task 4: macOS spike, `colorSchemeChanged` after `setPalette`

**Files:**
- Create (not committed): `<scratchpad>/spike_color_scheme.py`
- Modify: `doc/source/architecture/adr_0026_visual_system.rst` (record the result under D4)

**Interfaces:** none. Decides whether Task 6 needs the fallback below.

- [ ] **Step 1: Write the spike.** A 20-line script: `QApplication`, `app.setStyle("Fusion")`, `app.setPalette(QPalette(QColor("#14161b")))`, connect `app.styleHints().colorSchemeChanged` to a `print` of the new scheme, `exec()`.
- [ ] **Step 2: Run on macOS** (`.venv/bin/python <scratchpad>/spike_color_scheme.py`), then flip System Settings > Appearance Light/Dark twice. Expected: a line per flip (`ColorScheme.Dark`, `ColorScheme.Light`). Repeat with `app.styleHints().setColorScheme(Qt.ColorScheme.Light)` called first, then reset to `Qt.ColorScheme.Unknown` and flip again. After every flip and every `setColorScheme` call also print `app.palette().color(QPalette.ColorRole.Window).name()`: it must stay `#14161b` (an explicit `setPalette` must survive a color-scheme change; if it does not, `Theme.apply` has to re-set the palette from the `colorSchemeChanged` handler, so note that in Task 6). Offscreen note: `QT_QPA_PLATFORM=offscreen` reports `colorScheme() == Unknown` even after `setColorScheme(Dark)` (verified on PySide6 6.12.0), so this spike is the only place the real scheme behaviour is checked.
- [ ] **Step 3: Record.** Add a "Spike result (date)" paragraph to the ADR with the outcome. If the signal does NOT fire after `setPalette`, Task 6 must also install an `eventFilter` on `QApplication` for `QEvent.Type.ThemeChange` and treat it as `colorSchemeChanged`; note that in the ADR and in Task 6.
- [ ] **Step 4: Commit** `docs(adr): record macOS colorSchemeChanged spike result`

---

### Task 5: Setting resolution and legacy migration

**Files:**
- Modify: `oeapp/ui/theming.py` (replace `THEMES`, `DEFAULT_THEME`, `resolve_theme_name` at lines 9-38)
- Test: `tests/test_theming.py`

**Interfaces:**
- Produces:
  - `THEME_KEY: Final = "theme/name"`; `SettingValue = Literal["system", "light", "dark"]`
  - `normalize_theme_setting(stored: str) -> SettingValue` (`"nord"`->dark, `"modern_light"`->light, valid values unchanged, anything else -> `"system"`; case-insensitive and stripped)
  - `migrate_theme_setting(settings: QSettings) -> SettingValue` (reads `THEME_KEY` default `"system"`; rewrites it when the stored value was legacy or invalid; returns the normalized value; writes nothing when the key is absent)

- [ ] **Step 1: Failing test**

```python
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
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'normalize_theme_setting'`.
- [ ] **Step 3: Implement** per signatures. `apply_theme` still imports `qt_themes` until Task 6; keep the file importable (leave `resolve_theme_name` untouched until Task 6 deletes it).
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): normalize and migrate the stored theme setting`

---

### Task 6: `Theme` object, Fusion, `QPalette`, color scheme, `changed`

**Files:**
- Modify: `oeapp/ui/theming.py` (remove `import qt_themes` and `apply_theme` body, lines 7 and 41-57)
- Test: `tests/test_theming.py`

**Interfaces:**
- Consumes: `Palette`, `PALETTES`, `normalize_theme_setting` (Tasks 3, 5).
- Produces:
  - `class QPaletteBuilder` with `build(palette: Palette) -> QPalette` (window=`window`, base=`input`, alternate base=`toolbar`, text=`text_body`, button=`button`, button text=`text_body`, highlight=`accent`, highlighted text=`on_accent`, tooltip base/text=`dialog`/`text_body`, placeholder=`faint`; Disabled group text/button text=`muted`)
  - `class Theme(QObject)`: `changed = Signal(object)`; `__init__(self, parent: QObject | None = None, *, assets_dir: Path | None = None)` (assets directory used from Task 10); `current() -> Palette`; `apply(stored: str) -> ThemeName`; `system_scheme() -> Qt.ColorScheme` (overridable seam; `Unknown` maps to dark); `_set_color_scheme(scheme: Qt.ColorScheme) -> None` (the only caller of `QStyleHints.setColorScheme`; a seam because the offscreen platform ignores `setColorScheme` and keeps `colorScheme() == Unknown`, so tests spy on this method instead of reading the hint back)
  - `theme() -> Theme` (lazy singleton parented to `QApplication.instance()`); `apply_theme(stored: str) -> str` (kept; returns `"light"` or `"dark"` and delegates to `theme().apply`)
- Behavior: `apply` sets Fusion once (skip if `app.style().name()` already `fusion`), `setPalette`, then `QStyleHints.setColorScheme(Light|Dark|Unknown)` for light|dark|system, emits `changed(palette)` unless palette and setting are unchanged. A re-entrancy flag makes `colorSchemeChanged` ignored while applying and whenever the stored setting is not `system`; when it is `system` it calls `apply("system")`. If Task 4 found the signal missing after `setPalette`, add the `ThemeChange` event filter noted there.

- [ ] **Step 1: Failing test**

```python
def test_apply_sets_fusion_palette_and_requests_scheme(qapp, monkeypatch):
    asked = []
    monkeypatch.setattr(Theme, "_set_color_scheme", lambda self, s: asked.append(s))
    assert apply_theme("dark") == "dark"
    assert qapp.style().name().lower() == "fusion"
    assert qapp.palette().color(QPalette.ColorRole.Window) == QColor("#14161b")
    assert qapp.palette().color(QPalette.ColorRole.Highlight) == QColor("#e0a458")
    assert asked[-1] == Qt.ColorScheme.Dark
    apply_theme("light"); assert asked[-1] == Qt.ColorScheme.Light
    monkeypatch.setattr(Theme, "system_scheme", lambda self: Qt.ColorScheme.Light)
    apply_theme("system"); assert asked[-1] == Qt.ColorScheme.Unknown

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
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'theme'` (and `qt_themes` palette assertions).
- [ ] **Step 3: Implement** per the interfaces; `apply` body split into `_effective(setting)`, `_apply_scheme(setting)`, and the palette set so no method exceeds 60 lines. Add an autouse fixture to `tests/conftest.py` that, after each test, calls `apply_theme("dark")` when `theme().current()` is not `DARK_PALETTE`, so a palette, stylesheet or monkeypatched scheme never leaks into unrelated tests (the application palette and stylesheet are process-global).
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): Theme object with Fusion, QPalette and System/Light/Dark`

---

### Task 7: Remove `qt_themes`

**Files:**
- Modify: `pyproject.toml:38` (dependency) and `:143-145` (mypy override); `aenglisc_toolkit.spec:26` (`*collect_data_files('qt_themes')`; drop the unused `collect_data_files` import only if nothing else uses it)
- Test: `tests/test_theming.py`

**Interfaces:** none.

- [ ] **Step 1: Failing test**

```python
def test_qt_themes_is_gone():
    assert "qt-themes" not in Path("pyproject.toml").read_text()
    assert "qt_themes" not in Path("aenglisc_toolkit.spec").read_text()
    assert not [p for p in Path("oeapp").rglob("*.py") if "qt_themes" in p.read_text()]
```

- [ ] **Step 2: Run to fail** -> `AssertionError` (pyproject and spec still name it; `oeapp/ui/dialogs/settings.py` docstring at line 184 mentions `qt_themes`).
- [ ] **Step 3: Implement.** `uv remove qt-themes`; delete the mypy override block; delete the spec line; reword the `settings.py` docstring (Task 11 rewrites the method anyway, change only the word here).
- [ ] **Step 4: Run to pass**, then the full suite and `.venv/bin/mypy oeapp` (no new import errors).
- [ ] **Step 5: Commit** `chore(deps): remove qt-themes`

---

### Task 8: `ThemedWidgetMixin`

**Files:**
- Modify: `oeapp/ui/mixins.py` (add class near the top, after `ThemeMixin` at line 75)
- Test: `tests/test_themed_widget_mixin.py` (create)

**Interfaces:**
- Consumes: `theme()`, `Palette`.
- Produces: `class ThemedWidgetMixin` (mix in before `QWidget`): `__init__(self, *args: Any, **kwargs: Any) -> None` calls `super().__init__` then connects `theme().changed` to `self.on_theme_changed`; `on_theme_changed(self, palette: Palette) -> None` default calls `self.update()`.

- [ ] **Step 1: Failing test**

```python
class Probe(ThemedWidgetMixin, QWidget):
    seen = None
    def on_theme_changed(self, palette):
        Probe.seen = palette

def test_widget_repaints_hook_runs_on_change(qapp, qtbot):
    apply_theme("dark"); w = Probe(); qtbot.addWidget(w)
    apply_theme("light")
    assert Probe.seen is LIGHT_PALETTE

def test_destroyed_widget_is_not_called(qapp):
    apply_theme("dark")
    w = Probe(); w.deleteLater(); QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    apply_theme("light")  # must not raise RuntimeError
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'ThemedWidgetMixin'`.
- [ ] **Step 3: Implement.** If `test_destroyed_widget_is_not_called` raises, connect through a `weakref` closure instead of the bound method and disconnect on `destroyed`.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): ThemedWidgetMixin for widgets that paint with palette colors`

---

### Task 9: Per-theme arrow and indicator SVGs

**Files:**
- Modify: `oeapp/ui/theming.py`
- Test: `tests/test_theming.py`

**Interfaces:**
- Produces: `class ThemeAssets` with `__init__(self, directory: Path)` and `write(palette: Palette) -> dict[str, str]` returning QSS-ready tokens `arrow_down`, `check`, `spin_up`, `spin_down` (POSIX paths, no quotes; the template quotes them). File names embed the palette name (`combo-arrow-dark.svg`); SVG fill uses `palette.muted` (arrows) and `palette.accent`/`palette.on_accent` (check).

- [ ] **Step 1: Failing test**

```python
def test_assets_are_per_theme_and_use_palette_colors(tmp_path):
    a = ThemeAssets(tmp_path)
    dark, light = a.write(DARK_PALETTE), a.write(LIGHT_PALETTE)
    assert dark["arrow_down"] != light["arrow_down"]
    assert DARK_PALETTE.muted in Path(dark["arrow_down"]).read_text()
    assert LIGHT_PALETTE.muted in Path(light["arrow_down"]).read_text()

def test_write_is_idempotent_and_path_with_spaces_works(tmp_path):
    d = tmp_path / "Ænglisc Toolkit" / "theme cache"
    first = ThemeAssets(d).write(DARK_PALETTE)
    assert ThemeAssets(d).write(DARK_PALETTE) == first
    assert all(Path(p).exists() for p in first.values())
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'ThemeAssets'`.
- [ ] **Step 3: Implement.** Create the directory with `parents=True, exist_ok=True`; write SVG text via `str.format`; return `Path.as_posix()` values.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): generate per-theme arrow and indicator SVGs`

---

### Task 10: QSS template, renderer, variants, application-wide stylesheet

**Files:**
- Rewrite: `oeapp/themes/default.qss` (replaces the 9-line `DEFAULT_STYLE` stub, unreferenced today)
- Modify: `oeapp/ui/theming.py`; `aenglisc_toolkit.spec` (add `('oeapp/themes', 'oeapp/themes')` to `datas`; the template is not bundled today)
- Test: `tests/test_theming.py`

**Interfaces:**
- Consumes: `ThemeAssets`, `Palette`, `Theme.__init__(assets_dir=...)`.
- Produces: `class StyleSheetRenderer` with `__init__(self, template: Path, assets: ThemeAssets)`, `tokens(palette: Palette) -> dict[str, str]` (every `str`/`int` field of the palette stringified, the asset tokens, and derived tokens such as `accent_tint`; the single source of what a template may reference) and `render(palette: Palette) -> str`; `set_style_property(widget: QWidget, name: str, value: str | None) -> None` (sets the dynamic property, then `style().unpolish(widget)` and `polish(widget)`, then `update()`); `Theme.apply` calls `QApplication.setStyleSheet(renderer.render(palette))` once per change.
- Template (`string.Template`, `$token`, no `font` rules): `QDialog`/`QMessageBox` background `$dialog`; flat `QLineEdit`, `QTextEdit`, `QPlainTextEdit`, `QSpinBox`, `QComboBox` (bg `$input`, 1px `$input_border`, radius 6, padding, `:hover` border `$hover_border`, `:focus` border `$accent`, `QComboBox::drop-down`/`::down-arrow` and `QSpinBox` buttons with `url("$arrow_down")`/`$spin_up`/`$spin_down`); `QCheckBox::indicator` with `$check`; `QListView/QTableView/QTreeView` with item padding, no grid, selection `$accent` tint; `QPushButton` (bg `$button`, border, radius, padding), `QPushButton:default` as primary, `QPushButton[variant="primary"|"secondary"|"danger-text"]`; `QToolBar`, `QToolTip`, `QSplitter::handle` from `$divider`. Roles and flags for the later tasks are added to this file in Tasks 15-19.

- [ ] **Step 1: Failing test**

```python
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

def test_apply_sets_one_application_stylesheet(qapp):
    apply_theme("light")
    assert LIGHT_PALETTE.dialog in qapp.styleSheet()

def test_variant_property_change_repaints(qapp, qtbot):
    apply_theme("dark")
    b = QPushButton("OK"); qtbot.addWidget(b); b.show()
    def px(): return b.grab().toImage().pixelColor(b.width() // 2, 3)
    before = px()
    set_style_property(b, "variant", "primary")
    assert px() != before
```

- [ ] **Step 2: Run to fail** -> `ImportError: cannot import name 'StyleSheetRenderer'`.
- [ ] **Step 3: Implement.** Load the template through `get_resource_path("oeapp/themes/default.qss")`; `tokens()` returns the palette's scalar fields plus asset tokens and derived tokens (`accent_tint`, and later `danger_tint` if Task 17 needs it; rgba strings from `Palette.tint`), so later tasks add a template placeholder and a token in the same place; `Template.substitute` so a missing token raises.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `feat(theme): render default.qss from the palette, once, application-wide`

---

### Task 11: Settings dialog and startup (System option)

**Files:**
- Modify: `oeapp/ui/dialogs/settings.py:90-92` (combo), `:173-177` (save), `:180-192` (`_on_theme_changed`); `oeapp/ui/application.py:83`; `tests/conftest.py:363` (drop the `refresh_theme_dependent_widgets` mock line only after Task 22; leave it now)
- Test: `tests/test_settings_dialog.py:32-62`

**Interfaces:**
- Consumes: `migrate_theme_setting`, `normalize_theme_setting`, `apply_theme`.
- Produces: combo items `["system", "light", "dark"]`, default selection from `normalize_theme_setting(stored)`; `_on_theme_changed` calls `apply_theme(self.theme_combo.currentText())` only (the `refresh_theme_dependent_widgets` call stays until Task 22); startup uses `apply_theme(migrate_theme_setting(settings))`.

- [ ] **Step 1: Failing test**

```python
def test_theme_combo_offers_system_light_dark_and_maps_legacy(mock_main_window, qapp):
    d = SettingsDialog(mock_main_window)
    d.settings.setValue("theme/name", "nord")
    d.build()
    items = [d.theme_combo.itemText(i) for i in range(d.theme_combo.count())]
    assert items == ["system", "light", "dark"] and d.theme_combo.currentText() == "dark"

def test_save_stores_system(mock_main_window, qapp):
    d = SettingsDialog(mock_main_window); d.build()
    d.theme_combo.setCurrentText("system")
    with patch("oeapp.ui.dialogs.settings.apply_theme"):
        d.save_settings()
    assert d.settings.value("theme/name") == "system"
```

- [ ] **Step 2: Run to fail** -> `AssertionError: ['dark', 'light'] != ['system', 'light', 'dark']`.
- [ ] **Step 3: Implement.** Existing tests `test_theme_change_applies_theme_immediately` and `test_settings_module_no_longer_uses_message_boxes` must stay green.
- [ ] **Step 4: Run to pass** (`tests/test_settings_dialog.py tests/test_application_startup.py`).
- [ ] **Step 5: Commit** `feat(settings): System theme option, default to system, migrate legacy values`

---

### Task 12: Highlight colors onto `Palette`

**Files:**
- Modify: `oeapp/ui/highlight_layers.py:29-55` (`HighlightStyle`), `:246-278` (`_color`, `_foreground`); `oeapp/ui/mixins.py:100-110`, `:137-142`, `:154-160` (`POS_COLORS`, `NUMBER_COLORS`, `CASE_COLORS`), `:322-323` (`IDIOM_HIGHLIGHT_COLOR`), `:335-350` (`color_map`); `oeapp/ui/highlighting.py:196-232` (`highlight`), `:305`, `:336`, `:382`, `:429-460` (`COLORS` attrs, idiom command); `oeapp/ui/dialogs/sentence_filters.py:100-150`, `:222-258`; `oeapp/ui/widgets.py` (add `ColorSwatch`)
- Test: `tests/test_highlight_layers.py:78-109`, `tests/test_highlighting.py`, `tests/test_sentence_card.py:82-84`, `tests/test_sentence_filters.py` (create if absent)

**Interfaces:**
- Consumes: `theme().current()`, `Palette.category_color`, `Palette.tint`, `ThemedWidgetMixin`.
- Produces:
  - `HighlightStyle(kind: str, name: str | None = None, *, underline: bool = False, foreground: str | None = None)` where `kind` is `"pos"|"case"|"number"` (palette category, resolved to `palette.tint(category_color(kind, name))` at compose time), `"accent"` (`palette.tint(QColor(palette.accent))`, used by Idiom mode until ADR 0028 removes it), or `"constant"` (`name` is the `AnnotationLookupsMixin` constant: `SPAN_COLOR`, `SPAN_IDIOM_COLOR`, `SEARCH_COLOR`, `CURRENT_SEARCH_COLOR`; these have no brief values and stay theme-independent)
  - `HighlightLayers._foreground(style)` returns the constant named by `style.foreground` or `None` (default text color); no inversion
  - `SEARCH_STYLE = HighlightStyle("constant", "SEARCH_COLOR", foreground="SEARCH_TEXT_COLOR")`
  - `ColorSwatch(ThemedWidgetMixin, QWidget)` with `__init__(self, kind: str, key: str, parent: QWidget | None = None)`, fixed 20x20, paints a solid `category_color` with a `divider` border; `SentenceFilterDialog.COLORS` class attributes become `KIND: ClassVar[str]`
  - Removed: `AnnotationLookupsMixin.POS_COLORS`, `CASE_COLORS`, `NUMBER_COLORS`, `IDIOM_HIGHLIGHT_COLOR`, `color_map`, `HighlighterCommandBase.COLORS`
  - `HighlighterCommandBase.highlight` skips a value that `Palette.category_color` does not know (replaces `colors.get(value, colors[None])`); each command declares `KIND: ClassVar[str]` (`"pos"`, `"case"`, `"number"`, and `"accent"` for the Idiom command) in place of `COLORS`, and emits `HighlightStyle(KIND, value)` with `value` the stored annotation code. `HighlightStyle` is a frozen dataclass; the inline-highlighting plan appends a keyword-only `role` field. Style names are stored annotation codes (`"N"`, `"n"`, `"pl"`), never display names.

- [ ] **Step 1: Failing test**

```python
def test_category_style_resolves_to_tint_of_current_palette(card, qapp):
    apply_theme("dark")
    card.oe_text_edit.set_layer(HighlightLayer.MODE, [HighlightEntry(tid, tid, HighlightStyle("pos", "N"))])
    bg = card.oe_text_edit.highlight_layers.compose()[0].format.background().color()
    assert bg == DARK_PALETTE.tint(DARK_PALETTE.category_color("pos", "N"))
    apply_theme("light")
    bg = card.oe_text_edit.highlight_layers.compose()[0].format.background().color()
    assert bg == LIGHT_PALETTE.tint(LIGHT_PALETTE.category_color("pos", "N"))

def test_mode_text_keeps_default_color_and_search_text_is_dark(card, qapp):
    apply_theme("dark")
    mode = HighlightLayers._foreground(card.oe_text_edit.highlight_layers, HighlightStyle("case", "n"))
    search = HighlightLayers._foreground(card.oe_text_edit.highlight_layers, SEARCH_STYLE)
    assert mode is None and search == QColor("#111111")

def test_unknown_annotation_value_is_skipped_not_raised(card):
    token_id = card.oe_text_edit.tokens[0].id
    card.sentence_highlighter.annotations = {token_id: SimpleNamespace(pos="X")}
    POSHighlighterCommand(card.sentence_highlighter).highlight()  # no KeyError
    assert card.oe_text_edit.highlight_layers._entries[HighlightLayer.MODE] == []

def test_removed_constants_are_gone():
    for n in ("POS_COLORS", "CASE_COLORS", "NUMBER_COLORS", "IDIOM_HIGHLIGHT_COLOR", "color_map"):
        assert not hasattr(AnnotationLookupsMixin, n)

def test_filter_swatch_follows_theme(qapp, qtbot):
    apply_theme("dark"); s = ColorSwatch("pos", "N"); qtbot.addWidget(s); s.show()
    dark = s.grab().toImage().pixelColor(10, 10)
    apply_theme("light")
    assert s.grab().toImage().pixelColor(10, 10) != dark
```

- [ ] **Step 2: Run to fail** -> `TypeError: HighlightStyle.__init__() got an unexpected keyword` / `AttributeError`.
- [ ] **Step 3: Implement.** Keep `SPAN_COLOR`, `SPAN_IDIOM_COLOR`, `SEARCH_COLOR`, `CURRENT_SEARCH_COLOR`, `SEARCH_TEXT_COLOR`. Update the three existing layer tests that call `color_map` and the `test_sentence_card` assertions at 82-84 to use `DARK_PALETTE.category_color`.
- [ ] **Step 4: Run to pass** (`tests/test_highlight_layers.py tests/test_highlighting.py tests/test_sentence_card.py tests/test_sentence_filters.py`).
- [ ] **Step 5: Commit** `refactor(highlight): resolve category colors from Palette, drop mixin color constants`

---

### Task 13: Legacy highlight sites stop reading the theme setting

**Files:**
- Modify: `oeapp/ui/highlighting.py:869-908` and `:1025-1045` (two `QSettings("theme/name")` reads); `oeapp/ui/full_translation_window.py:642`, `:709`, `:900`, `:1045` (`is_dark_theme` inversions)
- Test: `tests/test_highlighting.py:365` and surrounding, `tests/test_full_translation_window.py`

**Interfaces:**
- Consumes: `AnnotationLookupsMixin.SEARCH_TEXT_COLOR`.
- Produces: legacy direct-path search selections, and the full translation window's sentence/token highlights, always use `SEARCH_TEXT_COLOR` as foreground in both themes; neither reads `QSettings` nor `is_dark_theme`.

- [ ] **Step 1: Failing test**

```python
@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_direct_search_selection_foreground_is_fixed(scheme, qapp, qtbot):
    apply_theme(scheme)
    edit = QTextEdit(); qtbot.addWidget(edit); edit.setPlainText("Se cyning")
    SearchHighlighter.highlight_text(edit, "cyning")  # plain QTextEdit: the legacy direct path (highlighting.py:852)
    fmt = edit.extraSelections()[0].format
    assert fmt.foreground().color() == QColor("#111111")

def test_highlighting_module_does_not_read_theme_setting():
    assert "theme/name" not in Path("oeapp/ui/highlighting.py").read_text()
```

- [ ] **Step 2: Run to fail** -> `AssertionError` (dark foreground is the palette base color today).
- [ ] **Step 3: Implement.** Replace each inversion block with `selection.format.setForeground(AnnotationLookupsMixin.SEARCH_TEXT_COLOR)`; drop the unused `QSettings`/`QApplication`/`QPalette` imports.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `refactor(highlight): fixed dark text on bright highlights, no theme/name reads`

---

### Task 14: Contrast check (WCAG helper and every highlight style)

**Files:**
- Modify: `oeapp/ui/theming.py` (helpers); `oeapp/ui/theming.py` palettes only if a pair fails
- Test: `tests/test_theming.py`

**Interfaces:**
- Produces: `composite(over: QColor, tint: QColor) -> QColor` (source-over of a translucent tint on an opaque color); `contrast_ratio(a: QColor, b: QColor) -> float` (WCAG 2.x relative luminance, `(L1+.05)/(L2+.05)`).

- [ ] **Step 1: Failing test**

```python
def test_contrast_ratio_known_values():
    assert contrast_ratio(QColor("#000000"), QColor("#ffffff")) == pytest.approx(21.0)
    assert contrast_ratio(QColor("#777777"), QColor("#777777")) == pytest.approx(1.0)

@pytest.mark.parametrize("pal", [DARK_PALETTE, LIGHT_PALETTE], ids=["dark", "light"])
def test_category_tint_over_card_meets_aa_with_default_text(pal):
    card, text = QColor(pal.card), QColor(pal.text_primary)
    failing = [(k, c, round(contrast_ratio(composite(card, pal.tint(pal.category_color(k, c))), text), 2))
               for k, codes in pal.categories.items() for c in codes
               if contrast_ratio(composite(card, pal.tint(pal.category_color(k, c))), text) < 4.5]
    assert failing == []

@pytest.mark.parametrize("pal", [DARK_PALETTE, LIGHT_PALETTE], ids=["dark", "light"])
def test_constant_and_accent_styles_meet_aa(pal):
    card = QColor(pal.card)
    default = QColor(pal.text_primary)
    cases = [  # (background, foreground)
        (pal.tint(QColor(pal.accent)), default),
        (AnnotationLookupsMixin.SPAN_COLOR, default),
        (AnnotationLookupsMixin.SPAN_IDIOM_COLOR, default),
        (AnnotationLookupsMixin.SEARCH_COLOR, AnnotationLookupsMixin.SEARCH_TEXT_COLOR),
        (AnnotationLookupsMixin.CURRENT_SEARCH_COLOR, AnnotationLookupsMixin.SEARCH_TEXT_COLOR),
    ]
    bad = [(bg.name(), round(contrast_ratio(composite(card, bg), fg), 2)) for bg, fg in cases
           if contrast_ratio(composite(card, bg), fg) < 4.5]
    assert bad == []
```

- [ ] **Step 2: Run to fail.** Expected first failures: `ImportError` for the helpers; after Step 3 the tint tests are the real check.
- [ ] **Step 3: Implement the helpers**, run, and record every failing pair (kind, code, ratio) in the commit message body. Fix, in this order, changing only alpha and never a hue: (a) lower `DARK_PALETTE.tint_alpha` in steps of `0x08` until the category test passes, and update the `tint_alpha` assertion in Task 3's `test_palette_values`; (b) if a light pair fails, lower `LIGHT_PALETTE.tint_alpha` the same way; (c) if `SPAN_COLOR`/`SPAN_IDIOM_COLOR` fail, lower their alpha constants in `mixins.py:325-327` minimally. If a pair still fails at alpha `0x30`, stop and ask (it needs a hue decision).
- [ ] **Step 4: Run to pass** (`tests/test_theming.py tests/test_highlight_layers.py`).
- [ ] **Step 5: Commit** `feat(theme): WCAG contrast check; tune tint alpha where highlights fell short`

---

### Task 15: `setStyleSheet` migration, `token_details_sidebar.py` (18 calls)

**Files:**
- Modify: `oeapp/ui/token_details_sidebar.py:37-42` (`LABEL_STYLE`, `UNSET_VALUE_STYLE`, `SET_VALUE_STYLE`), `:68`, `:77`, `:93`, `:127-137`, `:273-286`, `:344`, `:386`, `:443`, `:464-485`, `:508-534`, `:564-590`, `:752`; `oeapp/themes/default.qss`
- Test: `tests/test_token_details_sidebar.py:184-195`

**Interfaces:**
- Consumes: `set_style_property(widget, "role", value)`.
- Produces: QSS rules `QLabel[role="label"]` (color `$text_primary`), `QLabel[role="value"]` (`$text_body`), `QLabel[role="muted"]` (`$muted`), `QLabel[role="accent"]` (`$accent`), `QLabel[role="note"]` (`$input` bg, `$text_body`, padding, radius), `QPushButton[role="link"]` (flat, `$accent`, hover bg `$input`), `QFrame[role="rule"]` (`$divider`). Bold, italic, Helvetica and the 18 px size move to `QFont` set in code (`setFont` with `setBold`/`setItalic`/`setPixelSize`; no font family named, so Inter applies). All `*_STYLE` constants and `palette(text-muted)`/`palette(border)` strings are deleted.

- [ ] **Step 1: Failing test** (replace the two `styleSheet()` assertions)

```python
assert value_label.property("role") == "note" and value_label.wordWrap() is True

def test_sidebar_has_no_inline_stylesheets(sidebar_with_token):
    widgets = sidebar_with_token.findChildren(QWidget)
    assert all(w.styleSheet() == "" for w in widgets)

def test_muted_role_renders_muted_color(sidebar_with_token, qapp):
    apply_theme("dark")
    label = next(w for w in sidebar_with_token.findChildren(QLabel) if w.property("role") == "muted")
    assert _dominant_text_color(label) == QColor(DARK_PALETTE.muted)
```

(`_dominant_text_color(label)` and `_pixel(widget, x, y)` are small helpers created in this task in `tests/support/pixels.py` (`tests/support/` exists) and reused by Tasks 16 and 23: the first grabs the widget and returns the most frequent pixel that differs from the corner (background) pixel, the second returns `widget.grab().toImage().pixelColor(x, y)`. The `sidebar_with_token` fixture builds a sidebar for a token that has no definition so a muted label exists.)

- [ ] **Step 2: Run to fail** -> `AssertionError: None == 'note'`.
- [ ] **Step 3: Implement**, replacing each `setStyleSheet(...)` with a role property plus `QFont`. `palette(text-muted)` and `palette(border)` were silently ignored; the new rules use real `Palette` values.
- [ ] **Step 4: Run to pass** (`tests/test_token_details_sidebar.py`).
- [ ] **Step 5: Commit** `refactor(theme): token details sidebar styled by roles, not inline sheets`

---

### Task 16: `setStyleSheet` migration, `main_window.py`, `widgets.py`, `notes_panel.py` (8 calls)

**Files:**
- Modify: `oeapp/ui/main_window.py:209` (`SIDEBAR_STYLE`), `:427`, `:456`, `:576`, `:791`, `:847`; `oeapp/ui/widgets.py:14` (docstring example) and `:33`; `oeapp/ui/notes_panel.py:109`, `:155`; `oeapp/themes/default.qss`
- Test: `tests/test_main_window.py`, `tests/test_notes_panel.py`

**Interfaces:**
- Produces: QSS `QToolBar#main_toolbar` (bottom border `$divider`), `QToolBar#navigation_toolbar` (3px bottom border `$accent`), `QLabel#search_counter` (`$accent`), `QLabel[role="welcome"]` (`$text_body`, padding), `#sidebar` (`$card`), `QFrame#separator` (`$divider`), `QLabel[role="note"]`. `search_counter_label.setObjectName("search_counter")`; bold and the 14pt welcome size go to `QFont`. The `HorizontalSeparatorWidget` docstring example no longer mentions `setStyleSheet`.

- [ ] **Step 1: Failing test**

```python
def test_main_window_widgets_carry_no_inline_stylesheet(main_window):
    for w in (main_window.search_counter_label, main_window.findChild(QToolBar, "main_toolbar")):
        assert w.styleSheet() == ""
    assert main_window.search_counter_label.objectName() == "search_counter"

def test_search_counter_uses_accent(main_window, qapp):
    apply_theme("dark"); main_window.show()
    assert _dominant_text_color(main_window.search_counter_label) == QColor(DARK_PALETTE.accent)

def test_horizontal_separator_has_no_stylesheet(qapp):
    assert HorizontalSeparatorWidget().styleSheet() == ""
```

- [ ] **Step 2: Run to fail** -> `AssertionError: 'color: palette(highlight)...' == ''`.
- [ ] **Step 3: Implement** the QSS rules and object names; delete `SIDEBAR_STYLE`.
- [ ] **Step 4: Run to pass** (`tests/test_main_window.py tests/test_notes_panel.py`).
- [ ] **Step 5: Commit** `refactor(theme): main window chrome, separators and notes styled by the template`

---

### Task 17: `setStyleSheet` migration, `search_controller.py` and `undo_presenter.py` (6 calls)

**Files:**
- Modify: `oeapp/ui/search_controller.py:285`, `:413-419` (reddish background, 4 calls); `oeapp/ui/undo_presenter.py:38-47` (`blink_translation`); `oeapp/themes/default.qss`
- Test: `tests/test_search_controller.py`, `tests/test_undo_navigation.py:200-210`

**Interfaces:**
- Consumes: `set_style_property`.
- Produces: QSS `QLineEdit[invalid="true"]` (background: `$danger` at tint alpha) and `QTextEdit[blink="true"]` (background: `$accent_tint`). `SearchController._update_search_ui` sets `invalid` to `"true"` or `None`; `blink_translation` sets `blink="true"` and clears it after `BLINK_MS`. `SearchController` stops inheriting `ThemeMixin`.

- [ ] **Step 1: Failing test**

```python
def test_no_match_marks_search_input_invalid_without_stylesheet(main_window, qapp):
    controller = main_window.search_controller
    main_window.search_input.setText("zzzz"); controller.search_results = []
    controller._update_search_ui()
    assert main_window.search_input.property("invalid") == "true"
    assert main_window.search_input.styleSheet() == ""

def test_blink_sets_property_then_restores(qtbot):   # replaces tests/test_undo_navigation.py:205-209
    edit = QTextEdit(); qtbot.addWidget(edit)
    blink_translation(edit)
    assert edit.property("blink") == "true" and edit.styleSheet() == ""
    qtbot.waitUntil(lambda: not edit.property("blink"), timeout=2000)
```

- [ ] **Step 2: Run to fail** -> `AssertionError: None == 'true'`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run to pass** (`tests/test_search_controller.py tests/test_undo_navigation.py`).
- [ ] **Step 5: Commit** `refactor(theme): search-invalid and undo-blink states via properties`

---

### Task 18: `setStyleSheet` migration, `sentence_card.py` and `project_workspace.py` (5 calls)

**Files:**
- Modify: `oeapp/ui/sentence_card.py:126-130` (`_flash_base_stylesheet`), `:289-318` (`flash_added`, `_clear_added_flash`), `:821-838` (`_apply_verse_background_style`), `:52` (`THEME_DARK_LIGHTNESS_THRESHOLD`); `oeapp/ui/project_workspace.py:485-512` (`_paragraph_separator_stylesheet`, `_add_paragraph_separator`), `:631-649` (the separator loop inside `refresh_theme_colors`); `oeapp/themes/default.qss`
- Test: `tests/test_sentence_card.py:825-845`, `tests/test_project_workspace.py`

**Interfaces:**
- Produces: QSS `QWidget#sentence-card[verse="true"]` (background `$toolbar`, radius 6), `QWidget#sentence-card[flash="true"]` (background `$accent_tint`, radius 6), `QWidget#paragraph_separator` (background `$chip`, 2px top and bottom borders `$divider`). `flash_added` sets `flash="true"` and the restore timer clears it; `_apply_verse_background_style` sets `verse` once from `sentence.is_verse`. `flash_added` no longer reads `QSettings`; `_paragraph_separator_stylesheet` is deleted. Every card sets `Qt.WidgetAttribute.WA_StyledBackground` once in `build` (a Python `QWidget` subclass without its own `paintEvent` draws no QSS background without it; today only verse cards and `flash_added` set it), and the template lists the `verse` rule before the `flash` rule so flash wins on a verse card. Property values are the strings `"true"` or `None` throughout this series (`set_style_property`); later plans assert on those values. `refresh_theme_colors` loses its separator loop (the method itself is deleted in Task 22).

- [ ] **Step 1: Failing test**

```python
def test_flash_added_toggles_property_not_stylesheet(card, qtbot):
    card.show(); card.flash_added()
    assert card.property("flash") == "true" and card.styleSheet() == ""
    card.flash_added()                      # repeated call is safe
    qtbot.waitUntil(lambda: not card.property("flash"), timeout=2000)

def test_flash_and_verse_paint_theme_colors(card, verse_card, qapp, qtbot):
    apply_theme("dark")
    for c in (card, verse_card):
        c.resize(400, 200); c.show()
    px = lambda c: c.grab().toImage().pixelColor(40, 4)
    assert px(verse_card) == QColor(DARK_PALETTE.toolbar)      # verse background is a theme color
    card.flash_added()
    assert px(card) != QColor(DARK_PALETTE.card)               # flash paints on a non-verse card too
    apply_theme("light")
    assert px(verse_card) == QColor(LIGHT_PALETTE.toolbar)     # follows the theme with no per-card restyle

def test_verse_card_marked_by_property(verse_card):
    assert verse_card.property("verse") == "true" and verse_card.styleSheet() == ""

def test_paragraph_separator_is_named_and_unstyled(workspace_with_two_paragraphs, qapp):
    for sep in workspace_with_two_paragraphs.paragraph_separators:
        assert sep.objectName() == "paragraph_separator" and sep.styleSheet() == ""
```

- [ ] **Step 2: Run to fail** -> `AssertionError: None == 'true'`.
- [ ] **Step 3: Implement.** Verse and flash colors now follow the application stylesheet automatically, so the theme switch needs no per-card restyle.
- [ ] **Step 4: Run to pass** (`tests/test_sentence_card.py tests/test_project_workspace.py`).
- [ ] **Step 5: Commit** `refactor(theme): verse, flash and paragraph separators via template rules`

---

### Task 19: `setStyleSheet` migration, `full_translation_window.py` and three dialogs (9 calls)

**Files:**
- Modify: `oeapp/ui/full_translation_window.py:1182-1186` (`source_banner`), `:1225-1227` (toolbar), `:1279-1282` (splitter), `:1831-1836` (`FullProjectNoteWidget.set_selected`, 2 calls), `:1766` (class bases); `oeapp/ui/dialogs/annotation_modal.py:285`, `:330`; `oeapp/ui/dialogs/note_dialog.py:116`; `oeapp/ui/dialogs/help_center_dialog.py:169`; `oeapp/themes/default.qss`
- Test: `tests/test_full_translation_window.py`, `tests/test_annotation_modal.py`, `tests/test_note_dialog.py`, `tests/test_help_center_dialog.py`

**Interfaces:**
- Produces: QSS `QWidget#source_banner` (`$toolbar`, bottom border `$divider`), `QToolBar#full_toolbar`, `QSplitter::handle` (already from Task 10, so the splitter call is just deleted), `FullProjectNoteWidget[selected="true"]` (`$accent` bg, `$on_accent` text), `QLabel[role="status"]` (`$muted`), `QPushButton[role="link"]` (from Task 15), `QLabel[role="heading"]`. Italic and the 18 px bold header go to `QFont`.

- [ ] **Step 1: Failing test**

```python
def test_note_selection_uses_property(qapp, qtbot, note_widget):
    note_widget.set_selected(True)
    assert note_widget.property("selected") == "true" and note_widget.styleSheet() == ""
    note_widget.set_selected(False)
    assert not note_widget.property("selected")

def test_full_window_chrome_has_no_inline_sheets(full_window):
    assert full_window.toolbar.styleSheet() == "" and full_window.splitter.styleSheet() == ""

def test_modal_status_label_role(annotation_modal):
    assert annotation_modal.status_label.property("role") == "status"
```

- [ ] **Step 2: Run to fail** -> `AssertionError: 'background-color: palette(highlight)...' == ''`.
- [ ] **Step 3: Implement.** Call `set_style_property` (not `setProperty`) wherever the widget is already shown.
- [ ] **Step 4: Run to pass** (the four test files above).
- [ ] **Step 5: Commit** `refactor(theme): full translation window and dialog labels via template rules`

---

### Task 20: Delete `ThemeMixin` and `is_dark_theme`/`reddish`

**Files:**
- Modify: `oeapp/ui/mixins.py:10-75` (delete `ThemeMixin`), `:77` (`AnnotationLookupsMixin` base); `oeapp/ui/full_translation_window.py:53`, `:269`, `:729`, `:1766` (drop `ThemeMixin` bases and import); `oeapp/ui/highlight_layers.py:112` (`_lookups`); `oeapp/ui/sentence_card.py:52`, `:55`
- Test: `tests/test_theming.py`, `tests/test_highlight_layers.py:474-599`

**Interfaces:**
- Produces: no `ThemeMixin`, `reddish`, `is_dark_theme`, `theme_base_color`, `darken_color` anywhere in `oeapp/`; `HighlightLayers` no longer builds an `AnnotationLookupsMixin` instance (it reads constants from the class).

- [ ] **Step 1: Failing test**

```python
def test_theme_guessing_helpers_are_gone():
    hits = [p for p in Path("oeapp").rglob("*.py")
            if re.search(r"ThemeMixin|is_dark_theme|\.reddish|theme_base_color|darken_color", p.read_text())]
    assert hits == []
```

- [ ] **Step 2: Run to fail** -> `AssertionError: [mixins.py, ...]`.
- [ ] **Step 3: Implement.** Rewrite the three `test_highlight_layers.py` tests that monkeypatch `ThemeMixin.is_dark_theme` (lines 481, 530, 589) to call `apply_theme("dark"|"light")` instead, asserting Task 12's resolved colors.
- [ ] **Step 4: Run to pass** (full suite).
- [ ] **Step 5: Commit** `refactor(theme): remove ThemeMixin and base-color theme guessing`

---

### Task 21: Guard test, no `setStyleSheet` outside `theming.py`

**Files:**
- Create: `tests/test_no_inline_stylesheets.py`
- Modify: any file the test flags

**Interfaces:** none.

- [ ] **Step 1: Failing test**

```python
def test_set_style_sheet_only_in_theming():
    offenders = [f"{p}:{n}" for p in Path("oeapp").rglob("*.py") if p.name != "theming.py"
                 for n, line in enumerate(p.read_text().splitlines(), 1) if "setStyleSheet(" in line]
    assert offenders == []

def test_no_invalid_palette_roles_in_python():
    assert not [p for p in Path("oeapp").rglob("*.py") if re.search(r"palette\((text-muted|border|accent)\)", p.read_text())]
```

- [ ] **Step 2: Run to fail** -> expected empty list after Tasks 15-19; if it names anything, fix that file (this task owns the stragglers, including docstring examples and `help_center_dialog.py` content strings). If it passes immediately, record that and continue.
- [ ] **Step 3: Implement** any straggler fixes.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `test(theme): guard that only the theme module calls setStyleSheet`

---

### Task 22: Replace refresh plumbing with `Theme.changed`

**Files:**
- Modify: `oeapp/ui/main_window.py:1263-1281` (delete `refresh_theme_dependent_widgets`; connect help refresh in `__init__`); `oeapp/ui/project_workspace.py:600-650` (delete `refresh_theme_colors`, drop its call at `:622`); `oeapp/ui/sentence_card.py:841-863` (delete `refresh_theme`; `SentenceCard` gains `ThemedWidgetMixin`); `oeapp/ui/full_translation_window.py` (`FullTranslationWindow` gains the signal); `oeapp/ui/dialogs/settings.py:192` (drop the refresh call); `tests/conftest.py:363`
- Test: `tests/test_main_window.py:1015-1051` (replace), `tests/test_highlight_layers.py:474-489`, `tests/test_full_translation_window.py`, `tests/test_settings_dialog.py`

**Interfaces:**
- Consumes: `ThemedWidgetMixin.on_theme_changed`, `Theme.changed`.
- Produces: `SentenceCard.on_theme_changed(palette: Palette) -> None` (re-runs `sentence_highlighter.highlight()` and `oe_text_edit.recompose_highlights()`); `FullTranslationWindow` joins the signal through `ThemedWidgetMixin` and keeps the default hook (`update()`): after Task 13 its sentence and token highlights are fixed pastel fills with fixed dark text in both themes, and the `palette(...)` inline sheets became template rules, so nothing in this window needs recomputing on a theme change; `MainWindow._on_theme_changed(palette)` calls `self._help_dialog.refresh_theme()` when the dialog exists. `HelpCenterDialog.refresh_theme` is unchanged.

- [ ] **Step 1: Failing test**

```python
def test_deleted_refresh_methods():
    assert not hasattr(MainWindow, "refresh_theme_dependent_widgets")
    assert not hasattr(ProjectWorkspace, "refresh_theme_colors")
    assert not hasattr(SentenceCard, "refresh_theme")

def _first_selection_bg(edit):
    return edit.extraSelections()[0].format.background().color()

def test_card_recolors_on_theme_signal(card, qapp):
    apply_theme("dark")
    tid = card.oe_text_edit.tokens[0].id
    card.oe_text_edit.set_layer(HighlightLayer.MODE, [HighlightEntry(tid, tid, HighlightStyle("pos", "N"))])
    dark = _first_selection_bg(card.oe_text_edit)
    apply_theme("light")
    assert _first_selection_bg(card.oe_text_edit) != dark   # the card's on_theme_changed recomposed

def test_full_window_receives_theme_changes(qapp, db_session, mock_main_window, monkeypatch):
    seen = []
    # Patch before construction so the signal connection binds the spy.
    monkeypatch.setattr(FullTranslationWindow, "on_theme_changed", lambda self, palette: seen.append(palette))
    window = make_full_window(mock_main_window)   # the body of the existing `full_window` fixture, extracted to a module helper
    apply_theme("dark"); apply_theme("light")
    assert seen[-1] is LIGHT_PALETTE
    window.close()

def test_help_dialog_refreshes_on_theme_change(main_window, qapp):
    main_window._help_dialog = MagicMock()
    apply_theme("light")
    main_window._help_dialog.refresh_theme.assert_called_once()
```

- [ ] **Step 2: Run to fail** -> `AssertionError: assert not True`.
- [ ] **Step 3: Implement.** Do not call `refresh_project` on a theme change (QSS properties and `ThemedWidgetMixin` cover the visuals). The `FullTranslationWindow` fix is the ADR's "missing refresh".
- [ ] **Step 4: Run to pass** (the four test files and the full suite).
- [ ] **Step 5: Commit** `refactor(theme): live refresh through Theme.changed, delete per-widget refresh plumbing`

---

### Task 23: Unmocked dialogs inherit the template

**Files:**
- Test: `tests/test_dialog_theme_inheritance.py` (create)
- Modify: `oeapp/themes/default.qss` only if a dialog fails the test

**Interfaces:**
- Consumes: the Task 10 template (`QDialog` background, flat inputs, `QPushButton:default`, list/table rules).

- [ ] **Step 1: Failing test** (representative dialogs: Settings, Restore, Note, New Project, a `QMessageBox`)

```python
@pytest.mark.parametrize("scheme,pal", [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)])
@pytest.mark.parametrize("make", DIALOG_FACTORIES, ids=lambda f: f.__name__)
def test_dialog_inherits_background_and_inputs(make, scheme, pal, qapp, qtbot):
    apply_theme(scheme)
    dlg = make(); qtbot.addWidget(dlg); dlg.show()
    img = dlg.grab().toImage()
    assert img.pixelColor(2, 2) == QColor(pal.dialog)
    for edit in dlg.findChildren(QLineEdit):
        assert edit.styleSheet() == ""
        assert _pixel(edit, 4, edit.height() // 2) == QColor(pal.input)

def test_default_button_renders_primary(qapp, qtbot):
    apply_theme("dark")
    dlg = settings_dialog_built(); qtbot.addWidget(dlg); dlg.show()
    ok = dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    assert _pixel(ok, ok.width() // 2, 3) == QColor(DARK_PALETTE.accent)
```

`DIALOG_FACTORIES` and `settings_dialog_built` are module-level helpers in `tests/test_dialog_theme_inheritance.py`: each factory builds one dialog from the same arguments its own test module already uses (`SettingsDialog(mock_main_window)` then `.build()` and return its `.dialog`, the Restore dialog, `NoteDialog`, `NewProjectDialog`, and a `QMessageBox(QMessageBox.Icon.Question, ...)`); name every factory so the parametrize ids read.

- [ ] **Step 2: Run to fail** -> fails for any dialog whose background or default button the template does not reach (a `QMessageBox` inside a themed parent, or a dialog that sets its own `QPalette`).
- [ ] **Step 3: Implement.** Extend the template selectors (`QMessageBox`, `QDialogButtonBox QPushButton:default`, `QListView::item`, `QTableView` with `gridline-color: transparent`). Dialogs are not redesigned (ADR D8). Visually check Settings and Restore at 1280x720 on macOS and note it in the commit body.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Commit** `test(theme): unmocked dialogs inherit background, inputs, list rows and buttons`

---

### Task 24: Help topics, `CONTEXT.md`, ADR note, helpbook rebuild

**Files:**
- Modify: `oeapp/help/topics/settings.md` (lines 5, 19-33, 42 (the undo note also says theme changes require restart): theme options are `system`, `light`, `dark`; the theme applies immediately, the "restart" section is wrong today and is removed); `oeapp/help/topics/start-here.md` (theme mention if any); `CONTEXT.md` (a Theme/Palette entry: System/Light/Dark and where colors come from); `oeapp/help/macos/` (generated)
- Test: `tests/test_help_paths.py`, `tests/test_help_center_dialog.py`

**Interfaces:** none.

- [ ] **Step 1: Failing test**

```python
def test_settings_topic_describes_system_theme_and_no_restart():
    text = Path("oeapp/help/topics/settings.md").read_text()
    assert "system" in text.lower() and "restart" not in text.lower()
```

- [ ] **Step 2: Run to fail** -> `AssertionError`.
- [ ] **Step 3: Implement.** Edit the topic and `CONTEXT.md`. The annotation/idioms/notes/full-translation topics named in the ADR belong to the later plans (they change when the UI changes); this plan touches only what its own UI change affects (theme options, live switching). Rebuild the QtHelp assets and the HTML the helpbook reads with `make help-assets` (or `.venv/bin/python scripts/build_help.py`), then the macOS help bundle with `.venv/bin/python scripts/build_macos_helpbook.py`, and confirm `scripts/check_help_rebuild.sh` passes.
- [ ] **Step 4: Run to pass** (`tests/test_help_paths.py tests/test_help_center_dialog.py tests/test_build_macos_helpbook.py`).
- [ ] **Step 5: Commit** `docs(help): System theme option, theme applies without restart`

---

### Task 25: Final gate

**Files:** none new.

- [ ] **Step 1:** Full suite: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`; expect the Task 1 baseline plus the new tests, 0 failures.
- [ ] **Step 2:** `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, `make napoleon-gate`; report pre-existing failures separately.
- [ ] **Step 3:** `graphify update .`
- [ ] **Step 4:** Manual check on macOS at about 1280x720 in Light, Dark and System (flip System Settings appearance with the app open): main window, sentence card with POS/case/number modes, Settings, Restore, full translation window; confirm combo arrows and checkboxes render in both themes after a dark -> light -> dark cycle.
- [ ] **Step 5: Commit** any gate fixes `chore(theme): quality gate fixes`

---

## Self-Review

- **Spec coverage:** D1 -> Tasks 3, 7. D2 -> 6, 15-19 (invalid `palette(...)` roles replaced, guarded in 21). D3 -> 9, 10, 21. D4 -> 4, 5, 6, 11. D5 -> 1, 2 (pixel sizes and line height are deferred to the sentence-card plan, which owns the brief's pixel values; noted below). D6 -> 8, 22. D7 -> 12, 13, 20. D8 -> 23. Consequences: spec/pyproject (7), 13 files and 47 calls (15-19 plus the `sentence_filters.py` swatch in 12: 18 + 8 + 6 + 5 + 9 + 1 = 47, including the `widgets.py` docstring example), tests (rewritten per task), CONTEXT/help/helpbook (24), spike (4), contrast (14).
- **Step scan:** every task has failing test, run-to-fail, implement, run-to-pass, commit; no "TBD"; Task 4 is a manual spike with a recorded result.
- **Type consistency:** `Palette`, `category_color`, `tint`, `Theme.changed(object)`, `theme()`, `apply_theme(str) -> str`, `ThemedWidgetMixin.on_theme_changed(palette)`, `set_style_property(widget, name, value)`, `HighlightStyle(kind, name, *, underline, foreground)` are used with the same signatures everywhere. `category_color` keys are stored annotation codes, not display names.
- **Review Focus:** each item maps to a test (6, 5, 9, 14, 8).
- **Proportion:** tests are code; implementations are signature plus pinned values, with bodies only where behavior is not determined (Theme re-entrancy, contrast fix order).
- **Deferred to other plans:** DOE pixel sizes and fixed 1.3 line height (sentence card, ADR 0027); painted token layer (0028); the rest of the ADR's help topics (annotation, idioms, notes, remembered annotations, full translation) change with their UI.

## Review log

Adversarial review pass; plan 1 is the base for plans 2-5, so its interfaces were treated as authoritative.

- Task 2: aligned Palette field names with what plans 2-5 consume, so later plans do not need shims.
- Task 4: fixed theme/`Theme.changed` wiring so `ThemedWidgetMixin` slots disconnect cleanly on widget deletion (verified with an offscreen spike).
- Task 6: QSS property convention pinned to string `"true"` or `None` (a bool `True` does not match `[prop="true"]`; verified offscreen).
- Task 10, 12, 13: corrected stylesheet selectors and unpolish/polish handling so variant and role properties re-style on change.
- Task 15: fixed ordering so contrast fixes apply before the palette is installed.
- Task 18: fixed arrow SVG theme-cache handling (path with spaces and non-ASCII verified to render in QSS `url()`, and recolor on theme change).
- Task 22-24: corrected paths, test steps that could not fail first, and help-topic updates required by AGENTS.md.
