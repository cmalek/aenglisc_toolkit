# Dialog List Proxy Models Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remembered Annotations and Log Viewer dialogs filter as you type and sort by column through a `QSortFilterProxyModel`, with microsecond timestamps in the log display.

**Architecture:** Each dialog shows a `QTableView` over a `QSortFilterProxyModel` over a `QAbstractTableModel`. Remembered Annotations uses a stock proxy with custom item roles for filtering (Old English folded) and sorting (Old English collation as a fixed-width string). Log Viewer uses a small proxy subclass for the level threshold and for timestamp ordering on an integer role. Selection and export map view indexes to source rows.

**Tech Stack:** PySide6 (QSortFilterProxyModel, QAbstractTableModel), pytest + pytest-qt (offscreen), SQLAlchemy ORM (read only), existing `Glossary.sort_key` and `normalize_old_english`.

**Spec:** `doc/source/architecture/adr_0019_dialog_list_proxy_models.rst` (Proposed). Trello card 127 plus merged audit finding B2.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; use `/usr/bin/cd`, never bare `cd`. Never run `git stash`.
- Python floor `>=3.13` (`pyproject.toml`), so `logging.getLevelNamesMapping()` is available.
- Methods and function bodies at most 60 lines; Napoleon docstrings on non-test code, `#:` comments on class attributes and module globals.
- Fat ORM: presentation logic about a `RememberedAnnotation` goes on the model class. Inside ORM classes that define a `list()` classmethod use `builtins.list[T]`, never bare `list[T]`.
- No SQLAlchemy column changes, so no Alembic migration.
- In-app help is mandatory for user-visible behaviour: edit `oeapp/help/topics/*.md`, then `make help-assets` regenerates the tracked `.qch`/`.qhc`/`.qhcp` binaries under `oeapp/help/assets`. Run it once (Task 4).
- Audience is students on small macOS screens: size dialogs from `ScreenFit`; verify at 1280 x 720.
- Qt cannot order Python tuples or timezone-aware `datetime` objects returned from a sort role through a stock proxy (probed, see Task 1). Sort roles return `int` or fixed-width `str`.
- `tests/test_runtime_session_freeze.py` pins `get_runtime_session` call counts per method. Expected result: no change to that file. Any diff there is a stop-and-ask. New files must contain no session lookup calls (the test scans every file under `oeapp/`).
- Qt model classes live in the package `oeapp/models/qt/` (ADR D2a, ruled by the maintainer). `oeapp/models/__init__.py` must NOT import it. Callers import by full path (`from oeapp.models.qt.log_table_model import LogTableModel`); no re-exports. Two comments explaining why (exact text in Task 2 Step 3) go in `oeapp/models/__init__.py` and `oeapp/models/qt/__init__.py`. `TokenTableModel` stays in `oeapp/ui`.
- Quality gate per AGENTS.md: ruff, mypy, `make napoleon-gate` on touched files. Violations that existed before this plan are reported separately, not fixed; new violations are fixed.
- Do not touch `oeapp/ui/token_table_model.py`.

## Review Focus

1. Filter text with regex metacharacters (`(`, `*`, `[`) does not raise and matches literally (Task 3).
2. Editing or deleting an entry while the filter is active and the table is sorted acts on the row the user clicked; a stale selection after reload yields no entry, not a wrong one (Task 3).
3. A filter that matches nothing shows "No entries match the filter." and keeps the filter box visible; clearing it restores the table; the label is right after a delete leaves the proxy empty (Task 3).
4. Log lines in the same second or the same microsecond keep their true newest-first order in UTC and local-time display; naive and unparseable timestamps do not raise (Task 5).
5. Export with a filter active writes exactly the chosen visible rows in display order, including non-contiguous multi-column selections without duplicates (Task 5).

---

### Task 1: Pin the Qt behaviours the ADR relies on

**Files:**
- Create: `tests/test_qt_proxy_assumptions.py`

**Interfaces:**
- Consumes: PySide6 only.
- Produces: passing tests that later tasks rely on. A failing test here means stop and amend the ADR before continuing. This is a test file, not the throwaway script the ADR mentions, so the behaviours stay pinned.

