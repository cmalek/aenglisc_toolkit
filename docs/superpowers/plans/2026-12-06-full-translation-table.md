# Full Translation as One Table Document Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Full Translation window shows the Old English and Modern English in one `QTextTable` per chapter (gutter / OE / ME), so paragraph tops and stanza tops align by construction, with one scrollbar, a verse gutter, caesura gaps, a toolbar with a hit counter, a notes footer, a document header and a Word details dock.

**Architecture:** `FullTranslationRowPlanner` (service, no Qt) turns a project into `ChapterRows` of heading, paragraph and stanza rows. `ChapterTableBuilder` writes one chapter into a `QTextDocument` (collaborators: three row writers, `CaesuraSpacer`, `HeadingStyle`). `PositionMap` is read back from the rendered document. `ChapterTextEdit` (one per chapter, subclass of `OldEnglishTextEdit`) replaces both old editors and the selector; `ChapterStack` stacks the chapter widgets in one scroll area. `NotesFooter`, `DocumentHeader`, `FullTranslationToolbar` and `SearchHits` are the chrome collaborators; `FullTranslationWindow` becomes a thin shell. The performance gate (T1) runs first and decides whether T11 (lazy chapter widgets) is needed.

**Tech Stack:** Python, PySide6 6.12 (offscreen tests), pytest-qt, SQLAlchemy test fixtures. No new dependency.

