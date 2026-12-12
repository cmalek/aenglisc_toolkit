# Edit Project Dialog (Scriptorium) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Edit Project dialog in the Scriptorium design (heading, label-above fields, Notes that fills the height, footer with Cancel and Save), keeping the same four fields and save behaviour.

**Architecture:** `EditProjectDialog` stays a builder object owning a `QDialog` (object name `edit_project_dialog`). Source and Notes stay `QTextEdit` (rich paste off) so proportional line height works; a small helper applies it without breaking undo. All colours come from scoped QSS and existing `Palette` roles; fonts are set in code.

**Tech Stack:** PySide6 6.12 (Fusion style), `oeapp/themes/default.qss`, pytest-qt (offscreen).

**Spec:** `doc/source/architecture/adr_0035_scriptorium_edit_project_dialog.rst` (Accepted). Decisions D1 to D9 and Q1 to Q7 are binding. Design brief: canvas artboards `EditProject` and `EditProjectLight`.

## Global Constraints

- Public builder API unchanged: `EditProjectDialog(main_window, project)`, `build()`, `execute()`, `save_project()`, attributes `dialog`, `title_edit`, `source_edit`, `translator_edit`, `notes_edit`. New attributes: `save_button`, `cancel_button`, `source_help`. `button_box` is removed.
- `get_runtime_session` is called exactly once in the module, inside `save_project` (`tests/test_runtime_session_freeze.py` allowlist). No helper may call it.
- `save_project` keeps its order: blank-title error, duplicate-title error, `session.commit()`, field writes, `project.save()`, `session.commit()`; on failure `session.rollback()` and `failure_reporter.report(..., action="Edit project", text=dialog_not_saved_text("project details"), reload=False)`; on success window title, breadcrumb, "Project updated", `accept()`.
- Empty Source, Translator, Notes save as `None` after `strip()`.
- No font rules in QSS, no new `setStyleSheet`, no new `Palette` role. Every rule is scoped `QDialog#edit_project_dialog <Widget>`. Set fonts in code before `set_style_property`.
- Sizes: dialog 640 x 640 via `ScreenFit.default_geometry`; body margins 24/20/24/20, 16 px between blocks; heading Inter 18 px DemiBold `text_primary`; labels Inter 12.5 Regular `text_secondary`, 6 px to field; help line Inter 12 `muted`, word wrap; fields: radius 9, 1 px `input_border`, focus border `accent` (no glow); Title and Translator fixed height 36, padding 0 x 12; Title in `OE_FAMILY` 17 px, Translator Inter 13.5; Source padding 9 x 12, three real lines tall, line height 1.5; Notes padding 10 x 12, stretch 1, line height 1.55; footer padding 12/20, top `divider`, `toolbar` background, buttons 36 px high, Cancel `secondary`, Save `primary` and default, Inter 13.5 pt.
- Quality gate after each task's Python edits, with explicit file arguments: `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy`, `make napoleon-gate`. Docstrings follow the AGENTS.md contract (class and method docstrings, `#:` attribute comments). Methods at most 60 lines.
- Commands: `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd` for directories. Never `git add -A`; stage only the files a task names. Never stage `graphify-out`, `.bumpversion.cfg`, `pyproject.toml`, `uv.lock`, `CONTEXT.md`, `.github/`, `*.dc.html`, or the generated `full-translation-window.html` help files.
- Work on a branch `edit-project-dialog`, not `master`. **Setup (before Task 1):** `git checkout -b edit-project-dialog`, then commit the already-written ADR (`doc/source/architecture/adr_0035_scriptorium_edit_project_dialog.rst`, its `index.rst` line) and this plan with `git add` of those three files only.
- `make napoleon-gate` runs bare `python`: run it with the venv active (`source .venv/bin/activate && make napoleon-gate`).
- Qt font sizes: `QFont.setPixelSize` takes an int, so 12.5 and 13.5 are set with `setPointSizeF` (1 pt = 1 px on macOS); 18 and 17 may use `setPixelSize`.
- Widget tests that send keys or sample pixels call `use_theme("dark")` first (as the neighbouring tests do), `show()` the dialog and `qtbot.waitActive(dialog)`; offscreen, `activateWindow()` alone never activates it, `QShortcut` then does not fire and `keyClick` on a null focus widget aborts the process. Never send `Qt.KeypadModifier`.

## Review Focus

Failure modes the tasks' main tests do not obviously cover; each has a test in the task named:

