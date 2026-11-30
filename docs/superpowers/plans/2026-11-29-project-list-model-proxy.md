# Project List Model and Proxy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Open Project and Delete Project dialogs filter (Old English folded) and sort through a `QSortFilterProxyModel`, act only on the row the user can see selected, and `load_projects_into_table` / `filter_projects_table` are gone.

**Architecture:** A `ProjectTableModel` (row snapshots, custom filter and sort roles) sits behind a stock proxy inside one shared `ProjectListPanel` widget (filter box, empty-state label, `QTableView`). The panel owns the selection policy. Both dialogs compose the panel and stay thin wrappers around a plain `QDialog`.

**Tech Stack:** PySide6 (`QAbstractTableModel`, `QSortFilterProxyModel`, `QTableView`), pytest + pytest-qt (offscreen), SQLAlchemy ORM (read only), existing `normalize_old_english` and `ScreenFit`.

**Spec:** `doc/source/architecture/adr_0021_project_list_model_and_proxy.rst` (Accepted 2026-11-29; rulings D1, D3, D4, D5 settled). Trello card 179. Follows ADR 0019 and its reference code in `oeapp/ui/dialogs/remembered_annotations_dialog.py`, `oeapp/models/qt/remembered_annotation_table_model.py` and `tests/test_remembered_annotations_dialog.py` (test style).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; use `/usr/bin/cd`, never bare `cd`. A `/usr/bin/cd` inside a Bash call does not change the shell's directory, so run every command from the repo root with repo-relative paths. Never run `git stash`.
- Before Task 1, run the AGENTS.md tooling preflight and report tool names plus one line per result (`graphify query`, a code-index call if the server is up, `context7` only if a library question arises).
- `make napoleon-gate` needs the venv: `source .venv/bin/activate && make napoleon-gate`.
- Python floor `>=3.13`.
- Methods and function bodies at most 60 lines (split `__init__` into `_build_filter` and `_build_table`); Napoleon docstrings on non-test code; `#:` comments on class attributes, instance attributes set in `__init__`, and module globals.
- New test files start with a `# ruff: noqa: ...` header listing only the codes the file actually uses (typically `S101, PLR2004`; add `ARG001`/`ARG005` only if triggered). An unused code is a new RUF100 finding (ruling during Task 1 review). `pyproject.toml` excludes `tests` from a plain `ruff check oeapp tests`, so name new test files explicitly.
- Qt model classes live in `oeapp/models/qt/` and are imported by full path; do NOT import them from `oeapp/models/__init__.py` (ADR 0019 D2a). The panel is UI and lives in `oeapp/ui/dialogs/`.
- No SQLAlchemy column changes, so no Alembic migration.
- `tests/test_runtime_session_freeze.py` requires the scanned lookups to equal `ALLOWLIST` exactly, keyed by file path. Keep that test green at the end of every task: the new panel file adds a key in Task 3, and the whole `oeapp/ui/dialogs/utils.py` key is removed in Task 5.
- `DateTimeTableWidgetItem` stays in `oeapp/ui/dialogs/utils.py` (`backups_view.py` and `restore.py` use it).
- In-app help is mandatory for user-visible behaviour (Task 6).
- Audience is students on small macOS screens; check the dialogs at 1280 x 720 (Task 7 has the recipe).
- Fat ORM: no query logic outside `Project`; use the existing `Project.list` and `Project.get`.
- Quality gate per AGENTS.md on touched Python files: ruff, mypy, `make napoleon-gate`. Violations that existed before this plan are reported separately, not fixed; new ones are fixed. Compare per touched file, not by `tail -1`.
- After code changes run `graphify update .`; do not commit the resulting `graphify-out/` changes unless asked (the tree already has uncommitted ones).
- In tests that reach `app_context.show_message`, `show_warning` or `show_information`, remember `mock_main_window.app_context` is a real `AppContext` that routes to `main_window.messages.*` (a `MagicMock`); assert on `mock_main_window.messages.show_warning.assert_called_once_with("<text>", "Warning")`, or replace the `app_context` method with a `MagicMock`. `mock_main_window.setWindowTitle` and `.load_project` are `MagicMock`s too, so assert on calls, not on `windowTitle()`.
- Filter folding uses `normalize_old_english(text) or ""` on both the typed query and the model's filter role (ADR D4).
- Display date format is unchanged: `"%b %d, %Y %I:%M %p"`. Times stay naive UTC, unlabeled.

## Review Focus

