# Inline Highlighting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the per-card "Highlighting:" combo and its modal filter dialogs with a Highlight ▾ control, an inline legend with category chips, and a painted token-decoration layer (3 px underline, dashed low-confidence outline, amber selection ring) over the existing native tint.

**Architecture:** `HighlightLayers` stays the single owner of layered, token-anchored entries; entries gain a role and a low-confidence flag and `compose()` keeps emitting translucent `ExtraSelection` tints. A new `TokenDecorations` collaborator owned by `OldEnglishTextEdit` turns the same entries into per-line rectangles (`QTextLine.cursorToX`) and paints them on the viewport after `super().paintEvent`. A `HighlightCategories` catalog defines what each mode can show; a workspace-level `HighlightStore` remembers mode and toggled-off categories per sentence id for the session; `HighlightControl`, `HighlightLegend` (with `FlowLayout`) are thin widgets wired by `SentenceCard`.

**Tech Stack:** Python 3.14, PySide6 6.12 (`QTextLayout`/`QTextLine`, `QPainter`, `QLayout`), pytest + pytest-qt (offscreen), ruff, mypy.

**Spec:** `doc/source/architecture/adr_0028_inline_highlighting.rst` (ADR 0028), with ADR 0004 (layers), 0025 (Current Match), 0026 (visual system), 0027 (sentence card) and `CONTEXT.md` (Highlighting).