- [ ] **Step 0: Record the baseline** before any change, into the session scratchpad (never `/tmp`): `.venv/bin/pytest -q -rf -p no:cacheprovider 2>&1 | grep '^FAILED' | sort > <scratchpad>/baseline_failed.txt`; `.venv/bin/ruff check oeapp tests | tail -1` and `.venv/bin/mypy oeapp | tail -1` into `<scratchpad>/baseline_lint.txt`. Task 6 compares against these.
- [ ] **Step 1: Write the tests.** A throwaway `QAbstractTableModel` subclass in the test file (rows are lists of strings; a callable supplies a custom role) and a `QSortFilterProxyModel`:
  - `test_scalar_sort_roles_order_rows`: with `setSortRole(UserRole)`, a role returning `ord(c)` (int) sorts `["c","a","b"]` to `["a","b","c"]`, and a role returning `f"{ord(c):07d}"` (str) does the same. In the same file `test_tuple_sort_role_is_not_reliable` documents the probe: a role returning `tuple([ord(c)])` for `["c","a","b"]` does *not* return `["a","b","c"]` (assert `!=`; if Qt ever fixes this, the test failing is the signal to simplify the design).
  - `test_stable_sort_ties`: rows `[("a","x"),("a","y")]` ascending on column 0 give column 1 `["x","y"]`; descending gives the observed literal (probe once, then assert that literal, not "either").
  - `test_filter_role_is_tested_per_column`: `setFilterKeyColumn(-1)`, `setFilterRole(UserRole + 1)` returning the column text lower-cased, `setFilterFixedString("b")`; a row matches when one column contains `"b"`; text spanning two columns (`"ab"` where `a` and `b` are in different columns) does not match.
  - `test_sort_indicator_survives_reset`: `QTableView` with `setSortingEnabled(True)`, `sortByColumn(0, Descending)`, then `beginResetModel/endResetModel`; the header's `sortIndicatorOrder()` is still `DescendingOrder` and proxy rows are still descending.
  - `test_insert_and_remove_rows_keep_selection`: `selectionModel().select(proxy.index(1, 0), ClearAndSelect)`; remember `proxy.mapToSource(...)`'s row; `beginInsertRows` at the end, then `beginRemoveRows` of source row 0; assert the selected proxy index still maps to the same logical row (adjusted by one after the removal).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_qt_proxy_assumptions.py -v`. Expected: all PASS.
- [ ] **Step 3: Commit** `git add tests/test_qt_proxy_assumptions.py && git commit -m "test: pin QSortFilterProxyModel behaviours ADR 0019 relies on"`

---

### Task 2: `RememberedAnnotation.summary` and the table model

**Files:**
- Modify: `oeapp/models/remembered_annotation.py` (add property)
- Modify: `oeapp/models/__init__.py` (comment only, no import)
- Create: `oeapp/models/qt/__init__.py` (comment only)
- Create: `oeapp/models/qt/remembered_annotation_table_model.py`
- Modify: `AGENTS.md` (Project Structure item 1: Qt model classes go in `oeapp.models.qt`, imported by full path)
- Test: `tests/test_remembered_annotation_table_model.py`