1. Type a filter that hides the selected project, then press OK or Delete. Open acts only on a visible row (the top match, if any) or on nothing; Delete acts on nothing. Neither ever acts on the hidden row (Tasks 3, 4, 5).
2. Press Enter after typing a name in Open: opens that top match exactly once; with nothing selected Enter does nothing. In Delete, typing selects nothing and the delete buttons stay disabled (Tasks 3, 4, 5).
3. A filter with regex metacharacters (`(`, `*`, `[`) or only spaces does not raise; whitespace-only shows every project and selects nothing (Task 3).
4. Tab into the table, or Ctrl+click the selected row, leaves OK / Delete disabled because nothing is highlighted (Task 3).
5. Empty database and no-match filter each show their own message with no modal popup, and the filter box stays usable (Task 3).

---

### Task 1: Pin the Qt selection and Esc behaviours the ADR relies on

**Files:**
- Create: `tests/test_qt_selection_assumptions.py`

**Interfaces:**
- Consumes: PySide6 only. A throwaway `QAbstractTableModel` subclass in the test file (rows of strings; one column; custom role `UserRole` returning the lower-cased text) and a stock `QSortFilterProxyModel` with `setFilterRole(UserRole)`, `setFilterKeyColumn(0)`.
- Produces: passing tests that pin the Qt facts in ADR 0021's Context on a stock proxy. A failing test means stop and amend the ADR before Task 3. The real-panel probes the ADR's D9 asks for run in Task 3 Step 5b. `tests/test_qt_proxy_assumptions.py` already pins tie order, tuple sort roles and sort-indicator survival; do not repeat those.

- [ ] **Step 0: Record the baseline** before any change, into the session scratchpad (never `/tmp`): `.venv/bin/pytest -q -rf -p no:cacheprovider 2>&1 | grep '^FAILED' | sort > <scratchpad>/baseline_failed.txt`; `.venv/bin/ruff check oeapp 2>&1 | grep -v fixable | tail -3 > <scratchpad>/baseline_ruff.txt`; `.venv/bin/mypy oeapp 2>&1 | tail -1 > <scratchpad>/baseline_mypy.txt` (known: "Found 16 errors in 4 files"); `source .venv/bin/activate && make napoleon-gate 2>&1 | sort > <scratchpad>/baseline_napoleon.txt` (known to exit 1 on master with 18 violations in `alembic/versions/7cd945e38aff_*.py` and `services/migration.py`; unrelated). Task 7 compares against these.
- [ ] **Step 1: Write the tests** (a shown `QTableView` with `SelectRows`, `SingleSelection`, rows `Alpha, Beta, Gamma, Delta, Eps`, proxy filtering on `FixedString`):
  - `test_filter_moves_selection_to_neighbour`: select `Beta`, `setFilterFixedString("alpha")`; `selectedRows()` has one row and it maps to `Alpha`.
  - `test_filter_hiding_every_row_clears_current`: select `Beta`, filter `"zzz"`; `currentIndex().isValid()` is `False` and `selectedRows()` is empty.
  - `test_tab_focus_gives_current_without_selection`: `selectionModel().clearSelection()`, then `selectionModel().setCurrentIndex(proxy.index(0, 0), QItemSelectionModel.NoUpdate)`; `currentIndex().isValid()` is `True` and `selectedRows()` is empty.
  - `test_ctrl_click_deselect_emits_selection_changed_only`: select a row, connect spies to `selectionChanged` and `currentChanged`, then `selectionModel().select(idx, Deselect | Rows)`; `selectionChanged` fired once, `currentChanged` did not, `currentIndex().isValid()` is still `True`, `selectedRows()` is empty.
  - `test_reset_leaves_current_invalid_without_current_changed`: select a row, spy on `currentChanged`, `beginResetModel/endResetModel` on the source; `currentIndex().isValid()` is `False` and the spy count is 0.
  - `test_escape_reaches_parent_key_handler_from_table_and_box`: a `QWidget` subclass records `keyPressEvent` calls and holds a `QLineEdit` and the table in a layout; after `show()`, `QTest.keyClick(table, Qt.Key.Key_Escape)` records one Esc on the parent; `QTest.keyClick(line_edit, Qt.Key.Key_Escape)` also records one (the line edit ignores Esc).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_qt_selection_assumptions.py -v`. Expected: all PASS (characterization tests have no red step).
- [ ] **Step 3: Commit** `git add tests/test_qt_selection_assumptions.py && git commit -m "test: pin Qt selection-after-filter and Esc behaviours ADR 0021 relies on"`

---

### Task 2: `ProjectTableModel`

**Files:**
- Create: `oeapp/models/qt/project_table_model.py`
- Create: `tests/test_project_table_model.py`

**Interfaces:**
- Consumes: `oeapp.utils.normalize_old_english`, `oeapp.models.project.Project` (type only).
- Produces (used by Task 3):
  - `@dataclass(frozen=True) class ProjectRow: id: int; name: str; updated_at: datetime; created_at: datetime`, with `values() -> tuple[str, str, str]` returning the three display strings.
  - `class ProjectTableModel(QAbstractTableModel)` with `COLUMNS: Final[list[str]] = ["Project Name", "Last Modified", "Created"]`, `DATE_FORMAT: Final[str] = "%b %d, %Y %I:%M %p"`, `ENTRY_ID_ROLE = Qt.ItemDataRole.UserRole`, `FILTER_ROLE = UserRole + 1`, `SORT_ROLE = UserRole + 2`; `reload(projects: Sequence[Project]) -> None`; `reload_rows(rows: Sequence[ProjectRow]) -> None` (one `beginResetModel`/`endResetModel`); `row_id(source_row: int) -> int | None`; standard `rowCount`, `columnCount`, `headerData`, `data`.
  - Role values: `DisplayRole` is the name or the formatted date; `ENTRY_ID_ROLE` is the id for any column; `FILTER_ROLE` is `normalize_old_english(name) or ""` (only column 0 is filtered); `SORT_ROLE` is the name for column 0 and an `int` of microseconds since the epoch in UTC for columns 1 and 2, where a naive datetime is read as UTC and an aware one is converted.

- [ ] **Step 1: Write the failing tests** in `tests/test_project_table_model.py` (helper `_row(**kw) -> ProjectRow`, `_model(*rows)`):
  - `test_headers_and_counts`: three columns named per `COLUMNS`; `rowCount()` is 0 on an empty model and with a valid parent; `columnCount()` is 3.
  - `test_display_roles`: name `"Beowulf"`, `updated_at=datetime(2026, 1, 2, 15, 4)` shows `"Jan 02, 2026 03:04 PM"` in column 1; `created_at` likewise in column 2.
  - `test_entry_id_role_on_every_column`: id 7 for columns 0, 1, 2.
  - `test_filter_role_folds_old_english`: `"Ġiefu"` gives `"giefu"`; `"Gōd"` gives `"god"`; `"Old-English"` gives `"oldenglish"`.
  - `test_sort_role_name_and_dates`: column 0 returns the name unchanged; two rows one microsecond apart give integers differing by exactly 1; an aware `datetime(..., tzinfo=UTC)` and the same naive wall time give equal integers; the value is an `int`.
  - `test_row_id_bounds`: valid row returns its id; `-1` and `len(rows)` return `None`.
  - `test_reload_builds_rows_from_orm`: with `db_session` and `create_test_project`, `reload(Project.list(session=db_session))` yields the same names and ids; `reload_rows([])` empties the model and emits `modelReset` once (spy).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_project_table_model.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `ProjectRow` and `ProjectTableModel` in `oeapp/models/qt/project_table_model.py`, mirroring `remembered_annotation_table_model.py` (frozen dataclass, `reload` maps ORM to rows then calls `reload_rows`, `data` dispatches on role). Epoch microseconds: `(aware - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)`, so the result is an exact `int`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_project_table_model.py -v`. Expected: PASS. Then `.venv/bin/ruff check oeapp/models/qt/project_table_model.py tests/test_project_table_model.py` and `.venv/bin/mypy oeapp/models/qt/project_table_model.py`.
