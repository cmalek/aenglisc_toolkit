# Search Current Match and Aligned Reveal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `n`/`Shift+n` (and every other search reveal) leave the Current Match inside the window, and the Current Match is marked orange with an underline.

**Architecture:** Two new single-purpose UI collaborators owned by `SearchController`: `MatchLocator` (where is the match inside a card) and `MatchScroller` (wait for layout to settle, align, verify the match is in view, correct). `SearchController` is the single owner of the Current Match and passes it to every paint path. Painting adds a `CURRENT_SEARCH_STYLE` on the existing Search Layer (Old English), `ExtraSelection` (Modern English) and note HTML paths. `ensure_visible`, `SearchResult` and `Project.search_matches` do not change.

**Tech Stack:** Python, PySide6 (offscreen tests), pytest-qt, SQLAlchemy test fixtures. No new dependency.

**Spec:** `doc/source/architecture/adr_0025_current_match_and_aligned_reveal.rst` (Proposed). Builds on ADR 0022. Trello card `SDvyseJE` (Full Translation window follow-up, out of scope).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd`, never bare `cd`; `source .venv/bin/activate` before Python work. Run Qt tests with `QT_QPA_PLATFORM=offscreen`. `S` below is the session scratchpad directory.
- Current Match: background `QColor(255, 150, 50)` (`#FF9632`; `QColor.name()` returns lowercase, so assert case-insensitively), solid underline, text `SEARCH_TEXT_COLOR = QColor(17, 17, 17)` (`#111111`), same in light and dark themes. Ordinary matches stay `SEARCH_COLOR = QColor(255, 255, 0)` and keep **today's foreground** (palette Base in dark, default in light) so `FullTranslationWindow` is unchanged. **No bold** (`ExtraSelection` ignores it, measured). No wavy underline. No painted outline.
- Padding above an aligned target: 8 px (as in `MainWindow.ensure_visible`). Instant scroll, no animation.
- **Not changed:** `MainWindow.ensure_visible`, `SearchResult`, `Project.search_matches`, `FullTranslationWindow`, and the cancel / empty-box return path (`_restore_origin_focus`, `_restore_origin_view`, both via `_scroll_to_sentence_later`). Note identity comes from an ordinal computed by the controller, not from a new `SearchResult` field.
- The counter shows `current_match_index + 1` over `len(search_results)`.
- Messages (`MainWindow.statusBar().showMessage(text, 2000)`): `"Wrapped to first match"`, `"Wrapped to last match"`, `"Match could not be fully shown"`.
- Project rules (`AGENTS.md`): methods ≤ 60 lines; one responsibility per class; constructor injection; Napoleon docstrings (class `Args:`, sections only when applicable); `#:` comments on class attributes and module globals; data classes in `oeapp.models`; UI in `oeapp.ui`. New modules must not call `get_runtime_session` or use `app_context.session` (`tests/test_runtime_session_freeze.py` allowlist).
- `MatchScroller.__init__` runs at `main_window.py:246`, before `main_column` (line ~318) and `project_ui` exist: it stores `main_window` only and touches nothing else at construction.
- Do not weaken, delete or skip an existing test. Mock external boundaries only. Commit with explicit `git add <paths>`; never `git add -A` (unrelated `graphify-out/` changes exist). Work on branch `feat/search-current-match`, created in T1. Plan approval authorises these commits, not a push or a PR.
- Every task commit leaves the full suite green.
- Offscreen scroll tests assert rectangles inside the viewport, never pixel scroll values.
- **Version numbers:** never invent one. The user fixed the next version as **1.3.2**. `doc/source/changelog.rst` currently has `1.3.0 (unreleased)` on top while HEAD is 1.3.1, so T9 adds a `1.3.2 (unreleased)` heading above it with the bullet. Do not use any other number; if the heading layout looks different when T9 starts, ask.

## Review Focus

Inputs the ADR implies but no happy-path test exercises. Each line has a test in the named task.

