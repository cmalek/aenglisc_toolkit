# Full Translation as One Table Document Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Full Translation window shows the Old English and Modern English in one `QTextTable` per chapter (gutter / OE / ME), so paragraph tops and stanza tops align by construction, with one scrollbar, a verse gutter, caesura gaps, a toolbar with a hit counter, a notes footer, a document header and a Word details dock.

**Architecture:** `FullTranslationRowPlanner` (service, no Qt) turns a project into `ChapterRows` of heading, paragraph and stanza rows. `ChapterTableBuilder` writes one chapter into a `QTextDocument` (collaborators: three row writers, `CaesuraSpacer`, `HeadingStyle`). `PositionMap` is read back from the rendered document. `ChapterTextEdit` (one per chapter, subclass of `OldEnglishTextEdit`) replaces both old editors and the selector; `ChapterStack` stacks the chapter widgets in one scroll area. `NotesFooter`, `DocumentHeader`, `FullTranslationToolbar` and `SearchHits` are the chrome collaborators; `FullTranslationWindow` becomes a thin shell. The performance gate (T1) runs first and decides whether T11 (lazy chapter widgets) is needed.

**Tech Stack:** Python, PySide6 6.12 (offscreen tests), pytest-qt, SQLAlchemy test fixtures. No new dependency.

**Spec:** `doc/source/architecture/adr_0030_full_translation_table.rst` (Accepted). Also ADRs 0004, 0014 (D3), 0018, 0025, 0026, 0028, 0029. Depends on Plans 1-4 being merged (line numbers into `full_translation_window.py` below are from master and drift after Plans 1-3 edit it; locate everything by symbol name): `oeapp.ui.theming` (`Palette` with hex-string fields, `theme()` and `Theme.current() -> Palette` (there is no `.palette` property), `Theme.changed`), `oeapp.ui.mixins.ThemedWidgetMixin.on_theme_changed`, the QSS property `variant`, `SentenceSelection` and the adjusted `focus()` call in `_navigate_to_main_sentence`, `TokenDecorations` and the `HighlightEntry`/`HighlightStyle` extensions, `SearchScope`, the restyled `DockTitleBar` and the reusable `TokenDetailsSidebar`.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd`, never bare `cd`; `source .venv/bin/activate` before Python work. Run Qt tests with `QT_QPA_PLATFORM=offscreen`.
- After Python edits: `.venv/bin/ruff check` and `.venv/bin/mypy` on touched files, then `make napoleon-gate`; fix everything reported (report pre-existing or unrelated failures separately). After code changes run `graphify update .`.
- Docstring contract for non-test code: class docstrings describe the contract and list constructor `Args:`; function docstrings have a brief description plus only the applicable sections (`Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`); Napoleon `#:` comments on class attributes, `__init__` instance attributes and module globals.
- Methods and function bodies at most 60 lines. One responsibility per class; constructor injection; thin facades; per-run mutable state in one orchestrator. Prefer cohesive classes over loose function collections.
- Data models (`@dataclass`, Pydantic, ORM) go in `oeapp.models`; business logic in `oeapp.services`; all UI in `oeapp.ui` (new code in `oeapp/ui/full_translation/`). No schema change, so no Alembic migration. Fat-ORM rule: on classes that define a `list()` classmethod use `builtins.list[T]`.
- Implement the correct product code directly: no monkey-patching, startup hooks or indirection to dodge doc-gate noise.
- The app is used by students on small screens: size from `availableGeometry` (`ScreenFit`) and check the layout at about 1280x720; users are on macOS.
- In-app help is part of the feature: update `oeapp/help/topics/full-translation-window.md` and every topic that describes this window, and rebuild the macOS help bundle (last task).
- Not changed: `pdf_export_job.py`, `FullTranslationPDFExporter` and the PDF/reading-text exports (no golden-file churn), `Project.search_matches`, `SearchResult`, `MainWindow.ensure_visible`, the data convention (caesura = three or more spaces).
- Do not weaken, delete or skip an existing test except where T16 rebases `tests/test_full_translation_window.py` (every old assertion either moves to the new API or is replaced by a named test below). Tests never read the user's private database. Mock external boundaries only.
- `tests/test_models_never_commit.py::test_every_ui_unit_of_work_test_module_is_classified` fails for a new `tests/test_*.py` that uses `db_session` and imports `oeapp.commands`, `oeapp.services` or `oeapp.ui.dialogs`. Every new test module below that does (`test_full_translation_rows`, `test_note_numbering`, and any of `test_chapter_table_builder`, `test_position_map`, `test_chapter_text_edit`, `test_chapter_stack`, `test_search_hits`, `test_notes_footer` that imports the planner or a service) must be added to `UOW_GUARDED_MODULES` in `tests/conftest.py` in the task that creates it.
- Commit with explicit `git add <paths>`; never `git add -A` (unrelated `graphify-out/` changes exist). Work on branch `feat/full-translation-table`, created in T1. Plan approval authorises these commits, not a push or a PR. Every task commit leaves the full suite green.
- The view modes, row model and pinned numbers below are the contract; a task that needs to change one stops and says so.

Pinned values (module constants, `Final`): `GUTTER_WIDTH_PX = 56`, `VERSE_LINE_HEIGHT_PX = 29`, `CAESURA_MIN_RUN = 3`, `CAESURA_EM = 1.25`, `B_ONLY_INDENT_EM = 8.0`, `ROW_GAP_PX = 12` (6 above, 6 below each row), `RELAYOUT_DELAY_MS = 150`, `SEARCH_DEBOUNCE_MS = 200`, `TOOLBAR_HEIGHT_PX = 56`, `SIDEBAR_WIDTH = 350`, `NOTES_FOOTER_MAX_HEIGHT_PX = 160`, `FIRST_PAINT_BUDGET_S = 1.0`, `RELAYOUT_BUDGET_S = 0.3`. Both columns use the Old English face (DOE, 23 px, the spiked configuration); the gutter uses the same family at 14 px in the muted text color.

Decisions this plan takes where ADR 0030 leaves room:

- **Verse numbers.** The window labels the first line of a stanza with `Sentence.verse_line_start`. It is **not** aligned with the reading-text export (a number on every fifth line of a running count) or the PDF (`verse_line_end` after the stanza). Exports are out of scope and their golden tests stay; the three conventions are documented in the help topic.
- **Paragraph number** is `Paragraph.order` (1-based within its section), printed on the first row of a paragraph only; a paragraph split by a heading prints no number on its continuation row.
- **Merged heading cell.** One cell spans gutter, OE and ME. Side by side it holds the OE heading text and, when `HeadingStyle.modern_text` differs from it, the ME text in a second block with the same style; single-column modes show that column's text. ADR 0014 D3 still holds: no separate title line, auto titles never print, the chapter heading is capitals, nothing inserts a page break.
- **Unified selection tint.** The sentence of the selected token or the clicked ME sentence is tinted in both columns (today OE shows a token mark plus an ME tint, and an ME click tints OE).
- **Search** is the raw case-insensitive substring match of today, over rendered content cells only (never gutter numbers, never note superscripts). The first hit becomes current and is revealed (ADR 0022), Enter and Shift+Enter step with wrap, the current hit uses `CURRENT_SEARCH_STYLE` (ADR 0025).
- **Notes footer** starts visible only when the project has sentence notes. The Full Translation window stays read-only: the details dock hides annotation-editing controls and a double-click navigates to the main window.
- Ctrl+C now copies the selected text (today the inherited key handler swallows it).

## Review Focus

Inputs the ADR implies but no happy-path test exercises. Each has a test in the named task.

1. **Caesura edge cases**: a line that starts with spaces (b-verse only), a run whose natural width exceeds 1.25 em (every run of 5 or more spaces in DOE at 23 px, so most real caesuras; the spacing goes negative), a run that wraps onto the next visual line, and copy across a caesura returning the original characters (T4, T6, T8).
2. **Rows with no obvious home**: sentences with no paragraph, a chapter whose only row is a heading, a heading with empty Modern English, a prose paragraph split by a heading (T2, T5).
3. **Search over non-content**: a pattern that matches a gutter number, a note superscript digit or a heading; zero hits (`0 / 0`, no crash); one hit; wrap at both ends; a hit in a chapter that is off screen (T7, T9, T14).
4. **State across rebuilds**: switching view mode keeps the selection and the sentence at the top of the viewport; selecting in chapter 2 clears chapter 1; a resize burst relayouts once; closing with a pending resize timer or a PDF compile leaves nothing running (T10, T16).
5. **Painted decorations inside table cells**: `TokenDecorations` rectangles must land inside the token's own cell, not at a document-relative offset, in both columns, after a scroll (T9).

## File Structure

