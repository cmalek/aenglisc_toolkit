# Reveal the First Search Match Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After the user types a query or changes the scope, scroll the first match into view (loading its section if needed) without moving focus out of the search box (Trello card 112).

**Architecture:** `SearchController` splits `_focus_result` into `_show_result` (navigate, re-highlight, deferred scroll by sentence-id lookup) and focus. A debounced `QTimer(main_window)` calls `reveal_current_match()` after the user's last keystroke. Emptying the box after a reveal returns the view to the search origin. Enter focuses the *current* match. `perform_search` itself never navigates.

**Tech Stack:** PySide6 (`QTimer`, `QApplication`), pytest + pytest-qt (offscreen), Sphinx, `scripts/build_help.py`, `scripts/build_macos_helpbook.py`.

**Spec:** `doc/source/architecture/adr_0022_reveal_first_search_match.rst` (Accepted; D1–D8 and the four maintainer rulings).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `source .venv/bin/activate` before Python work; `/usr/bin/cd`, never bare `cd`.
- No new dependencies.
- `REVEAL_DELAY_MS = 200` (ruling 1).
- The reveal never moves focus; Enter, Ctrl+G, N, Shift+N still do (D1). Ctrl+G stays `focus_first_match` (D8).
- Stale-reveal guards are those in ADR D3, including the edit-mode guard written as `not search_input.isEnabled()` (`MainWindow.update_search_ui_state` disables the box exactly while a card is in edit mode).
- The deferred scroll retries until layout has settled: `SCROLL_RETRY_MS = 10`, `SCROLL_RETRIES = 20`, retry while the vertical scrollbar maximum is 0 (ADR D4, measured: one zero-delay turn is not enough).
- `search_controller.py` must not call `get_runtime_session` outside `_project_search_matches` (`tests/test_runtime_session_freeze.py` allowlist). Cards are found with `main_window.project_ui.find_sentence_card`.
- Docstring contract and `#:` comments on new attributes/constants (AGENTS.md); functions ≤ 60 lines.
- Only Python edits trigger the quality gate (Task 5). New tests go in `tests/test_search.py`, reusing its `window` and `search_project` fixtures.
- Commit steps run only if the maintainer has asked for commits; otherwise leave the work uncommitted. Do not commit on `master`: create `feat/search-reveal-first-match` first (uncommitted files carry over). Stage with explicit paths, never `git add -A`: `graphify-out/` is tracked and already dirty, so leave it out of commits. The first commit also includes the ADR, `doc/source/architecture/index.rst` and this plan. The regenerated help files (Task 4) are part of the change whether or not it is committed.

## Review Focus

Failure modes the ADR implies and the tasks pin with a test:

1. Backspacing the query to empty after a reveal strands the user in the revealed section (Task 3).
2. The window closes inside the 200 ms delay and the timer fires into a destroyed window (Task 2).
3. The user changes chapter/section inside the delay and the reveal yanks them back (Task 2).
4. A reload path (`ProjectWorkspace.load(clear_search=False)`, undo/redo) re-runs `perform_search` and a pending reveal fires after it (Task 2).
5. Fast typing whose first match alternates sections reloads a section per keystroke (Task 2, debounce test).

---

### Task 1: Show/focus split and deferred scroll (ADR D2, D4)

**Files:**
- Modify: `oeapp/ui/search_controller.py` (`_focus_result` at ~281)
- Test: `tests/test_search.py`

**Interfaces:**
- Produces: `SearchController._show_result(self, result: SearchResult) -> SentenceCard | None`; `SearchController._scroll_to_sentence_later(self, sentence_id: int) -> None`; `_focus_result` keeps its signature and focus rules.