1. **No results**, then `n` / `Shift+n`: no crash, no wrap message, counter `0 / 0` (T5).
2. **Exactly one result**: `n` shows no wrap message (T5). A wrap whose card cannot be found shows no message (T5).
3. A sentence with **two matching notes**: `n` moves the orange from the first note to the second (T3, T4).
4. A note edit **rebuilds the note labels** while a search is active: the orange mark survives and nothing holds a deleted label (T3).
5. A **long Modern English text** whose match is on a line hidden inside the 100 px box: the line is brought into the box and into the viewport (T7, T8b).
6. The result's **card is deleted by a section reload** between `_show_result` and the scroll timer; a **window shorter than one line**; a **resize during a reveal** (T8a, T8b).
7. A **live theme switch** while a Current Match shows: orange and underline persist (T2).
8. A result **stale after an edit** (token not in the map, no pattern hit): no Current Match is drawn, no crash, scroller aligns the card (T7, T8b).
9. A **project switch** or a changed pattern/scope with a remembered Current Match: starts at match 1 (T6).

## File Structure

- Modify `oeapp/ui/mixins.py`: `CURRENT_SEARCH_COLOR`, `SEARCH_TEXT_COLOR` on `AnnotationLookupsMixin`.
- Modify `oeapp/ui/highlight_layers.py`: `HighlightStyle` gains `underline`, `foreground`; `CURRENT_SEARCH_STYLE`; `_selection` honours them via a new `_foreground(style)` resolver.
- Modify `oeapp/ui/highlighting.py`: `SearchHighlighter.first_match_range`, `mark_current_range`; `highlight_token_ids(..., current_token_id=None)`.
- Modify `oeapp/ui/notes_panel.py`: `highlight_search(pattern, *, current_note_ordinal=None)`, `matching_labels(pattern)`, `update_notes` re-applies through the card; `clear_notes` holds no stale references.
- Modify `oeapp/ui/sentence_card.py`: `highlight_search(..., current=None, current_note_ordinal=None)`; `reapply_search` asks the controller.
- Modify `oeapp/ui/search_controller.py`: `current_result()`, `current_note_ordinal()`, counter, wrap message, keep-current, scroller wiring.
- Modify `oeapp/ui/project_workspace.py`: the two reload callers pass `keep_current=True`.
- Create `oeapp/ui/match_locator.py` (`MatchLocator`) and `oeapp/ui/match_scroller.py` (`MatchScroller`).
- Tests: `tests/test_highlight_layers.py`, `tests/test_highlighting.py`, `tests/test_notes_panel.py`, `tests/test_search.py`, `tests/test_sentence_card.py`; create `tests/test_match_locator.py`, `tests/test_match_scroller.py`.
- Docs: `oeapp/help/topics/search-guide.md`, `doc/source/changelog.rst`, ADR 0025, `doc/source/architecture/index.rst`, `CONTEXT.md`, regenerated help assets.

---

### Task 1: Branch and baseline (no test edits)

- [ ] **Step 1: Create the branch and record the baseline**

Run: `git switch -c feat/search-current-match && QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider 2>&1 | tail -3`
Expected: all pass. Write the passed/skipped counts into the T10 report.

- [ ] **Step 2: Note the reproduction** — no code. The off-screen failure reproduces on a short section loaded after a long one (real project "The Institutes of Polity (2)": "Be eorlum" above the viewport, "Be sacerdum" far below; synthetic chapters of 40, 8 and 40 sentences fail all four crossings tried). T8a/T8b use that fixture shape: a `section sizes (40, 8, 40)` project, pressing `n` at 39→40, 47→48 and the wrap. The gating failing tests remain the deterministic scroller tests; the end-to-end test over that fixture is the guard and must fail on the old code. Tests must never read the user's private database.

---

### Task 2: Current Match style on the Old English Search Layer

**Files:**
- Modify: `oeapp/ui/mixins.py` (near `SEARCH_COLOR`, ~line 329), `oeapp/ui/highlight_layers.py`, `oeapp/ui/highlighting.py`
- Test: `tests/test_highlight_layers.py`