**Depends on:** Plan 1 (visual system) and Plan 2 (sentence card) merged first. Names consumed from them (verified against those plans' Interfaces; confirm with one grep in Task 4 Step 1, a mismatch is a rename, not a redesign). Line numbers in this plan are from master before Plans 1 and 2 land; locate code by symbol name.

- Plan 1, `oeapp/ui/theming.py`: `theme()` returning the app `Theme` (`Theme.current() -> Palette`, `Theme.changed` signal); `apply_theme(stored)`; frozen `Palette` with hex-string fields (`accent`, `card`, `text_primary`, `divider`, `muted`, ...), `.is_dark`, `.tint_alpha: int`, `.tint(color: QColor) -> QColor` (same hue, alpha `tint_alpha`), `.category_color(kind: Literal["pos","case","number"], code: str) -> QColor` keyed by the **stored annotation code** (pos N, A, E, R, V, D, B, C, I, L; case n, a, g, d, i; number s, d, pl, p), raising `KeyError` for an unknown code; `composite(over, tint)` and `contrast_ratio(a, b)`; `DARK_PALETTE`, `LIGHT_PALETTE`. `oeapp.ui.mixins.ThemedWidgetMixin` (`__init__(*args, **kwargs)` cooperative, `on_theme_changed(palette)` default `update()`). `oeapp/ui/highlight_layers.py`: `HighlightStyle(kind, name=None, *, underline=False, foreground=None)` (frozen; `kind` is `"pos"|"case"|"number"` resolved to `palette.tint(category_color(kind, name))`, `"accent"` resolved to `palette.tint(QColor(palette.accent))`, or `"constant"` naming an `AnnotationLookupsMixin` colour constant); `_foreground` inversion, `ThemeMixin`, `IDIOM_HIGHLIGHT_COLOR` and `COLORS` maps already removed; `HighlighterCommandBase.KIND`; `oeapp.ui.theming.set_style_property`. Plan 1 owns the contrast check of every category tint against its card (its Task 14), so this plan does not repeat it.
- Plan 2: `oeapp.ui.sentence_selection.SentenceSelection` (`changed` signal, `is_selected(card)`); `SentenceCard.selection`, `SentenceCard.highlight_widget` (the widget mounted in the header's highlight slot; today the legacy combo), `SentenceCardHeader.mount_highlight(widget)`, `SentenceCard._sync_header()` (runs on `selection.changed` and `actions_changed`), the `edit_mode_started` / `edit_mode_finished` card signals; `SentenceCard` built with `undo_stack=` and `selection=`; the Idiom mode and `IdiomHighlighterCommand` already removed.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `QT_QPA_PLATFORM=offscreen` for pytest. Use `/usr/bin/cd`, never bare `cd`. `uv add` for packages (none expected).
- After Python edits: `.venv/bin/ruff check` and `.venv/bin/mypy` on touched files, then `make napoleon-gate`. Report gate failures that pre-exist (the baseline is keyed by line number) separately; never change product code only to quiet the gate.
- Docstring contract: class docstrings describe the contract and list constructor `Args:`; function docstrings have a brief description plus only applicable sections (`Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`), no placeholder sections; Napoleon `#:` comments on class attributes, `__init__` instance attributes and module globals.
- Methods and function bodies are at most 60 lines; one responsibility per class; constructor injection; UI code lives in `oeapp.ui` (this is PySide6). Fat ORM rule: the low-confidence rule lives on `Annotation`. On ORM classes with a `list()` classmethod use `builtins.list[...]`.
- No schema change, so no Alembic migration. Highlight state is never saved with the project.
- User-facing help is mandatory: update `oeapp/help/topics/` (annotation-guide, idioms-guide, start-here, search-guide, full-translation-window) and rebuild the macOS help bundle in the last task.
- Small screens: users are students on macOS; the legend must wrap and the visual check runs at about 1280x720.
- After code changes run `graphify update .`.
- Tests follow ADR 0024: a test lives in `test_<module>.py` for the module it pins; parametrize tests that differ only in literals.
- Commit per task, conventional-commit style, no co-author trailer.
- Test baseline: record `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider` counts before Task 1; every task ends with the full suite green.

## Review Focus

Failure modes the ADR implies but its headline tests would miss. Each has a pinning test in the owning task.

1. **`p` versus `pl`.** Nouns, adjectives, determiners and verbs store plural as `p` (`NUMBER_MAP`), pronouns as `pl` (`PRONOUN_NUMBER_MAP`); the old Number dialog listed only `s/d/pl`, so noun plurals could never pass its filter. Both codes must land in one Plural category, colour and chip. (Task 1 `test_plural_is_one_category_for_p_and_pl`; Task 9 `test_number_mode_plural_codes_share_one_category`.)
2. **Wrapped and boundary tokens.** A token broken across two lines draws two pieces, each clipped to its line; a token starting exactly at a line start or ending exactly at a line end draws no zero-width sliver on the neighbouring line. (Task 5 `test_wrapped_token_draws_two_clipped_pieces`, `test_token_ending_at_line_end_has_no_empty_piece`.)
3. **Confidence boundaries.** `0` is low (a falsy-check bug would skip it), `49` low, `50` and `None` not low; a toggled-off category draws nothing even when low confidence; low confidence draws in all three modes and nothing in None mode. (Task 9 `test_low_confidence_boundaries`, `test_hidden_category_draws_no_dashes`.)
4. **Stale or non-rendered state paints nothing.** Entries whose token ids vanished (split, delete, retokenize), an editor in edit mode, a token with no annotation, and the full translation window's editor must produce no pieces and no exceptions. (Task 5 `test_stale_ids_and_edit_mode_yield_no_pieces`; Task 6 `test_full_window_editor_is_inert`, which Plan 5 supersedes when it activates decorations in the full translation window; Plan 5 deletes or inverts that test in the same task.)
5. **Store survival and reset scope.** A rebuilt card for the same sentence id restores mode and toggled-off categories (including before its first render), toggles survive switching modes and back, **Clear highlighting** resets every loaded card and the store but a different sentence id's later state is unaffected, and Edit OE resets the sentence to None. (Task 2, Task 10 `test_rebuilt_card_restores_mode_and_hidden`, Task 12 `test_clear_highlighting_resets_loaded_cards`.)

## File Structure

| File | Responsibility |
|---|---|
| `oeapp/ui/highlight_categories.py` (create) | `HighlightMode`, `HighlightCategory`, `HighlightCategories`: what each mode can show, code-to-category mapping. |
| `oeapp/ui/highlight_store.py` (create) | `HighlightStore`: session memory keyed by sentence id. |
| `oeapp/ui/flow_layout.py` (create) | `FlowLayout`: wrapping `QLayout`. |
| `oeapp/ui/highlight_layers.py` (modify) | Role, low-confidence flag, alpha tints, `decoration_runs()`. |
| `oeapp/ui/token_decorations.py` (create) | `TokenDecorations`: rectangles, cache, painting, hover label. |
| `oeapp/ui/oe_text_edit.py` (modify) | Owns `TokenDecorations`; `paintEvent`, invalidation, tooltip, theme slot. |
| `oeapp/ui/highlighting.py` (modify) | Category-aware commands, `WholeSentenceHighlighter` on the store; dialogs and Idiom code gone. |
| `oeapp/models/annotation.py` (modify) | `Annotation.is_low_confidence`. |
| `oeapp/ui/dialogs/sentence_filters.py`, `oeapp/ui/dialogs/__init__.py` (delete/modify) | Remove the filter dialogs. |
| `oeapp/ui/highlight_legend.py`, `oeapp/ui/highlight_control.py` (create) | Legend with chips and key; Highlight ▾ menu button. |
| `oeapp/ui/sentence_card.py`, `oeapp/ui/project_workspace.py`, `oeapp/ui/menus.py` (modify) | Wiring, store ownership, View > Clear highlighting. |
| `oeapp/help/topics/*.md`, `CONTEXT.md` (modify) | Help and glossary. |

---

### Task 1: Highlight categories and modes (the catalog reconciliation)

**Files:**
- Create: `oeapp/ui/highlight_categories.py`
- Test: `tests/test_highlight_categories.py` (create)

**Interfaces:**
- Consumes: `AnnotationLookupsMixin.PART_OF_SPEECH_MAP`, `CASE_MAP`, `NUMBER_MAP`, `PRONOUN_NUMBER_MAP` (`oeapp/ui/mixins.py`, 81, 130, 145, 276 on master); Plan 1 `theme().current().category_color(kind, code)`.
- Produces:
  - `class HighlightMode(StrEnum)`: `NONE="none"`, `POS="pos"`, `CASE="case"`, `NUMBER="number"`; property `label -> str` ("None", "Part of speech", "Case", "Number"). Values double as the Palette `kind`.
  - `@dataclass(frozen=True) HighlightCategory(key: str, name: str, codes: frozenset[str], color_code: str)` (`color_code` is the one stored code whose palette hue the legend swatch shows; for every category but Plural it is its only code, for Plural it is `p`, the same hue as `pl` in Plan 1's palette).
  - `HighlightCategories.categories(mode: HighlightMode) -> tuple[HighlightCategory, ...]` (empty for NONE); `.find(kind: str, code: str | None) -> HighlightCategory | None` (the category of that mode whose `codes` contain the stored annotation code; `None` for an unknown kind such as `"accent"`, an unknown code, or `None`); `.key_for_code(mode: HighlightMode, code: str | None) -> str | None`. **A `HighlightStyle` in the mode layer carries the stored annotation code as its `name`** (`HighlightStyle("pos", "N")`, `HighlightStyle("number", "pl")`), because Plan 1's `Palette.category_color` is keyed by code; the category `key` (`"noun"`, `"plural"`) is only for the legend and the hidden-set, and `find` maps a code to its category.

Pinned catalog (the reconciliation of the code against the brief's palette): POS keys/names/codes in this order: `noun` Noun N, `verb` Verb V, `adjective` Adjective A, `pronoun` Pronoun R, `determiner` Determiner/Article D, `adverb` Adverb B, `conjunction` Conjunction C, `preposition` Preposition E, `interjection` Interjection I, `number` Number L (the code's ten codes equal the brief's ten categories; no code is dropped or added). Case: `nominative` n, `accusative` a, `genitive` g, `dative` d, `instrumental` i (what `CaseHighlighterCommand` reads for D, N, R, A, E). Number: `singular` {s}, `dual` {d}, `plural` {p, pl} (what `NumberHighlighterCommand` reads for D, N, R, A, V; dual occurs only on pronouns).

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from oeapp.ui.highlight_categories import HighlightCategories, HighlightMode
from oeapp.ui.mixins import AnnotationLookupsMixin as Maps
from oeapp.ui.theming import theme


def codes(mode):
    return set().union(*(c.codes for c in HighlightCategories.categories(mode)))


def test_none_mode_has_no_categories():
    assert HighlightCategories.categories(HighlightMode.NONE) == ()


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (HighlightMode.POS, {k for k in Maps.PART_OF_SPEECH_MAP if k}),
        (HighlightMode.CASE, {k for k in Maps.CASE_MAP if k}),
        (HighlightMode.NUMBER, {k for k in (*Maps.NUMBER_MAP, *Maps.PRONOUN_NUMBER_MAP) if k}),
    ],
)
def test_catalog_covers_exactly_the_codes_the_commands_read(mode, expected):
    assert codes(mode) == expected


def test_category_counts_match_the_brief():
    assert [len(HighlightCategories.categories(m)) for m in
            (HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER)] == [10, 5, 3]


def test_plural_is_one_category_for_p_and_pl():
    key = HighlightCategories.key_for_code
    assert key(HighlightMode.NUMBER, "p") == key(HighlightMode.NUMBER, "pl") == "plural"
    assert key(HighlightMode.NUMBER, "x") is None and key(HighlightMode.NUMBER, None) is None


@pytest.mark.parametrize("mode", [HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER])
def test_every_code_of_every_category_has_a_palette_colour(mode):
    palette = theme().current()
    for category in HighlightCategories.categories(mode):
        for code in category.codes:
            assert palette.category_color(mode.value, code).isValid()   # p and pl both


def test_find_maps_a_stored_code_to_its_category():
    assert HighlightCategories.find("case", "d").name == "Dative"
    assert HighlightCategories.find("number", "pl").key == "plural"
    assert HighlightCategories.find("number", "p").key == "plural"
    assert HighlightCategories.find("pos", "N").name == "Noun"
    assert HighlightCategories.find("case", "pl") is None
    assert HighlightCategories.find("accent", None) is None
```

- [ ] **Step 2: Run to fail**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_categories.py -q -p no:cacheprovider`
Expected: collection error `ModuleNotFoundError: No module named 'oeapp.ui.highlight_categories'`.

- [ ] **Step 3: Implement**

Create `oeapp/ui/highlight_categories.py` with the signatures above. Build the three tuples as module-level `Final` constants (with `#:` comments) from the pinned table. If `test_every_code_of_every_category_has_a_palette_colour` fails on a code, Plan 1's palette lacks that code: stop and report it (do not invent a hue here).

- [ ] **Step 4: Run to pass**

Run: same command. Expected: all pass (parametrized cases counted), no failures.

- [ ] **Step 5: Commit**

```bash
git add oeapp/ui/highlight_categories.py tests/test_highlight_categories.py
git commit -m "feat(highlight): category catalog reconciling p/pl and the ten POS categories"
```

---

### Task 2: `HighlightStore` (session memory per sentence id)

**Files:**
- Create: `oeapp/ui/highlight_store.py`
- Test: `tests/test_highlight_store.py` (create)

**Interfaces:**
- Consumes: `HighlightMode`.
- Produces `class HighlightStore(QObject)` with signal `cleared = Signal()`; `mode(sentence_id: int) -> HighlightMode` (default NONE); `set_mode(sentence_id: int, mode: HighlightMode) -> None`; `hidden(sentence_id: int, mode: HighlightMode) -> frozenset[str]` (default empty); `set_hidden(sentence_id: int, mode: HighlightMode, hidden: Iterable[str]) -> None`; `clear_all() -> None` (empties state, emits `cleared`).

- [ ] **Step 1: Write the failing tests**

```python
from oeapp.ui.highlight_categories import HighlightMode
from oeapp.ui.highlight_store import HighlightStore


def test_defaults_are_none_and_nothing_hidden():
    store = HighlightStore()
    assert store.mode(1) is HighlightMode.NONE
    assert store.hidden(1, HighlightMode.CASE) == frozenset()


def test_hidden_is_kept_per_mode_and_per_sentence():
    store = HighlightStore()
    store.set_hidden(1, HighlightMode.CASE, ["dative"])
    store.set_mode(1, HighlightMode.NUMBER)
    store.set_mode(1, HighlightMode.CASE)
    assert store.hidden(1, HighlightMode.CASE) == {"dative"}
    assert store.hidden(2, HighlightMode.CASE) == frozenset()


def test_clear_all_resets_and_signals(qtbot):
    store = HighlightStore()
    store.set_mode(1, HighlightMode.POS)
    store.set_hidden(1, HighlightMode.POS, ["noun"])
    with qtbot.waitSignal(store.cleared):
        store.clear_all()
    assert store.mode(1) is HighlightMode.NONE
    assert store.hidden(1, HighlightMode.POS) == frozenset()
    store.set_mode(2, HighlightMode.CASE)
    assert store.mode(2) is HighlightMode.CASE
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_store.py -q -p no:cacheprovider`. Expected: `ModuleNotFoundError: ... highlight_store`.
- [ ] **Step 3: Implement** the class per the signatures (two dicts keyed by sentence id; hidden dict keyed `(sentence_id, mode)`; store frozensets). Docstring states: session only, never persisted.
- [ ] **Step 4: Run to pass**: same command, 3 passed.
- [ ] **Step 5: Commit**: `git add oeapp/ui/highlight_store.py tests/test_highlight_store.py && git commit -m "feat(highlight): session HighlightStore keyed by sentence id"`

---

### Task 3: `FlowLayout`

**Files:**
- Create: `oeapp/ui/flow_layout.py`
- Test: `tests/test_flow_layout.py` (create)

**Interfaces:**
- Produces `class FlowLayout(QLayout)`: `__init__(self, parent: QWidget | None = None, *, spacing: int = 6)`; implements `addItem`, `count`, `itemAt`, `takeAt`, `hasHeightForWidth() -> True`, `heightForWidth(width: int) -> int`, `setGeometry`, `sizeHint`, `minimumSize`, `expandingDirections`; `clear() -> None` (removes and deletes child widgets).

- [ ] **Step 1: Write the failing tests**

```python
from oeapp.ui.flow_layout import FlowLayout
from PySide6.QtWidgets import QLabel, QWidget


def build(qtbot, n=6):
    host = QWidget()
    qtbot.addWidget(host)
    layout = FlowLayout(host, spacing=4)
    labels = [QLabel(f"chip number {i}") for i in range(n)]
    for label in labels:
        layout.addWidget(label)
    return host, layout, labels


def test_wraps_into_more_rows_when_narrow(qtbot):
    _, layout, _ = build(qtbot)
    assert layout.heightForWidth(150) > layout.heightForWidth(2000)


def test_set_geometry_places_items_on_rows(qtbot):
    host, layout, labels = build(qtbot)
    host.resize(200, layout.heightForWidth(200))
    host.show()
    qtbot.waitExposed(host)
    assert len({label.y() for label in labels}) > 1
    assert all(label.geometry().right() <= 200 for label in labels)


def test_wide_single_item_does_not_loop_forever(qtbot):
    host, layout, _ = build(qtbot, n=1)
    assert layout.heightForWidth(5) > 0


def test_clear_removes_widgets(qtbot):
    _, layout, _ = build(qtbot)
    layout.clear()
    assert layout.count() == 0
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_flow_layout.py -q -p no:cacheprovider`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement.** Standard Qt flow layout; one private `_do_layout(rect: QRect, *, test_only: bool) -> int` shared by `heightForWidth` and `setGeometry`; an item wider than the row still takes its own row (the third test).
- [ ] **Step 4: Run to pass**: 4 passed.
- [ ] **Step 5: Commit**: `git add oeapp/ui/flow_layout.py tests/test_flow_layout.py && git commit -m "feat(ui): FlowLayout for the wrapping highlight legend"`

---

### Task 4: Extend `HighlightEntry`/`HighlightStyle` and `compose()`

**Files:**
- Modify: `oeapp/ui/highlight_layers.py` (`HighlightStyle` 29-54, `HighlightEntry` 57-75, `compose` 179-196, `_foreground` 262-278, `_selection` 280-308)
- Modify: `tests/test_highlight_layers.py` (entry-shape fixes), `tests/conftest.py` (shared fixtures)
- Test: `tests/test_highlight_layers.py`

**Interfaces:**
- Consumes: Plan 1 `theme().current()` (`is_dark`, `accent`, `tint_alpha`, `tint`, `category_color`) and Plan 1's `HighlightStyle` resolver for `"pos"|"case"|"number"|"accent"`.
- Produces:
  - `class HighlightRole(StrEnum)`: `TINT="tint"`, `RING="ring"`, `SPAN="span"`.
  - `HighlightStyle` gains the keyword-only field `role: HighlightRole = HighlightRole.TINT` (after Plan 1's `underline` and `foreground`).
  - `HighlightEntry` gains `low_confidence: bool = False` (last field).
  - Module constants `SELECTION_STYLE: Final = HighlightStyle("accent", role=HighlightRole.RING)` (the single selected token) and `SPAN_STYLE: Final = HighlightStyle("accent", role=HighlightRole.SPAN)` (an idiom or note span, native accent fill), exported so the full translation plan imports them instead of rebuilding styles. There is no alpha constant here: the tint alpha is `Palette.tint_alpha` (Plan 1; ADR 0028 names `80` dark and `4d` light, Plan 1 Task 14 may lower dark after its contrast check).
  - `@dataclass(frozen=True) DecorationRun(start: int, end: int, style: HighlightStyle, low_confidence: bool, over_current_match: bool, label: str)`.
  - `HighlightLayers.decoration_runs() -> list[DecorationRun]`: resolved MODE then SPAN entries (never SEARCH); `[]` while `editor.in_edit_mode`; `label` is `HighlightCategories.find(style.kind, style.name).name` or `""` (`""` for ring and span styles); `over_current_match` is true when the run overlaps a SEARCH entry styled `CURRENT_SEARCH_STYLE`.
  - `compose()` rules: TINT without `low_confidence` -> Plan 1's resolution (`palette.tint(category_color(kind, name))`), no foreground override; TINT with `low_confidence` -> no selection; RING -> no selection; SPAN -> Plan 1's `"accent"` resolution (`palette.tint(QColor(palette.accent))`); search styles unchanged.
  - conftest fixtures: `highlight_card` (the sentence "Se cyning fēoll." card, rendered; tokens Se 0-2, cyning 3-9, fēoll 10-15) and `annotate_tokens(card, {index: {field: value}})` (creates `Annotation`s, commits, refreshes `card.oe_text_edit.annotations`), `use_theme(name: Literal["dark","light"])` (calls `apply_theme(name)`; the only place the tests switch themes).

- [ ] **Step 1: Confirm Plan 1's names.** Run `rtk grep -n "def category_color\|def tint\|tint_alpha\|def current\|class ThemedWidgetMixin\|class HighlightStyle" oeapp/ui` and `rtk grep -n "is_dark_theme" oeapp/ui/highlight_layers.py`. Rename the assumed names in this plan's code if they differ. If `_foreground` still has an `is_dark_theme` branch (Plan 1 incomplete), stop: Plan 1 must land first.

- [ ] **Step 2: Write the failing tests** (add to `tests/test_highlight_layers.py`; move the `card` fixture to conftest as `highlight_card` and keep `card` as an alias fixture there):

```python
@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_tint_uses_palette_alpha_and_default_text(highlight_card, theme_name, use_theme):
    use_theme(theme_name)
    palette = theme().current()
    edit = highlight_card.oe_text_edit
    ids = [t.id for t in edit.tokens]
    edit.set_layer(HighlightLayer.MODE, [HighlightEntry(ids[1], ids[1], HighlightStyle("pos", "N"))])
    (selection,) = edit.extraSelections()
    assert selection.format.background().color() == palette.tint(palette.category_color("pos", "N"))
    assert selection.format.background().color().alpha() == palette.tint_alpha
    assert not selection.format.hasProperty(QTextFormat.Property.ForegroundBrush)


def test_low_confidence_and_ring_entries_have_no_fill(highlight_card):
    edit = highlight_card.oe_text_edit
    a, b, _ = [t.id for t in edit.tokens]
    edit.set_layer(HighlightLayer.MODE, [HighlightEntry(a, a, HighlightStyle("pos", "N"), low_confidence=True)])
    edit.set_layer(HighlightLayer.SPAN, [HighlightEntry(b, b, SELECTION_STYLE)])
    assert edit.extraSelections() == []


def test_span_role_fills_with_accent_tint(highlight_card, use_theme):
    use_theme("light")
    palette = theme().current()
    edit = highlight_card.oe_text_edit
    a = edit.tokens[0].id
    edit.set_layer(HighlightLayer.SPAN, [HighlightEntry(a, a, SPAN_STYLE)])
    assert edit.extraSelections()[0].format.background().color() == palette.tint(QColor(palette.accent))


def test_decoration_runs_exclude_search_and_flag_current_match(highlight_card):
    layers = highlight_card.oe_text_edit.highlight_layers
    a, b, c = [t.id for t in highlight_card.oe_text_edit.tokens]
    layers.set_layer(HighlightLayer.MODE, [HighlightEntry(a, a, HighlightStyle("pos", "N"), low_confidence=True)])
    layers.set_layer(HighlightLayer.SPAN, [HighlightEntry(b, b, SELECTION_STYLE)])
    layers.set_layer(HighlightLayer.SEARCH, [HighlightEntry(b, b, CURRENT_SEARCH_STYLE), HighlightEntry(c, c, SEARCH_STYLE)])
    runs = layers.decoration_runs()
    assert [(r.start, r.end, r.low_confidence, r.over_current_match, r.label) for r in runs] == [
        (0, 2, True, False, "Noun"), (3, 9, False, True, "")]
```

Also update every existing `HighlightStyle(...)`/`HighlightEntry(...)` literal in this file to Plan 1's shape plus the new fields, and the `SentenceFilterDialog` references (the file's `patch_dialog_exec`-style fixtures); delete any test of the Idiom mode's alpha (Idiom mode is gone; the span-role test above replaces it). Plan 1 Task 20 already rewrote the three `ThemeMixin.is_dark_theme` monkeypatch tests.

- [ ] **Step 3: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_layers.py -q -p no:cacheprovider`. Expected: failures `ImportError: cannot import name 'HighlightRole'` (whole module).
- [ ] **Step 4: Implement** the fields, constants, `DecorationRun`, `decoration_runs()` and the `compose()` rules above in `highlight_layers.py`. Keep `_resolve` returning `(start, end, style)`; add an internal `_resolve_entries(layer)` returning `(start, end, entry)` so `compose` and `decoration_runs` read `low_confidence`. Skipped entries (stale ids) are skipped in both.
- [ ] **Step 5: Run to pass**: same command; then `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider` for the whole suite (other modules constructing styles must still pass; fix literals only).
- [ ] **Step 6: Commit**: `git add -A oeapp/ui/highlight_layers.py tests && git commit -m "feat(highlight): entry role and low-confidence flag, alpha tints, decoration runs"`

---

### Task 5: `TokenDecorations` geometry (rectangles, wrapping, cache)

**Files:**
- Create: `oeapp/ui/token_decorations.py`
- Test: `tests/test_token_decorations.py` (create)

**Interfaces:**
- Consumes: `OldEnglishTextEdit.document()`, `.verticalScrollBar()`, `.horizontalScrollBar()`, `.in_edit_mode`, `.uses_highlight_layers`, `.highlight_layers.decoration_runs()`.
- Produces:
  - `@dataclass(frozen=True) DecorationPiece(rect: QRectF, run: DecorationRun)`; `rect` is in document coordinates. Module function `block_origin(document: QTextDocument, block: QTextBlock) -> QPointF` (the `blockBoundingRect` origin above; the one place that decides the coordinate source).
  - `class TokenDecorations`: `__init__(self, editor: "OldEnglishTextEdit")`; `pieces() -> list[DecorationPiece]` (cached; `[]` when `not editor.uses_highlight_layers`, in edit mode, or before the document has any laid-out line); `invalidate() -> None`; `label_at(pos: QPoint) -> str` (viewport coordinates, scroll applied; `""` when no piece with a label is under `pos`).

Rectangle algorithm (pinned because the spike found the traps): for each run, for each block from `document.findBlock(start)` through `findBlock(end - 1)`; skip a block whose `layout().lineCount() == 0`; for each `QTextLine`: `line_start = block.position() + line.textStart()`, `line_end = line_start + line.textLength()`, `s = max(run.start, line_start)`, `e = min(run.end, line_end)`, skip when `s >= e`; `x0 = line.cursorToX(s - block.position())[0]` (tuple), `x1 = line.cursorToX(e - block.position())[0]`; origin = `document.documentLayout().blockBoundingRect(block).topLeft()`; rect = `QRectF(origin.x() + x0, origin.y() + line.y(), x1 - x0, line.height())`. Use `blockBoundingRect`, **not** `block.layout().position()`: for an ordinary document the two are equal (both include the document margin, verified), but inside a `QTextTable` cell `layout().position()` is relative to the cell (verified: `(0, 0)` for a cell whose real origin is `(26.5, 58.5)`), so only `blockBoundingRect` also works in the table layout of the full translation plan, which then needs no change to this class.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from oeapp.ui.highlight_layers import HighlightEntry, HighlightLayer, HighlightStyle
from PySide6.QtCore import QPoint


def tint(edit, index, **kw):
    token = edit.tokens[index].id
    edit.set_layer(HighlightLayer.MODE, [HighlightEntry(token, token, HighlightStyle("pos", "N"), **kw)])


@pytest.fixture
def shown(highlight_card, qtbot):
    highlight_card.show()
    qtbot.waitExposed(highlight_card)
    return highlight_card.oe_text_edit


def test_single_line_token_has_one_piece_on_its_line(shown):
    tint(shown, 1)
    (piece,) = shown.decorations.pieces()
    block = shown.document().firstBlock()
    line = block.layout().lineAt(0)
    origin = shown.document().documentLayout().blockBoundingRect(block).topLeft()
    assert piece.rect.width() > 0
    assert piece.rect.top() == pytest.approx(origin.y() + line.y())
    assert piece.rect.height() == pytest.approx(line.height())


def test_piece_x_tracks_the_character_offset(shown):
    tint(shown, 1)
    block = shown.document().firstBlock()
    origin = shown.document().documentLayout().blockBoundingRect(block).topLeft()
    expected = origin.x() + block.layout().lineAt(0).cursorToX(3)[0]
    assert shown.decorations.pieces()[0].rect.left() == pytest.approx(expected)


def test_block_origin_is_right_inside_a_table_cell(qapp):
    from PySide6.QtGui import QTextCursor, QTextDocument
    from oeapp.ui.token_decorations import block_origin
    doc = QTextDocument()
    doc.setTextWidth(300)                               # a document without a page size lays nothing out
    table = QTextCursor(doc).insertTable(3, 2)
    table.cellAt(2, 1).firstCursorPosition().insertText("cell text")
    block = table.cellAt(2, 1).firstCursorPosition().block()
    assert block.layout().position().x() == 0           # the trap: relative to the cell
    assert block_origin(doc, block) == doc.documentLayout().blockBoundingRect(block).topLeft()
    assert block_origin(doc, block).x() > 0


def test_wrapped_token_draws_two_clipped_pieces(shown, qtbot):
    shown.setFixedWidth(45)
    qtbot.waitUntil(lambda: shown.document().textWidth() <= 46)
    tint(shown, 1)
    pieces = shown.decorations.pieces()
    assert len(pieces) >= 2
    assert len({round(p.rect.top()) for p in pieces}) == len(pieces)
    assert all(p.rect.right() <= shown.viewport().width() + 1 for p in pieces)


def test_token_ending_at_line_end_has_no_empty_piece(shown, qtbot):
    shown.setFixedWidth(45)
    qtbot.waitUntil(lambda: shown.document().textWidth() <= 46)
    tint(shown, 0)
    assert all(p.rect.width() > 0 for p in shown.decorations.pieces())


def test_pieces_are_cached_until_invalidated(shown):
    tint(shown, 1)
    first = shown.decorations.pieces()
    assert shown.decorations.pieces() is first
    shown.decorations.invalidate()
    assert shown.decorations.pieces() is not first


def test_stale_ids_and_edit_mode_yield_no_pieces(shown):
    shown.set_layer(HighlightLayer.MODE, [HighlightEntry(10**9, 10**9, HighlightStyle("pos", "N"))])
    assert shown.decorations.pieces() == []
    tint(shown, 1)
    shown.in_edit_mode = True
    assert shown.decorations.pieces() == []


def test_label_at_uses_viewport_coordinates(shown):
    tint(shown, 1)
    rect = shown.decorations.pieces()[0].rect
    assert shown.decorations.label_at(QPoint(int(rect.center().x()), int(rect.center().y()))) == "Noun"
    assert shown.decorations.label_at(QPoint(int(rect.right()) + 40, int(rect.center().y()))) == ""
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_token_decorations.py -q -p no:cacheprovider`. Expected: `AttributeError: 'OldEnglishTextEdit' object has no attribute 'decorations'` (module import ok once file stub exists; otherwise `ModuleNotFoundError`).
- [ ] **Step 3: Implement** `token_decorations.py` (geometry only) and, in `oeapp/ui/oe_text_edit.py`, in `__init__` after `self.highlight_layers` (line ~521) add `#: Painted decoration layer` `self.decorations = TokenDecorations(self)`; in `recompose_highlights` (line ~866) call `self.decorations.invalidate()` before `setExtraSelections`; connect `self.document().documentLayout().documentSizeChanged` to `self.decorations.invalidate`. Do not paint yet. Pieces are computed only when `document().documentLayout()` reports blocks with lines (the `lineCount() == 0` skip).
- [ ] **Step 4: Run to pass**: same command, 7 passed.
- [ ] **Step 5: Commit**: `git add oeapp/ui/token_decorations.py oeapp/ui/oe_text_edit.py tests/test_token_decorations.py && git commit -m "feat(highlight): TokenDecorations rectangles from QTextLine, wrapping and cache"`

---

### Task 6: Paint decorations after `super().paintEvent`, repaint triggers, tooltip

**Files:**
- Modify: `oeapp/ui/token_decorations.py` (add painting), `oeapp/ui/oe_text_edit.py` (class declaration ~438, add `paintEvent`, `resizeEvent`, `viewportEvent`, `on_theme_changed`)
- Test: `tests/test_token_decorations.py`, `tests/test_oe_text_edit.py`, `tests/test_full_translation_window.py`

**Interfaces:**
- Consumes: Plan 1 `ThemedWidgetMixin.on_theme_changed(palette)`; `theme().current().category_color/accent`.
- Produces:
  - `TokenDecorations.paint(painter: QPainter) -> None` (viewport coordinates; translates by minus scroll offsets; skips pieces outside `painter.clipBoundingRect()`).
  - Pinned drawing: TINT run, not low confidence -> solid underline, 3 px, round cap off, category colour at alpha 255, along `rect.bottom() - 1.5`. TINT low confidence -> `QPen(color, 1.5, Qt.PenStyle.DashLine)` outline on `rect.adjusted(0.5, 1, -0.5, -1)` plus a 3 px `DashLine` underline in the same colour; no fill. RING -> 2.5 px solid `palette.accent` rounded rect (radius 3) on `rect.adjusted(1, 1, -1, -1)`. SPAN -> nothing painted (its fill is native).
  - `OldEnglishTextEdit.paintEvent(event)`: `super().paintEvent(event)` first, then, only when `uses_highlight_layers and not in_edit_mode`, `TokenDecorations.paint(QPainter(self.viewport()))`.
  - `OldEnglishTextEdit.resizeEvent` invalidates the cache; `OldEnglishTextEdit(ThemedWidgetMixin, QTextEdit)` (so every subclass, including the full translation window's editors, inherits the mixin: a subclass must **not** list `ThemedWidgetMixin` again, that is a `TypeError: Cannot create a consistent method resolution order`) overrides `on_theme_changed(palette)` to `self.recompose_highlights(); self.viewport().update()`; scroll needs no code (pieces are document-space and painting subtracts the scroll value; `QAbstractScrollArea` repaints on scroll).
  - `viewportEvent` handles `QEvent.Type.ToolTip` with `QToolTip.showText(event.globalPos(), label, self.viewport())` when `decorations.label_at(event.pos())` is non-empty, else `QToolTip.hideText()` and `event.ignore()`; low-confidence labels read `"<Name> (low confidence)"` (done in `label_at`).

- [ ] **Step 1: Write the failing tests**

```python
def pixels(edit):
    return edit.viewport().grab().toImage()


def piece_bottom_pixel(edit, piece, dy=1):
    x = int(piece.rect.center().x() - edit.horizontalScrollBar().value())
    y = int(piece.rect.bottom() - dy - edit.verticalScrollBar().value())
    return pixels(edit).pixelColor(x, y)


@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_tint_underline_is_painted_over_glyph_layer(shown, theme_name, use_theme):
    use_theme(theme_name)
    tint(shown, 1)
    piece = shown.decorations.pieces()[0]
    expected = theme().current().category_color("pos", "N")
    got = piece_bottom_pixel(shown, piece)
    assert (got.red(), got.green(), got.blue()) == pytest.approx(expected.getRgb()[:3], abs=2)


def test_low_confidence_draws_dashes_not_a_solid_line(shown):
    tint(shown, 1, low_confidence=True)
    piece = shown.decorations.pieces()[0]
    img = pixels(shown)
    y = int(piece.rect.bottom() - 1.5)
    row = [img.pixelColor(x, y).name() for x in range(int(piece.rect.left()) + 2, int(piece.rect.right()) - 2)]
    assert len(set(row)) > 1


def test_edit_mode_paints_no_decorations(shown):
    tint(shown, 1)
    shown.in_edit_mode = True
    shown.viewport().repaint()  # must not raise
    assert shown.decorations.pieces() == []


def test_resize_and_theme_change_invalidate_cache(shown, use_theme):
    tint(shown, 1)
    first = shown.decorations.pieces()
    shown.resize(shown.width() + 20, shown.height())
    assert shown.decorations.pieces() is not first
    second = shown.decorations.pieces()
    shown.on_theme_changed(theme().current())
    assert shown.decorations.pieces() is not second


def test_hover_tooltip_names_the_category(shown, monkeypatch):
    seen = []
    monkeypatch.setattr("oeapp.ui.oe_text_edit.QToolTip.showText", lambda pos, text, widget=None: seen.append(text))
    tint(shown, 1)
    c = shown.decorations.pieces()[0].rect.center().toPoint()
    shown.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, c, shown.viewport().mapToGlobal(c)))
    assert seen == ["Noun"]
    tint(shown, 1, low_confidence=True)
    shown.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, c, shown.viewport().mapToGlobal(c)))
    assert seen[-1] == "Noun (low confidence)"


# in tests/test_full_translation_window.py (the `full_window` fixture is local to that file)
def test_full_window_editor_is_inert(full_window):
    edit = full_window.oe_edit
    assert edit.uses_highlight_layers is False
    assert edit.decorations.pieces() == []
    edit.viewport().repaint()  # must not raise
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_token_decorations.py -q -p no:cacheprovider`. Expected: assertion failures on pixel colours (nothing painted) and `AttributeError` on `on_theme_changed`.
- [ ] **Step 3: Implement** per the pinned drawing. Keep `paint` under 60 lines by splitting `_paint_underline`, `_paint_outline`, `_paint_ring`. Enable `QPainter.RenderHint.Antialiasing` only for the ring; for the dashed outline and the underline use `RenderHint` off so pixel assertions are stable.
- [ ] **Step 4: Run to pass**: same command plus `tests/test_oe_text_edit.py`; expected green.
- [ ] **Step 5: Commit**: `git add -A oeapp/ui tests && git commit -m "feat(highlight): paint token decorations after the native text, with hover labels"`

---

### Task 7: Selection ring and Current Match precedence

**Files:**
- Modify: `oeapp/ui/token_decorations.py`, `oeapp/ui/highlighting.py` (`SingleInstanceHighlighter` ~704-824)
- Test: `tests/test_token_decorations.py`, `tests/test_highlighting.py`

**Interfaces:**
- Produces: `RING_HALO_COLOR: Final[QColor] = QColor("#111111")` in `token_decorations.py` (same value as ADR 0025's near-black match text); `TokenDecorations.ring_colors(palette: Palette) -> tuple[QColor, QColor]` returning `(accent_ring, halo)`. A RING piece whose run has `over_current_match` is drawn with a 1 px `RING_HALO_COLOR` stroke on `rect.adjusted(-0.5, -0.5, 0.5, 0.5)` outside the 2.5 px accent ring. Orange and amber are separated by shape and edge, not hue alone: the Current Match stays a filled orange background with the native underline; the ring is an outline.
- `SingleInstanceHighlighter.highlight(start_order, end_order=None, color_name="default")` builds entries with `SELECTION_STYLE` (Task 4: ring, no fill) when `color_name == "default"` and `start_order == end_order` (one selected token), and `SPAN_STYLE` (native accent fill, no ring) otherwise (a Shift-click range, a note span, an idiom even if it has one token). The `STYLES` mapping keys stay `"default"` and `"idiom"` and both map to `SPAN_STYLE`; the single-token ring is chosen in `highlight()`. Plan 1's `HighlightStyle("constant", "SPAN_COLOR")` / `("constant", "SPAN_IDIOM_COLOR")` entries are replaced here; leave the two constants on `AnnotationLookupsMixin` (their contrast test stays valid, and `SPAN_IDIOM_COLOR` is still used by tests of idiom spans).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("theme_name", ["dark", "light"])
def test_ring_and_current_match_are_both_drawn_and_distinguishable(shown, theme_name, use_theme):
    use_theme(theme_name)
    token = shown.tokens[1].id
    shown.set_layer(HighlightLayer.SPAN, [HighlightEntry(token, token, SELECTION_STYLE)])
    shown.set_layer(HighlightLayer.SEARCH, [HighlightEntry(token, token, CURRENT_SEARCH_STYLE)])
    # both drawn
    selection = shown.extraSelections()[-1]
    assert selection.format.fontUnderline()
    assert selection.format.background().color().rgb() == AnnotationLookupsMixin.CURRENT_SEARCH_COLOR.rgb()
    (piece,) = [p for p in shown.decorations.pieces() if p.run.style.role is HighlightRole.RING]
    assert piece.run.over_current_match
    ring, halo = shown.decorations.ring_colors(theme().current())
    got = piece_edge_pixel(shown, piece)   # helper: left edge, mid height
    assert got.rgb() in (halo.rgb(), ring.rgb())
    # distinguishable
    orange = AnnotationLookupsMixin.CURRENT_SEARCH_COLOR
    assert contrast_ratio(halo, orange) >= 4.5
    assert contrast_ratio(ring, halo) >= 3.0


def test_single_token_selection_is_a_ring_and_a_range_is_a_span(highlight_card):
    edit = highlight_card.oe_text_edit
    edit.span_highlighter.highlight(1)
    assert {e.style.role for e in edit.highlight_layers._entries[HighlightLayer.SPAN]} == {HighlightRole.RING}
    edit.span_highlighter.highlight(0, 1)
    assert {e.style.role for e in edit.highlight_layers._entries[HighlightLayer.SPAN]} == {HighlightRole.SPAN}
    edit.span_highlighter.highlight(1, color_name="idiom")      # a one-token idiom keeps its fill
    assert {e.style.role for e in edit.highlight_layers._entries[HighlightLayer.SPAN]} == {HighlightRole.SPAN}
```

`piece_edge_pixel` is a small helper in the test file sampling `int(piece.rect.left() - 0.25)` at mid height. If antialiasing makes the edge pixel a blend, assert on the nearest pixel inside the 3 px band instead.

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_token_decorations.py tests/test_highlighting.py -q -p no:cacheprovider -k "ring or single_token"`. Expected: `AttributeError: ring_colors`.
- [ ] **Step 3: Implement** `ring_colors`, the halo stroke and the `SingleInstanceHighlighter` styles. The ring replaces the old `SPAN_COLOR` yellow fill for single tokens; remove `SingleInstanceHighlighter.COLORS` if Plan 1 left it and update `tests/test_highlighting.py::test_highlight_different_colors` (it reads `span_highlighter.COLORS["idiom"]`) to assert `SPAN_STYLE`'s resolved tint instead.
- [ ] **Step 4: Run to pass**: same command; expected green. Run the whole suite.
- [ ] **Step 5: Commit**: `git add -A oeapp/ui tests && git commit -m "feat(highlight): amber selection ring distinguishable from the orange Current Match"`

---

### Task 8: `HighlightControl` (Highlight ▾)

**Files:**
- Create: `oeapp/ui/highlight_control.py`
- Test: `tests/test_highlight_control.py` (create)

**Interfaces:**
- Produces `class HighlightControl(QToolButton)`: `mode_selected = Signal(object)` (a `HighlightMode`); `__init__(self, parent: QWidget | None = None)`; `set_mode(mode: HighlightMode) -> None` (checks the action, never emits); `mode -> HighlightMode`. Button text `"Highlight ▾"`, `popupMode = InstantPopup`; menu of four exclusive checkable actions in the order None, Part of speech, Case, Number (labels from `HighlightMode.label`).

- [ ] **Step 1: Write the failing tests**

```python
def test_menu_lists_the_four_modes_in_order(qtbot):
    control = HighlightControl(); qtbot.addWidget(control)
    assert [a.text() for a in control.menu().actions()] == ["None", "Part of speech", "Case", "Number"]
    assert control.text().startswith("Highlight")


def test_choosing_an_action_emits_the_mode(qtbot):
    control = HighlightControl(); qtbot.addWidget(control)
    with qtbot.waitSignal(control.mode_selected) as blocker:
        control.menu().actions()[2].trigger()
    assert blocker.args == [HighlightMode.CASE] and control.mode is HighlightMode.CASE


def test_set_mode_checks_without_emitting(qtbot):
    control = HighlightControl(); qtbot.addWidget(control)
    with qtbot.assertNotEmitted(control.mode_selected):
        control.set_mode(HighlightMode.NUMBER)
    assert [a.isChecked() for a in control.menu().actions()] == [False, False, False, True]
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_control.py -q -p no:cacheprovider`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement** with a `QActionGroup`; no `setStyleSheet` (ADR 0026).
- [ ] **Step 4: Run to pass**: 3 passed.
- [ ] **Step 5: Commit**: `git add oeapp/ui/highlight_control.py tests/test_highlight_control.py && git commit -m "feat(highlight): Highlight menu button with the four modes"`

---

### Task 9: Category-aware mode commands, low confidence, remove Idiom and dialog code

**Files:**
- Modify: `oeapp/ui/highlighting.py` (`HighlighterCommandBase` 97-279, command subclasses 282-462)
- Modify: `oeapp/models/annotation.py` (near `confidence`, line 189)
- Test: `tests/test_highlighting.py`, `tests/test_annotation.py` (owner of the model rule; use the existing file for `Annotation`)

**Interfaces:**
- Consumes: `HighlightCategories`, `HighlightMode`, `HighlightEntry`, `HighlightStyle`.
- Produces:
  - `Annotation.LOW_CONFIDENCE_BELOW: ClassVar[int] = 50`; `Annotation.is_low_confidence -> bool` property: `self.confidence is not None and self.confidence < 50` (no column change, no migration).
  - `HighlighterCommandBase`: `MODE: ClassVar[HighlightMode]` (replaces Plan 1's `KIND`; `MODE.value` is the style kind); `highlight() -> None` builds one `HighlightEntry(token.id, token.id, HighlightStyle(MODE.value, value), low_confidence=annotation.is_low_confidence)` per annotated token, where `value` is the stored code `get_value` returns, skipping a token whose `HighlightCategories.key_for_code(MODE, value)` is `None` (unknown code) or is in `self.highlighter.hidden`; `get_value` is unchanged for POS, Case and Number (the D/N/R/A/E and D/N/R/A/V rules and the prep_case/pronoun_number branches stay). Removed from the base and subclasses: `COLORS`, `CODE_TO_NAME_MAPPING`, `FILTER_DIALOG_CLASS`, `dialog`, `filter_selection`, `show_filter_dialog`, `hide_filter_dialog`, `_on_filter_changed`, `_on_filter_dialog_closed`. `IdiomHighlighterCommand` is deleted if Plan 2 left it. `NoneHighlighterCommand.highlight()` clears the MODE layer (nothing drawn, including low confidence). A command's own `unhighlight()` goes straight to `oe_text_edit.clear_layer(HighlightLayer.MODE)` (the old path through `highlighter.unhighlight()` needed the combo).

- [ ] **Step 1: Write the failing tests** (replace the `TestHighlighting` dialog tests; keep the `get_value` tests unchanged):

```python
def mode_entries(card):
    return card.oe_text_edit.highlight_layers._entries[HighlightLayer.MODE]


@pytest.mark.parametrize(
    ("confidence", "low"), [(0, True), (49, True), (50, False), (100, False), (None, False)]
)
def test_low_confidence_boundaries(confidence, low):
    assert Annotation(confidence=confidence).is_low_confidence is low


@pytest.mark.parametrize("mode", [HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER])
def test_low_confidence_applies_in_every_mode(card, annotate_tokens, mode):
    annotate_tokens(card, {1: dict(pos="N", case="n", number="s", confidence=10)})
    card.sentence_highlighter.set_mode(mode)
    (entry,) = mode_entries(card)
    assert entry.low_confidence and entry.style.kind == mode.value


def test_none_mode_draws_nothing_even_for_low_confidence(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N", confidence=0)})
    card.sentence_highlighter.set_mode(HighlightMode.NONE)
    assert mode_entries(card) == [] and card.oe_text_edit.decorations.pieces() == []


def test_hidden_category_draws_no_dashes(card, annotate_tokens):
    annotate_tokens(card, {0: dict(pos="D", confidence=5), 1: dict(pos="N", confidence=5)})
    h = card.sentence_highlighter
    h.set_mode(HighlightMode.POS)
    h.set_hidden({"noun"})
    assert [e.style.name for e in mode_entries(card)] == ["D"]


def test_number_mode_plural_codes_share_one_category(card, annotate_tokens):
    annotate_tokens(card, {0: dict(pos="N", number="p"), 1: dict(pos="R", pronoun_number="pl")})
    card.sentence_highlighter.set_mode(HighlightMode.NUMBER)
    assert {e.style.name for e in mode_entries(card)} == {"p", "pl"}                 # stored codes, one colour
    assert {HighlightCategories.find("number", e.style.name).key for e in mode_entries(card)} == {"plural"}
    card.sentence_highlighter.set_hidden({"plural"})
    assert mode_entries(card) == []


def test_unannotated_and_valueless_tokens_are_not_drawn(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="V")})  # token 0 and 2 have no annotation
    card.sentence_highlighter.set_mode(HighlightMode.CASE)  # V has no case
    assert mode_entries(card) == []
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlighting.py -q -p no:cacheprovider`. Expected: `AttributeError: 'WholeSentenceHighlighter' object has no attribute 'set_mode'` (the highlighter lands in Task 10; this task's commands are exercised through it, so do not commit until Task 10 passes).

Order note: this task's command tests are driven through the highlighter of Task 10, so Tasks 9 and 10 share one commit (this task's Step 5 is deferred to the end of Task 10; the standalone Highlight control is Task 8 and is already committed). Step 4 of this task runs only the `Annotation` tests and the command `get_value` tests, which pass alone.

- [ ] **Step 3: Implement** the model property and the command changes above. Delete `from oeapp.ui.dialogs import ...` and the `SentenceFilterDialog` TYPE_CHECKING import at the top of `highlighting.py`.
- [ ] **Step 4: Run to pass**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlighting.py tests/test_annotation.py -q -p no:cacheprovider -k "low_confidence_boundaries or get_value"`; expected green.
- [ ] **Step 5: No commit yet.** Stage `oeapp/models/annotation.py oeapp/ui/highlighting.py tests`; the commit `feat(highlight): category-aware mode commands and the low-confidence rule` is made together with Task 10's, once `tests/test_highlighting.py` is green.

---

### Task 10: `WholeSentenceHighlighter` on the store; delete the filter dialogs

**Files:**
- Modify: `oeapp/ui/highlighting.py` (`WholeSentenceHighlighter` 465-701), `oeapp/ui/oe_text_edit.py` (`highlight_sentence` ~872-881, `unhighlight` ~883, `in_edit_mode` setter ~644-666, `set_tokens` tail ~1093-1098), `oeapp/ui/sentence_card.py` (`__init__`, `build`), the tests Plan 2 wrote against the legacy combo (`tests/test_typed_run.py`, `tests/test_sentence_card_header_integration.py`, `tests/test_sentence_card_tab_order.py`, the combo-items test in `tests/test_sentence_card.py`)
- Delete: `oeapp/ui/dialogs/sentence_filters.py`, `tests/test_sentence_filters.py`
- Modify: `oeapp/ui/dialogs/__init__.py` (lines 17-21, 31, 39, 41, 44: drop the four names)
- Test: `tests/test_highlighting.py`

**Interfaces:**
- Consumes: `HighlightStore`, `HighlightMode`, `HighlightControl` (Task 8), Task 9 commands.
- Produces `WholeSentenceHighlighter`:
  - `__init__(self, store: HighlightStore | None = None)` (a private store when `None`); attributes `card`, `tokens`, `idioms`, `annotations`; `COMMANDS: ClassVar[dict[HighlightMode, type[HighlighterCommandBase]]]` (NONE, POS, CASE, NUMBER).
  - `mode -> HighlightMode` and `hidden -> frozenset[str]` properties reading the store by `card.sentence.id` (NONE and empty when no card).
  - `set_mode(mode: HighlightMode) -> None` (stores, rebuilds `active_command`, highlights); `set_hidden(hidden: Iterable[str]) -> None` (stores for the current mode, re-highlights); `reset() -> None` (store mode NONE for this sentence, clears the MODE layer; used by Edit OE and Clear highlighting); `highlight()`, `set_highlights(entries)`, `get_oe_text()`, `refresh_token_views()` kept; `unhighlight()` kept as an internal "clear the MODE layer" used by `reset()` only, with its combo assertion removed; the sentence-card setter restores the stored mode (entries are token-anchored, so this works before the first render).
  - Removed: `build_combo_box`, `highlighting_combo`, `clear_active_command`, `item_selections`, `HIGHLIGHTERS`, `active_index`, `_on_highlighting_changed`, `_on_filter_dialog_closed`, `show_filter_dialog`, `hide_filter_dialog`; `_on_edit_oe_clicked` becomes `reset()`. `OldEnglishTextEdit.highlight_sentence` stops calling `show_filter_dialog`. **`OldEnglishTextEdit.unhighlight()` (called for every card by `MainWindow.on_escape_pressed`) stops calling `sentence_highlighter.unhighlight()`**: it keeps resetting the token and span selection, but ADR 0028 D3 says a card keeps its tint after deselection and only **Clear highlighting** or Edit OE resets a mode, so Esc must not wipe the MODE layer (today it does, and it would leave the store, control and legend claiming a mode that is no longer drawn).
  - `SentenceCard.highlight_control: HighlightControl` (built from Task 8, mounted with `self.header.mount_highlight(...)`; `self.highlight_widget` now points at it and the legacy combo, its mounting and its tests go); `SentenceCard.reset_highlighting() -> None` (`sentence_highlighter.reset()` and `highlight_control.set_mode(NONE)`; Task 12 extends it with the legend); wiring in `__init__`: `highlight_control.mode_selected -> sentence_highlighter.set_mode`, `edit_mode_started -> reset_highlighting`, and after `set_tokens()` `highlight_control.set_mode(sentence_highlighter.mode)` to restore from the store.

- [ ] **Step 1: Write the failing tests**

```python
def test_rebuilt_card_restores_mode_and_hidden(db_session, mock_main_window, qtbot, annotate_tokens):
    store = HighlightStore()
    first = build_card(db_session, mock_main_window, qtbot, store=store)
    annotate_tokens(first, {0: dict(pos="D"), 1: dict(pos="N")})
    first.sentence_highlighter.set_mode(HighlightMode.POS)
    first.sentence_highlighter.set_hidden({"noun"})
    second = build_card(db_session, mock_main_window, qtbot, store=store, sentence=first.sentence)
    assert second.sentence_highlighter.mode is HighlightMode.POS
    second.oe_text_edit.render_readonly_text()
    assert [e.style.name for e in mode_entries(second)] == ["D"]


def test_escape_path_keeps_the_mode_layer(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N")})
    card.sentence_highlighter.set_mode(HighlightMode.POS)
    card.oe_text_edit.unhighlight()                      # what on_escape_pressed calls on every card
    assert len(mode_entries(card)) == 1
    assert card.sentence_highlighter.mode is HighlightMode.POS


def test_control_selection_drives_the_highlighter_and_edit_resets_it(card, annotate_tokens):
    from oeapp.ui.sentence_actions import SentenceAction
    annotate_tokens(card, {1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()                  # Part of speech
    assert card.sentence_highlighter.mode is HighlightMode.POS and len(mode_entries(card)) == 1
    card.perform_action(SentenceAction.EDIT_OE)                           # Plan 2 action API
    assert card.sentence_highlighter.mode is HighlightMode.NONE
    assert card.highlight_control.mode is HighlightMode.NONE


def test_toggles_survive_switching_modes(card):
    h = card.sentence_highlighter
    h.set_mode(HighlightMode.CASE); h.set_hidden({"dative"})
    h.set_mode(HighlightMode.NUMBER); assert h.hidden == frozenset()
    h.set_mode(HighlightMode.CASE); assert h.hidden == {"dative"}


def test_edit_oe_resets_the_sentence_to_none(card, annotate_tokens):
    annotate_tokens(card, {1: dict(pos="N")})
    card.sentence_highlighter.set_mode(HighlightMode.POS)
    card.sentence_highlighter.reset()
    assert card.sentence_highlighter.mode is HighlightMode.NONE and mode_entries(card) == []


def test_filter_dialog_code_is_gone():
    import oeapp.ui.dialogs as dialogs
    assert not hasattr(dialogs, "SentenceFilterDialog")
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("oeapp.ui.dialogs.sentence_filters")
```

`build_card(db_session, mock_main_window, qtbot, *, store, sentence=None)` is a helper in the test file (named so it cannot be confused with Plan 2's `make_card` fixture) that builds a `SentenceCard` with `highlight_store=store`. This task adds the optional `highlight_store: HighlightStore | None = None` argument to `SentenceCard.__init__` and passes it to `WholeSentenceHighlighter(highlight_store)` (`sentence_card.py` line 124).

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlighting.py -q -p no:cacheprovider`. Expected: `TypeError: SentenceCard.__init__() got an unexpected keyword argument 'highlight_store'` and `AttributeError ... set_mode`.
- [ ] **Step 3: Implement** the highlighter, delete the dialogs and their tests, and replace Plan 2's `header.mount_highlight(highlighting_combo)` with the `HighlightControl` (Interfaces above), so the card always has a mode selector. Update the `in_edit_mode` setter so entering edit mode calls `sentence_highlighter.reset()`; leaving it calls `highlight()` (still correct, mode is NONE). Rewrite the Plan 2 tests that drive the combo: the Typed Run test that a highlight change keeps the run now triggers `highlight_control.menu().actions()[1]`; the tab-order tests use `card.highlight_widget` already and need no change; delete the combo-items assertion in `tests/test_sentence_card.py`.
- [ ] **Step 4: Run to pass**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`. Expected: full suite green (remaining dialog-era tests in `tests/test_highlight_layers.py` lines 222 and 370 `patch_dialog_exec` fixtures and `combo`-based tests are rewritten to `set_mode` here).
- [ ] **Step 5: Commit** (includes Task 9's staged files): `git add -A oeapp tests && git commit -m "refactor(highlight): mode commands and WholeSentenceHighlighter on HighlightStore; delete filter dialogs"`

---

### Task 11: `HighlightLegend` (chips, All/None, Low confidence key)

**Files:**
- Create: `oeapp/ui/highlight_legend.py`
- Test: `tests/test_highlight_legend.py` (create)

**Interfaces:**
- Consumes: `FlowLayout`, `HighlightCategories`, Plan 1 `ThemedWidgetMixin`, `theme().current()`.
- Produces:
  - `class LegendChip(ThemedWidgetMixin, QAbstractButton)`: checkable; `__init__(self, label: str, color: QColor | None, parent: QWidget | None = None)`; painted (swatch + label); when unchecked the swatch is hollow (outline only) and the label drawn dimmed (`QColor(palette.text_primary)` at alpha 0x80). Properties `is_hollow -> bool`, `is_dimmed -> bool` (both `not isChecked()` for category chips; the All/None chips pass `color=None` and draw no swatch, are not checkable).
  - `class LowConfidenceKey(ThemedWidgetMixin, QWidget)`: dashed-outline swatch + text "Low confidence"; tooltip `"Annotation confidence below 50"`.
  - `class HighlightLegend(QWidget)`: signal `toggled = Signal(object)` carrying the `frozenset[str]` of hidden category keys; `show_mode(mode: HighlightMode, hidden: Iterable[str]) -> None` (rebuilds chips from `HighlightCategories`; NONE hides the legend); `set_collapsed(collapsed: bool) -> None`; `hidden_keys() -> frozenset[str]`; `chips -> dict[str, LegendChip]`; `all_chip`, `none_chip`, `key_widget`. Visible only when mode is not NONE and not collapsed. Layout: `QHBoxLayout` with a stretch-1 chips widget (`FlowLayout`: category chips, then All, None) and `LowConfidenceKey` top-aligned at the right end. All sets `hidden = {}`; None sets `hidden = all keys`; each emits `toggled` once.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture
def legend(qtbot):
    widget = HighlightLegend(); qtbot.addWidget(widget)
    return widget


@pytest.mark.parametrize(
    ("mode", "names"),
    [
        (HighlightMode.CASE, ["Nominative", "Accusative", "Genitive", "Dative", "Instrumental"]),
        (HighlightMode.NUMBER, ["Singular", "Dual", "Plural"]),
    ],
)
def test_chips_are_only_the_categories_that_can_occur(legend, mode, names):
    legend.show_mode(mode, [])
    assert [c.text() for c in legend.chips.values()] == names


def test_pos_legend_has_ten_chips_plus_all_none_and_key(legend):
    legend.show_mode(HighlightMode.POS, [])
    assert len(legend.chips) == 10
    assert legend.all_chip.text() == "All" and legend.none_chip.text() == "None"
    assert legend.key_widget.toolTip() == "Annotation confidence below 50"


def test_toggling_a_chip_emits_hidden_and_hollows_it(legend, qtbot):
    legend.show_mode(HighlightMode.CASE, [])
    with qtbot.waitSignal(legend.toggled) as blocker:
        legend.chips["dative"].click()
    assert blocker.args == [frozenset({"dative"})]
    assert legend.chips["dative"].is_hollow and legend.chips["dative"].is_dimmed
    assert not legend.chips["genitive"].is_hollow


def test_all_and_none_chips(legend):
    legend.show_mode(HighlightMode.NUMBER, ["plural"])
    legend.none_chip.click()
    assert legend.hidden_keys() == {"singular", "dual", "plural"}
    legend.all_chip.click()
    assert legend.hidden_keys() == frozenset()


def test_visibility_follows_mode_and_collapse(legend):
    legend.show_mode(HighlightMode.POS, [])
    assert not legend.isHidden()
    legend.set_collapsed(True); assert legend.isHidden()
    legend.set_collapsed(False); assert not legend.isHidden()
    legend.show_mode(HighlightMode.NONE, []); assert legend.isHidden()


def test_legend_wraps_at_small_widths(legend, qtbot):
    legend.show_mode(HighlightMode.POS, [])
    assert legend.heightForWidth(420) > legend.heightForWidth(1600)
```

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_legend.py -q -p no:cacheprovider`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement.** `HighlightLegend.heightForWidth` forwards to the chips widget's layout minus the key's width; set `hasHeightForWidth` through `setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)` with `sizePolicy().setHeightForWidth(True)`. Chip swatch colour is the opaque `palette.category_color(mode.value, category.color_code)`; `on_theme_changed` calls `update()`. Chip `setToolTip(name)`; `setAccessibleName` for screen readers.
- [ ] **Step 4: Run to pass**: 8 passed (parametrized).
- [ ] **Step 5: Commit**: `git add oeapp/ui/highlight_legend.py tests/test_highlight_legend.py && git commit -m "feat(highlight): inline legend with category chips and Low confidence key"`

---

### Task 12: Wire the card and the workspace; View > Clear highlighting

**Files:**
- Modify: `oeapp/ui/sentence_card.py` (`__init__`, `build`, `reset_highlighting` from Task 10), `oeapp/ui/project_workspace.py` (`ProjectUI.__init__`, the one `SentenceCard(...)` construction in `load_section`), `oeapp/ui/menus.py` (`ViewMenu.populate`)
- Test: `tests/test_sentence_card.py`, `tests/test_menus.py`, `tests/test_project_workspace.py`

**Interfaces:**
- Consumes: Tasks 2, 8, 10, 11; Plan 2 `SentenceSelection` and `SentenceCard._sync_header`.
- Produces:
  - `SentenceCard.highlight_control` already exists (Task 10). New: `SentenceCard.highlight_legend: HighlightLegend` (inserted in the card's main layout immediately after `oe_text_edit`); `SentenceCard.apply_selection(selected: bool) -> None` calls `highlight_legend.set_collapsed(not selected)`. Plan 2's `_sync_header` (run on every `selection.changed` and `actions_changed`) calls `self.apply_selection(self.selection.is_selected(self))`, and `__init__` calls it once at the end, so a freshly built unselected card starts with the legend collapsed (an Edit OE-pinned card counts as selected per ADR 0027 D3, already Plan 2's rule via `is_selected`).
  - Wiring: `highlight_control.mode_selected -> highlighter.set_mode` then `legend.show_mode(mode, highlighter.hidden)`; `legend.toggled -> highlighter.set_hidden`; at the end of `__init__` call `highlight_control.set_mode(highlighter.mode)` and `legend.show_mode(highlighter.mode, highlighter.hidden)` (restores from the store); `store.cleared -> SentenceCard.reset_highlighting()`, which Task 10 defined (highlighter `reset()`, control to NONE) and this task extends to hide the legend; the `edit_mode_started -> reset_highlighting` connection is Task 10's.
  - `ProjectUI.highlight_store: HighlightStore` created in `__init__`, passed as `highlight_store=` where cards are built (line ~369); `ProjectUI.clear_highlighting() -> None` calls `highlight_store.clear_all()`.
  - View menu: `ViewMenu.clear_highlighting_action = QAction("Clear &Highlighting")`, added between the existing separator and Reset Layout, `triggered` connected lazily (`lambda: self.main_window.project_ui.clear_highlighting()`, because `project_ui` does not exist yet when the menu is built). Enabled always (a no-op with nothing active). Plan 4 adds a Go menu next to View and does not touch this menu.

- [ ] **Step 1: Write the failing tests**

```python
def test_choosing_a_mode_shows_the_legend_and_tints(store_card, annotate_tokens):
    card = store_card
    annotate_tokens(card, {1: dict(pos="N")})
    card.show(); card.selection.select(card)                      # the legend shows on the selected card
    card.highlight_control.menu().actions()[1].trigger()          # Part of speech
    assert not card.highlight_legend.isHidden()
    assert len(card.oe_text_edit.extraSelections()) == 1


def test_deselecting_collapses_legend_but_keeps_decorations(store_card, annotate_tokens):
    card = store_card
    annotate_tokens(card, {1: dict(pos="N")})
    card.show(); card.selection.select(card)
    card.highlight_control.menu().actions()[1].trigger()
    card.selection.clear()                                        # the real selection path, not apply_selection
    assert card.highlight_legend.isHidden()
    assert len(card.oe_text_edit.extraSelections()) == 1
    assert card.oe_text_edit.decorations.pieces()
    card.selection.select(card)
    assert not card.highlight_legend.isHidden()


def test_legend_toggle_hides_a_category_on_the_text(store_card, annotate_tokens):
    card = store_card; card.selection.select(card)
    annotate_tokens(card, {0: dict(pos="D"), 1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()
    card.highlight_legend.chips["noun"].click()
    assert len(card.oe_text_edit.extraSelections()) == 1


def test_clear_highlighting_resets_loaded_cards(store_card, annotate_tokens, workspace_store):
    card = store_card; card.selection.select(card)
    annotate_tokens(card, {1: dict(pos="N")})
    card.highlight_control.menu().actions()[1].trigger()
    workspace_store.clear_all()
    assert card.sentence_highlighter.mode is HighlightMode.NONE
    assert card.highlight_legend.isHidden() and card.oe_text_edit.extraSelections() == []
    assert card.highlight_control.mode is HighlightMode.NONE


def test_view_menu_clear_highlighting_clears_the_store(loaded_window):   # Plan 2's conftest fixture
    action = loaded_window.main_menu.view_menu_obj.clear_highlighting_action
    assert "Clear" in action.text() and "ighlighting" in action.text()
    store = loaded_window.project_ui.highlight_store
    store.set_mode(loaded_window.sentence_cards[0].sentence.id, HighlightMode.POS)
    action.trigger()
    assert store.mode(loaded_window.sentence_cards[0].sentence.id) is HighlightMode.NONE
```

(`workspace_store` is a `HighlightStore()` fixture and `store_card` a card built with `highlight_store=workspace_store`, both added to `tests/test_sentence_card.py`; `loaded_window` is Plan 2's conftest fixture. A `ViewMenu` built on `mock_main_window` in `tests/test_menus.py` has no `project_ui`, which is why the connection is lazy.)

- [ ] **Step 2: Run to fail**: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_sentence_card.py tests/test_menus.py -q -p no:cacheprovider -k "legend or highlight or Clear"`. Expected: `AttributeError: ... 'highlight_control'`.
- [ ] **Step 3: Implement.** Update the `build_oe_text_label_line` and `build` docstrings (they list the old combo). No `show_filter_dialog` calls remain (`rtk grep -n "filter_dialog\|highlighting_combo\|build_combo_box" oeapp` returns nothing).
- [ ] **Step 4: Run to pass**: same command, then the full suite.
- [ ] **Step 5: Commit**: `git add -A oeapp tests && git commit -m "feat(highlight): Highlight control and legend on the card; View > Clear Highlighting"`

---

### Task 13: Low-confidence dashes visual check (ADR 0028 D4 risk)

The ADR's contrast requirement (default text over each translucent tint, every category, both themes) is **Plan 1 Task 14**: its `test_category_tint_over_card_meets_aa_with_default_text` iterates every `Palette.categories` entry against `Palette.card` and `text_primary`, and Task 1 here already proves every catalog code has a palette entry, so the two together cover this plan's categories. Do not duplicate it, and do not tune alpha here. If Plan 1 shipped a lowered `tint_alpha`, ADR 0028 D5's "80 dark, 4d light" is superseded by Plan 1's recorded values; note it in the commit body.

**Files:**
- Create (scratch, not committed): `/private/tmp/claude-501/s/763135094909/scratchpad/highlight_visual.py`
- Modify (only if illegible): the dash width and pattern constants in `oeapp/ui/token_decorations.py`

**Interfaces:**
- Consumes: Tasks 5-7, 11, 12; Plan 1 `apply_theme`.

- [ ] **Step 1: Visual check.** Write the scratch script: build a card with `Se cyning fēoll.` annotated N (confidence 10), D (confidence 90), V (confidence None); select it; for each theme and for POS, Case, Number modes call `card.resize(1280 - 80, 360)`, `card.show()`, `card.grab().save(<scratch>/<theme>_<mode>.png)`. Run `QT_QPA_PLATFORM=offscreen .venv/bin/python <script>` and Read the PNGs.
- [ ] **Step 2: Judge.** Confirm: the dashes read as "unsure" next to the legend key (they must not look like a spell-check wavy underline or a link), the amber ring is visible over a tint, the legend wraps onto a second row at this width with all ten POS chips reachable, and the Low confidence key is not clipped. Record the observation in the commit message body; adjust only dash width and pattern constants in `token_decorations.py` if illegible, then rerun the Task 6 pixel test (`test_low_confidence_draws_dashes_not_a_solid_line`).
- [ ] **Step 3: Commit** (only if a constant changed): `git add oeapp/ui/token_decorations.py && git commit -m "fix(highlight): legible low-confidence dashes"`. If nothing changed, record "visual check passed, no change" in the Task 14 commit body.

---

### Task 14: Help, glossary, quality gates, macOS help bundle

**Files:**
- Modify: `oeapp/help/topics/annotation-guide.md`, `idioms-guide.md`, `start-here.md`, `search-guide.md`, `full-translation-window.md`; `CONTEXT.md` (Highlighting section, lines ~333-362)
- Regenerate: `oeapp/help/assets/*`, `oeapp/help/macos/AengliscToolkit.help/` (tracked artifacts)
- Test: `tests/test_help_paths.py`, `tests/test_build_macos_helpbook.py`, `tests/test_help_center_dialog.py` (existing)

- [ ] **Step 1: Write the failing check.** Add to `tests/test_help_paths.py`:

```python
def test_annotation_guide_documents_inline_highlighting():
    text = Path("oeapp/help/topics/annotation-guide.md").read_text()
    for needle in ("Highlight", "legend", "Low confidence", "Clear Highlighting", "ring"):
        assert needle in text
    assert "Highlighting:" not in text and "filter dialog" not in text.lower()


def test_idioms_guide_has_no_idiom_highlight_mode():
    assert "Idiom highlight" not in Path("oeapp/help/topics/idioms-guide.md").read_text()
```

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_help_paths.py -q -p no:cacheprovider`. Expected: first test fails on `legend`.

- [ ] **Step 2: Write the help.** `annotation-guide.md`: new "Highlighting a sentence" section: select a card, open **Highlight ▾** (None, Part of speech, Case, Number); the legend under the Old English (click a chip to hide or show a category, **All**/**None**, hollow chip = hidden); the underline and tint colour; dashed outline and dashed underline = **Low confidence** (confidence below 50; unset confidence is not low); the amber ring marks the selected word and is separate from the orange Current Match in search; hover a coloured word for its category; the tint and underline stay when you click another card, the legend returns when you select the card again; **View > Clear Highlighting** resets every sentence; settings are remembered until you quit and are not saved in the project; Edit OE ends the highlight on that sentence. `start-here.md`: one line on Highlight ▾ in the card tour. `search-guide.md`: one sentence that the amber ring and the orange Current Match can appear on one word. `full-translation-window.md`: highlighting underlines and the legend appear on sentence cards only, not in this window. `idioms-guide.md`: confirm no Idiom highlight mode text (remove any). `CONTEXT.md`: add **Token Decoration** (painted underline, dashed outline or ring over the native tint), **Low Confidence** (annotation confidence below 50), **Legend**, and amend **Highlighting Mode** if it still names a dialog.
- [ ] **Step 3: Run to pass**: same pytest command; expected green.
- [ ] **Step 4: Rebuild help artifacts.**

```bash
make help-assets
.venv/bin/python scripts/build_macos_helpbook.py
QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py -q -p no:cacheprovider
```
Expected: "macOS Help Book ready at: .../AengliscToolkit.help"; tests pass.

- [ ] **Step 5: Gates.**

```bash
.venv/bin/ruff check oeapp/ui/highlight_categories.py oeapp/ui/highlight_store.py oeapp/ui/flow_layout.py oeapp/ui/highlight_layers.py oeapp/ui/token_decorations.py oeapp/ui/highlighting.py oeapp/ui/highlight_legend.py oeapp/ui/highlight_control.py oeapp/ui/oe_text_edit.py oeapp/ui/sentence_card.py oeapp/ui/project_workspace.py oeapp/ui/menus.py oeapp/models/annotation.py
.venv/bin/mypy oeapp/ui/highlight_categories.py oeapp/ui/highlight_store.py oeapp/ui/flow_layout.py oeapp/ui/highlight_layers.py oeapp/ui/token_decorations.py oeapp/ui/highlighting.py oeapp/ui/highlight_legend.py oeapp/ui/highlight_control.py oeapp/ui/oe_text_edit.py oeapp/ui/sentence_card.py oeapp/models/annotation.py
make napoleon-gate
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider
graphify update .
```
Expected: no new ruff or mypy findings in touched files (compare with `git stash` or `master` for pre-existing ones); napoleon result reported separately; suite green; `rtk grep -n "IDIOM_HIGHLIGHT_COLOR\|SentenceFilterDialog\|highlighting_combo" oeapp tests` returns nothing.
- [ ] **Step 6: Commit**: stage explicit paths, never `git add -A docs` (that would sweep up the untracked plan files under `docs/superpowers/plans/`): `git add oeapp/help tests/test_help_paths.py graphify-out CONTEXT.md && git commit -m "docs(help): inline highlighting guide; rebuild help assets and macOS help bundle"`. `CONTEXT.md` carries the user's own uncommitted edits at plan time (see `git status`); commit or confirm those first rather than folding them into this commit.

---

## Self-Review

**Spec coverage.** D1: Highlight ▾ replaces combo (Tasks 8, 10, 12), dialogs and Idiom code deleted, None/Clear are the only resets, Esc no longer wipes the mode layer (Tasks 9, 10). D2: legend chips, All/None, key, hollow/dimmed, wrap via `FlowLayout`, only-occurring categories, catalog reconciliation including `p`/`pl` and the ten POS (Tasks 1, 3, 11). D3: decorations stay on deselected cards, legend collapses (Task 12), store keyed by sentence id surviving rebuilds and not saved (Tasks 2, 10), View > Clear Highlighting (Task 12). D4: `< 50`, `None` not low, dashes in category colour, no fill, every mode, nothing in None, visual check (Tasks 4, 6, 9, 13). D5: role and flag, alpha tints from Palette with default text, `TokenDecorations` after `super()`, `cursorToX[0]`, line clipping and two pieces, cache and repaint triggers, unannotated not drawn, tooltip (Tasks 4-6, 9); the pre-`super` tint fallback is deliberately not planned. D6: search layer on top, decorations never fills, ring versus Current Match with defined colours and a both-drawn test (Task 7). Consequences: layer tests updated (Task 4), contrast check (Plan 1 Task 14 owns it; Task 13 here keeps only the catalog-to-palette coverage and the dash visual check), inert in the full window (Task 6), help and bundle (Task 14).

**Step scan.** Every task has a failing test, a run-to-fail with the expected message, an implement step naming file and signature, a run-to-pass and a commit. Task 9's red step cannot go green alone because the commands are driven through the highlighter of Task 10; the two share one commit and Task 9 scopes its own green run to the unit tests (the one deliberate coupling). Task 8 (the control) comes first and Task 10 mounts it, so the app always has a mode selector.

**Type consistency.** `HighlightMode`, `HighlightCategory`, `HighlightCategories.categories/find/key_for_code`, `HighlightStore.mode/set_mode/hidden/set_hidden/clear_all/cleared`, `HighlightRole`, `HighlightStyle(kind, name, *, underline, foreground, role)`, `HighlightEntry(..., low_confidence)`, `DecorationRun`, `HighlightLayers.decoration_runs`, `DecorationPiece`, `TokenDecorations.pieces/invalidate/paint/label_at/ring_colors`, `WholeSentenceHighlighter.mode/hidden/set_mode/set_hidden/reset`, `HighlightControl.mode_selected/set_mode`, `HighlightLegend.show_mode/set_collapsed/toggled/hidden_keys`, `SentenceCard.apply_selection/reset_highlighting` are spelled identically wherever used.

**Review Focus.** All five have a named pinning test in the owning task (Tasks 1, 2/10/12, 5, 6, 9).

**Proportion.** Tests are shown as code; implementations are given as signatures and pinned values, with bodies only for the rectangle algorithm; no task restates code the tests already determine.

## Review log

- Depends on: rewritten to match plan 1 (theme API) and plan 2 (`SentenceSelection`, `highlight_slot`) as they actually merge.
- Task 1: `HighlightStyle(kind, name)` where name is the stored annotation code; `HighlightCategory` gained `color_code`; `category_color` takes `(kind, code)`.
- Task 4-7: removed `HighlightStyle("span", ...)`/`.style.key` usages and direct `highlight_slot.addWidget`; fixed layer wiring and test steps.
- Task 9-12: control task reordered ahead of the commands task so the app is never broken between commits; legend text updated.
- Task 13: reduced to a visual check only (no unverifiable pixel assertions).
- Task 14: help topic and quality-gate steps aligned with AGENTS.md.
