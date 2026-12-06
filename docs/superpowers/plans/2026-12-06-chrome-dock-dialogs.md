# Chrome, Details Dock and Dialogs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One 56 px toolbar (breadcrumb navigation, search with inline scope, Full translation), a restyled details dock with an Edit annotation button, a restructured scrolling Annotate dialog, and a restyled Open Project dialog, with no loss of any current jump, scope, shortcut or field.

**Architecture:** Three new single-purpose UI collaborators replace string- and combo-based state: `SearchScope` (enum), `SectionNavigator` (QObject owning chapter/section state and stepping), `BreadcrumbBar` / `SearchField` / `MainToolbar` (views of them). `ProjectUI` and `SearchController` read the navigator and the enum instead of combos and strings. The details sidebar keeps its per-POS renderers and gains a header, an action row and a shared `TokenActionMenu` (also used by the right-click menu). The root definition becomes a `WrappedLineEdit` (QPlainTextEdit that stays one string). Colors, radii and button looks come only from Plan 1's single stylesheet (`variant` property, `oeapp/themes/default.qss` rules) and `theme().current()`; this plan adds no `setStyleSheet` call.

**Tech Stack:** Python, PySide6 6.12 (offscreen tests), pytest-qt, SQLAlchemy fixtures. No new dependency. No schema change, so no Alembic migration.

**Spec:** `doc/source/architecture/adr_0029_chrome_dock_dialogs.rst` (Accepted). Builds on ADRs 0018, 0019, 0021, 0022, 0026, 0027.

**Dependencies:** Plan 1 (visual system) and Plan 2 (sentence card) are merged first; Plan 3 may run in parallel. Plan 1 supplies `oeapp.ui.theming.Palette`, `theme()` (with `Theme.current() -> Palette`, there is no `.palette` property), `Theme.changed`, `oeapp.ui.mixins.ThemedWidgetMixin`, the `variant` QSS property (`primary|secondary|danger-text`) and fonts DOE/Inter. Plan 2 supplies `SentenceSelection`, `SentenceCardHeader` and a Sentence menu. Plan 5 reuses the details widget for the full translation dock (this plan leaves it reusable).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd`, never bare `cd`; `source .venv/bin/activate` before Python work. Run Qt tests with `QT_QPA_PLATFORM=offscreen ... -p no:cacheprovider`.
- **Gate G** (run before every commit, on the files the task touched): `.venv/bin/ruff check <files> && .venv/bin/ruff format --check <files> && .venv/bin/mypy <files> && make napoleon-gate`. Fix all reports; list pre-existing failures separately.
- Docstring contract (AGENTS.md): class docstrings carry the contract and constructor `Args:`; function docstrings have a description plus only applicable `Side Effects:` / `Args:` / `Keyword Args:` / `Raises:` / `Returns:`; Napoleon `#:` comments on class attributes, `__init__` instance attributes and module globals. Methods and functions <= 60 lines.
- Single-responsibility collaborators, constructor injection, thin facades. UI in `oeapp.ui`; dialogs in `oeapp.ui.dialogs`; data classes in `oeapp.models` (tuples and enums below are not data models). Fat ORM `list` rule: use `builtins.list[...]` inside ORM classes (none are touched).
- **No `setStyleSheet` in any module this plan creates or edits** (ADR 0026 D3). Looks come from `QPushButton[variant=...]`, `objectName` rules added to `oeapp/themes/default.qss` with Plan 1's placeholder syntax, and `theme().current()` (a `Palette` of hex-string fields; wrap in `QColor`) in `paintEvent`. Existing calls Plan 1 left in touched files are not extended.
- Small screens (user memory): size from `availableGeometry` (`ScreenFit`); verify at 1280x720; users are on macOS (Qt `Ctrl` is Command).
- No schema change, no Alembic migration. In-app help (`oeapp/help/topics/*.md`) is updated in the task that changes behavior, and the macOS help bundle is rebuilt in the **last** task only.
- `graphify update .` after each task that edits code. Commit with explicit `git add <paths>`; never `git add -A` (unrelated `graphify-out/` and `.dc.html` files exist). Branch `feat/chrome-dock-dialogs`, created in T0. Plan approval authorises these commits, not a push or PR.
- Do not weaken, delete or skip an existing test; rewriting a test against a new interface is allowed only where the ADR says so (combo tests) or the widget type changes. Every task commit leaves the full suite green.
- New modules must not call `get_runtime_session` or `app_context.session` (`tests/test_runtime_session_freeze.py` allowlist); the navigator takes ORM objects and keeps ids and titles only. That test asserts `found == ALLOWLIST` exactly, so removing `ProjectUI.update_sections_for_chapter` (T5) requires deleting its allowlist entry in the same commit.
- `tests/test_models_never_commit.py::test_every_ui_unit_of_work_test_module_is_classified` fails for any new `tests/test_*.py` that uses `db_session` (directly or through a fixture) and imports `oeapp.commands`, `oeapp.services` or `oeapp.ui.dialogs`; add such a module to `UOW_GUARDED_MODULES` in `tests/conftest.py` in the task that creates it (Gate G includes running that test).
- `models/project.py` keeps its `scope: str` contract ("OE Text", "ModE text", "Notes", "All"); the enum converts at the controller boundary with `scope.label`.

## Review Focus

Inputs the ADR implies but no happy-path test exercises. Each has a pinning test in the named task.