- [ ] **Step 5: Commit** `git add oeapp/models/qt/project_table_model.py tests/test_project_table_model.py && git commit -m "feat: ProjectTableModel with filter and sort roles (ADR 0021 D2)"`

---

### Task 3: `ProjectListPanel`

**Files:**
- Create: `oeapp/ui/dialogs/project_list_panel.py`
- Create: `tests/test_project_list_panel.py`
- Modify: `tests/test_runtime_session_freeze.py` (add one allowlist key)

**Interfaces:**
- Consumes: `ProjectTableModel` and its role constants (Task 2); `Project.list(session=...)`; `get_runtime_session`; `normalize_old_english`.
- Produces (used by Tasks 4 and 5):
  - `class ProjectListPanel(QWidget)` with `__init__(self, empty_text: str, *, select_first_match: bool, parent: QWidget | None = None)`, split into `_build_filter()` and `_build_table()`.
  - Class constant `NO_MATCH_TEXT: Final[str] = "No projects match the filter."`.
  - Public attributes: `filter_edit: QLineEdit`, `empty_label: QLabel` (above the table), `source_model: ProjectTableModel`, `proxy: QSortFilterProxyModel`, `table: QTableView`.
  - `selection_changed = Signal()`.
  - Methods: `reload() -> None`; `selected_project_id() -> int | None`; `focus_filter() -> None`; `visible_count() -> int` (proxy row count); `keyPressEvent(self, event: QKeyEvent) -> None`.
  - Filter edit: clear button, placeholder `"Search projects..."`, accessible name `"Filter projects"`. Table: `SelectRows`, `SingleSelection`, alternating colours, no edit triggers, vertical header hidden, column 0 stretches, columns 1 and 2 resize to contents, sorting enabled with initial `sortByColumn(1, Qt.SortOrder.DescendingOrder)`. Proxy: `setFilterKeyColumn(0)`, `setFilterRole(FILTER_ROLE)`, `setSortRole(SORT_ROLE)`, case-insensitive filter and sort. Tab order: filter box then table.
  - `selected_project_id()` reads `table.selectionModel().selectedRows()`, maps `[0]` through `proxy.mapToSource`, returns `source_model.row_id(row)`. It never reads `currentIndex()`.
  - `_on_filter_changed(text: str) -> None`: record `prev = selected_project_id()`; `proxy.setFilterFixedString(normalize_old_english(text) or "")`; if `selected_project_id() != prev` (including when `prev` was `None` and Qt selected a neighbour of the hidden current row on its own), `table.clearSelection()` and `table.setCurrentIndex(QModelIndex())`; then if `select_first_match` and `text.strip()` and `selected_project_id() is None` and `proxy.rowCount() > 0`, `table.selectRow(0)`; then `_update_empty_state()`; then `selection_changed.emit()`. Whitespace-only text counts as empty (ADR D5).
  - `_update_empty_state() -> None`: label text is `empty_text` when the source has no rows, else `NO_MATCH_TEXT`; label visible and table hidden when the proxy shows nothing. Capture `had_focus = table.hasFocus()` before hiding the table; if it was true, call `focus_filter()` afterwards.
  - `reload()` ends with `_update_empty_state()` and `selection_changed.emit()` and leaves no selection (ADR non-goal). `selection_changed` is also connected to the selection model's `selectionChanged`.
  - `keyPressEvent`: Esc with non-empty filter text clears the text and accepts the event; otherwise `event.ignore()`.
  - Known and accepted: an auto-selected row stays selected while it is still visible, so after backspacing Enter opens the highlighted row, not necessarily the top one (ADR D5).