- Create `oeapp/models/full_translation_rows.py` (`RowKind`, `TableRow`, `ChapterRows`), `oeapp/services/full_translation_rows.py` (`FullTranslationRowPlanner`), `oeapp/services/note_numbering.py` (`NoteNumbering`).
- Create package `oeapp/ui/full_translation/`: `__init__.py`, `view_mode.py`, `properties.py`, `heading_style.py`, `caesura.py`, `row_writers.py`, `chapter_table_builder.py`, `position_map.py`, `reading_selection.py`, `chapter_text_edit.py`, `chapter_stack.py`, `notes_footer.py`, `document_header.py`, `search_hits.py`, `toolbar.py`.
- Modify `oeapp/ui/full_translation_window.py` (1924 lines, rewritten to a shell that keeps the PDF methods and project-notes dialog verbatim), `oeapp/ui/highlight_layers.py`, `oeapp/ui/oe_text_edit.py` (one seam), `oeapp/ui/token_details_sidebar.py` (delete `FullTranslationSidebar`), `oeapp/ui/menus.py` (import unchanged).
- Create `scripts/gate_full_translation_table.py` (the T1 gate, kept rerunnable).
- Tests: create `tests/test_full_translation_rows.py`, `tests/test_view_mode.py`, `tests/test_note_numbering.py`, `tests/test_caesura.py`, `tests/test_chapter_table_builder.py`, `tests/test_position_map.py`, `tests/test_chapter_text_edit.py`, `tests/test_chapter_stack.py`, `tests/test_notes_footer.py`, `tests/test_search_hits.py`, `tests/test_full_translation_toolbar.py`; rebase `tests/test_full_translation_window.py`; touch `tests/test_highlight_layers.py`.
- Docs: `oeapp/help/topics/full-translation-window.md` (and `search-guide.md`, `notes-guide.md`, `headings.md`, `start-here.md` where they describe this window), `doc/source/changelog.rst`, regenerated help assets and macOS help bundle.

---

### Task 1: Performance gate (ADR 0030 D6) - gates D1

**Files:**
- Create: `scripts/gate_full_translation_table.py`
- Modify: this plan (results table below)

**Interfaces:**
- Produces: `python scripts/gate_full_translation_table.py [--json PATH ...] [--beowulf] [--synthetic ROWS] [--chapters N] [--real]` printing, per input, `rows`, `chapters`, `build_s`, `first_paint_s` (create widgets, `show()`, `processEvents`, force layout of every chapter) and `relayout_s` (resize the viewport 100 px narrower, processEvents, per visible chapter). `--real` swaps the embedded throwaway builder for `ChapterTableBuilder` (used again in T10). It also prints `relayout_all_s` (the same 100 px narrowing measured over **every** built chapter, informational): a non-lazy stack relayouts all chapters inside one debounce, not only the visible one.

- [ ] **Step 1: Create the branch** — `git switch -c feat/full-translation-table`. Baseline: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider 2>&1 | tail -3`; expected all pass.

- [ ] **Step 2: Write the script.** Inputs become plain `(role, oe, me, is_verse)` rows with no database: a project-export JSON (`sentences[]` with `paragraph_ref.chapter_number`, `text_oe`, `text_modern`, `heading_role`; verse when `verse_line_start` is set or `text_oe` has `\n`), `texts/Beowulf.txt` (blank-line groups become stanzas, no ME so the OE text stands in for it), and a synthetic project (`--synthetic 5000 --chapters 50`, three columns of about 350 characters like the spike, 20 percent stanzas with a 15-space caesura). The embedded builder mirrors D1-D3: `insertTable` (3 columns), `mergeCells(r, 0, 1, 3)` for headings, a fixed 29 px line height on verse blocks, gutter text in cell 0, `setColumnWidthConstraints`. One run also reports a **single chapter of 1,000 rows**, because the chapter split cannot help a chapter that is itself too long.

- [ ] **Step 3: Run it** — `QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/gate_full_translation_table.py --json 'The_Institutes_of_Polity_(2).json' --json The_Battle_of_Maldon.json --json texts/The_Story_of_Cædmon.json --json texts/The_Seafarer.json --beowulf --synthetic 5000 --chapters 50`. The user supplied their largest real project as the repo-root export `The_Institutes_of_Polity_(2).json` (230 sentences, one chapter; 75 of them have no `text_modern`). Per the user, the gate script **fills each empty `text_modern` in memory with deterministic lorem ipsum** (fixed word list, no randomness) of about 1.2 times that sentence's `text_oe` length (the translated sentences' median ratio is near that), so the project has the weight of a finished translation. The JSON file itself is never edited; add `test_lorem_fill_is_deterministic_and_only_fills_empty` (same input gives the same output; a non-empty `text_modern` is untouched) and the verse fixture `The_Battle_of_Maldon.json` (66 sentences, 65 with `verse_line_start`). Never open the user's database. The user accepted the budget as a starting point and will retune after real use, so a marginal result is reported, not blocked on. Beowulf and the synthetic 5,000-row project still cover scale beyond what the real exports reach.

- [ ] **Step 4: Record and decide.** Fill the table, then apply the rule: PASS when largest-real `first_paint_s <= 1.0` and every visible chapter's `relayout_s <= 0.3`. Note the ADR spike measured about 0.9 ms per row (200 rows 0.16 s, 1,000 rows 0.87 s, 5,000 rows 4.7 s) i.e. linear, so the chapter split only helps when chapters are not all laid out at first paint; expect the 5,000-row synthetic to FAIL a non-lazy stack and T11 to be needed. **PASS:** write "T11 skipped: gate passed". **FAIL on the chapter split:** T11 is mandatory. **FAIL with a single chapter over about 1,000 rows (both the split and laziness fail):** stop, report to the user; ADR 0030 says to revisit, do not invent a section-level split.

| input | rows | chapters | build_s | first_paint_s | relayout_s per visible chapter | relayout_all_s (info) | verdict |
|---|---|---|---|---|---|---|---|
| Cædmon.json | | | | | | | |
| Seafarer.json | | | | | | | |
| Beowulf (as stanzas) | | | | | | | |
| Institutes of Polity (2) (user's largest, ME lorem-filled) | | | | | | | |
| Maldon (verse, 65 stanza sentences) | | | | | | | |
| synthetic 5,000 / 50 ch | | | | | | | |
| single chapter, 1,000 rows | | | | | | | |

- [ ] **Step 5: Commit** — `git add scripts/gate_full_translation_table.py docs/superpowers/plans/2026-12-06-full-translation-table.md && git commit -m "chore(full-translation): performance gate for the chapter-table design (ADR 0030 D6)"`

---

### Task 2: Row model and row planner

**Files:**
- Create: `oeapp/models/full_translation_rows.py`, `oeapp/services/full_translation_rows.py`
- Test: `tests/test_full_translation_rows.py`

**Interfaces:**
- Produces: `RowKind(StrEnum)`: `HEADING`, `PARAGRAPH`, `STANZA`. `TableRow(kind: RowKind, sentences: tuple[Sentence, ...], gutter_label: str, heading_role: HeadingRole | None = None, is_first_sentence: bool = False)` (frozen dataclass). `ChapterRows(chapter_id: int | None, rows: tuple[TableRow, ...])`. `FullTranslationRowPlanner(project: Project)` with `plan(self) -> list[ChapterRows]`.
- Consumes: `Project.sentences` (ordered by `display_order`), `Sentence.paragraph.section.chapter`, `Sentence.heading_role`, `Sentence.is_verse`, `Sentence.verse_line_start`, `Paragraph.order`.

Rules: walk `project.sentences` in order. A new `ChapterRows` starts when the sentence's chapter id changes; a sentence with no paragraph joins the current chapter (first sentence: a `chapter_id=None` group). A heading sentence is its own `HEADING` row (gutter `""`). A verse sentence is its own `STANZA` row, gutter `str(verse_line_start)`. Consecutive prose sentences of one paragraph form one `PARAGRAPH` row; the gutter is `str(paragraph.order)` on the paragraph's first row and `""` on a continuation row after a heading or a verse sentence, and `""` when there is no paragraph. `is_first_sentence` is true only for the project's first sentence.

- [ ] **Step 1: Write the failing tests** (build projects with the `Chapter`/`Section`/`Paragraph`/`Sentence.create` pattern of `tests/test_full_translation_window.py::_heading_project`)

```python
def test_prose_sentences_of_one_paragraph_are_one_row_with_its_number(db_session): ...
    # rows[0].kind == PARAGRAPH, len(sentences) == 2, gutter_label == "1"
def test_each_verse_sentence_is_one_stanza_row_labelled_with_its_first_line(db_session): ...
    # verse_line_start 1 and 6 -> labels "1", "6"; unlike the reading-text export, no every-fifth rule
def test_heading_is_its_own_row_and_splits_a_paragraph_without_renumbering(db_session): ...
    # [prose, chapter-heading... no: [prose, subsection, prose] -> PARAGRAPH "1", HEADING "", PARAGRAPH ""
