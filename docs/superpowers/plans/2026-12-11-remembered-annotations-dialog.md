# Scriptorium Remembered Annotations Dialogs — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Global and Project Remembered Annotations dialog (one class, two scopes) in the Scriptorium design: header, filter row with a Part-of-speech menu, a frameless table with a styled header, Junicode and badge cells, a bottom fade, and a footer; keep every existing action.

**Architecture:** Filtering and POS-aware sorting move into a new `RememberedAnnotationProxy` (`oeapp/models/qt`). `RememberedAnnotationTableModel` gains short POS names, a POS-code role and tooltips and loses `FILTER_ROLE`. A `RememberedCellDelegate` (`oeapp/ui/dialogs`) paints hover, selection, badges and fonts from the palette. `fold_for_search` moves to `oeapp/utils.py`; `BottomFade` moves to `oeapp/ui/bottom_fade.py` with an `attach(view)` method shared with the Open dialog. `RememberedAnnotation.summary` drops the leading POS abbreviation. The dialog is rebuilt in short methods with QSS scoped to `QDialog#remembered_dialog`.

**Tech Stack:** Python 3.14, PySide6 6.12 (Fusion style, QSS), pytest + pytest-qt, ruff, mypy.

**Spec:** `doc/source/architecture/adr_0034_scriptorium_remembered_annotations_dialog.rst` (Accepted). Also ADRs 0026 (visual system), 0028 (POS hues), 0029 (footer, variants), 0032 (Open dialog surface), 0033 (dialog-scoped QSS).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Use `/usr/bin/cd` to change directories; bare `cd` breaks agent shells.
- **Gate G** (after Python edits, on touched files; fix everything before the commit): `.venv/bin/ruff check <files>`, `.venv/bin/ruff format <files>`, `.venv/bin/mypy <files>`, `make napoleon-gate`. Report pre-existing failures separately (mypy already reports 2 errors in `oeapp/ui/dialogs/pos_form_system.py:402` and `:485`).
- Docstring contract for non-test Python: class docstrings describe the contract with constructor `Args:`; function docstrings have a brief description plus only applicable `Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`; Napoleon `#:` comments on class attributes, instance attributes and module globals.
- Methods at most 60 lines. Qt model-like classes go in `oeapp/models/qt` and are imported by full path; `oeapp.models` must not import them. `oeapp.models.qt` must not import `oeapp.ui`. DB operations live on the fat ORM model. On ORM classes that define a `list()` classmethod use `builtins.list[T]` in annotations.
- **QSS rules (ADR 0026):** no font rules in QSS; no new `setStyleSheet` calls; colours only from `Palette` roles through `$token` placeholders; **no new `Palette` role**. Dynamic variants go through `set_style_property(widget, name, value)`. Set a widget's `QFont` **before** `set_style_property`. Scope every new rule as `QDialog#remembered_dialog <Widget>`.
- Fonts in code (macOS 1 px = 1 pt): heading 18 px semibold Inter; help line 12 px; search 13.5; header section 11 px semibold uppercase letter-spacing 108%; Token/Root Junicode (`theming.OE_FAMILY`) 17 px; POS badge Inter 11.5 px semibold; Summary Inter 12 px (with `tnum`); Modern English Inter 13 px. **No monospace font anywhere.**
- Geometry: dialog about 920 x 600, resizable, default and minimum size bounded by `ScreenFit.for_widget(self)` (students use about 1280 x 720); row height 38; header height 34; column widths 110 / 70 / 140 / 110 / rest.
- Stored data unchanged. **No schema change, no Alembic migration.** Any new `get_runtime_session` call is registered in `ALLOWLIST` in `tests/test_runtime_session_freeze.py` (exact counts; entries for `remembered_annotations_dialog.py` exist today). Any new test module that uses `db_session` is classified in `UOW_GUARDED_MODULES` or `UOW_EXEMPT_MODULES` in `tests/conftest.py`.
- Documentation ships in the same change (Task 7) and the help bundle is rebuilt last of the content edits.
- Conventional-commit messages. Explicit `git add <paths>` only; never `-A`, `.superpowers` or `graphify-out`. The working tree has unrelated uncommitted files (`.bumpversion.cfg`, `pyproject.toml`, `uv.lock`, `CONTEXT.md`, `.github/`, `*.dc.html`, generated `full-translation-window.html` help files); leave them alone.
- Work on a feature branch (`remembered-annotations-dialog`), not `master`. The tree stays green after every task: run the whole `tests/test_remembered_annotations*.py` set and `-k open_project` at the end of each.
- Test helpers that exist: the `use_theme` fixture (`tests/conftest.py`) switches theme; `tests.support.pixels._pixel` samples pixels; the `three` fixture is in `tests/test_remembered_annotations_dialog.py`.