- [ ] **Step 1: Write the failing tests** in `tests/test_project_list_panel.py`. Helper `_make(db_session, [(name, updated_at, created_at), ...])` creates projects through `create_test_project`, sets both `project.updated_at` and `project.created_at` explicitly (an explicit value beats `onupdate`), then `project.save()`. A fixture builds the panel inside a shown `QDialog`, calls `reload()`, and yields `(dialog, panel)`. Tests:
  - `test_default_order_is_newest_first`: three projects with distinct `updated_at`; proxy column-0 texts are newest to oldest.
  - `test_header_sort_by_name_and_created`: `table.sortByColumn(0, Ascending)` gives names in case-insensitive alphabetical order including `"alpha"` vs `"Beta"`; sorting column 2 orders by the explicit `created_at` values.
  - `test_filter_matches_name_case_insensitively`: `"alp"` shows only `Alpha Project`.
  - `test_filter_folds_old_english`: project `"Ġiefu"` found by `"giefu"`; project `"Gōd"` found by `"god"`.
  - `test_filter_ignores_date_text`: typing `"2026"` and the month abbreviation of a project's date shows no rows.
  - `test_filter_text_is_literal`: `"("`, `"*"`, `"["` do not raise and show no rows; `"   "` (spaces only) shows every project and, with `select_first_match=True`, selects nothing.
  - `test_selected_id_follows_sort_and_filter`: sort descending by name, filter `"b"`, `table.selectRow(0)`; `selected_project_id()` equals the id of the project whose name is displayed in that visible row (look up by name, not by row number).
  - `test_filter_hiding_selection_clears_it` (`select_first_match=False`): select `Alpha`, type a filter that keeps only `Beta`; `selected_project_id()` is `None` and `table.currentIndex().isValid()` is `False`. Clearing the filter does not restore the old selection.
  - `test_filter_keeping_selection_keeps_it`: select `Alpha`, type a filter that still shows it; `selected_project_id()` is `Alpha`'s id.
  - `test_select_first_match_true_selects_top_row`: with nothing selected, type `"beta"`; `selected_project_id()` is `Beta`'s id; after clearing the filter, `Beta` is still selected. With `Alpha` selected, typing `"beta"` ends with `Beta` selected (hidden selection cleared, then top match chosen).
  - `test_select_first_match_false_never_selects`: the same typing selects nothing.
  - `test_tab_focus_and_ctrl_click_do_not_count_as_selected`: set the current index without selecting (as in Task 1), then separately select and deselect with `QItemSelectionModel.Deselect`; `selected_project_id()` is `None` in both; `selection_changed` spy count is at least 1 on the deselect.
  - `test_empty_states`: with no projects, `empty_label` shows the constructor's `empty_text`, is not hidden, and the table is hidden; with projects and a filter matching none it shows `NO_MATCH_TEXT`, and the filter box is still visible; clearing the filter restores the table; deleting the last project and calling `reload()` returns to the empty text. Assert `visible_count()` alongside.
  - `test_no_modal_when_empty`: `QMessageBox.exec` and `QMessageBox.information` are patched to fail; `reload()` on an empty database calls neither.
  - `test_escape_clears_filter_first_then_closes`: filter box variant: type `"abc"`, `QTest.keyClick(filter_edit, Key_Escape)` leaves the dialog visible and the text empty; a second Esc closes it. Table variant: type `"a"` (keeps rows), `QTest.keyClick(panel.table, Key_Escape)` clears the text and leaves the dialog visible. Do not assert `hasFocus`.
  - `test_filter_box_is_first_in_tab_order_and_named`: `filter_edit.accessibleName() == "Filter projects"`; with the dialog shown, `filter_edit.setFocus()` then `QTest.keyClick(filter_edit, Qt.Key.Key_Tab)` and `dialog.focusWidget() is panel.table`.
  - `test_panel_configuration`: placeholder `"Search projects..."`; table `SelectRows` and `SingleSelection`; vertical header hidden; `empty_label` sits above the table in the layout (its index is lower).
  - `test_focus_moves_to_filter_when_table_hides`: call `QApplication.setActiveWindow(dialog)` (offscreen `hasFocus()` is otherwise false), `table.setFocus()`, type a filter matching nothing; `filter_edit.hasFocus()` is `True`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_project_list_panel.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `ProjectListPanel` in `oeapp/ui/dialogs/project_list_panel.py` per the Interfaces block. Follow `RememberedAnnotationsDialog._build_table` for the proxy wiring.