def test_chapter_change_starts_a_new_chapter_rows(db_session): ...
def test_sentence_without_paragraph_joins_current_chapter_and_has_empty_gutter(db_session): ...
def test_chapter_with_only_a_heading_yields_one_heading_row(db_session): ...
def test_only_the_first_sentence_is_flagged_first(db_session): ...
def test_empty_project_plans_no_chapters(db_session): ...
```

- [ ] **Step 2: Run and verify they fail** — `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_full_translation_rows.py -q -p no:cacheprovider`. Expected: FAIL (`ModuleNotFoundError: oeapp.services.full_translation_rows`).
- [ ] **Step 3: Implement** as specified above. Keep `plan()` a loop over a small `_RowAccumulator` (current chapter, open paragraph row) so each method stays under 60 lines.
- [ ] **Step 4: Run the file** — expected all pass. Then ruff, mypy, `make napoleon-gate`.
- [ ] **Step 5: Commit** — `git add oeapp/models/full_translation_rows.py oeapp/services/full_translation_rows.py tests/test_full_translation_rows.py && git commit -m "feat(full-translation): plan chapter rows from a project (ADR 0030 D1)"`

---

### Task 3: Package skeleton and extractions

**Files:**
- Create: `oeapp/ui/full_translation/__init__.py`, `view_mode.py`, `properties.py`, `heading_style.py`, `oeapp/services/note_numbering.py`
- Modify: `oeapp/ui/full_translation_window.py` (import `HeadingStyle`, `SENTENCE_ID_PROPERTY` and `NOTE_ID_PROPERTY` from the package; delete only the `HeadingStyle` class and the two moved property definitions. `TOKEN_HIGHLIGHT_PROPERTY`, `SENTENCE_HIGHLIGHT_PROPERTY`, `NOTE_HIGHLIGHT_PROPERTY` and `_indent_multiline_plain` are still used by the old editors and stay until T16)
- Test: `tests/test_full_translation_window.py` (heading tests keep passing), create `tests/test_note_numbering.py`

**Interfaces:**
- Produces: `ViewMode(Enum)`: `OLD_ENGLISH`, `SIDE_BY_SIDE`, `MODERN_ENGLISH`, with `columns: tuple[Column, ...]` (`(OLD_ENGLISH,)`, `(OLD_ENGLISH, MODERN_ENGLISH)`, `(MODERN_ENGLISH,)`) and `label: str` ("Old English", "Side by side", "Modern English"). `Column(Enum)`: `GUTTER`, `OLD_ENGLISH`, `MODERN_ENGLISH`. `properties.py`: `SENTENCE_ID_PROPERTY = QTextFormat.UserProperty + 10`, `NOTE_ID_PROPERTY = +13`, `COLUMN_PROPERTY = +15`, `GUTTER_PROPERTY = +16`, `TOKEN_ID_PROPERTY = +17` (the token's database id; the inherited `OldEnglishTextEdit.TOKEN_INDEX_PROPERTY` (1000) holds `token.order_index`, which repeats in every sentence and so cannot key a chapter-wide map). `HeadingStyle` moved verbatim (same constants and methods; `insert_gap`, `separator` stay only if T5 uses them, otherwise delete them there). `NoteNumbering(project)` with `numbered: list[tuple[int, Note]]` (project-wide, in sentence then token order, as `_collect_project_notes`) and `end_token_numbers(sentence_id) -> dict[int, list[int]]` (`note.end_token` to note numbers, what `render_readonly_text` built inline at ~353).

- [ ] **Step 1: Write the failing tests** — `test_view_mode_columns_and_labels`; `test_note_numbering_matches_the_old_collection` (3 notes over 2 sentences number 1, 2, 3); `test_end_token_numbers_groups_notes_on_one_token`.
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_note_numbering.py tests/test_view_mode.py -q -p no:cacheprovider`; expected FAIL (import errors).
- [ ] **Step 3: Implement**; `FullTranslationWindow._collect_project_notes` delegates to `NoteNumbering` so nothing else changes yet.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_note_numbering.py tests/test_view_mode.py tests/test_full_translation_window.py -q -p no:cacheprovider`; expected all pass (the heading tests prove the move).
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation oeapp/services/note_numbering.py oeapp/ui/full_translation_window.py tests/test_note_numbering.py tests/test_view_mode.py && git commit -m "refactor(full-translation): extract HeadingStyle, ViewMode and NoteNumbering"`

---

### Task 4: `CaesuraSpacer`

**Files:**
- Create: `oeapp/ui/full_translation/caesura.py`
- Test: `tests/test_caesura.py`

**Interfaces:**
- Produces: `CaesuraSpacer(font: QFont)` with `split(self, line: str) -> list[tuple[str, bool]]` (segments in order; `True` marks a gap: a run of `CAESURA_MIN_RUN` or more spaces with a non-space on both sides, i.e. the `(?<=\S) {3,}(?=\S)` of `export_pdf.py:904`), `gap_format(self, run_length: int) -> QTextCharFormat` (absolute letter spacing so the run totals `CAESURA_EM` em; the spacing is **negative** for runs whose natural width exceeds 1.25 em), `leading_format(self, run_length: int) -> QTextCharFormat` (same, total `B_ONLY_INDENT_EM`). em is `QFontInfo(font).pixelSize()`; natural space width is `QFontMetricsF(font).horizontalAdvance(" ")`.

- [ ] **Step 1: Write the failing tests**

```python
def test_split_finds_runs_of_three_or_more_spaces_between_words(): ...
    # "a   b" -> [("a", False), ("   ", True), ("b", False)]; "a  b" (two) -> one plain segment
def test_leading_spaces_are_not_a_caesura(): ...      # "   b" -> no gap segment
def test_run_total_width_is_1_25_em_for_runs_of_3_4_5_15_and_39(qapp): ...
    # build a QTextDocument line "ab" + run + "cd" with gap_format; call doc.setTextWidth(2000); doc.size() FIRST and keep `doc` referenced (lineAt on an unlaid-out layout segfaulted in a spike); x = block.layout().lineAt(0).cursorToX;
    # abs((x(end)[0] - x(start)[0]) - 1.25 * em) <= 1.0   (cursorToX returns a tuple)
def test_long_runs_get_negative_spacing_and_still_total_1_25_em(qapp): ...   # DOE 23 px: space advance 6.27 px, so any run of 5+ spaces is wider than 1.25 em (28.75 px); 15 -> spacing about -4.35 and total within 1 px; 39 -> about -5.53
def test_spacing_never_makes_a_run_narrower_than_zero(qapp): ...        # 400 spaces: total >= 0
def test_gap_run_that_wraps_keeps_its_characters(qapp): ...        # toPlainText() contains the 15 spaces
def test_leading_run_total_is_b_only_indent(qapp): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_caesura.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** `per_char = (target_em * em - n * space_advance) / n` with **no clamp at zero**. A spike with the real DOE face at 23 px measured the clamped formula at 31 px for 5 spaces, 94 px for 15 and 244 px for 39 (natural widths), i.e. no gap at all for real data: `texts/The_Seafarer.json` has runs of 4 to 39 spaces (mostly 10 to 39) and `The_Story_of_Cædmon.json` has nine runs of 5, while the unclamped formula measured 28.83 px (15) and 29.25 px (39) against the 28.75 px target. The result is always at least `-space_advance` per character, so a run never collapses below zero width; format uses `setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)` and `setFontLetterSpacing(per_char)`. **Fallback, only if the width test fails by more than 1 px in the DOE face:** replace the run by U+2003 plus U+2005 (1 em + 0.25 em; DOE has both) in `CaesuraSpacer.segment_text`, and record the rendered-to-source offset shift in `PositionMap` (T7); otherwise do not build it.
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/caesura.py tests/test_caesura.py && git commit -m "feat(full-translation): caesura gaps by letter spacing (ADR 0030 D3)"`

---

### Task 5: `ChapterTableBuilder` I - table, headings, prose, view modes

**Files:**
- Create: `oeapp/ui/full_translation/chapter_table_builder.py`, `oeapp/ui/full_translation/row_writers.py`
- Test: `tests/test_chapter_table_builder.py`

**Interfaces:**
- Consumes: `ChapterRows`, `ViewMode`, `HeadingStyle`, `NoteNumbering`, properties.
- Produces: `ChapterTableBuilder(font: QFont, notes: NoteNumbering)` with `build(self, document: QTextDocument, chapter: ChapterRows, mode: ViewMode) -> None` (clears the document, sets `defaultFont`, inserts one table: columns gutter + `mode.columns`, one table row per `TableRow`, `border 0`, `cellSpacing 0`, width 100 percent, gutter `FixedLength(GUTTER_WIDTH_PX)`, content columns equal, `setHeaderRowCount(0)`). `RowWriter` protocol in `row_writers.py`: `write(self, table: QTextTable, index: int, row: TableRow, mode: ViewMode) -> None`; classes `HeadingRowWriter`, `ParagraphRowWriter` (T6 adds `StanzaRowWriter`). A sentence's text is written as runs: each token carries `TOKEN_ID_PROPERTY` (T3; the token's database id), the inherited `TOKEN_INDEX_PROPERTY` (its `order_index`) and `SENTENCE_ID_PROPERTY`; non-token text carries the sentence id only; note numbers are superscript runs with `NOTE_ID_PROPERTY` (OE column only, from `NoteNumbering.end_token_numbers`); every run carries `COLUMN_PROPERTY`; gutter text carries `GUTTER_PROPERTY`. Paragraph row: sentences joined by a single space in each column; gutter label top-aligned. Heading row: `mergeCells(index, 0, 1, columns)`, `HeadingStyle.block_format(role, is_first=row.is_first_sentence)` and `char_format(role)`; the ME block follows the merged-cell decision above. Missing Modern English: `"[...]"` for a body sentence (as `HeadingStyle.modern_text`).

- [ ] **Step 1: Write the failing tests** (a `_doc(mode)` helper builds a project, plans it, builds a document, returns it)

```python
def test_side_by_side_table_has_gutter_oe_me_columns_and_one_row_per_planned_row(qapp, db_session): ...
    # table.columns() == 3; table.rows() == len(chapter.rows)
def test_mode_switch_rebuilds_with_one_content_column(qapp, db_session): ...
    # OLD_ENGLISH and MODERN_ENGLISH -> table.columns() == 2; ME text absent in OLD_ENGLISH mode
def test_paragraph_tops_align_across_columns_despite_different_wrapping(qapp, db_session): ...
    # OE 3 sentences, ME 1 short sentence, width 400 px: top of OE cell first block == top of ME cell first block
    # == top of gutter cell block, via document().documentLayout().blockBoundingRect(...).top()
def test_prose_has_paragraph_number_in_gutter_and_no_inline_sentence_numbers(qapp, db_session): ...
def test_heading_cell_spans_all_columns_with_heading_style(qapp, db_session): ...
    # cellAt(r, 0).columnSpan() == 3; chapter heading AllUppercase + Bold, topMargin 4 first / 22 later, bottomMargin 16
def test_section_and_subsection_heading_margins_are_12_and_6(qapp, db_session): ...
def test_empty_modern_heading_falls_back_to_old_english_and_does_not_repeat_it(qapp, db_session): ...
def test_auto_titles_are_never_printed(qapp, db_session): ...         # "Lines 11-15" absent (ADR 0014 D3)
def test_note_numbers_are_superscript_runs_after_their_end_token(qapp, db_session): ...
def test_row_gap_is_six_pixels_above_and_below_each_row(qapp, db_session): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_table_builder.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** Order matters: insert the table, merge heading rows, **then** fill cells in document order (positions are read back later, but filling in order keeps cursors valid). `build()` delegates each row to a writer chosen by `row.kind`; `ParagraphRowWriter` and the shared `SentenceRunWriter` (writes one sentence's runs into a cursor) are separate classes so no method passes 60 lines.
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation tests/test_chapter_table_builder.py && git commit -m "feat(full-translation): build a chapter as a QTextTable (ADR 0030 D1, D2)"`