1. Undo after a multi-line paste into Notes still works, and Redo is not cleared by the line-height helper (Task 1).
2. A project whose stored title is blank or whitespace opens with Save disabled and enables on typing (Task 3).
3. A title pasted with a line break or tab saves as one line (Task 3).
4. The dialog fits a 1280 x 720 screen with the Dock showing, and its minimum size is not larger than the fit (Task 2).
5. Switching dark/light while the dialog is open keeps the fonts set in code and the field and footer colours (Task 4).
6. The first Cmd+Z after opening is not swallowed by the helper's initial formatting pass (Task 1).

---

### Task 1: Line-height helper

**Files:**
- Create: `oeapp/ui/line_height.py`
- Test: `tests/test_line_height.py`

**Interfaces:**
- Produces: `apply_line_height(edit: QTextEdit, factor: float) -> None` (a shared UI helper in `oeapp/ui/`, not dialog-specific).

- [ ] **Step 1: Write the failing tests** in `tests/test_line_height.py` (use `qtbot`, a `QTextEdit` shown at 300 px wide, `setAcceptRichText(False)`, Inter-like default font):
  - `test_set_plain_text_gets_proportional_height`: after `apply_line_height(edit, 1.5)` then `setPlainText("a\nb")`, every block's `blockFormat().lineHeight()` is `150.0` and `lineHeightType()` equals `QTextBlockFormat.LineHeightTypes.ProportionalHeight.value` (an int); block 1's top is at least 1.4 x the unformatted block height below block 0's (compare against a second plain `QTextEdit`; assert ratios, not pixels).
  - `test_typing_new_block_gets_height`: `QTest.keyClicks(edit, "x")`, `keyClick(Enter)`, `keyClicks("y")`; all blocks formatted.
  - `test_paste_multiline_formats_all_new_blocks`: `edit.insertPlainText("1\n2\n3\n4")`.
  - `test_undo_redo_survive_multiline_paste`: type "a", `insertPlainText("1\n2\n3")`, `edit.undo()` restores "a"; `edit.redo()` restores the pasted text; a second `undo()` still works. This is the failing test for the undo hazard in ADR D3.
  - `test_only_changed_blocks_are_touched`: with 50 formatted blocks, typing one character adds exactly one undo step (`document().availableUndoSteps()` grows by 1) and `document().revision()` grows by 1.
  - `test_no_undo_step_after_apply`: after `setPlainText` then `apply_line_height`, `document().availableUndoSteps() == 0` and `isModified()` is false (the first Cmd+Z in the dialog must not be a no-op).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_line_height.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `apply_line_height(edit, factor)`** in `oeapp/ui/line_height.py`. Format the whole document once on call, with undo disabled and signals blocked, restoring both and the modified flag afterwards (precedent: `OldEnglishTextEdit._apply_line_height`). Connect `edit.document().contentsChange(position, removed, added)`; with a re-entrancy flag, walk blocks from `findBlock(position)` to `findBlock(position + added)`, and for each block whose `lineHeight()` differs from `factor * 100`, merge a proportional format through a `QTextCursor` between `joinPreviousEditBlock()` and `endEditBlock()`. Never touch blocks outside the range. Module docstring cites ADR 0035 D3.
- [ ] **Step 4: Run** the tests; expected PASS. Run the quality gate on both files.
- [ ] **Step 5: Commit** `git add oeapp/ui/line_height.py tests/test_line_height.py && git commit -m "feat(ui): undo-safe proportional line height helper (ADR 0035 D3)"`.

### Task 2: Dialog structure, fonts, QSS and sizing

**Files:**
- Modify: `oeapp/ui/dialogs/edit_project.py`, `oeapp/themes/default.qss`
- Test: `tests/test_edit_project_dialog.py` (extend)

**Interfaces:**
- Consumes: `apply_line_height` (Task 1), `ScreenFit`, `set_style_property`, `OE_FAMILY` from `oeapp.ui.theming`.
- Produces: the builder with methods `_create_layout`, `_build_heading`, `_build_title_block`, `_build_source_block`, `_build_translator_block`, `_build_notes_block`, `_build_footer`; constants `DIALOG_WIDTH = 640`, `DIALOG_HEIGHT = 640`; attributes `save_button`, `cancel_button`, `source_help`; `QDialog` object name `edit_project_dialog`.