**Interfaces:**
- Produces: `AnnotationLookupsMixin.CURRENT_SEARCH_COLOR: Final[QColor]`, `AnnotationLookupsMixin.SEARCH_TEXT_COLOR: Final[QColor]`; `HighlightStyle(source, key=None, underline: bool = False, foreground: str | None = None)`; `CURRENT_SEARCH_STYLE: HighlightStyle`; `SearchHighlighter.highlight_token_ids(text_edit, token_ids, current_token_id: int | None = None) -> int`.

- [ ] **Step 1: Write the failing tests** (existing `card` fixture)

```python
def test_current_token_replaces_its_yellow_entry_and_paints_last(card): ...
    # highlight_token_ids(edit, {a, b}, current_token_id=b): exactly 2 selections (no duplicate);
    # the last is b with background CURRENT_SEARCH_COLOR and fontUnderline True; a is yellow, no underline
def test_match_count_is_unchanged_by_marking_a_current_token(card): ...
def test_current_match_format_is_identical_in_dark_and_light(card, monkeypatch): ...
    # set BOTH QSettings theme/name and monkeypatch ThemeMixin.is_dark_theme (dark, then light);
    # (background, foreground, underline) of the current selection equal, foreground == SEARCH_TEXT_COLOR
def test_ordinary_match_foreground_is_unchanged_in_dark_theme(card, monkeypatch): ...  # still theme_base_color
def test_live_theme_switch_keeps_current_match_orange_and_underlined(card, monkeypatch): ...
    # mirror TestThemeSwitch: patch, card.refresh_theme(); underline and background unchanged
def test_highlight_token_ids_without_current_is_unchanged(card): ...
```

- [ ] **Step 2: Run and verify they fail** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlight_layers.py -q -k "current or identical or live_theme or ordinary_match" -p no:cacheprovider`. Expected: FAIL (names undefined).

- [ ] **Step 3: Implement.** `CURRENT_SEARCH_STYLE = HighlightStyle("CURRENT_SEARCH_COLOR", underline=True, foreground="SEARCH_TEXT_COLOR")`. `HighlightLayers._foreground(style) -> QColor | None` returns `QColor(getattr(AnnotationLookupsMixin, style.foreground))` when set, else today's dark-theme `theme_base_color`, else `None`. `highlight_token_ids` builds the current token's entry **instead of** its yellow entry (not in addition) and orders it last.

- [ ] **Step 4: Run the file** — expected all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/mixins.py oeapp/ui/highlight_layers.py oeapp/ui/highlighting.py tests/test_highlight_layers.py && git commit -m "feat(search): Current Match style on the Old English search layer (ADR 0025)"`

---

### Task 3: Current Match in Modern English text and notes

**Files:**
- Modify: `oeapp/ui/highlighting.py`, `oeapp/ui/notes_panel.py`
- Test: `tests/test_highlighting.py`, `tests/test_notes_panel.py`

**Interfaces:**
- Produces: `SearchHighlighter.first_match_range(text_edit: QTextEdit, pattern: str) -> tuple[int, int] | None` (first case-insensitive occurrence, same matching as `highlight_text`); `SearchHighlighter.mark_current_range(text_edit: QTextEdit, start: int, end: int) -> None` (adds one orange, underlined selection tagged `SEARCH_HIGHLIGHT_PROPERTY`, after the yellow ones, so `clear_highlight` removes it); `NotesPanel.matching_labels(pattern: str) -> list[ClickableNoteLabel]` (labels, in order, whose `note.note_text_md` contains the pattern case-insensitively — the criterion `Project._sentence_search_matches` uses); `NotesPanel.highlight_search(pattern: str, *, current_note_ordinal: int | None = None) -> int` (marks the first occurrence in the `current_note_ordinal`-th matching label orange + `<u>`; yellow elsewhere).
- No widget reference is stored; `matching_labels` is recomputed from `note_labels` each call.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_highlighting.py
def test_first_match_range_finds_first_occurrence_case_insensitively(qtbot): ...  # "King king" / "king" -> (0, 4)
def test_first_match_range_is_none_without_a_match(qtbot): ...
def test_mark_current_range_adds_one_orange_underlined_selection_that_clear_removes(qtbot): ...
def test_highlight_text_output_is_unchanged_without_a_current_mark(qtbot): ...
# tests/test_notes_panel.py
def test_matching_labels_use_note_text_not_the_numbered_display(...): ...  # pattern "1": label "1. ..." with no "1" in note_text_md is not matching
def test_ordinal_marks_only_that_notes_first_occurrence(...): ...
    # two matching notes, ordinal 1: note 2 has one orange+<u> span, note 1 only yellow; ordinal 0 reverses it