---

### Task 6: `ChapterTableBuilder` II - stanza rows

**Files:**
- Modify: `oeapp/ui/full_translation/row_writers.py` (add `StanzaRowWriter`), `chapter_table_builder.py` (dispatch)
- Test: `tests/test_chapter_table_builder.py`

**Interfaces:**
- Consumes: `CaesuraSpacer`, `SentenceRunWriter`.
- Produces: `StanzaRowWriter(font, notes, spacer)` with the `RowWriter.write` signature. Each source line is its own block with `QTextBlockFormat.setLineHeight(VERSE_LINE_HEIGHT_PX, FixedHeight)` in both columns; the gutter cell holds one block at the same fixed height holding `row.gutter_label` (first line only); gaps use `gap_format`; a line that begins with spaces (a b-verse only) gets `leading_format`. The old four-space verse indent and the `\n{verse_line_end}` marker are gone.

- [ ] **Step 1: Write the failing tests**

```python
def test_stanza_blocks_have_fixed_29px_line_height_in_both_columns(qapp, db_session): ...
def test_stanza_line_pitch_is_29px_in_both_columns_even_when_a_line_wraps(qapp, db_session): ...
    # block tops of line 2 and 3 differ by 29 (unwrapped) in OE and ME; a wrapped line adds exactly 29 per visual line
def test_gutter_labels_first_line_only_with_verse_line_start(qapp, db_session): ...
    # gutter cell: one block, text "6", top == top of the OE cell's first block
def test_stanza_tops_align_when_oe_and_me_have_different_line_counts(qapp, db_session): ...
def test_caesura_run_keeps_its_characters_and_has_letter_spacing(qapp, db_session): ...
    # toPlainText() contains the original 15 spaces; the run's charFormat().fontLetterSpacing() > 0
def test_b_verses_are_not_column_aligned(qapp, db_session): ...    # b-verse x differs between two lines of different a-verse width
def test_b_verse_only_line_is_indented_by_the_fixed_amount(qapp, db_session): ...
    # leading run width == B_ONLY_INDENT_EM * em +/- 1 px; characters kept
def test_stanza_keeps_note_superscripts_and_token_properties(qapp, db_session): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_table_builder.py -q -p no:cacheprovider -k "stanza or caesura or b_verse or gutter"`; expected FAIL (`StanzaRowWriter` missing).
- [ ] **Step 3: Implement** per the interface. Tokens map into a line by `Sentence.sorted_tokens` offsets minus the line's start offset; a token never spans a line break.
- [ ] **Step 4: Run the file**; then a one-time visual check (`QT_QPA_PLATFORM=cocoa`, window on screen, light and dark theme): gap looks even, `B_ONLY_INDENT_EM` looks right (tune the constant if not; the test reads the constant).
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation tests/test_chapter_table_builder.py && git commit -m "feat(full-translation): verse rows with fixed pitch, gutter label and caesura (ADR 0030 D3)"`

---

### Task 7: `PositionMap`

**Files:**
- Create: `oeapp/ui/full_translation/position_map.py`
- Test: `tests/test_position_map.py`

**Interfaces:**
- Produces: `PositionMap.from_document(document: QTextDocument) -> PositionMap` (walks blocks and `QTextFragment`s, reading `TOKEN_ID_PROPERTY`, `SENTENCE_ID_PROPERTY`, `COLUMN_PROPERTY`, `NOTE_ID_PROPERTY`, `GUTTER_PROPERTY` from the **rendered** document). Properties/methods: `token_to_position: dict[int, tuple[int, int]]` (key: token **id**, which is what `HighlightLayers` and `HighlightEntry` use); `sentence_spans(sentence_id: int) -> dict[Column, tuple[int, int]]`; `token_at(position: int) -> int | None` (token with `start <= p < end`, else with `start < p <= end`: the old "char after, else current" rule); `sentence_at(position: int, column: Column | None = None) -> int | None`; `note_at(position: int) -> int | None`; `content_ranges() -> list[tuple[int, int, Column, int]]` (searchable cell text only: no gutter, no note superscripts, with sentence id); `sentence_ids: list[int]` in document order.

- [ ] **Step 1: Write the failing tests** (documents from T5/T6 builders)

```python
def test_token_to_position_matches_rendered_text(qapp, db_session): ...
    # for each token: QTextCursor selection text == token.surface
def test_token_at_uses_char_after_then_char_before(qapp, db_session): ...    # start, interior, end, between tokens
def test_sentence_spans_cover_both_columns_in_side_by_side(qapp, db_session): ...
def test_gutter_numbers_and_note_superscripts_are_not_content(qapp, db_session): ...
def test_positions_after_a_caesura_are_the_rendered_offsets(qapp, db_session): ...    # a token after a 15-space run
def test_note_at_returns_the_number_of_a_superscript_run(qapp, db_session): ...
def test_empty_document_gives_an_empty_map(qapp): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_position_map.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** Keep sorted start lists and use `bisect` for the `*_at` lookups. If the T4 em-space fallback was built, translate the fragment offsets back to source offsets here and test it.
- [ ] **Step 4: Run the file**; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/position_map.py tests/test_position_map.py && git commit -m "feat(full-translation): position map read from the rendered table (ADR 0030 D4)"`

---

### Task 8: `ReadingSelection` and `ChapterTextEdit` interaction

**Files:**
- Create: `oeapp/ui/full_translation/reading_selection.py`, `chapter_text_edit.py`
- Test: `tests/test_chapter_text_edit.py`

**Interfaces:**
- Produces: `ReadingSelection(QObject)`: `token_id: int | None`, `sentence_id: int | None` (explicit, from an ME click), `note_number: int | None`; `select_token(token: Token)`, `toggle_sentence(sentence_id: int)`, `select_note(number: int | None)`, `clear()`; `changed = Signal()`; `context_sentence_id -> int | None` (the token's sentence, else the explicit one).
- Produces: `ChapterTextEdit(ThemedWidgetMixin, OldEnglishTextEdit)` with `ChapterTextEdit(parent: QWidget | None = None)`; `show_chapter(document: QTextDocument, position_map: PositionMap, tokens: dict[int, Token]) -> None` (`setDocument`, fills `token_to_position` and `tokens_by_id`); `position_map` attribute; signals `token_selected(object)`, `token_deselected()`, `idiom_selection(Idiom)` (inherited), `sentence_clicked(int)`, `sentence_unselected()`, `note_clicked(int)`, `token_hovered(object)`, `sentence_activated(int)`; `uses_highlight_layers = True`; `find_token_at_position(position) -> int | None` and `find_sentence_at_position(position) -> int | None` delegating to the map. Read-only, mouse tracking, vertical scrollbar `AlwaysOff`, `QFrame.NoFrame`, height follows `document().size().height()`, recomputed from `document().documentLayout().documentSizeChanged` (a signal of the layout, not of `QTextDocument`) and from `resizeEvent`; `wheelEvent` is forwarded to the enclosing `ChapterStack` viewport (T10) because a scrollbar-less `QTextEdit` swallowed a wheel event in a spike (accepted, outer scroll area unmoved).
- Behaviour kept from today: click an OE token selects it (second click on the selected token deselects after 100 ms) and emits `token_selected` plus `sentence_clicked`; click a note superscript emits `note_clicked`; click blank deselects; click an ME sentence toggles it (`sentence_clicked` / `sentence_unselected`); hover emits `token_hovered(Token | None)`; double-click on an OE token emits `sentence_activated(token.sentence_id)` (the window navigates the main window). Ctrl+C copies the selected text.

- [ ] **Step 1: Write the failing tests** (build a chapter document, `qtbot.mouseClick` at `cursorRect` centres of mapped positions)

```python
def test_click_on_oe_token_emits_token_and_sentence_signals(qtbot, chapter_edit): ...
def test_second_click_on_selected_token_deselects_after_100ms(qtbot, chapter_edit): ...
def test_click_on_note_superscript_emits_note_clicked_not_token(qtbot, chapter_edit): ...
def test_click_on_blank_cell_area_deselects(qtbot, chapter_edit): ...
def test_click_on_me_sentence_toggles_it(qtbot, chapter_edit): ...
def test_click_in_gutter_or_heading_selects_nothing(qtbot, chapter_edit): ...
def test_double_click_on_oe_token_emits_sentence_activated(qtbot, chapter_edit): ...
def test_hover_emits_token_then_none(qtbot, chapter_edit): ...
def test_find_token_and_sentence_at_position_use_the_map(chapter_edit): ...
def test_copy_across_a_caesura_returns_the_original_characters(qtbot, chapter_edit): ...
    # select the whole stanza line; QApplication.clipboard text contains the original 15-space run