- [ ] **Step 1: Branch and baseline.** `git switch -c feat/search-reveal-first-match`, then record baselines that Task 5 compares against: `.venv/bin/pytest -q` (counts, pre-existing failures); `.venv/bin/ruff check` and `.venv/bin/ruff format --check` on `oeapp/ui/search_controller.py oeapp/ui/main_window.py` (both clean today; do not pass `tests/`, explicit paths override the tests exclusion and report 58 unrelated errors); `.venv/bin/mypy oeapp/ui/search_controller.py oeapp/ui/main_window.py` (2 pre-existing errors in `oeapp/ui/dialogs/pos_form_system.py:391,414`); `.venv/bin/python bin/check_napoleon_gate.py` (18 pre-existing violations in alembic migrations and `services/migration.py`; the baseline was emptied in cf3ccea and `make napoleon-gate` needs an activated venv).

- [ ] **Step 2: Add the fixture and helper to `tests/test_search.py`.**
  - `many_sentence_project(db_session, window)`: like `search_project`, but chapter 1/section 1 holds one sentence (`text_oe="Se cyning rad."`), chapter 2/section 1 holds 40 sentences (`text_oe = f"Se hund {i} rad."`, `display_order = 2 + i`) with `text_modern = f"Row {i}"` except the last, `"Needle row"`, and chapter 3/section 1 holds one sentence (`text_modern = "Other"`). Loads it with `window.load_project`. Returns the project.
  - `_card_fully_visible(window, card) -> bool`. It must require that layout has happened, because an unlaid-out card sits at y=0 with a default height and looks visible (measured):
    ```python
    content = window.main_column.widget()
    bar = window.main_column.verticalScrollBar()
    top = card.mapTo(content, QPoint(0, 0)).y()
    return (
        bar.maximum() > 0 and card.height() > 50
        and bar.value() <= top
        and top + card.height() <= bar.value() + window.main_column.viewport().height()
    )
    ```

- [ ] **Step 3: Write the failing tests.**
  ```python
  def test_focus_scrolls_remote_match_into_view(qtbot, window, many_sentence_project):
      window.search_scope_combo.setCurrentText("ModE text")
      window.search_input.setText("Needle")
      window.search_controller.focus_first_match()
      qtbot.waitUntil(lambda: window.chapter_combo.currentData() == many_sentence_project.chapters[1].id)
      qtbot.waitUntil(lambda: _card_fully_visible(window, window.sentence_cards[-1]), timeout=3000)
      assert window.main_column.verticalScrollBar().value() > 0

  def test_show_result_scroll_survives_section_reload(qtbot, window, many_sentence_project):
      window.search_scope_combo.setCurrentText("ModE text")
      window.search_input.setText("Needle")
      result = window.search_controller.search_results[0]
      assert window.search_controller._show_result(result) is not None
      window.project_ui.load_section(window.section_combo.currentData())  # deletes the card
      qtbot.waitUntil(lambda: _card_fully_visible(
          window, window.project_ui.find_sentence_card(result.sentence_id)), timeout=3000)
      assert window.main_column.verticalScrollBar().value() > 0

  def test_show_result_does_not_move_focus(qtbot, window, many_sentence_project):
      window.search_scope_combo.setCurrentText("ModE text")
      window.search_input.setText("Needle")
      window.search_input.setFocus()
      window.search_controller._show_result(window.search_controller.search_results[0])
      assert window.focusWidget() is window.search_input
  ```

- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_search.py -k "scrolls_remote or scroll_survives or does_not_move_focus" -v`. Expected: all three FAIL. The first fails on the existing code (scrollbar stays at 0: the synchronous `ensure_visible` runs before layout, ADR Context point 3); the others fail on the missing `_show_result`. If the first unexpectedly passes, report it before continuing.

- [ ] **Step 5: Implement.**
  - `_scroll_to_sentence_later(self, sentence_id: int, attempts_left: int = SCROLL_RETRIES) -> None`, with class constants `SCROLL_RETRY_MS: Final[int] = 10` and `SCROLL_RETRIES: Final[int] = 20` (`#:` comments). First call: `QTimer.singleShot(0, self.main_window, callback)`. The callback looks up the card with `self.main_window.project_ui.find_sentence_card(sentence_id)` and returns if `None`. If `self.main_window.main_column.verticalScrollBar().maximum() == 0` and `attempts_left > 0`, it re-arms with `QTimer.singleShot(SCROLL_RETRY_MS, self.main_window, ...)` and `attempts_left - 1`; otherwise it calls `self.main_window.ensure_visible(card)`.
  - `_show_result(result)`: the navigate (`project_ui.navigate_to_sentence`), re-highlight (`_apply_visible_highlights`) steps of today's `_focus_result`; return `None` if no card; otherwise call `_scroll_to_sentence_later(result.sentence_id)` and return the card. Drop the synchronous `ensure_visible`.
  - `_focus_result`: `card = self._show_result(result)`; return if `None`; keep the existing focus branches unchanged.

- [ ] **Step 6: Run** `.venv/bin/pytest tests/test_search.py tests/test_runtime_session_freeze.py tests/test_main_window.py -q`. Expected: all pass. Also `grep -rn "verticalScrollBar\|ensure_visible" tests/` and confirm no existing test asserts a scroll position that the one-turn deferral could change (ADR D4); report the hits.

- [ ] **Step 7: Commit** `feat(search): split show from focus and defer the scroll (ADR 0022 D2, D4)`. Stage explicitly: `oeapp/ui/search_controller.py`, `tests/test_search.py`, plus (first commit only) `doc/source/architecture/adr_0022_reveal_first_search_match.rst`, `doc/source/architecture/index.rst` and this plan.

---

### Task 2: Debounced reveal, staleness guards, Enter focuses current (ADR D1, D3, D8)

**Files:**
- Modify: `oeapp/ui/search_controller.py`, `oeapp/ui/main_window.py` (`build_toolbar` ~418, `_on_search_text_changed` ~453, `_on_search_scope_changed` ~465, `closeEvent` ~845)
- Test: `tests/test_search.py`

**Interfaces:**
- Consumes: `_show_result`, `_scroll_to_sentence_later` (Task 1).
- Produces on `SearchController`:
  - `REVEAL_DELAY_MS: Final[int] = 200` (class attribute, `#:` comment)
  - `schedule_reveal(self) -> None`: records `app_context.current_section_id`, restarts `self._reveal_timer`
  - `cancel_reveal(self) -> None`: stops the timer
  - `reveal_current_match(self) -> None`: shows the result at `current_match_index`; no-op when out of range
  - `focus_current_match(self) -> None`: the renamed `_focus_current_match`; also calls `cancel_reveal()`
  - attributes `_reveal_timer: QTimer` (`QTimer(main_window)`, single shot, `timeout` → `_on_reveal_timeout`) and `_reveal_section_id: int | None`

- [ ] **Step 1: Test helpers.** Add `_activate(qtbot, window)`: `window.activateWindow(); qtbot.waitUntil(window.isActiveWindow, timeout=2000)`. Each reveal test calls it as its first line *after* its project fixture has loaded (loading a project deactivates the window, so a fixture that activates earlier does not hold; and `qtbot.waitActive(window)` called as a plain function waits for nothing). If `waitUntil` times out in a test, **stop and report**: the ADR's `isActiveWindow()` guard would then need a maintainer decision. Add fixture `show_spy(window, monkeypatch)` that wraps `window.search_controller._show_result` and appends each result to a list. In the tests below, "uses `active_window`" means "calls `_activate`".