def test_no_mark_without_ordinal_and_output_is_unchanged(...): ...
def test_special_characters_note_keeps_text_and_marks_exactly_one_occurrence(...): ...
    # note "a < b & c", pattern "b": label text still contains "a < b & c"; exactly one orange span
def test_update_notes_keeps_the_current_mark_after_a_rebuild(...): ...
    # active search + ordinal; panel.update_notes(); mark present on the rebuilt label; no RuntimeError
```

- [ ] **Step 2: Run and verify they fail** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_highlighting.py tests/test_notes_panel.py -q -k "first_match or mark_current or matching_labels or ordinal or special_characters or rebuild" -p no:cacheprovider`. Expected: FAIL.

- [ ] **Step 3: Implement.** `highlight_text` is left as is. In `NotesPanel.highlight_search`, the marked span is `<span style="background-color: #ff9632; color: #111111;"><u>…</u></span>`; keep the existing tag splitting. `NotesPanel.update_notes` replaces its direct `self.highlight_search(...)` re-apply with `self.card.reapply_search()` so the current mark is recomputed (guard `self.card` as the class already does); `clear_notes` needs no extra state.

- [ ] **Step 4: Run both files** — expected all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/highlighting.py oeapp/ui/notes_panel.py tests/test_highlighting.py tests/test_notes_panel.py && git commit -m "feat(search): Current Match in Modern English text and notes (ADR 0025)"`

---

### Task 4: `SearchController` owns the Current Match; cards paint it

**Files:**
- Modify: `oeapp/ui/search_controller.py`, `oeapp/ui/sentence_card.py`
- Test: `tests/test_search.py`, `tests/test_sentence_card.py`

**Interfaces:**
- Produces: `SearchController.current_result() -> SearchResult | None` (the result at `current_match_index`, else `None`); `SearchController.current_note_ordinal(result: SearchResult) -> int` (count of earlier results in `search_results` with the same `sentence_id` and `match_kind == "note_text"`); `SentenceCard.highlight_search(pattern, scope, normalized_oe=None, oe_token_ids=None, current: SearchResult | None = None, current_note_ordinal: int | None = None) -> int`.
- Consumes: T2/T3 helpers.

Rules: `current` applies only when `current.sentence_id == self.sentence.id` (compare this **first**: `mock_main_window.search_controller` is a `MagicMock`, whose attributes compare unequal, which keeps existing tests green). `oe_surface`/`oe_root` → `highlight_token_ids(..., current_token_id=current.token_id)`; `mode_text` → `mark_current_range` at `first_match_range(translation_edit, pattern)`; `note_text` → `notes_panel.highlight_search(pattern, current_note_ordinal=…)`. Every other card, and `None`, paints no Current Match. A current OE result whose token is not in the id set (stale) paints no mark and does not raise.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_search.py (real controller)
def test_current_result_follows_current_match_index(...): ...
def test_only_the_current_matchs_card_paints_the_orange_mark(...): ...
def test_current_match_moves_between_fields_of_one_sentence(...): ...      # scope "All"
def test_note_ordinal_counts_earlier_note_results_in_the_same_sentence(...): ...
def test_n_moves_the_orange_between_two_matching_notes_of_one_sentence(...): ...
def test_reapply_search_after_edit_keeps_the_current_mark(...): ...
def test_no_current_match_is_painted_without_results(...): ...
def test_stale_oe_current_result_paints_nothing_and_does_not_raise(...): ...  # empty id set, normalized_oe None
# tests/test_sentence_card.py (mock_main_window)
def test_highlight_search_with_a_mock_controller_paints_no_current_match(...): ...
```

- [ ] **Step 2: Run and verify they fail**, expected FAIL.