- [ ] **Step 4: Update the allowlist.** Add `"oeapp/ui/dialogs/project_list_panel.py": {"ProjectListPanel.reload": {"get_runtime_session": 1}}` to `ALLOWLIST` in `tests/test_runtime_session_freeze.py`, in alphabetical file order (between `open_project.py` and `remembered_annotations_dialog.py`).
- [ ] **Step 5: Run** `.venv/bin/pytest tests/test_project_list_panel.py tests/test_runtime_session_freeze.py -v`. Expected: PASS. Then ruff (new test file named explicitly) and mypy on `oeapp/ui/dialogs/project_list_panel.py`.
- [ ] **Step 5b: Probe the real panel (ADR D9).** Write a scratchpad script run with `QT_QPA_PLATFORM=offscreen .venv/bin/python -I` that builds the real panel in a shown dialog over a seeded temp database (`AENGLISC_TOOLKIT_DB_PATH`) and prints: selection after a filter removes the selected row, `selectedRows()` after Tab-in and Ctrl+click deselect, Esc from the box and from the table, and `selected_project_id()` after `reload()`. Record the output in the task report. A result that disagrees with the ADR's Context means stop and amend the ADR.
- [ ] **Step 6: Commit** `git add oeapp/ui/dialogs/project_list_panel.py tests/test_project_list_panel.py tests/test_runtime_session_freeze.py && git commit -m "feat: ProjectListPanel with proxy filter, selection policy, empty states (ADR 0021 D3-D6)"`

---

### Task 4: Convert `OpenProjectDialog`

**Files:**
- Modify: `oeapp/ui/dialogs/open_project.py`
- Modify (rewrite): `tests/test_open_project_dialog.py`

**Interfaces:**
- Consumes: `ProjectListPanel` (Task 3); `ScreenFit.for_widget(widget).bound_minimum(QSize)`; `Project.get`; `get_runtime_session`.
- Produces: `OpenProjectDialog` keeps `__init__(main_window)`, `build()`, `open_project()`, `execute()`, class constants `DIALOG_WIDTH = 600`, `DIALOG_HEIGHT = 500`, attributes `main_window`, `app_context`, `dialog`, `layout`, `button_box`; adds `panel: ProjectListPanel` (constructed with `empty_text="No projects yet. Use New project to create one."` and `select_first_match=True`) and `ok_button: QPushButton`. Removed: `search_box`, `project_table`, `all_projects`, `load_project_list`, `_filter_projects`. Imports: drop `Qt`, `cast`, `QHeaderView`, `QLabel`, `QLineEdit`, `QTableWidget` and the `.utils` import; add `QSize`, `ScreenFit` and `ProjectListPanel`.

