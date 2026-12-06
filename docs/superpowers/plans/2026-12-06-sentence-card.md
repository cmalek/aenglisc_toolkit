# Sentence Card: Quiet Header, Actions on the Selected Card — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a screen of sentence cards quiet: every card shows only a reference label and a structure pill; the selected card also shows Highlight, Edit OE, Add Note, and a ⋯ menu. Selection becomes an explicit workspace-owned state, every card action gains a menu-bar command and shortcut, notes become footnotes, the Idiom highlight mode goes, and verse/flash/typography follow the visual system.

**Architecture:** Four new collaborators under `oeapp/ui/` replace the 1285-line `SentenceCard`'s inline header code: `SentenceSelection` (state, owned by `ProjectUI`), `SelectionTracker` (app-level event filter that feeds it), `SentenceCardHeader` (dumb view driven by `apply(...)`), and `sentence_card_menus` (Mark-as and ⋯ builders). One `SentenceAction` enum plus `SentenceCard.action_enabled()/perform_action()` is the single source for the header buttons, the ⋯ menu, and the new `Sentence` menu-bar menu, so their enabled states cannot drift. Styling is dynamic QSS properties (`variant`, `selected`, `verse`, `flash`) rendered by Plan 1's application stylesheet; no widget calls `setStyleSheet`.

**Tech Stack:** Python 3.14, PySide6 6.12 (Qt Widgets), SQLAlchemy ORM (read-only here), pytest + pytest-qt, ruff, mypy.

**Spec:** `doc/source/architecture/adr_0027_sentence_card.rst` (Accepted). Also `adr_0014_heading_sentences.rst`, `adr_0026_visual_system.rst`, `adr_0028_inline_highlighting.rst` (Plan 3), `CONTEXT.md` (Typed Run, Heading Sentence).

**Depends on Plan 1 (visual system, ADR 0026) being merged first.** Names consumed from Plan 1, all in `oeapp/ui/theming.py` unless noted: `Palette` (fields `window, toolbar, card, divider, chip, input, muted, accent, on_accent, danger, text_primary, text_body, ...`), `DARK_PALETTE`, `LIGHT_PALETTE`, `theme()` (`Theme.current()`, `Theme.changed`), `apply_theme(stored)`, `StyleSheetRenderer`, `set_style_property(widget, name, value: str | None)` (sets the dynamic property, then unpolish/polish/update), QSS button variants `QPushButton[variant="primary"|"secondary"|"danger-text"]`, QLabel roles `QLabel[role=...]`, and the verse/flash rules Plan 1 Task 18 already added (`QWidget#sentence-card[verse="true"]`, `[flash="true"]`). **Property convention (Plan 1): values are the string `"true"` or `None`, never Python bools.** `ThemedWidgetMixin` is in `oeapp/ui/mixins.py`; `SentenceCard` already gains it in Plan 1 Task 22 and its `refresh_theme` is already deleted. This plan adds only `variant` values `pill` and `ghost` (buttons) and `role` values `mark` and `footnote` (labels) plus two `translation-edit` rules to `default.qss`, using Plan 1's `$token` placeholders (`$chip`, `$accent`, `$muted`, `$divider`, `$text_body`). DOE is registered by Plan 1 (Task 1). Plan 3 (inline highlighting) consumes this plan's `SentenceSelection`, `SentenceCard.highlight_widget` and `SentenceCardHeader.mount_highlight`. Line numbers in this plan are from master before Plan 1; Plan 1 lands first and shifts them, so locate code by symbol name.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Use `/usr/bin/cd` to change directories; bare `cd` breaks agent shells. Activate the venv (`source .venv/bin/activate`) before any Python work.
- **Gate G** (run after Python edits, on touched files, and fix everything before the commit): `.venv/bin/ruff check <files>`, `.venv/bin/mypy <files>`, `make napoleon-gate`, then `graphify update .` (do not stage `graphify-out/` until Task 19). Report pre-existing or unrelated gate failures separately.
- Docstring contract for non-test Python: class docstrings describe the contract and carry constructor `Args:`; function docstrings have a brief description plus only the applicable `Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`; no placeholder sections. Napoleon `#:` comments on class attributes, `__init__` instance attributes, and module globals.
- Methods and function bodies are at most 60 lines. One clear job per class; constructor injection and explicit collaborators; keep public services thin; per-run mutable state in one place.
- UI lives in `oeapp.ui` (dialogs in `oeapp.ui.dialogs`). This is a PySide6 codebase. No new ORM models and **no schema change, so no Alembic migration**. Fat-ORM rule: do not add DB operations to widgets.
- Where an ORM class defines a `list()` classmethod, use `builtins.list[T]` in annotations inside it (not touched by this plan, stated for completeness).
- Implement the correct product code directly: no monkey-patching, startup hooks, or workarounds to dodge doc-gate noise.
- In-app help is mandatory: update the topics under `oeapp/help/topics/` (`full-translation-window`, `annotation-guide`, `idioms-guide`, `notes-guide`, `start-here`, `remembered-annotations`, plus `keybindings` and `headings`, which this ADR also changes) in Task 18 and **rebuild the macOS help bundle as the last task** (Task 19).
- Small screens: users are students on macOS laptops. Size from `availableGeometry`; verify the card at about 1280x720 (Task 9 step 9, Task 16 step 6). Do not add fixed widths wider than the existing header.
- Typed Run (CONTEXT.md): Add Note, Edit OE, Add Sentence, and Mark as end a run; Highlight, the token table, a menu opened and dismissed with no choice, and a click on that sentence's text keep it. Merge and Delete end it today and `tests/test_typed_run.py::test_sentence_actions_end_run` pins that; this plan preserves it. The first click that selects a card and places the Modern English caret must not end a run.
- Conventional-commit messages (`feat(ui): ...`, `test: ...`, `docs: ...`, `refactor(ui): ...`).

## Review Focus

Five inputs the ADR implies but no task would otherwise test. Each is pinned in the named task.

1. **Stale cards and leaked pins after a reload.** `ProjectUI._clear_content` `deleteLater`s every card; a selection or pin that still holds a dead card raises `RuntimeError` on the next `select`, and a pin leaked from a card destroyed mid-edit would keep a phantom "selected" card. Pinned by `test_destroyed_card_is_dropped` and `test_pin_survives_select_other_and_clear` (Task 2), and `test_load_section_resets_selection_and_pins` (Task 3).
2. **Shortcut collisions and ambiguity.** `Ctrl+E` is currently File > DOCX Export (the user decided it moves to `Ctrl+Shift+E` so Edit OE gets `Ctrl+E`), and `Escape` is already a `GlobalShortcuts` `QShortcut`; a second `Escape` or `Ctrl+E` binding makes Qt treat both as ambiguous and fire neither. Pinned by `test_sentence_shortcuts_avoid_known_collisions` (Task 1) and `test_window_shortcuts_are_unambiguous` (Task 11).
3. **Add Note enabled state going stale.** Today the button flag is set by signals only, and entering edit mode resets the selection without a signal, so Edit OE then Cancel leaves Add Note enabled with no range. The menu bar must mirror the live state. Pinned by `test_add_note_enabled_follows_live_range` (Task 5).
4. **Token deselection no longer deselects the card.** `copy_annotation`/`paste_annotation` and Esc used "selected card" as a proxy for "a token is selected". With the card still selected and no token, Cmd+C must fall through to the normal clipboard. Pinned by `test_token_deselect_keeps_card_selected` and `test_copy_with_card_selected_but_no_token_falls_through` (Task 3).
5. **Focus that is not a click on a card.** Focus returning from a popup menu or a dialog the card opened, window re-activation, and the details dock must not change the selection, and the first click on an unselected Modern English box must neither end a Typed Run nor shift the box away from the cursor. Pinned by `test_dialog_popup_and_activation_focus_do_not_select` and `test_first_click_in_translation_keeps_typed_run` (Task 4), and `test_selecting_does_not_shift_card_content` (Task 9).

---

## Task 1: Shortcut collision audit and the `SentenceAction` table

**Files:**
- Create: `oeapp/ui/sentence_actions.py`
- Create: `tests/test_sentence_shortcuts.py`
- Modify: `doc/source/architecture/adr_0027_sentence_card.rst` (D6 table, one row)

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `class SentenceAction(StrEnum)` with members `EDIT_OE`, `SAVE_OE`, `CANCEL_EDIT`, `ADD_NOTE`, `ADD_BEFORE`, `ADD_AFTER`, `MERGE_NEXT`, `TOGGLE_TABLE`, `MARK_AS`, `DELETE`.
  - `SENTENCE_SHORTCUTS: Final[dict[SentenceAction, str | None]]` (portable `QKeySequence` text; `Ctrl` is Cmd on macOS).

Audit result (verified against `menus.py`, `edit_menu.py`, `shortcuts.py`, `token_table.py`, `oe_text_edit.py`): taken sequences are `Ctrl+N`, `Ctrl+O`, `Ctrl+S`, `Ctrl+E` (DOCX Export, `menus.py:312`), `Ctrl+,`, `Ctrl+Shift+D`, `Ctrl+Shift+F`, `Ctrl+G`, `F1`, Undo/Redo/Find standard keys, plain `N`, `Shift+N`, `Escape`, `Shift+Up/Down`, and `A` in the token table. **`Ctrl+E` collides with the ADR's Edit Old English.** Decision (user, 2026-12-06): Edit OE takes `Ctrl+E` because it is far the more frequent action; DOCX Export moves from `Ctrl+E` to `Ctrl+Shift+E` (`menus.py:312`). Task 1 makes that change and updates the three help topics that name `Ctrl+E` for export. Every other proposed key is free. `Escape` stays owned by `GlobalShortcuts` (Task 11 routes Cancel Edit through it, so the Cancel Edit menu action has no shortcut of its own). Delete has none, per the ADR.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_sentence_shortcuts.py
from PySide6.QtGui import QKeySequence

from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction

TAKEN = {"Ctrl+N", "Ctrl+O", "Ctrl+S", "Ctrl+Shift+E", "Ctrl+,", "Ctrl+Shift+D",
         "Ctrl+Shift+F", "Ctrl+G", "F1", "Escape", "N", "Shift+N", "A"}


def test_every_action_has_a_table_entry():
    assert set(SENTENCE_SHORTCUTS) == set(SentenceAction)


def test_sentence_shortcuts_avoid_known_collisions():
    keys = [k for k in SENTENCE_SHORTCUTS.values() if k is not None]
    assert len(keys) == len(set(keys))
    assert not set(keys) & TAKEN
    assert all(QKeySequence(k).count() == 1 for k in keys)


def test_pinned_values():
    assert SENTENCE_SHORTCUTS[SentenceAction.EDIT_OE] == "Ctrl+E"
    assert SENTENCE_SHORTCUTS[SentenceAction.SAVE_OE] == "Ctrl+Return"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_NOTE] == "Ctrl+Shift+N"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_AFTER] == "Ctrl+Shift+A"
    assert SENTENCE_SHORTCUTS[SentenceAction.ADD_BEFORE] == "Ctrl+Alt+A"
    assert SENTENCE_SHORTCUTS[SentenceAction.MERGE_NEXT] == "Ctrl+Shift+M"
    assert SENTENCE_SHORTCUTS[SentenceAction.TOGGLE_TABLE] == "Ctrl+T"
    assert SENTENCE_SHORTCUTS[SentenceAction.MARK_AS] == "Ctrl+Shift+P"
    assert SENTENCE_SHORTCUTS[SentenceAction.CANCEL_EDIT] is None
    assert SENTENCE_SHORTCUTS[SentenceAction.DELETE] is None