- [ ] **Step 3: Implement.** `_apply_visible_highlights` passes `current=self.current_result()` and the ordinal to every card. `SentenceCard.reapply_search` gets the same from `self.main_window.search_controller` (guard a missing attribute with `getattr`, as it already does for the search box).

- [ ] **Step 4: Run the two files and `tests/test_highlight_layers.py`** — expected all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/search_controller.py oeapp/ui/sentence_card.py tests/test_search.py tests/test_sentence_card.py && git commit -m "feat(search): SearchController owns the Current Match and cards paint it (ADR 0025)"`

---

### Task 5: Counter counts stops; wrap message

**Files:**
- Modify: `oeapp/ui/search_controller.py`
- Test: `tests/test_search.py`

**Interfaces:**
- Produces: `SearchController._update_search_ui(self) -> None` (no argument; denominator `len(self.search_results)`; the red "no match" input style also tests `len(self.search_results) == 0`). **Four** callers change: `perform_search` (twice), `clear_search`, `focus_current_match`. `SearchController.WRAP_MESSAGE_MS: Final[int] = 2000`.

- [ ] **Step 1: Write the failing tests** (concrete fixture: one sentence whose Modern English holds "king" three times, plus five other sentences each holding it once; scope "ModE text" → 6 results, 8 occurrences)

```python
def test_counter_denominator_counts_results_not_occurrences(...): ...      # "1 / 6", not "1 / 8"
def test_last_result_reads_n_of_n_then_wraps_to_one(...): ...
def test_next_match_from_last_wraps_and_shows_message(...): ...            # statusBar().currentMessage() == "Wrapped to first match"
def test_prev_match_from_first_wraps_and_shows_message(...): ...           # "Wrapped to last match"
def test_single_result_next_match_shows_no_message(...): ...
def test_no_results_next_match_does_nothing(...): ...                      # "0 / 0", no message, no exception
def test_wrap_with_missing_card_shows_no_message(...): ...                 # _show_result returns None
```

- [ ] **Step 2: Run and verify they fail** — `-k "denominator or wraps or single_result or no_results_next or missing_card"`. Expected: FAIL.

- [ ] **Step 3: Implement.** Detect the wrap in `next_match`/`prev_match` before the modulo (`len(results) > 1`); show the message only after `_focus_result` showed the result (make `_focus_result` return a bool, or check `_show_result`'s card). `search_total_matches` is kept.

- [ ] **Step 4: Run `tests/test_search.py`.** The existing assertions at `test_search.py:597` (`"1 /"`) and `618-634` (`current == 1`, `total >= 2`) are expected to pass unchanged (those fixtures give at least 2 results). If one fails, report a requirement question; do not edit the assertion.

- [ ] **Step 5: Commit** — `git add oeapp/ui/search_controller.py tests/test_search.py && git commit -m "feat(search): counter counts stops and wrapping is announced (ADR 0025)"`

---

### Task 6: A reload keeps the Current Match

**Files:**
- Modify: `oeapp/ui/search_controller.py`, `oeapp/ui/project_workspace.py` (lines ~110 and ~623)
- Test: `tests/test_search.py`

**Interfaces:**
- Produces: `SearchController.perform_search(pattern, scope, *, keep_current: bool = False) -> None`. With `keep_current=True`, **and** an unchanged pattern, scope and project id since the previous search, the new `current_match_index` is the index of the result with the same identity `(sentence_id, match_kind, token_id, note ordinal)`; otherwise the old index, or `len(results) - 1` when it is past the end. The identity is a private controller helper `_identity(result, ordinal)`; `SearchResult` is not changed.

- [ ] **Step 1: Write the failing tests**

```python
def test_reload_keeps_current_match_when_it_still_exists(...): ...         # n x3 -> index 3; refresh -> index 3, "4 / N"
def test_reload_uses_the_result_now_at_the_old_index_when_match_is_gone(...): ...
def test_reload_past_the_end_selects_the_last_result(...): ...
def test_typing_a_new_query_or_changing_scope_starts_at_match_one(...): ...
def test_project_switch_resets_to_match_one(...): ...                      # Review Focus 9
def test_reload_does_not_scroll_or_move_focus(...): ...
```

- [ ] **Step 2: Run and verify they fail.** Expected: FAIL (`keep_current` undefined).

- [ ] **Step 3: Implement** and pass `keep_current=True` at the two `project_workspace.py` callers. `MainWindow._on_search_text_changed` and `_on_search_scope_changed` keep the default.

- [ ] **Step 4: Run `tests/test_search.py tests/test_undo_presenter.py`** — expected all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/search_controller.py oeapp/ui/project_workspace.py tests/test_search.py && git commit -m "feat(search): reloads keep the Current Match (ADR 0025)"`