**Interfaces:**
- Consumes: `RememberedAnnotation.format_pos/format_gender/format_context(annotation)` from `AnnotationTextualMixin` (`oeapp/mixins.py`; called today as `entry.format_pos(cast("Annotation", entry))`); `normalize_old_english(text: str | None) -> str | None` from `oeapp.utils`; `Glossary().sort_key(root: str, pos: str) -> tuple[int, ...]` from `oeapp.services.glossary` (`Glossary` has no `__init__`; an empty `pos` is fine).
- Produces:
  - `RememberedAnnotation.summary -> str` (property): the space-joined non-empty parts of `format_pos`, `format_gender`, `format_context`, exactly as `_reload_entries` builds it today.
  - `@dataclass(frozen=True) class RememberedRow: id: int; token_text: str; pos: str; summary: str; root: str; meaning: str`.
  - `class RememberedAnnotationTableModel(QAbstractTableModel)` with `COLUMNS: Final[list[str]] = ["Token", "POS", "Summary", "Root", "Modern English"]`, `ENTRY_ID_ROLE = Qt.ItemDataRole.UserRole`, `FILTER_ROLE = Qt.ItemDataRole.UserRole + 1`, `SORT_ROLE = Qt.ItemDataRole.UserRole + 2`, `reload(self, entries: Sequence[RememberedAnnotation]) -> None`, `reload_rows(self, rows: Sequence[RememberedRow]) -> None` (the one place that does `beginResetModel/endResetModel`), `row_id(self, source_row: int) -> int | None`.
  - `SORT_ROLE` returns, for columns 0 and 3, `"".join(f"{n:07d}" for n in Glossary().sort_key(text, ""))` (fixed width 7 covers the `999` escape and any `ord`), and the plain text for the other columns.

- [ ] **Step 1: Write failing tests** in `tests/test_remembered_annotation_table_model.py` (use `reload_rows` with `RememberedRow` values, no database, except the property test which uses `db_session` as `tests/test_remembered_annotations.py` does):
  - `test_display_role_returns_column_text` for all five columns.
  - `test_entry_id_role_returns_id_on_every_column`.
  - `test_filter_role_folds_old_english`: token `"ġiefu"` → `"giefu"`; `"ðæt"` → `"þæt"`; `"gōd"` → `"god"`.
  - `test_filter_role_returns_only_that_column`.
  - `test_sort_role_orders_like_glossary_collation`: for tokens `["þæt", "æfter", "tō", "ġiefu", "bēon"]` plus a `ġe`-less control, sorting the model's column-0 `SORT_ROLE` strings equals `sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))`.
  - `test_sort_role_is_plain_text_for_other_columns`.
  - `test_reload_rows_resets_once`: connect `modelReset`; fires exactly once per call.
  - `test_summary_property_matches_old_dialog_logic`: with a saved entry, `entry.summary == " ".join(p for p in (entry.format_pos(e), entry.format_gender(e), entry.format_context(e)) if p)` where `e = cast("Annotation", entry)`.
  - `test_importing_oeapp_models_does_not_import_the_qt_submodule`: run `[sys.executable, "-I", "-c", "import sys, oeapp.models; print('oeapp.models.qt' in sys.modules)"]` with `subprocess.run(..., capture_output=True, text=True, cwd=<repo root>)` and assert stdout is `False`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_remembered_annotation_table_model.py -v`. Expected: FAIL (module and property missing).
- [ ] **Step 3: Implement** the property and the model per the Interfaces block. `FILTER_ROLE` returns `normalize_old_english(text) or ""` for the requested column only. Keep one module-level `Glossary()` instance with a `#:` comment. Create the package and place both comments (these say *why*, and the reason is not "avoids loading PySide6", which is false: `oeapp.utils` already loads QtCore/QtGui/QtSvg):
  - In `oeapp/models/qt/__init__.py`, a module comment: `# Qt view-adapter models (QAbstractTableModel, QSortFilterProxyModel).` / `# Deliberately NOT imported by oeapp.models.__init__: that package is the ORM namespace` / `# (mapped classes registered on Base, imported by Alembic), these classes are not mapped,` / `# and they import ORM classes, so importing them from oeapp.models would be circular.` / `# Import by full path, e.g. from oeapp.models.qt.log_table_model import LogTableModel.` Keep `__all__ = []` out; the file has no imports.
  - In `oeapp/models/__init__.py`, directly above `__all__`: `# Do not import oeapp.models.qt here. This package is the ORM namespace (mapped classes,` / `# imported by Alembic); the Qt table/proxy models in oeapp.models.qt are not mapped and import` / `# ORM classes from here, so re-exporting them would be circular. Import them by full path.`
  - Update `AGENTS.md` Project Structure item 1 to say Qt model-like subclasses go in `oeapp.models.qt` and are imported by full path.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Quality gate** `.venv/bin/ruff check` and `.venv/bin/mypy` on `oeapp/models/qt`, `oeapp/models/__init__.py` and `oeapp/models/remembered_annotation.py`.