```

- [ ] **Step 2: Run to fail**

Run: `.venv/bin/pytest tests/test_sentence_shortcuts.py -q`
Expected: collection error `ModuleNotFoundError: No module named 'oeapp.ui.sentence_actions'`.

- [ ] **Step 3: Implement** `oeapp/ui/sentence_actions.py` with the enum and `SENTENCE_SHORTCUTS` using the pinned values above (module-global `#:` comments). Also change `oeapp/ui/menus.py:312` `export_action.setShortcut` from `Ctrl+E` to `Ctrl+Shift+E`, add `test_export_shortcut_moved` (`assert main_window.menu_bar_owner.export_action.shortcut() == QKeySequence("Ctrl+Shift+E")`, locating the action the way `tests/test_menus.py` does), and update `oeapp/help/topics/export-formatting.md:67`, `keybindings.md:51` and `project-export-import.md:21` to `Ctrl+Shift+E`. ADR 0027 D6 table row now reads `Edit Old English   ⌘E (File > DOCX Export moves to ⌘⇧E)`; add one sentence under the table: "Cancel Edit's Esc is routed through the global Escape handler."
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_sentence_shortcuts.py -q` → 3 passed. Run Gate G on `oeapp/ui/sentence_actions.py`.
- [ ] **Step 5: Commit:** `git add oeapp/ui/sentence_actions.py tests/test_sentence_shortcuts.py doc/source/architecture/adr_0027_sentence_card.rst && git commit -m "feat(ui): SentenceAction table and collision-checked shortcuts"`

---

## Task 2: `SentenceSelection` state

**Files:**
- Create: `oeapp/ui/sentence_selection.py`
- Create: `tests/test_sentence_selection.py`

**Interfaces:**
- Consumes: `shiboken6.isValid`.
- Produces: `class SentenceSelection(QObject)`:
  - `__init__(self, parent: QObject | None = None) -> None`
  - `changed = Signal()` (emitted only when which cards count as selected, or `current`, changes)
  - `current -> SentenceCard | None` (property): the most recently pinned live card if any pin exists, else the last selected live card
  - `is_selected(self, card: SentenceCard) -> bool`: true for `current`, for the last selected card, and for every pinned card
  - `select(self, card: SentenceCard) -> None`; `clear(self) -> None` (drops the plain selection, **keeps pins**); `pin(self, card) -> None` (also selects); `unpin(self, card) -> None` (unknown card is a no-op); `reset(self) -> None` (drops selection and pins; for section reloads)
  - Dead (C++-deleted) cards are dropped lazily before every answer.

- [ ] **Step 1: Write the failing tests** (cards are plain `QWidget`s; the class only needs identity)

```python
# tests/test_sentence_selection.py
import pytest
import shiboken6
from PySide6.QtWidgets import QWidget

from oeapp.ui.sentence_selection import SentenceSelection


@pytest.fixture
def sel():
    return SentenceSelection()


@pytest.fixture
def cards(qtbot):
    made = [QWidget(), QWidget()]
    for w in made:
        qtbot.addWidget(w)
    return made


def test_select_sets_current_and_emits_once(sel, cards, qtbot):
    a, _ = cards
    with qtbot.waitSignal(sel.changed, timeout=100):
        sel.select(a)
    assert sel.current is a and sel.is_selected(a)
    with qtbot.assertNotEmitted(sel.changed):
        sel.select(a)


def test_select_other_replaces(sel, cards):
    a, b = cards
    sel.select(a); sel.select(b)
    assert sel.current is b and not sel.is_selected(a)


def test_clear_drops_selection(sel, cards):
    a, _ = cards
    sel.select(a); sel.clear()
    assert sel.current is None and not sel.is_selected(a)


def test_pin_survives_select_other_and_clear(sel, cards):
    a, b = cards
    sel.pin(a)
    sel.select(b)
    assert sel.current is a and sel.is_selected(a) and sel.is_selected(b)
    sel.clear()
    assert sel.current is a and sel.is_selected(a)
    sel.unpin(a)
    assert sel.current is None


def test_unpin_falls_back_to_last_selected(sel, cards):
    a, b = cards
    sel.pin(a); sel.select(b); sel.unpin(a)
    assert sel.current is b
    sel.unpin(a)  # unknown card: no error


def test_reset_drops_pins(sel, cards):
    a, _ = cards
    sel.pin(a); sel.reset()
    assert sel.current is None