## Review Focus

1. **Enter closing the dialog or opening the editor twice.** Return in the search field with a row selected edits it; with no row selected it does nothing and never closes; double-click opens the editor once; Return on a focused footer button activates that button. Pinned by `test_return_in_search_field_edits_selected`, `test_return_with_no_selection_does_nothing`, `test_double_click_opens_editor_once`, `test_return_on_focused_footer_button_activates_it` (Task 6).
2. **Delete hitting the wrong row.** A filter that hides the selected row must move the selection to an explicit row (the top visible one) or clear it, never leave Qt to pick; after Edit/New the entry is re-selected by id; after Delete the next row is. Pinned by `test_filter_hiding_selection_selects_top_visible`, `test_selection_survives_reload_by_id`, `test_delete_selects_next_row` (Task 6).
3. **Search that silently does not match.** "aer" must find "ǣr", "aethele" must find "æþele", POS and text filters AND together, metacharacters are literal, Summary and the POS letter are no longer searched. Pinned by Task 3 proxy tests.
4. **Badge colours drifting from token highlighting, and unknown codes crashing.** A badge's fill must equal `palette.tint(category_color("pos", code))` in both themes; an unknown or blank POS code paints no badge and does not raise. Pinned by `test_badge_fill_matches_token_highlight` and `test_unknown_pos_code_paints_no_badge` (Task 4).
5. **Long and empty lists.** No entries, a filter that hides everything, and 500 entries must all look right: empty label shown/hidden correctly, fade only while rows are hidden below, long Summary and Modern English elide with the full text in a tooltip only when elided, no horizontal scrollbar. Pinned by `test_empty_states_and_fade`, `test_elided_cell_has_tooltip_only_when_elided` (Tasks 4 and 5).

---

## Task 1: Shared helpers — `fold_for_search` and `BottomFade.attach`

**Files:**
- Modify: `oeapp/utils.py` (add `fold_for_search`), `oeapp/ui/dialogs/open_project_list.py` (import it; use shared fade)
- Create: `oeapp/ui/bottom_fade.py`
- Test: `tests/test_utils.py` (or the existing utils test file; add), `tests/test_bottom_fade.py`; existing Open dialog tests must stay green