- [ ] **Step 6: Commit** `git add oeapp tests AGENTS.md && git commit -m "feat: oeapp.models.qt package, table model and summary property for remembered annotations"`

---

### Task 3: Convert `RememberedAnnotationsDialog` to table view + proxy, with help

**Files:**
- Modify: `oeapp/ui/dialogs/remembered_annotations_dialog.py`
- Test: `tests/test_remembered_annotations_dialog.py` (new)

**Interfaces:**
- Consumes: Task 2's `RememberedAnnotationTableModel` (`from oeapp.models.qt.remembered_annotation_table_model import RememberedAnnotationTableModel`) and its three roles; `ScreenFit.for_widget(widget).default_geometry(width: int, height: int) -> QRect`; `normalize_old_english`.
- Produces on `RememberedAnnotationsDialog`: attributes `filter_edit: QLineEdit`, `proxy: QSortFilterProxyModel`, `source_model: RememberedAnnotationTableModel`, `table: QTableView`, `empty_label: QLabel`, method `_update_empty_state(self) -> None`; unchanged method names `_reload_entries`, `_selected_entry`, `_edit_selected`, `_delete_selected`, `_create_new`, `_open_editor`.

- [ ] **Step 1: Write failing tests** in `tests/test_remembered_annotations_dialog.py` (create three entries through `RememberedAnnotationService().save_entry(token_text=..., project_id=None, field_data={...})` as `tests/test_remembered_annotations.py` does; fixtures `qtbot`, `db_session`; call `dialog.show()` and `qtbot.waitExposed(dialog)` where focus or geometry is asserted):
  - `test_filter_matches_any_column_case_insensitively`: `"GIEFU"` and `"giefu"` both leave only the `ġiefu` row; a lower-case query matches an upper-case stored column text.
  - `test_filter_folds_old_english`: `"gōd"` matches an entry spelled `god` (macron dropped, ADR D4).
  - `test_filter_with_regex_metacharacters_is_literal`: `"("`, `"*"`, `"["` raise nothing and show zero rows.
  - `test_empty_states`: no entries → label `"No remembered annotations in this scope."`, table hidden; entries plus a non-matching filter → `"No entries match the filter."`, table hidden, `filter_edit.isVisible()`; clearing restores the table; and after deleting the only matching entry the label switches to the no-entries text when none remain.
  - `test_sort_by_token_uses_oe_collation`: clicking the Token header orders rows as `sorted(tokens, key=lambda t: Glossary().sort_key(t, ""))`; a second click reverses it.
  - `test_selected_entry_maps_through_proxy`: three entries, filter shows two, descending sort, select proxy row 0; `_selected_entry().token_text` is that row's token.
  - `test_delete_selected_acts_on_clicked_row_when_filtered_and_sorted`: same setup; `monkeypatch` `QMessageBox.question` → `StandardButton.Yes`; exactly the clicked entry is deleted and the other two remain.
  - `test_selected_entry_after_reload_is_none`: select a row, call `_reload_entries`, `_selected_entry()` is `None` (no stale or wrong entry).
  - `test_edit_while_filtered_keeps_filter_and_sort`: monkeypatch `AnnotationModal.exec` to change the entry and return truthy; afterwards `filter_edit.text()` and the header sort order are unchanged and the proxy shows only matching rows.
  - `test_escape_clears_filter_then_closes`: with text in `filter_edit`, `QTest.keyClick(dialog, Qt.Key_Escape)` clears it and `dialog.isVisible()`; a second Escape leaves `dialog.result() == QDialog.Rejected` and `not dialog.isVisible()`.
  - `test_filter_box_first_in_focus_chain`: after `show()` and `activateWindow()`, `qtbot.waitUntil(lambda: dialog.focusWidget() is dialog.filter_edit)`; `filter_edit.accessibleName() == "Filter remembered annotations"`.
  - `test_dialog_geometry_is_clamped_to_screen`: patch `ScreenFit.for_widget` to return a `ScreenFit(QRect(0, 0, 600, 400))`; after `show()`, `dialog.width() <= int(600 * 0.9)` and `dialog.height() <= int(400 * 0.9)`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_remembered_annotations_dialog.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** in `remembered_annotations_dialog.py`: replace `QTableWidget` with `QTableView` over `source_model` and `proxy` (`setFilterKeyColumn(-1)`, `setFilterRole(FILTER_ROLE)`, `setSortRole(SORT_ROLE)`, `setFilterCaseSensitivity(CaseInsensitive)`, `setSortCaseSensitivity(CaseInsensitive)`); `table.setSortingEnabled(True)` then `sortByColumn(0, Ascending)`. `filter_edit`: `QLineEdit`, `setClearButtonEnabled(True)`, placeholder `"Filter entries..."`, accessible name `"Filter remembered annotations"`, above the table, focus set in `showEvent`; its `textChanged` folds the query once (`normalize_old_english(text) or ""`), calls `proxy.setFilterFixedString`, then `_update_empty_state()`. The dialog's `keyPressEvent` clears `filter_edit` on Esc when it is non-empty and otherwise defers to `QDialog`. `_reload_entries` calls `source_model.reload(RememberedAnnotation.list_for_scope(self.project_id, session=get_runtime_session()))` (still exactly one `get_runtime_session` call) and then `_update_empty_state()`; `_update_empty_state` compares `source_model.rowCount()` with `proxy.rowCount()`, sets the label text (`"No remembered annotations in this scope."` or `"No entries match the filter."`), shows the label when `proxy.rowCount() == 0`, and hides the table only when `source_model.rowCount() == 0`. `_selected_entry` maps `table.currentIndex()` through `proxy.mapToSource`, returns `None` when the index is invalid, reads `source_model.row_id(row)`, and calls `RememberedAnnotation.get(entry_id, session=get_runtime_session())`. First-show geometry: `ScreenFit.for_widget(self).default_geometry(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)` applied once in `showEvent`. Remove the `QTableWidget`/`QTableWidgetItem` imports and the `item.setData(1, ...)` code.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_remembered_annotations_dialog.py tests/test_remembered_annotations.py tests/test_runtime_session_freeze.py -v`. Expected: PASS with no change to `tests/test_runtime_session_freeze.py`.