def test_selection_state_object_tracks_context_sentence(): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_text_edit.py -q -p no:cacheprovider`; expected FAIL (modules missing).
- [ ] **Step 3: Implement.** `ChapterTextEdit` overrides only `mousePressEvent`/`mouseMoveEvent`/`mouseDoubleClickEvent`/`keyPressEvent` and splits click handling into `_click_token`, `_click_note`, `_click_me_sentence` (each short). It never sets `sentence_card` or `_main_window`, so the inherited annotation and `N` key paths stay inert. `ChapterTextEdit` does not own selection state; it reads `ReadingSelection` through `apply_selection(selection)` (T9).
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation tests/test_chapter_text_edit.py && git commit -m "feat(full-translation): one interactive editor per chapter (ADR 0030 D4)"`

---

### Task 9: Highlights, search ranges and decorations on the map

**Files:**
- Modify: `oeapp/ui/highlight_layers.py` (`_pattern_ranges` asks the editor; add public `range_selection`), `oeapp/ui/oe_text_edit.py` (default `find_pattern_ranges`), `oeapp/ui/full_translation/chapter_text_edit.py`, `oeapp/ui/token_decorations.py` (Plan 3; geometry source, see the Interfaces note)
- Test: `tests/test_chapter_text_edit.py`, `tests/test_highlight_layers.py`, `tests/test_token_decorations.py`

**Interfaces:**
- Produces: `OldEnglishTextEdit.find_pattern_ranges(self, pattern: str) -> list[tuple[int, int]]` (today's `document.find` loop moved out of `HighlightLayers._pattern_ranges`; the default keeps card behaviour byte-identical). `HighlightLayers.range_selection(start: int, end: int, style: HighlightStyle) -> QTextEdit.ExtraSelection` (public wrapper of `_selection`). `ChapterTextEdit.find_pattern_ranges` restricts hits to `PositionMap.content_ranges()` (each hit lies inside one content range). `ChapterTextEdit.apply_selection(selection: ReadingSelection) -> None` writes the SPAN layer (selected token with Plan 3's selection-ring style, note span tokens with its span style; names assumed `SELECTION_STYLE` and `NOTE_SPAN_STYLE`, rename to what Plan 3 merged) and appends one sentence-tint selection per column range of `selection.context_sentence_id` from `Palette`; it overrides `recompose_highlights` to append those after `highlight_layers.compose()`. `ChapterTextEdit.set_current_hit(range: tuple[int, int] | None)` paints `CURRENT_SEARCH_STYLE` through `range_selection`. `ChapterTextEdit` owns Plan 3's `TokenDecorations` through the base class and calls its repaint on `show_chapter` and resize (the chapter widget has no scrolling of its own). **Spike-verified:** inside a table cell `block.layout().position()` is cell-relative (a cell block in row 1 reported (0, 29) while `documentLayout().blockBoundingRect(block).top()` was 56), but Plan 3 T5 computes rectangles from `layout.position()`. This task makes `TokenDecorations` take `documentLayout().blockBoundingRect(block).topLeft()` as the block origin (identical for the card's plain documents), unless Plan 3 already did, and `tests/test_token_decorations.py` gets a table-cell case.

- [ ] **Step 1: Write the failing tests**

```python
def test_search_layer_ignores_gutter_digits_and_note_superscripts(qtbot, chapter_edit): ...
    # pattern "1" with a gutter "1" and note 1: match_count(SEARCH) counts only content hits
def test_search_hits_never_span_cells(qtbot, chapter_edit): ...
def test_card_editor_search_ranges_are_unchanged(card): ...                 # tests/test_highlight_layers.py guard
def test_selected_token_is_a_span_layer_entry_and_replaces_the_old_selection(qtbot, chapter_edit): ...
def test_context_sentence_is_tinted_in_both_columns(qtbot, chapter_edit): ...   # two tint selections, ranges == map spans
def test_note_span_highlight_covers_start_to_end_token_and_clears(qtbot, chapter_edit): ...
def test_selection_in_another_chapter_leaves_this_editor_unhighlighted(qtbot, two_chapter_edits): ...
def test_current_hit_is_orange_and_underlined_in_both_themes(qtbot, chapter_edit, monkeypatch): ...
def test_highlights_survive_a_document_rebuild(qtbot, chapter_edit): ...        # show_chapter again with the same ReadingSelection
def test_decoration_rect_for_a_token_lies_inside_its_own_cell(qtbot, chapter_edit): ...
    # selected OE token in row 5: the TokenDecorations rect is inside documentLayout().blockBoundingRect of that
    # token's block, and after the enclosing ChapterStack scrolls the rect still equals the unscrolled one in widget
    # coordinates (the chapter widget does not scroll; the stack moves it); fails with Plan 3's layout.position() source
def test_live_theme_switch_recolors_tint_and_gutter(qtbot, chapter_edit, monkeypatch): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_text_edit.py tests/test_highlight_layers.py -q -p no:cacheprovider -k "gutter or span_cells or card_editor_search or span_layer or both_columns or note_span or another_chapter or current_hit or rebuild or decoration or theme_switch"`; expected FAIL.
- [ ] **Step 3: Implement.** `ChapterTextEdit.on_theme_changed` re-applies the selection and rebuilds gutter foreground formats (gutter color is baked into the document, so it re-colors the `GUTTER_PROPERTY` fragments in place).
- [ ] **Step 4: Run both files and the whole `tests/test_highlight_layers.py` plus `tests/test_highlighting.py`** — expected all pass.
- [ ] **Step 5: Commit** — `git add oeapp/ui/highlight_layers.py oeapp/ui/oe_text_edit.py oeapp/ui/token_decorations.py oeapp/ui/full_translation/chapter_text_edit.py tests/test_chapter_text_edit.py tests/test_highlight_layers.py tests/test_token_decorations.py && git commit -m "feat(full-translation): highlight layers and token decorations on the position map (ADR 0030 D4)"`

---

### Task 10: `ChapterStack` and the re-gate

**Files:**
- Create: `oeapp/ui/full_translation/chapter_stack.py`
- Modify: `scripts/gate_full_translation_table.py` (`--real` path)
- Test: `tests/test_chapter_stack.py`