- [ ] **Step 1: Write the failing tests** (fixtures `db_session`, `mock_main_window`, `qapp`; `mock_main_window.load_project = MagicMock()`; projects have distinct `updated_at`; follow the mocking note in Global Constraints):
  - `test_builds_with_panel_and_title`: `dialog.dialog.windowTitle() == "Open Project"`, `dialog.panel` is a `ProjectListPanel`.
  - `test_ok_disabled_until_selection`: `ok_button.isEnabled()` is `False` after `build()`; `panel.table.selectRow(0)` enables it; typing `"zzz"` (matches nothing) disables it again.
  - `test_partial_filter_selects_visible_top_match`: select `Alpha`, type a filter that hides it but shows `Beta`; `ok_button` is enabled and `panel.selected_project_id()` is `Beta`'s id.
  - `test_opens_clicked_project_from_filtered_sorted_view`: three projects; `panel.table.sortByColumn(0, Ascending)`; type a filter that leaves two; `panel.table.selectRow(1)`; `dialog.open_project()`; `load_project` called once with the project whose name is displayed in that visible row; `mock_main_window.setWindowTitle.assert_called_once_with("Ænglisc Toolkit - <name>")`.
  - `test_enter_opens_top_match_once`: `dialog.dialog.show()`, type `"beta"`, `QTest.keyClick(panel.filter_edit, Qt.Key.Key_Return)`; `load_project` called once with `Beta`. With nothing selected, Enter loads nothing.
  - `test_filter_has_initial_focus`: after `build()` and `dialog.dialog.show()`, `dialog.dialog.focusWidget() is dialog.panel.filter_edit`.
  - `test_hidden_selection_never_opens`: select `Alpha`, type `"zzz"`; `ok_button` disabled; calling `open_project()` directly does not call `load_project`.
  - `test_missing_project_warns`: select a row, delete that project (`Project.delete`), call `open_project()`; `mock_main_window.messages.show_warning.assert_called_once_with("Project not found", "Warning")` and `load_project` not called.
  - `test_accept_loads_project_exactly_once` (regression for the double open): monkeypatch `OpenProjectDialog.build` to call the original, then `self.panel.table.selectRow(0)`, `QTimer.singleShot(0, self.ok_button.click)` and a safety `QTimer.singleShot(5000, self.dialog.reject)`; call `execute()`; `load_project.call_count == 1` and `show_message` called once.
  - `test_cancel_loads_nothing`: same patching but click the Cancel button; `load_project` not called.
  - `test_empty_database_shows_inline_message_no_popup`: no projects; `build()` does not call `mock_main_window.messages.show_information`; the label shows the empty text.
  - `test_minimum_size_is_bounded_by_screen`: patch `ScreenFit.for_widget` to return `ScreenFit(QRect(0, 0, 640, 480))`; after `build()` the dialog's minimum width is 600 and minimum height is 480.
- [ ] **Step 1a: Prove the regression test can fail.** Before editing `open_project.py`, run a throwaway copy of `test_accept_loads_project_exactly_once` in the scratchpad that uses the OLD attribute names (`project_table.selectRow(0)`, `button_box.button(QDialogButtonBox.StandardButton.Ok)`) against the current code. Expected: `load_project.call_count == 2` and `show_message` called twice. Record this in the task report.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_open_project_dialog.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement the conversion** in `open_project.py`. `build()` creates the `QDialog`, sets `setMinimumSize(ScreenFit.for_widget(self.main_window).bound_minimum(QSize(self.DIALOG_WIDTH, self.DIALOG_HEIGHT)))`, adds the panel, calls `panel.reload()`, then `_add_button_box()` (keeps the "New project" button and `_open_new_project_dialog`; OK and Cancel via `QDialogButtonBox`; `ok_button` is the Ok button). Only after the buttons exist, connect `panel.selection_changed` to a slot that sets `ok_button.setEnabled(panel.selected_project_id() is not None)`, call the slot once, then `panel.focus_filter()`. `open_project()` reads `panel.selected_project_id()`; with `None` it returns; otherwise `Project.get(id, session=get_runtime_session())`, warning "Project not found" when `None`, else `main_window.load_project`, title, `show_message("Project opened")`, `dialog.accept()`. `execute()` is `self.build()` then `self.dialog.exec()` and nothing else.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_open_project_dialog.py tests/test_runtime_session_freeze.py tests/test_main_window.py -v`. Expected: PASS. Then ruff and mypy on `open_project.py` (currently clean) and the rewritten test file (name it explicitly; add the `# ruff: noqa` header).
- [ ] **Step 5: Commit** `git add oeapp/ui/dialogs/open_project.py tests/test_open_project_dialog.py && git commit -m "feat: Open Project dialog uses ProjectListPanel; fix double open (ADR 0021 D5)"`

---

### Task 5: Convert `DeleteProjectDialog`; delete the old helpers

**Files:**
- Modify: `oeapp/ui/dialogs/delete_project.py`
- Modify: `oeapp/ui/dialogs/utils.py` (delete `load_projects_into_table` and `filter_projects_table`; keep `DateTimeTableWidgetItem`)
- Modify (rewrite): `tests/test_delete_project_dialog.py`
- Modify: `tests/test_runtime_session_freeze.py` (remove the whole `"oeapp/ui/dialogs/utils.py"` key)