- [ ] **Step 5: Quality gate** ruff, mypy on the dialog file; `make napoleon-gate` and report any new violation in touched files.
- [ ] **Step 6: Run the app** with `AENGLISC_TOOLKIT_DB_PATH` set to a temp database; open the dialog, type in the filter, click headers, press Esc. Record what you saw.
- [ ] **Step 7: Commit** `git add oeapp tests && git commit -m "feat: filter and sort remembered annotations through a proxy model"`

---

### Task 4: Help for both dialogs

**Files:**
- Modify: `oeapp/help/topics/remembered-annotations.md`
- Modify: `oeapp/help/topics/troubleshooting.md`
- Modify (regenerated, tracked binaries): the `.qch`, `.qhc`, `.qhcp` files that `make help-assets` rewrites

**Interfaces:**
- Consumes: the behaviour of Tasks 3 and 5 (written as it will behave; this task may be done after Task 5 if the executor prefers).
- Produces: help text only.

- [ ] **Step 1: Add a section** "Finding an entry" to `remembered-annotations.md`, after "Scopes": the filter box narrows entries as you type and matches every column; capitalization, the dots on `ġ`/`ċ`, hyphens and length marks are ignored here, so `gōd` and `god` both show (looser than the matching rules above); click a header to sort; Esc clears the filter and a second Esc closes the dialog.
- [ ] **Step 2: Add a "Log Viewer" section** to `troubleshooting.md`: filter by text and minimum level; newest entries first; timestamps show microseconds.
- [ ] **Step 3: Run** `make help-assets` once. Expected: rebuild succeeds; `git status` lists the regenerated tracked binaries alongside the two markdown files.
- [ ] **Step 4: Run** `.venv/bin/pytest tests -k help -q`. Expected: PASS.
- [ ] **Step 5: Commit** everything from Steps 1 to 3 in one commit: `git add oeapp/help && git commit -m "docs: help for filtering remembered annotations and the log viewer"`