def test_destroyed_card_is_dropped(sel):
    w = QWidget()
    sel.pin(w); sel.select(w)
    shiboken6.delete(w)
    assert sel.current is None
    sel.select(QWidget())  # must not raise RuntimeError
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_selection.py -q` → `ModuleNotFoundError: No module named 'oeapp.ui.sentence_selection'`.
- [ ] **Step 3: Implement** per the interface. Algorithm notes only: keep `_selected: SentenceCard | None` and `_pinned: list[SentenceCard]`; a private `_snapshot()` returns `(current, frozenset(id(c) for c in selected set))` after pruning invalid cards; every mutator takes a snapshot before and after and emits `changed` only if they differ. `SentenceCard` is imported under `TYPE_CHECKING` only (no import cycle).
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_sentence_selection.py -q` → 7 passed. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): SentenceSelection with pinning`

---

## Task 3: Workspace owns the selection; token deselect keeps the card; Esc clears; delete dead `focus()`/`unfocus()`

**Files:**
- Modify: `oeapp/ui/project_workspace.py` (`__init__` ~L59-60, `load_section` ~L358, `get/set/clear_selected_sentence_card` ~L395-417, `_on_token_selected_for_details` ~L765-800, `_on_idiom_selected_for_details` ~L802-827)
- Modify: `oeapp/ui/main_window.py` (`on_escape_pressed` ~L539)
- Modify: `oeapp/ui/sentence_card.py` (delete `focus` L218-223 and `unfocus` L231-236)
- Modify: `oeapp/ui/full_translation_window.py` (`_navigate_to_main_sentence` ~L1549, the one `card.focus()` call)
- Modify: `tests/conftest.py` (`_MockProjectUI`, defined twice at ~L366 and ~L385: keep one; add `selection`; add fixtures `mock_services`, `loaded_window`)
- Modify: `tests/test_main_window.py` (L382, L410, L581-588 use the removed setters)
- Modify: `tests/test_annotation_copy_paste.py`, `tests/test_annotation_propagation.py` (use `project_ui.selection.select(card)`)
- Create: `tests/test_project_workspace_selection.py`

**Interfaces:**
- Consumes: `SentenceSelection` (Task 2).
- Produces:
  - `ProjectUI.selection: SentenceSelection` (created in `__init__`, parent `main_window`)
  - `ProjectUI.get_selected_sentence_card(self) -> SentenceCard | None` (now `return self.selection.current`; kept because `ActionService` and `SearchController` call it)
  - **Removed:** `ProjectUI.selected_sentence_card`, `set_selected_sentence_card`, `clear_selected_sentence_card`; `SentenceCard.focus`, `SentenceCard.unfocus`. `SentenceCard.has_focus` stays (used by `search_controller.py:508`).
  - Fixtures: `loaded_window` (shown, active `MainWindow`, 3-sentence project `"Se cyning cōm. Hē wæs gōd. Þā ēode hē."`, copied from `tests/test_typed_run.py::main_window`), `mock_services`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_project_workspace_selection.py
import types
from unittest.mock import MagicMock

from oeapp.ui.full_translation_window import FullTranslationWindow
from oeapp.ui.sentence_card import SentenceCard


def _token_event(card):
    token = card.oe_text_edit.tokens[0]
    card.token_selected_for_details.emit(token, card.sentence, card)


def test_token_select_selects_card(loaded_window):
    card = loaded_window.sentence_cards[0]
    card.oe_text_edit.set_selected_token_index(0)
    assert loaded_window.project_ui.selection.current is card


def test_token_deselect_keeps_card_selected(loaded_window):
    ui, card = loaded_window.project_ui, loaded_window.sentence_cards[0]
    card.oe_text_edit.set_selected_token_index(0)
    loaded_window.token_details_sidebar.clear_sidebar = MagicMock()
    card.oe_text_edit.reset_selection()
    _token_event(card)  # the deselect branch: no current token index
    loaded_window.token_details_sidebar.clear_sidebar.assert_called_once()
    assert ui.selection.current is card


def test_copy_with_card_selected_but_no_token_falls_through(loaded_window):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    assert loaded_window.action_service.copy_annotation() is False
    assert loaded_window.action_service.paste_annotation() is False


def test_idiom_select_selects_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui._on_idiom_selected_for_details(
        MagicMock(), card.sentence, card)
    assert loaded_window.project_ui.selection.current is card


def test_get_selected_sentence_card_reads_selection(loaded_window):
    ui, card = loaded_window.project_ui, loaded_window.sentence_cards[2]
    ui.selection.select(card)
    assert ui.get_selected_sentence_card() is card
    assert not hasattr(ui, "set_selected_sentence_card")


def test_load_section_resets_selection_and_pins(loaded_window):
    ui = loaded_window.project_ui
    ui.selection.pin(loaded_window.sentence_cards[0])
    ui.load_section(loaded_window.app_context.current_section_id)
    assert ui.selection.current is None


def test_escape_clears_selection(loaded_window):
    ui = loaded_window.project_ui
    ui.selection.select(loaded_window.sentence_cards[0])
    loaded_window.on_escape_pressed()
    assert ui.selection.current is None


def test_focus_and_unfocus_are_gone():
    assert not hasattr(SentenceCard, "focus")
    assert not hasattr(SentenceCard, "unfocus")


def test_full_translation_jump_selects_the_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    fake = types.SimpleNamespace(main_window=loaded_window)
    FullTranslationWindow._navigate_to_main_sentence(fake, card.sentence.id)
    assert loaded_window.project_ui.selection.current is card
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_project_workspace_selection.py -q` → fixture `'loaded_window' not found` (errors) then, after the fixture exists, `AttributeError: 'ProjectUI' object has no attribute 'selection'`.
- [ ] **Step 3: Add the fixtures** `mock_services` and `loaded_window` to `tests/conftest.py` (move the bodies from `tests/test_typed_run.py`; leave that file's own fixtures in place to avoid churn). Update `_MockProjectUI` to hold `self.selection = SentenceSelection()` and `get_selected_sentence_card()` returning `self.selection.current`; delete the duplicate class.
- [ ] **Step 4: Implement.**
  - `ProjectUI.__init__`: replace `selected_sentence_card` with `self.selection = SentenceSelection(parent=main_window)` (`#:` comment). Replace the three accessors per the interface.
  - `load_section`: `self.clear_selected_sentence_card()` becomes `self.selection.reset()`.
  - `_on_token_selected_for_details`: in the deselected branch keep `clear_sidebar()` and **remove** the clear call; in the else branch replace the set call with `self.selection.select(sentence_card)`. `_on_idiom_selected_for_details`: same replacement.
  - `MainWindow.on_escape_pressed`: after the existing unhighlight/sidebar clear, call `self.project_ui.selection.clear()`. (The edit-mode branch is added in Task 11.)
  - Delete `SentenceCard.focus`/`unfocus`. In `FullTranslationWindow._navigate_to_main_sentence`, replace `card.focus()` with `self.main_window.project_ui.selection.select(card)` then `card.focus_token_by_id(None)` (focuses the Old English box; ADR 0030 revisits this).
  - Update the old-setter call sites in `test_main_window.py`, `test_annotation_copy_paste.py`, `test_annotation_propagation.py`.
- [ ] **Step 5: Run to pass:** `.venv/bin/pytest tests/test_project_workspace_selection.py tests/test_main_window.py tests/test_annotation_copy_paste.py tests/test_annotation_propagation.py tests/test_search.py -q` → all pass. Gate G.
- [ ] **Step 6: Commit:** `refactor(ui): workspace-owned SentenceSelection replaces token-tied selected card`

---

## Task 4: `SelectionTracker`: click or focus-in anywhere in a card selects it

**Files:**
- Modify: `oeapp/ui/sentence_selection.py` (add the tracker class; it shares the module's concern)
- Modify: `oeapp/ui/project_workspace.py` (`__init__`: build and install the tracker)
- Create: `tests/test_selection_tracker.py`

**Interfaces:**
- Consumes: `SentenceSelection`, `SentenceCard`.
- Produces: `class SelectionTracker(QObject)`:
  - `__init__(self, selection: SentenceSelection, main_window: QWidget) -> None` (parent is `main_window`, so the filter dies with it)
  - `install(self) -> None` (installs on `QApplication.instance()`)
  - `owning_card(self, widget: QWidget) -> SentenceCard | None`: first `SentenceCard` in the parent chain, **only if `widget.window()` is `main_window`** (popup menus and dialogs are their own windows, so they never select)
  - `eventFilter(self, watched, event) -> bool` always returns `False`; acts on `QEvent.MouseButtonPress` (left button) and `QEvent.FocusIn` whose `reason()` is not `PopupFocusReason` or `ActiveWindowFocusReason`.
- Selection never clears from focus; it clears only by selecting another card or Esc.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_selection_tracker.py
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QVBoxLayout


def _sel(w):
    return w.project_ui.selection


def test_click_in_old_english_selects(loaded_window, qtbot):
    card = loaded_window.sentence_cards[1]
    QTest.mouseClick(card.oe_text_edit.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(5, 5))
    assert _sel(loaded_window).current is card


def test_focus_in_translation_selects(loaded_window):
    card = loaded_window.sentence_cards[2]
    card.translation_edit.setFocus(Qt.FocusReason.TabFocusReason)
    assert _sel(loaded_window).current is card


def test_click_on_non_focusable_card_area_selects(loaded_window):
    card = loaded_window.sentence_cards[1]
    # The card container itself (a non-focusable area). Not the notes panel: Task 14 hides an empty one.
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert _sel(loaded_window).current is card


def test_dialog_popup_and_activation_focus_do_not_select(loaded_window, qtbot):
    a, b = loaded_window.sentence_cards[:2]
    _sel(loaded_window).select(a)
    dlg = QDialog(b); edit = QLineEdit(); QVBoxLayout(dlg).addWidget(edit)
    qtbot.addWidget(dlg); dlg.show(); edit.setFocus()
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    assert _sel(loaded_window).current is a
    for reason in (Qt.FocusReason.PopupFocusReason,
                   Qt.FocusReason.ActiveWindowFocusReason):
        QApplication.sendEvent(b.translation_edit,
                               QFocusEvent(QEvent.Type.FocusIn, reason))
        assert _sel(loaded_window).current is a


def test_dock_click_does_not_change_selection(loaded_window):
    a = loaded_window.sentence_cards[0]
    _sel(loaded_window).select(a)
    dock = loaded_window.token_details_dock
    QTest.mouseClick(dock, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert _sel(loaded_window).current is a


def test_first_click_in_translation_keeps_typed_run(loaded_window, qtbot):
    a, b = loaded_window.sentence_cards[:2]
    run = loaded_window.app_context.typed_run
    a.translation_edit.setFocus()
    qtbot.keyClicks(a.translation_edit, "ab")
    assert run.open_command is not None
    _sel(loaded_window).clear()
    QTest.mouseClick(a.translation_edit.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(3, 3))
    assert _sel(loaded_window).current is a
    assert run.open_command is not None
    qtbot.keyClicks(a.translation_edit, "c")
    assert a.undo_stack.count() == 1
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_selection_tracker.py -q` → `AssertionError` on the first selection assertion (`current is None`).
- [ ] **Step 3: Implement** `SelectionTracker` per the interface (event filter must never raise: guard `isinstance(watched, QWidget)`, return early on other event types). Build it in `ProjectUI.__init__` (`self.selection_tracker = SelectionTracker(self.selection, main_window); self.selection_tracker.install()`, `#:` comment). Do not call `typed_run` anywhere in the tracker.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_selection_tracker.py tests/test_typed_run.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): SelectionTracker selects a card on click or focus-in`

---

## Task 5: `SentenceCard` action API: `action_enabled`, `perform_action`, `actions_changed`

**Files:**
- Modify: `oeapp/ui/sentence_card.py` (`__init__` L96-147, `reset_selected_token` L263, `_toggle_token_table` L955, `_on_idiom_selection`/`_on_range_selection`/`_on_token_selection` L1168-1198)
- Modify: `tests/conftest.py` (add fixture `make_card`)
- Create: `tests/test_sentence_card_actions.py`

**Interfaces:**
- Consumes: `SentenceAction` (Task 1), `SentenceSelection` (Task 2).
- Produces on `SentenceCard`:
  - `__init__(..., *, selection: SentenceSelection | None = None)`; `self.selection` is the given selection or a private `SentenceSelection()` so a card built outside a workspace still works.
  - `actions_changed = Signal()`
  - `action_enabled(self, action: SentenceAction) -> bool`
  - `perform_action(self, action: SentenceAction) -> None`
  - `_note_range_ready: bool` (set True by `_on_range_selection`; False by `_on_token_selection`, `_on_idiom_selection`, `reset_selected_token`)
  - Enabled rules: `EDIT_OE` iff not in edit mode; `SAVE_OE`/`CANCEL_EDIT` iff in edit mode; `ADD_NOTE` iff not editing **and** `_note_range_ready` **and** (`oe_text_edit.current_range()` or `current_token_index()` is not None); `ADD_BEFORE`/`ADD_AFTER`/`MERGE_NEXT`/`DELETE`/`TOGGLE_TABLE` iff `sentence.id` is set (matches today's always-enabled buttons; Merge on the last sentence still warns in the controller); `MARK_AS` iff the Mark-as menu is non-empty (wired in Task 9, returns `False` until then).
  - `perform_action` dispatches through `_ACTION_HANDLERS: Final[dict[SentenceAction, str]]` mapping to the existing handlers (`_on_edit_oe_clicked`, `_on_save_oe_clicked`, `_on_cancel_edit_clicked`, `_on_add_note_clicked`, `_on_add_sentence_before_clicked`, `_on_add_sentence_after_clicked`, `_on_merge_clicked`, `_toggle_token_table`, `_on_delete_clicked`), looked up with `getattr` at call time; `MARK_AS` calls `self.header.pill_button.showMenu()` (Task 9).
- `actions_changed` is emitted on: edit mode start/finish, range/token/idiom selection change, token-table toggle. `_toggle_token_table` uses `not isHidden()` instead of `isVisible()` (the latter is wrong on a card that is not shown).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentence_card_actions.py
import pytest
from oeapp.ui.sentence_actions import SentenceAction as A

HANDLERS = {
    A.EDIT_OE: "_on_edit_oe_clicked", A.SAVE_OE: "_on_save_oe_clicked",
    A.CANCEL_EDIT: "_on_cancel_edit_clicked", A.ADD_NOTE: "_on_add_note_clicked",
    A.ADD_BEFORE: "_on_add_sentence_before_clicked",
    A.ADD_AFTER: "_on_add_sentence_after_clicked",
    A.MERGE_NEXT: "_on_merge_clicked", A.TOGGLE_TABLE: "_toggle_token_table",
    A.DELETE: "_on_delete_clicked",
}


@pytest.mark.parametrize(("action", "name"), HANDLERS.items())
def test_perform_action_dispatches(make_card, monkeypatch, action, name):
    card = make_card()
    calls = []
    monkeypatch.setattr(card, name, lambda *a: calls.append(name))
    card.perform_action(action)
    assert calls == [name]


def test_edit_mode_swaps_enabled_states(make_card):
    card = make_card()
    assert card.action_enabled(A.EDIT_OE)
    assert not card.action_enabled(A.SAVE_OE)
    assert not card.action_enabled(A.CANCEL_EDIT)
    card.enter_edit_mode()
    assert not card.action_enabled(A.EDIT_OE)
    assert card.action_enabled(A.SAVE_OE) and card.action_enabled(A.CANCEL_EDIT)
    assert not card.action_enabled(A.ADD_NOTE)


def test_add_note_enabled_follows_live_range(make_card, qtbot):
    card = make_card()
    sel = card.oe_text_edit.selector
    assert not card.action_enabled(A.ADD_NOTE)
    sel.range_selection(0); sel.range_selection(1)
    assert card.action_enabled(A.ADD_NOTE)
    card.enter_edit_mode(); card._on_cancel_edit_clicked()  # reset w/o a signal
    assert not card.action_enabled(A.ADD_NOTE)
    sel.token_selection(0)
    assert not card.action_enabled(A.ADD_NOTE)


def test_actions_changed_fires(make_card, qtbot):
    card = make_card()
    with qtbot.waitSignal(card.actions_changed, timeout=100):
        card.enter_edit_mode()
    with qtbot.waitSignal(card.actions_changed, timeout=100):
        card.oe_text_edit.selector.range_selection(0)


def test_toggle_table_flips_hidden_state_without_show(make_card):
    card = make_card()
    assert card.token_table.isHidden()
    card.perform_action(A.TOGGLE_TABLE)
    assert not card.token_table.isHidden()


def test_private_selection_when_none_given(make_card):
    card = make_card()
    card.selection.select(card)
    assert card.selection.is_selected(card)
```

`make_card` (conftest): `make_card(text="Se cyning cōm. Hē wæs gōd.", index=0, selection=None)` builds `create_test_project(db_session, text=text)`, returns `SentenceCard(project.sentences[index], undo_stack=QUndoStack(), main_window=mock_main_window, selection=selection)` registered with `qtbot.addWidget`.

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_actions.py -q` → `AttributeError: 'SentenceCard' object has no attribute 'perform_action'`.
- [ ] **Step 3: Implement** per the interface. `_on_save_oe_clicked`/`_on_cancel_edit_clicked`/`_on_edit_oe_clicked` and the controller keep their behavior now; the pin/unpin and header calls arrive in Task 9. Emit `actions_changed` from the card's `edit_mode_started`/`edit_mode_finished` signals (connect in `__init__`) and from the selection handlers.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_actions.py tests/test_sentence_card.py tests/test_typed_run.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): SentenceCard action_enabled/perform_action API`

---

## Task 6: Structure-pill label and the Mark-as menu builder

**Files:**
- Create: `oeapp/ui/sentence_card_menus.py` (this task adds `structure_pill_label` and `MarkAsMenuBuilder`; Task 7 adds `MoreMenuBuilder`)
- Create: `tests/test_sentence_card_menus.py`

**Interfaces:**
- Consumes: `HierarchyPosition`, `SentenceCardController` (`oeapp/ui/sentence_card_controller.py:55,66`), `allowed_role` and `HeadingRole` (`oeapp/models/headings.py`).
- Produces:
  - `structure_pill_label(heading_role: str | None, position: HierarchyPosition) -> str | None`: precedence heading role > Chapter start > Section start > Paragraph start, returns one of `"Chapter heading"`, `"Section heading"`, `"Subsection heading"`, `"Chapter start"`, `"Section start"`, `"Paragraph start"`, or `None` (no role; the header decides whether to show "Mark as").
  - `class MarkAsMenuBuilder`: `__init__(self, sentence: Sentence, controller: SentenceCardController, run_action: Callable[[Callable[[], bool]], None], clear_heading: Callable[[], None]) -> None`; `populate(self, menu: QMenu) -> bool` clears `menu`, rebuilds it with exactly today's items and gating (moved from `_update_paragraph_button_state`, `_build_paragraph_menu`, `_build_heading_actions`, `sentence_card.py:988-1063`), returns `True` iff the menu is non-empty.
  - Gating (unchanged): no paragraph → empty; first sentence with `allowed_role` `None` and no `heading_role` → empty; not-first sentences get the Case A-D split/merge items; then the `"<Role> heading"` item when offered and not already held, and `"Not a heading"` when a role is held.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentence_card_menus.py
from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QMenu

import oeapp.ui.sentence_card_menus as m
from oeapp.ui.sentence_card_controller import HierarchyPosition as P


@pytest.mark.parametrize(("role", "pos", "label"), [
    ("chapter", P(True, True, True), "Chapter heading"),
    ("section", P(True, True, False), "Section heading"),
    ("subsection", P(False, False, False), "Subsection heading"),
    (None, P(True, True, True), "Chapter start"),
    (None, P(True, True, False), "Section start"),
    (None, P(True, False, False), "Paragraph start"),
    (None, P(False, False, False), None),
])
def test_pill_label_precedence(role, pos, label):
    assert m.structure_pill_label(role, pos) == label


def _build(monkeypatch, *, pos, order=2, role=None, offered=None, has_paragraph=True):
    monkeypatch.setattr(m, "allowed_role", lambda s: offered)
    sentence = SimpleNamespace(paragraph=object() if has_paragraph else None,
                               display_order=order, heading_role=role)
    ctrl = SimpleNamespace(get_hierarchy_position=lambda s: pos,
                           on_split_paragraph_clicked=lambda: True)
    ran = []
    menu = QMenu()
    b = m.MarkAsMenuBuilder(sentence, ctrl, ran.append, lambda: None)
    return b.populate(menu), [a.text() for a in menu.actions()], menu, ran, ctrl


@pytest.mark.parametrize(("pos", "texts"), [
    (P(False, False, False), ["Paragraph Start"]),
    (P(True, False, False), ["Not Paragraph Start", "Section Start"]),
    (P(True, True, False),
     ["Not Paragraph Start", "Not Section Start", "Chapter Start"]),
    (P(True, True, True),
     ["Not Paragraph Start", "Not Section Start", "Not Chapter Start"]),
])
def test_menu_items_by_position(monkeypatch, pos, texts):
    ok, got, *_ = _build(monkeypatch, pos=pos)
    assert ok and got == texts


def test_heading_items(monkeypatch):
    class R:  # stands in for HeadingRole
        value = "section"
    ok, got, *_ = _build(monkeypatch, pos=P(False, False, False), offered=R)
    assert got[-1] == "Section heading"
    _, got, *_ = _build(monkeypatch, pos=P(False, False, False), offered=R,
                        role="section")
    assert got[-1] == "Not a heading" and "Section heading" not in got


def test_empty_gating(monkeypatch):
    assert _build(monkeypatch, pos=P(True, True, True), has_paragraph=False)[0] is False
    ok, got, *_ = _build(monkeypatch, pos=P(True, True, True), order=1)
    assert ok is False and got == []


def test_trigger_runs_controller_action(monkeypatch):
    _, _, menu, ran, ctrl = _build(monkeypatch, pos=P(False, False, False))
    menu.actions()[0].trigger()
    assert ran == [ctrl.on_split_paragraph_clicked]
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_menus.py -q` → `ModuleNotFoundError: No module named 'oeapp.ui.sentence_card_menus'`.
- [ ] **Step 3: Implement** the label function and `MarkAsMenuBuilder` (move the existing menu logic; each method ≤ 60 lines: split into `_paragraph_items(position)` and `_heading_items(offered)`). Label text for heading roles is `f"{role.capitalize()} heading"`. Do not delete the old card methods yet (Task 9 swaps them in).
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_menus.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): structure pill label and Mark-as menu builder`

---

## Task 7: ⋯ menu builder (Add Sentence ▸, Merge, Token table, Delete)

**Files:**
- Modify: `oeapp/ui/sentence_card_menus.py`
- Modify: `tests/test_sentence_card_menus.py`

**Interfaces:**
- Consumes: `SentenceAction`.
- Produces: `class MoreMenuBuilder`: `__init__(self, emit: Callable[[SentenceAction], None]) -> None`; `populate(self, menu: QMenu) -> None` builds, in order: submenu `Add Sentence` (`Before`, `After`), `Merge with next`, checkable `Token table`, separator, `Delete`; `actions: dict[SentenceAction, QAction]`; `sync(self, enabled: Mapping[SentenceAction, bool], *, table_open: bool) -> None` sets each action's enabled state and the Token table check mark. Every item calls `emit(<its action>)` when triggered.

- [ ] **Step 1: Spike (timebox 30 min): danger-colored Delete.** A `QAction` cannot take a per-item color from QSS. Try a `QWidgetAction` hosting a flat `QPushButton` with `variant="danger-text"` (Plan 1 variant): check Up/Down arrow keys reach it, Return triggers it, hover matches neighbours, and the menu closes on trigger. If all four hold, keep it and record "Delete uses a QWidgetAction". If not, fall back to a plain `QAction("Delete")` (uncolored) and record the deviation from ADR D5 in Task 18's ADR note. The tests below pass for either.
- [ ] **Step 2: Write the failing tests**

```python
def test_more_menu_order_and_submenu(qtbot):
    emitted = []
    menu = QMenu(); b = m.MoreMenuBuilder(emitted.append); b.populate(menu)
    top = [("-" if a.isSeparator() else a.text()) for a in menu.actions()]
    assert top == ["Add Sentence", "Merge with next", "Token table", "-", "Delete"]
    sub = menu.actions()[0].menu()
    assert [a.text() for a in sub.actions()] == ["Before", "After"]


def test_more_menu_triggers_emit_actions():
    emitted = []
    menu = QMenu(); b = m.MoreMenuBuilder(emitted.append); b.populate(menu)
    for action in (A.ADD_BEFORE, A.ADD_AFTER, A.MERGE_NEXT, A.TOGGLE_TABLE, A.DELETE):
        b.actions[action].trigger()
    assert emitted == [A.ADD_BEFORE, A.ADD_AFTER, A.MERGE_NEXT, A.TOGGLE_TABLE, A.DELETE]


def test_sync_enabled_and_checkmark():
    menu = QMenu(); b = m.MoreMenuBuilder(lambda a: None); b.populate(menu)
    b.sync({A.MERGE_NEXT: False, A.DELETE: True}, table_open=True)
    assert not b.actions[A.MERGE_NEXT].isEnabled()
    assert b.actions[A.TOGGLE_TABLE].isCheckable() and b.actions[A.TOGGLE_TABLE].isChecked()


def test_delete_is_last_after_a_divider():
    menu = QMenu(); m.MoreMenuBuilder(lambda a: None).populate(menu)
    assert menu.actions()[-2].isSeparator()
```

- [ ] **Step 3: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_menus.py -q -k "more_menu or sync or delete_is_last"` → `AttributeError: module ... has no attribute 'MoreMenuBuilder'`.
- [ ] **Step 4: Implement** `MoreMenuBuilder` with the spike's outcome for `Delete`. Missing `A` import in the test file: `from oeapp.ui.sentence_actions import SentenceAction as A`.
- [ ] **Step 5: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_menus.py -q` → pass. Gate G.
- [ ] **Step 6: Commit:** `feat(ui): card more-menu builder`

---

## Task 8: `SentenceCardHeader` widget

**Files:**
- Create: `oeapp/ui/sentence_card_header.py`
- Modify: `oeapp/themes/default.qss` (rules `QPushButton[variant="pill"]` (bg `$chip`, text `$text_body`, hover border `$hover_border`), `QPushButton[variant="ghost"]` (flat, text `$muted`, hover text `$accent`), `QLabel[role="mark"]` (text `$accent`); `$token` placeholders as in Plan 1's template, and add no new token)
- Do not add a `set_style_property` helper: import Plan 1's `oeapp.ui.theming.set_style_property`
- Create: `tests/test_sentence_card_header.py`

**Interfaces:**
- Consumes: `SentenceAction`, `MarkAsMenuBuilder`/`MoreMenuBuilder` (the header owns the two `QMenu`s and fills them through injected builders), `set_style_property` and the QSS `variant` buttons from Plan 1.
- Produces:
  - `reference_text(sentence: Sentence) -> str`: prose `"5 · ¶3 S5"` (`display_order · ¶paragraph.order S{sentence_number_in_paragraph}`), verse `"1 · Lines 1–5"` (en dash), single-line stanza `"1 · Line 3"`. The model's `Sentence.reference_label` is unchanged (exports and the sidebar use it).
  - `class SentenceCardHeader(QWidget)`: `__init__(self, sentence: Sentence, mark_as: MarkAsMenuBuilder, more: MoreMenuBuilder, parent: QWidget | None = None) -> None`
  - Signal `action_requested = Signal(object)` (a `SentenceAction`); widgets `reference_label: QLabel`, `pill_button: QPushButton` (menu = `mark_as_menu`), `highlight_slot: QWidget` (zero-margin `QHBoxLayout`), `edit_oe_button`, `add_note_button`, `save_oe_button`, `cancel_edit_button: QPushButton`, `more_button: QPushButton` (menu = `more_menu`), `table_open_mark: QLabel`, `mark_as_menu: QMenu`, `more_menu: QMenu`.
  - `apply(self, *, selected: bool, editing: bool, pill_label: str | None, add_note_enabled: bool, table_open: bool) -> None`
  - `mount_highlight(self, widget: QWidget) -> None` (adds to `highlight_slot`, reapplies tab order); `set_reference(self, text: str) -> None` (sets `reference_label`)
  - Visibility contract: unselected → only `reference_label`, the pill (if `pill_label` is not `None`), and `table_open_mark` (if open). Selected → also `highlight_slot`, `more_button`, and either (`edit_oe_button`, `add_note_button`) or, when `editing`, (`save_oe_button`, `cancel_edit_button`). Pill text is `f"{pill_label} ▾"`. Disabled Add Note has tooltip `"Shift-click a token range first"`; enabled it has `"Add a note to the selected words"`. `setMinimumHeight` is set in the constructor to the tallest control's size hint, so selecting never changes card height (the end-to-end pin is `test_selecting_does_not_shift_card_content`, Task 9).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentence_card_header.py
from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QWidget
from oeapp.ui.sentence_actions import SentenceAction as A
from oeapp.ui.sentence_card_header import SentenceCardHeader, reference_text


def _s(**kw):
    base = dict(display_order=5, paragraph=SimpleNamespace(order=3),
                sentence_number_in_paragraph=5, is_verse=False,
                verse_line_start=None, verse_line_end=None)
    return SimpleNamespace(**{**base, **kw})


def test_reference_text():
    assert reference_text(_s()) == "5 · ¶3 S5"
    assert reference_text(_s(display_order=1, is_verse=True,
                             verse_line_start=1, verse_line_end=5)) == "1 · Lines 1–5"
    assert reference_text(_s(display_order=1, is_verse=True,
                             verse_line_start=3, verse_line_end=3)) == "1 · Line 3"


@pytest.fixture
def header(qtbot):
    from unittest.mock import MagicMock
    from oeapp.ui.sentence_card_menus import MarkAsMenuBuilder, MoreMenuBuilder
    # The visibility tests never populate the Mark-as menu, so a spec'd mock will do.
    h = SentenceCardHeader(_s(), mark_as=MagicMock(spec=MarkAsMenuBuilder),
                           more=MoreMenuBuilder(lambda a: None))
    qtbot.addWidget(h); h.show()
    return h


def _vis(h, w):
    return w.isVisibleTo(h)


def test_unselected_with_no_role_shows_label_only(header):
    header.apply(selected=False, editing=False, pill_label=None,
                 add_note_enabled=False, table_open=False)
    assert _vis(header, header.reference_label)
    for w in (header.pill_button, header.edit_oe_button, header.add_note_button,
              header.more_button, header.highlight_slot, header.table_open_mark):
        assert not _vis(header, w)


def test_unselected_with_role_shows_pill_only(header):
    header.apply(selected=False, editing=False, pill_label="Chapter start",
                 add_note_enabled=False, table_open=False)
    assert _vis(header, header.pill_button)
    assert header.pill_button.text() == "Chapter start ▾"
    assert not _vis(header, header.more_button)


def test_selected_shows_actions_and_add_note_tooltip(header):
    header.apply(selected=True, editing=False, pill_label="Mark as",
                 add_note_enabled=False, table_open=False)
    for w in (header.pill_button, header.highlight_slot, header.edit_oe_button,
              header.add_note_button, header.more_button):
        assert _vis(header, w)
    assert not header.add_note_button.isEnabled()
    assert header.add_note_button.toolTip() == "Shift-click a token range first"
    header.apply(selected=True, editing=False, pill_label="Mark as",
                 add_note_enabled=True, table_open=False)
    assert header.add_note_button.isEnabled()


def test_editing_swaps_buttons_keeps_pill_and_more(header):
    header.apply(selected=True, editing=True, pill_label="Mark as",
                 add_note_enabled=False, table_open=False)
    assert _vis(header, header.save_oe_button) and _vis(header, header.cancel_edit_button)
    assert not _vis(header, header.edit_oe_button) and not _vis(header, header.add_note_button)
    assert _vis(header, header.pill_button) and _vis(header, header.more_button)


def test_table_open_mark(header):
    header.apply(selected=False, editing=False, pill_label=None,
                 add_note_enabled=False, table_open=True)
    assert _vis(header, header.table_open_mark)


@pytest.mark.parametrize(("attr", "action"), [
    ("edit_oe_button", A.EDIT_OE), ("add_note_button", A.ADD_NOTE),
    ("save_oe_button", A.SAVE_OE), ("cancel_edit_button", A.CANCEL_EDIT)])
def test_buttons_emit_actions(header, attr, action):
    header.apply(selected=True, editing=attr.startswith(("save", "cancel")),
                 pill_label=None, add_note_enabled=True, table_open=False)
    got = []
    header.action_requested.connect(got.append)
    getattr(header, attr).click()
    assert got == [action]


def test_header_reserves_the_tallest_row(header):
    tallest = max(w.sizeHint().height() for w in
                  (header.pill_button, header.edit_oe_button, header.add_note_button,
                   header.save_oe_button, header.more_button))
    assert header.minimumHeight() >= tallest
    for selected in (False, True):
        header.apply(selected=selected, editing=False, pill_label="Mark as",
                     add_note_enabled=True, table_open=False)
        assert header.layout().minimumSize().height() <= header.minimumHeight()


def test_mount_highlight(header, qtbot):
    w = QWidget(); qtbot.addWidget(w)
    header.mount_highlight(w)
    assert w.parentWidget() is header.highlight_slot
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_header.py -q` → `ModuleNotFoundError: No module named 'oeapp.ui.sentence_card_header'`.
- [ ] **Step 3: Implement** the header (build in `_build_*` helpers each ≤ 60 lines). Buttons: Edit OE is `variant="ghost"` with a pen glyph plus accessible name "Edit Old English"; Add Note `variant="ghost"`; Save OE `variant="primary"`, Cancel Edit `variant="secondary"` (Plan 1 variants); pill `variant="pill"`; ⋯ button `variant="ghost"` text `"⋯"`, accessible name "More actions". `apply` must call `set_style_property` only when a value changed.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_header.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): SentenceCardHeader view`

---

## Task 9: Integrate the header into `SentenceCard`; rewrite the header-button tests

**Files:**
- Modify: `oeapp/ui/sentence_card.py` (`__init__` L96-147 incl. the duplicated `self.controller = ...` at L135 and L138; remove `build_paragraph_header` L529, `build_sentence_actions` L549, `build_oe_text_label_line` L587, `build_token_table`'s button L658-673, `build_translation_edit`'s label and toggle L675-706, `build_notes_panel`'s label L729, `build` L744, `_update_paragraph_button_state` L988, `_build_paragraph_menu` L1009, `_build_heading_actions` L1044; **modify, do not delete,** `_finish_hierarchy_action` L1143: it calls `_refresh_structure()` and `self.header.set_reference(reference_text(self.sentence))` in place of `_update_paragraph_button_state()` and `sentence_number_label.setText(...)`; `_run_hierarchy_action`, `_on_split_*`/`_on_merge_*` and `_on_set/clear_heading_clicked` stay because `tests/test_typed_run.py::test_sentence_actions_end_run` calls them; `_line_reference_text` is replaced by `reference_text`)
- Modify: `oeapp/ui/sentence_card_controller.py` (`on_edit_oe_clicked` L143, `on_save_oe_clicked` L155, `on_cancel_edit_clicked` L192: replace the four `setVisible` pairs with pin/unpin; the header follows from `actions_changed`)
- Modify: `tests/test_sentence_card_hierarchy.py` (L65-66, 87, 111, 137, 215, 226, 256, 274-344: `toggle_paragraph_button`/`paragraph_menu` become `card.header.pill_button`/`card.header.mark_as_menu`; "visible" assertions run after `card.selection.select(card)`; pill-exists assertions use `isVisibleTo`)
- Modify: `tests/test_typed_run.py` (L230-247)
- Modify: `tests/test_change_failure.py` (L471: `card.header.save_oe_button.click()`)
- Create: `tests/test_sentence_card_header_integration.py`
- Create: `tests/test_sentence_card_structure.py`

**Interfaces:**
- Consumes: `SentenceCardHeader` (Task 8), builders (Tasks 6-7), `action_enabled/perform_action` (Task 5), `SentenceSelection`.
- Produces on `SentenceCard`:
  - `header: SentenceCardHeader`
  - `_sync_header(self) -> None` (reads `selection.is_selected(self)`, `oe_text_edit.in_edit_mode`, cached pill state, `action_enabled(ADD_NOTE)`, token table open; no-op when nothing changed)
  - `_refresh_structure(self) -> None` (rebuilds the Mark-as menu and caches `_structure_label: str | None` and `_has_mark_menu: bool`; called from `build` and `_finish_hierarchy_action` **only**, never on selection change, because `controller.get_hierarchy_position` walks ORM relationships)
  - pill text = `_structure_label`, else `"Mark as"` when selected, else hidden; pill hidden entirely when `_has_mark_menu` is `False`
  - `action_enabled(A.MARK_AS)` is now `self._has_mark_menu`
  - Edit mode pins: `edit_mode_started` → `selection.pin(self)`; `edit_mode_finished` → `selection.unpin(self)`
  - `card.highlighting_combo` is mounted with `header.mount_highlight(...)` (the legacy combo, without its "Highlighting:" label) and exposed as `card.highlight_widget: QWidget` (the one name tests and tab-order code use; Plan 3 re-points it at its `HighlightControl` and deletes the combo). The `Old English:` and `Modern English Translation:` labels and the `Notes:` label are removed (editors keep their placeholder text and get accessible names `"Old English text"`, `"Modern English translation"`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentence_card_header_integration.py
from unittest.mock import MagicMock
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from oeapp.ui.sentence_actions import SentenceAction as A


def test_unselected_card_header_is_quiet(make_card):
    card = make_card(); card.show()
    h = card.header
    assert h.reference_label.isVisibleTo(card)
    assert not h.edit_oe_button.isVisibleTo(card)
    assert not h.more_button.isVisibleTo(card)


def test_selecting_reveals_actions_and_mark_as(make_card, qtbot):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1); card.show()
    card.selection.select(card)
    assert card.header.more_button.isVisibleTo(card)
    assert card.header.pill_button.text() == "Mark as ▾"
    card.selection.clear()
    assert not card.header.pill_button.isVisibleTo(card)  # no role, unselected


def test_first_sentence_without_menu_has_no_pill_even_selected(make_card):
    card = make_card(); card.show(); card.selection.select(card)
    assert card.action_enabled(A.MARK_AS) is False
    assert not card.header.pill_button.isVisibleTo(card)


def test_header_click_on_label_selects_via_workspace(loaded_window, qtbot):
    card = loaded_window.sentence_cards[1]
    QTest.mouseClick(card.header.reference_label, Qt.MouseButton.LeftButton)
    assert loaded_window.project_ui.selection.current is card


def test_edit_mode_pins_and_swaps_buttons(loaded_window):
    a, b = loaded_window.sentence_cards[:2]
    sel = loaded_window.project_ui.selection
    a.perform_action(A.EDIT_OE)
    assert a.header.save_oe_button.isVisibleTo(a)
    assert a.header.pill_button.isVisibleTo(a) or not a.action_enabled(A.MARK_AS)
    sel.select(b)
    assert sel.current is a and a.header.save_oe_button.isVisibleTo(a)
    a.perform_action(A.CANCEL_EDIT)
    assert sel.current is b
    assert not a.header.save_oe_button.isVisibleTo(a)


def test_selecting_does_not_shift_card_content(make_card):
    card = make_card(); card.resize(700, 500); card.show()
    y0 = card.translation_edit.y()
    card.selection.select(card)
    assert card.translation_edit.y() == y0
    card.selection.clear()
    assert card.translation_edit.y() == y0


def test_selection_change_does_not_walk_the_hierarchy(make_card):
    card = make_card(); card.controller.get_hierarchy_position = MagicMock()
    card.selection.select(card); card.selection.clear()
    card.controller.get_hierarchy_position.assert_not_called()


def test_delete_from_menu_still_confirms(make_card, monkeypatch):
    card = make_card(); pushed = MagicMock(return_value=True)
    monkeypatch.setattr(card, "push", pushed)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    card.perform_action(A.DELETE)
    pushed.assert_not_called()


def test_table_open_mark_follows_toggle(make_card):
    card = make_card(); card.show()
    card.perform_action(A.TOGGLE_TABLE)
    assert card.header.table_open_mark.isVisibleTo(card)
    assert card.header.more_button.menu().actions()  # menu intact
    card.perform_action(A.TOGGLE_TABLE)
    assert not card.header.table_open_mark.isVisibleTo(card)
```

```python
# tests/test_sentence_card_structure.py
import ast, pathlib

NEW = ["sentence_selection", "sentence_card_header", "sentence_card_menus",
       "sentence_actions", "sentence_menu"]


def test_sentence_card_did_not_grow():
    lines = pathlib.Path("oeapp/ui/sentence_card.py").read_text().count("\n")
    assert lines < 1285


def test_new_collaborators_keep_methods_short():
    for name in NEW:
        path = pathlib.Path(f"oeapp/ui/{name}.py")
        if not path.exists():
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert node.end_lineno - node.lineno + 1 <= 60, (name, node.name)
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_header_integration.py tests/test_sentence_card_structure.py -q` → `AttributeError: 'SentenceCard' object has no attribute 'header'` and `assert 1285 < 1285`.
- [ ] **Step 3: Rewrite the existing tests** listed under Files. In `test_typed_run.py` replace the three header tests with: pill and ⋯ menus open and dismiss keep the run (`card.header.mark_as_menu` / `card.header.more_menu` `aboutToShow`/`aboutToHide`), the highlight combo change keeps it, `card.perform_action(A.TOGGLE_TABLE)` keeps it; add `Save OE`/`Cancel Edit` do not start a new step on their own (`test_save_and_cancel_do_not_end_a_run_they_did_not_start`).
- [ ] **Step 4: Implement.** Build order in `build()`: header, OE edit, token table, translation edit, notes panel (each in a small `_build_*` method ≤ 60 lines). Pass `selection=` from `ProjectUI.load_section` (`SentenceCard(..., selection=self.selection)`). Connect `header.action_requested` to `perform_action`, `selection.changed` and `actions_changed` to `_sync_header`. Construct the controller once (delete the duplicate at L138). Controller edit-mode methods now only toggle `oe_text_edit.in_edit_mode` and emit the existing signals (the card pins/unpins from them). Move `_run_hierarchy_action`'s callable into `MarkAsMenuBuilder(self.sentence, self.controller, self._run_hierarchy_action, self._on_clear_heading_clicked)`.
- [ ] **Step 5: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_header_integration.py tests/test_sentence_card_structure.py tests/test_sentence_card_hierarchy.py tests/test_typed_run.py tests/test_change_failure.py tests/test_sentence_card.py tests/test_search.py -q` → pass (fix failing legacy assertions that reference removed labels or buttons by moving them to the header attributes; do not weaken them).
- [ ] **Step 6:** Update all remaining references: `rtk grep -n "add_note_button\|edit_oe_button\|save_oe_button\|cancel_edit_button\|toggle_paragraph_button\|add_sentence_button\|merge_button\|token_table_toggle_button\|paragraph_menu\|sentence_number_label" oeapp tests` must list only `header.`-qualified uses (the `delete_button` hits in `test_delete_project_dialog.py` are a different widget and stay).
- [ ] **Step 7:** `sentence_card.py` line count: `wc -l oeapp/ui/sentence_card.py` is below 1285 (target about 1050).
- [ ] **Step 8:** Gate G on all touched files.
- [ ] **Step 9: Small-screen check:** run `.venv/bin/python -m oeapp` (or the project's run skill), resize to 1280x720, select a card with a heading pill and a long Old English line; confirm the header row does not wrap or clip (selected: label, pill, highlight combo, Edit OE, Add Note, ⋯). Record the result in the commit body.
- [ ] **Step 10: Commit:** `refactor(ui): SentenceCard uses SentenceCardHeader; actions on the selected card`

---

## Task 10: Remove the Idiom highlight mode

**Files:**
- Modify: `oeapp/ui/highlighting.py` (delete `IdiomHighlighterCommand` L418-465; remove `4: IdiomHighlighterCommand` at L476)
- Modify: `tests/test_highlighting.py` (L13 import, L57, L171-200 Idiom command test)
- Modify: `tests/test_sentence_card.py` (L563-575: expected items)
- Modify: `oeapp/ui/sentence_card.py` (docstrings that list "Idioms")

**Interfaces:**
- Consumes: nothing new.
- Produces: `WholeSentenceHighlighter.HIGHLIGHTERS` with keys `0..3` only (`None`, `Part of Speech`, `Case`, `Number`). Idiom data, creation, annotation, the selected-idiom span (`color_name="idiom"`, `SingleInstanceHighlighter`, whose style is Plan 1's `HighlightStyle("constant", "SPAN_IDIOM_COLOR")`) are untouched. Plan 1 already removed `IDIOM_HIGHLIGHT_COLOR`; the Idiom mode command it left behind (`KIND = "accent"`) is what this task deletes. Highlighting mode is not persisted, so no migration.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_highlighting.py (replace the Idiom command test)
def test_idiom_is_not_a_highlighting_mode():
    from oeapp.ui import highlighting
    assert not hasattr(highlighting, "IdiomHighlighterCommand")
    assert [c.DESCRIPTIVE_NAME for c in
            highlighting.WholeSentenceHighlighter.HIGHLIGHTERS.values()] == [
        "None", "Part of Speech", "Case", "Number"]

# tests/test_sentence_card.py: expected_items = ["None", "Part of Speech", "Case", "Number"]
```

and add `test_selected_idiom_span_still_highlights` in `tests/test_highlighting.py` keeping the existing `span_highlighter.highlight(0, color_name="idiom")` assertion (L369-371) as the survivor.

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_highlighting.py tests/test_sentence_card.py -q -k "idiom or combo"` → `AssertionError` (class still present; items list has "Idiom").
- [ ] **Step 3: Implement** the deletion; fix imports; grep `rtk grep -n "Idiom" oeapp/ui/highlighting.py` to confirm only data/span references remain.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_highlighting.py tests/test_highlight_layers.py tests/test_sentence_card.py tests/test_typed_run.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `refactor(ui): remove the Idiom highlighting mode`

---

## Task 11: `Sentence` menu, Esc routing, ⌘↩, whole-window shortcut audit

**Files:**
- Create: `oeapp/ui/sentence_menu.py`
- Modify: `oeapp/ui/menus.py` (`MainMenu.build` L80-96: add `self.sentence_menu = SentenceMenu(self, self.main_window)` right after `EditMenu`)
- Modify: `oeapp/ui/main_window.py` (`on_escape_pressed` ~L539)
- Modify: `tests/test_menus.py` (L372-382 menu order now File, Edit, Sentence, View, Project, ...)
- Create: `tests/test_sentence_menu.py`

**Interfaces:**
- Consumes: `SentenceAction`, `SENTENCE_SHORTCUTS`, `SentenceSelection` (`main_window.project_ui.selection`), `SentenceCard.action_enabled/perform_action/actions_changed`.
- Produces: `class SentenceMenu`: `__init__(self, main_menu: MainMenu, main_window: MainWindow) -> None`; `sentence_menu: QMenu` (title `"&Sentence"`); `actions: dict[SentenceAction, QAction]`; `sync(self) -> None` (enabled state of each action = `current is not None and current.action_enabled(action)`; Toggle Token Table is checkable and tracks the card's table). It subscribes to `selection.changed` and to the current card's `actions_changed` (disconnecting from the previous valid card). Item order and texts: `Edit Old English`, `Save OE`, `Cancel Edit`, separator, `Add Note`, separator, `Add Sentence After`, `Add Sentence Before`, `Merge with Next`, `Toggle Token Table`, `Mark as…`, separator, `Delete Sentence`. Shortcuts from `SENTENCE_SHORTCUTS`; **Cancel Edit and Delete get no shortcut**; set `setMenuRole(NoRole)` on all. Each triggered action calls `selection.current.perform_action(action)`.
- `MainWindow.on_escape_pressed` order: active search → clear search and return; else if `selection.current` is in edit mode → `perform_action(CANCEL_EDIT)` and return; else existing token unhighlight and sidebar clear, then `selection.clear()`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentence_menu.py
from PySide6.QtGui import QAction, QShortcut
from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS, SentenceAction as A


def _menu(w):
    return w.main_menu.sentence_menu


def test_menu_sits_after_edit(loaded_window):
    titles = [a.text().replace("&", "") for a in loaded_window.menuBar().actions()]
    assert titles.index("Sentence") == titles.index("Edit") + 1


def test_no_selection_disables_everything(loaded_window):
    loaded_window.project_ui.selection.reset()
    assert all(not a.isEnabled() for a in _menu(loaded_window).actions.values())


def test_enabled_states_mirror_the_card(loaded_window):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui.selection.select(card)
    for action, qa in _menu(loaded_window).actions.items():
        assert qa.isEnabled() == card.action_enabled(action), action
    card.perform_action(A.EDIT_OE)
    assert _menu(loaded_window).actions[A.SAVE_OE].isEnabled()
    assert not _menu(loaded_window).actions[A.EDIT_OE].isEnabled()


def test_shortcuts_come_from_the_table(loaded_window):
    for action, key in SENTENCE_SHORTCUTS.items():
        qa = _menu(loaded_window).actions[action]
        assert qa.shortcut().toString(QKeySequence.PortableText) == (key or "")


def test_trigger_acts_on_selection(loaded_window, monkeypatch):
    card = loaded_window.sentence_cards[1]
    loaded_window.project_ui.selection.select(card)
    seen = []
    monkeypatch.setattr(card, "perform_action", seen.append)
    _menu(loaded_window).actions[A.ADD_AFTER].trigger()
    assert seen == [A.ADD_AFTER]


def test_token_table_action_is_checkable_and_tracks(loaded_window):
    card = loaded_window.sentence_cards[0]
    loaded_window.project_ui.selection.select(card)
    qa = _menu(loaded_window).actions[A.TOGGLE_TABLE]
    assert qa.isCheckable() and not qa.isChecked()
    card.perform_action(A.TOGGLE_TABLE)
    assert qa.isChecked()


def test_escape_cancels_edit_before_clearing(loaded_window):
    card = loaded_window.sentence_cards[0]
    sel = loaded_window.project_ui.selection
    card.perform_action(A.EDIT_OE)
    loaded_window.on_escape_pressed()
    assert not card.oe_text_edit.in_edit_mode
    assert sel.current is card  # still selected, no longer pinned
    loaded_window.on_escape_pressed()
    assert sel.current is None


def test_save_oe_menu_action_saves(loaded_window):
    card = loaded_window.sentence_cards[0]
    card.perform_action(A.EDIT_OE)
    _menu(loaded_window).actions[A.SAVE_OE].trigger()
    assert not card.oe_text_edit.in_edit_mode


def test_window_shortcuts_are_unambiguous(loaded_window):
    seen: dict[str, str] = {}
    for qa in loaded_window.findChildren(QAction):
        for ks in qa.shortcuts():
            if not ks.isEmpty():
                _unique(seen, ks.toString(), qa.text())
    for sc in loaded_window.findChildren(QShortcut):
        _unique(seen, sc.key().toString(), "QShortcut")


def _unique(seen, key, who):
    # Undo/Redo expose several alternates that legitimately repeat per action
    assert seen.setdefault(key, who) == who, (key, who, seen[key])
```

(Add `from PySide6.QtGui import QKeySequence`.)

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_sentence_menu.py -q` → `AttributeError: 'MainMenu' object has no attribute 'sentence_menu'`.
- [ ] **Step 3: Implement** `SentenceMenu` and the Esc ordering; register in `MainMenu.build`. Update `tests/test_menus.py` order assertion, and rewrite `tests/test_edit_menu.py:150-153` (the "View follows Edit" assertions) so the Sentence menu sits between Edit and View: `titles.index("Sentence") == titles.index("Edit") + 1` and `titles.index("View") == titles.index("Sentence") + 1`.
- [ ] **Step 4: Keyboard check:** with `loaded_window` shown and active, `QTest.keyClick(card.oe_text_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)` while editing triggers Save (add as `test_cmd_return_saves_while_editing`; if offscreen does not dispatch menu-bar shortcuts, keep the `shortcut()` equality test as the pin and note it).
- [ ] **Step 5: Run to pass:** `.venv/bin/pytest tests/test_sentence_menu.py tests/test_menus.py tests/test_main_window.py tests/test_edit_menu.py -q` → pass. Gate G.
- [ ] **Step 6: Commit:** `feat(ui): Sentence menu with shortcuts; Esc cancels edit, then clears selection`

---

## Task 12: Tab order across the selected header; verify what Tab reaches on macOS

**Files:**
- Modify: `oeapp/ui/sentence_card_header.py` (`_apply_tab_order`, called from `apply` and `mount_highlight`)
- Create: `tests/test_sentence_card_tab_order.py`
- Modify: `doc/source/architecture/adr_0027_sentence_card.rst` (one "Verified on macOS" sentence after D6)

**Interfaces:**
- Consumes: `SentenceCardHeader`.
- Produces: `SentenceCardHeader.tab_chain(self) -> list[QWidget]`: the visible, enabled, tab-focusable header widgets in walk order: pill, highlight-slot contents, then (`edit_oe_button`, `add_note_button`) or (`save_oe_button`, `cancel_edit_button`), then `more_button`. Header buttons set `Qt.FocusPolicy.StrongFocus` explicitly unless step 1 shows Fusion already provides it on macOS, in which case leave the default.

- [ ] **Step 1: Verify on macOS (manual, record the answer).** Launch the app on macOS. Open System Settings > Keyboard > "Keyboard navigation" (off, then on). For each setting, select a card and press Tab from the Old English box; write down which controls take focus (pill, Highlight, Edit OE, Add Note, ⋯, Save/Cancel). Also run once: `.venv/bin/python -c "from PySide6.QtWidgets import QApplication, QPushButton; a=QApplication([]); a.setStyle('Fusion'); print(QPushButton().focusPolicy())"` to see the Fusion default. Record both in the ADR sentence and in the commit body.
- [ ] **Step 2: Write the failing tests**

```python
# tests/test_sentence_card_tab_order.py
from PySide6.QtCore import Qt
from oeapp.ui.sentence_actions import SentenceAction as A


def _walk(card):
    h = card.header
    start = h.pill_button if h.pill_button.isVisibleTo(h) else h.more_button
    chain, w = [], start
    for _ in range(40):
        if w in chain:
            break
        if w.isVisibleTo(h) and w.isEnabled() and w.parentWidget() is not None \
                and h.isAncestorOf(w) and (w.focusPolicy() & Qt.FocusPolicy.TabFocus):
            chain.append(w)
        w = w.nextInFocusChain()
    return chain


def test_selected_header_tab_order(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1); card.show()
    card.selection.select(card)
    h = card.header
    assert h.tab_chain() == [h.pill_button, card.highlight_widget,
                             h.edit_oe_button, h.more_button]
    assert [w for w in _walk(card) if w in h.tab_chain()] == h.tab_chain()


def test_editing_header_tab_order(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1); card.show()
    card.perform_action(A.EDIT_OE)
    h = card.header
    assert h.tab_chain() == [h.pill_button, card.highlight_widget,
                             h.save_oe_button, h.cancel_edit_button, h.more_button]


def test_enabled_add_note_sits_between_edit_and_more(make_card):
    card = make_card(text="Se cyning cōm. Hē wæs gōd.", index=1); card.show()
    card.selection.select(card)
    card.oe_text_edit.selector.range_selection(0)
    h = card.header
    assert h.tab_chain().index(h.add_note_button) == h.tab_chain().index(h.edit_oe_button) + 1


def test_unselected_header_has_no_stops(make_card):
    card = make_card(); card.show()
    assert card.header.tab_chain() == []
```

- [ ] **Step 3: Run to fail:** `.venv/bin/pytest tests/test_sentence_card_tab_order.py -q` → `AttributeError: ... no attribute 'tab_chain'`.
- [ ] **Step 4: Implement** `tab_chain` and `_apply_tab_order` (`QWidget.setTabOrder` over `tab_chain()` plus the hidden remainder so hidden widgets never reorder visible ones).
- [ ] **Step 5: Run to pass:** `.venv/bin/pytest tests/test_sentence_card_tab_order.py -q` → pass. Gate G.
- [ ] **Step 6: Commit:** `feat(ui): header tab order and macOS tab verification`

---

## Task 13: Modern English plain when unselected, inset box when selected

**Files:**
- Modify: `oeapp/themes/default.qss` (rules `QTextEdit#translation-edit` and `QTextEdit#translation-edit[selected="true"]`)
- Modify: `oeapp/ui/sentence_card.py` (`build_translation_edit`: `setObjectName("translation-edit")`, accessible name; `_sync_header` also calls `set_style_property(self.translation_edit, "selected", "true" or None)` and the same on the card)
- Create: `tests/test_translation_box_style.py`

**Interfaces:**
- Consumes: `set_style_property` (Plan 1, `oeapp.ui.theming`), `apply_theme`, `DARK_PALETTE`/`LIGHT_PALETTE`, `Palette.divider`.
- Produces: QSS contract: both states use the **same padding** (`padding: 4px 8px`) and a 1px border, transparent unselected and `$divider` selected, so toggling never moves text or the caret. `translation_edit.property("selected")` is `"true"` exactly when `selection.is_selected(card)` and `None` otherwise (Plan 1's string convention).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_translation_box_style.py
import re

import pytest

from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme


def _rules(qss, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", qss)
    return m.group(1) if m else ""


def test_selected_property_tracks_selection(make_card):
    card = make_card(); card.show()
    assert card.translation_edit.objectName() == "translation-edit"
    assert card.translation_edit.property("selected") is None
    card.selection.select(card)
    assert card.translation_edit.property("selected") == "true"
    card.selection.clear()
    assert card.translation_edit.property("selected") is None


@pytest.mark.parametrize(("name", "palette"), [("dark", DARK_PALETTE), ("light", LIGHT_PALETTE)])
def test_both_states_share_padding_and_only_selected_shows_border(qapp, name, palette):
    apply_theme(name)
    qss = qapp.styleSheet()                      # the one application stylesheet Plan 1 renders
    plain = _rules(qss, "QTextEdit#translation-edit")
    boxed = _rules(qss, 'QTextEdit#translation-edit[selected="true"]')
    pad = re.search(r"padding:[^;]+;", plain)
    assert pad and pad.group(0) in boxed          # same padding in both states
    assert "transparent" in plain
    assert palette.divider in boxed


def test_selecting_paints_a_border_and_keeps_the_caret_position(make_card, qapp):
    apply_theme("dark")
    card = make_card(); card.resize(700, 500); card.show()
    edit = card.translation_edit
    card.set_translation_text("x"); caret = edit.cursorRect().topLeft()   # set_translation_text does not push a command
    plain = edit.grab().toImage().pixelColor(0, edit.height() // 2)
    card.selection.select(card)
    assert edit.grab().toImage().pixelColor(0, edit.height() // 2) != plain
    assert edit.cursorRect().topLeft() == caret


def test_no_inline_stylesheet_on_the_editor(make_card):
    assert make_card().translation_edit.styleSheet() == ""
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_translation_box_style.py -q` → `AssertionError` (object name empty).
- [ ] **Step 3: Implement** the QSS rules and the property sync (`set_style_property` only when the value changed).
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_translation_box_style.py tests/test_theming.py tests/test_sentence_card_header_integration.py -q` → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): inset Modern English box on the selected card`

---

## Task 14: Notes become footnotes

**Files:**
- Modify: `oeapp/ui/notes_panel.py` (`NOTE_STYLE` L~105 and `empty_state` L146-157 removed; `note_line` L159; `build_note` L366; `update_notes` L196)
- Modify: `oeapp/themes/default.qss` (`QLabel[role="footnote"]`: `$muted` text, small; no separate divider widget)
- Modify: `oeapp/ui/sentence_card.py` (`build_notes_panel` no longer returns a "Notes:" label)
- Modify: `tests/test_notes_panel.py`
- Create: none (extend `tests/test_notes_panel.py`)

**Interfaces:**
- Consumes: `set_style_property` (Plan 1), `Palette.muted` via the `$muted` template token. Plan 1 Task 16 already moved `NOTE_STYLE` and the empty-state label's inline sheet to a `QLabel[role="note"]` rule; this task deletes that label and constant, so also delete the now-unused `QLabel[role="note"]` rule only if Plan 1 added it for `notes_panel.py` alone (`rtk grep -n 'role="note"' oeapp` first; `token_details_sidebar.py` also uses it).
- Produces: `NotesPanel.build_note(note_number: int, note: Note) -> str` returns `f'<sup>{n}</sup> <i>"{tokens}"</i> - {body}'` (without tokens: `f"<sup>{n}</sup> {body}"`); **the note body stays the exact suffix of the string** because `highlight_search` splits the prefix by `len(original) - len(body)`. An empty panel is hidden (`isHidden()`); a panel with notes is shown. Each label carries `role="footnote"` (set with `set_style_property`). Superscript markers in the Old English text (`OldEnglishTextEdit.render_superscripts`) are unchanged. Add Note, edit (double-click), delete, click-to-highlight-covered-tokens, search highlighting are unchanged.

- [ ] **Step 1: Write the failing tests**

```python
# in tests/test_notes_panel.py
def test_build_note_is_a_footnote_with_body_as_suffix(make_card_with_notes):
    panel = make_card_with_notes().notes_panel
    note = panel.sentence.sorted_notes[0]
    text = panel.build_note(1, note)
    assert text.startswith("<sup>1</sup> ")
    assert text.endswith(note.note_text_md)


def test_empty_panel_is_hidden_and_no_empty_state_text(make_card):
    card = make_card(); card.show()
    assert card.notes_panel.isHidden()
    from PySide6.QtWidgets import QLabel
    assert not [l for l in card.findChildren(QLabel)
                if l.text() in ("(No notes yet)", "Notes:")]


def test_footnote_labels_use_the_variant_and_no_inline_style(make_card_with_notes):
    card = make_card_with_notes(); card.show()
    assert not card.notes_panel.isHidden()
    for label in card.notes_panel.note_labels:
        assert label.property("role") == "footnote"
        assert label.styleSheet() == ""


def test_search_highlight_leaves_the_sup_tags_alone(make_card_with_notes):
    panel = make_card_with_notes().notes_panel
    assert panel.highlight_search("sup") == 0          # "sup" occurs only inside the tag
    assert "<sup>1</sup>" in panel.note_labels[0].text()
    body_word = panel.sentence.sorted_notes[0].note_text_md.split()[0]
    assert panel.highlight_search(body_word) >= 1       # a body match is still marked
    assert "<sup>1</sup>" in panel.note_labels[0].text()
```

`make_card_with_notes` (conftest): `make_card` plus two `Note` rows on the first sentence using the existing helper pattern in `tests/test_notes_panel.py` L60-80 (reuse that code).

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_notes_panel.py -q` → `AssertionError` on `startswith("<sup>1</sup> ")`.
- [ ] **Step 3: Implement.** In `update_notes` call `self.setVisible(bool(notes_list))` (hide before building when empty). Keep `note_labels`, `matching_labels`, `_mark_parts`, `highlight_search` signatures. Update any legacy assertion on the old `"1. "` prefix by asserting the new prefix.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_notes_panel.py tests/test_search.py tests/test_note_dialog.py -q` (omit files that do not exist) → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): notes render as footnotes under the card`

---

## Task 15: Spike: DOE diacritics at 23 px with a 30 px fixed line

**Files:**
- Create: `tests/test_oe_line_height.py`

**Interfaces:**
- Consumes: `assets/DOE.ttf` (registered by Plan 1; the test registers it itself so it does not depend on app startup), `QTextBlockFormat.setLineHeight`.
- Produces: a recorded go/no-go for Task 16 and a reusable helper `_render_height(px, fixed)` inside the test file. Pinned numbers: prose px 23, fixed line `round(1.3 * 23) == 30`; verse px 21, natural line height 27 (`QFontMetrics.lineSpacing()`).

- [ ] **Step 1: Write the test (this is the spike)**

```python
# tests/test_oe_line_height.py
import pathlib
import pytest
from PySide6.QtGui import (QFont, QFontDatabase, QFontMetrics, QTextBlockFormat,
                           QTextCursor, QTextDocument)

SAMPLE = "ǣ ǽ ā ē ī ō ū ȳ ġ ċ ƿ þ ð æ Ā Ǣ Ġ Ċ Ƿ Þ Ð Æ ġǣ ċā"


@pytest.fixture(scope="module")
def doe(qapp):
    fid = QFontDatabase.addApplicationFont(str(pathlib.Path("assets/DOE.ttf")))
    assert fid != -1
    return QFontDatabase.applicationFontFamilies(fid)[0]


def _font(family, px):
    f = QFont(family); f.setPixelSize(px); return f


def test_prose_fixed_line_is_30px_pitch():
    assert round(1.3 * 23) == 30


def test_verse_natural_pitch_is_27px(doe):
    assert QFontMetrics(_font(doe, 21)).lineSpacing() == 27


def test_diacritics_fit_inside_a_30px_line_at_23px(doe):
    fm = QFontMetrics(_font(doe, 23))
    tallest = max(fm.tightBoundingRect(ch).height() for ch in SAMPLE if ch != " ")
    assert tallest <= 30
    assert fm.ascent() + fm.descent() <= 30  # natural box already fits the pitch


def test_two_line_document_height_is_two_fixed_lines(doe):
    doc = QTextDocument(); doc.setDefaultFont(_font(doe, 23))
    doc.setPlainText("ǣ\nġ")
    cur = QTextCursor(doc); cur.select(QTextCursor.SelectionType.Document)
    fmt = QTextBlockFormat()
    fmt.setLineHeight(30, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
    cur.mergeBlockFormat(fmt)
    assert round(doc.size().height()) == 60
```

- [ ] **Step 2: Run:** `.venv/bin/pytest tests/test_oe_line_height.py -q`. Expected on a correct DOE: pass. **If `test_verse_natural_pitch_is_27px` or the clipping test fails, stop**: record the measured values, raise the fixed-line choice with the owner before Task 16 (the ADR pins 30 px and 27 px; a mismatch is an ADR 0026 D5 correction, not a plan decision).
- [ ] **Step 3: Eyeball check:** render `SAMPLE` in a throwaway `QTextEdit` at 23 px with `setLineHeight(30, FixedHeight)` over two lines and look for clipped macrons or dots above capitals; note the result in the commit body.
- [ ] **Step 4: Commit:** `test: DOE 23px/30px line-height spike`

---

## Task 16: Old English line height on the card

**Files:**
- Modify: `oeapp/ui/oe_text_edit.py` (add `set_typography`; call `_apply_line_height` at the end of `render_readonly_text` ~L933-984 **before** `resize_to_fit_text`, in `render_editable_text` ~L923, and in `restore_original_text` ~L895)
- Modify: `oeapp/ui/sentence_card.py` (`build_oe_text_edit`: call `set_typography` with the sentence's prose/verse values)
- Create: `tests/test_oe_card_typography.py`

**Interfaces:**
- Consumes: DOE family (Plan 1 `FONTS`), spike result (Task 15).
- Produces: `OldEnglishTextEdit.set_typography(self, px: int, *, line_height_px: int | None) -> None` (sets the font pixel size; stores the fixed line height or `None` for natural); module constants `OE_PROSE_PX: Final = 23`, `OE_VERSE_PX: Final = 21`, `OE_LINE_HEIGHT_FACTOR: Final = 1.3` (reuse Plan 1's constants if it already named them). Prose cards: `px=23`, `line_height_px=round(1.3*23)==30`. Verse cards: `px=21`, `line_height_px=None` (DOE natural 27). The full translation window keeps 29 px (ADR 0030, untouched). `QTextBlockFormat` is re-applied after every re-render because `clear()`/`setPlainText` reset block formats.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_oe_card_typography.py
from PySide6.QtGui import QTextBlockFormat, QTextCursor


def _block_fmt(edit):
    cur = QTextCursor(edit.document().begin())
    return cur.blockFormat()


def test_prose_card_uses_23px_with_fixed_30px_lines(make_card):
    edit = make_card().oe_text_edit
    assert edit.font().pixelSize() == 23
    fmt = _block_fmt(edit)
    assert fmt.lineHeight() == 30
    assert fmt.lineHeightType() == QTextBlockFormat.LineHeightTypes.FixedHeight.value


def test_line_height_survives_rerender_and_edit_cycle(make_card):
    card = make_card(); edit = card.oe_text_edit
    edit.render_readonly_text()
    assert _block_fmt(edit).lineHeight() == 30
    card.enter_edit_mode()
    assert _block_fmt(edit).lineHeight() == 30
    card._on_cancel_edit_clicked()
    assert _block_fmt(edit).lineHeight() == 30


def test_verse_card_uses_21px_and_natural_height(make_verse_card):
    edit = make_verse_card().oe_text_edit
    assert edit.font().pixelSize() == 21
    assert _block_fmt(edit).lineHeightType() != QTextBlockFormat.LineHeightTypes.FixedHeight.value
```

`make_verse_card` (conftest): builds a card whose sentence has `verse_line_start=1, verse_line_end=5` (pattern in `tests/test_sentence.py:217-230`).

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_oe_card_typography.py -q` → `AssertionError: assert 18 == 23` (or the Anvers px size).
- [ ] **Step 3: Implement** `set_typography` and the re-apply points. Keep `resize_to_fit_text` after the line-height merge.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_oe_card_typography.py tests/test_sentence_card.py tests/test_oe_text_edit.py -q` (omit missing files) → pass. Gate G.
- [ ] **Step 5: Commit:** `feat(ui): Old English line height per ADR 0026 D5`
- [ ] **Step 6: Small-screen check** at 1280x720: a three-line prose sentence and a verse stanza; no clipped diacritics, card height sensible.

---

## Task 17: Pin ADR 0027 D9 and the `flash_added` consequence on top of Plan 1's card rules

Plan 1 Task 18 already moved `flash_added` and `_apply_verse_background_style` to the dynamic properties `flash` and `verse`, styled by the application template (`$toolbar` for verse, `$accent_tint` for flash, verse rule before flash rule, `WA_StyledBackground` on every card), and deleted `refresh_theme` (Task 22 there). This task adds no product code unless a test below fails; it pins what ADR 0027 D9 and Consequences require after this plan's header work (the card layout changed under it). Do not add `card_verse`/`card_flash` palette fields; the colors are Plan 1's.

**Files:**
- Create: `tests/test_card_background_style.py`
- Modify: `oeapp/themes/default.qss` and `oeapp/ui/sentence_card.py` only if a test fails

**Interfaces:**
- Consumes: `apply_theme`, `DARK_PALETTE`, `LIGHT_PALETTE`, `set_style_property` (Plan 1); `make_card`, `make_verse_card` (this plan's conftest fixtures).
- Produces: nothing new. Contract pinned: `SentenceCard.flash_added()` sets `flash="true"` and the 550 ms timer clears it to `None`; `verse` is `"true"` exactly for `sentence.is_verse`; no `QSettings` read or `setStyleSheet` in `sentence_card.py`.

- [ ] **Step 1: Write the tests**

```python
# tests/test_card_background_style.py
import inspect

import oeapp.ui.sentence_card as module
from PySide6.QtGui import QColor
from oeapp.ui.theming import DARK_PALETTE, LIGHT_PALETTE, apply_theme


def _px(card):
    return card.grab().toImage().pixelColor(card.width() - 40, 4)   # right of the header controls, off the rounded corner


def test_flash_is_a_property_not_an_inline_style(make_card, qtbot):
    card = make_card(); card.show()
    card.flash_added()
    assert card.property("flash") == "true" and card.styleSheet() == ""
    card.flash_added(); card.flash_added()                      # repeated calls are safe
    qtbot.waitUntil(lambda: card.property("flash") is None, timeout=2000)


def test_card_module_reads_no_theme_setting_and_sets_no_stylesheet():
    src = inspect.getsource(module)
    assert "QSettings" not in src and "setStyleSheet" not in src
    assert "_apply_verse_background_style" not in src and "THEME_DARK_LIGHTNESS" not in src


def test_verse_property(make_card, make_verse_card):
    assert make_verse_card().property("verse") == "true"
    assert make_card().property("verse") is None


def test_verse_background_is_a_theme_color_that_follows_the_theme(make_verse_card, qapp):
    apply_theme("dark")
    card = make_verse_card(); card.resize(400, 200); card.show()
    assert _px(card) == QColor(DARK_PALETTE.toolbar)
    apply_theme("light")
    assert _px(card) == QColor(LIGHT_PALETTE.toolbar)         # no per-card restyle call


def test_flash_wins_over_verse_and_restores(make_verse_card, qapp, qtbot):
    apply_theme("dark")
    card = make_verse_card(); card.resize(400, 200); card.show()
    verse = _px(card)
    card.flash_added()
    assert _px(card) != verse
    qtbot.waitUntil(lambda: _px(card) == verse, timeout=2000)
```

- [ ] **Step 2: Run:** `.venv/bin/pytest tests/test_card_background_style.py -q`. Expected: pass at once if Plan 1 Task 18 landed as written; any failure names the missing piece (most likely `WA_StyledBackground`, the rule order, or a stale `flash_added` test in `tests/test_sentence_card.py` that Plan 1 should already have replaced: delete it there if still present).
- [ ] **Step 3: Fix** only what failed, in `default.qss` or `sentence_card.py`.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_card_background_style.py tests/test_sentence_card.py tests/test_main_window.py tests/test_theming.py -q`. Gate G.
- [ ] **Step 5: Commit:** `test(ui): pin verse background and flash on the application stylesheet (ADR 0027 D9)`

---

## Task 18: In-app help, ADR note, glossary

**Files:**
- Modify: `oeapp/help/topics/start-here.md`, `notes-guide.md` (L17 "left of Edit OE", L95), `idioms-guide.md` (L8 and any highlight-mode mention), `annotation-guide.md`, `keybindings.md` (new "Sentence" section; Export row becomes Ctrl+Shift+E, Edit Old English Ctrl+E), `headings.md` (the **Mark as ...** button becomes the pill; L3, L45, L47), `full-translation-window.md` (jump-to-sentence now selects the card), `remembered-annotations.md` (only if it names header buttons; the grep found none, so confirm and leave unchanged)
- Modify: `doc/source/architecture/adr_0027_sentence_card.rst` (add "Implementation notes": Edit OE is ⌘E and DOCX Export is ⌘⇧E; Esc routing; Merge and Delete keep ending a Typed Run; legacy highlight combo mounted in `highlight_slot` until ADR 0028; Delete danger-color spike outcome; reference label formats; labels removed; verse background via QSS)
- Modify: `CONTEXT.md` (add **Selected Sentence** and **Structure Pill**; note `git status` showed CONTEXT.md already modified at plan time, so commit the user's pending edit first or ask before staging)
- Create: `tests/test_help_sentence_card.py`

**Interfaces:**
- Consumes: final UI labels from Tasks 1-17.
- Produces: help text matching the UI. Required content: selected-card actions and the pill; the Sentence menu and every shortcut in `SENTENCE_SHORTCUTS`; `Esc` cancels an Old English edit; notes are footnotes with superscript markers; no Idiom highlight mode (idioms still created with Cmd/Ctrl-click and shown italic).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_help_sentence_card.py
import pathlib
from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS

TOPICS = pathlib.Path("oeapp/help/topics")


def _read(name):
    return (TOPICS / f"{name}.md").read_text()


def test_keybindings_lists_every_sentence_shortcut():
    text = _read("keybindings")
    assert "## Sentence" in text
    for key in (k for k in SENTENCE_SHORTCUTS.values() if k):
        assert key.replace("Return", "Enter") in text or key in text, key
    assert "Export to DOCX | **Ctrl+Shift+E**" in text


def test_notes_guide_describes_footnotes_not_the_old_button_position():
    text = _read("notes-guide")
    assert "footnote" in text.lower()
    assert 'to the left of the "Edit OE" button' not in text


def test_idioms_guide_has_no_idiom_highlight_mode():
    text = _read("idioms-guide").lower()
    assert "idiom highlight" not in text
    assert "highlighting mode" not in text


def test_headings_guide_names_the_pill():
    assert "pill" in _read("headings").lower()
```

- [ ] **Step 2: Run to fail:** `.venv/bin/pytest tests/test_help_sentence_card.py -q` → `AssertionError: assert '## Sentence' in ...`.
- [ ] **Step 3: Write the help edits** (plain language for students; shortcuts shown as Cmd on macOS and Ctrl elsewhere, matching the existing tables). Add ADR implementation notes and the two glossary terms.
- [ ] **Step 4: Run to pass:** `.venv/bin/pytest tests/test_help_sentence_card.py tests/test_help_center_dialog.py tests/test_help_paths.py -q` → pass. Build the docs: `source .venv/bin/activate && make -C doc html` (or the project's Sphinx target) and confirm the ADR still builds.
- [ ] **Step 5: Commit:** `docs: help topics, ADR 0027 implementation notes, glossary for the sentence card`

---

## Task 19: Rebuild the macOS help bundle (last)

**Files:**
- Modify (generated): `oeapp/help/assets/*` (HTML, `.qch`, `.qhc`), `oeapp/help/macos/AengliscToolkit.help/**`, `graphify-out/**`

**Interfaces:**
- Consumes: the markdown topics from Task 18.
- Produces: regenerated QtHelp assets and the Apple Help Book matching the topics.

- [ ] **Step 1: Rebuild:** `.venv/bin/python scripts/build_help.py && .venv/bin/python scripts/build_macos_helpbook.py` (the second reads the HTML the first writes; add `--skip-index` only if `hiutil` is unavailable and say so in the commit body).
- [ ] **Step 2: Verify:** `.venv/bin/pytest tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py tests/test_help_paths.py tests/test_help_sentence_card.py -q` → pass; `git status --short oeapp/help` shows only regenerated files; spot-check `oeapp/help/macos/AengliscToolkit.help/Contents/Resources/en.lproj/keybindings.html` for the Sentence section.
- [ ] **Step 3: Full suite and gate:** `.venv/bin/pytest -q`, `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, `make napoleon-gate`; report pre-existing failures separately. Run `graphify update .`.
- [ ] **Step 4: Commit:** `git add oeapp/help graphify-out && git commit -m "docs: rebuild help bundle for the sentence card redesign"`

---

## Self-Review

**Spec coverage (ADR 0027).** D1 header and reference formats: Task 8 (`reference_text`). D2 pill, precedence, gating, "Mark as" only when selected, hidden unselected without role: Tasks 6, 9. D3 selection: Tasks 2, 3, 4 (click/focus, token/idiom, Esc, popup/dialog/dock ignored, pin, token deselect, `focus`/`unfocus` deleted, FTW call). D4 selected actions, Add Note tooltip, edit swap, Typed Run: Tasks 8, 9, 4, Global Constraints. D5 ⋯ menu order, checkable table + mark, divider, Delete last, confirmation kept: Tasks 7, 9. D6 Sentence menu, shortcuts with collision audit, Esc, Tab order and macOS verification: Tasks 1, 11, 12. D7 Modern English plain/inset, first-click, footnotes: Tasks 13, 4, 14. D8 Idiom mode removed: Task 10. D9 verse theme color, line heights (23/30, verse 27), spike: Tasks 17, 15, 16. D10 extraction and limits: Tasks 2, 6-9 and the structure test. Consequences: `flash_added` property (17), header-test rewrite (9), help and bundle (18, 19), ADR unchanged schema (no migration).

**Step scan.** Every task has failing test, run-to-fail with expected output, implement, run-to-pass, commit. Tasks 15 (spike, passes on first run by design) and 12 step 1 / 7 step 1 (manual spikes) are the only steps without a red phase and say why. No step says "add appropriate handling" or "similar to Task N".

**Type consistency.** `SentenceAction`/`SENTENCE_SHORTCUTS` (Task 1) are used unchanged in Tasks 5, 7, 8, 11, 12, 18. `SentenceSelection` methods `select/clear/pin/unpin/reset/current/is_selected/changed` (Task 2) match Tasks 3, 4, 9, 11. `SentenceCardHeader.apply(...)` keywords (Task 8) match Task 9's `_sync_header` and Task 12. `action_enabled/perform_action/actions_changed` (Task 5) match Tasks 9, 11. `MarkAsMenuBuilder.populate -> bool` and `MoreMenuBuilder.sync(enabled, *, table_open)` match Tasks 8, 9. `ProjectUI.get_selected_sentence_card` kept for `ActionService` and `SearchController`. Plan 1 names flagged for confirmation: `render_stylesheet`, `theming.DARK/LIGHT`, `Palette` fields, `variant` values.

**Review Focus.** All five are named with pinning tests in Tasks 1-4, 5, 9, 11 (checked against the task bodies above).

**Proportion.** Code appears only as test assertions, signatures, and pinned values; algorithms are described, not written. Remaining judgment calls (Edit OE at ⌘E with DOCX Export moved to ⌘⇧E, Merge/Delete still ending a Typed Run, legacy combo mounted in the slot, removed field labels, "Line 3" for a one-line stanza, verse background through QSS rather than the theme mixin) are listed in the ADR note of Task 18 so the owner can reverse any of them.

## Review log

- Intro: dependency paragraph rewritten to use plan 1's real interfaces (`theme()`, `Theme.changed`, `ThemedWidgetMixin`, Palette fields).
- Task 4: label styling uses plan 1's `role` property, not the non-existent `variant="footnote"`/`variant="mark"`.
- Task 8, 9, 10: signature and import fixes against current `sentence_card.py` / `sentence_card_controller.py`; `SentenceSelection` pinning and `highlight_slot` naming made consistent with plan 3.
- Task 13, 14: shortcut audit (Ctrl+E is DOCX export; Esc is a global QShortcut) applied; tests made to fail first.
- Task 17: help topic and `graphify update .` step added per AGENTS.md.