**Interfaces:**
- Consumes: `ProjectListPanel` (Task 3).
- Produces: `DeleteProjectDialog` keeps `__init__(main_window)`, `build()`, `execute()`, `_get_selected_project() -> Project | None`, `_export_and_delete()`, `_delete_project(project=None)`, `_add_button_box()`, constants, attributes `main_window`, `app_context`, `dialog`, `layout`, `export_delete_button`, `delete_button`; adds `panel: ProjectListPanel` (constructed with `empty_text="No projects to delete."` and `select_first_match=False`); sets the same bounded minimum size as Open. Removed: `search_box`, `project_table`, `all_projects`, `load_project_list`, `_filter_projects`, `_on_selection_changed` (replaced by a slot on `panel.selection_changed` that enables both delete buttons only while `selected_project_id()` is not `None`), and the unused `selected_project_id` attribute.
- Import cleanup: `delete_project.py` drops `Qt`, `QHeaderView`, `QLineEdit`, `QTableWidget` and the `.utils` import, and keeps `QLabel`, `QHBoxLayout`, `cast`; adds `QSize`, `ScreenFit`, `ProjectListPanel`. `utils.py` keeps only `TYPE_CHECKING`, `QTableWidgetItem` and `datetime` (under `TYPE_CHECKING`), and drops `Qt`, `QTableWidget`, `get_runtime_session`, `Project`, `MainWindow`.

- [ ] **Step 1: Write the failing tests** (same fixtures and mocking note as Task 4; `mock_main_window.app_context.session` is the session):
  - `test_builds_with_panel_and_title`: title `"Delete Project"`, `dialog.panel` present; typing `"alpha"` selects nothing.
  - `test_buttons_disabled_until_selection`: both buttons disabled after `build()`; enabled after `panel.table.selectRow(0)`; disabled again when a filter hides the selected row.
  - `test_get_selected_project_returns_visible_selection`: sort by name descending, filter to two, `selectRow(1)`; `_get_selected_project()` returns the project whose name is shown in that row.
  - `test_hidden_selection_is_not_deletable`: select `Alpha`, type a filter that hides it; `_get_selected_project()` is `None`; `delete_button.isEnabled()` is `False`; `_delete_project()` calls `messages.show_warning` with `"Please select a project to delete."` and the project is still in `Project.list`.
  - `test_delete_confirmed_removes_selected_project`: patch `QMessageBox.exec` to return `Yes`; select `Beta`; `_delete_project()`; `Beta` is gone, the others remain, and the dialog was accepted.
  - `test_delete_declined_keeps_project`: patched `No`; project remains.
  - `test_empty_database_shows_inline_message`: no popup; label shows `"No projects to delete."`.
  - `test_minimum_size_is_bounded_by_screen`: as in Task 4.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_delete_project_dialog.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement the conversion** in `delete_project.py`. `build()` keeps the explanatory label above the panel, then builds the panel, calls `panel.reload()`, `_add_button_box()`, and only then connects `panel.selection_changed` to the slot (the slot dereferences `export_delete_button` and `delete_button`), calls the slot once, then `panel.focus_filter()`. `_get_selected_project` calls `panel.selected_project_id()` then `Project.get(id, session=get_runtime_session())`.
- [ ] **Step 4: Remove the old helpers** from `utils.py` per the import cleanup above. Verify no caller remains: `grep -rn --include='*.py' "load_projects_into_table\|filter_projects_table" oeapp tests` prints only the allowlist line, which Step 5 removes.
- [ ] **Step 5: Update the allowlist:** delete the `"oeapp/ui/dialogs/utils.py"` entry from `ALLOWLIST` in `tests/test_runtime_session_freeze.py`.
- [ ] **Step 6: Run** `.venv/bin/pytest tests/test_delete_project_dialog.py tests/test_open_project_dialog.py tests/test_runtime_session_freeze.py tests/test_backups_view_dialog.py tests/test_restore_dialog.py -v`. Expected: PASS, proving `DateTimeTableWidgetItem` still serves Backups and Restore. Then `grep -rn --include='*.py' "load_projects_into_table\|filter_projects_table" oeapp tests` prints nothing. Ruff and mypy on the touched files.
- [ ] **Step 7: Commit** `git add oeapp/ui/dialogs/delete_project.py oeapp/ui/dialogs/utils.py tests/test_delete_project_dialog.py tests/test_runtime_session_freeze.py && git commit -m "feat: Delete Project dialog uses ProjectListPanel; remove table helpers (ADR 0021 D1)"`

---

### Task 6: Help, changelog and docs

**Files:**
- Modify: `oeapp/help/topics/start-here.md`
- Modify: `doc/source/changelog.rst`
- Regenerate: tracked files under `oeapp/help/assets` and `oeapp/help/macos/...`