- [ ] **Step 2: Write the failing tests** (all use `active_window` and `qtbot.wait(SearchController.REVEAL_DELAY_MS + 150)` as "settle"):
  - `test_typing_reveals_remote_first_match_and_keeps_focus` (uses `many_sentence_project`): scope "ModE text", `search_input.setFocus()`, `setText("Needle")`; `waitUntil` chapter combo is `chapters[1].id` and `_card_fully_visible(window, window.sentence_cards[-1])`; `focusWidget() is search_input`.
  - `test_typing_scrolls_same_section_match_into_view` (`many_sentence_project`): `window.chapter_combo.setCurrentIndex(1)`, `window.main_column.verticalScrollBar().setValue(0)`, scope "ModE text", `setText("Needle")`; `waitUntil` `_card_fully_visible(window, window.sentence_cards[-1])`.
  - `test_clear_button_cancels_pending_reveal`: `setText("Helm showed")`; `qtbot.mouseClick(window.search_clear_button, Qt.MouseButton.LeftButton)`; `not controller._reveal_timer.isActive()`.
  - `test_reveal_guards_skip_when_window_inactive_or_modal_active` (parametrized): `setText("Helm showed")`, then `monkeypatch.setattr(window, "isActiveWindow", lambda: False)` or `monkeypatch.setattr(QApplication, "activeModalWidget", staticmethod(lambda: window))`; settle; `len(show_spy) == 0`.
  - `test_reveal_current_match_ignores_out_of_range_index`: `controller.current_match_index = -1`; `controller.reveal_current_match()`; `len(show_spy) == 0`, no exception.
  - `test_scope_change_reveals`: scope "OE Text", `setText("Helm showed")` (no match); then `setCurrentText("ModE text")`; `waitUntil` chapter 2.
  - `test_fast_typing_reveals_once`: `setText` "H", "He", "Hel", "Helm"; settle; `len(show_spy) == 1`.
  - `test_no_match_schedules_nothing`: `setText("zzzz")`; `not controller._reveal_timer.isActive()`.
  - `test_explicit_focus_cancels_pending_reveal`: `setText("Helm showed")`; `controller.focus_current_match()`; settle; `len(show_spy) == 1`.
  - `test_section_change_cancels_reveal`: `setText("Helm showed")`; `window.chapter_combo.setCurrentIndex(1)`; settle; `len(show_spy) == 0`.
  - `test_reload_cancels_reveal`: `setText("Helm showed")`; `window.project_ui.load(search_project, clear_search=False)`; `not _reveal_timer.isActive()`; settle; `len(show_spy) == 0`.
  - `test_reveal_skipped_when_search_disabled`: `search_input.setEnabled(False)`; `setText("Helm showed")`; settle; `len(show_spy) == 0`.
  - `test_close_stops_reveal_timer`: `setText("Helm showed")`; `_reveal_timer.isActive()`; `window.close()`; `not _reveal_timer.isActive()`.
  - `test_enter_focuses_current_match`: scope "All", `setText("helm")`; `controller.next_match()` (index 1); `qtbot.keyClick(window.search_input, Qt.Key.Key_Return)`; `controller.current_match_index == 1`. Then `controller.focus_first_match()`; index `== 0` (Ctrl+G unchanged).

- [ ] **Step 3: Run** `.venv/bin/pytest tests/test_search.py -k "reveal or enter_focuses" -v`. Expected: FAIL (`schedule_reveal` / `focus_current_match` missing).

- [ ] **Step 4: Implement in `search_controller.py`.**
  - Create the timer in `__init__`; rename `_focus_current_match` → `focus_current_match` at its three call sites, adding `self.cancel_reveal()` as its first line.
  - `perform_search`: first line `self.cancel_reveal()`.
  - `clear_search`: call `self.cancel_reveal()`.
  - `_on_reveal_timeout`: return without acting if any of: `getattr(mw, "project_ui", None) is None`; `app_context.current_section_id != self._reveal_section_id`; `QApplication.activeModalWidget() is not None`; `not mw.isActiveWindow()`; `not mw.search_input.isEnabled()`. Otherwise `self.reveal_current_match()`.

- [ ] **Step 5: Implement in `main_window.py`.** `search_input.returnPressed` → `search_controller.focus_current_match`; in `_on_search_text_changed` and `_on_search_scope_changed`, after `perform_search`, `if self.search_controller.search_results: self.search_controller.schedule_reveal()`; `closeEvent` calls `self.search_controller.cancel_reveal()` before the backup-timer stop.

