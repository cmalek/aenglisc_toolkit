# Project List Follow-ups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the items the maintainer asked for after the ADR 0021 branch review: Enter in the Delete dialog does nothing, the "Export & Delete" button shows `&` correctly, every deferred review minor is fixed, and the macOS help book is generated correctly and in sync.

**Architecture:** No new components. Task 8 touches the two dialogs, the panel, the model and their tests. Task 9 touches the help-book build script, the help topic text and the generated help assets.

**Tech Stack:** PySide6, pytest + pytest-qt (offscreen), `scripts/build_macos_helpbook.py`, `scripts/build_help.py`.

**Spec:** `doc/source/architecture/adr_0021_project_list_model_and_proxy.rst` (Accepted). Follow-up of `docs/superpowers/plans/2026-11-29-project-list-model-proxy.md`.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; never bare `cd` (run from the repo root with repo-relative paths); never `git stash`; never stage anything under `graphify-out/`.
- Docstring contract (AGENTS.md): Napoleon docstrings on non-test code, with `Side Effects:` for real side effects; `#:` comments on class attributes, instance attributes and module globals; methods at most 60 lines.
- New or changed test files' `# ruff: noqa: ...` header lists only codes the file uses (an unused code is a new RUF100).
- `tests/test_runtime_session_freeze.py` stays green; do not add session lookups.
- `make napoleon-gate` output must equal `<scratchpad>/baseline_napoleon.txt` (18 pre-existing violations); mypy stays at "Found 16 errors in 4 files"; ruff findings in `tests/test_runtime_session_freeze.py` (5 x S101) are pre-existing.
- Mocking rules for the dialog tests: `mock_main_window.app_context` is a real `AppContext` routing to `main_window.messages.*` (MagicMocks); `setWindowTitle` and `load_project` are MagicMocks; assert on calls.
- Stage and commit only the files a task names.

---

### Task 8: Enter in Delete, `&&`, and the deferred code and test minors

**Files:**
- Modify: `oeapp/ui/dialogs/delete_project.py`, `oeapp/ui/dialogs/open_project.py`, `oeapp/ui/dialogs/project_list_panel.py`, `oeapp/models/qt/project_table_model.py`
- Modify: `tests/test_delete_project_dialog.py`, `tests/test_open_project_dialog.py`, `tests/test_project_list_panel.py`, `tests/test_project_table_model.py`, `tests/test_qt_selection_assumptions.py`

**Interfaces:**
- Consumes: the existing panel API (`ProjectListPanel`, `selected_project_id`, `selection_changed`, `reload`, ...). Do not change the panel's public API.
- Produces: no new public API.

- [ ] **Step 1: Write failing tests** for the two behaviour changes:
  - `test_enter_in_delete_dialog_does_nothing` (tests/test_delete_project_dialog.py): `dialog.dialog.show()`, select a project, `QTest.keyClick(panel.filter_edit, Qt.Key.Key_Return)` and the same on `panel.table`; `QMessageBox.exec` is patched to fail if called; the dialog stays visible, no project is deleted, `export_delete_button` and `delete_button` are not clicked. Also a test that Esc still closes it (first Esc with empty filter text rejects). Prove the test can fail: against the unmodified code the Enter closes the dialog (default Cancel button) — record that RED in the report.
  - `test_export_delete_button_shows_ampersand`: the visible text of the Export button is `"Export & Delete"` — assert the button's `text()` equals `"Export && Delete"` (Qt's escape for a literal ampersand), so no mnemonic is created.