- [ ] **Step 1: Write failing tests** (keep every existing test passing, including the attribute and persistence tests):
  - `test_dialog_object_name_and_window_title`: `objectName() == "edit_project_dialog"`, `windowTitle() == "Edit Project"`.
  - `test_heading_and_labels`: a `QLabel` with text "Edit project" (pixel size 18, DemiBold); labels "Title", "Source", "Translator", "Notes" are buddies of their fields; `source_help.text()` equals "Shown under the title in the full translation and in exported PDFs." and `wordWrap()` is true.
  - `test_fields_types_and_heights`: `title_edit`, `translator_edit` are `QLineEdit` with `height() == 36` after show; `source_edit`, `notes_edit` are `QTextEdit` with `acceptRichText() is False`; placeholders are the three old strings; the title font family is `OE_FAMILY` at pixel size 17.
  - `test_source_shows_three_lines`: three lines of text give a vertical scrollbar maximum of 0; four lines give more than 0. The height is derived from a laid-out document, not a hand formula.
  - `test_accessibility`: each field's `accessibleName()` is its label text; `source_edit.accessibleDescription()` equals the help line text (ADR D6).
  - `test_qss_block_is_scoped_and_font_free`: every rule in the Edit Project QSS block starts with `QDialog#edit_project_dialog` and none contains `font`; the template renders in both themes (follow the Remembered dialog's guard test in `tests/test_remembered_annotations_dialog.py`).
  - `test_horizontal_scrollbar_hidden`: a long unbroken Notes line does not show a horizontal scrollbar.
  - `test_notes_takes_extra_height`: after `use_theme("dark")` and show at 640 x 640, record `notes_edit.height()`, `dialog.resize(640, 800)`, process events; it grew by at least 150 and Source height did not change.
  - `test_notes_scrollbar_only_when_needed`: empty notes: vertical scrollbar not visible; 200 lines: visible.
  - `test_fits_1280x720`: monkeypatch `ScreenFit.for_widget` to return `ScreenFit(QRect(0, 25, 1280, 650))`; after show `dialog.height() <= 650` and `dialog.minimumSize()` is within the available area.
  - `test_footer_buttons`: `save_button.text() == "Save"`, `cancel_button.text() == "Cancel"`, variants `primary` and `secondary`, `save_button.isDefault()`, fixed height 36, all `autoDefault()` false.
- [ ] **Step 2: Run** the file; new tests FAIL.
- [ ] **Step 3: Rebuild `edit_project.py`** (assign object names `edit_heading`, `edit_label`, `edit_help`, `edit_source`, `edit_notes`, `edit_project_footer` for QSS; set the dialog's minimum size at the *end* of `build()`, after all widgets exist): replace `build()` with the named methods above. `_create_layout` creates the dialog, sets the object name, the fit (as `RememberedAnnotationsDialog.showEvent` does but computed in `build()` from `ScreenFit.for_widget(self.main_window)`; call `dialog.resize` with `default_geometry(...).size()` and set the minimum to the layout's minimum bounded by the fit), the outer zero-margin `QVBoxLayout`, and the body layout (24/20/24/20, spacing 16). Each `_build_*_block` adds label, 6 px gap, field (and the help line for Source). Fonts via `QFont` (fractional sizes with `setPointSizeF`) before `set_style_property`; Title uses `QFont(OE_FAMILY)` with `setPixelSize(17)`. Source height is measured by laying out a 3-line document in the field's font and line height, then adding padding, border and the document margin (a hand formula was shown to be about 5 px short). Call `apply_line_height(source_edit, 1.5)` and `(notes_edit, 1.55)`, `setAcceptRichText(False)`, `setTabChangesFocus(True)` on both. Footer per Global Constraints; wire Cancel to `dialog.reject` and Save to `save_project`.
- [ ] **Step 4: Add the QSS block** (one comment header citing ADR 0035) to `default.qss`, all scoped `QDialog#edit_project_dialog`: heading, label, help colours; `QLineEdit, QTextEdit` radius 9 with the Title/Translator `padding: 0 12px` and Source/Notes paddings by object name (`#edit_source`, `#edit_notes`); hover and focus borders; the thin scrollbar rules copied from the Remembered block (10 px track, `chip` handle radius 4, `hover_border` hover, no arrows); `QFrame#edit_project_footer` with `toolbar` and top `divider`; footer primary and secondary radius 9, padding 0 18px, secondary transparent.
- [ ] **Step 5: Run** the file and `tests/test_runtime_session_freeze.py tests/test_undo_navigation.py tests/test_append_text_dialog.py -q`; expect PASS. Quality gate on the changed `.py` files.
- [ ] **Step 6: Commit** `git add oeapp/ui/dialogs/edit_project.py oeapp/themes/default.qss tests/test_edit_project_dialog.py && git commit -m "feat(ui): Scriptorium Edit Project dialog layout (ADR 0035)"`.

### Task 3: Behaviour (Save state, keyboard, single-line titles)

**Files:**
- Modify: `oeapp/ui/dialogs/edit_project.py`
- Test: `tests/test_edit_project_dialog.py` (extend)

**Interfaces:**
- Consumes: Task 2's attributes.
- Produces: `single_line(text: str) -> str` (module function); `EditProjectDialog._update_save_state() -> None`; `EditProjectDialog._try_save() -> None`.

- [ ] **Step 1: Write failing tests:**
  - `test_single_line_table`: `single_line("a\nb") == "a b"`, `"a \t b"` -> `"a b"`, `"a\r\n\r\nb"` -> `"a b"`, `"  x  "` -> `"x"`, `"a  b"` stays `"a  b"`, `""` -> `""`.
  - `test_save_disabled_until_title`: with a project named "X": enabled; `setText("")` and `setText("   ")` disable; `setText("Y")` enables.
  - `test_blank_stored_title_opens_disabled`: project name `"  "` (set directly on the row) opens with Save disabled; typing enables; saving works.
  - `test_ctrl_enter_saves_from_each_field` (parametrised over the four fields): show the dialog, `activateWindow`, focus the field, change the title, `QTest.keyClick(field, Qt.Key_Return, Qt.ControlModifier)` after `qtbot.waitActive(dialog)`; project saved, dialog finished; no newline inserted in Source or Notes. Repeat with `save_button.setDefault(False)` so the shortcut, not the default button, does the saving. With a blank title the key does nothing. Assert two shortcuts (`Ctrl+Return`, `Ctrl+Enter`) exist; there is no keypad-Enter test, because the keypad modifier clicks the default button even with no shortcut.
  - `test_enter_in_source_and_notes_inserts_newline` and `test_enter_in_title_saves` (Return in Title clicks Save; with a blank title nothing).
  - `test_return_on_cancel_clicks_save`: documents ADR D4 behaviour.
  - `test_esc_cancels_without_saving`.
  - `test_tab_order`: focus Title, press Tab four times, assert the focus widget sequence Source, Translator, Notes, Cancel, then Save (offscreen window active); Shift+Tab reverses.
  - `test_title_has_focus_on_open_without_selection`: `title_edit.hasFocus()` after show, `selectedText() == ""` and the caret is at the end.
  - `test_pasted_linebreak_saves_one_line`: title `"Old\nTitle"` and translator `"A\tB"` save as `"Old Title"` and `"A B"`.
  - `test_existing_values_round_trip`: source/notes with newlines are saved unchanged except `strip()`.
- [ ] **Step 2: Run**; new tests FAIL.
- [ ] **Step 3: Implement.** `single_line(text)` uses `re.sub(r"\s*[\r\n\t]\s*", " ", text).strip()`. Connect `title_edit.textChanged` to `_update_save_state` (`save_button.setEnabled(bool(title_edit.text().strip()))`) and call it once at the end of `build()`. Create two `QShortcut`s (`"Ctrl+Return"`, `"Ctrl+Enter"`) on the dialog with `Qt.ShortcutContext.WidgetWithChildrenShortcut`, both calling `_try_save` (calls `save_project` only when Save is enabled). Set explicit `setTabOrder` for Title, Source, Translator, Notes, Cancel, Save and `setFocusPolicy(StrongFocus)` on both footer buttons. Give the title focus without selecting. In `save_project` apply `single_line` to title and translator only; keep every other behaviour and order from Global Constraints (the blank guard stays).
- [ ] **Step 4: Run** the file plus the three neighbouring modules from Task 2; PASS. Quality gate.
- [ ] **Step 5: Commit** `git add oeapp/ui/dialogs/edit_project.py tests/test_edit_project_dialog.py && git commit -m "feat(ui): Edit Project save state, Ctrl+Enter and single-line titles"`.

### Task 4: Theme coverage

**Files:**
- Modify: `tests/test_dialog_theme_inheritance.py` (factory and matrix), `tests/test_edit_project_dialog.py` (the tests of Steps 2 and 3)

**Interfaces:**
- Consumes: the built dialog.

- [ ] **Step 1: Add `edit_project_dialog_built(mock_main_window, db_session)`** (builds `EditProjectDialog` for a `create_test_project`, returns `owner.dialog` through the module's `_keep` helper, as `settings_dialog_built` does) and append it to `DIALOG_FACTORIES` and `INPUT_DIALOGS`. Run the file; the existing parametrised checks (dialog background, input border and fill in both themes) must pass for the new dialog.
- [ ] **Step 2: Write `test_footer_and_fields_follow_theme`** (dark and light, window active): sample the footer 6 px below its top edge (the top row is the divider) for `toolbar`; Save's background 4 px inside its left edge, mid-height (its centre lands on text), for `accent`; the Title field's left edge mid-height for `input_border`, and after `title_edit.setFocus()` for `accent`.
- [ ] **Step 3: Write `test_theme_switch_keeps_code_fonts_and_colours`**: open the dialog, record the heading's pixel size, the label and help-line fonts and the Title field's family and pixel size; `apply_theme("light")` then `apply_theme("dark")`, process events; assert fonts unchanged and the footer sample matches the light, then dark, `toolbar`.
- [ ] **Step 4: Run** both test files; fix the QSS or the build order (fonts before `set_style_property`) until PASS. Quality gate on touched Python files.
- [ ] **Step 5: Commit** `git add tests/test_dialog_theme_inheritance.py tests/test_edit_project_dialog.py oeapp/themes/default.qss oeapp/ui/dialogs/edit_project.py && git commit -m "test(ui): Edit Project in the theme matrix"` (stage only the files actually changed).

### Task 5: Documentation and help

**Files:**
- Modify: `doc/source/overview/projects.rst`, `oeapp/help/topics/start-here.md`, `oeapp/help/topics/keybindings.md`
- Regenerate: help bundle via `make help-assets`
- Test: `tests/test_help_paths.py` and the help tests

- [ ] **Step 1:** In `projects.rst` (the "Edit Project" paragraph, around line 47) describe the four fields (Title required, Source, Translator, Notes), that **Save** is greyed out while the title is blank, **Cmd+Enter / Ctrl+Enter** saves from any field, **Enter** adds a line in Source and Notes, and **Esc** cancels. Add one short paragraph to `start-here.md` ("Opening and Deleting Projects" neighbourhood) saying where **Edit > Edit Project...** is and what it changes, and widen the existing row in `keybindings.md` (line 44, "Save OE (while editing) | **Cmd+Enter** / **Ctrl+Enter**") to "Save OE (while editing), or Save in Edit Project". Do not add a second row with that shortcut string: `scripts/build_macos_helpbook.py` requires each rewrite string to occur exactly once and raises otherwise.
- [ ] **Step 2:** First save a copy of the two already-modified `full-translation-window.html` files to the scratchpad. Run `make help-assets` **and** `.venv/bin/python scripts/build_macos_helpbook.py`, then restore those two files from the copies. Then `.venv/bin/pytest tests/test_help_paths.py -q` and the other help tests (`.venv/bin/pytest tests -q -k help`). Run Sphinx quietly: `.venv/bin/python -m sphinx -q -b html doc/source <scratch>`; expect no new warnings.
- [ ] **Step 3: Commit** only the three sources and the regenerated help assets, including the macOS `en.lproj` pages, that changed because of them (`git status` first; do not stage the two `full-translation-window.html` files). Message: `docs: Edit Project dialog`.

### Task 6: Whole-branch verification

- [ ] **Step 1:** Run the focused set (`tests/test_line_height.py tests/test_edit_project_dialog.py tests/test_dialog_theme_inheritance.py tests/test_runtime_session_freeze.py tests/test_undo_navigation.py tests/test_append_text_dialog.py tests/test_menus.py`), then the full suite in the background (`.venv/bin/pytest -n 4 -q --ignore=tests/test_search.py`, then `tests/test_search.py`), and wait for it; do not start a second copy.
- [ ] **Step 2:** Grab dark and light screenshots of the dialog at 640 x 640 into the scratchpad and compare against the mockup spacing by eye; report any visible deviation (not fixed silently).
- [ ] **Step 3:** Final whole-branch review on the most capable model; fix findings in one wave; stop and report. Merging and pushing need the owner's explicit approval.