- [ ] **Step 6: Run** `.venv/bin/pytest tests/test_search.py tests/test_typed_run.py tests/test_main_window.py tests/test_runtime_session_freeze.py -q`. Expected: all pass (`test_typed_run.py:346` patches `perform_search`, so nothing is scheduled; it must still pass).

- [ ] **Step 7: Commit** `feat(search): reveal the first match after typing; Enter focuses the current match (ADR 0022 D1, D3, D8)`. Stage `oeapp/ui/search_controller.py`, `oeapp/ui/main_window.py`, `tests/test_search.py`.

---

### Task 3: Return the view when the box is emptied (ADR D6)

**Files:**
- Modify: `oeapp/ui/search_controller.py`
- Test: `tests/test_search.py`

**Interfaces:**
- Consumes: `reveal_current_match`, `_scroll_to_sentence_later`, `_search_origin: tuple[int, int, int] | None` (chapter, section, sentence ids).
- Produces: `_revealed_section_id: int | None` (`#:` comment, starts `None`; the section a reveal moved the view into, away from the origin's section); `_restore_origin_view(self) -> None`.

- [ ] **Step 1: Write the failing tests** (`active_window`, `search_project`):
  - `test_emptying_box_returns_view_without_taking_focus`: scope "ModE text"; `search_input.setFocus()`; `setText("Helm showed")`; `waitUntil` chapter 2; `setText("")`; `waitUntil` chapter combo is chapter 1's id and section combo is its section; `focusWidget() is search_input`; `controller._search_origin is None`.
  - `test_next_query_after_restore_captures_real_origin`: as above, then `setText("cyning")` (scope "OE Text"); `controller._search_origin[0] == search_project.chapters[0].id`.
  - `test_emptying_box_does_not_navigate_when_no_reveal_moved_the_view`: `setText("cyning")` (match is in the section already shown); settle; wrap `window.project_ui.navigate_to_sentence` with a call counter; `setText("")`; counter `== 0`.
  - `test_manual_section_change_after_reveal_is_not_undone` (`many_sentence_project`, origin in chapter 1): `setText("Needle")`, `waitUntil` chapter 2; `window.chapter_combo.setCurrentIndex(2)` (the user moves on to chapter 3); `setText("")`; settle; chapter combo is still `chapters[2].id`.
  - `test_clear_button_clears_reveal_state`: reveal into chapter 2, click `search_clear_button`, `waitUntil` chapter 1; `controller._revealed_section_id is None`.
  - The existing `test_clear_restores_origin_mode_focus` must still pass unchanged.
  - Known limit (ADR D6): a move made by N, Shift+N, Enter or Ctrl+G is the user's own navigation and is not undone by emptying the box; no test.

- [ ] **Step 2: Run** the new tests. Expected: the first two FAIL.

- [ ] **Step 3: Implement.**
  - `reveal_current_match`, after a card is shown: when `_search_origin` is not `None` and `app_context.current_section_id != _search_origin[1]`, set `_revealed_section_id = app_context.current_section_id` (the ADR's "moved the view away from the origin"; a same-section scroll is not restored).
  - `_restore_origin_view()`: return unless `_search_origin` is not `None` and `_revealed_section_id == app_context.current_section_id` (so a section the user chose by hand after the reveal is left alone); `navigate_to_sentence(*origin)`; set `_revealed_section_id = None`; if a card came back, `_scroll_to_sentence_later(origin sentence id)`. Never sets focus.
  - `perform_search` empty-pattern branch: call `_restore_origin_view()` before `_reset_search_matches()` / `_search_origin = None`.
  - `clear_search`: set `_revealed_section_id = None` (both the restore-focus and plain branches).

- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_search.py tests/test_undo_navigation.py -q`. Expected: all pass.

- [ ] **Step 5: Commit** `feat(search): emptying the search box returns to where the search started (ADR 0022 D6)`. Stage `oeapp/ui/search_controller.py`, `tests/test_search.py`.

---

### Task 4: Help text, regenerated help assets, changelog (ADR D7)

**Files:**
- Modify: `oeapp/help/topics/search-guide.md` (section "Navigating Matches", ~26–31), `doc/source/changelog.rst` (1.3.0 *Enhancements*)
- Regenerate and commit: `oeapp/help/assets/*` (search-guide.html, `.qch`, `.qhc`), `oeapp/help/macos/AengliscToolkit.help/...`

- [ ] **Step 1: Edit `search-guide.md`.** Replace the first bullet with: typing a query shows the first match (the app loads its chapter or section if needed) and leaves your cursor in the search box; **Enter** focuses the current match; **Ctrl+G (Command+G on macOS)** focuses the first match; N / Shift+N unchanged. Keep the counter bullet. Reword the paragraph at ~33–37 ("When a match is in another chapter or section, the app loads that location and moves focus…") so it describes pressing Enter, Ctrl+G, N or Shift+N, and add that typing only shows the match. In "Exiting Search Mode", say Clear or Esc restores focus to where you started, while deleting all the text returns the view only.

- [ ] **Step 2: `oeapp/help/topics/keybindings.md`** does not mention Enter or Ctrl+G in search (its "N" lines are the token-table letter search); confirm with a grep and leave it alone.

- [ ] **Step 3: Add the changelog bullet** under 1.3.0 *Enhancements*: typing in the search box now scrolls the first match into view and shows the right chapter or section without moving your cursor; Enter focuses the current match; clearing the search returns you to where you started (ADR 0022). Mirror the tone of neighbouring bullets.

- [ ] **Step 4: Regenerate.** `make help-assets` then `.venv/bin/python scripts/build_macos_helpbook.py` (commit 8ca914c shows the set of files that change).

- [ ] **Step 5: Run** `.venv/bin/pytest tests/test_build_macos_helpbook.py -q` and `.venv/bin/sphinx-build -b html -q doc/source <scratch dir>`. Expected: pass, no warnings. `git status` shows no unexpected *source* files (the build also rewrites the binary `search.helpindex`, `.qch` and `.qhc`; that is expected).

- [ ] **Step 6: Commit** `docs: help and changelog for search reveal (ADR 0022 D7)`. Stage `oeapp/help/topics/search-guide.md`, `doc/source/changelog.rst`, `oeapp/help/assets`, `oeapp/help/macos` and the ADR file if amended.

---

### Task 5: Quality gate and real-execution check

**Files:** none new.

- [ ] **Step 1: Gate**, comparing with the baselines from Task 1 Step 1: `.venv/bin/ruff check` and `.venv/bin/ruff format --check` on `oeapp/ui/search_controller.py oeapp/ui/main_window.py` (expected: clean); `.venv/bin/mypy oeapp/ui/search_controller.py oeapp/ui/main_window.py` (expected: only the 2 pre-existing `pos_form_system.py` errors); `.venv/bin/python bin/check_napoleon_gate.py` (expected: the same 18 pre-existing violations, none in the touched files). Report pre-existing findings separately.
- [ ] **Step 2: Full suite.** `.venv/bin/pytest -q`. Expected: no new failures against the Task 1 baseline.
- [ ] **Step 3: Graph.** `graphify update .`. It rewrites tracked files under `graphify-out/`; leave them out of any commit.
- [ ] **Step 4: Real execution.** Launch the app against a real project (`/run` skill or `.venv/bin/python -m oeapp`), type a query whose first match is in another chapter, and confirm: the card is scrolled into view, the cursor is still in the search box, backspacing to empty returns the view, Enter after N focuses the current match. Report what was observed; say so plainly if the app could not be launched.
- [ ] **Step 5: Evidence.** Run `/gauntlet` (Tier 2) and report its evidence table.