**Interfaces:**
- Produces: `oeapp.utils.fold_for_search(text: str | None) -> str` (identical behaviour to today's function: `normalize_old_english` then `æ`→`ae`, `þ`→`th`; `None` gives `""`). `oeapp.ui.bottom_fade.BottomFade(ThemedWidgetMixin, QWidget)` with `HEIGHT` constant unchanged and `attach(self, view: QAbstractScrollArea) -> None`. It requires `fade.parentWidget() is view.parentWidget()` (placement uses `view.geometry()`), places the fade over the bottom edge of `view`, and shows it only while `view` is visible and its vertical scrollbar is below its maximum. It updates on scrollbar `valueChanged`/`rangeChanged`, on resize of the view's parent, and on Show/Hide/Resize of the view itself (hiding a view emits no scrollbar signal; the Open picker today calls `_update_fade` from `_update_empty_state` for that reason).
- Consumes: the current `BottomFade`, `_place_fade`, `_update_fade` in `open_project_list.py` (read them first).

- [ ] **Step 0: Commit the paperwork on the new branch** (it is untracked/dirty today): `git add doc/source/architecture/adr_0034_scriptorium_remembered_annotations_dialog.rst doc/source/architecture/index.rst docs/superpowers/plans/2026-12-11-remembered-annotations-dialog.md` (check `git diff doc/source/architecture/index.rst` shows only the ADR 0034 line), message `docs: ADR 0034 and plan for the Remembered Annotations dialogs`. Do not stage anything else.
- [ ] **Step 1: Failing tests.** `test_fold_for_search`: `"ǣr"`→`"aer"`, `"æþele"`→`"aethele"`, `"Ælfric"`→`"aelfric"`, `"ðæt"`→`"thaet"`, `None`→`""`. `test_open_project_list_reexports_fold`: `from oeapp.ui.dialogs.open_project_list import fold_for_search` still works and `is oeapp.utils.fold_for_search`. `test_bottom_fade_attach_shows_only_when_scrollable` (qtbot): a `QListView` with 3 rows → fade hidden; with 200 rows scrolled to top → visible, geometry equals the bottom `HEIGHT` px of the view; scrolled to the bottom → hidden; hiding the view hides the fade and showing it again restores it.
- [ ] **Step 2: Run, see them fail.**
- [ ] **Step 3: Implement.** Move `fold_for_search` to `oeapp/utils.py` (keep its docstring); in `open_project_list.py` replace the definition with `from oeapp.utils import fold_for_search` (keep the name importable). Move `BottomFade` to `oeapp/ui/bottom_fade.py`, add `attach`, delete `_place_fade`/`_update_fade` from `OpenProjectPicker` and call `self.fade.attach(self.view)` (the fade is created with the view's parent); remove the picker's now-redundant calls to `_update_fade`.
- [ ] **Step 4: Run** `tests/test_utils.py tests/test_bottom_fade.py` and every test that mentions `open_project` (`-k open_project`); all pass. Gate G.
- [ ] **Step 5: Commit** `refactor: share fold_for_search and BottomFade`.

## Task 2: Summary without the POS abbreviation; model changes

**Files:**
- Modify: `oeapp/models/remembered_annotation.py`, `oeapp/models/qt/remembered_annotation_table_model.py`
- Test: `tests/test_remembered_annotation_table_model.py` (rewrite the listed tests, add new)

**Interfaces:**
- Produces in `RememberedAnnotation`: `summary` returns the qualifiers of `format_pos` (everything after the first `:`; empty when there is none) then gender then context, space-joined, dropping empty parts. `format_pos` is unchanged.
- Produces in the model module: `POS_SHORT_NAMES: Final[dict[str, str]]` = `{"N": "Noun", "V": "Verb", "A": "Adj", "R": "Pron", "D": "Det", "B": "Adv", "C": "Conj", "E": "Prep", "I": "Interj", "L": "Num"}`; `RememberedAnnotationTableModel.POS_CODE_ROLE = Qt.ItemDataRole.UserRole + 3` returning the stored letter (any column); `DisplayRole` for column 1 returns the short name (empty for blank or unknown code); `ToolTipRole` returns the full text of columns 2 and 4 (Summary, Modern English), else `None`; `SORT_ROLE` for column 1 returns the short name. **`FILTER_ROLE` stays in this task** (the old dialog still calls `setFilterRole(FILTER_ROLE)`); it is deleted in Task 5 with the stock proxy.
- Consumes: nothing from earlier tasks.

- [ ] **Step 1: Rewrite and add tests.** Keep `test_filter_role_folds_old_english` and `test_filter_role_returns_only_that_column` for now (Task 5 deletes them with the role). Update `test_display_role_returns_column_text` (POS cell `"N"` → `"Noun"`) and `test_sort_role_is_plain_text_for_other_columns` (POS sort value `"Noun"`). Replace `test_summary_property_matches_old_dialog_logic` with `test_summary_drops_pos_abbreviation_keeps_qualifiers`: a noun entry with declension strong, gender `f`, number `s`, case `n` has `summary == "strong f nom1"` modulo the real `format_*` outputs — compute the expected string from `format_pos`/`format_gender`/`format_context` in the test (qualifiers only for pos); a bare preposition entry has `summary == ""`; an entry with no POS has `summary == ""`. New: `test_pos_code_role_returns_letter`; `test_unknown_pos_code_displays_empty`; `test_tooltip_role_only_on_summary_and_meaning`; `test_pos_short_names_match_highlight_categories` (keys equal `{c for cat in highlight_categories.POS_CATEGORIES for c in cat.codes}`); `test_models_qt_modules_do_not_import_ui`: AST-parse `remembered_annotation_table_model.py` (and, from Task 3, `remembered_annotation_proxy.py`) and assert no `import`/`from` statement names `oeapp.ui` (a runtime `sys.modules` check is useless: `oeapp.services` already loads `oeapp.ui` transitively).
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement** the `summary` rule as a small private method on `RememberedAnnotation` (e.g. `_pos_qualifiers`), and the model changes above.
- [ ] **Step 4: Run** `tests/test_remembered_annotation_table_model.py tests/test_remembered_annotations.py`. Run `tests/test_remembered_annotations_dialog.py` too: **every dialog test must still pass** (the old dialog and proxy keep working). If one depended on the POS letter or on summary text, fix its fixture, not the behaviour, and say so in the report. Gate G.
- [ ] **Step 5: Commit** `feat(models): short POS names and qualifier-only summary for remembered entries`.

## Task 3: `RememberedAnnotationProxy`

**Files:**
- Create: `oeapp/models/qt/remembered_annotation_proxy.py`
- Test: `tests/test_remembered_annotation_proxy.py`

**Interfaces:**
- Consumes: Task 1 `fold_for_search`; Task 2 model (`SORT_ROLE`, `POS_CODE_ROLE`, `COLUMNS`).
- Produces: `class RememberedAnnotationProxy(QSortFilterProxyModel)` with `set_text(text: str) -> None`, `set_pos(code: str | None) -> None`, `filterAcceptsRow` per ADR D2 (folded substring match on Token, Root, Modern English — columns 0, 3, 4; empty query matches all; POS letter equality; AND), `lessThan` override so a blank POS in column 1 sorts last for ascending and first for descending as Qt reverses, `headerData` that appends `" ▴"` (ascending) or `" ▾"` (descending) to the label of the column the proxy is sorted by and nothing otherwise, `sortRole` set to `SORT_ROLE`, case-insensitive sort. Folded strings of the source rows are cached and rebuilt on source reset. `sort()` emits `headerDataChanged(Qt.Horizontal, 0, 4)` so the glyph repaints.

- [ ] **Step 1: Failing tests** with a model of rows (token, pos, summary, root, meaning): `test_text_filter_matches_token_root_meaning` ("ǣr"-token row found by `aer`; "æþele" by `aethele`; meaning "gift" by `GIF`); `test_text_filter_ignores_summary_and_pos` (a row whose summary is "prep dat" is not found by `prep`, nor by `N`); `test_metacharacters_are_literal` (`(`, `.*`, `[`); `test_pos_filter_and_text_filter_combine`; `test_pos_none_shows_all`; `test_blank_pos_sorts_last_ascending` (rows Noun, blank, Verb → Noun, Verb, blank; descending reverses); `test_pos_sorts_by_short_name` (Adj before Conj before Noun, regardless of stored letters); `test_token_sort_uses_oe_collation` (same expectation as the existing dialog test `test_sort_by_token_uses_oe_collation`, copy its data); `test_header_shows_sort_glyph` (column 0 ascending → `"Token ▴"`; click to descending → `"Token ▾"`; other columns plain); `test_filter_updates_after_source_reload`; `test_sort_emits_header_data_changed` (`qtbot.waitSignal(proxy.headerDataChanged)` around `proxy.sort(...)`).
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement** with a Napoleon docstring contract; keep each method short.
- [ ] **Step 4: Run** the new tests. Gate G.
- [ ] **Step 5: Commit** `feat(models): RememberedAnnotationProxy with folded filter and POS sort`.

## Task 4: `RememberedCellDelegate`

**Files:**
- Create: `oeapp/ui/dialogs/remembered_cell_delegate.py`
- Test: `tests/test_remembered_cell_delegate.py`

**Interfaces:**
- Consumes: Task 2 model roles (`POS_CODE_ROLE`, `ToolTipRole`); `theming.theme()`, `OE_FAMILY`, `Palette.category_color`, `Palette.tint`, `row_hover`, `accent`.
- Produces: `class RememberedCellDelegate(QStyledItemDelegate)` with `ROW_HEIGHT = 38`, `pad_x = 16`, a `set_hover_row(row: int) -> None` (the view calls it; `-1` clears), `paint` per ADR D4 (hover and selected backgrounds by `index.row()`, 3 px accent bar in column 0 for a selected row, 1 px `divider` line under each row except the last, Token/Root Junicode 17 px with `text_primary`/`text_secondary`, POS badge radius 5 with `tint` fill, 2 px underline in the full colour and `text_primary` Inter 11.5 px semibold text, Summary Inter 12 px `muted` with `tnum`, Modern English Inter 13 px `text_secondary`, right-elide for Summary and Modern English), `sizeHint` returns `QSize(0, ROW_HEIGHT)`, and `helpEvent` that shows the tooltip only when the cell's text was elided and otherwise calls `QToolTip.hideText()` and returns `True`. A pure helper Both `badge_rect(option_rect, text_width) -> QRect` and `font_for(column: int) -> QFont` are public, because the tests use them. The selected fill is accent at the same alpha as `ProjectRowDelegate.FILL_ALPHA` (`open_project_list.py`); Summary and Modern English keep the 14 px gap between columns inside their text rect.

- [ ] **Step 1: Failing tests** (qtbot, `QPixmap` render of a small table, both themes via the `theme` fixture used elsewhere): `test_badge_fill_matches_token_highlight` — sample a pixel in the badge's left padding (`badge_rect.left() + 3`, vertical centre; the centre holds text) and compare it with `theming.composite(<pixel sampled outside the badge in the same row>, palette.tint(category_color("pos","N")))`, in dark and light (use `use_theme` and `tests.support.pixels._pixel`); `test_unknown_pos_code_paints_no_badge` — code `"Z"` and `""` paint without raising and the badge area equals the background; `test_selected_row_has_accent_bar_in_first_column_only`; `test_hover_row_paints_all_cells` (set hover row, every column's pixel is `row_hover`); `test_elided_cell_has_tooltip_only_when_elided` (call `helpEvent` with a narrow and a wide column; monkeypatch `QToolTip.showText` and `QToolTip.hideText` and assert which is called and that `helpEvent` returns `True` — offscreen `isVisible()` is unreliable); `test_fonts_by_column` (assert `font_for`: Token and Root Junicode 17 px, POS Inter 11.5 pt semibold via `pointSizeF`, Summary Inter 12, Modern English Inter 13; use `setPointSizeF`, 11.5 cannot be a pixel size); `test_selected_fill_alpha_matches_open_dialog`; `test_last_row_has_no_divider`; `test_theme_switch_repaints_with_new_colours`.
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement**, splitting `paint` into `_paint_background`, `_paint_cell` helpers (each under 60 lines). Read colours and fonts at paint time.
- [ ] **Step 4: Run** the new tests in both themes. Gate G.
- [ ] **Step 5: Commit** `feat(ui): RememberedCellDelegate paints badges, Junicode cells and row states`.

## Task 5: Dialog shell, filter bar, table, footer and QSS

**Files:**
- Modify: `oeapp/ui/dialogs/remembered_annotations_dialog.py` (rebuild `_build`), `oeapp/themes/default.qss` (new "Remembered annotations dialog" block)
- Create: `oeapp/ui/dialogs/remembered_filter_bar.py` (search field + POS control)
- Test: `tests/test_remembered_annotations_dialog.py` (rewrite filter tests, add layout tests), `tests/test_dialog_theme_inheritance.py` (add a `remembered_dialog_built` factory to both `DIALOG_FACTORIES` and `INPUT_DIALOGS`)

**Interfaces:**
- Consumes: Tasks 1 to 4. This task also deletes `FILTER_ROLE`, the stock `QSortFilterProxyModel` setup and the two `FILTER_ROLE` tests, and adds the Return/Enter handler of ADR D5 (a minimal `keyPressEvent`: Return/Enter with the table or search field focused and a row selected calls `_edit_selected`; with none selected it does nothing; never closes the dialog). Task 6 tests and refines it.
- Produces: `RememberedFilterBar(QWidget)` with signals `text_changed(str)` and `pos_changed(object)` (`str | None`), the attribute `search` (the `QLineEdit`, accessible name "Filter remembered annotations", placeholder "Filter by token, root or meaning…", clear button on, leading search icon via `addAction`, 36 px high), and a POS control: a muted `QLabel` "Part of speech:" with `setBuddy` to a `QToolButton` (`variant="sort"`, instant popup, accessible name "Filter by part of speech") showing "<value> ▾", and a `QMenu` of exclusive checkable actions "All" + the ten **full** POS names (from `highlight_categories.POS_CATEGORIES`) each with a colour swatch icon rebuilt on theme change. The dialog keeps the attributes `project_id`, `service`, `source_model`, `proxy` (now `RememberedAnnotationProxy`), `table`, `filter_edit` (alias of `filter_bar.search`), `empty_label`, plus new `filter_bar`, `footer`, `new_button`, `edit_button`, `delete_button`, `close_button`. Object names: dialog `remembered_dialog`, footer `remembered_footer`. Window titles unchanged; in-dialog heading "Remembered annotations"; help line per ADR D1 (global text / project text). Footer per ADR D5: "+ New" `primary`, "Edit…" `secondary`, "Delete" `danger-text`, right "Close" `secondary` and the dialog default; other buttons keep `autoDefault`.

- [ ] **Step 1: Failing tests.** `test_titles_and_heading_by_scope` (both titles; heading text; help-line text differs by scope and the project one reads "All remembered annotations (Project and Global) are applied when you choose Tools → Apply Remembered Annotations."); `test_table_is_frameless_gridless_with_fixed_38px_rows` (`showGrid() is False`, `alternatingRowColors() is False`, vertical header hidden, `verticalHeader().defaultSectionSize() == 38`, horizontal scrollbar policy off); `test_column_widths_and_header_height` (110/70/140/110, header height 34, Modern English stretches); `test_default_sort_is_token_ascending` (header label "Token ▴"); `test_clicking_header_sorts_and_flips_glyph`; `test_pos_menu_lists_all_plus_ten_with_full_names`; `test_pos_menu_filters_and_combines_with_text`; `test_pos_swatches_follow_theme` (switch theme; the menu icons' pixel colours change to the new palette); `test_new_is_primary_edit_secondary_delete_danger_close_default`; `test_empty_states_and_fade` (no entries → "No remembered annotations in this scope." visible, table and fade hidden; filter hides all → "No entries match the filter."; 500 entries → table visible, fade visible until scrolled to the bottom); `test_fonts_set_in_code` (heading 18 semibold, help 12, search 13.5 and 36 px high, header 11 semibold `AllUppercase` letter-spacing 108, all surviving a theme toggle; header `setFixedHeight(34)`); `test_table_view_flags` (`frameShape() == NoFrame`, `minimumSectionSize() == 38`, `ResizeMode.Fixed`, `ScrollPerPixel`, `wordWrap() is False`, columns 0 to 3 `Interactive`); `test_pos_control` (accessible name "Filter by part of speech", buddy is the button, text "Noun ▾" after choosing Noun, enabled with zero entries); `test_help_line_text_global_exact`; `test_footer_padding_and_buttons_minimum_size_clamped`; `test_search_focused_on_open_with_accent_border` (focus + the `:focus` border colour from the palette in both themes); `test_dialog_geometry_is_clamped_to_screen` (the existing test, updated for 920 x 600); `test_return_in_search_field_never_closes_dialog` (a minimal guard for the handler added here); `test_dialog_qss_has_no_font_rules` (every rule in the new block whose selector contains `#remembered_dialog` or `#remembered_footer` has no `font` property); `test_theme_toggle_restyles_dialog` (open the dialog, switch theme, header and badges update, fonts set in code survive). Keep `test_filter_matches_any_column_case_insensitively`, `test_filter_folds_old_english`, `test_filter_with_regex_metacharacters_is_literal` and `test_filter_box_first_in_focus_chain` unchanged (they still pass under the new proxy); add `test_filter_ignores_summary_and_pos_letter` and `test_filter_folds_ae_thorn` (`aer` finds `ǣr`, `aethele` finds `æþele`); delete the two `FILTER_ROLE` model tests.
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement.** Split `_build` into `_build_header`, `_build_filter_bar`, `_build_table` (sets the delegate, hover tracking via `setMouseTracking(True)` and the `entered` signal plus a leave handler that calls `set_hover_row`, fixed header sizes, `BottomFade.attach(self.table)`), `_build_empty_state`, `_build_footer`. Add the QSS block: dialog background `$dialog`; heading and help labels; `QTableView` transparent, no border, no radius; `QHeaderView::section` (height 34, `$toolbar` background, 1 px bottom `$divider`, `$muted` text, no borders); scrollbar rules repeated for this dialog id (copy the Open dialog's); footer frame (`$toolbar`, top `$divider`); footer button radius like `open_footer`. Keep `setSortIndicatorShown(True)` (the header sorts on click only while the indicator is shown) and hide the image in QSS: `QDialog#remembered_dialog QHeaderView::up-arrow, QDialog#remembered_dialog QHeaderView::down-arrow { image: none; width: 0px; }`. Set the header font in code: 11 pt semibold, `setCapitalization(AllUppercase)`, `setLetterSpacing(PercentageSpacing, 108)`, then `set_style_property`.
- [ ] **Step 4: Run** `tests/test_remembered_annotations_dialog.py tests/test_dialog_theme_inheritance.py tests/test_remembered_annotation_table_model.py` and the delegate and proxy tests. No existing test fails (`test_selected_entry_after_reload_is_none` still holds until Task 6 replaces it). Gate G.
- [ ] **Step 5: Render both scopes in both themes** with a scratch script in the session scratchpad (fresh subdirectory, `PYTHONPATH=.`), view the PNGs, and compare with the mockups for spacing, type and colours; fix mismatches before committing. Include: no entries, three entries, 60 entries.
- [ ] **Step 6: Commit** `feat(ui): Scriptorium layout for the Remembered Annotations dialogs`.

## Task 6: Keyboard, selection and actions

**Files:**
- Modify: `oeapp/ui/dialogs/remembered_annotations_dialog.py`
- Test: `tests/test_remembered_annotations_dialog.py`

**Interfaces:**
- Consumes: Task 5 dialog. Produces: `keyPressEvent`/event filter per ADR D5; `_select_entry_by_id(entry_id: int | None) -> None`; `_update_action_state() -> None` (enables Edit/Delete from the current selection); selection policy per ADR D2/D5.

- [ ] **Step 1: Failing tests** (qtbot; reuse the `three` fixture): `test_return_in_search_field_edits_selected` (monkeypatch `_open_editor`; one call); `test_return_with_no_selection_does_nothing` (dialog stays open, `_open_editor` not called); `test_double_click_opens_editor_once`; `test_return_on_focused_footer_button_activates_it` (monkeypatch `QMessageBox.question` and `QInputDialog.getText`; `activateWindow()` then `qtbot.waitUntil` the button has focus; focus Delete → confirmation asked, dialog not closed; focus New → creation flow runs); `test_escape_clears_filter_then_closes` (existing, kept); `test_up_down_in_search_field_moves_selection`; `test_edit_and_delete_disabled_without_selection` and enabled after selecting; `test_filter_hiding_selection_selects_top_visible`; `test_filter_hiding_everything_clears_selection_and_disables_actions`; `test_selection_survives_reload_by_id` (edit an entry via a monkeypatched modal that returns accepted, the same entry is selected and scrolled into view afterwards; the same for a newly created entry); `test_delete_selects_next_row` (and previous when last; none when empty); `test_delete_still_acts_on_clicked_row_when_filtered_and_sorted` (existing, adapted); `test_delete_asks_for_confirmation_and_cancel_keeps_entry`; replace `test_selected_entry_after_reload_is_none` with the by-id tests above and delete it.
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement.** Do not connect `activated`; keep `doubleClicked`. Refine the Return/Enter handler added in Task 5. Handle it in the dialog when the focus widget is the table or the search field; let a focused `QPushButton` handle its own Return. Connect the table's selection model to `_update_action_state`. After `_reload_entries`, re-select by the remembered id. Keep every existing message and failure path in `_create_new`, `_open_editor`, `_delete_selected`.
- [ ] **Step 4: Run** the whole dialog file, `tests/test_runtime_session_freeze.py` (update the guarded-call counts only if a method name or count truly changed; do not widen it), and `tests/test_remembered_annotations.py`. Gate G.
- [ ] **Step 5: Commit** `feat(ui): keyboard and selection rules for the Remembered Annotations dialogs`.

## Task 7: Documentation, help, screenshots, final gate

**Files:**
- Modify: `oeapp/help/topics/remembered-annotations.md`, `doc/source/overview/remembered_annotations.rst`, `doc/screenshot_shotlist.md` (if it lists the shot), any `doc/source/_static/screenshot-*.png` that shows the old dialog; regenerated `oeapp/help/assets/*` and `oeapp/help/macos/AengliscToolkit.help/**`
- Test: `tests/test_help_paths.py` (extend)

- [ ] **Step 1: Extend `tests/test_help_paths.py`** with `test_remembered_topic_documents_new_dialog`: the topic contains "Part of speech", "Filter by token, root or meaning", "Enter", "Esc", "Edit…", the folding sentence (that `aer` finds `ǣr`), and says the filter looks at token, root and Modern English; it does not say the filter searches every column. Add the same checks for the `.rst`. Existing help tests stay green.
- [ ] **Step 2: Update the topic and the overview** to describe: the two window titles, the filter and its folding, the Part of speech menu, sorting by clicking a header, the badge colours matching token highlighting, Summary (qualifiers only), Enter/double-click edit, Delete confirmation, Esc, and the project help line wording.
- [ ] **Step 3: Retake screenshots** if the docs show this dialog (look first; keep existing file names), view each to confirm.
- [ ] **Step 4: Rebuild the help bundle.** First `git diff --stat -- oeapp/help` and note files already modified before this plan (today only the two `full-translation-window.html` files; the `.qch`/`.qhc` are clean). Then `make help-assets` and `.venv/bin/python scripts/build_macos_helpbook.py`; if a tool is missing, stop and report instead of hand-editing generated files. Run `.venv/bin/pytest tests/test_help_paths.py tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py -q` and a Sphinx build (`.venv/bin/python -m sphinx -b html -q doc/source <scratch dir>`); no new warnings.
- [ ] **Step 5: Commit** only files this task changed (compare `git diff --stat` before and after; leave pre-existing generated changes unstaged; never stage `CONTEXT.md`, `.bumpversion.cfg`, `pyproject.toml`, `uv.lock`, `.github/`). Message `docs: Remembered Annotations dialogs`.
- [ ] **Step 6: Full gate.** Gate G on all touched Python; Sphinx clean and ADR 0034 reads Accepted; the suite `.venv/bin/pytest -n 4 --ignore=tests/test_search.py -q` (long; run in the background) and `tests/test_search.py` separately. Expected: no new failures. Report the exact counts.
- [ ] **Step 7: Real-window check.** Open both dialogs in a real (non-offscreen) macOS session if possible, in both themes; if not possible say so explicitly in the report.

## ADR coverage

| ADR decision | Task |
|---|---|
| D1 one class, scope wording, titles, size | 5 |
| D2 proxy, fold, POS sort, selection follows filter | 1, 3, 6 |
| D3 model additions, short names, unknown codes | 2, 4 |
| D4 table, header, delegate, fade, widths, hover, tooltip | 1, 3, 4, 5 |
| D5 search, POS menu, footer, keyboard, selection after change | 5, 6 |
| D6 empty states | 5 |
| D7 colours, QSS, fonts, no monospace | 4, 5 |
| D8 summary rule | 2 |
| D9 behaviour kept/changed, tests rewritten | 2, 3, 5, 6 |
| D9b structure | 5 |
| D10 docs and help | 7 |