1. **Shift+Enter in the search box** must step back once and must not also fire `returnPressed` (Enter's focus-current-match), including keypad Enter with Shift, and must do nothing with no results (T7).
2. **Navigator edges:** an empty chapter between two chapters, a one-section project, a project with zero chapters, and stepping at the first/last section (no wrap, no signal, Go actions and arrows disabled) (T3, T4, T6).
3. **Root definition keys:** Return and keypad Enter apply exactly once (no newline, no double fire with the `Enter` QShortcut); pasted CRLF, blank lines and U+2028 collapse to single spaces, also on `setPlainText`; Tab leaves the field (T12).
4. **Edit annotation on a stale selection:** the sidebar still shows a token or idiom whose section was unloaded, and an idiom shown (the ⋯ menu has no single token): no crash, a status message, ⋯ disabled for idioms (T11).
5. **Stale navigator snapshot:** after a structure change (split, merge, append) `reload` rebuilds the lists, so Next Section follows the new sections and the breadcrumb shows new titles (T5).

## File Structure

- Create `oeapp/ui/search_scope.py`, `oeapp/ui/section_navigator.py`, `oeapp/ui/breadcrumb_bar.py`, `oeapp/ui/search_field.py`, `oeapp/ui/main_toolbar.py`, `oeapp/ui/token_actions.py`, `oeapp/ui/wrapped_line_edit.py`.
- Modify `oeapp/ui/main_window.py`, `project_workspace.py`, `search_controller.py`, `sentence_card.py`, `menus.py`, `dock_title_bar.py`, `token_details_sidebar.py`, `oe_text_edit.py`, `screen_fit.py`, `annotation_form_state.py`, `dialogs/annotation_modal.py`, `dialogs/pos_form_system.py`, `dialogs/open_project.py`, `oeapp/themes/default.qss`.
- Not modified: `dialogs/project_list_panel.py` (shared), `models/*`, `full_translation_window.py` (the ADR lists it as a root-definition reader; it is not, see T12), `shortcuts.py` except the T7 docstring list.
- Tests: rewrite navigation use in `tests/test_search.py`, `test_undo_navigation.py`, `test_highlight_layers.py`, `test_highlighting.py`, `test_annotation_modal.py`, `test_remembered_annotations.py`; extend `test_dock_title_bar.py`, `test_token_details_sidebar.py`, `test_open_project_dialog.py`, `test_annotation_propagation.py`; create `test_search_scope.py`, `test_section_navigator.py`, `test_breadcrumb_bar.py`, `test_search_field.py`, `test_main_toolbar.py`, `test_go_menu.py`, `test_token_actions.py`, `test_wrapped_line_edit.py`, `test_screen_fit_dialog.py`, `test_chrome_guards.py`.
- Docs: `oeapp/help/topics/{start-here,search-guide,keybindings,annotation-guide,idioms-guide}.md`, `doc/source/changelog.rst`, ADR 0029 notes, `CONTEXT.md`, regenerated help assets and macOS bundle.

---

### Task 0: Branch, preflight, baseline (no test edits)

- [ ] **Step 1: Branch and baseline.** `git switch -c feat/chrome-dock-dialogs && QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider 2>&1 | tail -3`. Expected: all pass; record counts for T17.
- [ ] **Step 2: Verify Plans 1 and 2 landed.** `.venv/bin/python -c "from oeapp.ui.theming import Palette, theme, apply_theme; from oeapp.ui.mixins import ThemedWidgetMixin"`; `grep -n 'variant' oeapp/themes/default.qss`; `grep -rn "SentenceSelection" oeapp/ui | head -1`. Expected: imports succeed, grep hits. If any fails, **stop** and report; do not stub them. Read the top of `oeapp/themes/default.qss` to learn the placeholder syntax and the `Palette` field names (`divider`, `chip`, `accent`, `danger` are assumed; use the real names).
- [ ] **Step 3: Record what Plan 1 left.** `grep -c setStyleSheet oeapp/ui/{main_window,token_details_sidebar,dock_title_bar,dialogs/annotation_modal}.py` into the T17 report. The end states below do not depend on the count.

---

### Task 1: `SearchScope` enum

**Files:** Create `oeapp/ui/search_scope.py`, `tests/test_search_scope.py`.

**Interfaces:**
- Produces: `class SearchScope(Enum)` with members `OE_TEXT = "OE Text"`, `MODERN_ENGLISH_TEXT = "ModE text"`, `NOTES = "Notes"`, `ALL = "All"`; properties `label -> str`, `includes_old_english -> bool` (OE_TEXT, NOTES, ALL), `includes_modern_english -> bool` (MODERN_ENGLISH_TEXT, ALL); `@classmethod from_label(cls, label: str) -> SearchScope` (raises `ValueError`).

- [ ] **Step 1: Failing tests**

```python
def test_labels_match_the_historical_strings():
    assert [s.label for s in SearchScope] == ["OE Text", "ModE text", "Notes", "All"]
def test_from_label_round_trips_and_rejects_unknown():
    assert all(SearchScope.from_label(s.label) is s for s in SearchScope)
    with pytest.raises(ValueError): SearchScope.from_label("oe text")
def test_includes_flags_match_old_membership_checks():
    assert [s for s in SearchScope if s.includes_old_english] == [OE_TEXT, NOTES, ALL]
    assert [s for s in SearchScope if s.includes_modern_english] == [MODERN_ENGLISH_TEXT, ALL]
```

- [ ] **Step 2: Run to fail.** `... pytest tests/test_search_scope.py -q`. Expected: `ModuleNotFoundError: No module named 'oeapp.ui.search_scope'`.
- [ ] **Step 3: Implement** the enum exactly as above (value is the label; docstrings and `#:` per contract).
- [ ] **Step 4: Run to pass.** Expected: 3 passed.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/search_scope.py tests/test_search_scope.py && git commit -m "feat(search): SearchScope enum (ADR 0029 D3)"`

---

### Task 2: Replace the six scope reads (combo still the widget)

**Files:** Modify `oeapp/ui/main_window.py` (474-504, 765), `search_controller.py` (23-36, 109-162, 278, 384-403, 518-560, 583), `sentence_card.py` (333-342, 369-410), `project_workspace.py` (112, 627); tests `test_search.py` (`_search` helper ~765, `_make_current` ~775, line 780, 1058, 1275, 1309, 1371, 1395 and every `setCurrentText`), `test_highlight_layers.py` (375, 445, 460, 517), `test_highlighting.py` (434, 438).

**Interfaces:**
- Consumes: `SearchScope`.
- Produces: `MainWindow.search_scope -> SearchScope` (property); `MainWindow.set_search_scope(scope: SearchScope) -> None`; `normalized_oe_query(pattern: str, scope: SearchScope) -> str | None`; `SearchController.perform_search(pattern: str, scope: SearchScope, ...)`, `_apply_visible_highlights(pattern, scope: SearchScope, ...)`; `SentenceCard.highlight_search(pattern: str, scope: SearchScope, ...)`. `Project.search_matches(pattern, scope: str)` is called with `scope.label`.

- [ ] **Step 1: Failing tests (rewrite call sites first).** In `test_search.py` change `_search(window, pattern, scope)` to accept a label for brevity and convert once: `scope = SearchScope.from_label(scope); window.set_search_scope(scope); window.search_input.setText(pattern); window.search_controller.perform_search(pattern, scope)`. Replace each `window.search_scope_combo.setCurrentText("ModE text")` with `window.set_search_scope(SearchScope.MODERN_ENGLISH_TEXT)` (mapping: "OE Text" OE_TEXT, "ModE text" MODERN_ENGLISH_TEXT, "Notes" NOTES, "All" ALL); `scope = window.search_scope`. Mock windows in `test_highlight_layers.py` get `search_scope = SearchScope.OE_TEXT` instead of a combo; direct `card.highlight_search("king", "ModE text")` calls take the enum. Add:

```python
def test_search_scope_property_follows_the_widget(window):
    window.set_search_scope(SearchScope.NOTES); assert window.search_scope is SearchScope.NOTES
def test_models_still_receive_label_strings(window, search_project):
    with patch.object(Project, "search_matches", wraps=...) as spy: _search(window, "cyn", "All")
    assert spy.call_args.args[1] == "All"
def test_normalized_oe_query_by_enum():
    assert normalized_oe_query("Cyning", SearchScope.OE_TEXT) == "cyning"
    assert normalized_oe_query("Cyning", SearchScope.MODERN_ENGLISH_TEXT) is None
```

- [ ] **Step 2: Run to fail.** `... pytest tests/test_search.py tests/test_highlight_layers.py tests/test_highlighting.py -q -x`. Expected: FAIL (`AttributeError: ... 'set_search_scope'`, or `TypeError`).
- [ ] **Step 3: Implement.** `MainWindow.search_scope` reads `SearchScope.from_label(self.search_scope_combo.currentText())`; `set_search_scope` does `findText(scope.label)` + `setCurrentIndex`. Replace the six `currentText()` reads (`search_controller.py:278,583`, `sentence_card.py:333-339` via `getattr(main_window, "search_scope", None)`, `project_workspace.py:112,627`, `main_window.py:483,501`). In `sentence_card.highlight_search` and `normalized_oe_query` replace `scope in [...]` with `scope.includes_old_english` / `scope.includes_modern_english`. `_project_search_matches` passes `scope.label`. The `search_key` tuple `(pattern, scope, project_id)` keeps working (enums hash).
- [ ] **Step 4: Run** the three files plus `tests/test_search.py -k reveal`; then full suite. Expected: pass.
- [ ] **Step 5: Gate G, `graphify update .`, commit.** `git add oeapp/ui/main_window.py oeapp/ui/search_controller.py oeapp/ui/sentence_card.py oeapp/ui/project_workspace.py tests/test_search.py tests/test_highlight_layers.py tests/test_highlighting.py && git commit -m "refactor(search): read SearchScope instead of combo text (ADR 0029 D3)"`

---

### Task 3: `SectionNavigator`

**Files:** Create `oeapp/ui/section_navigator.py`, `tests/test_section_navigator.py`.

**Interfaces:**
- Produces: `NavEntry = tuple[int, str]` (id, display title). `class SectionNavigator(QObject)`: signals `chapter_changed(int)`, `section_changed(int)` (both only for stepping/selecting, never for `show`), `location_changed()` (every state change including silent); `set_project(chapters: Iterable[Chapter]) -> None` (snapshots ids and `display_title` of every chapter and its sections; clears the selection; emits `location_changed` only); properties `chapters: list[NavEntry]`, `sections: list[NavEntry]` (current chapter's), `current_chapter_id: int | None`, `current_section_id: int | None`, `has_previous_section`, `has_next_section`, `has_previous_chapter`, `has_next_chapter` (bool); `select_chapter(chapter_id: int) -> bool` (selects its first section; emits `chapter_changed` then `section_changed(first)`; a chapter without sections emits `chapter_changed` only and leaves `current_section_id` `None`); `select_section(section_id: int) -> bool` (any chapter; emits `chapter_changed` first when the chapter differs); `show(chapter_id: int, section_id: int) -> bool` (silent: no `chapter_changed`/`section_changed`; `False` and unchanged for unknown ids); `next_section()`, `previous_section()`, `next_chapter()`, `previous_chapter() -> bool` (`False`, no signal, at the ends; no wrap).
- State is updated **before** signals fire, so a slot reads the new `current_*`.

- [ ] **Step 1: Failing tests** (fake chapters as `SimpleNamespace(id, display_title, sections=[SimpleNamespace(id, display_title)])`; a `signals` recorder list)

```python
def test_next_section_carries_into_next_chapters_first_section():
    nav.select_section(s_c1_last); nav.next_section()
    assert (nav.current_chapter_id, nav.current_section_id) == (c2, s_c2_first)
    assert signals == [("chapter", c2), ("section", s_c2_first)]
def test_previous_section_carries_into_previous_chapters_last_section(): ...
def test_next_section_skips_a_chapter_with_no_sections(): ...         # Review Focus 2
def test_next_chapter_into_empty_chapter_emits_chapter_only_and_clears_section(): ...
def test_steps_stop_at_project_ends_without_signals_or_wrap():
    assert nav.previous_section() is False and signals == []          # first section of first chapter
    assert not nav.has_previous_section and not nav.has_previous_chapter
def test_one_section_project_has_no_steps_either_way(): ...
def test_zero_chapters_every_operation_is_a_noop_and_current_is_none(): ...
def test_next_and_previous_chapter_select_first_section_and_stop_at_ends(): ...
def test_show_is_silent_but_emits_location_changed(): ...              # no chapter/section signal
def test_show_unknown_ids_returns_false_and_keeps_state(): ...
def test_state_is_current_when_slots_run(): ...                         # slot reads nav.current_section_id == emitted id
def test_set_project_snapshots_titles_and_clears_selection(): ...       # later mutation of the fake does not change nav.sections
def test_menu_lists_equal_the_old_combo_items(): ...                    # chapters == [(id, display_title)...]; sections == current chapter's, in order
```

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.section_navigator'`.
- [ ] **Step 3: Implement.** Store `list[NavEntry]` for chapters and `dict[int, list[NavEntry]]` for sections. `previous_section` at a chapter's first section moves to the nearest earlier chapter that has sections and lands on its **last** section; `next_section` mirrors it. One private `_move(chapter_id, section_id, *, announce: bool) -> bool` sets state, then emits `chapter_changed` (only if the chapter differs) then `section_changed`, then `location_changed`. Methods <= 60 lines.
- [ ] **Step 4: Run to pass.** Expected: all pass.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/section_navigator.py tests/test_section_navigator.py && git commit -m "feat(nav): SectionNavigator with cross-chapter stepping (ADR 0029 D2)"`

---

### Task 4: `BreadcrumbBar`

**Files:** Create `oeapp/ui/breadcrumb_bar.py`, `tests/test_breadcrumb_bar.py`; modify `oeapp/themes/default.qss` (rules for `#breadcrumb_bar`, `QToolButton#breadcrumb_segment`).

**Interfaces:**
- Consumes: `SectionNavigator`.
- Produces: `class BreadcrumbBar(QWidget)`, `__init__(self, navigator: SectionNavigator, parent: QWidget | None = None)`; attributes `project_label: QLabel`, `chapter_button: QToolButton`, `section_button: QToolButton` (InstantPopup menus), `previous_button: QToolButton` (text `‹`, tooltip "Previous section"), `next_button: QToolButton` (text `›`, tooltip "Next section"); `set_project_name(name: str) -> None`. Constants `PROJECT_MAX_WIDTH = 160`, `SEGMENT_MAX_WIDTH = 200` (elision budget in px); full text stays in each tooltip. Chapter menu lists `navigator.chapters`, section menu lists `navigator.sections`, rebuilt on `aboutToShow`, current item checked; choosing an item calls `select_chapter` / `select_section`. Arrows call `previous_section` / `next_section` and are disabled from `has_previous_section` / `has_next_section`.

- [ ] **Step 1: Failing tests**

```python
def test_segments_show_current_titles_and_separators(bar, nav): ...      # "Project / Chapter 1 ▾ / Section 1 ▾" texts
def test_menus_list_the_same_items_as_the_navigator_and_check_the_current_one(bar, nav):
    bar.chapter_button.menu().aboutToShow.emit()
    assert [a.text() for a in bar.chapter_button.menu().actions()] == [t for _, t in nav.chapters]
    assert [a.isChecked() for a in ...] == [True, False, ...]
def test_choosing_a_menu_item_selects_through_the_navigator(bar, nav, qtbot):
    with qtbot.waitSignal(nav.section_changed): bar.section_button.menu().actions()[1].trigger()
def test_arrows_step_and_disable_at_the_ends(bar, nav): ...              # previous disabled on first section of first chapter
def test_long_titles_elide_within_budget_and_keep_full_text_in_tooltip(bar, nav):
    nav.set_project([chapter("X" * 200, ...)]); bar.resize(900, 56); bar.show()
    assert bar.chapter_button.width() <= BreadcrumbBar.SEGMENT_MAX_WIDTH + 24   # 24 = button padding allowance
    assert "…" in bar.chapter_button.text() and "X" * 200 in bar.chapter_button.toolTip()
def test_updates_on_silent_show(bar, nav): ...                            # nav.show(...) refreshes labels via location_changed
def test_no_project_shows_empty_segments_and_disabled_arrows(bar): ...
```

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.breadcrumb_bar'`.
- [ ] **Step 3: Implement.** `_refresh()` slot on `location_changed`; elide with `QFontMetrics.elidedText(..., Qt.TextElideMode.ElideRight, budget)` also on `resizeEvent`. `objectName`s as above; no `setStyleSheet`; add the QSS rules with placeholders only.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/breadcrumb_bar.py oeapp/themes/default.qss tests/test_breadcrumb_bar.py && git commit -m "feat(ui): BreadcrumbBar with chapter and section menus (ADR 0029 D1, D2)"`

---

### Task 5: Navigator replaces the combos

**Files:** Modify `oeapp/ui/main_window.py` (301-322, 566-721, remove `build_navigation_toolbar` and the six handlers), `project_workspace.py` (106-340, 419-467, 625; also `_open_at`, `_open_section`, `_open_first_section`, `show_section_of`, `_set_combo_to_data`, which exist only for the combos), `dialogs/edit_project.py` (~157, call `set_project_name`); tests `test_search.py`, `test_undo_navigation.py` (`grep -rn "chapter_combo\|section_combo"` is the checklist), **`test_typed_run.py`** (lines 355-376 call `_on_chapter_changed`/`_on_section_changed` with an index, patch `update_sections_for_chapter`, and call the four deleted `_on_prev_/_on_next_*_clicked` handlers: rewrite them to drive `navigator`/`breadcrumb` buttons and assert the run ends only when the step moved, since the arrows are disabled at the ends), **`test_runtime_session_freeze.py`** (delete the `"ProjectUI.update_sections_for_chapter"` allowlist entry at ~462).

**Interfaces:**
- Consumes: `SectionNavigator`, `BreadcrumbBar`.
- Produces: `MainWindow.navigator: SectionNavigator`, `MainWindow.breadcrumb: BreadcrumbBar` (hosted in a temporary `navigation_toolbar` row until T8); `MainWindow._on_chapter_changed(chapter_id: int) -> None` (ends Typed Run, sets `current_chapter_id`, clears content when `navigator.current_section_id is None`); `MainWindow._on_section_changed(section_id: int) -> None` (ends Typed Run, sets `current_section_id`, `project_ui.load_section`, `focus_section_start`); `ProjectUI.update_sections_for_chapter` and `_fill_section_combo` are removed (the navigator already holds the lists; a section is loaded exactly once, ending today's double load).

- [ ] **Step 1: Failing tests (rewrite).** Replacement table, applied mechanically:

| was | now |
|---|---|
| `chapter_combo.currentData()` | `navigator.current_chapter_id` |
| `section_combo.currentData()` | `navigator.current_section_id` |
| `chapter_combo.setCurrentIndex(i)` | `navigator.select_chapter(navigator.chapters[i][0])` |
| `section_combo.setCurrentIndex(i)` | `navigator.select_section(navigator.sections[i][0])` |
| `chapter_combo.itemData(i)` / `section_combo.count()` | `navigator.chapters[i][0]` / `len(navigator.sections)` |
| `isinstance(search_scope_combo, QComboBox)` (test_search 590) | removed here, replaced in T7 |
| `test_typed_run.py` `_on_chapter_changed(0)` / `_on_section_changed(0)` with patched `update_sections_for_chapter` / `load_section` | `navigator.select_chapter(...)` / `select_section(...)` on a project with two sections; patch `ProjectUI.load_section`; assert the run ended |
| `test_typed_run.py` `_on_prev_/_on_next_chapter_clicked`, `_on_prev_/_on_next_section_clicked` | click `breadcrumb.previous_button` / `next_button` where a step exists (the chapter arrows go through the Go actions of T6; rewrite those two params there) |

Add:

```python
def test_next_section_arrow_crosses_the_chapter_boundary(window, qtbot):       # was: stopped at the end
    window.navigator.select_section(last_of_chapter_1); window.breadcrumb.next_button.click()
    assert window.navigator.current_chapter_id == chapters[1].id
    assert window.app_context.current_chapter_id == chapters[1].id and window.app_context.current_section_id == first_of_2
def test_user_step_ends_typed_run_and_focuses_section_start(window): ...         # patches focus_section_start; called once
def test_silent_show_neither_ends_typed_run_nor_moves_focus(window): ...         # undo/search paths
def test_section_loads_once_per_user_step(window): with patch.object(ProjectUI, "load_section") as m: ...; m.assert_called_once()
def test_structure_change_rebuilds_the_navigator(window):                         # Review Focus 5
    window.action_service.<split/append command>; window.reload_project(sentence_id=...)
    assert [id for id, _ in window.navigator.sections] == [s.id for s in db_chapter.sections]
    window.breadcrumb.next_button.click()  # follows the new sections
def test_empty_chapter_shows_empty_content_and_no_section(window): ...
def test_edit_project_rename_updates_the_breadcrumb(window): ...
```

- [ ] **Step 2: Run to fail.** `... pytest tests/test_search.py tests/test_undo_navigation.py tests/test_main_window.py -q -x`. Expected: FAIL (`AttributeError: 'MainWindow' object has no attribute 'navigator'`).
- [ ] **Step 3: Implement.** Create `self.navigator = SectionNavigator(self)` in `build_main_window` before the toolbars; connect `chapter_changed`/`section_changed` to the handlers above. `ProjectUI.load`: `navigator.set_project(project.chapters)`, `breadcrumb.set_project_name(project.name)`; with a `sentence_id` location call `navigator.show(cid, sid)` then set ids and `load_section(sid)` (no focus); otherwise `navigator.select_chapter(project.chapters[0].id)`; no chapters: `_clear_content()`. `_show_section(chapter, section_id)` becomes `navigator.show(chapter.id, section_id)` + ids + `load_section`. `navigate_to_sentence` compares `navigator.current_section_id`. Delete the combos, the old `<`/`>` buttons and their handlers.
- [ ] **Step 4: Run** the three files plus `tests/test_typed_run.py tests/test_runtime_session_freeze.py`, then the full suite. Expected: pass.
- [ ] **Step 5: Gate G, `graphify update .`, commit.** `git add oeapp/ui/main_window.py oeapp/ui/project_workspace.py oeapp/ui/dialogs/edit_project.py tests/test_search.py tests/test_undo_navigation.py tests/test_typed_run.py tests/test_runtime_session_freeze.py && git commit -m "refactor(nav): SectionNavigator replaces chapter and section combos (ADR 0029 D2)"`

---

### Task 6: Go menu

**Files:** Modify `oeapp/ui/menus.py` (`MainMenu.build` ~80-95: add `self.go_menu = GoMenu(...)` after the View menu; new `class GoMenu`); create `tests/test_go_menu.py`.

**Interfaces:**
- Produces: `class GoMenu`, `__init__(self, main_menu: MainMenu, main_window: MainWindow)`, `populate() -> None`; menu title `&Go`; actions `previous_section_action` "Previous Section" `Ctrl+[`, `next_section_action` "Next Section" `Ctrl+]`, `previous_chapter_action` "Previous Chapter" `Ctrl+Shift+[`, `next_chapter_action` "Next Chapter" `Ctrl+Shift+]`. Each Shift pair also registers the unshifted-symbol alternate (`Ctrl+{`, `Ctrl+}`) through `setShortcuts([...])` because Shift+[ yields `{` on US keyboards. Enabled state mirrors `navigator.has_*` on `location_changed`.
- Collision audit (checked against current code: no bracket keys exist; existing: `Ctrl+N/O/S/,/G/F/Shift+D/Shift+F` (DOCX export is `Ctrl+Shift+E` after Plan 2), `N`, `Shift+N`, `Shift+Up/Down`, `F1`, standard Undo/Redo/Find; Plan 2 adds `Ctrl+E` (Edit OE), `Ctrl+Return`, `Ctrl+Shift+N/A/M/P`, `Ctrl+Alt+A`, `Ctrl+T` (DOCX export moves to `Ctrl+Shift+E`). The no-duplicates test below was run against the current window: no duplicates today).

- [ ] **Step 1: Failing tests**

```python
def test_go_menu_exists_between_view_and_window_with_four_actions(window): ...    # menu titles contain "&Go"
def test_shortcuts_are_pinned(window):
    assert go.next_section_action.shortcut() == QKeySequence("Ctrl+]")
    assert QKeySequence("Ctrl+}") in go.next_chapter_action.shortcuts()
def test_actions_step_through_the_navigator(window): go.next_section_action.trigger(); assert nav.current_section_id == ...
def test_actions_disable_at_project_ends_and_reenable(window): ...               # Review Focus 2
def test_key_event_fires_the_action_with_focus_in_a_text_edit(window, qtbot):
    QTest.keyClick(card.translation_edit, Qt.Key.Key_BracketRight, Qt.KeyboardModifier.ControlModifier)
    # chapters: keyClick(..., Key_BracketRight, Control|Shift). Spike-verified offscreen: a Key_BraceRight event
    # carrying Shift matches neither "Ctrl+Shift+]" nor "Ctrl+}", so do not test that event; the "Ctrl+}"
    # alternate is pinned by the shortcuts() assertion above and by the macOS run in T17
def test_no_shortcut_is_bound_twice_in_the_window(window):
    keys = [s.toString() for a in window.findChildren(QAction) for s in a.shortcuts()] + [sc.key().toString() for sc in window.findChildren(QShortcut)]
    assert len(keys) == len(set(keys))
```

- [ ] **Step 2: Run to fail.** Expected: FAIL (`AttributeError: 'MainMenu' object has no attribute 'go_menu'`).
- [ ] **Step 3: Implement** `GoMenu` (one connection per action to `navigator.next_section` etc.; `_sync_enabled` on `location_changed`, initial call). Move nothing else.
- [ ] **Step 4: Run to pass,** then `tests/test_edit_menu.py tests/test_main_window.py tests/test_menus.py`. Update the menu-order assertion in `tests/test_menus.py` (~382; after Plan 2 it reads File, Edit, Sentence, View, Project) to File, Edit, Sentence, View, Go, Project, and add `tests/test_menus.py` to the Step 5 `git add`.
- [ ] **Step 5: Help + Gate G + commit.** Add the four shortcuts and Shift+Enter (T7 adds Shift+Enter's row) to `oeapp/help/topics/keybindings.md` under a new "## Go" table. `git add oeapp/ui/menus.py oeapp/help/topics/keybindings.md tests/test_go_menu.py tests/test_menus.py && git commit -m "feat(nav): Go menu with section and chapter shortcuts (ADR 0029 D2)"`

---

### Task 7: `SearchField` (inline scope chip, counter, clear) and Shift+Enter

**Files:** Create `oeapp/ui/search_field.py`, `tests/test_search_field.py`; modify `main_window.py` (417-472, 474-504, 748-765), `shortcuts.py` (docstring list), `oeapp/themes/default.qss` (`#search_field`, `QToolButton#scope_chip`, `#search_counter`, `QToolButton#search_clear`); tests `test_search.py` (lines 588-590 and every `search_clear_button` / `search_scope_combo` use), `test_highlight_layers.py`.

**Interfaces:**
- Consumes: `SearchScope`.
- Produces: `class SearchLineEdit(QLineEdit)` with signals `previous_match_requested()`, `escape_pressed()`; `class SearchField(QWidget)`, `__init__(parent=None)`; attributes `line_edit: SearchLineEdit`, `scope_button: QToolButton` (text `"OE Text ▾"` style, menu of the four scopes, current checked), `counter_label: QLabel` (text `"0 / 0"`), `clear_button: QToolButton`; `scope -> SearchScope` (property); `set_scope(scope) -> None`; signal `scope_changed(object)`; `MIN_WIDTH = 260`. `MainWindow` aliases `search_input = field.line_edit`, `search_counter_label = field.counter_label`, `search_clear_button = field.clear_button`; `search_scope` reads `field.scope`; `search_scope_combo` is removed.
- Key behavior: Return/Enter (not Shift) emits `returnPressed` as today; Shift+Return and Shift+keypad Enter emit `previous_match_requested`, accept the event and do **not** call `super().keyPressEvent`; Escape emits `escape_pressed` and is accepted. Wiring: `returnPressed -> search_controller.focus_current_match`, `previous_match_requested -> search_controller.prev_match`, `escape_pressed -> _on_clear_search_clicked`. The scope menu change ends the Typed Run and re-runs the search exactly as `_on_search_scope_changed` does today: keep that method name and make its parameter optional (`_on_search_scope_changed(self, _scope: object = None)`), because `tests/test_typed_run.py:349` calls `main_window._on_search_scope_changed(0)` and must stay green unchanged. Note the global `Escape` `QShortcut` (`GlobalShortcuts`, window context) fires before a focused `QLineEdit` ever sees the key, so `escape_pressed` is only a fallback that does the same thing `on_escape_pressed` does with search text; both paths must give one clear, never two (pinned below). `update_search_ui_state` disables/enables the whole field (line edit, chip, counter, clear). A dynamic property `focused` toggles with the line edit's focus (repolish) for the focus ring.

- [ ] **Step 1: Failing tests**

```python
def test_shift_enter_steps_back_once_and_does_not_focus_current(window, qtbot):      # Review Focus 1
    with patch.object(window.search_controller, "prev_match") as prev, patch.object(window.search_controller, "focus_current_match") as focus:
        QTest.keyClick(window.search_input, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(window.search_input, Qt.Key.Key_Enter, Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier)
    assert prev.call_count == 2 and focus.call_count == 0
def test_plain_enter_focuses_current_match_and_never_steps_back(window): ...
def test_shift_enter_with_no_results_is_a_noop_without_message(window): ...        # counter stays "0 / 0"
def test_shift_enter_walks_backwards_and_wraps_with_the_wrap_message(window, search_project): ...  # 1 / 6 -> 6 / 6
def test_n_shift_n_ctrl_g_and_escape_keep_their_meaning(window): ...                # ADR 0022 unchanged
def test_escape_in_the_search_field_clears_search_exactly_once(window, qtbot):
    with patch.object(window.search_controller, "clear_search") as clear:
        QTest.keyClick(window.search_input, Qt.Key.Key_Escape)
    assert clear.call_count == 1                                                    # shortcut and keyPressEvent paths must not both fire
def test_typing_n_and_shift_n_in_the_search_field_inserts_text(window, qtbot): ...   # global N / Shift+N shortcuts must not swallow typing
def test_scope_chip_menu_lists_four_scopes_and_changes_search(window, qtbot):
    window.search_field.scope_button.menu().actions()[1].trigger()
    assert window.search_scope is SearchScope.MODERN_ENGLISH_TEXT
    assert "ModE text" in window.search_field.scope_button.text()
def test_scope_change_ends_typed_run_and_reruns_search(window): ...
def test_edit_mode_disables_every_search_control_and_nests(window):
    window.update_search_ui_state(True); window.update_search_ui_state(True)
    assert not any(w.isEnabled() for w in (window.search_input, window.search_field.scope_button, window.search_clear_button))
    window.update_search_ui_state(False); assert not window.search_input.isEnabled()
    window.update_search_ui_state(False); assert window.search_input.isEnabled() and window.search_field.scope_button.isEnabled()
def test_clear_button_clears_and_counter_text_follows_controller(window): ...       # "4 / 6" etc., as test_search 984-1072
def test_focus_ring_property_follows_focus(window): ...
```

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.search_field'`.
- [ ] **Step 3: Implement** `SearchLineEdit.keyPressEvent` (modifier test on `Qt.KeyboardModifier.ShiftModifier`, ignore the `KeypadModifier` bit) and `SearchField`. Rewrite the old `test_search.py:588-590` type assertions to `isinstance(window.search_counter_label, QLabel)`, `isinstance(window.search_clear_button, QAbstractButton)`, `isinstance(window.search_scope, SearchScope)`; replace `qtbot.mouseClick(window.search_clear_button, ...)` unchanged (QToolButton accepts it). `SearchController._update_search_ui` keeps writing `search_counter_label.setText(...)`.
- [ ] **Step 4: Run** `tests/test_search.py tests/test_search_field.py tests/test_highlight_layers.py`, then the full suite.
- [ ] **Step 5: Help, Gate G, commit.** `search-guide.md`: scope chip, **Shift+Enter** previous match; `keybindings.md`: add Shift+Enter row. `git add oeapp/ui/search_field.py oeapp/ui/main_window.py oeapp/ui/shortcuts.py oeapp/themes/default.qss oeapp/help/topics/search-guide.md oeapp/help/topics/keybindings.md tests/test_search_field.py tests/test_search.py tests/test_highlight_layers.py && git commit -m "feat(search): inline scope chip, counter, clear and Shift+Enter (ADR 0029 D3)"`

---

### Task 8: One 56 px toolbar

**Files:** Create `oeapp/ui/main_toolbar.py`, `tests/test_main_toolbar.py`; modify `main_window.py` (301-322, remove `build_toolbar`/`build_navigation_toolbar`/`navigation_toolbar`), `oeapp/themes/default.qss` (`#main_toolbar`).

**Interfaces:**
- Consumes: `BreadcrumbBar`, `SearchField`, and a callable that runs the Window menu's Full Translation handler (`WindowMenu._show_full_translation`).
- Produces: `class MainToolbar(QWidget)`, `__init__(self, breadcrumb: BreadcrumbBar, search_field: SearchField, on_full_translation: Callable[[], None], parent: QWidget | None = None)`; `HEIGHT = 56` (fixed height); attribute `full_translation_button: QPushButton` (text "Full translation", `variant="secondary"`); layout order breadcrumb, stretch, search field (stretch factor 1, minimum width `SearchField.MIN_WIDTH`), button. `MainWindow.toolbar` is the `MainToolbar`; the Full translation button calls the existing `WindowMenu._show_full_translation` (decoupled via the callable, so Plan 5's dock needs no change here).

- [ ] **Step 1: Failing tests**

```python
def test_toolbar_is_one_56px_row_with_all_controls(window):
    assert window.toolbar.height() == 56 and not hasattr(window, "navigation_toolbar")
    assert window.toolbar.findChildren(BreadcrumbBar) and window.toolbar.findChildren(SearchField)
def test_full_translation_button_opens_the_same_window_as_the_menu(window): ...  # patch _show_full_translation; click; called once
def test_fits_at_1280_with_the_details_dock_open(window, qtbot):
    window.resize(1280, 720); window.show(); qtbot.wait(50)
    bar, field = window.toolbar, window.search_field
    assert field.width() >= SearchField.MIN_WIDTH
    assert window.toolbar.sizeHint().width() <= window.centralWidget().width()
    assert all(w.geometry().right() <= bar.width() for w in (window.breadcrumb, field, bar.full_translation_button))
def test_long_titles_do_not_push_search_below_min_width_at_1280(window): ...      # 200-char chapter and section titles
def test_nothing_in_the_toolbar_is_disabled_by_edit_mode_except_search(window): ... # breadcrumb and Full translation stay enabled, as the old nav row did
def test_toolbar_height_does_not_grow_with_font_scaling(window): ...
```

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.main_toolbar'`.
- [ ] **Step 3: Implement.** Replace the two toolbar builds in `build_main_window` with `MainToolbar(self.breadcrumb, self.search_field, lambda: self.main_menu.window_menu_obj._show_full_translation())`. Order problem: `MainMenu` is built after `build_main_window`, so the callable resolves `main_menu` lazily at click time (`MainMenu.window_menu_obj` exists, `menus.py:90`). Remove the temporary `navigation_toolbar` row from T5.
- [ ] **Step 4: Run** `tests/test_main_toolbar.py tests/test_main_window.py tests/test_typed_run.py tests/test_search.py`, then the full suite.
- [ ] **Step 5: Gate G, `graphify update .`, commit.** `git add oeapp/ui/main_toolbar.py oeapp/ui/main_window.py oeapp/themes/default.qss tests/test_main_toolbar.py && git commit -m "feat(ui): single 56 px toolbar (ADR 0029 D1)"`

---

### Task 9: Restyle `DockTitleBar`

**Files:** Modify `oeapp/ui/dock_title_bar.py`, `oeapp/ui/main_window.py` (`build_sidebar_area`, ~845-860: pass the title), `oeapp/themes/default.qss` (`#dock_title`); tests `tests/test_dock_title_bar.py`.

**Interfaces:**
- Produces: `DockTitleBar(dock: QDockWidget, title: str = "Word details", parent: QWidget | None = None)`, subclass of `ThemedWidgetMixin`; attributes `grip: QLabel`, `title_label: QLabel` (objectName `dock_title`), `float_button: QToolButton` (text `"Detach"` / `"Re-attach"`, tooltips unchanged: `"Detach"` / `"Reattach"`), `close_button: QToolButton` (`✕`, tooltip "Hide"); `HOVER_BLEND = 30` unchanged; hover tint stays painted in `paintEvent` from `QPalette` Window/Highlight; a 1 px bottom divider painted with `QColor(theme().current().divider)`. Mechanics (drag detach, double-click, `toggleViewAction`, `topLevelChanged`) are unchanged (ADR 0018).

- [ ] **Step 1: Failing tests** (existing tests stay and must still pass)

```python
def test_title_label_says_word_details_by_default_and_is_configurable(parts): ...
def test_float_button_text_follows_state(parts):
    assert bar.float_button.text() == "Detach"; dock.setFloating(True); assert bar.float_button.text() == "Re-attach"
def test_divider_is_painted_with_the_palette_divider_and_follows_theme(parts):
    # NOT "differs between themes": the window fill already differs per theme, so that passes with no divider at all.
    for name in ("dark", "light"):
        apply_theme(name); bar.resize(200, 40)
        assert bar.grab().toImage().pixelColor(5, bar.height() - 1) == QColor(theme().current().divider)
        assert bar.grab().toImage().pixelColor(5, bar.height() - 3) != QColor(theme().current().divider)
def test_hover_tint_still_painted_not_stylesheet(parts): ...                       # existing test plus bar.styleSheet() == ""
def test_grip_title_float_close_order(parts): ...                                  # layout order left to right
```

- [ ] **Step 2: Run to fail.** Expected: FAIL (`AssertionError` on `float_button.text()`; `TypeError` on `title`).
- [ ] **Step 3: Implement.** Insert `title_label` after the grip; `_sync_float_tooltip` also sets the button text; repaint on `theme().changed` via the mixin.
- [ ] **Step 4: Run** `tests/test_dock_title_bar.py tests/test_main_window.py`.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/dock_title_bar.py oeapp/ui/main_window.py oeapp/themes/default.qss tests/test_dock_title_bar.py && git commit -m "feat(ui): restyle details dock title bar (ADR 0029 D4)"`

---

### Task 10: Shared `TokenActionMenu`

**Files:** Create `oeapp/ui/token_actions.py`, `tests/test_token_actions.py`; modify `oeapp/ui/oe_text_edit.py` (1439-1484), `main_window.py` (construct `self.token_actions` after `action_service`, ~248); tests `tests/test_annotation_propagation.py` must pass unchanged.

**Interfaces:**
- Produces: `class TokenActionMenu`, `__init__(self, action_service: MainWindowActions, project_id: Callable[[], int | None])`; `LABELS: Final[tuple[str, ...]] = ("Remember globally", "Remember for project", "Propagate annotation", "Force propagate meaning")`; `populate(self, menu: QMenu, token: Token | None, *, range_blocks: bool = False) -> None` (adds the four actions in `LABELS` order with today's enable rules: remember and propagate need a token, no range block, an annotation that is not `is_safe_to_auto_fill()`; project needs an `int` project id; force-propagate also needs `root_normalized` and `modern_english_meaning`; wires `remember_token_annotation(token, None | project_id)`, `propagate_token_annotation`, `force_propagate_token_meaning`). `MainWindow.token_actions: TokenActionMenu`.

- [ ] **Step 1: Failing tests**

```python
def test_actions_are_added_in_the_documented_order(menu, token): assert [a.text() for a in menu.actions()] == list(TokenActionMenu.LABELS)
def test_enable_rules_match_the_old_context_menu(...):  # parametrized: no token; range blocks; safe-to-auto-fill; no project id; missing root/meaning
def test_each_action_calls_the_matching_service_method(...): ...
def test_idiom_or_no_token_disables_all_four(menu): ...                       # token=None
def test_right_click_menu_uses_the_shared_builder(card): ...                  # oe_text_edit.contextMenuEvent calls main_window.token_actions.populate once
```

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.token_actions'`.
- [ ] **Step 3: Implement** by moving the block at `oe_text_edit.py:1423-1482` into `populate` and calling it; `contextMenuEvent` keeps `set_selected_token_index`, the separator and `menu.exec`. Add `token_actions = MagicMock()` to `tests/conftest.py::MockMainWindow` only if a mock-window test fails.
- [ ] **Step 4: Run** `tests/test_token_actions.py tests/test_annotation_propagation.py tests/test_remembered_annotations.py`.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/token_actions.py oeapp/ui/oe_text_edit.py oeapp/ui/main_window.py tests/test_token_actions.py && git commit -m "refactor(ui): share token actions between right-click and details menu (ADR 0029 D4)"`

---

### Task 11: Details body restyle, Edit annotation, ⋯ menu

**Files:** Modify `oeapp/ui/token_details_sidebar.py` (30-80 `FieldRenderer`, 82-155 POS label, 270-290 constants, 390-420 `surface_form`, 446-602 root/meaning/sense, 620-757 renders), `main_window.py` (`build_sidebar_area`, new `_on_edit_annotation_requested`), `oeapp/themes/default.qss` (roles `field-label`, `field-value`, `field-unset`, `pos-label`, `#details_word`, `QPushButton#details_edit`); tests `tests/test_token_details_sidebar.py`.

**Interfaces:**
- Consumes: `TokenActionMenu`, DOE family from Plan 1's `FONTS` registration.
- Produces on `BaseTokenDetailsSidebar`: `__init__(self, parent: QWidget | None = None, *, show_actions: bool = False)`; signal `edit_annotation_requested = Signal(object)` (the current `Token` or `Idiom`); `set_token_actions(actions: TokenActionMenu | None) -> None`; `word_header(text: str) -> None` replaces `surface_form`'s superscript/subscript markup (DOE, `QFont.setPixelSize(32)`, word-wrapped, `objectName` `details_word`); widgets `edit_button: QPushButton` ("Edit annotation…", `variant="primary"`, `objectName` `details_edit`) and `more_button: QToolButton` ("⋯", InstantPopup, menu rebuilt on `aboutToShow` through `TokenActionMenu.populate(menu, token)`; hidden without actions, disabled for idioms); both visible only when `show_actions` is true and something is shown. `TokenDetailsSidebar` gains an `__init__(self, parent: QWidget | None = None, *, show_actions: bool = True)` (it has none today) that forwards `show_actions` to the base **before** the base calls `build()` (the base constructor builds the layout, so the flag must be set first); `FullTranslationSidebar` keeps `False` until Plan 5 deletes it. **Plan 5 contract:** its Word details dock constructs `TokenDetailsSidebar(show_actions=False)`, which is the read-only variant (no Edit annotation button, no ⋯ menu); this widget has no main-window coupling and its `_on_token_selected` / `_on_idiom_selected` / `_on_token_deselected` slots work without one. A test pins `TokenDetailsSidebar(show_actions=False)` rendering a token with both buttons hidden. `MainWindow._on_edit_annotation_requested(target: Token | Idiom) -> None` finds the card with `project_ui.find_sentence_card(sentence.id)` and calls `card.controller.open_token_modal(token)` / `open_idiom_modal(idiom)`; with no card it shows `messages.show_message("That sentence is not on screen")`.
- Kept: per-POS renderers and `PosFieldCatalog` rows, `_render_idiom`, `line_label` (reference label), empty state, `rendered` signal, `MIN_WIDTH`. The plain POS label (renderer) stays; the label/value rows of root, definition, sense and confidence use `FieldRenderer.format_field` roles instead of per-call styles.

- [ ] **Step 1: Failing tests**

```python
def test_header_is_doe_32px_with_no_sup_or_sub_markup(db_session, qapp):
    label = sidebar.findChild(QLabel, "details_word")
    assert label.font().pixelSize() == 32 and "<sup" not in label.text() and "<sub" not in label.text()
    assert label.font().family() == DOE_FAMILY
def test_verb_still_shows_tense_mood_person_rows(...): ...                    # per-POS renderers retained (existing verb tests unchanged)
def test_idiom_view_header_has_surface_and_edit_button(...): ...
def test_empty_state_and_reference_label_remain_and_buttons_hidden_when_empty(...): ...
def test_edit_button_emits_token_then_idiom(sidebar, ...):
    with qtbot.waitSignal(sidebar.edit_annotation_requested) as s: sidebar.edit_button.click()
    assert s.args == [token]
def test_more_menu_repeats_the_four_actions_in_right_click_order(sidebar): ...  # texts == TokenActionMenu.LABELS
def test_more_menu_disabled_for_idiom_and_hidden_without_actions(sidebar): ...  # Review Focus 4
def test_edit_with_unloaded_card_shows_message_and_does_not_raise(window): ...  # Review Focus 4
def test_edit_opens_the_same_modal_as_double_click_for_token_and_idiom(window): ... # patch SentenceCardController.open_token_modal / open_idiom_modal
def test_sidebar_has_no_main_window_reference_and_full_translation_sidebar_hides_actions(qapp): ...
def test_dictionary_button_visible_at_minimum_width(...): ...                   # existing, must still pass
```

- [ ] **Step 2: Run to fail.** Expected: FAIL (`AttributeError: ... 'edit_button'`; `findChild` returns `None`).
- [ ] **Step 3: Implement.** Row layout: action row (`edit_button`, stretch, `more_button`) sits directly under the header. Replace `LABEL_STYLE` / `SET_VALUE_STYLE` / `UNSET_VALUE_STYLE` / `POS_LABEL_STYLE` / `SUP_STYLE` / `SUB_STYLE` / `TOKEN_STYLE` string constants with `role` property constants and add the matching QSS rules; update `tests/test_token_details_sidebar.py:174` only if the label text it looks up changed (it must not: "Definition of root word:" stays here).
- [ ] **Step 4: Run** `tests/test_token_details_sidebar.py tests/test_main_window.py tests/test_idioms.py`.
- [ ] **Step 5: Help, Gate G, `graphify update .`, commit.** `start-here.md` (details dock: Edit annotation, ⋯) and `idioms-guide.md` (Edit annotation for an idiom). `git add oeapp/ui/token_details_sidebar.py oeapp/ui/main_window.py oeapp/themes/default.qss oeapp/help/topics/start-here.md oeapp/help/topics/idioms-guide.md tests/test_token_details_sidebar.py && git commit -m "feat(ui): details body restyle with Edit annotation and more menu (ADR 0029 D4)"`

---

### Task 12: `WrappedLineEdit` and the root-definition readers

**Files:** Create `oeapp/ui/wrapped_line_edit.py`, `tests/test_wrapped_line_edit.py`; modify `annotation_form_state.py` (97-104 `from_modal` read, `apply_metadata_to_modal` write), `dialogs/annotation_modal.py` (`build_modern_english_edit` ~483, `summary_text` ~613); tests `test_annotation_modal.py` (lines 477, 482, 544, 554, 572, 580, 591, 597, 603, 701), `test_remembered_annotations.py:287`.

**Interfaces:**
- Produces: `class WrappedLineEdit(QPlainTextEdit)`, `__init__(self, parent: QWidget | None = None)`; `MIN_LINES: Final[int] = 4`, `MAX_LINES: Final[int] = 8` (cap chosen here; ADR says "a cap"); `insertFromMimeData(source: QMimeData) -> None`; `setPlainText(text: str) -> None` (collapses line breaks); `keyPressEvent(event: QKeyEvent) -> None` (Return/Enter with any modifier: `event.ignore()`, no newline, so the dialog's default Apply handles it); module function `collapse_line_breaks(text: str) -> str` = `re.sub(r"\s*[\r\n  ]+\s*", " ", text)`. `setTabChangesFocus(True)`, word-wrap on, height recomputed from `document().documentLayout().documentSizeChanged` **and** from `resizeEvent` (`documentSizeChanged` is a signal of the layout, not of `QTextDocument`, and a spike showed it fires on `setPlainText` but not when a width change re-wraps the text): `lines = int(document().size().height())` (for `QPlainTextEdit` the document height is the visual line count, spike-verified: 20 for 100 words at 200 px, 10 after widening to 400 px), height = `clamp(lines, MIN_LINES, MAX_LINES) * lineSpacing + 2*frameWidth + 2*documentMargin`. The dialog's default button handles Return and keypad Enter (spike-verified: exactly one `save` for Return and for keypad Enter, even with an `Enter` `QShortcut` present, because `QPlainTextEdit` accepts the ShortcutOverride for those keys); Shift+Return is ignored and does nothing (the dialog only handles unmodified or keypad Enter).
- `AnnotationModal.modern_english_edit` keeps its name and is a `WrappedLineEdit`. Readers move to `toPlainText()` / `setPlainText()`: `AnnotationFormState.from_modal`, `apply_metadata_to_modal`, `summary_text()` (its label becomes "Root definition"; `sense_edit` and `root_edit` stay `QLineEdit` and keep `.text()`). `full_translation_window.py` is **not** a reader of this widget (its `build_modern_english_edit` builds the Modern English pane); the ADR sentence is corrected in T17.

- [ ] **Step 1: Failing tests**

```python
def test_return_and_keypad_enter_do_not_insert_a_newline(qtbot): ...
def test_return_and_keypad_enter_apply_exactly_once(qtbot, modal):             # Review Focus 3
    modal.modern_english_edit.setFocus()
    with qtbot.waitSignal(modal.annotation_applied) ...: QTest.keyClick(edit, Qt.Key.Key_Return)
    # separate modals for Key_Enter (keypad); a spy on modal.save has call_count == 1
def test_pasted_newlines_collapse_to_single_spaces(qtbot):
    edit.insertFromMimeData(mime("a\r\nb\n\nc d")); assert edit.toPlainText() == "a b c d"
def test_set_plain_text_collapses_loaded_newlines(qtbot): ...
def test_tab_moves_focus_and_inserts_no_tab(qtbot): ...
def test_wraps_and_grows_to_the_cap_then_scrolls(qtbot):
    edit.resize(200, 10); edit.show(); edit.setPlainText("word " * 400)
    assert edit.height() == capped_height and edit.verticalScrollBar().isVisible()
def test_default_height_is_four_lines(qtbot): ...
def test_widening_the_edit_shrinks_its_height(qtbot):
    edit.resize(200, 10); edit.show(); edit.setPlainText("word " * 60); tall = edit.height()
    edit.resize(600, edit.height()); qtbot.waitUntil(lambda: edit.height() < tall)    # fails if only documentSizeChanged is used
def test_form_state_reads_stripped_plain_text_and_none_when_blank(modal): ...
def test_summary_text_includes_root_definition_from_plain_text(modal): ...
```
Rewrite the listed `modern_english_edit.text()` / `.setText()` / `.clear()` uses in `test_annotation_modal.py` and `test_remembered_annotations.py` to `toPlainText()` / `setPlainText()` / `clear()` (same assertions).

- [ ] **Step 2: Run to fail.** Expected: `ModuleNotFoundError: No module named 'oeapp.ui.wrapped_line_edit'`.
- [ ] **Step 3: Implement** the widget and swap it in `build_modern_english_edit` (placeholder "e.g., time, season" kept); update the three readers/writers.
- [ ] **Step 4: Run** `tests/test_wrapped_line_edit.py tests/test_annotation_modal.py tests/test_remembered_annotations.py tests/test_annotation_integration.py tests/test_translation_undo_keys.py`.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/wrapped_line_edit.py oeapp/ui/annotation_form_state.py oeapp/ui/dialogs/annotation_modal.py tests/test_wrapped_line_edit.py tests/test_annotation_modal.py tests/test_remembered_annotations.py && git commit -m "feat(annotate): root definition is a wrapping text area that stays one string (ADR 0029 D6)"`

---

### Task 13: `ScreenFit.dialog_size`

**Files:** Modify `oeapp/ui/screen_fit.py` (after `default_geometry`, ~78-100); create `tests/test_screen_fit_dialog.py`.

**Interfaces:**
- Produces: `ScreenFit.dialog_size(self, preferred: QSize, *, ceiling_width: int | None = None) -> QSize` = width `min(preferred.width, ceiling_width or inf, int(avail.width * DEFAULT_FRACTION))`, height `min(preferred.height, int(avail.height * DEFAULT_FRACTION))`; the fraction is the existing `ScreenFit.DEFAULT_FRACTION` (0.9); add no new constant.

- [ ] **Step 1: Failing tests**

```python
def test_dialog_size_caps_to_ninety_percent_of_available_height():
    fit = ScreenFit(QRect(0, 0, 1280, 700)); assert fit.dialog_size(QSize(560, 760)) == QSize(560, 630)
def test_dialog_size_honours_ceiling_width_and_leaves_small_dialogs_alone():
    assert ScreenFit(QRect(0,0,1920,1080)).dialog_size(QSize(1000, 500), ceiling_width=820) == QSize(820, 500)
def test_dialog_size_never_exceeds_the_screen_on_tiny_displays(): ...
```

- [ ] **Step 2: Run to fail.** Expected: `AttributeError: 'ScreenFit' object has no attribute 'dialog_size'`.
- [ ] **Step 3: Implement.** Docstring contract; `#:` on the new constant.
- [ ] **Step 4: Run to pass.**
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/screen_fit.py tests/test_screen_fit_dialog.py && git commit -m "feat(ui): ScreenFit.dialog_size for screen-bound dialogs (ADR 0029 D7)"`

---

### Task 14: Annotate dialog layout (Grammar, Meaning, Review, footer, scrolling)

**Files:** Modify `dialogs/annotation_modal.py` (93-96 constants, 231-265 `build`, 339-573 section builders, `_update_status_label`), `dialogs/pos_form_system.py` (`AnnotationPosFormManager.select`, 372-397), `oeapp/themes/default.qss` (`#section_heading`); tests `test_annotation_modal.py`.

**Interfaces:**
- Consumes: `ScreenFit.dialog_size`, `WrappedLineEdit`.
- Produces on `AnnotationModal`: `DIALOG_PREFERRED: Final[QSize] = QSize(560, 760)`, `DIALOG_CEILING_WIDTH: Final[int] = 820` (replace `DIALOG_WIDTH/HEIGHT`, no `resize(500, 600)`); structure: header (token or idiom header, `status_label`) pinned above; a `QScrollArea` (`body_scroll`, `widgetResizable`, horizontal scrollbar off) holding three sections headed by `QLabel`s of `objectName` `section_heading` with texts `Grammar`, `Meaning`, `Review` (no `QGroupBox`); the footer pinned below. Grammar holds `pos_combo` and the dynamic form in `fields_group` (a `QWidget`, kept name; `AnnotationPosFormManager` still receives `fields_group.layout()`); Meaning is a `QFormLayout` with rows `Root` (`root_edit`), `Root definition` (`modern_english_edit`), `Sense in this instance` (`sense_edit`, placeholder text kept); Review holds `confidence_slider`, `confidence_label` and `todo_check` ("TODO (needs review)", same widget and field). Footer: `clear_button` ("Clear all", `variant="danger-text"`), `save_as_preset_button` ("Save as preset"), stretch, `cancel_button` (`variant="secondary"`), `apply_button` ("Apply", `variant="primary"`, default). Kept as is: idiom header buttons, `_update_status_label`, `AnnotationModalShortcuts` (single-letter POS keys, `Enter`, `Ctrl+S`, `Escape`), Remember mode disabling confidence, TODO, sense and presets.
- `AnnotationPosFormManager.select` configures each new grammar `QFormLayout`: `setHorizontalSpacing(12)`, `setVerticalSpacing(8)`, `setFieldGrowthPolicy(AllNonFixedFieldsGrow)`, `setRowWrapPolicy(DontWrapRows)`, `setLabelAlignment(AlignLeft | AlignVCenter)`, and `LABEL_COLUMN_WIDTH: Final[int] = 88` as each label's minimum width. The preset-dialog managers (`PresetPosFormManager`) are unchanged.

- [ ] **Step 1: Failing tests**

```python
def test_sections_are_grammar_meaning_review_without_group_boxes(modal):
    assert [l.text() for l in modal.findChildren(QLabel, "section_heading")] == ["Grammar", "Meaning", "Review"]
    assert modal.findChildren(QGroupBox) == []
def test_grammar_form_is_one_column_with_pinned_spacing(modal):
    modal._select_pos_by_key("V"); form = modal.fields_group.layout().itemAt(0).layout()
    assert (form.horizontalSpacing(), form.verticalSpacing()) == (12, 8)
    assert form.fieldGrowthPolicy() == QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
    assert form.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows
    assert all(form.itemAt(i, QFormLayout.ItemRole.LabelRole).widget().minimumWidth() >= 88 for i in range(form.rowCount()))
def test_meaning_rows_order_and_labels(modal): ...                           # Root, Root definition, Sense in this instance
def test_review_has_slider_and_todo_toggle_bound_to_same_field(modal): ...   # todo_check checked -> from_modal().todo True
def test_footer_buttons_order_and_variants(modal):
    assert [b.text() for b in footer_buttons] == ["Clear all", "Save as preset", "Cancel", "Apply"]
    assert modal.apply_button.property("variant") == "primary" and modal.clear_button.property("variant") == "danger-text"
def test_fits_a_1280x720_screen_and_scrolls_instead_of_growing(modal_factory, monkeypatch):
    monkeypatch.setattr(ScreenFit, "for_widget", classmethod(lambda cls, w: ScreenFit(QRect(0, 0, 1280, 700))))
    modal = modal_factory(); modal._select_pos_by_key("V"); modal.show()
    assert modal.height() <= 630 and modal.body_scroll.verticalScrollBar().maximum() > 0
    assert modal.apply_button.geometry().bottom() <= modal.height()          # footer stays visible
def test_width_never_exceeds_ceiling_on_a_wide_screen(modal_factory): assert modal.width() <= 820
def test_remember_mode_still_disables_confidence_todo_sense_and_presets(...): ...   # existing test_remembered_annotations coverage plus todo_check
def test_idiom_header_status_summary_shortcuts_ctrl_s_and_pos_keys_still_work(...): ...
def test_clear_all_resets_and_root_definition_is_cleared(modal): ...
```

- [ ] **Step 2: Run to fail.** Expected: FAIL (`AssertionError: [] != ['Grammar', ...]`).
- [ ] **Step 3: Implement.** Replace `build_pos_section` / `build_pos_dynamic_section` / `build_metadata_section` with `build_grammar_section`, `build_meaning_section`, `build_review_section` (each <= 60 lines) plus `build_body_scroll`; `build` sets `self.resize(ScreenFit.for_widget(self).dialog_size(self.DIALOG_PREFERRED, ceiling_width=self.DIALOG_CEILING_WIDTH))` and `setMinimumSize` via `bound_minimum`. Add the heading rule to `default.qss`.
- [ ] **Step 4: Run** `tests/test_annotation_modal.py tests/test_remembered_annotations.py tests/test_annotation_integration.py tests/test_annotation_preset_management_dialog.py`.
- [ ] **Step 5: Help, Gate G, `graphify update .`, commit.** `annotation-guide.md`: the three sections, Root definition wraps and Enter applies, no fixed size, Clear all. `git add oeapp/ui/dialogs/annotation_modal.py oeapp/ui/dialogs/pos_form_system.py oeapp/themes/default.qss oeapp/help/topics/annotation-guide.md tests/test_annotation_modal.py && git commit -m "feat(annotate): Grammar, Meaning, Review sections in a scrolling dialog (ADR 0029 D5, D7)"`

---

### Task 15: "Apply preset ▾" menu button

**Files:** Modify `dialogs/annotation_modal.py` (`build_preset_selection` ~383-408, `_update_preset_dropdown` ~717-795, `_on_preset_apply` ~801-827, `_on_pos_changed`); tests `test_annotation_modal.py` (`test_presets_apply` ~506, `test_save_as_preset_uses_injected_main_window_parent` ~629), `test_remembered_annotations.py`.

**Interfaces:**
- Produces: `apply_preset_button: QToolButton` (text "Apply preset ▾", InstantPopup, `preset_menu: QMenu`); `_update_preset_menu() -> None` (replaces `_update_preset_dropdown`/`_refresh_preset_dropdown`; lists `AnnotationPresetService.get_presets_for_pos(pos)` for the chosen POS only, then a separator and **"Manage presets…" always last**); `_apply_preset_id(preset_id: int) -> None` (replaces `_on_preset_apply`); `_on_manage_presets() -> None` (opens `AnnotationPresetManagementDialog(parent=main_window or self)` as Tools > "POS Presets…" does, then refreshes). The button is disabled with no POS and in Remember mode; `preset_combo` is removed. "Save as preset" keeps today's rule (enabled only for the POS codes the preset dialog supports: N, V, A, R, D; disabled with no POS and in Remember mode). Tools > "POS Presets…" is untouched.

- [ ] **Step 1: Failing tests**

```python
def test_menu_lists_only_presets_for_the_chosen_pos_then_manage_last(modal, db_session):
    save_preset(name="Noun A", pos="N"); save_preset(name="Verb A", pos="V")
    modal._select_pos_by_key("N"); qtbot.waitUntil(lambda: "Noun A" in texts(modal.preset_menu))
    assert texts(modal.preset_menu) == ["Noun A", "Manage presets…"] and "Verb A" not in texts(modal.preset_menu)
def test_choosing_a_preset_applies_it(modal, db_session): ...               # rewrite of test_presets_apply: gender combo == "Masculine (m)"
def test_pos_without_presets_shows_only_manage_presets(modal): ...          # e.g. adverb
def test_button_disabled_without_pos_and_in_remember_mode(modal, remembered_modal): ...
def test_save_as_preset_disabled_until_pos_chosen_and_enabled_after(modal): ...
def test_manage_presets_opens_dialog_with_main_window_parent_and_refreshes_menu(modal, monkeypatch): ...
def test_switching_pos_rebuilds_the_menu(modal): ...
def test_tools_menu_pos_presets_action_still_exists(window): ...
```

- [ ] **Step 2: Run to fail.** Expected: FAIL (`AttributeError: 'AnnotationModal' object has no attribute 'preset_menu'`).
- [ ] **Step 3: Implement.** `showEvent` still refreshes through `QTimer.singleShot(0, self._update_preset_menu)`; SQLAlchemy errors disable the button as `_update_preset_dropdown` did.
- [ ] **Step 4: Run** the annotation, remembered and preset tests.
- [ ] **Step 5: Gate G, commit.** `git add oeapp/ui/dialogs/annotation_modal.py tests/test_annotation_modal.py tests/test_remembered_annotations.py && git commit -m "feat(annotate): Apply preset menu button with Manage presets (ADR 0029 D5)"`

---

### Task 16: Open Project restyle

**Files:** Modify `dialogs/open_project.py` (`build` ~53-80, `_add_button_box` ~100-125), `oeapp/themes/default.qss` (`QDialog#open_project_dialog QTableView` rules); tests `tests/test_open_project_dialog.py` (the `QDialogButtonBox.StandardButton.Ok` patch at ~231 stays valid). **Not modified:** `dialogs/project_list_panel.py`, `delete_project.py`.

**Interfaces:**
- Produces: dialog `objectName` `open_project_dialog`; `ok_button` text "Open" (`variant="primary"`), Cancel `variant="secondary"`; "New project" stays leftmost in the footer. Stylesheet rules (placeholders only): `::item` padding, `gridline-color: transparent`, `::item:selected` accent background and on-accent text, scoped to `#open_project_dialog`.

- [ ] **Step 1: Failing tests**

```python
def test_open_button_is_labelled_open_and_primary(build): assert dialog.ok_button.text() == "Open" and dialog.ok_button.property("variant") == "primary"
def test_new_project_is_left_and_cancel_open_are_right(build): ...            # x positions after show()
def test_columns_remain_sortable_by_name_modified_and_created(build): ...     # click each header section; order changes; model/proxy unchanged (ADR 0021)
def test_search_filter_and_select_first_match_still_work(build): ...          # existing tests cover; keep green
def test_restyle_does_not_touch_the_shared_panel(build):
    assert build().panel.table.styleSheet() == "" and build().dialog.objectName() == "open_project_dialog"   # scoping is by objectName; DeleteProjectDialog never gets that name
def test_qss_has_the_open_project_rules(): assert "#open_project_dialog" in Path("oeapp/themes/default.qss").read_text()
```
Run `git diff --exit-code -- oeapp/ui/dialogs/project_list_panel.py` as part of the step.

- [ ] **Step 2: Run to fail.** Expected: FAIL (`assert 'OK' == 'Open'`).
- [ ] **Step 3: Implement.** `self.dialog.setObjectName("open_project_dialog")`; `ok_button.setText("Open")`; set the `variant` properties and repolish; add the QSS block.
- [ ] **Step 4: Run** `tests/test_open_project_dialog.py tests/test_delete_project_dialog.py`.
- [ ] **Step 5: Help, Gate G, commit.** `start-here.md`: "**OK** stays greyed out" becomes "**Open**". `git add oeapp/ui/dialogs/open_project.py oeapp/themes/default.qss oeapp/help/topics/start-here.md tests/test_open_project_dialog.py && git commit -m "feat(ui): restyle Open Project through the stylesheet (ADR 0029 D8)"`

---

### Task 17: Guards, docs, help bundle, final verification

**Files:** Create `tests/test_chrome_guards.py`; modify `doc/source/changelog.rst`, `doc/source/architecture/adr_0029_chrome_dock_dialogs.rst`, `CONTEXT.md`, `oeapp/help/topics/*.md` (final pass), regenerated `oeapp/help/assets/*` and `oeapp/help/macos/AengliscToolkit.help/...`.

- [ ] **Step 1: Guard tests (write first)**

```python
NEW = ["search_scope", "section_navigator", "breadcrumb_bar", "search_field", "main_toolbar", "token_actions", "wrapped_line_edit"]
def test_new_modules_never_call_set_style_sheet(): ...                      # ADR 0026 D3
def test_new_modules_do_not_use_the_runtime_session(): ...
def test_no_combo_reads_remain():                                           # grep over oeapp/ and tests/: no chapter_combo, section_combo, search_scope_combo, currentText() of a scope
def test_chrome_qss_selectors_exist(): ...                                   # main_toolbar, search_field, scope_chip, breadcrumb_segment, dock_title, section_heading, details_edit, open_project_dialog
def test_other_dialogs_have_no_local_chrome_overrides(): ...                 # D9: restore, backups, settings... no new setStyleSheet beyond Plan 1's count recorded in T0
```
- [ ] **Step 2: Run to fail,** then fix what it finds. Expected before fixes: only a deliberately missing selector fails; otherwise pass.
- [ ] **Step 3: Docs.** Changelog bullet under the unreleased heading (confirm the version heading first; never invent a number): one toolbar, Go menu, Shift+Enter, Edit annotation, Annotate dialog, Open Project. ADR 0029 gets a short "Implementation notes" section: the `full_translation_window.py` sentence is corrected (it does not read the root definition), the cap of 8 lines, `location_changed` signal, ⋯ disabled for idioms, the toggle is the styled `todo_check`. `CONTEXT.md`: terms **Section Navigator** and **Search Scope**; the TODO Marker term is untouched. Final read of every topic touched in T6-T16 for stale words ("combo", "dropdown" for scope, "OK").
- [ ] **Step 4: Rebuild help (last).** `git status --short oeapp/help` first; then `make help-assets && .venv/bin/python scripts/build_macos_helpbook.py`; then `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_edit_menu.py tests/test_build_macos_helpbook.py tests/test_help_paths.py tests/test_help_center_dialog.py -q`. Expected: pass (`test_edit_menu.py` reads the generated keybindings pages).
- [ ] **Step 5: Quality gates and suite.** Gate G over every Python file touched since T0 (`git diff --name-only master`), `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`, `graphify update .`, `.venv/bin/sphinx-build -q -b dummy doc/source <scratchpad>/sphinx-out`. Expected: T0 baseline plus new tests, zero new failures, no warning naming `adr_0029`.
- [ ] **Step 6: Manual mutants (restore each with `git checkout -- <file>`).** (a) `previous_section` stops at the chapter start (cross-boundary test fails); (b) drop the `Shift` branch in `SearchLineEdit` (T7 double-fire test fails); (c) `WrappedLineEdit.keyPressEvent` calls `super()` (newline test fails); (d) `Ctrl+}` alternate removed (key test fails); (e) `dialog_size` ignores the 0.9 fraction (1280x720 test fails).
- [ ] **Step 7: Real run.** On macOS at about 1280x720 with a multi-chapter project: toolbar fits with the dock open and long titles elide; Go shortcuts (including Command+Shift+[ ) work; Shift+Enter steps back; the Annotate dialog fits and scrolls on a Verb; Open Project looks right in light and dark. Report `unverified` for anything not seen.
- [ ] **Step 8: Commit.** `git add tests/test_chrome_guards.py doc/source/changelog.rst doc/source/architecture/adr_0029_chrome_dock_dialogs.rst CONTEXT.md oeapp/help <regenerated bundle paths> docs/superpowers/plans/2026-12-06-chrome-dock-dialogs.md && git commit -m "docs(chrome): help, changelog, ADR notes and rebuilt help bundle for ADR 0029"`

---

## Self-Review

**Spec coverage.** D1 toolbar: T4, T7, T8 (56 px, elision, search minimum, 1280 px test). D2 navigator, menus, cross-boundary, Go menu and collision check: T3, T4, T5, T6. D3 enum, chip, counter, clear, Shift+Enter, N/Shift+N/Ctrl+G/Esc, edit-mode disabling: T1, T2, T7. D4 title bar, per-POS renderers kept, 32 px DOE, superscript/subscript removed, idiom/reference/empty kept, Edit annotation, ⋯ menu, right-click order, reusable widget: T9, T10, T11. D5 sections, 88 px and 8 px form, Review toggle, kept shortcuts and Remember mode, preset menu with Manage last, Save as preset gating, footer: T14, T15. D6 widget, cap, tab, Return/Enter, paste collapse, reader migration: T12. D7 sizing and scrolling: T13, T14. D8 Open Project: T16. D9 inherit: T17 guard (Plan 1 owns the template). Consequences: help and bundle T17 (last), test rewrites T2, T5, T7, T12, T15, `token_details_sidebar` restyled not rewritten T11, Open Project sortable T16.

**Step scan.** Every task has failing test, run-to-fail with expected message, implement, run-to-pass, commit. T0 is deliberately test-free. Bodies are given only where the signature does not determine them (collapse regex, height formula, step-across-empty-chapter rule, cross-chapter emission order).

**Type consistency.** `SearchScope` (T1) is the argument type everywhere after T2; `NavEntry` tuples feed `BreadcrumbBar` (T4) and the tests in T5; `MainWindow.search_scope` is a property in T2 (combo-backed) and reads `SearchField.scope` from T7; `TokenActionMenu.LABELS` is the single order used by T10 and T11; `modern_english_edit` keeps its name through T12, T14, T15; `fields_group` keeps its name through T14.

**Review Focus.** All five items have a named pinning test: 1 in T7, 2 in T3 (and T4, T6), 3 in T12, 4 in T11, 5 in T5.

**Proportion.** Tests are named with only load-bearing assertions as code; implementation is signatures, pinned values and rules.

## ADR ambiguities and conflicts recorded here

- ADR 0029 says `full_translation_window.py` reads the root-definition widget; it does not (`build_modern_english_edit` there is the Modern English pane). T12 changes `annotation_form_state.py`, `annotation_modal.py`, `summary_text()` and tests only; T17 corrects the ADR text.
- "A cap" for the root-definition height is unspecified; T12 pins 4 minimum lines and 8 maximum.
- "TODO toggle" is implemented as the existing `todo_check` `QCheckBox` styled by Plan 1's indicator images, not a new switch widget.
- "Save as preset stays disabled until a POS is chosen": the code also disables it for POS codes the preset dialog does not support (adverb, conjunction, preposition, interjection, number); T15 keeps that stricter rule.
- The ⋯ menu repeats token-level actions; for an idiom there is no single token, so T11 disables it. The ADR does not say.
- The ADR's "same signals" for `SectionNavigator` is kept (`chapter_changed`, `section_changed`), with one added `location_changed` so the breadcrumb can refresh after silent navigation.
- Plan 1 and Plan 2 APIs are not in the repository yet; T0 verifies the names and stops if they differ.

## Review log

Adversarial review against ADR 0029, the code, and Plans 1, 2, 3 and 5. Each line is one change made to this plan.

- T0, header, constraints, T9: `ThemedWidgetMixin` lives in `oeapp/ui/mixins.py` (Plan 1 T8), not `oeapp.ui.theming`; the preflight import would have stopped the plan. Fixed the import line and the dependency sentence.
- Header, constraints, T9: Plan 1 defines `Theme.current() -> Palette` (hex-string fields), not `theme().palette`. Replaced every `theme().palette` and said to wrap fields in `QColor`.
- Constraints: `tests/test_runtime_session_freeze.py` asserts `found == ALLOWLIST` exactly; T5 deletes `ProjectUI.update_sections_for_chapter`, so its allowlist entry must go in the same commit. Added.
- Constraints: `tests/test_models_never_commit.py` fails for a new `db_session` test module that imports commands, services or dialogs and is not in `UOW_GUARDED_MODULES`. Added the rule.
- T5 files, table, steps 4-5: `tests/test_typed_run.py:349-376` calls the six deleted handlers, passes an index to `_on_chapter_changed` / `_on_section_changed` and patches `update_sections_for_chapter`; the plan never mentioned it, so the full suite would be red. Added the rewrite rows, the freeze-test edit, the extra `_open_at` / `_open_section` / `show_section_of` / `_set_combo_to_data` helpers, and replaced the wrong "81 references" count with a grep checklist.
- T6: a `Key_BraceRight` event with Shift matches neither `Ctrl+Shift+]` nor `Ctrl+}` (offscreen spike), so the planned key test would fail after implementation. Replaced it with `Key_BracketRight` plus Control and Shift; the `Ctrl+}` alternate is pinned by `shortcuts()` and the macOS run.
- T6: menu order assertion in `tests/test_menus.py` (and its `git add`) would break when Go is inserted; added. Corrected the collision audit (Plan 2 uses `Ctrl+Shift+E` and `Ctrl+Return`, not `Ctrl+E`) and recorded that the duplicate-shortcut test was run against today's window and has no duplicates.
- T7: `tests/test_typed_run.py:349` calls `_on_search_scope_changed(0)`; made the method name stay with an optional argument. Said that the global `Escape` shortcut preempts `SearchLineEdit`'s Escape handling and added tests that Escape clears exactly once and that typing `n` / `N` in the field is not swallowed.
- T4: removed the undefined `margin` in the elision test.
- T9: the divider test compared two themes and passes with no divider (the window fill already differs per theme). Pinned it to `QColor(theme().current().divider)` at the bottom pixel row.
- T11: `TokenDetailsSidebar` has no `__init__`; spelled out its `show_actions` keyword (default True, set before the base calls `build()`), made `show_actions=False` the read-only contract Plan 5 needs, removed the "Plan 5 flips it" wording, and added a pinning test.
- T12: `documentSizeChanged` belongs to the document layout and does not fire when a width change re-wraps text (spike); the height now also follows `resizeEvent`, uses `document().size().height()` as the visual line count, and a widening test was added. Recorded the spike result that Return and keypad Enter apply exactly once through the default button, and that Shift+Return does nothing.
- T13: `ScreenFit` already has `DEFAULT_FRACTION = 0.9`; dropped the duplicate `DIALOG_FRACTION`.
- T16: the delete-dialog assertion used an undefined fixture; replaced with a check on the dialog's own panel and objectName.
- T8: replaced the truncated `self.main_menu...` argument with the exact lazy lambda.