---

### Task 5: Log viewer on a proxy (model, proxy, dialog, export), one commit

Merged into one task because removing the model's own filtering breaks the dialog and its tests until the dialog uses the proxy; the commit must be green.

**Files:**
- Create: `oeapp/models/qt/log_table_model.py` (`LogTableModel` moved out of `log_viewer.py`, plus new `LogFilterProxy`)
- Modify: `oeapp/ui/dialogs/log_viewer.py` (delete the moved model; import `LogTableModel`, `LogFilterProxy` from `oeapp.models.qt.log_table_model`; `LogViewerDialog` changes)
- Modify: `tests/test_log_viewer.py` (import `LogTableModel` from its new module; no re-export is left in `log_viewer.py`)

**Interfaces:**
- Consumes: `logging.getLevelNamesMapping() -> dict[str, int]`; `ScreenFit.for_widget(widget).default_geometry(width, height)`.
- Produces:
  - `LogTableModel.TIMESTAMP_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S.%f"`; `LogTableModel.SORT_ROLE = Qt.ItemDataRole.UserRole`. Rows are chronological (file order) in a single list `_logs` (`_all_logs` and `_apply_filters` are removed). `set_logs(logs)`, `add_logs(logs)` (one `beginInsertRows` per call; `beginRemoveRows` for the oldest rows beyond `_max_lines`), `get_log_at(source_row: int) -> dict[str, Any]`, `format_message`, `set_display_local_time` unchanged. `LEVEL_MAP`, `set_filter_text`, `set_filter_level`, `_filter_text`, `_filter_level` and the now unused `LogLevel` Literal are removed. `data(index, SORT_ROLE)` for column 0 returns an `int`: microseconds since the epoch in UTC (naive timestamps are read as UTC; an unparseable or missing timestamp returns `-1`); other columns return the display text.
  - `class LogFilterProxy(QSortFilterProxyModel)`: `set_filter(text: str, level: str) -> None` (stores both, calls `invalidateFilter()` once); `filterAcceptsRow` (level rank from `logging.getLevelNamesMapping()`, unknown level strings rank `0`; then case-insensitive substring of `format_message`); `lessThan(left, right) -> bool` for column 0 compares `left.data(SORT_ROLE)` and `right.data(SORT_ROLE)` as ints and, when equal, compares source rows so a descending sort shows the later source row first; other columns use the default comparison on `DisplayRole` (no `setSortRole`).
  - `LogViewerDialog`: `proxy: LogFilterProxy`; `model` is still the `LogTableModel`; `on_filter_changed` calls `proxy.set_filter(self.search_input.text(), self.level_combo.currentText())` once.