- [ ] **Step 2: Implement.**
  - `delete_project.py` `_add_button_box`: set `setAutoDefault(False)` and `setDefault(False)` on the Cancel, `Export && Delete` and `Delete` buttons so no button is the default and Enter does nothing; change the Export button text to `"Export && Delete"`. Docstring `Side Effects:` where applicable. Add the missing `#:` comments for `self.dialog`, `self.layout`, `self.export_delete_button`, `self.delete_button` (instance attributes assigned in `build`/`_add_button_box`; follow the file's/AGENTS.md convention for where `#:` goes).
  - `open_project.py`: the `_update_ok_enabled` docstring gets a `Side Effects:` section.
- [ ] **Step 3: Fix the model minors** in `oeapp/models/qt/project_table_model.py`: convert aware datetimes to UTC before formatting in `ProjectRow.values()` (so display and sort agree for aware values; naive values are read as UTC and unchanged); parenthesise the `(normalize_old_english(row.name) or "") if column == 0 else None` expression (or use an early `if column != 0: return None`); type `parent` as `QObject | None` instead of `Any`; remove the duplicate `_DATE_FORMAT` (keep the public `DATE_FORMAT`). Tests (tests/test_project_table_model.py): the aware-datetime sort test uses a non-UTC offset (e.g. `timezone(timedelta(hours=5))` with a shifted wall time) so it fails without the `astimezone` conversion; add a display test that an aware `+05:00` datetime shows the UTC wall time. Mutation-check both (remove the conversion, see the tests fail, restore).
- [ ] **Step 4: Fix the panel minors** in `oeapp/ui/dialogs/project_list_panel.py` and its tests:
  - `reload()`: document in its docstring `Raises:` that a failing `Project.list` propagates and leaves the previous rows and selection untouched (the dialogs do not catch it); keep behaviour. Remove the redundant `clearSelection()` after the model reset only if a test proves the reset already clears it; otherwise keep it and add a one-line comment saying why.
  - tests/test_project_list_panel.py: replace the deprecated `QApplication.setActiveWindow` with `dialog.activateWindow()` plus `qtbot.waitActive(dialog)` if that works offscreen (try it; if it does not, keep the filtered deprecation and note why in a comment); the "Alpha selected, type beta" assertion must prove the clear step (use a case where Qt's neighbour is not row 0, so the assert fails without the clear policy; mutation-check it); add the negative D6 focus test (focus stays on the table when a filter change leaves the table visible); fix the `_at` helper's odd datetime round-trip (a plain naive `datetime(...)` with an inline justified `# noqa: DTZ001`, or a one-line comment) and type `_make`'s return as `dict[str, int]`.
- [ ] **Step 5: Fix the dialog test minors.**
  - tests/test_open_project_dialog.py: the Enter test asserts `not dialog.ok_button.isEnabled()` before its first Enter; the accept/cancel tests that build via `execute()` register the dialog with `qtbot.addWidget` (or an equivalent cleanup in a patched `build`); the `_at` helper gets the same clean-up as the panel test.
  - tests/test_delete_project_dialog.py: replace `test_disabled_delete_buttons_do_nothing_when_clicked` (it only proves Qt ignores clicks on a disabled button) with a test of the dialog's own guard: call `dialog._delete_project()` and `dialog._export_and_delete()` directly with nothing selected and assert the warning is shown, no confirmation dialog appears, nothing is exported or deleted.
  - tests/test_qt_selection_assumptions.py: `test_filter_moves_selection_to_neighbour` filters so two or more rows remain visible (e.g. select Beta, filter on a string that keeps Alpha and Gamma) and asserts which one Qt selects; the Tab and Ctrl+click tests gain real-event variants (`QTest.keyClick(view, Qt.Key.Key_Tab)` focus-in with `setFocus` in a shown widget; `QTest.mouseClick` with `Qt.KeyboardModifier.ControlModifier` on the selected row) that assert the same facts, keeping the existing model-level tests; the reset test also asserts `selectedRows() == []`. If a real-event variant cannot be made reliable offscreen, say so in the report and keep the model-level test (do not add a flaky test).
- [ ] **Step 6: Verify.** Run the five touched test files plus `tests/test_runtime_session_freeze.py`; ruff check and `ruff format --check` on every touched file; `mypy` on `project_table_model.py`, `project_list_panel.py`, `delete_project.py`, `open_project.py`; the napoleon gate against the baseline; then the full suite once. Mutation-check: with `setAutoDefault(False)`/`setDefault(False)` removed the Enter test fails; with the model's aware conversion removed the two model tests fail. Restore after each mutation.
- [ ] **Step 7: Commit** the touched files by name: `git commit -m "fix: Enter does nothing in Delete; Export && Delete; tighten tests and model per final review"`.

---

### Task 9: macOS help book, help wording

**Files:**
- Modify: `scripts/build_macos_helpbook.py`
- Modify: `oeapp/help/topics/start-here.md`, `oeapp/help/topics/keybindings.md` only if the keybinding source of truth needs it (see Step 1)
- Regenerate: `oeapp/help/assets/*` and `oeapp/help/macos/AengliscToolkit.help/**`
- Test: a new test for the script (e.g. `tests/test_build_macos_helpbook.py`) and the existing `tests/test_edit_menu.py`, `tests/test_help_paths.py`, `tests/test_help_center_dialog.py`

**Interfaces:**
- Consumes: the shipped Delete behaviour from Task 8 (Enter does nothing there).
- Produces: a `build_macos_helpbook.py` that reproduces the committed macOS `keybindings.html` (with its `Command+` keys) from its sources, so a help build no longer clobbers it.

- [ ] **Step 1: Understand the current macOS keybindings page.** The committed `oeapp/help/macos/.../en.lproj/keybindings.html` differs from `oeapp/help/assets/keybindings.html` only in hand-written macOS key names (e.g. `Command+Shift+D` where assets has `Ctrl+Shift+D`; `Command+Z` or `Alt+Backspace` where assets has `Ctrl+Z` or `Alt+Backspace`; the `Cmd+C / Ctrl+C` rows and `Ctrl+S`, `Ctrl+E` are unchanged). Read `tests/test_edit_menu.py` (`MACOS_KEYBINDINGS`, `MACOS_FROZEN`, `test_keybindings_list_frozen_bindings`) and `git log -p --follow oeapp/help/macos/AengliscToolkit.help/Contents/Resources/en.lproj/keybindings.html` plus `oeapp/help/topics/keybindings.md` to learn exactly which rows are macOS-specific and what rule produces them. Write down the rule in your report.
- [ ] **Step 2: Write a failing test** (new file) that runs the script's page-generation step into a temporary directory (parameterise the output dir; do NOT write into the repo from the test) and asserts: (a) every `assets/*.html` page is present in the output; (b) the macOS `keybindings.html` equals the committed macOS file's content (i.e. contains the `Command+` rows the tests freeze); (c) pages other than `keybindings.html` are byte-identical to `assets/`. It must fail against the current script (which copies `assets/keybindings.html` verbatim).
- [ ] **Step 3: Fix the script.** Make `build_macos_helpbook.py` produce the macOS `keybindings.html` by applying the rule from Step 1 (a small, explicit, documented substitution table or function applied while copying `keybindings.html`; if the correct design is to give `keybindings.md` a macOS column rendered by `scripts/build_help.py` instead, choose the smaller of the two and say why; do not hand-edit generated files). Keep `main()`'s behaviour otherwise. Docstrings per the contract.
- [ ] **Step 4: Regenerate and sync.** `make help-assets`, then `.venv/bin/python scripts/build_macos_helpbook.py`. Verify with `git diff --stat` that the macOS `keybindings.html` is now byte-identical to HEAD (not clobbered), and that `remembered-annotations.html`, `troubleshooting.html` and `search.helpindex` now match `assets/` (they were stale). Run `.venv/bin/pytest tests/test_edit_menu.py tests/test_help_paths.py tests/test_help_center_dialog.py tests/test_build_macos_helpbook.py -q -p no:cacheprovider` (use a 300 s timeout).
- [ ] **Step 5: Help wording.** In `oeapp/help/topics/start-here.md` section "Opening and Deleting Projects": say "Typing a name highlights the first match when nothing is highlighted yet" and that a project you have already clicked stays highlighted while it still matches; say "the most recently changed project is first" (the default sort is Last Modified) instead of "newest"; say the message "replaces the list" (not "above the list"); say Esc works from the list as well as the box; mention that the filter also ignores the dots on `ċ` and `ġ`; add a sentence that in Delete pressing Enter does nothing, so you must click Delete or Export & Delete. Keep the tone and length. Then re-run Step 4's two build commands and confirm only expected files changed (`start-here.html` in assets and macOS, `search.helpindex`, `.qch`/`.qhc`, the synced macOS pages, `keybindings.html` unchanged).
- [ ] **Step 6: Update the changelog** (`doc/source/changelog.rst`, 1.3.0 unreleased): add a bullet that pressing Enter in the Delete dialog no longer closes it, and under whichever heading fits the existing style note that the macOS help book now shows macOS shortcuts and includes the new section in search. Keep to plain user words.
- [ ] **Step 7: Verify and commit.** Full suite once; ruff, format, mypy on `scripts/build_macos_helpbook.py` and the new test; napoleon gate vs baseline. Commit by name the script, the new test, `start-here.md`, `changelog.rst`, and the regenerated help directories (`oeapp/help/assets`, `oeapp/help/macos`): `git commit -m "fix: macOS help book keeps macOS shortcuts and syncs; help wording"`. Never stage `graphify-out/`.