---

### Task 7: `MatchLocator`

**Files:**
- Create: `oeapp/ui/match_locator.py`, `tests/test_match_locator.py`

**Interfaces:**
- Produces: `MatchLocator(card: SentenceCard)` with `rect(self, result: SearchResult, pattern: str, note_ordinal: int, max_height: int) -> QRect | None` — the Current Match rectangle **in the card's own coordinates**, or `None` when the card has no match for that result.
  - `oe_surface`/`oe_root`: the line of `card.oe_text_edit.token_to_position[result.token_id][0]` via `QTextCursor` + `cursorRect`, mapped with `viewport().mapTo(card, …)`; `None` when the token is not in the map.
  - `mode_text`: from `SearchHighlighter.first_match_range(card.translation_edit, pattern)`; place a cursor there and call `translation_edit.ensureCursorVisible()` **before** `cursorRect`; `None` when no range.
  - `note_text`: `card.notes_panel.matching_labels(pattern)[note_ordinal]` geometry in the card; when `label.height() > max_height`, the first occurrence's line measured with a `QTextDocument` (`setDocumentMargin(0)`, `setHtml` of the label text, `setTextWidth(label.contentsRect().width())`, the label's font); `None` when the ordinal is out of range.

- [ ] **Step 1: Write the failing tests** (real `SentenceCard`)

```python
def test_oe_match_rect_is_the_token_line(...): ...
def test_mode_match_rect_is_the_first_occurrence_line(...): ...
def test_mode_match_on_a_hidden_line_is_scrolled_into_the_box_first(...): ...   # 100 px box, match on line 6; rect inside the box viewport
def test_short_note_returns_the_label_rect(...): ...
def test_note_ordinal_selects_the_matching_note(...): ...
def test_tall_note_returns_the_matching_line_not_the_label(...): ...
    # rect.height() < label.height(); rect inside label geometry; the document height equals label.heightForWidth within 2 px
def test_stale_result_returns_none(...): ...                                   # token not in map / no pattern hit / ordinal out of range
```

- [ ] **Step 2: Run and verify they fail** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_match_locator.py -q -p no:cacheprovider`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement `MatchLocator`**, one private method per match kind, each ≤ 60 lines.

- [ ] **Step 4: Run it.** Expected: all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/match_locator.py tests/test_match_locator.py && git commit -m "feat(search): MatchLocator finds the match rectangle in a card (ADR 0025)"`

---

### Task 8a: `MatchScroller` — settle and align

**Files:**
- Create: `oeapp/ui/match_scroller.py`, `tests/test_match_scroller.py`

**Interfaces:**
- Produces: `MatchScroller(main_window: MainWindow)` with `reveal(self, result: SearchResult, pattern: str, note_ordinal: int = 0) -> None` (replaces any pending reveal) and `cancel(self) -> None`; constants `SETTLE_POLL_MS = 10`, `SETTLE_STABLE_READS = 2`, `MAX_POLLS = 20`, `MAX_CORRECTIONS = 3`, `PADDING_PX = 8`, `MESSAGE_MS = 2000`. Per-run state in a private `_RevealRun` dataclass.
- Consumes: `MatchLocator.rect` (T7); `main_window.project_ui.find_sentence_card`; `main_window.main_column`. `__init__` stores `main_window` only.