**Interfaces:**
- Consumes: the shipped behaviour of Tasks 3 to 5.
- Produces: user-facing help text and a changelog entry; no code.

- [ ] **Step 1: Add a section** "Opening and Deleting Projects" to `start-here.md` after "Typical Workflow" (wider than ADR D8's three points on purpose, because Delete and first-match selection are user-visible): the filter box above the list finds projects as you type, ignores upper/lower case and length marks (`gōd` finds `god`), and treats `ð` as `þ`; click a column header to sort, and the newest project is first; in Open, typing highlights the first match so Enter opens it; in Delete, click the project you want, because typing never highlights one; OK and Delete stay greyed out until a project is highlighted; Esc clears the filter first and closes the dialog on the second press. Keep to the page's tone and length.
- [ ] **Step 2: Update the changelog** in `doc/source/changelog.rst`, release "1.3.0 (unreleased)": add a bullet under "Enhancements" (the Open and Delete dialogs now filter as you type, ignoring case and length marks, and sort by any column; ADR 0021), and create a `Fixes` heading with a `^^^^^` underline between "Enhancements" and "Changed", in the style of the 1.2.0 section, with two bullets: opening a project from the Open dialog loaded it twice, and a filter could leave a hidden project selected so OK or Delete acted on a project you could not see.
- [ ] **Step 3: Regenerate help assets:** `make help-assets`, then `.venv/bin/python scripts/build_macos_helpbook.py` (the first writes only `oeapp/help/assets`; the macOS help book is built by the second, as earlier help commits did). Expected: the `.qch`/`.qhc`, `oeapp/help/assets/start-here.html` and the macOS `en.lproj/start-here.html` change. Do not stage `search.helpindex` unless it actually changed.
- [ ] **Step 4: Run** `.venv/bin/pytest tests -k help -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git add oeapp/help doc/source/changelog.rst && git commit -m "docs: help and changelog for project list filter and sort (ADR 0021 D8)"`

---

### Task 7: Final verification

**Files:** none changed unless a gate fails.

**Interfaces:** Consumes the whole change.

- [ ] **Step 1: Full suite:** `.venv/bin/pytest -q -rf -p no:cacheprovider 2>&1 | tail -5`; compare `grep '^FAILED' | sort` with `<scratchpad>/baseline_failed.txt`. Expected: zero new failures.
- [ ] **Step 2: Static gates:** `.venv/bin/ruff check` on each touched Python file (zero findings; the pre-change files were clean), `.venv/bin/mypy oeapp` against `baseline_mypy.txt` (16 errors in 4 files, none new), and `source .venv/bin/activate && make napoleon-gate 2>&1 | sort` diffed against `baseline_napoleon.txt` (expected: no new violations; the exit status 1 is pre-existing).
- [ ] **Step 3: Real execution at 1280 x 720.** Write `<scratchpad>/screens.json` containing `{"screens":[{"name":"Offscreen","x":0,"y":0,"width":1280,"height":720,"logicalDpi":96,"logicalBaseDpi":96}]}` and run a script with `QT_QPA_PLATFORM="offscreen:configfile=<scratchpad>/screens.json"` (a bare `offscreen:size=` is ignored). The script seeds a temp database (`AENGLISC_TOOLKIT_DB_PATH`, `Base.metadata.create_all`) with several projects, builds each dialog against a `MockMainWindow`-style host, asserts `QGuiApplication.primaryScreen().availableGeometry()` is 1280 x 720 and that each dialog's minimum size fits, saves `dialog.grab()` PNGs to the scratchpad for the full list, a filtered list, and the empty state, and the report reads them: filter box, table, empty label and buttons fully visible. Offscreen only; a check on a real macOS display is left to the maintainer.
- [ ] **Step 4: Update the graph:** `graphify update .` (do not commit `graphify-out/` unless asked).
- [ ] **Step 5: Report** with the gauntlet evidence table (exact commands and counts) and list any pre-existing failures separately.

---

## Self-review notes

- ADR coverage: D1 Task 5; D2 Task 2; D3 and D4 Task 3; D5 Tasks 3, 4, 5; D6 Task 3 (and Tasks 4, 5 for wording); D7 Task 3 (Esc, tab order, focus) and Tasks 4 and 5 (sizing, initial focus); D8 and the changelog Task 6; D9 tests and allowlist Tasks 3 to 5, the real-panel probe Task 3 Step 5b.
- Names used across tasks: `ProjectListPanel`, `selected_project_id`, `select_first_match`, `selection_changed`, `focus_filter`, `visible_count`, `ok_button`, `panel`, `NO_MATCH_TEXT`, `ProjectRow`, `ProjectTableModel`.
- Reviewed twice before approval: once against the ADR for traceability, once against the real code with a prototype of the panel and both dialogs.