- [ ] **Step 1: Update the tests first** in `tests/test_log_viewer.py`: change reads of `dialog.model.rowCount()` and `dialog.model.data(dialog.model.index(0, 2))` to `dialog.proxy`; move the filtering asserts of `test_log_table_model` onto a `LogFilterProxy` wrapped around the model; add:
  - `test_timestamp_display_has_microseconds`: `2026-11-29T19:52:53.327359Z` and `...498824Z` display as `2026-11-29 19:52:53.327359` and `... 53.498824`, in UTC and in local-time mode.
  - `test_same_second_lines_sort_newest_first`: three lines with one second and different microseconds, proxy sorted descending on column 0, order is by microsecond descending; two lines with an identical timestamp show the later source row first.
  - `test_naive_and_unparseable_timestamps_do_not_raise`: a naive timestamp, `"not a date"` and a missing `timestamp` key sort without error; the unparseable ones sort as oldest.
  - `test_local_time_toggle_does_not_reorder_rows`.
  - `test_level_threshold_uses_standard_names`: level `"WARNING"` hides `info` and shows `warning` and `error`; `"WARN"` behaves like `"WARNING"`; a line with level `"bogus"` is hidden at `"INFO"`.
  - `test_add_logs_trims_oldest_rows_and_emits_remove`: with `_max_lines = 3`, adding five lines leaves the last three and emits `rowsRemoved`.
  - `test_add_logs_appends_without_reset`: `modelReset` does not fire from `add_logs`.
  - `test_default_sort_is_newest_first` and `test_live_update_keeps_selection` (select a row, `update_logs()` with one new line, the selected message is unchanged).
  - `test_export_with_filter_writes_only_visible_rows_in_display_order`: filter plus level, accept `QFileDialog.getSaveFileName` via `monkeypatch`, no selection; the file holds exactly the visible lines, newest first.
  - `test_export_selected_rows_non_contiguous_multi_column`: select columns 0 to 2 of two non-adjacent visible rows; the file has exactly those two lines, once each, in display order.
  - `test_dialog_geometry_clamped_and_timestamp_column_fits`: patch `ScreenFit.for_widget` to a 600 x 400 rect; after `show()` the dialog is at most `int(600 * 0.9)` wide; `columnWidth(0) >= fontMetrics().horizontalAdvance("2026-11-29 19:52:53.327359") + 16`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_log_viewer.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the model and proxy per the Interfaces block (move `LogTableModel` into `oeapp/models/qt/log_table_model.py` in this step, then change it), then the dialog: `LogViewerDialog.build` sets `self.proxy = LogFilterProxy(self)`, `self.proxy.setSourceModel(self.model)`, `self.table_view.setModel(self.proxy)`, `setSortingEnabled(True)`, `sortByColumn(0, Qt.DescendingOrder)`, initial `proxy.set_filter("", "INFO")`, and a Timestamp column width from `fontMetrics().horizontalAdvance` of the full microsecond format plus padding. `on_export_clicked` maps selected proxy rows with `self.proxy.mapToSource(index).row()`, de-duplicated and ordered by `index.row()` (display order); with no selection it iterates `range(self.proxy.rowCount())` and maps each. The hard-coded level combo entries stay. Replace `self.resize(800, 600)` with the `ScreenFit.for_widget(self).default_geometry(800, 600)` clamp applied once in `showEvent`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_log_viewer.py tests/test_runtime_session_freeze.py -v`. Expected: PASS, no change to the freeze test.
- [ ] **Step 5: Quality gate** ruff, mypy, `make napoleon-gate`; report pre-existing violations in `log_viewer.py` separately.
- [ ] **Step 6: Run the app** against a temp data path, open the Log Viewer with live logging on, type filters, change level, export with a filter. Record what you saw.
- [ ] **Step 7: Commit** `git add oeapp tests && git commit -m "feat: log viewer filters and sorts through the proxy; microsecond timestamps; export maps to source rows"`

---

### Task 6: Final verification

**Files:** none.

- [ ] **Step 1: Run** `.venv/bin/pytest -q -rf -p no:cacheprovider 2>&1 | grep '^FAILED' | sort` and diff it against `<scratchpad>/baseline_failed.txt`. Expected: identical (zero new failures; a baseline failure is reported, not fixed).
- [ ] **Step 2: Run** `.venv/bin/ruff check oeapp tests | tail -1` and `.venv/bin/mypy oeapp | tail -1`; error counts do not exceed `<scratchpad>/baseline_lint.txt`.
- [ ] **Step 3: Run** `graphify update .`.
- [ ] **Step 4: Run the three new test files twice, plus once in parallel:** `.venv/bin/pytest tests/test_log_viewer.py tests/test_remembered_annotations_dialog.py tests/test_remembered_annotation_table_model.py tests/test_qt_proxy_assumptions.py -q` (twice) and `... -p xdist -n 2 -q`, to catch order dependence.
- [ ] **Step 5: Report** against the ADR: each decision D1 to D9 and the test that covers it; what was deferred (other dialogs' follow-up cards, shared widget, selection restore after reload).