Behaviour (ADR D2): a zero-delay timer, then every `SETTLE_POLL_MS`: look the card up by sentence id each time (stop silently if gone); read `(content.height(), card top, card height)`; align once unchanged for `SETTLE_STABLE_READS` consecutive reads or after `MAX_POLLS` reads. Align: card fits and fully visible → no scroll; card fits but not fully visible → top at `card_top - PADDING_PX`; card taller than the viewport → match top at `card_top + rect.top() - PADDING_PX`. Clamp to the scrollbar range. A new `reveal`, or `cancel`, stops the pending run.

- [ ] **Step 1: Write the failing tests** (the `window` fixture plus a stub card whose geometry is scripted per poll; these are the **gating** tests)

```python
def test_card_fits_and_fully_visible_does_not_scroll(...): ...
def test_card_fits_but_below_viewport_aligns_card_top_with_padding(...): ...
def test_card_taller_than_viewport_aligns_match_line_with_padding(...): ...
def test_waits_for_stable_geometry_then_aligns_to_the_final_position(...): ...
    # polls 1-3 report interim height 180 / top 74290, then final 344 / top 9: the scroll lands on the FINAL position
    # (fails on a scroller that aligns on the first non-zero read)
def test_aligns_with_last_geometry_after_max_polls_and_match_is_in_view(...): ...   # never settles; asserts in-view invariant
def test_stale_scrollbar_value_from_previous_section_is_replaced(...): ...
    # scrollbar left at 3107 of 17519 from a long section, new card at 13842: lands on the card, not at 3107 (the "Be sacerdum" case)
def test_short_section_clamped_at_maximum_still_shows_card(...): ...
    # maximum 3238, card top 1457 above the clamped value: scrolls up to the card (the "Be eorlum" case)
def test_card_deleted_mid_reveal_stops_without_error(...): ...
def test_second_reveal_replaces_the_first(...): ...
```

- [ ] **Step 2: Run and verify they fail** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_match_scroller.py -q -p no:cacheprovider`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement the facade and `_RevealRun`** (settle loop + align only); keep each method ≤ 60 lines. Do not wire it into the controller yet.

- [ ] **Step 4: Run the tests.** Expected: all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/match_scroller.py tests/test_match_scroller.py && git commit -m "feat(search): MatchScroller settles layout then aligns the match (ADR 0025)"`

---

### Task 8b: `MatchScroller` — verify, correct, wire in

**Files:**
- Modify: `oeapp/ui/match_scroller.py`, `oeapp/ui/search_controller.py` (`_show_result`; constructs `self.match_scroller = MatchScroller(main_window)`)
- Test: `tests/test_match_scroller.py`, `tests/test_search.py`