**Spec:** `doc/source/architecture/adr_0030_full_translation_table.rst` (Accepted, with its 2026-12-10 amendment). Also ADRs 0004, 0014 (D3), 0018, 0025, 0026, 0027 (D9), 0028, 0029 (and their dated amendments). Plans 1-4 and their polish are **built and committed on `ui-redesign-visual-system`** (unmerged, unpushed; the user's standing instruction is to keep that branch as is until all plans are done). Symbols and line counts below were checked against HEAD `55f72f0` on 2026-12-10; locate everything by symbol name, line numbers drift. What Plan 5 builds on: `oeapp.ui.theming` (`Palette` with hex-string fields, `theme()` and `Theme.current() -> Palette` (a method; no `.palette` property), `Theme.changed` emitting the new `Palette`), `oeapp.ui.mixins.ThemedWidgetMixin` (its hook is `on_theme_changed(self, palette)`), the QSS property `variant` (`set_style_property`), `SentenceSelection` (`oeapp/ui/sentence_selection.py`), `TokenDecorations` (with `block_origin`, already table-safe) and the `HighlightEntry`/`HighlightStyle` extensions, `SearchScope` (`oeapp/ui/search_scope.py`; used by the main window, not by this window), `SearchLineEdit` (`oeapp/ui/search_field.py`), the restyled `DockTitleBar(dock, title)`, `TokenDetailsSidebar(parent, *, show_actions=True)`, and `NoteBadge` (`oeapp/ui/note_badge.py`, ADR 0029 note pill).

## Reconciliation 2026-12-10

This plan was written on 2026-12-06, before Plans 1-4 were built. Reconciled with the code at HEAD `55f72f0`, ADRs 0026-0029 and ADR 0030's amendment of the same date. Task numbering, the row model and the Review Focus format are unchanged. Changed, and why:

- **Font: Junicode, not DOE** (ADR 0030 amendment 2026-12-08). Measured at 23 px: space advance 5.578 px, `CAESURA_EM` 1.25 em = 28.75 px, per-character spacing +4.005 / +1.609 / +0.172 px for runs of 3 / 4 / 5 spaces, and negative from **six** spaces (6: -0.786, 15: -3.66, 39: -4.84). The real Maldon (323 runs) and Cædmon (9 runs) caesuras are all exactly five spaces, so they take the small positive spacing; only longer runs (Seafarer has 4 to 39, but it has no `verse_line_start`, so today it renders as prose rows without gap treatment; see the last review-log line) and the synthetic 15-space gate run exercise the negative path. U+2003 and U+2005 exist in Junicode. T1 and T4 expectations are recomputed. `qapp` does not register fonts, so Junicode-dependent tests and the gate script call `register_fonts()` (`oeapp/ui/application.py`).
- **Note markers are painted pills, not superscripts** (ADR 0029 note pill). The text holds transparent NBSP-wrapped gap text (`NoteBadge.gap_text`) and `NoteBadge.paint_in_text` paints the pill from the editor's `note_badges` list. T5, T7, T8, T9, T12 and T16 are rewritten for gap text: the builder writes gaps into a `QTextDocument`, `PositionMap` reads them back, content ranges (search) exclude them, a click inside a gap range selects the note, and the notes footer uses the same pill.
- **Plan 3 names**: there is no `NOTE_SPAN_STYLE`; a note span uses `SPAN_STYLE` (a one-token note is a span tint, not the ring) and the selected word uses `SELECTION_STYLE` (ring). `TokenDecorations` already takes block origins from `documentLayout().blockBoundingRect` (`token_decorations.block_origin`, pinned by `test_block_origin_is_right_inside_a_table_cell`), so T9 no longer edits it.
- **Branch**: continue on `ui-redesign-visual-system`; no new branch, merge or push.
- **Guards and tests** the plan missed: `FullProjectNoteWidget[selected]` and `#source_banner`/`#full_toolbar` QSS selectors (`oeapp/themes/default.qss`) must follow the renames; `tests/test_token_details_sidebar.py` and `tests/test_project_workspace_selection.py` also touch classes this plan deletes or keeps; `test_full_window_editor_is_inert` lives in `tests/test_full_translation_window.py`; the exact `test_runtime_session_freeze` allowlist; `ChapterTextEdit` must not re-add `ThemedWidgetMixin`.
- **Help**: the topics that describe this window are `full-translation-window.md`, `export-formatting.md`, `project-export-import.md`, `headings.md` (and `notes-guide.md`, which still says "superscript" for note markers since the pill change); menu paths in them already read **View → Full Translation**.
- **Decided by the user 2026-12-10** (recorded here and in ADR 0030's amendment): (1) the Modern English column uses **Inter in the `text_modern` colour**, the Old English column Junicode, and the two columns must **match in line height and visual size** (pinned requirement and tests in Global Constraints, T5, T6, T17); (2) the sentence tint stays the accent tint (`HighlightStyle("accent")`), checked against the note-span tint in the T17 manual check; (3) a selected footer note uses an `accent` tint with normal text, so its pill stays visible; (4) a hit is a result, not an occurrence, as in the main window: one stop per sentence column or per note, the first occurrence in it is the Current Match; (5) the two real exports are official fixtures, `tests/fixtures/The_Battle_of_Maldon.json` and `tests/fixtures/The_Institutes_of_Polity_2.json` (committed; tests and the gate script require them, no skip logic); (6) `ChapterSlot`, `StackHit` and `Hit` stay in `oeapp/ui/full_translation/` (ADR 0026 D1 precedent); (7) Esc clears the toolbar search field; (8) `_navigate_to_main_sentence` stays verbatim (loaded cards only, no loading, no guard call).
- **Mockups.** `Full.dc.html` (prose) and `FullVerse.dc.html` (verse), dark; the light variants differ only in colour. `Annotate.dc.html` and `Quire.dc.html` at the repo root cover the Annotate dialog only (Quire is the rejected direction B, not adopted). Where the mockups pin something ADR 0030 leaves open, this plan follows the mockup (pill, Notes section, toolbar, gutter and header strip). Where they conflict with an ADR 0030 decision or with the user's column-match requirement, the ADR or requirement wins and the difference is listed in ADR 0030's amendment: Gentium Book Plus (the mockups) against Junicode (the app, ADR 0030 amendment 2026-12-08); prose ME at 15 px with line-height 1.7 against OE at 20 px / 1.55 (the plan pins one pitch for both columns); the counter text keeps the main window's exact `n / m` form, not the mockup's "1 of 2" (decided 2026-12-10), though it sits inside the field as drawn; the mockup's "Edit details" link is dropped entirely (the window is view-only, every edit happens in `MainWindow`) and replaced by a **Project info** button in the document header (decided 2026-12-10, T13A); the notes dock is 300 px wide in the mockup and 350 here (`SIDEBAR_WIDTH`; needs a decision); the current search hit is filled with the accent in the mockup but keeps `CURRENT_SEARCH_STYLE` here (ADR 0025); heading rows are italic 12 px muted in the mockup but `HeadingStyle` rules govern here (ADR 0014 D3). The mockups draw only the **collapsed** Notes bar; the expanded state is derived (T12A).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd`, never bare `cd`; `source .venv/bin/activate` before Python work. Run Qt tests with `QT_QPA_PLATFORM=offscreen`.
- After Python edits: `.venv/bin/ruff check` and `.venv/bin/mypy` on touched files, then `make napoleon-gate`; fix everything reported (report pre-existing or unrelated failures separately). After code changes run `graphify update .`.
- Docstring contract for non-test code: class docstrings describe the contract and list constructor `Args:`; function docstrings have a brief description plus only the applicable sections (`Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`/`Yields:`); Napoleon `#:` comments on class attributes, `__init__` instance attributes and module globals.
- Methods and function bodies at most 60 lines. One responsibility per class; constructor injection; thin facades; per-run mutable state in one orchestrator. Prefer cohesive classes over loose function collections.
- Data models (`@dataclass`, Pydantic, ORM) go in `oeapp.models`; business logic in `oeapp.services`; all UI in `oeapp.ui` (new code in `oeapp/ui/full_translation/`; the package name does not collide with `oeapp/ui/full_translation_window.py`). No schema change, so no Alembic migration. Fat-ORM rule: on classes that define a `list()` classmethod use `builtins.list[T]`. UI-state dataclasses that hold Qt objects or search state (`ChapterSlot`, `StackHit`, `Hit`) stay beside their UI collaborator, the precedent being `Palette`, `HighlightStyle` and `HighlightEntry` (ADR 0026 D1); the row model (`TableRow`, `ChapterRows`) is in `oeapp.models`.
- Theming (ADR 0026): no `setStyleSheet` in new code (`test_window_does_not_read_theme_setting` scans `full_translation_window.py`; the new package follows the same rule); QSS lives in `oeapp/themes/default.qss` with `$token` placeholders and **no `font` rules** (`test_template_has_no_font_rules`), so fonts are set in code (`oeapp.ui.theming.OE_FAMILY`, `ui_font`). Colors come from `Palette` roles through `theme().current()`: `window`, `toolbar`, `card`, `chip`, `divider`, `muted`, `faint`, `text_primary`, `text_body`, `text_secondary`, `text_modern`, `accent`, `on_accent`, `positive`, `card_active_outline`. Widgets that paint with a palette color subclass `ThemedWidgetMixin` and override `on_theme_changed(self, palette)`; `OldEnglishTextEdit` already is one, so `ChapterTextEdit` does not add the mixin again.
- Edit-mode guard (ADR 0029 amendments): opening this window is not guarded and nothing in it loads a section or the project, so it needs no `EditModeGuard` call. `_navigate_to_main_sentence` only selects and focuses a card that is already loaded; it must stay that way. Any change that makes it load a section (for example through `ProjectWorkspace.navigate_to_sentence`) must call `main_window.edit_guard.blocked("navigate")` first. T16 pins the current behaviour.
- Implement the correct product code directly: no monkey-patching, startup hooks or indirection to dodge doc-gate noise.
- The app is used by students on small screens: size from `availableGeometry` (`ScreenFit`) and check the layout at about 1280x720; users are on macOS.
- In-app help is part of the feature: update `oeapp/help/topics/full-translation-window.md` and every topic that describes this window, and rebuild the macOS help bundle (last task).
- Not changed: `pdf_export_job.py`, `FullTranslationPDFExporter` and the PDF/reading-text exports (no golden-file churn), `Project.search_matches`, `SearchResult`, `MainWindow.ensure_visible`, the data convention (caesura = three or more spaces).
- Do not weaken, delete or skip an existing test except where T16 rebases `tests/test_full_translation_window.py`, `tests/test_highlight_layers.py` and `tests/test_token_details_sidebar.py` (every old assertion either moves to the new API or is replaced by a named test below). Tests never read the user's private database. Mock external boundaries only.
- `tests/test_models_never_commit.py::test_every_ui_unit_of_work_test_module_is_classified` fails for a new `tests/test_*.py` that uses `db_session` and imports `oeapp.commands`, `oeapp.services` or `oeapp.ui.dialogs`. Every new test module below that does (`test_full_translation_rows`, `test_note_numbering`, and any of `test_chapter_table_builder`, `test_position_map`, `test_chapter_text_edit`, `test_chapter_stack`, `test_search_hits`, `test_notes_footer` that imports the planner or a service) must be added to `UOW_GUARDED_MODULES` in `tests/conftest.py` in the task that creates it. A guarded module's `db_session` tests must also end with no flushed-but-uncommitted changes (`assert_unit_of_work_closed`), so every setup helper commits as `make_full_window` does (`get_runtime_session().commit()`).
- `tests/test_runtime_session_freeze.py` keeps an exact allowlist of `get_runtime_session`-style lookups per module: new modules in `oeapp/ui/full_translation/` and `oeapp/services/` take a `Project` or ORM objects as arguments and use no runtime-session lookup. The window module has none today (`ViewMenu._show_full_translation` is the one allowlisted caller).
- `sentence_card.py` stays under 1285 lines (`tests/test_sentence_card_structure.py`; it is 1284 now); Plan 5 does not edit it. `MockMainWindow` in `tests/conftest.py` already carries a real `EditModeGuard`, `sentence_cards` and `project_ui.selection`; it has no `ensure_visible`, so tests that need it set `mock_main_window.ensure_visible = MagicMock()`.
- Commit with explicit `git add <paths>`; never `git add -A` (unrelated `graphify-out/` changes and untracked repo-root files exist). Work on the current branch `ui-redesign-visual-system`: **do not create or switch branches, merge or push** (the user keeps this branch as is until all plans are done). Plan approval authorises these commits, not a push or a PR. Every task commit leaves the full suite green.
- The view modes, row model and pinned numbers below are the contract; a task that needs to change one stops and says so.

Pinned values (module constants, `Final`): `GUTTER_WIDTH_PX = 44`, `VERSE_LINE_HEIGHT_PX = 29`, `CAESURA_MIN_RUN = 3`, `CAESURA_EM = 1.25`, `B_ONLY_INDENT_EM = 8.0`, `ROW_GAP_PX = 12` (6 above, 6 below each row), `RELAYOUT_DELAY_MS = 150`, `SEARCH_DEBOUNCE_MS = 200`, `TOOLBAR_HEIGHT_PX = 56` (= `MainToolbar.HEIGHT`), `SIDEBAR_WIDTH = 350` (= `MainWindow.SIDEBAR_WIDTH`, the main details dock's default width; the mockup shows 300), `NOTES_BAR_HEIGHT_PX = 44` (the collapsed Notes bar, from the mockup), `NOTES_FOOTER_MAX_HEIGHT_PX = 160` (the whole expanded Notes section including its bar; today's notes area caps at 200), `NOTES_ANIMATION_MS = 150`, `FIRST_PAINT_BUDGET_S = 1.0`, `RELAYOUT_BUDGET_S = 0.3`. `GUTTER_WIDTH_PX` is **44** and `COLUMN_GAP_PX = 32` (the verse mockup's `44px 1fr 1fr` grid with a 32 px gap; the prose mockup has 34 px and 28 px, one width keeps the header strip aligned); the T17 manual check compares the spacing with the mockup and the constants are tuned there, tests read them.

**Typography and the column-match requirement (user, 2026-12-10).** The Old English column is Junicode (`OE_FAMILY`) at 23 px (the spiked configuration; today's window sets Helvetica 16 on both editors). The Modern English column is **Inter** (`ui_font`, Regular) in the `text_modern` colour at `ME_FONT_PX = 18` (measured 2026-12-10: Junicode 23 px has x-height 9.53 px, Inter 18 px 9.81 px and Inter 17 px 9.27 px, so 18 gives the closest x-height and a comparable visual weight; the mockup draws Inter smaller still, 15 px, which would read lighter than Junicode). **Both columns use one fixed block line height, `PROSE_LINE_HEIGHT_PX = VERSE_LINE_HEIGHT_PX = 29`** (`QTextBlockFormat.setLineHeight(29, FixedHeight)` on every OE and ME block, prose and verse, so Junicode's natural 29.19 px and Inter's natural 21.8 px both become 29 px). The requirement, stated so no task can drop it: (a) per-line pitch is identical in OE and ME for prose and stanza rows, (b) a paragraph's top is the same in the gutter, OE and ME cells, (c) a stanza's lines sit on the same 29 px grid in both columns. Concrete tests: T5 `test_prose_line_pitch_is_identical_in_oe_and_me`, T6 `test_stanza_line_pitch_is_29px_in_both_columns_even_when_a_line_wraps` and `test_me_font_is_inter_in_text_modern_colour_at_the_pinned_size`, T17 `test_rendered_line_pitch_matches_across_columns_for_a_real_export` and a manual visual check. `ME_FONT_PX` is the one value the visual check may retune; the tests read the constant. The gutter number is Inter semibold 12 px in the `muted` role, top-aligned with the first line (the mockup: 12 px, weight 600, tabular numbers; the paragraph number takes the `accent` role while its paragraph holds the selection). Junicode at 23 px: space advance 5.578 px, 1.25 em = 28.75 px.

Decisions this plan takes where ADR 0030 leaves room:

- **Verse numbers.** The window labels the first line of a stanza with `Sentence.verse_line_start`. It is **not** aligned with the reading-text export (a number on every fifth line of a running count) or the PDF (`verse_line_end` after the stanza). Exports are out of scope and their golden tests stay; the three conventions are documented in the help topic.
- **Paragraph number** is `Paragraph.order` (1-based within its section), printed on the first row of a paragraph only; a paragraph split by a heading prints no number on its continuation row.
- **Merged heading cell.** One cell spans gutter, OE and ME. Side by side it holds the OE heading text and, when `HeadingStyle.modern_text` differs from it, the ME text in a second block with the same style; single-column modes show that column's text. ADR 0014 D3 still holds: no separate title line, auto titles never print, the chapter heading is capitals, nothing inserts a page break.
- **Unified selection tint.** The sentence of the selected token or the clicked ME sentence is tinted in both columns (today OE shows a token mark plus an ME tint, and an ME click tints OE). The colour is not specified by ADR 0030 or the code (today it is the hard-coded `#fff9c4` yellow, which ignores the theme). **Decided:** `HighlightStyle("accent")` through `HighlightLayers.range_selection`, i.e. the palette accent tint; the T17 manual check confirms it stays distinguishable from a note span (`SPAN_STYLE`, also an accent tint) in both themes, and only then does the tint stay.
- **Search** is the raw case-insensitive substring match of today, over rendered content cells only (never gutter numbers, never the digits inside a note-pill gap). A hit is a **result, not an occurrence**, as in the main window (changelog 1.3.2): one stop per sentence column (OE or ME) or per footer note that contains the pattern, and the first occurrence in it is the Current Match (CONTEXT.md); all occurrences are tinted. A pattern that would span a note-pill gap finds nothing, as in the card editor and today's window. The window has no scope chip (`SearchScope` is the main window's): it searches whatever is rendered, Old English, Modern English and the notes footer. The first hit becomes current and is revealed (ADR 0022), Enter and Shift+Enter step with wrap, Esc clears the field (`SearchLineEdit.escape_pressed`, as the main search), the current hit uses `CURRENT_SEARCH_STYLE` (ADR 0025).
- **Note markers.** Each note number is its own pill (one gap per note after the note's `end_token`, as today's window; the card joins several into "1,2"), drawn by `NoteBadge` over transparent NBSP-wrapped gap text: 16 px high, at least 16 wide, 3 px padding, bold Inter 11 px, `accent` fill with `on_accent` number, centre about 0.7 em above the baseline, 2 px after its word, no taller line. Gap text is not content: it is outside search ranges, and a copy across it still holds the number, as in the card (ADR 0029). Pills are painted from the palette at paint time, so a theme switch needs only a viewport update. A pill that wraps across two visual lines is left as plain space (`NoteBadge.paint_in_text`). The numbering is project-wide here (`NoteNumbering`), per sentence in the card.
- **Clicks are read-only.** Clicking a note pill selects that note (footer row selected, its tokens tinted with `SPAN_STYLE`, also for a one-token note; clicking it again clears) and scrolls the footer to it; clicking a footer row does the same. Shift+click and Cmd/Ctrl+click are ordinary clicks: the note-span and idiom gestures of ADR 0029 belong to the main editor, and today's `FullProjectTextSelector.select_tokens` ignores modifiers. A selected word uses the ring (`SELECTION_STYLE`); the part-of-speech, case and number mode layer is not used here (the help topic says so).
- **Notes section** (the user's favourite part of the mockup; T12A). A bar below the chapter stack that is **collapsed** by default and **expands** to the per-sentence notes. It is hidden when the project has no sentence notes. The collapsed bar is the mockup's: `NOTES_BAR_HEIGHT_PX` (44) high, 1 px top rule in `divider`, `toolbar` surface, 24 px side padding, 12 px gap, 13 px text in `text_secondary`; a 14 px chevron-up icon, then **Notes** (semibold, `text_body`), then the pills of the notes in view (4 px gap; prose shows one pill), then the text of the first of them in `muted`, single line, ellipsized. Its count reading ("46 notes" in `muted`, shown when no note is in view, and the badge on the toolbar **Notes** button, the mockup's accent-tint pill with the total) is the visible note count. The same bar toggles; the **Notes** toolbar button toggles the same state; they stay in sync. Expanded, the bar stays on top with a chevron-down icon and the rows follow, each with the same painted pill before its text (`ClickableNoteLabel.set_number`; the footer pill is not raised, the mockup's `.pill.pl`), scrolling inside the section when taller than `NOTES_FOOTER_MAX_HEIGHT_PX`. Clicking a row, or a pill in the text, scrolls to and selects that note and tints its span. Collapsed or expanded is remembered across sessions in `QSettings` (key `full_translation/notes_expanded`; `WindowStateStore` is main-window specific and is not reused). The toggle animates the height over `NOTES_ANIMATION_MS` (a `QVariantAnimation` on `maximumHeight`, no new dependency); restoring the saved state at start-up is instant. The bar is a button for the keyboard (Tab focus, Space and Enter toggle) with accessible names ("Notes, collapsed, 3 notes"); the Full Translation window stays read-only: the details dock hides annotation-editing controls and a double-click navigates to the main window. Project notes are **not** in this section: the single place for them is the Project info dialog opened from the document header (T13A), so the old "Project notes" item is removed. The toolbar **Notes** count badge always shows the **total** number of sentence notes in the project (decided 2026-12-10), never the in-view count; the bar's in-view pills are as drawn in the mockup.
- **Entry points** are unchanged: **View → Full Translation** (Ctrl+Shift+F) and the main toolbar's Full translation button both call `ViewMenu._show_full_translation`, which constructs `FullTranslationWindow(project, main_window)`. Export PDF stays in this window's toolbar only (File → Export has no PDF item).
- Ctrl+C now copies the selected text (today the inherited key handler swallows it).

## Review Focus

Inputs the ADR implies but no happy-path test exercises. Each has a test in the named task.

1. **Caesura edge cases**: a line that starts with spaces (b-verse only), a run whose natural width exceeds 1.25 em (every run of six or more spaces in Junicode at 23 px, i.e. Seafarer-style caesuras; the spacing goes negative; the real Maldon and Cædmon runs are five spaces and stay slightly positive), a run that wraps onto the next visual line, and copy across a caesura returning the original characters (T4, T6, T8).
2. **Rows with no obvious home**: sentences with no paragraph, a chapter whose only row is a heading, a heading with empty Modern English, a prose paragraph split by a heading (T2, T5).
3. **Search over non-content**: a pattern that matches a gutter number, the digit inside a note-pill gap or a heading; zero hits (`0 / 0`, no crash); one hit; wrap at both ends; a hit in a chapter that is off screen (T7, T9, T14).
4. **State across rebuilds**: switching view mode keeps the selection and the sentence at the top of the viewport; selecting in chapter 2 clears chapter 1; a resize burst relayouts once; closing with a pending resize timer or a PDF compile leaves nothing running; a double-click navigation while another card is in Old English edit mode leaves that edit untouched (T10, T16).
5. **Painted marks inside table cells**: `TokenDecorations` rectangles (`block_origin` is already table-safe) and `NoteBadge` pills (placed from `cursorRect`) must land inside the token's own cell, not at a document-relative offset, in the OE column of a prose row and of a stanza row with a fixed 29 px line height; a pill that falls on a wrapped line stays plain space; a click on the left or right half of a pill selects the note, not the word before it (T8, T9).

## File Structure

- Create `oeapp/models/full_translation_rows.py` (`RowKind`, `TableRow`, `ChapterRows`), `oeapp/services/full_translation_rows.py` (`FullTranslationRowPlanner`), `oeapp/services/note_numbering.py` (`NoteNumbering`).
- Create package `oeapp/ui/full_translation/`: `__init__.py`, `view_mode.py`, `properties.py`, `heading_style.py`, `caesura.py`, `row_writers.py`, `chapter_table_builder.py`, `position_map.py`, `reading_selection.py`, `chapter_text_edit.py`, `chapter_stack.py`, `notes_footer.py`, `document_header.py`, `search_hits.py`, `toolbar.py`.
- Modify `oeapp/ui/full_translation_window.py` (1918 lines, rewritten to a shell that keeps the PDF methods and project-notes dialog verbatim), `oeapp/ui/highlight_layers.py`, `oeapp/ui/oe_text_edit.py` (two seams: `find_pattern_ranges`, and `insert_note_gap` calls the new `NoteBadge.gap_format`), `oeapp/ui/note_badge.py` (new `gap_format(properties)` classmethod shared by `insert_note_gap` and the table builder), `oeapp/ui/token_details_sidebar.py` (delete `FullTranslationSidebar`), `oeapp/themes/default.qss` (rename `FullProjectNoteWidget[selected="true"]` to the new row class, replace `#source_banner`/`#full_toolbar` with the new header and toolbar object names, add the segment variant). `oeapp/ui/menus.py` and `oeapp/ui/main_toolbar.py` need no change: `menus.py` imports `FullTranslationWindow` from the same module path and constructs it with the same arguments (verified).
- Create `scripts/gate_full_translation_table.py` (the T1 gate, kept rerunnable).
- Tests: create `tests/test_full_translation_rows.py`, `tests/test_view_mode.py`, `tests/test_note_numbering.py`, `tests/test_caesura.py`, `tests/test_chapter_table_builder.py`, `tests/test_position_map.py`, `tests/test_chapter_text_edit.py`, `tests/test_chapter_stack.py`, `tests/test_notes_footer.py`, `tests/test_search_hits.py`, `tests/test_full_translation_toolbar.py`; rebase `tests/test_full_translation_window.py`; touch `tests/test_highlight_layers.py` (line 7 imports `FullProjectOldEnglishTextEdit`, line ~162 asserts `uses_highlight_layers is False`), `tests/test_token_details_sidebar.py` (imports `FullTranslationSidebar` at line 13, parametrizes over it at ~456 and tests its hidden actions at ~1070-1093: keep the `show_actions=False` assertions against `TokenDetailsSidebar(show_actions=False)`), `tests/test_note_badge.py` (a `gap_format` case) and `tests/conftest.py` (`UOW_GUARDED_MODULES`). `tests/test_project_workspace_selection.py::test_full_translation_jump_selects_the_card` calls `FullTranslationWindow._navigate_to_main_sentence(fake, id)` on a fake and must keep passing unchanged, which is why that method stays verbatim.
- Docs: `oeapp/help/topics/full-translation-window.md`, plus one-line corrections in `export-formatting.md`, `project-export-import.md`, `headings.md` and `notes-guide.md` (note markers are pills; the topic still says superscript) where they describe this window; `start-here.md` only links to it. `doc/source/changelog.rst` (top heading is `1.3.2 (unreleased)`), regenerated help assets and macOS help bundle.

---

### Task 1: Performance gate (ADR 0030 D6) - gates D1

**Files:**
- Create: `scripts/gate_full_translation_table.py`
- Modify: this plan (results table below)

**Interfaces:**
- Produces: `python scripts/gate_full_translation_table.py [--json PATH ...] [--beowulf] [--synthetic ROWS] [--chapters N] [--real]` printing, per input, `rows`, `chapters`, `build_s`, `first_paint_s` (create widgets, `show()`, `processEvents`, force layout of every chapter) and `relayout_s` (resize the viewport 100 px narrower, processEvents, per visible chapter). `--real` swaps the embedded throwaway builder for `ChapterTableBuilder` (used again in T10). It also prints `relayout_all_s` (the same 100 px narrowing measured over **every** built chapter, informational): a non-lazy stack relayouts all chapters inside one debounce, not only the visible one.

- [ ] **Step 1: Confirm the branch** — `git branch --show-current` must print `ui-redesign-visual-system`; create no branch (Plans 1-4 are committed here, unmerged and unpushed, and the user keeps the branch as is). Baseline: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider 2>&1 | tail -3`; expected all pass.

- [ ] **Step 2: Write the script.** Inputs become plain `(role, oe, me, is_verse)` rows with no database: a project-export JSON (`sentences[]` with `paragraph_ref.chapter_number`, `text_oe`, `text_modern`, `heading_role`; verse when `verse_line_start` is set or `text_oe` has `\n`), `texts/Beowulf.txt` (blank-line groups become stanzas, no ME so the OE text stands in for it), and a synthetic project (`--synthetic 5000 --chapters 50`, three columns of about 350 characters like the spike, 20 percent stanzas with a 15-space caesura). The script creates its own `QApplication` and calls `register_fonts()` (`oeapp/ui/application.py`) first, so the Old English face is Junicode at 23 px (`OE_FAMILY`) as in the spike configuration and the Modern English column is **Inter at `ME_FONT_PX` (18) in the fixed 29 px line height**, the configuration the window will ship; it prints both families it got, and a fallback family for either invalidates the run. The embedded builder sets the fixed 29 px line height on prose blocks too, so the first-paint and relayout numbers include the Inter column (re-measure: Inter changes the wrapping, so the row heights and the layout cost differ from the all-Junicode spike). The embedded builder mirrors D1-D3: `insertTable` (3 columns), `mergeCells(r, 0, 1, 3)` for headings, a fixed 29 px line height on verse blocks, gutter text in cell 0, `setColumnWidthConstraints`, and absolute letter spacing on each caesura run, `(28.75 - n * space_advance) / n` px per character, so the gate pays T6's per-run format cost. Expected for Junicode at 23 px (space advance 5.578 px; the code reads the advance from `QFontMetricsF`, these are the check values): 3 spaces +4.005, 4 +1.609, 5 +0.172, 6 -0.786, 15 -3.661, 39 -4.841; measured laid-out run widths 28.73, 28.75, 28.75, 28.78, 28.83 and 29.25 px against the 28.75 px target. One run also reports a **single chapter of 1,000 rows**, because the chapter split cannot help a chapter that is itself too long.

- [ ] **Step 3: Run it** — `QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/gate_full_translation_table.py --json tests/fixtures/The_Institutes_of_Polity_2.json --json tests/fixtures/The_Battle_of_Maldon.json --json texts/The_Story_of_Cædmon.json --json texts/The_Seafarer.json --beowulf --bede --chronicle --synthetic 5000 --chapters 50`. The user supplied their largest real project as an export, now the official fixture `tests/fixtures/The_Institutes_of_Polity_2.json` (230 sentences, one chapter, 20 headings; 75 of them have no `text_modern`; counts re-checked 2026-12-10). It and `tests/fixtures/The_Battle_of_Maldon.json` are **tracked fixtures** (committed with the 2026-12-10 plan reconciliation); the gate script and the tests require them and have no skip logic (a missing path is an error). Per the user, the gate script **fills each empty `text_modern` in memory with deterministic lorem ipsum** (fixed word list, no randomness) of about 1.2 times that sentence's `text_oe` length (the translated sentences' median ratio is near that), so the project has the weight of a finished translation. The JSON file itself is never edited; add `test_lorem_fill_is_deterministic_and_only_fills_empty` (inline data: same input gives the same output; a non-empty `text_modern` is untouched). `tests/fixtures/The_Battle_of_Maldon.json` is the real verse input (66 sentences, 65 with `verse_line_start`, 323 Old English caesura runs, all of five spaces, and 319 runs of three or more spaces in the Modern English text). Never open the user's database. The user accepted the budget as a starting point and will retune after real use, so a marginal result is reported, not blocked on. Beowulf and the synthetic 5,000-row project still cover scale beyond what the real exports reach.

- [ ] **Step 3a: Large simulated projects (user addition, 2026-12-10).** Beowulf is the longest verse case and Bede's *Ecclesiastical History of the English People* and the *Anglo-Saxon Chronicle* are the longest prose cases. The gate script gains `--bede` (about 400 chapters, about 10,000 sentences) and `--chronicle` (about 1,000 annals, about 5,000 sentences), both generated in memory with no source text: deterministic lorem-ipsum Old English and Modern English per sentence (seeded `random.Random`, fixed word lists, with OE-like characters so Junicode glyph paths are exercised) and, for every token, a deterministic pseudo-random annotation (part of speech, case, number, a note on about 1 sentence in 10) so highlight layers, decorations and note pills load as in a finished project. `--beowulf` likewise fills Modern English with lorem ipsum and gives every token a random annotation. Add `test_simulated_projects_are_deterministic` (same seed gives the same rows). Report them in the table below; they are the scale ceiling for the T11 decision.

- [ ] **Step 4: Record and decide.** Fill the table, then apply the rule: PASS when largest-real `first_paint_s <= 1.0` and every visible chapter's `relayout_s <= 0.3`. Note the ADR spike measured about 0.9 ms per row (200 rows 0.16 s, 1,000 rows 0.87 s, 5,000 rows 4.7 s) i.e. linear, so the chapter split only helps when chapters are not all laid out at first paint; expect the 5,000-row synthetic to FAIL a non-lazy stack and T11 to be needed. **PASS:** write "T11 skipped: gate passed". **FAIL on the chapter split:** T11 is mandatory. **FAIL with a single chapter over about 1,000 rows (both the split and laziness fail):** stop, report to the user; ADR 0030 says to revisit, do not invent a section-level split.

| input | rows | chapters | build_s | first_paint_s | relayout_s per visible chapter | relayout_all_s (info) | verdict |
|---|---|---|---|---|---|---|---|
| Cædmon.json | 45 | 1 | 0.002 | 0.088 | 0.016 | 0.016 | PASS (127.5 px/row) |
| Seafarer.json | 15 | 1 | 0.002 | 0.041 | 0.007 | 0.007 | PASS (153.7 px/row) |
| Beowulf (as stanzas, lorem ME, random annotations) | 3138 | 63 | 0.139 | 2.884 | 0.011 | 0.441 | FAIL non-lazy (42.1 px/row) |
| Bede, simulated (about 400 ch, 10,000 sentences) | 10400 | 400 | 3.440 | 31.032 | 0.012 | 4.785 | FAIL non-lazy (141.1 px/row) |
| Anglo-Saxon Chronicle, simulated (about 1,000 annals, 5,000 sentences) | 6000 | 1000 | 1.660 | 14.798 | 0.003 | 2.289 | FAIL non-lazy (127.9 px/row) |
| Institutes of Polity (2) (user's largest, ME lorem-filled) | 230 | 1 | 0.011 | 0.635 | 0.068 | 0.068 | PASS (106.1 px/row) |
| Maldon (verse, 65 stanza sentences) | 66 | 1 | 0.011 | 0.188 | 0.033 | 0.033 | PASS (176.9 px/row) |
| synthetic 5,000 / 50 ch | 5000 | 50 | 0.408 | 18.756 | 0.057 | 2.888 | FAIL non-lazy (215.1 px/row) |
| single chapter, 1,000 rows | 1000 | 1 | 0.077 | 3.300 | 0.598 | 0.598 | FAIL (215.0 px/row; worst-case 350-char columns) |

Measured 2026-12-10 (offscreen, Junicode 23 px / Inter 18 px, 29 px fixed line height, 1100 px viewport narrowed by 100 px; first paint lays out every chapter). Mean row height `row_px` for T11's `ROW_ESTIMATE_PX`: use about 130 px for prose and about 175 px for verse in the real projects (Institutes 106, Maldon 177, Cædmon 128, simulated Bede 141, Chronicle 128).

**Verdict: T11 mandatory.** The literal rule passes on the largest real project (Institutes first_paint 0.635 s <= 1.0, visible relayout 0.068 s <= 0.3), but every large input fails a non-lazy stack by a wide margin (Beowulf 2.9 s, Chronicle 14.8 s, synthetic 5,000 rows 18.8 s, Bede 31.0 s), consistent with the linear spike cost; the Step 3a simulated projects are the scale ceiling, so lazy chapter widgets (T11) are required. Visible-chapter relayout is fine everywhere except the single 1,000-row chapter. **Concern for the user:** that worst-case single chapter (350-char columns, 215 px/row) fails both first paint (3.3 s) and relayout (0.60 s); laziness cannot help inside one chapter. The largest real chapter is 230 rows (Institutes) and passes, so this is reported, not blocked on; no section-level split was invented.

**T10 re-gate (real `ChapterStack`, real widgets, real viewport resize; measured 2026-12-10, offscreen, 1100 px viewport narrowed by 100 px).** `--real` builds the production `ChapterStack` (planner, `ChapterTableBuilder`, one `ChapterTextEdit` per chapter, every word a token, notes on about 10 percent of annotated words, one paragraph per input row). `first_paint_s` is the whole wait: constructor, `show()`, layout of every chapter. `relayout_s` is the worst visible chapter editor resized 100 px narrower; `relayout_all_s` is `ChapterStack.relayout_now()` over every chapter (debounce delay excluded).

| input | rows | chapters | build_s (ctor) | first_paint_s | relayout_s per visible chapter | relayout_all_s | verdict |
|---|---|---|---|---|---|---|---|
| Institutes of Polity (2) | 230 | 1 | 0.795 | 1.016 | 0.219 | 0.223 | FAIL marginal (first paint 1.016 vs 1.0) |
| Maldon | 66 | 1 | 0.344 | 0.447 | 0.097 | 0.101 | PASS |
| Cædmon | 45 | 1 | 0.198 | 0.256 | 0.053 | 0.054 | PASS |
| Seafarer | 15 | 1 | 0.070 | 0.094 | 0.019 | 0.022 | PASS |
| Beowulf | 3138 | 63 | 3.875 | 5.013 | 0.028 | 1.100 | FAIL non-lazy |
| Bede, simulated | 10400 | 400 | 52.923 | 66.098 | 0.034 | 12.901 | FAIL non-lazy |
| Chronicle, simulated | 6000 | 1000 | 27.972 | 34.679 | 0.008 | 6.399 | FAIL non-lazy |
| synthetic 5,000 / 50 ch | 5000 | 50 | 45.431 | 56.647 | 0.223 | 11.119 | FAIL non-lazy |
| single chapter, 1,000 rows | 1000 | 1 | 9.335 | 11.768 | 2.482 | 2.322 | FAIL (worst case, as in T1) |

**Re-gate verdict: T11 (lazy chapter widgets) remains mandatory.** Real widgets cost about 3.5 to 9 ms per row (T1's throwaway: 0.6 to 3.7 ms), so every large input fails a non-lazy stack by a wide margin (Bede 66 s, synthetic 57 s, Chronicle 35 s, Beowulf 5.0 s). The largest real project (Institutes, 230 rows) is now a marginal FAIL on first paint (1.016 s against 1.0 s; visible relayout 0.219 s passes), which T1 had at 0.635 s; the plan says a marginal result is reported, not blocked on, and the cost is dominated by per-token run insertion in the builder, so T11 must also budget for building a chapter's document lazily (documents are built eagerly here). Relayout of the visible chapter is within 0.3 s everywhere except the single 1,000-row chapter (2.5 s; known limit accepted in the T1 ruling; real maximum chapter is 230 rows).

**T11 re-gate (lazy documents and widgets; measured 2026-12-10, same inputs and setup as the T10 table).** `first_paint_s` is now constructor, `show()` and the build and layout of the chapters near the viewport only; `built` is how many chapters that was; `scroll_far_s` is `scroll_to_sentence` into the middle of the last chapter (builds it and what comes near, includes the layout).

| input | rows | chapters | built | first_paint_s | relayout_s per visible chapter | relayout_all_s (built chapters) | scroll_far_s | verdict |
|---|---|---|---|---|---|---|---|---|
| Institutes of Polity (2) | 230 | 1 | 1 | 0.720 | 0.221 | 0.217 | 0.003 | PASS |
| Maldon | 66 | 1 | 1 | 0.309 | 0.093 | 0.097 | 0.003 | PASS |
| Cædmon | 45 | 1 | 1 | 0.172 | 0.050 | 0.057 | 0.003 | PASS |
| Seafarer | 15 | 1 | 1 | 0.068 | 0.019 | 0.022 | 0.003 | PASS |
| Beowulf | 3138 | 63 | 1 | 0.107 | 0.028 | 0.033 | 0.043 | PASS |
| Bede, simulated | 10400 | 400 | 1 | 0.159 | 0.033 | 0.042 | 0.120 | PASS |
| Chronicle, simulated | 6000 | 1000 | 2 | 0.104 | 0.009 | 0.023 | 0.050 | PASS |
| synthetic 5,000 / 50 ch | 5000 | 50 | 1 | 0.784 | 0.223 | 0.220 | 0.771 | PASS |
| single chapter, 1,000 rows | 1000 | 1 | 1 | 8.073 | 2.332 | 2.332 | 0.003 | FAIL (known limit; laziness cannot help inside one chapter) |

**T11 verdict:** every real input and every simulated input passes first paint within 1.0 s with lazy construction (Institutes 0.72 s against 1.016 s in T10; its 230 rows are one chapter, so the difference is run-to-run and measurement variance, not laziness). The only FAIL is the single 1,000-row chapter (8.1 s first paint, 2.3 s relayout), the known limit accepted in the T1 ruling; the real maximum chapter is 230 rows. A scroll to a far chapter costs 0.003 to 0.12 s except the 50-chapter synthetic (0.77 s, 100 rows of 215 px per chapter, one chapter of the worst-case size).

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
- Produces: `ViewMode(Enum)`: `OLD_ENGLISH`, `SIDE_BY_SIDE`, `MODERN_ENGLISH`, with `columns: tuple[Column, ...]` (`(OLD_ENGLISH,)`, `(OLD_ENGLISH, MODERN_ENGLISH)`, `(MODERN_ENGLISH,)`) and `label: str` ("Old English", "Side by side", "Modern English"). `Column(Enum)`: `GUTTER`, `OLD_ENGLISH`, `MODERN_ENGLISH`. `properties.py`: `SENTENCE_ID_PROPERTY = QTextFormat.UserProperty + 10`, `NOTE_ID_PROPERTY = +13`, `COLUMN_PROPERTY = +15`, `GUTTER_PROPERTY = +16`, `TOKEN_ID_PROPERTY = +17` (the token's database id; in the card the inherited `OldEnglishTextEdit.TOKEN_INDEX_PROPERTY` (1000) holds `token.order_index`, which repeats in every sentence and so cannot key a chapter-wide map; today's window stores the id there and overrides the lookups. +15 to +17 are free: the other custom properties are the absolute 1000 and 1002 and this window's +10 to +14). `HeadingStyle` moved verbatim (same constants and methods; `insert_gap`, `separator` stay only if T5 uses them, otherwise delete them there). `NoteNumbering(project)` with `numbered: list[tuple[int, Note]]` (project-wide, in sentence then token order, as `_collect_project_notes`) and `end_token_numbers(sentence_id) -> dict[int, list[int]]` (`note.end_token` to note numbers, what `FullProjectOldEnglishTextEdit.render_readonly_text` builds inline). Note numbers are one number per note, so a token with two notes has two entries and later two pills.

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
def test_run_total_width_is_1_25_em_for_runs_of_3_4_5_6_15_and_39(qapp): ...   # the module registers Junicode (`register_fonts()`; `qapp` does not) and asserts `QFontInfo(font).family() == "Junicode"` first
    # build a QTextDocument line "ab" + run + "cd" with gap_format; call doc.setTextWidth(2000); doc.size() FIRST and keep `doc` referenced (lineAt on an unlaid-out layout segfaulted in a spike); x = block.layout().lineAt(0).cursorToX;
    # abs((x(end)[0] - x(start)[0]) - 1.25 * em) <= 1.0   (cursorToX returns a tuple)
def test_short_runs_get_positive_spacing_and_long_runs_negative(qapp): ...   # Junicode 23 px: space advance 5.578 px (assert within 0.05), 1.25 em = 28.75 px; 3 -> +4.005, 4 -> +1.609, 5 -> +0.172 (positive: the real Maldon and Cædmon runs); 6 -> -0.786 is the first negative case
def test_long_runs_get_negative_spacing_and_still_total_1_25_em(qapp): ...   # 15 -> spacing about -3.66 and total within 1 px (measured 28.83); 39 -> about -4.84 (measured 29.25)
def test_spacing_never_makes_a_run_narrower_than_zero(qapp): ...        # 400 spaces: total >= 0
def test_gap_run_that_wraps_keeps_its_characters(qapp): ...        # toPlainText() contains the 15 spaces
def test_leading_run_total_is_b_only_indent(qapp): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_caesura.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** `per_char = (target_em * em - n * space_advance) / n` with **no clamp at zero**. With Junicode at 23 px (space advance 5.578 px) the natural run widths are 16.7 px (3 spaces), 22.3 (4), 27.9 (5), 33.5 (6), 83.7 (15) and 217.5 (39) against the 28.75 px target, so a formula clamped at zero would leave every run of six or more at its natural width, i.e. no gap at all for `texts/The_Seafarer.json` (runs of 4 to 39 spaces, mostly 10 to 39). The unclamped formula laid out at 28.73 px (3), 28.75 (4 and 5), 28.78 (6), 28.83 (15) and 29.25 (39). The real verse exports use five spaces (`The_Battle_of_Maldon.json` 323 runs, `The_Story_of_Cædmon.json` nine), where the spacing is a small positive +0.172 px. (The same spike with the retired DOE face, space advance 6.27 px, made every run of five or more negative; Junicode replaced it, ADR 0030 amendment.) The result is always at least `-space_advance` per character, so a run never collapses below zero width; format uses `setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)` and `setFontLetterSpacing(per_char)`. **Fallback, only if the width test fails by more than 1 px in Junicode:** replace the run by U+2003 plus U+2005 (1 em + 0.25 em; Junicode has both, checked with `QFontMetricsF.inFontUcs4`) in `CaesuraSpacer.segment_text`, and record the rendered-to-source offset shift in `PositionMap` (T7); otherwise do not build it.
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/caesura.py tests/test_caesura.py && git commit -m "feat(full-translation): caesura gaps by letter spacing (ADR 0030 D3)"`

---

### Task 5: `ChapterTableBuilder` I - table, headings, prose, view modes

**Files:**
- Create: `oeapp/ui/full_translation/chapter_table_builder.py`, `oeapp/ui/full_translation/row_writers.py`
- Modify: `oeapp/ui/note_badge.py` (add `NoteBadge.gap_format(properties)`), `oeapp/ui/oe_text_edit.py` (`insert_note_gap` builds its format through it; behaviour unchanged)
- Test: `tests/test_chapter_table_builder.py`, `tests/test_note_badge.py` (`gap_format`: font, transparent foreground, properties set), the existing `tests/test_note_badge.py` card cases must still pass

**Interfaces:**
- Consumes: `ChapterRows`, `ViewMode`, `HeadingStyle`, `NoteNumbering`, `NoteBadge`, properties.
- Produces: `ChapterTableBuilder(oe_font: QFont, me_font: QFont, notes: NoteNumbering)` with `build(self, document: QTextDocument, chapter: ChapterRows, mode: ViewMode) -> None` (clears the document, sets `defaultFont`, inserts one table: columns gutter + `mode.columns`, one table row per `TableRow`, `border 0`, `cellSpacing 0`, width 100 percent, gutter `FixedLength(GUTTER_WIDTH_PX)`, content columns equal with `COLUMN_GAP_PX` between them, `setHeaderRowCount(0)`). The OE blocks use Junicode, the ME blocks **Inter at `ME_FONT_PX` in `text_modern`**, and **every OE and ME block, prose and verse, takes the fixed line height `PROSE_LINE_HEIGHT_PX` (29)** so the two columns share one pitch (column-match requirement, Global Constraints); the builder takes both fonts: `ChapterTableBuilder(oe_font, me_font, notes)`. The gutter number is Inter semibold 12 px in `muted`. `RowWriter` protocol in `row_writers.py`: `write(self, table: QTextTable, index: int, row: TableRow, mode: ViewMode) -> None`; classes `HeadingRowWriter`, `ParagraphRowWriter` (T6 adds `StanzaRowWriter`). A sentence's text is written as runs: each token carries `TOKEN_ID_PROPERTY` (T3; the token's database id), the inherited `TOKEN_INDEX_PROPERTY` (its `order_index`) and `SENTENCE_ID_PROPERTY`; non-token text carries the sentence id only; each note number is a **pill gap**, not a superscript run: `NoteBadge.gap_text(str(n))` (the number wrapped in NBSPs) in `NoteBadge.gap_format({SENTENCE_ID_PROPERTY: sentence_id, NOTE_ID_PROPERTY: n, COLUMN_PROPERTY: ...})` (a new classmethod extracted from `OldEnglishTextEdit.insert_note_gap`, which then calls it: Inter 11 px bold, transparent foreground), OE column only, one gap per number after the note's `end_token` from `NoteNumbering.end_token_numbers`. The builder writes into a `QTextDocument`, so it cannot call `OldEnglishTextEdit.insert_note_gap` (that appends to an editor's `note_badges`); `PositionMap` (T7) reads the gaps back from the rendered fragments and `ChapterTextEdit.show_chapter` (T8) installs them as `note_badges`. Every run carries `COLUMN_PROPERTY`; gutter text carries `GUTTER_PROPERTY`. Paragraph row: sentences joined by a single space in each column; gutter label top-aligned. Heading row: `mergeCells(index, 0, 1, columns)`, `HeadingStyle.block_format(role, is_first=row.is_first_sentence)` and `char_format(role)`; the ME block follows the merged-cell decision above. Missing Modern English: `"[...]"` for a body sentence (as `HeadingStyle.modern_text`).

- [ ] **Step 1: Write the failing tests** (a `_doc(mode)` helper builds a project, plans it, builds a document, returns it)

```python
def test_side_by_side_table_has_gutter_oe_me_columns_and_one_row_per_planned_row(qapp, db_session): ...
    # table.columns() == 3; table.rows() == len(chapter.rows)
def test_mode_switch_rebuilds_with_one_content_column(qapp, db_session): ...
    # OLD_ENGLISH and MODERN_ENGLISH -> table.columns() == 2; ME text absent in OLD_ENGLISH mode
def test_paragraph_tops_align_across_columns_despite_different_wrapping(qapp, db_session): ...
    # OE 3 sentences, ME 1 short sentence, width 400 px: top of OE cell first block == top of ME cell first block
    # == top of gutter cell block, via document().documentLayout().blockBoundingRect(...).top()
def test_prose_line_pitch_is_identical_in_oe_and_me(qapp, db_session): ...
    # register_fonts(); a paragraph with a 3-line OE sentence and a 5-line ME sentence at width 480: every line's layout height is 29.0 in both
    # cells (QTextLayout.lineAt(i).height() after setTextWidth), and block 2's top minus block 1's top is a whole multiple of 29 in each column
def test_me_column_is_inter_in_text_modern_colour_and_oe_is_junicode(qapp, db_session): ...
    # ME fragments: family "Inter", pixel size ME_FONT_PX, foreground == theme().current().text_modern; OE fragments: OE_FAMILY at 23
def test_prose_has_paragraph_number_in_gutter_and_no_inline_sentence_numbers(qapp, db_session): ...
def test_heading_cell_spans_all_columns_with_heading_style(qapp, db_session): ...
    # cellAt(r, 0).columnSpan() == 3; chapter heading AllUppercase + Bold, topMargin 4 first / 22 later, bottomMargin 16
def test_section_and_subsection_heading_margins_are_12_and_6(qapp, db_session): ...
def test_empty_modern_heading_falls_back_to_old_english_and_does_not_repeat_it(qapp, db_session): ...
def test_auto_titles_are_never_printed(qapp, db_session): ...         # "Lines 11-15" absent (ADR 0014 D3)
def test_note_numbers_are_pill_gaps_after_their_end_token(qapp, db_session): ...
    # fragment text .strip(NBSP) == str(n); font == NoteBadge.font(); foreground transparent; NOTE_ID_PROPERTY == n; OE column only
    # (none in the ME cell or gutter); two notes on one token give two adjacent gaps; no superscript vertical alignment is set
def test_note_gaps_do_not_change_the_line_pitch(qapp, db_session): ...        # every laid-out line height in a prose row with notes is equal (as tests/test_note_badge.py does for the card)
def test_row_gap_is_six_pixels_above_and_below_each_row(qapp, db_session): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_table_builder.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** Order matters: insert the table, merge heading rows, **then** fill cells in document order (positions are read back later, but filling in order keeps cursors valid). `build()` delegates each row to a writer chosen by `row.kind`; `ParagraphRowWriter` and the shared `SentenceRunWriter` (writes one sentence's runs into a cursor) are separate classes so no method passes 60 lines.
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation oeapp/ui/note_badge.py oeapp/ui/oe_text_edit.py tests/test_chapter_table_builder.py tests/test_note_badge.py && git commit -m "feat(full-translation): build a chapter as a QTextTable (ADR 0030 D1, D2)"`

---

### Task 6: `ChapterTableBuilder` II - stanza rows

**Files:**
- Modify: `oeapp/ui/full_translation/row_writers.py` (add `StanzaRowWriter`), `chapter_table_builder.py` (dispatch)
- Test: `tests/test_chapter_table_builder.py`

**Interfaces:**
- Consumes: `CaesuraSpacer`, `SentenceRunWriter`.
- Produces: `StanzaRowWriter(font, notes, spacer)` with the `RowWriter.write` signature. Each source line is its own block with `QTextBlockFormat.setLineHeight(VERSE_LINE_HEIGHT_PX, FixedHeight)` in both columns (the same fixed height prose rows use; ME is Inter at `ME_FONT_PX`; the mockup draws the Modern English half-lines also split at the caesura, so the ME column gets the same gap treatment, the spacer reading the advance from the font of the run it spaces); the gutter cell holds one block at the same fixed height holding `row.gutter_label` (first line only); gaps use `gap_format`; a line that begins with spaces (a b-verse only) gets `leading_format`. The old four-space verse indent and the `\n{verse_line_end}` marker are gone.

- [ ] **Step 1: Write the failing tests**

```python
def test_stanza_blocks_have_fixed_29px_line_height_in_both_columns(qapp, db_session): ...
def test_stanza_line_pitch_is_29px_in_both_columns_even_when_a_line_wraps(qapp, db_session): ...
    # block tops of line 2 and 3 differ by 29 (unwrapped) in OE and ME; a wrapped line adds exactly 29 per visual line
def test_gutter_labels_first_line_only_with_verse_line_start(qapp, db_session): ...
    # gutter cell: one block, text "6", top == top of the OE cell's first block
def test_stanza_tops_align_when_oe_and_me_have_different_line_counts(qapp, db_session): ...
def test_me_font_is_inter_in_text_modern_colour_at_the_pinned_size(qapp, db_session): ...
    # re-measure with Inter in the ME column: the ME caesura gap equals 1.25 em of the **ME** font (Inter 18 px), letter spacing computed from Inter's own space advance, not Junicode's
def test_caesura_run_keeps_its_characters_and_has_letter_spacing(qapp, db_session): ...
    # toPlainText() contains the original 15 spaces; the run's charFormat().fontLetterSpacing() > 0
def test_b_verses_are_not_column_aligned(qapp, db_session): ...    # b-verse x differs between two lines of different a-verse width
def test_b_verse_only_line_is_indented_by_the_fixed_amount(qapp, db_session): ...
    # leading run width == B_ONLY_INDENT_EM * em +/- 1 px; characters kept
def test_stanza_keeps_note_gaps_and_token_properties(qapp, db_session): ...    # a note after a token on a caesura line: the gap sits after the token, outside the letter-spaced run, and the fixed 29 px pitch holds
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_table_builder.py -q -p no:cacheprovider -k "stanza or caesura or b_verse or gutter"`; expected FAIL (`StanzaRowWriter` missing).
- [ ] **Step 3: Implement** per the interface. Tokens map into a line by `Sentence.sorted_tokens` offsets minus the line's start offset; a token never spans a line break.
- [ ] **Step 4: Run the file**; then a one-time visual check (`QT_QPA_PLATFORM=cocoa`, window on screen, light and dark theme): gap looks even in OE and ME, `B_ONLY_INDENT_EM` looks right (tune the constant if not; the test reads the constant), and **the OE and ME lines sit on the same baselines grid** (hold a ruler or the Qt Inspector against two stanzas; Inter 18 px beside Junicode 23 px must not look smaller or lighter; if it does, retune `ME_FONT_PX` and re-run the tests).
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation tests/test_chapter_table_builder.py && git commit -m "feat(full-translation): verse rows with fixed pitch, gutter label and caesura (ADR 0030 D3)"`

---

### Task 7: `PositionMap`

**Files:**
- Create: `oeapp/ui/full_translation/position_map.py`
- Test: `tests/test_position_map.py`

**Interfaces:**
- Produces: `PositionMap.from_document(document: QTextDocument) -> PositionMap` (walks blocks and `QTextFragment`s, reading `TOKEN_ID_PROPERTY`, `SENTENCE_ID_PROPERTY`, `COLUMN_PROPERTY`, `NOTE_ID_PROPERTY`, `GUTTER_PROPERTY` from the **rendered** document). Properties/methods: `token_to_position: dict[int, tuple[int, int]]` (key: token **id**, which is what `HighlightLayers` and `HighlightEntry` use); `sentence_spans(sentence_id: int) -> dict[Column, tuple[int, int]]`; `token_at(position: int) -> int | None` (token with `start <= p < end`, else with `start < p <= end`: the old "char after, else current" rule); `sentence_at(position: int, column: Column | None = None) -> int | None`; `note_at(position: int) -> int | None` (the note number whose gap range has `start <= p < end`); `badges: list[tuple[int, int, str]]` (each note-pill gap as `(start, end, label)` in document order, the label being the fragment text without its NBSPs, the same shape as `OldEnglishTextEdit.note_badges`); `content_ranges() -> list[tuple[int, int, Column, int]]` (searchable cell text only: no gutter, no note-pill gap text, with sentence id; a sentence with a note in the middle yields two ranges); `sentence_ids: list[int]` in document order.

- [ ] **Step 1: Write the failing tests** (documents from T5/T6 builders)

```python
def test_token_to_position_matches_rendered_text(qapp, db_session): ...
    # for each token: QTextCursor selection text == token.surface
def test_token_at_uses_char_after_then_char_before(qapp, db_session): ...    # start, interior, end, between tokens
def test_sentence_spans_cover_both_columns_in_side_by_side(qapp, db_session): ...
def test_gutter_numbers_and_note_gaps_are_not_content(qapp, db_session): ...
def test_positions_after_a_caesura_are_the_rendered_offsets(qapp, db_session): ...    # a token after a 15-space run
def test_note_at_returns_the_number_of_a_gap_range(qapp, db_session): ...    # start, interior, end-1 -> n; end -> None
def test_badges_list_each_gap_with_its_label(qapp, db_session): ...       # two notes on one token -> two adjacent badges "1", "2"; ends are exclusive and a token never overlaps a gap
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
- Modify: `oeapp/ui/note_badge.py` (`pill_rect`; `paint_in_text` uses it)
- Test: `tests/test_chapter_text_edit.py`, `tests/test_note_badge.py` (`pill_rect` equals the painted pill; the card's existing pill cases unchanged)

**Interfaces:**
- Produces: `ReadingSelection(QObject)`: `token_id: int | None`, `sentence_id: int | None` (explicit, from an ME click), `note_number: int | None`; `select_token(token: Token)`, `toggle_sentence(sentence_id: int)`, `select_note(number: int | None)`, `clear()`; `changed = Signal()`; `context_sentence_id -> int | None` (the token's sentence, else the explicit one).
- Produces: `ChapterTextEdit(OldEnglishTextEdit)` (`OldEnglishTextEdit` is already a `ThemedWidgetMixin`; do not add the mixin again, a second subscription would run `on_theme_changed` twice) with `ChapterTextEdit(parent: QWidget | None = None)`; `show_chapter(document: QTextDocument, position_map: PositionMap, tokens: dict[int, Token]) -> None` (`setDocument`, fills `token_to_position` and `tokens_by_id`, sets `note_badges = list(position_map.badges)`, **reconnects** `document().documentLayout().documentSizeChanged` to `decorations.invalidate` because `OldEnglishTextEdit.__init__` connected the original document's layout, and calls `viewport().update()`; `_line_height_px` stays `None`, the builder owns every block format); `position_map` attribute; signals `token_selected(object)`, `token_deselected()`, `idiom_selection(Idiom)` (inherited), `sentence_clicked(int)`, `sentence_unselected()`, `note_clicked(int)`, `token_hovered(object)`, `sentence_activated(int)`; `uses_highlight_layers = True`; `find_token_at_position(position) -> int | None` and `find_sentence_at_position(position) -> int | None` delegating to the map. Read-only, mouse tracking, vertical scrollbar `AlwaysOff`, `QFrame.NoFrame`, height follows `document().size().height()`, recomputed from `document().documentLayout().documentSizeChanged` (a signal of the layout, not of `QTextDocument`) and from `resizeEvent`; `wheelEvent` is forwarded to the enclosing `ChapterStack` viewport (T10) because a scrollbar-less `QTextEdit` swallowed a wheel event in a spike (accepted, outer scroll area unmoved).
- Behaviour kept from today: click an OE token selects it (second click on the selected token deselects after 100 ms) and emits `token_selected` plus `sentence_clicked`; a click inside a painted note pill emits `note_clicked(number)` and never a token signal (today's selector checks the token first and reads the character before the click, so the left half of a pill would select the word before it; hit-test the pill rectangle through a new `NoteBadge.pill_rect(edit, start, end, label) -> QRectF | None` that `paint_in_text` also uses, `None` for a wrapped gap, and take the number from `PositionMap.note_at(start)`); click blank deselects; click an ME sentence toggles it (`sentence_clicked` / `sentence_unselected`); hover emits `token_hovered(Token | None)`; double-click on an OE token emits `sentence_activated(token.sentence_id)` (the window navigates the main window). Ctrl+C copies the selected text. New: modifiers are ignored (Shift+click and Cmd/Ctrl+click are ordinary clicks; the note-span and idiom gestures are main-editor only), so `idiom_selection` is wired by the window but nothing here emits it, as today. The editor never sets `sentence_card` or `_main_window`, so the base `contextMenuEvent` shows only the standard Copy / Select All menu.

- [ ] **Step 1: Write the failing tests** (build a chapter document, `qtbot.mouseClick` at `cursorRect` centres of mapped positions)

```python
def test_click_on_oe_token_emits_token_and_sentence_signals(qtbot, chapter_edit): ...
def test_second_click_on_selected_token_deselects_after_100ms(qtbot, chapter_edit): ...
def test_click_on_note_pill_emits_note_clicked_not_token(qtbot, chapter_edit): ...
    # click the left edge, centre and right edge of the painted pill (NoteBadge.pill_rect): note_clicked(n), token_selected not emitted;
    # a click on the word just before the pill still selects the word; a click on a wrapped (unpainted) gap selects nothing
def test_shift_and_ctrl_click_are_ordinary_clicks(qtbot, chapter_edit): ...     # same signals as a plain click; no span or idiom state
def test_theme_switch_repaints_the_pills_in_the_new_palette(qtbot, chapter_edit, monkeypatch): ...   # pill fill pixel == palette.accent in both themes, no document rebuild
def test_show_chapter_reconnects_the_size_signal(qtbot, chapter_edit): ...      # relayout after show_chapter invalidates the decoration cache
def test_click_on_blank_cell_area_deselects(qtbot, chapter_edit): ...
def test_click_on_me_sentence_toggles_it(qtbot, chapter_edit): ...
def test_click_in_gutter_or_heading_selects_nothing(qtbot, chapter_edit): ...
def test_double_click_on_oe_token_emits_sentence_activated(qtbot, chapter_edit): ...
def test_hover_emits_token_then_none(qtbot, chapter_edit): ...
def test_find_token_and_sentence_at_position_use_the_map(chapter_edit): ...
def test_copy_across_a_caesura_returns_the_original_characters(qtbot, chapter_edit): ...
    # select the whole stanza line; QApplication.clipboard text contains the original 15-space run
def test_copy_across_a_note_pill_keeps_the_number(qtbot, chapter_edit): ...    # as in the card (ADR 0029: the gap holds the plain number); tests/test_note_badge.py::test_the_number_stays_in_the_copied_text
def test_selection_state_object_tracks_context_sentence(): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_text_edit.py -q -p no:cacheprovider`; expected FAIL (modules missing).
- [ ] **Step 3: Implement.** `ChapterTextEdit` overrides only `mousePressEvent`/`mouseMoveEvent`/`mouseDoubleClickEvent`/`keyPressEvent` and splits click handling into `_click_token`, `_click_note`, `_click_me_sentence` (each short). It never sets `sentence_card` or `_main_window`, so the inherited annotation and `N` key paths stay inert. `ChapterTextEdit` does not own selection state; it reads `ReadingSelection` through `apply_selection(selection)` (T9).
- [ ] **Step 4: Run the file** — expected all pass; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation oeapp/ui/note_badge.py tests/test_chapter_text_edit.py tests/test_note_badge.py && git commit -m "feat(full-translation): one interactive editor per chapter (ADR 0030 D4)"`

---

### Task 9: Highlights, search ranges and decorations on the map

**Files:**
- Modify: `oeapp/ui/highlight_layers.py` (`_pattern_ranges` asks the editor; add public `range_selection`), `oeapp/ui/oe_text_edit.py` (default `find_pattern_ranges`), `oeapp/ui/full_translation/chapter_text_edit.py`. `oeapp/ui/token_decorations.py` is **not** edited: Plan 3 already takes block origins from `documentLayout().blockBoundingRect` (`block_origin`).
- Test: `tests/test_chapter_text_edit.py`, `tests/test_highlight_layers.py` (`tests/test_token_decorations.py::test_block_origin_is_right_inside_a_table_cell` already pins the geometry)

**Interfaces:**
- Produces: `OldEnglishTextEdit.find_pattern_ranges(self, pattern: str) -> list[tuple[int, int]]` (today's `document.find` loop moved out of `HighlightLayers._pattern_ranges`; the default keeps card behaviour byte-identical). `HighlightLayers.range_selection(start: int, end: int, style: HighlightStyle) -> QTextEdit.ExtraSelection` (public wrapper of `_selection`). `ChapterTextEdit.find_pattern_ranges` restricts hits to `PositionMap.content_ranges()` (each hit lies inside one content range). `ChapterTextEdit.apply_selection(selection: ReadingSelection) -> None` writes the SPAN layer (the selected token as one `HighlightEntry` with `SELECTION_STYLE`, the ring; each token of a selected note's span as its own entry with `SPAN_STYLE`, one-token notes included, so note-pill gaps between tokens stay unhighlighted; both from `oeapp.ui.highlight_layers`) and appends one sentence-tint selection per column range of `selection.context_sentence_id` in the open point's colour (default the palette accent tint, `HighlightStyle("accent")`); it overrides `recompose_highlights` to append those after `highlight_layers.compose()`. `ChapterTextEdit.set_current_hit(range: tuple[int, int] | None)` paints `CURRENT_SEARCH_STYLE` through `range_selection`. `ChapterTextEdit` owns Plan 3's `TokenDecorations` through the base class and calls its repaint on `show_chapter` and resize (the chapter widget has no scrolling of its own). **Spike-verified, and already handled by Plan 3:** inside a table cell `block.layout().position()` is cell-relative (a cell block in row 1 reported (0, 29) while `documentLayout().blockBoundingRect(block).top()` was 56); `token_decorations.block_origin` therefore uses `blockBoundingRect(block).topLeft()`, so this task adds only the `ChapterTextEdit`-level test below. `ChapterTextEdit.find_pattern_ranges` is the base `document.find` loop filtered to the content ranges; a pattern that would span a note-pill gap finds nothing (the card editor has the same limit).

- [ ] **Step 1: Write the failing tests**

```python
def test_search_layer_ignores_gutter_digits_and_note_gaps(qtbot, chapter_edit): ...
    # pattern "1" with a gutter "1" and a note pill "1" (gap text "NBSP NBSP 1 NBSP NBSP"): match_count(SEARCH) counts only content hits
def test_search_hits_never_span_cells(qtbot, chapter_edit): ...
def test_card_editor_search_ranges_are_unchanged(card): ...                 # tests/test_highlight_layers.py guard
def test_selected_token_is_a_span_layer_entry_and_replaces_the_old_selection(qtbot, chapter_edit): ...
def test_context_sentence_is_tinted_in_both_columns(qtbot, chapter_edit): ...   # two tint selections, ranges == map spans
def test_note_span_highlight_covers_start_to_end_token_and_clears(qtbot, chapter_edit): ...
    # SPAN_STYLE entries per token, none over the gap text; a one-token note is a span (not the ring)
def test_pill_rect_lies_inside_its_own_cell_in_prose_and_stanza_rows(qtbot, chapter_edit): ...   # OE column; inside documentLayout().blockBoundingRect of its block; a pill on a wrapped line is not painted
def test_selection_in_another_chapter_leaves_this_editor_unhighlighted(qtbot, two_chapter_edits): ...
def test_current_hit_is_orange_and_underlined_in_both_themes(qtbot, chapter_edit, monkeypatch): ...
def test_highlights_survive_a_document_rebuild(qtbot, chapter_edit): ...        # show_chapter again with the same ReadingSelection
def test_decoration_rect_for_a_token_lies_inside_its_own_cell(qtbot, chapter_edit): ...
    # selected OE token in row 5: the TokenDecorations rect is inside documentLayout().blockBoundingRect of that
    # token's block, and after the enclosing ChapterStack scrolls the rect still equals the unscrolled one in widget
    # coordinates (the chapter widget does not scroll; the stack moves it)
def test_live_theme_switch_recolors_tint_and_gutter(qtbot, chapter_edit, monkeypatch): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_text_edit.py tests/test_highlight_layers.py -q -p no:cacheprovider -k "gutter or span_cells or card_editor_search or span_layer or both_columns or note_span or another_chapter or current_hit or rebuild or decoration or theme_switch"`; expected FAIL.
- [ ] **Step 3: Implement.** `ChapterTextEdit.on_theme_changed` re-applies the selection and rebuilds gutter foreground formats (gutter color is baked into the document, so it re-colors the `GUTTER_PROPERTY` fragments in place), calls `super().on_theme_changed(palette)` (the signature takes the palette; the base repaints the viewport, which is all the painted pills need) and recomposes. Note that the base method re-renders only when it has a `sentence_card`, which this editor never has.
- [ ] **Step 4: Run both files and the whole `tests/test_highlight_layers.py` plus `tests/test_highlighting.py`** — expected all pass.
- [ ] **Step 5: Commit** — `git add oeapp/ui/highlight_layers.py oeapp/ui/oe_text_edit.py oeapp/ui/full_translation/chapter_text_edit.py tests/test_chapter_text_edit.py tests/test_highlight_layers.py && git commit -m "feat(full-translation): highlight layers and token decorations on the position map (ADR 0030 D4)"`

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

### Task 11: Lazy chapter documents and widgets (mandatory: T1 and T10 recorded FAIL on the chapter split)

**Files:**
- Modify: `oeapp/ui/full_translation/chapter_stack.py`, `oeapp/ui/full_translation/constants.py`, `scripts/gate_full_translation_table.py`
- Test: `tests/test_chapter_stack.py`

**Interfaces:**
- Produces: laziness covers the chapter **documents** as well as the widgets, because the T10 re-gate showed the per-token `ChapterTableBuilder` cost (3.5 to 9 ms per row) dominates. `ChapterSlot(rows, document=None, position_map=None, widget=None, placeholder=None, row_estimates=(), search_text=None)`: `document`, `position_map` and `widget` are optional and built on demand; an unbuilt slot is a placeholder `QWidget` of fixed estimated height, the sum of `ROW_ESTIMATE_PX[row.kind]` over its planned rows (`ROW_ESTIMATE_PX` in `constants.py`, from the measured `row_px`: about 130 px per prose or heading row, 42 px for a single-line stanza row plus `STANZA_LINE_ESTIMATE_PX` = 35 px per source line for multi-line stanzas, about 177 px for Maldon's). Chapters build (document, map, editor, in that order) when they come within one viewport height of the visible area: synchronously at first show and relayout, debounced by `SCROLL_BUILD_DELAY_MS` = 50 ms on scroll, in at most `BUILD_PASSES` passes. `ensure_built(index) -> ChapterSlot` builds one chapter. When a chapter wholly above the viewport top is built, the scroll value is corrected by the height delta so the visible text does not jump.
- `_sentence_chapter` is filled from the row plan, so `scroll_to_sentence`, `search_ranges`, `edit_for_sentence` and `top_sentence_id` work on unbuilt slots: `edit_for_sentence` and `scroll_to_sentence` build the target chapter on demand (`scroll_to_sentence` then builds the chapters now near the view and sets the position a second time, once, so replaced estimates never leave the sentence off its place; no loop); `top_sentence_id` over a placeholder answers from the row plan and the estimated heights. `search_ranges` skips an unbuilt chapter whose sentence text (case-folded) cannot hold every word of the pattern (a superset test), and builds every other unbuilt chapter into a throwaway document (no widget, nothing kept), so its hits equal an eager build's offsets, columns and order; the choice is justified in the T11 report. `_settle` and `relayout_now` skip unbuilt slots (placeholders only follow the width). `set_mode` rebuilds only built slots; unbuilt chapters are stale by construction and build in the new mode.
- Also in T11: the T10 review's missing tests (`showEvent` relayout, trailing stretch, relayout-while-scrolled keeps the top sentence) and a non-vacuous document-order search test. First paint in the gate now means construction plus the visible chapters only; the `--real` gate also prints `built` (chapters built at first paint) and `scroll_far_s` (scroll to the last chapter).

- [ ] **Step 1: Write the failing tests** — `test_only_near_viewport_chapters_get_widgets`; `test_building_a_chapter_above_the_viewport_does_not_move_the_visible_text`; `test_search_hit_in_an_unbuilt_chapter_is_found_and_scrolled_to`; `test_selection_survives_a_widget_being_built_later`.
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_chapter_stack.py -q -p no:cacheprovider -k "near_viewport or above_the_viewport or unbuilt or built_later"`; expected FAIL.
- [ ] **Step 3: Implement**, rerun the gate with `--real`, record the numbers.
- [x] **Step 4: Run the file** — all pass (T11 was mandatory; the gate failed non-lazily in T1 and T10, so it was built, not skipped).
- [x] **Step 5: Commit** — done: `git add oeapp/ui/full_translation/chapter_stack.py oeapp/ui/full_translation/constants.py scripts/gate_full_translation_table.py tests/test_chapter_stack.py docs/superpowers/plans/2026-12-06-full-translation-table.md && git commit -m "feat(full-translation): build chapter documents and widgets as they scroll into view (ADR 0030 D6)"`, then a follow-up commit making the unbuilt-chapter search filter use `HeadingStyle.modern_text` (a blank Modern English renders `[...]`).

---

### Task 12: `NotesFooter`

**Files:**
- Create: `oeapp/ui/full_translation/notes_footer.py`
- Modify: `oeapp/themes/default.qss` (the rule `FullProjectNoteWidget[selected="true"]` matches by class name and must be renamed to the new row class, or the selected look is lost)
- Test: `tests/test_notes_footer.py`

**Interfaces:**
- Produces: `NotesFooter(notes: list[tuple[int, Note]], parent=None)` (a `ThemedWidgetMixin, QWidget`): `note_widgets: dict[int, NoteRow]`; `note_clicked = Signal(int)`; `set_note_selected(number: int, selected: bool)`; `clear_selection()`; `ensure_note_visible(number: int)`; `highlight_search(text: str, current_note: int | None = None) -> int` (same HTML as `FullProjectNotesArea.highlight_search`, plus the ADR 0025 orange underlined span on the current note); `matching_note_numbers(text: str) -> list[int]`. Shows `QLabel("No notes in this project.")` when there are none. `NoteRow` is `FullProjectNoteWidget` renamed (`set_selected` via `set_style_property(self, "selected", ...)`, `is_selected`), but its label is a `ClickableNoteLabel` (`oeapp/ui/notes_panel.py`) with `set_number(n)`, so the number is the same painted pill as in the text and the card's notes list and the label HTML is just the note text (no `"<b>N.</b>"` prefix); search highlighting wraps matches in that text only, as before. `NotesFooter` is the **expanded content** (the rows, scrollable); the collapsed bar and the expand/collapse behaviour are `NotesBar`/`NotesSection` in T12A, which wrap it. A row's pill is not raised (the mockup's `.pill.pl`), pinned by `test_footer_pill_is_vertically_centred_in_its_row`. **Decided (user, 2026-12-10):** today's selected row is filled solid with `accent`, which would hide the `accent` pill; the selected row now uses an `accent` tint (the `$accent_tint`-style derived fill, the same tint as `HighlightStyle("accent")`) with the normal text colour, so the pill stays visible. The renamed QSS rule `NoteRow[selected="true"]` sets that background and no `color` override; the ported contrast tests are rewritten for it (text contrast against the tint in both themes, and `test_selected_row_keeps_its_pill_visible`: the pill's fill differs from the row's selected background by a contrast ratio above 1.5).

- [ ] **Step 1: Write the failing tests** — port `test_note_collection_and_numbering` widget assertions, `test_search_notes` (`'<span style="background-color: #ffeb3b; color: black;">FindMe</span>'` in the label), `test_no_notes` (the "No notes" label), and the four `TestVisualSystemChrome` note tests of `tests/test_full_translation_window.py` that build a `FullProjectNoteWidget` (`test_note_selection_uses_property`, `test_selected_note_paints_accent_and_follows_switch` (now: paints the accent tint and follows a theme switch), `test_selected_note_text_contrast` in both themes, now against the tint) against `NoteRow`; plus `test_current_note_is_orange_and_underlined`, `test_matching_note_numbers_is_case_insensitive`, `test_footer_pill_is_vertically_centred_in_its_row`, `test_selected_row_keeps_its_pill_visible`, `test_each_row_paints_the_note_pill_before_its_text` (as `tests/test_note_badge.py::test_notes_list_labels_carry_a_painted_pill`, and the label text holds no number).
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_notes_footer.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement** by moving `FullProjectNoteWidget`/`FullProjectNotesArea` (the classes at the end of `full_translation_window.py`, from `class FullProjectNoteWidget`) into the module, renamed. The old `FullProjectNotesArea` is a `QScrollArea` with `note_widgets`; keep that contract.
- [ ] **Step 4: Run the file**; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/notes_footer.py oeapp/themes/default.qss tests/test_notes_footer.py && git commit -m "feat(full-translation): notes footer rows (ADR 0030 D5)"`

---

### Task 12A: Notes section (collapsed bar and expanded state)

The expandable Notes section is the part of the mockups the user likes most. This task delivers it as designed in `Full.dc.html` / `FullVerse.dc.html`; the mockups draw only the collapsed bar, so the expanded state is derived from the Notes section decision above and flagged as such.

**Files:**
- Create: `oeapp/ui/full_translation/notes_section.py` (`NotesBar`, `NotesSection`)
- Modify: `oeapp/ui/full_translation/notes_footer.py` (T12; adds `notes_in_view` support only if T12 left it out)
- Test: `tests/test_notes_section.py`

**Interfaces:**
- Consumes: `NotesFooter` (T12, the rows), `NoteBadge` and `ClickableNoteLabel.set_number` for the pills, `QSettings`, `theme()`.
- Produces: `NotesBar(parent=None)` (a `ThemedWidgetMixin, QAbstractButton`; checkable; height `NOTES_BAR_HEIGHT_PX`): `set_notes_in_view(numbers: list[int], first_text: str, total: int)`, `set_expanded(bool)` (flips the chevron up/down), `clicked`. Paints the mockup bar: 1 px top rule `divider`, `toolbar` surface, 24 px side padding, 12 px gap, 13 px Inter in `text_secondary`; chevron icon 14 px (stroke `text_secondary`); **Notes** semibold in `text_body`; the in-view pills (accent pill, not raised) with a 4 px gap; the first note's text in `muted` elided to the remaining width; the verse mockup's muted **in view** label is shown when more than one pill is in view; with no note in view it shows the muted count (`"46 notes"`). `NotesSection(footer: NotesFooter, settings: QSettings | None = None, parent=None)` (`QWidget`): `bar: NotesBar`, `footer: NotesFooter`, `is_expanded() -> bool`, `set_expanded(expanded: bool, animate: bool = True)`, `toggle()`, `expanded_changed = Signal(bool)`, `note_count: int` (total sentence notes), `set_notes_in_view(...)` pass-through. Height collapsed `NOTES_BAR_HEIGHT_PX`; expanded `min(NOTES_BAR_HEIGHT_PX + footer content height, NOTES_FOOTER_MAX_HEIGHT_PX)`, with the rows scrolling inside (one scroll area, owned by `NotesFooter`; the bar never scrolls). The height animates over `NOTES_ANIMATION_MS` with a `QVariantAnimation` on `maximumHeight` (OutCubic); `animate=False` (and the first restore at start-up) is instant. State persists in `QSettings` under `full_translation/notes_expanded` (written on every change, read in the constructor; a bad or missing value means collapsed; the settings object is injected so tests use a temp one). Hidden (`isHidden()`) when `note_count == 0`.
- Accessibility: the bar has `setAccessibleName("Notes")` and an accessible description that tracks the state (`"collapsed, 3 notes"` / `"expanded, 3 notes"`), focus policy `StrongFocus`, a visible focus ring from the Plan 2 focus-ring helper (see `210827d`, the same ring as header buttons), Space and Enter toggle. The toolbar Notes button gets the accessible name `"Notes, 3 notes"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_section_is_collapsed_by_default_and_shows_only_the_bar(qtbot, ...): ...
    # height == NOTES_BAR_HEIGHT_PX, footer rows not visible, bar.isChecked() is False
def test_clicking_the_bar_expands_and_clicking_again_collapses(qtbot, ...): ...
def test_toolbar_notes_button_toggles_the_same_state_both_ways(qtbot, full_window): ...
    # button click expands the section; bar click collapses it and unchecks the button; expanded_changed emitted once per change
def test_expanded_height_is_capped_and_the_rows_scroll_inside(qtbot, ...): ...
    # 30 notes: section height == NOTES_FOOTER_MAX_HEIGHT_PX, footer vertical scrollbar visible, the bar keeps its position at the top
def test_expanded_height_fits_content_when_there_are_few_notes(qtbot, ...): ...   # one note: NOTES_BAR_HEIGHT_PX + one row, below the cap
def test_toggle_animates_the_height_and_the_end_state_is_exact(qtbot, ...): ...
    # waitUntil the animation stops; height equals the target; animate=False sets it instantly with no running animation
def test_expanded_state_is_remembered_across_sessions(qtbot, tmp_path): ...
    # QSettings(tmp ini): expand, build a second NotesSection with the same settings: expanded and chevron down; a garbage value reads as collapsed
def test_collapsed_bar_shows_count_and_notes_in_view(qtbot, ...): ...
    # in view [43,44,45,46] + first text: four pills, "in view" label, elided text; nothing in view: "46 notes"; the toolbar button badge shows the total
def test_collapsed_bar_pills_match_the_mockup_metrics(qtbot, ...): ...      # 16 px high, min 16 wide, padding 3, Inter bold 11, accent fill, not raised
def test_clicking_a_row_selects_scrolls_to_and_tints_the_note_span(qtbot, full_window): ...
    # expanded: click row 2 -> note_clicked(2), row selected, SPAN_STYLE entries on that note's tokens, the chapter scrolls the span into view
def test_clicking_a_note_in_the_text_expands_the_section_and_scrolls_to_its_row(qtbot, full_window): ...
def test_bar_is_keyboard_operable_and_has_accessible_names(qtbot, ...): ...
    # focusPolicy StrongFocus; Space and Enter toggle; accessibleName "Notes"; description "collapsed, 3 notes" then "expanded, 3 notes"
def test_section_is_hidden_without_sentence_notes(qtbot, ...): ...
def test_section_follows_a_theme_switch(qtbot, ...): ...                    # bar surface and rule colours from the palette after Theme.changed
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_notes_section.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** `NotesBar.paintEvent` draws from `theme().current()` at paint time (no `setStyleSheet`; the bar's colours are palette reads, so a theme switch needs only `update()`); pills come from `NoteBadge` painting helpers shared with `ClickableNoteLabel`. `NotesSection` owns the animation and the `QSettings` write. The window (T16) computes "notes in view" from the scroll position (`ChapterStack` first and last visible sentence ids, 100 ms debounced) and calls `set_notes_in_view`; it is not a per-paint scan.
- [ ] **Step 4: Run the file**; ruff, mypy, napoleon gate; then compare the collapsed bar with `Full.dc.html` and `FullVerse.dc.html` side by side on macOS in both themes (height, rule, gap, text colours, pill, chevron) and write the findings in the task report.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/notes_section.py oeapp/ui/full_translation/notes_footer.py tests/test_notes_section.py && git commit -m "feat(full-translation): expandable Notes section with a collapsed bar (ADR 0030 D5)"`

---

### Task 13: `DocumentHeader`

**Files:**
- Create: `oeapp/ui/full_translation/document_header.py`
- Modify: `oeapp/themes/default.qss` (the shared rule `QWidget#source_banner, QWidget#full_toolbar` becomes `QWidget#full_header, QWidget#full_toolbar`: the header takes object name `full_header` and `WA_StyledBackground`, and T14's toolbar keeps the name `full_toolbar`; the ADR gives the header no colour, so it keeps today's `$toolbar` surface and bottom divider)
- Test: `tests/test_full_translation_toolbar.py` (header cases)

**Interfaces:**
- Produces: `DocumentHeader(title: str, source: str | None, translator: str | None, parent=None)` (`ThemedWidgetMixin, QWidget`): `title_label`, `meta_label` (hidden when both are blank), text `"Source: {source}  ·  Translator: {translator}"` (a missing half is omitted), elided to the width, `toolTip()` on the header holds the full untruncated text. Re-elides on resize. Not scrollable: it sits above the stack, so it stays pinned. The mockups add a **column header strip** under it (11 px uppercase, `.08em` letter spacing, semibold, `muted`): a gutter label (`"¶"` in the prose mockup, `"Line"` in the verse one), `Old English`, `Modern English`. `column_strip: QWidget` follows `ViewMode` (single-column modes show one content label) and takes its x positions from the table's constants (`GUTTER_WIDTH_PX`, `COLUMN_GAP_PX`, equal content columns), so labels sit over their columns; the gutter label is `"Line"` when every chapter's rows are stanza rows and `"¶"` otherwise (a derived rule, the mockups show one kind each). The mockup's **Edit details** link is dropped (decided 2026-12-10): the window is view-only. The header carries `info_btn` ("Project info", a secondary button at the right of the title row, accessible name "Project info"; emits `info_requested`) that opens the read-only dialog of T13A.

- [ ] **Step 1: Write the failing tests** — `test_title_always_shown`; `test_meta_line_has_source_and_translator_on_one_line`; `test_meta_line_hidden_without_source_and_translator`; `test_long_meta_is_elided_and_tooltip_has_full_text` (width 300); `test_header_does_not_scroll_with_the_stack`; `test_column_strip_labels_follow_the_view_mode_and_gutter_kind`; `test_column_strip_labels_sit_over_their_table_columns` (label x within 1 px of the first chapter's column x at width 1100).
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_full_translation_toolbar.py -q -p no:cacheprovider -k header`; expected FAIL.
- [ ] **Step 3: Implement** with `QFontMetrics.elidedText` in `resizeEvent`.
- [ ] **Step 4: Run** the same command; expected pass.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/document_header.py oeapp/themes/default.qss tests/test_full_translation_toolbar.py && git commit -m "feat(full-translation): document header replaces the source banner (ADR 0030 D5)"`

---

### Task 13A: Project info dialog

Replaces the mockup's "Edit details" link and the old **Project notes** item (decided 2026-12-10). The window stays view-only; this is a read-only summary of the project record.

**Fields available** (verified on `oeapp/models/project.py`): `name`, `source`, `translator`, `notes`, `created_at`, `updated_at` (both naive UTC; `updated_at` is kept current by the existing session listener that touches the project when a related entity changes, so it is a real last-modified date). **No schema change and no migration**; nothing needs a decision here.

**Files:**
- Create: `oeapp/ui/dialogs/project_info.py` (`ProjectInfoDialog`), `oeapp/services/date_humanizer.py` (`DateHumanizer`)
- Modify: `oeapp/ui/full_translation/document_header.py` (the button, T13), `oeapp/ui/full_translation_window.py` (T16 wires it; `_show_project_notes` and the old project-notes dialog attributes give way to `_show_project_info`, `project_info_dialog`)
- Test: `tests/test_project_info_dialog.py`, `tests/test_date_humanizer.py`

**Interfaces:**
- `DateHumanizer(now: Callable[[], datetime] = utc_now)` with `relative(moment: datetime) -> str` and `describe(label: str, moment: datetime | None) -> str`: `"Created 3 days ago · Dec 7, 2026"`. Moments are naive UTC (the ORM convention), converted to local time for the calendar date. Relative wording: under 1 minute and any future moment `"just now"`; minutes (`"5 minutes ago"`, `"1 minute ago"`); hours; `"yesterday"` for the previous local calendar day; days up to 13; weeks up to 8 (`"3 weeks ago"`); months up to 23; then years (`"2 years ago"`). Calendar date is `"Dec 7, 2026"` (month abbreviation, day without zero padding, four-digit year). A missing moment gives `"Created: unknown"`. Pure and clock-injected, no Qt.
- `ProjectInfoDialog(project: Project, humanizer: DateHumanizer, parent=None)` (a `ThemedWidgetMixin, QDialog`, non-modal like today's project-notes dialog, object name `project_info_dialog`): labelled rows `Title` (`name`), `Source`, `Translator` (a blank or missing value shows a muted "Not set"), `Project notes` (a read-only `QPlainTextEdit`, selectable and copyable, "No project notes." muted when blank, whitespace preserved), `Created` and `Last modified` from `DateHumanizer.describe`, plus a Close button. Read-only: no field is editable, no save path, `project` is never mutated or committed (no unit-of-work involvement; takes the ORM object). Opened once and re-raised if already open (as the old dialog). Palette colours at paint time, no `setStyleSheet`, no font QSS.
- Accessibility: window title "Project info"; each value widget has `setAccessibleName` ("Title", "Source", ...) and each label is a buddy of its value; Tab order Title to Notes to Close; Escape closes; the notes field is focusable and scrolls with the keyboard; Enter on Close closes.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_date_humanizer.py (fixed clock)
def test_just_now_and_future_moments(...): ...                    # 30 s ago, and 1 h in the future, both "just now"
def test_minutes_hours_singular_and_plural(...): ...              # "1 minute ago", "5 minutes ago", "1 hour ago", "7 hours ago"
def test_yesterday_uses_the_local_calendar_day_not_24_hours(...): ...
def test_days_weeks_months_years_boundaries(...): ...             # 13 days, 14 days -> "2 weeks ago", 8 weeks, 60 days -> "2 months ago", 23 months, 24 months -> "2 years ago"
def test_describe_formats_label_relative_and_calendar_date(...): ...   # "Created 3 days ago · Dec 7, 2026" with no zero padding on day 7
def test_naive_utc_is_converted_to_local_date_near_midnight(...): ...  # fixed TZ: 23:30 UTC the day before is the next local day
def test_missing_moment_reads_unknown(...): ...
# tests/test_project_info_dialog.py
def test_dialog_shows_title_source_translator_notes_created_and_modified(qtbot, db_session): ...
def test_blank_or_missing_fields_show_muted_placeholders(qtbot, db_session): ...    # source None, translator "  ", notes None
def test_multiline_project_notes_keep_their_line_breaks(qtbot, db_session): ...
def test_dialog_is_read_only_and_does_not_touch_the_project(qtbot, db_session): ... # every text widget readOnly; project.updated_at unchanged; no pending session changes
def test_second_open_reuses_the_dialog(...): ...
def test_dialog_follows_a_theme_switch_and_has_no_inline_sheet(qtbot, monkeypatch): ...
def test_values_have_accessible_names_and_labels_are_buddies(qtbot, db_session): ...
def test_keyboard_tab_order_escape_and_enter_on_close(qtbot, db_session): ...
# in test_full_translation_toolbar.py (header cases)
def test_info_button_emits_info_requested_and_has_an_accessible_name(qtbot): ...
```

- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_date_humanizer.py tests/test_project_info_dialog.py -q -p no:cacheprovider`; expected FAIL (modules missing). Both new modules that use `db_session` and import `oeapp.ui.dialogs` or `oeapp.services` go in `UOW_GUARDED_MODULES` (`tests/conftest.py`), with a committing setup helper.
- [ ] **Step 3: Implement.** `DateHumanizer` is a stateless class with an injected clock; the dialog builds its rows from a small private list so no method passes 60 lines. Add a help line and the ADR note (T18).
- [ ] **Step 4: Run both files**; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/dialogs/project_info.py oeapp/services/date_humanizer.py oeapp/ui/full_translation/document_header.py tests/test_date_humanizer.py tests/test_project_info_dialog.py tests/conftest.py tests/test_full_translation_toolbar.py && git commit -m "feat(full-translation): read-only Project info dialog replaces Edit details and the Project notes item"`

---

### Task 14: `SearchHits` and `FullTranslationToolbar`

**Files:**
- Create: `oeapp/ui/full_translation/search_hits.py`, `oeapp/ui/full_translation/toolbar.py`
- Test: `tests/test_search_hits.py`, `tests/test_full_translation_toolbar.py`

**Interfaces:**
- Consumes: `ChapterStack.search_ranges`, `NotesFooter.matching_note_numbers`.
- **Search performance (T11 review; binding):** `ChapterStack.search_ranges` builds a throwaway document for every unbuilt chapter that can match, so on a large unbuilt project (Bede) a common word costs seconds to minutes. `SearchHits` must therefore not call it per keystroke: debounce with `SEARCH_DEBOUNCE_MS`; run find-next on demand (search forward from the current position, chapter by chapter) instead of collecting every hit up front; show progress and make a long search cancellable or incremental (yield to the event loop between chapters); cap or short-circuit the hit count with a note (for example "500+ matches"); and reuse a bounded cache of searched documents rather than throwaway builds when practical.
- Produces: `SearchHits(stack: ChapterStack, footer: NotesFooter)` with `set_pattern(pattern: str) -> int` (hits in document order, then note hits; current index 0 when any), `count: int`, `current_index: int` (`-1` when none), `current() -> Hit | None`, `step(direction: int) -> tuple[Hit | None, str | None]` (second item `"Wrapped to first match"` or `"Wrapped to last match"` only when it wrapped and there is more than one hit), `counter_text() -> str` (exactly the main window's form, `"2 / 7"`, `"0 / 0"`, `""` for an empty pattern: reuse `SearchController`'s formatting rather than a second copy). `Hit` frozen dataclass `(kind: Literal["text", "note"], chapter_index: int, sentence_id: int, column: Column | None, start: int, end: int, note_number: int | None)`. **Decided (user, 2026-12-10):** a hit is a **result**, as in the main window (changelog 1.3.2) and CONTEXT.md's Current Match: one `Hit` per (sentence, column) or per footer note that contains the pattern, `start`/`end` being its first occurrence (the Current Match); every other occurrence is tinted with `SEARCH_STYLE` but is not a stop. `count` counts results. Tests: `test_two_occurrences_in_one_sentence_column_are_one_hit`, `test_the_current_match_is_the_first_occurrence`, `test_a_sentence_matching_in_oe_and_me_is_two_hits`.
- QSS: add `QPushButton[variant="segment"]` (checkable, flat, `$chip` background, `$accent` fill with `$on_accent` text when checked) to `oeapp/themes/default.qss` with the `$token` syntax and **no `font` rule** (`test_template_has_no_font_rules`; the button font is set in code with `ui_font`). The template defines the variants `primary`, `secondary`, `danger-text`, `ghost`, `icon` and `pill`, not `segment`; the QSS file joins this task's `git add`. Keep the object name `full_toolbar` on the toolbar so its existing background rule applies (T13).
- Produces: `FullTranslationToolbar(QWidget)` height `TOOLBAR_HEIGHT_PX`: `search_field` (the mockup's 320 px by 34 px field: a search icon, the query, the counter and the previous/next chevrons **inside** the field) built around `search_input` (Plan 4's `SearchLineEdit` from `oeapp/ui/search_field.py`, so Shift+Enter and Shift+keypad-Enter emit `previous_match_requested` without also emitting `returnPressed`; do not re-implement it; minimum width 180, placeholder "Search full translation..."; it also claims Escape and emits `escape_pressed`, which the toolbar **connects to clearing the field** (decided 2026-12-10, as the main search does)), `hit_counter: QLabel` (inside the field, muted, e.g. `"1 / 2"`), `prev_btn`, `next_btn` (icon buttons inside the field with accessible names "Previous match" and "Next match"), `mode_switch` (three checkable `QPushButton`s in one `QButtonGroup`, QSS `variant="segment"`, labels from `ViewMode.label`), `notes_btn` ("Notes" plus a count badge, the mockup's accent-tint pill showing the number of sentence notes, `set_note_count(n)`, always the total number of sentence notes in the project, never the in-view count, hidden at 0; checkable, synced with `NotesSection`, T12A), `details_btn` ("Word details"), `export_btn` ("Export PDF", the **primary** accent variant as in the mockup); signals `search_changed(str)` (debounced by `SEARCH_DEBOUNCE_MS`), `step_requested(int)` (Enter = +1, Shift+Enter and prev = -1, next = +1), `mode_changed(ViewMode)`, `notes_toggled(bool)`, `details_toggled(bool)`, `export_requested()`. Order left to right: search field (with counter, prev, next inside), mode switch, spacer, Notes, Word details, Export PDF, as in the mockup. Tests add `test_counter_and_step_buttons_live_inside_the_search_field`, `test_export_is_the_primary_button`, `test_notes_button_badge_shows_the_note_count_and_hides_at_zero`, `test_escape_clears_the_search_field`.

- [ ] **Step 1: Write the failing tests**

```python
def test_empty_pattern_has_no_hits_and_blank_counter(...): ...
def test_zero_hits_reads_0_of_0_and_step_is_a_noop(...): ...      # "0 / 0"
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
- Produces: `FullTranslationDetailsDock(QDockWidget)` with `FullTranslationDetailsDock(parent: QMainWindow)`: `objectName` `full_translation_details_dock`, title bar `DockTitleBar`, `sidebar: TokenDetailsSidebar`, allowed areas left and right, closable/movable/floatable, `WA_MacAlwaysShowToolWindow`; `open_for_token(token: Token) -> None` (`show()` then `sidebar.render_token(token, token.sentence)`), `open_for_idiom(idiom: Idiom) -> None` (`show()` then `sidebar.render_idiom(idiom, idiom.sentence)`; the old window wired `idiom_selection` to the sidebar but nothing in this read-only window emits it, so this is the dock API only), `show_empty() -> None`, `set_default_width(width: int = SIDEBAR_WIDTH)` (`resizeDocks` before the window shows). Built like `MainWindow.build_sidebar_area`: `toggleViewAction().setText("Word Details")`, `setAccessibleName("Word Details")`, `setTitleBarWidget(DockTitleBar(dock, "Word details"))`, the same features and allowed areas. The dock builds `TokenDetailsSidebar(show_actions=False)`, which hides the Edit annotation button and the ⋯ menu (Plan 4 T11 pins that keyword); no new switch is added to the sidebar.

- [ ] **Step 1: Write the failing tests** (host `QMainWindow`, tokens from `db_session`) — `test_open_for_token_shows_the_dock_with_its_details`; `test_closing_the_dock_keeps_it_closed_until_the_next_open_for_token`; `test_show_empty_renders_the_empty_state_and_keeps_the_dock`; `test_dock_uses_dock_title_bar_and_allowed_areas`; `test_toggle_view_action_and_visibility_stay_in_sync`; `test_dock_has_no_annotation_editing_controls`; `test_open_for_idiom_shows_the_dock`. (The window-level behaviours "selecting a token opens the dock" and "details button syncs" are tested in T16.)
- [ ] **Step 2: Run and verify they fail** — `.venv/bin/pytest tests/test_full_translation_details_dock.py -q -p no:cacheprovider`; expected FAIL (module missing).
- [ ] **Step 3: Implement.** The dock's visibility is the only state (the old sidebar's 300 ms width animation and `_is_sidebar_open` bookkeeping go away with `FullTranslationSidebar` in T16).
- [ ] **Step 4: Run** the file; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** — `git add oeapp/ui/full_translation/details_dock.py tests/test_full_translation_details_dock.py && git commit -m "feat(full-translation): Word details in a dock with the shared sidebar (ADR 0030 D5)"`

---

### Task 16: Assemble `FullTranslationWindow`, delete the old classes, rebase the tests

**Files:**
- Modify: `oeapp/ui/full_translation_window.py` (rewrite), `oeapp/ui/token_details_sidebar.py` (delete `FullTranslationSidebar`), `tests/test_full_translation_window.py` (rebase), `tests/test_highlight_layers.py` (line 7 imports `FullProjectOldEnglishTextEdit` at module level, so deleting it breaks collection of the whole file; line ~162 asserts its `uses_highlight_layers is False`, the ADR 0004 F9 deferral this plan supersedes: replace with `ChapterTextEdit.uses_highlight_layers is True`), `tests/test_token_details_sidebar.py` (drop `FullTranslationSidebar` from the import at line 13 and from the parametrization near line 456; the last part of `test_sidebar_has_no_main_window_reference_and_full_translation_sidebar_hides_actions` that builds a `FullTranslationSidebar` goes, the `show_actions=False` half stays), `oeapp/themes/default.qss` only if T12-T14 left a stale selector (check `FullProjectNoteWidget`, `source_banner`). `oeapp/ui/menus.py` needs no change (verified: same import path and constructor call). `tests/test_project_workspace_selection.py::test_full_translation_jump_selects_the_card` must pass unchanged.
- Test: `tests/test_full_translation_window.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `FullTranslationWindow(project: Project, main_window: MainWindow)` keeps its name and module path. Attributes: `project_notes: list[tuple[int, Note]]`, `view_mode: ViewMode`, `toolbar`, `header`, `chapter_stack`, `notes_footer`, `details_dock`, `token_details_sidebar` (the dock's inner sidebar), `selection: ReadingSelection`, `search_hits: SearchHits`, `project_info_dialog`. Methods kept verbatim: `_show_project_info` (replaces `_show_project_notes`; opens `ProjectInfoDialog`), `_navigate_to_main_sentence` (verbatim, decided 2026-12-10: loaded cards only; if navigation to unloaded cards is wanted later, route through `ProjectWorkspace.navigate_to_sentence` after `main_window.edit_guard.blocked("navigate")`),  `closeEvent`, `_export_pdf`, `_start_pdf_process`, `_on_pdf_status`, `_on_pdf_finished`, `_accept_pdf`, `_open_exported_pdf`, `_show_pdf_failure`, `_discard_pdf_work_dir`. New: `set_view_mode(mode)`, `_on_search_changed(text)`, `_on_step(direction)`, `_on_note_clicked(number)`, `on_theme_changed(palette)` (the mixin hook takes the new palette; `test_full_window_receives_theme_changes` patches it with `lambda self, palette`). Default geometry from `ScreenFit.for_widget(self).default_geometry(1200, 800)`. The window joins `Theme.changed` through `ThemedWidgetMixin`. Layout top to bottom: toolbar, header (with the column strip), chapter stack (stretch 1), `notes_section` (T12A; collapsed bar by default, state restored from `QSettings`); dock on the right; the section is hidden when there are no sentence notes (project notes live in the Project info dialog). `notes_footer` is the section's rows. Deleted: `FullTranslationSidebar` (`token_details_sidebar.py`, with its import in `full_translation_window.py`), `FullProjectOldEnglishTextEdit`, `FullProjectModernEnglishTextEdit`, `FullProjectTextSelector`, `FullProjectNoteWidget`, `FullProjectNotesArea`, `build_source_banner`, scrollbar sync, `splitter`, `_on_token_hovered` (the no-op), the old constants `TOKEN_HIGHLIGHT_PROPERTY`, `SENTENCE_HIGHLIGHT_PROPERTY`, `NOTE_HIGHLIGHT_PROPERTY`. Unchanged import names the tests patch: `QFileDialog`, `FullTranslationPDFExporter`, `tectonic_compile_command`, `PdfExportJob`, `QDesktopServices` stay module-level names in `full_translation_window.py`.
- Rebase map (old test to new): `test_initialization` (`chapter_stack`, `toolbar`); `test_rendering_sentences` (document text contains "First sentence", "[...]"); note numbering/highlight/deselection tests (`notes_footer.note_widgets`, SPAN layer entries instead of `NOTE_HIGHLIGHT_PROPERTY`, `selection` instead of `_on_token_selected` internals); `test_oe_edit_search_keeps_direct_path` becomes `test_chapter_search_uses_the_layer_path`; banner tests become header tests (`header.meta_label`); `test_show_notes_button_is_left_of_show_details` becomes `test_notes_button_is_left_of_word_details_button`; `test_full_translation_hides_auto_titles_and_renders_gapless_verse` becomes an assertion on the planned rows and the table (no auto titles, verse label "1" and "6", no `a5\n5` marker); the `TestHeadingRendering` class keeps its margin and character assertions against the heading cell via a `_heading_format(edit, sentence_id)` helper reading the map. Also (found 2026-12-10): `test_full_window_editor_is_inert` is in this file, not in `test_token_decorations.py`, and becomes `ChapterTextEdit.uses_highlight_layers is True` with live decoration pieces after a token selection; `TestHighlightForegroundIsFixed` (legacy `SENTENCE_HIGHLIGHT_PROPERTY` / `NOTE_HIGHLIGHT_PROPERTY` extra selections with a fixed `#111111` text colour) is replaced by composed-layer checks (tint, span and ring through `HighlightLayers`, default text colour per ADR 0026 D7, plus the ADR 0028 contrast check for the sentence tint in both themes); `test_theme_switch_keeps_full_window_selections` is ported to a chapter editor's search layer (`match_count` equal after a theme switch); `TestVisualSystemChrome` keeps `test_chrome_has_no_inline_sheets` (toolbar, header, footer and stack have an empty `styleSheet()`), `test_banner_and_toolbar_follow_switch` (header and toolbar surfaces follow the theme) and `test_window_does_not_read_theme_setting`, while its three note-row tests move to T12; `test_project_metadata_banner` and `test_banner_visibility_with_only_notes` become header tests.

- [ ] **Step 1: Write the failing tests** (new behaviour, in addition to the rebased old ones)

```python
def test_window_has_one_scrollbar_and_no_splitter(full_window): ...
def test_mode_switch_rebuilds_and_keeps_selected_token(full_window): ...
def test_token_selection_tints_context_sentence_and_opens_dock(full_window, qtbot): ...
def test_double_click_navigates_main_window_to_the_sentence(full_window, qtbot): ...
    # mock_main_window.sentence_cards holds a MagicMock card with .sentence.id and mock_main_window.ensure_visible = MagicMock();
    # assert ensure_visible(card), project_ui.selection.current is card, card.focus_token_by_id(None) called
def test_double_click_navigation_leaves_an_edit_in_progress_untouched(full_window, qtbot): ...
    # ADR 0029 edit-mode guard: another card has oe_text_edit.in_edit_mode True; navigating selects the target card and focuses it,
    # never loads a section (main_window.load_section / navigate_to_sentence not called) and leaves the editing card in edit mode;
    # a sentence whose card is not loaded does nothing (today's behaviour)
def test_note_pill_click_selects_the_footer_row_and_tints_the_span(full_window, db_session): ...
    # click the pill: footer row selected and scrolled to, SPAN_STYLE entries on the note's tokens (also a one-token note);
    # click again clears; clicking the footer row does the same; selecting a token clears the note selection
def test_notes_toggle_covers_the_notes_section(full_window): ...
    # toolbar Notes button and the bar both toggle the NotesSection (T12A owns the detailed cases); the toolbar badge shows the project total, not the in-view count
def test_notes_in_view_follow_the_scroll_position(full_window, qtbot): ...    # after a scroll the bar's pills are the notes of the visible sentences
def test_details_button_and_dock_visibility_stay_in_sync(full_window): ...
def test_deselecting_keeps_the_dock_open_with_the_empty_state(full_window, qtbot): ...
def test_closing_the_dock_keeps_it_closed_until_the_next_token_selection(full_window, qtbot): ...
def test_footer_initially_hidden_without_sentence_notes(db_session, mock_main_window): ...
def test_header_info_button_opens_the_project_info_dialog_once_and_it_is_non_modal(...): ...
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

- [ ] **Step 1: Write the parity tests that no earlier task owns** — `test_every_sentence_of_a_real_export_appears_once_per_column` (load `tests/fixtures/The_Battle_of_Maldon.json` through `ProjectImporter` into the test DB; assert each sentence id is in the map for both columns and Maldon's caesura runs (all five spaces, 323 of them) are present verbatim; it has `verse_line_start`, so stanza rows are exercised, which the Seafarer fixture cannot do); `test_oe_text_in_the_map_equals_the_source_text_apart_from_note_gaps` (property check over the Maldon, Institutes and Cædmon fixtures, with note-pill gap text removed from the rendered text). `tests/fixtures/The_Battle_of_Maldon.json` and `tests/fixtures/The_Institutes_of_Polity_2.json` are tracked fixtures, so these tests require them (no `pytest.skip`, no in-code twin); `texts/The_Story_of_Cædmon.json` is tracked too. Also add `test_rendered_line_pitch_matches_across_columns_for_a_real_export` (Maldon stanza rows and Institutes prose rows, Junicode OE and Inter ME at a 1000 px viewport: for every sentence the laid-out line pitch is exactly 29 px in both columns and the row tops of gutter, OE and ME cells are equal), the column-match requirement's rendered check. T6 builds verse projects in memory with `verse_line_start`, so stanza rows are covered in CI either way; `test_pdf_export_path_is_unchanged` (the three existing export tests, untouched).
- [ ] **Step 2: Run and verify** — `.venv/bin/pytest tests/test_full_translation_window.py -q -p no:cacheprovider -k "real_export or equals_the_source or pdf_export"`; expected FAIL only if a regression exists; fix the code, not the test.
- [ ] **Step 3: Manual checks** on macOS (`make dev`, open Full Translation on Maldon (verse) and Institutes of Polity 2 (prose, the user's largest), the fixtures above imported as projects): rows stay level while resizing; gaps look even in light and dark; the dock opens on a click and floats; the layout holds at 1280x720 (toolbar not clipped, dock does not squeeze the text below a readable width); first paint feels under a second; no stutter when scrolling. **Column match (required):** in both themes, with a prose chapter and a stanza chapter, the Old English and Modern English columns read as one typeset page: lines sit on the same grid, paragraph and stanza tops align, Inter at `ME_FONT_PX` does not look smaller or lighter than Junicode 23 px (retune `ME_FONT_PX`, run the tests again, record the final value). Compare spacing, pills, gutter and header strip with `Full.dc.html` and `FullVerse.dc.html` (constants `GUTTER_WIDTH_PX`, `COLUMN_GAP_PX`, `ROW_GAP_PX` may be tuned), check the accent sentence tint against a note span (decision 2), and exercise the Notes section: collapse, expand (bar and toolbar button), scroll inside, click a note, quit and reopen the window to see the state remembered. Write the findings in the task report.
- [ ] **Step 4: Commit** (only if tests changed) — `git add tests/test_full_translation_window.py && git commit -m "test(full-translation): parity and small-screen checks"`

---

### Task 18: Help, docs and the macOS help bundle

**Files:**
- Modify: `oeapp/help/topics/full-translation-window.md`; one-line corrections in `export-formatting.md` and `project-export-import.md` (the PDF section already says **View → Full Translation** and the toolbar's **Export PDF**: keep, check the wording against the new toolbar), `headings.md` (the sentence about the Full Translation window showing the Old English when the translation is empty stays true), and `notes-guide.md` (it still describes note markers as superscript numbers; they are small accent pills since ADR 0029, in the text and in the notes list); `start-here.md` only links to the topic and needs no change. `search-guide.md` does not mention this window. `doc/source/changelog.rst`, `doc/source/architecture/adr_0030_full_translation_table.rst` (add a short "Implementation notes" section recording the gate numbers, the verse-number decision and the merged-heading decision)
- Regenerate: `oeapp/help/assets/*`, `oeapp/help/macos/AengliscToolkit.help` (there is no top-level `macos/` directory)

- [ ] **Step 1: Rewrite the help topic.** Replace "Left pane / Right pane / Scrolling is synchronized" with the table layout: gutter with paragraph numbers and verse line numbers (state the three numbering conventions in one short note: this window labels each stanza's first line; the reading-text export numbers every fifth line; the PDF numbers the end of a stanza), the Old English / Side by side / Modern English switch, the search counter with previous, next, Enter and Shift+Enter, the Notes bar and toggle (sentence notes; the count badge is the project total), the **Project info** button in the header (title, source, translator, project notes, created and last-modified dates, read-only), Word details opening in a dock that can be detached, the document header, and Export PDF (unchanged; still not in **File → Export**). Describe note markers as the small accent pills (click one to select its note and tint its words, click again to clear; Shift+click and Ctrl+click do nothing special here) and keep the existing statement that the part-of-speech, case and number highlighting is on sentence cards only. Use the current menu paths (**View → Full Translation**, Ctrl+Shift+F, or the **Full translation** button in the main toolbar). Keep the "Headings" paragraph, and say headings span both columns. Other topics: one-line corrections only.
- [ ] **Step 2: Changelog** — add a bullet under the unreleased heading in `doc/source/changelog.rst` (use the heading already on top; do not invent a version number; ask if the layout differs).
- [ ] **Step 3: Rebuild help** — `make help-assets` (or `.venv/bin/python scripts/build_help.py`), then `.venv/bin/python scripts/build_macos_helpbook.py`; run `.venv/bin/pytest tests/test_help_paths.py tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py -q -p no:cacheprovider`; expected all pass. Check that `git status` lists the regenerated `.html`, `.qch`, `.qhc` and the macOS bundle files and nothing unrelated.
- [ ] **Step 4: Final gate** — `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, `make napoleon-gate`, full suite `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q -p no:cacheprovider`, `graphify update .`. Report pre-existing or unrelated failures separately.
- [ ] **Step 5: Commit** — `git add oeapp/help doc/source/changelog.rst doc/source/architecture/adr_0030_full_translation_table.rst && git commit -m "docs(full-translation): help topics, changelog and macOS help bundle for the table layout"`

---

## Self-Review

- **Spec coverage.** D1: T1, T2, T5, T10 (table per chapter, one scrollbar, scroll sync deleted in T16, mode rebuild T10/T16, three heading roles T5). D2: T5 (no inline numbers, paragraph number). D3: T4, T6 (29 px, first-line label, 3+ space run with letter spacing totalling 1.25 em (negative for runs of six or more in Junicode; the ADR's D3 already says negative, and its DOE figure is corrected by the 2026-12-10 amendment), em-space fallback conditional, b-verses unaligned, b-only indent; the plan's numbering decision recorded in the intro and T18). D4: T7, T8, T9 (map from rendered text, merged editor, selection, token/sentence/note/search highlighting, layers, decorations, click/double-click/hover kept). D5: T12, T13, T14, T15, T16 (search with counter and stepping, segmented switch, Notes section and Project info dialog, Word details dock with `DockTitleBar`, header with hover text, PDF unchanged, `closeEvent`, `Theme.changed`). D6: T1, T10, T11. Consequences: tests rebased (T16), "substantially rewritten" (T16), mode rebuild (T10). Every "what the window does today" bullet maps to a kept behaviour (banner to T13; notes dialog to T12/T16; search highlighting to T9/T14; double-click, click, sidebar-on-selection, PDF stop to T8/T15/T16; heading display to T5; verse numbers to T6; the F9 deferral to T9).
- **Step scan.** Every task has failing test, run-to-fail with expected output, implement, run-to-pass, commit. T11 is conditional by an explicit gate rule; T17 step 4 commits only if tests changed.
- **Type consistency.** `ViewMode`/`Column` (T3) are used unchanged in T5-T16; `TableRow`/`ChapterRows` (T2) feed `ChapterTableBuilder.build` (T5); `PositionMap.token_to_position` (T7) is what `HighlightLayers` reads through `ChapterTextEdit.token_to_position` (T8/T9); `ReadingSelection` (T8) is passed to `ChapterStack` (T10) and `apply_selection`; `StackHit`/`Hit` (T10/T14) share `(chapter_index, sentence_id, column, start, end)`; `NotesFooter.highlight_search(text, current_note)` (T12) is what T16 calls; `set_current_hit` (T9) is what T16 calls. The Plan 3 style names in T9 were checked on 2026-12-10 (`SELECTION_STYLE`, `SPAN_STYLE`; there is no `NOTE_SPAN_STYLE`). `PositionMap.badges` (T7) is what `ChapterTextEdit.show_chapter` (T8) installs as `note_badges`, and `NoteBadge.gap_format` (T5) and `NoteBadge.pill_rect` (T8) are shared with the card editor.
- **Notes section (user request, 2026-12-10).** Collapsed bar, expanded state, both toggles, cap with internal scroll, animation, persistence, count, click-to-scroll, keyboard and accessible names: T12A tests; wiring: T16.
- **Review Focus.** 1: T4, T6, T8. 2: T2, T5. 3: T7, T9, T14. 4: T10, T16. 5: T8, T9.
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
- 2026-12-10 reconciliation: see the "Reconciliation 2026-12-10" section near the top; verified against HEAD `55f72f0`. The entries above are the historical record and still say DOE and superscript where they were true on 2026-12-06.
- 2026-12-10 user decisions and mockups (`Full.dc.html`, `FullVerse.dc.html`): Modern English in Inter / `text_modern` with the column-match requirement (fixed 29 px line height in both columns, `ME_FONT_PX` 18 from an x-height measurement, tests in T5, T6, T17, builder signature `ChapterTableBuilder(oe_font, me_font, notes)`); the open points of the reconciliation became decisions (tint, selected footer note, result-counting hits, UI dataclasses in `oeapp/ui`, Esc clears, navigation verbatim); the two real exports became tracked fixtures under `tests/fixtures/` and the skip logic in T1 and T17 was removed; mockup details adopted: pill metrics (already identical), the 44 px Notes bar and the new T12A (collapsed and expanded Notes section with persistence, animation, keyboard and accessible names), the in-field counter and chevrons, the Notes count badge, the primary Export PDF, the column header strip, gutter 44 px and gap 32 px, the verse ME caesura treatment; mismatches kept as ADR 0030 decisions or left open for the user are listed in ADR 0030's amendment.
- 2026-12-10 second round of user answers: toolbar Notes badge is always the project total; `Edit details` dropped; new T13A (Project info dialog, `DateHumanizer`; `Project.created_at` and `updated_at` both exist, so no schema change) which also replaces the footer's Project notes item (single place); counter is the main window's `n / m`; dock stays 350, current hit keeps ADR 0025 orange, Junicode and `HeadingStyle` kept, gutter label rule kept as the default.