**Interfaces:**
- Consumes: `FullTranslationRowPlanner`, `ChapterTableBuilder`, `PositionMap`, `ChapterTextEdit`, `ReadingSelection`.
- Produces: `ChapterStack(QScrollArea)` with `ChapterStack(project: Project, notes: NoteNumbering, font: QFont, selection: ReadingSelection, parent=None)`; `set_mode(mode: ViewMode) -> None` (rebuilds every chapter document and keeps the sentence at the viewport top); `chapters: list[ChapterSlot]` where `ChapterSlot` is a dataclass `(rows: ChapterRows, document: QTextDocument, position_map: PositionMap, widget: ChapterTextEdit | None)`; `edit_for_sentence(sentence_id: int) -> ChapterTextEdit | None`; `scroll_to_sentence(sentence_id: int, *, padding: int = 8) -> None`; `top_sentence_id() -> int | None`; `search_ranges(pattern: str) -> list[StackHit]` (`StackHit(chapter_index, sentence_id, column, start, end)` in document order, from `ChapterTextEdit.find_pattern_ranges` logic on each slot's map and document); `apply_selection() -> None` (every edit repaints); re-emits the edits' signals. One vertical scrollbar; no per-chapter scrollbars; `RELAYOUT_DELAY_MS` debounce: while the timer is pending the chapter widgets keep their last width, then all follow the viewport width.

- [ ] **Step 1: Write the failing tests**

```python
def test_chapter_widgets_stack_vertically_in_one_scroll_area(qtbot, stack): ...
    # tops strictly increase; each edit's verticalScrollBarPolicy is AlwaysOff; height >= document height
def test_mode_switch_keeps_selection_and_top_sentence(qtbot, stack): ...
def test_resize_burst_relayouts_once_after_the_delay(qtbot, stack): ...        # count document relayouts via a spy
def test_selecting_in_chapter_two_clears_chapter_one(qtbot, stack): ...
def test_scroll_to_sentence_puts_it_8px_below_the_viewport_top(qtbot, stack): ...
def test_search_ranges_come_back_in_document_order_across_chapters(qtbot, stack): ...
def test_deleting_the_stack_with_a_pending_timer_does_not_fire(qtbot, stack): ...
def test_wheel_over_a_chapter_scrolls_the_stack(qtbot, stack): ...             # QApplication.sendEvent(edit.viewport(), QWheelEvent(...)); stack.verticalScrollBar().value() increases
def test_orphan_sentences_render_in_the_flow(qtbot, stack): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_stack.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** Keep `ChapterSlot` documents alive independent of widgets (T11 relies on this).
- [ ] **Step 4: Re-gate** — update the script's `--real` path to build with `ChapterTableBuilder`/`ChapterStack`, rerun the T1 command with `--real`, paste the numbers into a second results table under T1, and apply the same pass rule. If it fails where the embedded builder passed, fix the builder before continuing.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/chapter_stack.py scripts/gate_full_translation_table.py tests/test_chapter_stack.py docs/superpowers/plans/2026-12-06-full-translation-table.md && git commit -m "feat(full-translation): stack chapter tables in one scroll area (ADR 0030 D1)"`

---

### Task 11: Lazy chapter widgets (only if T1 or T10 recorded FAIL on the chapter split)

**Files:**
- Modify: `oeapp/ui/full_translation/chapter_stack.py`
- Test: `tests/test_chapter_stack.py`

**Interfaces:**
- Produces: `ChapterStack` creates a placeholder of estimated height for a slot whose `widget is None` and builds the `ChapterTextEdit` when the slot is within one viewport height of the visible area (debounced 50 ms on scroll). `ROW_ESTIMATE_PX` is measured in T1. When a widget above the viewport is built, the scroll value is corrected by the height delta so the visible text does not jump. Search and `scroll_to_sentence` work from the slot documents, so they never require a widget.

- [ ] **Step 1: Write the failing tests** — `test_only_near_viewport_chapters_get_widgets`; `test_building_a_chapter_above_the_viewport_does_not_move_the_visible_text`; `test_search_hit_in_an_unbuilt_chapter_is_found_and_scrolled_to`; `test_selection_survives_a_widget_being_built_later`.
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_stack.py -q -p no:cacheprovider -k "near_viewport or above_the_viewport or unbuilt or built_later"`; expected FAIL.
- [ ] **Step 3: Implement**, rerun the gate with `--real`, record the numbers.
- [ ] **Step 4: Run the file** — expected all pass. If the gate passed in T1 and T10, tick "skipped: gate passed" here and do not build.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/chapter_stack.py tests/test_chapter_stack.py && git commit -m "feat(full-translation): build chapter widgets as they scroll into view (ADR 0030 D6)"`

---

### Task 12: `NotesFooter`

**Files:**
- Create: `oeapp/ui/full_translation/notes_footer.py`
- Test: `tests/test_notes_footer.py`

**Interfaces:**
- Produces: `NotesFooter(notes: list[tuple[int, Note]], project_notes: str | None, parent=None)` (a `ThemedWidgetMixin, QWidget`): `note_widgets: dict[int, NoteRow]`; `project_notes_button: QPushButton` ("Project notes", at the left, enabled iff `project_notes` has non-blank text); `note_clicked = Signal(int)`; `project_notes_requested = Signal()`; `set_note_selected(number: int, selected: bool)`; `clear_selection()`; `ensure_note_visible(number: int)`; `highlight_search(text: str, current_note: int | None = None) -> int` (same HTML as `FullProjectNotesArea.highlight_search`, plus the ADR 0025 orange underlined span on the current note); `matching_note_numbers(text: str) -> list[int]`. Shows `QLabel("No notes in this project.")` when there are none. `NoteRow` is `FullProjectNoteWidget` renamed (same label HTML `"<b>N.</b> {note_text_md}"`, `set_selected`, `is_selected`). Maximum height `NOTES_FOOTER_MAX_HEIGHT_PX`.

- [ ] **Step 1: Write the failing tests** — port `test_note_collection_and_numbering` widget assertions, `test_search_notes` (`'<span style="background-color: #ffeb3b; color: black;">FindMe</span>'` in the label), `test_no_notes` (the "No notes" label); plus `test_project_notes_button_is_disabled_when_blank_and_emits_when_enabled`, `test_current_note_is_orange_and_underlined`, `test_matching_note_numbers_is_case_insensitive`, `test_footer_height_is_capped`.
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_notes_footer.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement** by moving `FullProjectNoteWidget`/`FullProjectNotesArea` (lines 1766-1925) into the module, renamed.
- [ ] **Step 4: Run the file**; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/notes_footer.py tests/test_notes_footer.py && git commit -m "feat(full-translation): notes footer with a Project notes item (ADR 0030 D5)"`

---

### Task 13: `DocumentHeader`

**Files:**
- Create: `oeapp/ui/full_translation/document_header.py`
- Test: `tests/test_full_translation_toolbar.py` (header cases)

**Interfaces:**
- Produces: `DocumentHeader(title: str, source: str | None, translator: str | None, parent=None)` (`ThemedWidgetMixin, QWidget`): `title_label`, `meta_label` (hidden when both are blank), text `"Source: {source}  ·  Translator: {translator}"` (a missing half is omitted), elided to the width, `toolTip()` on the header holds the full untruncated text. Re-elides on resize. Not scrollable: it sits above the stack, so it stays pinned.

- [ ] **Step 1: Write the failing tests** — `test_title_always_shown`; `test_meta_line_has_source_and_translator_on_one_line`; `test_meta_line_hidden_without_source_and_translator`; `test_long_meta_is_elided_and_tooltip_has_full_text` (width 300); `test_header_does_not_scroll_with_the_stack`.
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_full_translation_toolbar.py -q -p no:cacheprovider -k header`; expected FAIL.
- [ ] **Step 3: Implement** with `QFontMetrics.elidedText` in `resizeEvent`.
- [ ] **Step 4: Run** the same command; expected pass.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/document_header.py tests/test_full_translation_toolbar.py && git commit -m "feat(full-translation): document header replaces the source banner (ADR 0030 D5)"`

---

### Task 14: `SearchHits` and `FullTranslationToolbar`

**Files:**
- Create: `oeapp/ui/full_translation/search_hits.py`, `oeapp/ui/full_translation/toolbar.py`
- Test: `tests/test_search_hits.py`, `tests/test_full_translation_toolbar.py`

**Interfaces:**
- Consumes: `ChapterStack.search_ranges`, `NotesFooter.matching_note_numbers`.
- Produces: `SearchHits(stack: ChapterStack, footer: NotesFooter)` with `set_pattern(pattern: str) -> int` (hits in document order, then note hits; current index 0 when any), `count: int`, `current_index: int` (`-1` when none), `current() -> Hit | None`, `step(direction: int) -> tuple[Hit | None, str | None]` (second item `"Wrapped to first match"` or `"Wrapped to last match"` only when it wrapped and there is more than one hit), `counter_text() -> str` (`"2 / 7"`, `"0 / 0"`, `""` for an empty pattern). `Hit` frozen dataclass `(kind: Literal["text", "note"], chapter_index: int, sentence_id: int, column: Column | None, start: int, end: int, note_number: int | None)`.
- QSS: add `QPushButton[variant="segment"]` (checkable, flat, `$chip` background, `$accent` fill with `$on_accent` text when checked) to `oeapp/themes/default.qss` with Plan 1's `$token` syntax; Plan 1 does not define this variant, and the QSS file joins this task's `git add`.
- Produces: `FullTranslationToolbar(QWidget)` height `TOOLBAR_HEIGHT_PX`: `search_input` (Plan 4's `SearchLineEdit` from `oeapp/ui/search_field.py`, so Shift+Enter and Shift+keypad-Enter emit `previous_match_requested` without also emitting `returnPressed`; do not re-implement it; minimum width 180, placeholder "Search full translation..."), `hit_counter: QLabel`, `prev_btn`, `next_btn`, `mode_switch` (three checkable `QPushButton`s in one `QButtonGroup`, QSS `variant="segment"`, labels from `ViewMode.label`), `notes_btn`, `details_btn` ("Word details"), `export_btn` ("Export PDF"); signals `search_changed(str)` (debounced by `SEARCH_DEBOUNCE_MS`), `step_requested(int)` (Enter = +1, Shift+Enter and prev = -1, next = +1), `mode_changed(ViewMode)`, `notes_toggled(bool)`, `details_toggled(bool)`, `export_requested()`. Order left to right: search, counter, prev, next, mode switch, Notes, Word details, Export PDF.

- [ ] **Step 1: Write the failing tests**

```python
def test_empty_pattern_has_no_hits_and_blank_counter(...): ...
def test_zero_hits_reads_0_of_0_and_step_is_a_noop(...): ...
def test_single_hit_steps_without_a_wrap_message(...): ...
def test_steps_wrap_at_both_ends_with_the_adr_0025_messages(...): ...
def test_pattern_matching_only_gutter_or_note_digits_finds_nothing(...): ...
def test_hits_in_other_chapters_and_notes_are_counted_in_order(...): ...
def test_changing_the_pattern_resets_to_the_first_hit(...): ...
# toolbar
def test_toolbar_order_and_labels_at_1280px_do_not_clip(qtbot): ...        # sizeHint width <= 1280 minus dock
def test_mode_switch_is_exclusive_and_emits_view_mode(qtbot): ...
def test_enter_and_shift_enter_emit_step_requested(qtbot): ...
def test_search_changed_is_debounced(qtbot): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_search_hits.py tests/test_full_translation_toolbar.py -q -p no:cacheprovider -k "not header"`; expected FAIL.
- [ ] **Step 3: Implement.** Reuse `SEARCH_STYLE`/`CURRENT_SEARCH_STYLE` from `highlight_layers` and the wrap messages of `SearchController`; do **not** call `Project.search_matches` (it matches normalized roots and Modern English fields, which this window never highlighted).
- [ ] **Step 4: Run both files**; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/search_hits.py oeapp/ui/full_translation/toolbar.py oeapp/themes/default.qss tests/test_search_hits.py tests/test_full_translation_toolbar.py && git commit -m "feat(full-translation): toolbar with hit counter, stepping and a view switch (ADR 0030 D5)"`

---

### Task 15: Word details dock

**Files:**
- Create: `oeapp/ui/full_translation/details_dock.py`
- Test: create `tests/test_full_translation_details_dock.py` (a bare `QMainWindow` host, so it needs neither the old nor the new window). Nothing in `full_translation_window.py` or `token_details_sidebar.py` changes here: the old window still imports and builds `FullTranslationSidebar`, so deleting it now would leave the app broken until T16, which deletes it.

**Interfaces:**
- Consumes: Plan 4's `TokenDetailsSidebar(parent, *, show_actions: bool = True)` and restyled `DockTitleBar(dock, title="Word details")`.
- Produces: `FullTranslationDetailsDock(QDockWidget)` with `FullTranslationDetailsDock(parent: QMainWindow)`: `objectName` `full_translation_details_dock`, title bar `DockTitleBar`, `sidebar: TokenDetailsSidebar`, allowed areas left and right, closable/movable/floatable, `WA_MacAlwaysShowToolWindow`; `open_for_token(token: Token) -> None` (`show()` then `sidebar.render_token(token, token.sentence)`), `show_empty() -> None`, `set_default_width(width: int = SIDEBAR_WIDTH)` (`resizeDocks` before the window shows). The dock builds `TokenDetailsSidebar(show_actions=False)`, which hides the Edit annotation button and the ⋯ menu (Plan 4 T11 pins that keyword); no new switch is added to the sidebar.

- [ ] **Step 1: Write the failing tests** (host `QMainWindow`, tokens from `db_session`) — `test_open_for_token_shows_the_dock_with_its_details`; `test_closing_the_dock_keeps_it_closed_until_the_next_open_for_token`; `test_show_empty_renders_the_empty_state_and_keeps_the_dock`; `test_dock_uses_dock_title_bar_and_allowed_areas`; `test_toggle_view_action_and_visibility_stay_in_sync`; `test_dock_has_no_annotation_editing_controls`; `test_open_for_idiom_shows_the_dock`. (The window-level behaviours "selecting a token opens the dock" and "details button syncs" are tested in T16.)
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_full_translation_details_dock.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** The dock's visibility is the only state (the old sidebar's 300 ms width animation and `_is_sidebar_open` bookkeeping go away with `FullTranslationSidebar` in T16).
- [ ] **Step 4: Run** the file; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/details_dock.py tests/test_full_translation_details_dock.py && git commit -m "feat(full-translation): Word details in a dock with the shared sidebar (ADR 0030 D5)"`

---

### Task 16: Assemble `FullTranslationWindow`, delete the old classes, rebase the tests

**Files:**
- Modify: `oeapp/ui/full_translation_window.py` (rewrite), `oeapp/ui/token_details_sidebar.py` (delete `FullTranslationSidebar`), `tests/test_full_translation_window.py` (rebase), `tests/test_highlight_layers.py` (line 5 imports `FullProjectOldEnglishTextEdit` at module level, so deleting it breaks collection of the whole file; line ~169 asserts its `uses_highlight_layers is False`, the ADR 0004 F9 deferral this plan supersedes: replace with `ChapterTextEdit.uses_highlight_layers is True`), `tests/test_token_decorations.py` (Plan 3's `test_full_window_editor_is_inert` reads `full_translation_window.oe_edit` and asserts `uses_highlight_layers is False`: replace with the table-cell decoration case and a `ChapterTextEdit` activation case), `oeapp/ui/menus.py` only if an import changes
- Test: `tests/test_full_translation_window.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `FullTranslationWindow(project: Project, main_window: MainWindow)` keeps its name and module path. Attributes: `project_notes: list[tuple[int, Note]]`, `view_mode: ViewMode`, `toolbar`, `header`, `chapter_stack`, `notes_footer`, `details_dock`, `token_details_sidebar` (the dock's inner sidebar), `selection: ReadingSelection`, `search_hits: SearchHits`, `project_notes_dialog`, `project_notes_dialog_text`. Methods kept verbatim: `_show_project_notes`, `_navigate_to_main_sentence`, `closeEvent`, `_export_pdf`, `_start_pdf_process`, `_on_pdf_status`, `_on_pdf_finished`, `_accept_pdf`, `_open_exported_pdf`, `_show_pdf_failure`, `_discard_pdf_work_dir`. New: `set_view_mode(mode)`, `_on_search_changed(text)`, `_on_step(direction)`, `_on_note_clicked(number)`, `on_theme_changed()`. Default geometry from `ScreenFit.for_widget(self).default_geometry(1200, 800)`. The window joins `Theme.changed` through `ThemedWidgetMixin`. Layout top to bottom: toolbar, header, chapter stack (stretch 1), notes footer; dock on the right; footer visible initially only when `project_notes` is non-empty. Deleted: `FullTranslationSidebar` (`token_details_sidebar.py`, with its import in `full_translation_window.py`), `FullProjectOldEnglishTextEdit`, `FullProjectModernEnglishTextEdit`, `FullProjectTextSelector`, `FullProjectNoteWidget`, `FullProjectNotesArea`, `build_source_banner`, scrollbar sync, `splitter`, `_on_token_hovered` (the no-op), the old constants `TOKEN_HIGHLIGHT_PROPERTY`, `SENTENCE_HIGHLIGHT_PROPERTY`, `NOTE_HIGHLIGHT_PROPERTY`. Unchanged import names the tests patch: `QFileDialog`, `FullTranslationPDFExporter`, `tectonic_compile_command`, `PdfExportJob`, `QDesktopServices` stay module-level names in `full_translation_window.py`.
- Rebase map (old test to new): `test_initialization` (`chapter_stack`, `toolbar`); `test_rendering_sentences` (document text contains "First sentence", "[...]"); note numbering/highlight/deselection tests (`notes_footer.note_widgets`, SPAN layer entries instead of `NOTE_HIGHLIGHT_PROPERTY`, `selection` instead of `_on_token_selected` internals); `test_oe_edit_search_keeps_direct_path` becomes `test_chapter_search_uses_the_layer_path`; banner tests become header tests (`header.meta_label`); `test_show_notes_button_is_left_of_show_details` becomes `test_notes_button_is_left_of_word_details_button`; `test_full_translation_hides_auto_titles_and_renders_gapless_verse` becomes an assertion on the planned rows and the table (no auto titles, verse label "1" and "6", no `a5\n5` marker); the `TestHeadingRendering` class keeps its margin and character assertions against the heading cell via a `_heading_format(edit, sentence_id)` helper reading the map.

- [ ] **Step 1: Write the failing tests** (new behaviour, in addition to the rebased old ones)

```python
def test_window_has_one_scrollbar_and_no_splitter(full_window): ...
def test_mode_switch_rebuilds_and_keeps_selected_token(full_window): ...
def test_token_selection_tints_context_sentence_and_opens_dock(full_window, qtbot): ...
def test_double_click_navigates_main_window_to_the_sentence(full_window, qtbot): ...
    # mock_main_window.sentence_cards holds a card with .sentence.id; ensure_visible called
def test_notes_toggle_covers_footer_and_project_notes_item(full_window): ...
def test_details_button_and_dock_visibility_stay_in_sync(full_window): ...
def test_deselecting_keeps_the_dock_open_with_the_empty_state(full_window, qtbot): ...
def test_closing_the_dock_keeps_it_closed_until_the_next_token_selection(full_window, qtbot): ...
def test_footer_initially_hidden_without_sentence_notes(db_session, mock_main_window): ...
def test_project_notes_item_opens_the_non_modal_dialog_and_is_disabled_when_empty(...): ...
def test_search_counter_steps_and_wraps_through_the_window(full_window, qtbot): ...
def test_close_stops_the_pdf_process(full_window, tmp_path): ...            # existing test, unchanged
def test_close_with_pending_resize_timer_leaves_no_timer_running(full_window, qtbot): ...
def test_window_fits_1280x720_available_geometry(db_session, mock_main_window, monkeypatch): ...
def test_live_theme_switch_reaches_header_footer_and_chapters(full_window, monkeypatch): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_full_translation_window.py -q -p no:cacheprovider`; expected FAIL (old attributes gone, new ones missing).
- [ ] **Step 3: Implement.** `build()` calls `_build_toolbar`, `_build_header`, `_build_content`, `_build_footer`, `_build_dock`, then `_connect_signals` (each under 60 lines). Wiring: `ChapterStack` token/sentence/note signals update `ReadingSelection`, whose `changed` calls `chapter_stack.apply_selection()`, `notes_footer.clear_selection()` (unless the change is a note selection) and `details_dock`; `token_selected` opens the dock; `sentence_activated` calls `_navigate_to_main_sentence`; the toolbar's `mode_changed` calls `set_view_mode`; `step_requested` calls `search_hits.step`, marks the current hit (`set_current_hit` / `highlight_search(..., current_note=...)`), scrolls to it and shows wrap messages in the window's own `statusBar()`. `closeEvent` stops the pending resize and search timers, then keeps the existing PDF cancel body.
- [ ] **Step 4: Run** `QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_full_translation_window.py tests/test_menus.py tests/test_highlight_layers.py -q -p no:cacheprovider`, then the full suite; expected all pass. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation_window.py oeapp/ui/token_details_sidebar.py tests/test_full_translation_window.py tests/test_highlight_layers.py tests/test_token_decorations.py oeapp/ui/menus.py && git commit -m "feat(full-translation): rebuild the window on chapter tables and delete the old editors (ADR 0030)"`

---

### Task 17: Parity, small-screen and manual checks

**Files:**
- Test: `tests/test_full_translation_window.py`

- [ ] **Step 1: Write the parity tests that no earlier task owns** — `test_every_sentence_of_a_real_export_appears_once_per_column` (load `The_Battle_of_Maldon.json` through `ProjectImporter` into the test DB; assert each sentence id is in the map for both columns and Maldon's caesura runs are present verbatim; it has `verse_line_start`, so stanza rows are exercised, which the Seafarer fixture cannot do); `test_oe_text_in_the_map_equals_the_source_text_apart_from_note_numbers` (property check over the Maldon, Institutes and Cædmon fixtures); `test_pdf_export_path_is_unchanged` (the three existing export tests, untouched).
- [ ] **Step 2: Run and verify** — `.venv/bin/pytest tests/test_full_translation_window.py -q -p no:cacheprovider -k "real_export or equals_the_source or pdf_export"`; expected FAIL only if a regression exists; fix the code, not the test.
- [ ] **Step 3: Manual checks** on macOS (`make dev`, open Full Translation on Maldon (verse) and Institutes of Polity (2) (prose, the user's largest)): rows stay level while resizing; gaps look even in light and dark; the dock opens on a click and floats; the layout holds at 1280x720 (toolbar not clipped, dock does not squeeze the text below a readable width); first paint feels under a second; no stutter when scrolling. Write the findings in the task report.
- [ ] **Step 4: Commit** (only if tests changed) — `git add tests/test_full_translation_window.py && git commit -m "test(full-translation): parity and small-screen checks"`

---

### Task 18: Help, docs and the macOS help bundle

**Files:**
- Modify: `oeapp/help/topics/full-translation-window.md` (and `search-guide.md`, `notes-guide.md`, `headings.md`, `start-here.md` where they describe this window), `doc/source/changelog.rst`, `doc/source/architecture/adr_0030_full_translation_table.rst` (add a short "Implementation notes" section recording the gate numbers, the verse-number decision and the merged-heading decision)
- Regenerate: `oeapp/help/assets/*`, `oeapp/help/macos/AengliscToolkit.help` (there is no top-level `macos/` directory)

- [ ] **Step 1: Rewrite the help topic.** Replace "Left pane / Right pane / Scrolling is synchronized" with the table layout: gutter with paragraph numbers and verse line numbers (state the three numbering conventions in one short note: this window labels each stanza's first line; the reading-text export numbers every fifth line; the PDF numbers the end of a stanza), the Old English / Side by side / Modern English switch, the search counter with previous, next, Enter and Shift+Enter, the Notes toggle (sentence notes plus the **Project notes** item), Word details opening in a dock that can be detached, the document header, and Export PDF (unchanged). Keep the "Headings" paragraph, and say headings span both columns. Other topics: one-line corrections only.
- [ ] **Step 2: Changelog** — add a bullet under the unreleased heading in `doc/source/changelog.rst` (use the heading already on top; do not invent a version number; ask if the layout differs).
- [ ] **Step 3: Rebuild help** — `make help-assets` (or `.venv/bin/python scripts/build_help.py`), then `.venv/bin/python scripts/build_macos_helpbook.py`; run `.venv/bin/pytest tests/test_help_paths.py tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py -q -p no:cacheprovider`; expected all pass. Check that `git status` lists the regenerated `.html`, `.qch`, `.qhc` and the macOS bundle files and nothing unrelated.
- [ ] **Step 4: Final gate** — `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, `make napoleon-gate`, full suite `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`, `graphify update .`. Report pre-existing or unrelated failures separately.
- [ ] **Step 5: Commit** — `git add oeapp/help doc/source/changelog.rst doc/source/architecture/adr_0030_full_translation_table.rst && git commit -m "docs(full-translation): help topics, changelog and macOS help bundle for the table layout"`

---

## Self-Review

- **Spec coverage.** D1: T1, T2, T5, T10 (table per chapter, one scrollbar, scroll sync deleted in T16, mode rebuild T10/T16, three heading roles T5). D2: T5 (no inline numbers, paragraph number). D3: T4, T6 (29 px, first-line label, 3+ space run with letter spacing totalling 1.25 em (negative for long runs; the ADR's "clamped at zero" is reported for an ADR edit), em-space fallback conditional, b-verses unaligned, b-only indent; the plan's numbering decision recorded in the intro and T18). D4: T7, T8, T9 (map from rendered text, merged editor, selection, token/sentence/note/search highlighting, layers, decorations, click/double-click/hover kept). D5: T12, T13, T14, T15, T16 (search with counter and stepping, segmented switch, Notes toggle with the Project notes item, Word details dock with `DockTitleBar`, header with hover text, PDF unchanged, `closeEvent`, `Theme.changed`). D6: T1, T10, T11. Consequences: tests rebased (T16), "substantially rewritten" (T16), mode rebuild (T10). Every "what the window does today" bullet maps to a kept behaviour (banner to T13; notes dialog to T12/T16; search highlighting to T9/T14; double-click, click, sidebar-on-selection, PDF stop to T8/T15/T16; heading display to T5; verse numbers to T6; the F9 deferral to T9).
- **Step scan.** Every task has failing test, run-to-fail with expected output, implement, run-to-pass, commit. T11 is conditional by an explicit gate rule; T17 step 4 commits only if tests changed.
- **Type consistency.** `ViewMode`/`Column` (T3) are used unchanged in T5-T16; `TableRow`/`ChapterRows` (T2) feed `ChapterTableBuilder.build` (T5); `PositionMap.token_to_position` (T7) is what `HighlightLayers` reads through `ChapterTextEdit.token_to_position` (T8/T9); `ReadingSelection` (T8) is passed to `ChapterStack` (T10) and `apply_selection`; `StackHit`/`Hit` (T10/T14) share `(chapter_index, sentence_id, column, start, end)`; `NotesFooter.highlight_search(text, current_note)` (T12) is what T16 calls; `set_current_hit` (T9) is what T16 calls. Plan 3 style names in T9 are flagged as assumptions to rename on contact.
- **Review Focus.** 1: T4, T6, T8. 2: T2, T5. 3: T7, T9, T14. 4: T10, T16. 5: T9.
- **Proportion.** Signatures, pinned values and test assertions only; bodies appear solely for the caesura formula and the lookup rules the tests do not determine.

## Review log

Adversarial review against ADR 0030, the code, a set of offscreen Qt spikes, and Plans 1-4. Each line is one change made to this plan.

- T4 and Review Focus 1 (BLOCKER): the clamp-at-zero letter-spacing formula leaves every run of 5 or more spaces at its natural width (DOE 23 px: 31 px for 5, 94 px for 15, 244 px for 39, against a 28.75 px target), and the Seafarer fixture has runs of 4 to 39. Removed the clamp (spacing goes negative; measured 28.83 px and 29.25 px for 15 and 39), changed the 3/4/15 test to 3/4/5/15/39, replaced the "60 spaces clamps to 0" test, and added a "never below zero width" test. The ADR text "clamped at zero" needs an edit (reported separately).
- T4 test: `block.layout().lineAt(0)` on an unlaid-out document segfaulted PySide in a spike; added the `setTextWidth` / `size()` and keep-alive instruction.
- T3, T5, T7 (MAJOR): the plan keyed the position map by `TOKEN_INDEX_PROPERTY`, which holds `token.order_index` (repeats in every sentence), while `HighlightLayers` and `HighlightEntry` use token ids. Added `TOKEN_ID_PROPERTY = UserProperty + 17`, wrote it in T5, read it in T7, and stated that `token_to_position` is keyed by id.
- T3 (MAJOR): deleting lines 66-75 of the old window removes `TOKEN_/SENTENCE_/NOTE_HIGHLIGHT_PROPERTY` that the old editors still use until T16, breaking the app at T3. Narrowed the deletion to the moved definitions, said line numbers drift after Plans 1-3 and to locate by symbol.
- T15 and T16 (MAJOR): T15 deleted `FullTranslationSidebar` while the old window still imports and builds it (app broken between commits) and its tests needed the T16 window. Moved the deletion to T16, made T15's tests standalone in `tests/test_full_translation_details_dock.py`, moved the window-level dock tests to T16.
- T15 and Plan 4 contract: replaced the conditional `set_editing_enabled` with `TokenDetailsSidebar(show_actions=False)` (now pinned in Plan 4 T11).
- T16 (MAJOR): `tests/test_highlight_layers.py` imports `FullProjectOldEnglishTextEdit` at module level and asserts it is not layer-based; Plan 3's `test_full_window_editor_is_inert` reads `oe_edit` and asserts the same. Both break when the class is deleted and neither was in the rebase map. Added both files and the replacement assertions.
- T9: `TokenDecorations` (Plan 3) takes block origins from `layout.position()`, which is cell-relative inside a table (spike: (0, 29) against a bounding-rect top of 56). Made the `blockBoundingRect` source an explicit step with `oeapp/ui/token_decorations.py` and its test in the file list; the old "fix it if the test fails" wording left the ownership open. Corrected the "after scrolling" test, since the chapter widget does not scroll.
- T8, T10: `documentSizeChanged` is a signal of the document layout, not `QTextDocument`, and does not fire on a width-only re-wrap; stated the source and the resize hook. A scrollbar-less `QTextEdit` accepted a wheel event without moving the outer scroll area in a spike; added `wheelEvent` forwarding and `test_wheel_over_a_chapter_scrolls_the_stack`.
- T14: reuse Plan 4's `SearchLineEdit` instead of a second Shift+Enter implementation; `variant="segment"` does not exist in Plan 1's QSS, so T14 now adds the rule to `default.qss` and `git add`s it.
- T1: added the PROVISIONAL rule when no user export is available (the ADR's gate names the user's largest real project), a `relayout_all_s` informational column (a non-lazy stack relayouts every chapter in one debounce, while the ADR budget is per visible chapter), and the spike-derived expectation that the linear 0.9 ms/row cost makes T11 likely.
- Constraints: added the `UOW_GUARDED_MODULES` rule (`tests/test_models_never_commit.py` fails for new db_session modules importing services).
- Intro: `ThemedWidgetMixin` is `oeapp.ui.mixins.ThemedWidgetMixin`, and Plan 1 exposes `Theme.current()`, not `.palette`.
- T18: the macOS bundle is `oeapp/help/macos/AengliscToolkit.help`; `git add macos` named a directory that does not exist.
- Noted, not changed: `texts/The_Seafarer.json` has no `verse_line_start`, so `Sentence.is_verse` is false for it and its caesura runs render in prose rows with no gap treatment; T6's visual check and T17's manual check need a project with verse line numbers to exercise stanza rows.