Behaviour: after aligning, re-measure the **match rectangle** (via `MatchLocator.rect(..., max_height=viewport_height)`) and check it lies inside `[value, value + viewport_height]`; if not, re-align on it and re-verify, at most `MAX_CORRECTIONS` times; if still outside, scroll the match top to the viewport's top edge and show `"Match could not be fully shown"`. A `None` rectangle (stale result) aligns the card by the card rules and shows no message.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_match_scroller.py
def test_corrects_when_the_field_grows_after_the_first_scroll(...): ...        # e.g. note label gains lines after align
def test_corrects_when_the_window_is_resized_during_the_reveal(...): ...
def test_tall_note_match_ends_inside_viewport(...): ...
def test_long_modern_english_hidden_line_ends_inside_viewport(...): ...        # Review Focus 5
def test_viewport_shorter_than_a_line_puts_match_top_at_viewport_top_and_shows_message(...): ...
def test_stale_match_aligns_the_card_and_shows_no_message(...): ...
# tests/test_search.py
def test_typing_reveal_enter_ctrl_g_and_n_all_use_the_scroller(...): ...       # spy MatchScroller.reveal via reveal_current_match, focus_current_match, focus_first_match, next_match
def test_clear_search_and_empty_box_still_use_ensure_visible_not_the_scroller(...): ...
def test_next_match_across_short_section_ends_with_match_in_viewport(...): ...  # END-TO-END, must FAIL on old code: chapters of 40, 8, 40 sentences, 1280x720, ModE search; n at idx 39->40, 47->48, and wrap; wait ~1.5 s then assert match rect inside the viewport (this fixture reproduced ABOVE on all four crossings before the fix)
```

- [ ] **Step 2: Run and verify they fail** — expected FAIL for the verify/correct and wiring tests.

- [ ] **Step 3: Implement** the verify/correct loop and the final message; in `_show_result` replace `self._scroll_to_sentence_later(result.sentence_id)` with `self.match_scroller.reveal(result, query, note_ordinal)`. **Leave `_scroll_to_sentence_later` and its two callers untouched.** `clear_search` and `perform_search` call `match_scroller.cancel()` next to `cancel_reveal()`.

- [ ] **Step 4: Run `tests/test_match_scroller.py tests/test_search.py`.** Expected: all pass.

- [ ] **Step 5: Commit** — `git add oeapp/ui/match_scroller.py oeapp/ui/search_controller.py tests/test_match_scroller.py tests/test_search.py && git commit -m "fix(search): bring the Current Match into view and verify it (ADR 0025)"`

---

### Task 9: Docs, help, changelog, ADR and Trello

- [ ] **Step 1: Search Guide** (`oeapp/help/topics/search-guide.md`, "Navigating Matches"): the Current Match is orange with an underline; `n`/`Shift+n` bring the match into view when it is not already; the counter is `position / results`; wrapping shows a message. Keep "Command+G" for macOS.
- [ ] **Step 2: Changelog** under a new `1.3.2 (unreleased)` heading at the top of `doc/source/changelog.rst` (see Global Constraints on version numbers): the Current Match mark; matches are brought into view across chapters and sections; the counter now counts results; reloads keep the Current Match (ADR 0025).
- [ ] **Step 3: ADR 0025** stays `Proposed`; record any wording the implementation forced. Set `Accepted` only on the maintainer's instruction.
- [ ] **Step 4: Help assets.** Record `git status --short oeapp/help` first (`.qhc` and `search.helpindex` were already modified before this work). Run `make help-assets` and `.venv/bin/python scripts/build_macos_helpbook.py` if the Makefile does not. Stage the regenerated help files and say so in the commit message.
- [ ] **Step 5: Build the docs** — `.venv/bin/sphinx-build -q -b dummy doc/source $S/sphinx-out`. Expected: no warning mentioning `adr_0025`.
- [ ] **Step 6: Trello** — `trello card:update --card 6b1217216113738dab63d5fc --desc "<the card's text with its STATUS line changed to 'main-window work done in commit <sha>'>"`.
- [ ] **Step 7: Commit** — `git add oeapp/help/topics/search-guide.md doc/source/changelog.rst doc/source/architecture/adr_0025_current_match_and_aligned_reveal.rst doc/source/architecture/index.rst CONTEXT.md docs/superpowers/plans/2026-12-03-search-current-match-aligned-reveal.md <regenerated help paths> && git commit -m "docs(search): help, changelog and ADR 0025 for the Current Match"`

---

### Task 10: Final verification

- [ ] **Step 1: Quality gates** on touched Python files — `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy`; then `make napoleon-gate`. Report pre-existing failures separately.
- [ ] **Step 2: Full suite** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`. Expected: the T1 baseline counts plus the new tests, zero new failures.
- [ ] **Step 3: Manual mutants (3–5)**, restoring each with `git checkout -- <file>` and `git diff --exit-code -- <file>`: (a) `SETTLE_STABLE_READS` 2 → 0 (the stable-geometry test must fail); (b) remove the verify/correct loop (the grew/resize tests must fail); (c) counter over `search_total_matches`; (d) `keep_current` ignored; (e) remove the underline from `CURRENT_SEARCH_STYLE`; (f) note ordinal always 0 (the two-notes test must fail).
- [ ] **Step 4: Real execution** — on a real display at about 1280x720, with a project of several chapters, press `n` across a chapter boundary in each scope, in a light and a dark theme: the match is in view, orange with an underline; the wrap message appears. Offscreen cannot prove macOS layout timing; report as `unverified` until a human has done it.
- [ ] **Step 5: `/gauntlet` evidence report** (Tier 2) after the last edit, rerunning every reported command from fresh output.
