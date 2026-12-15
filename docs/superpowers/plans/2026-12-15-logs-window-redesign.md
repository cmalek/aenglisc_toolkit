# Scriptorium Application Logs Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign the Application Logs window to the Scriptorium mockups (dark and light) on a structured `LogEntry` model, and make every log record carry level, logger and timestamp.

**Architecture:** Records stay structured end to end: `LogTail` (service) reads JSON lines, `LogEntry` (model) normalises them, `LogTableModel` + `LogFilterProxy` serve them newest-first, and a `QTableView` with one delegate (per-column painters, a `MessageLayout` that wraps `key=value` items, explicit row heights from `RowHeightSync`) paints them. Logging is first converted to structlog everywhere in our code and enriched for dependencies.

**Tech Stack:** PySide6 (Qt 6), structlog, pytest + pytest-qt (offscreen), ruff, mypy. No new dependencies, no new bundled assets, no database change.

**Spec:** `doc/source/architecture/adr_0038_scriptorium_logs_window.rst` (ADR 0038, approved). Mockups: canvas `RDpPGeac4fhkU5yTgy8zmE`, artboards `Logs`, `LogsLight`. Section references below (D1 to D11) are the ADR's.

## Global Constraints

- Python via `.venv/bin/python`, tests via `.venv/bin/pytest`, lint via `.venv/bin/ruff`, types via `.venv/bin/mypy`. Run `source .venv/bin/activate` before Python work. Use `/usr/bin/cd` for directory changes; bare `cd` breaks agent shells. Tests run with `QT_QPA_PLATFORM=offscreen`.
- After editing Python: `ruff check` and `ruff format --check` on touched files, `.venv/bin/mypy` on touched files, then `make napoleon-gate`. Fix all reports, or list pre-existing ones separately.
- Methods and functions are at most 60 lines. Every class has a contract docstring with constructor `Args:`; class attributes, `__init__` instance attributes and module globals carry `#:` comments. Docstring sections only where applicable (Napoleon contract in `AGENTS.md`).
- Project structure: data models in `oeapp.models`; services in `oeapp.services`; UI in `oeapp.ui` and dialogs in `oeapp.ui.dialogs`; Qt model subclasses in `oeapp.models.qt`, imported by full path.
- ADR 0026: no font rules in QSS (fonts are set in code, before `set_style_property`); no new `setStyleSheet`; no new `Palette` role; dialog QSS is scoped `QDialog#logs_dialog <Widget>`; colours come from `theme().current()` at paint time.
- Logging: structlog only, event name plus bound fields, never `extra={...}` (AGENTS.md "Logging"). Use `oeapp.services.logs.get_logger(__name__)`; where importing `oeapp.services` would create a cycle (`oeapp/db.py`, `oeapp/commands/abstract.py`), use `structlog.get_logger(__name__)` directly, which is what `get_logger` wraps.
- Mockup-derived values the ADR does not spell out (and the tasks use): row padding 8 px vertical and 16 px horizontal, minimum row height 34 px, 8 px between a switch and its label, 10 px toolbar item spacing, 14 px between columns, no dot in the status bar when Paused. Font sizes are point sizes through `setPointSizeF` (13.5, 12, 11.5, 11), as the rest of the app does; 1 pt is 1 px on macOS.
- Fixed values from the ADR: Message column pair gaps 10 px horizontal and 3 px vertical; badge radius 5, padding 2 by 7, Inter 11 px semibold, letter-spacing 4 %; header font 11 px semibold uppercase, letter-spacing 108 %; selected row accent alpha 31 and 3 px left bar; switch 30 by 18 track, 12 px knob; status bar 30 px; toolbar padding 12 by 16, filter field height 36, radius 9, max width 360; default size 920 by 620 via `ScreenFit.for_widget(self).default_geometry(920, 620)`; cap 1000 rows; displayed value cap 2000 characters; poll every 2000 ms.
- Export text is byte-for-byte unchanged (`[<raw timestamp>] <LEVEL:8> <event> <k=v ...>`, keys in file order, `logger=` included).
- Commit after every task. Do not push. No qtscreenshotter scenes (out of scope).

## Review Focus

Failure modes the ADR implies that no task's happy path covers. Each has a test in the named task.

1. **A 100 KB value or a multi-line ordinary field** (the translator's `text_oe` has newlines in 22,000 real records) must not make a row hundreds of lines tall or one unbroken line. Test in Task 6 (`test_multiline_value_splits_and_huge_value_is_capped`).
2. **Narrow window** (Message column near zero or negative width) must not crash or loop in the layout. Test in Task 6 (`test_tiny_width_uses_a_floor_and_stays_bounded`).
3. **Missing, empty or only-bare-record log file**, a file truncated or rotated, and a half-written last line. Tests in Task 3 (`test_load_initial_missing_file_is_empty`, `test_poll_reloads_after_truncation`, `test_poll_reloads_after_rotation_to_a_larger_file`, `test_poll_keeps_a_partial_last_line_for_the_next_poll`) and Task 9 (`test_dialog_with_only_bare_records_shows_them`).
4. **Theme switch while the window is open** must repaint and re-measure without stale heights. Tests in Task 8 (`test_refresh_repaints_with_new_palette`) and Task 11 (`test_theme_switch_while_open_repaints_and_remeasures`).
5. **A traceback in a record** must stay one short row and open in a dialog showing the full text. Tests in Task 6 (`test_exception_collapses_to_summary_and_link_items`) and Task 10 (`test_dialog_shows_full_traceback_text`).
6. **Old English filter text** (`þe`, `ǣ`) is matched case-insensitively and does not fold diacritics. Test in Task 4 (`test_filter_matches_old_english_without_folding`).

---

### Task 1: Environment and baseline

**Files:** none changed.

**Interfaces:** Produces: a working `.venv` in the worktree and a recorded list of pre-existing test failures.

- [ ] **Step 1:** In `/Users/cmalek/src/personal/aenglisc_toolkit-logs` run `uv sync --all-groups`. Expected: `.venv` exists and `.venv/bin/python -c "import PySide6, structlog"` exits 0.
- [ ] **Step 2:** Run `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -x -q` and `make napoleon-gate`. Record every failure and its test id in a scratch note as **pre-existing**; Task 13 compares against this list (success means zero new failures).
- [ ] **Step 3: Commit** nothing (no changes). Confirm `git status --short` is clean.

---

### Task 2: Enrich dependency records and convert our own stdlib logging

**Files:**
- Modify: `oeapp/services/logs.py` (`configure_logging`)
- Modify: `oeapp/db.py` (4 call sites, `_LOGGER` at line 50), `oeapp/commands/abstract.py` (2 call sites), `oeapp/ui/edit_mode_guard.py` (1 call site): 7 call sites in all
- Modify: `AGENTS.md` ("Logging" section), `doc/source/architecture/adr_0038_scriptorium_logs_window.rst` (D3 wording and the call-site count, seven not eight)
- Test: `tests/test_logging.py` (extend), Create `tests/test_no_stdlib_logging.py`; update any existing test that asserts stdlib `caplog` records for the three modules

**Interfaces:**
- Produces: `configure_logging()` unchanged signature; stdlib records written to the JSON file now contain `level`, `logger`, `timestamp`, and `exception` (a string) for `logging.exception`. All `oeapp/` code outside `oeapp/models/alembic/` and `oeapp/services/logs.py` uses structlog.

- [ ] **Step 1: Write failing tests.** In `tests/test_logging.py` (use the existing `temp_log_dir` fixture):
  - `test_stdlib_record_is_enriched`: configure logging, `logging.getLogger("lib.x").info("hello")`, flush handlers, parse the last JSON line; assert `event == "hello"`, `level == "info"`, `logger == "lib.x"`, and `"timestamp" in rec`.
  - `test_stdlib_exception_has_exception_string_not_exc_info_list`: inside `except`, `logging.getLogger("lib.x").exception("boom")`; assert `"Traceback" in rec["exception"]` and `"exc_info" not in rec`.
  - `test_structlog_record_unchanged` (regression pin, passes before and after): `get_logger("t").info("evt", a=1)` gives `a == 1`, `logger == "t"`.
  In `tests/test_no_stdlib_logging.py`: a function `find_stdlib_getlogger(source: str, filename: str) -> list[str]` using `ast` that reports `X.getLogger(...)` where `X` is `logging` or any alias of the `logging` module, and `from logging import getLogger [as y]`; `test_oeapp_has_no_stdlib_getlogger` runs it over `oeapp/**/*.py`, skipping `oeapp/services/logs.py` and `oeapp/models/alembic/`, and asserts no hits (message names file:line); `test_guard_detects_violations` feeds sources for `logging.getLogger("x")`, `import logging as lg; lg.getLogger("x")` and `from logging import getLogger` and asserts one hit each, and a clean source asserts none.
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_logging.py tests/test_no_stdlib_logging.py -v`. Expected: the two enrichment tests and `test_oeapp_has_no_stdlib_getlogger` FAIL; the pins pass.
- [ ] **Step 3: Implement `foreign_pre_chain=processors` on both `ProcessorFormatter(...)` calls in `configure_logging`** (the whole shared list, per D3).
- [ ] **Step 4: Convert the three modules**, no `extra=`: `db.py` and `commands/abstract.py` use `structlog.get_logger(__name__)` (importing `oeapp.services.logs` from them is circular: `oeapp/services/__init__.py` imports every service, which import `oeapp.models`, which import `oeapp.db`); `edit_mode_guard.py` uses `oeapp.services.logs.get_logger`. Events: `db.py`: `db.sqlite.env_int_invalid` (`env_var=name`), `db.sqlite.env_int_below_minimum` (`env_var`, `minimum`), `db.sqlite.env_choice_invalid` (`env_var`, `allowed_values=sorted(...)`), and `sqlite.optimize.failed` kept as is, via `logger.exception`; `commands/abstract.py`: `command.unit_of_work.close_failed` and `command.session.rollback_failed` via `logger.exception`; `edit_mode_guard.py`: `logger.debug("edit_mode_guard.blocked", what=what)`.
- [ ] **Step 5: Update existing tests** that assert stdlib `caplog` records from these modules (find with `grep -rn "caplog" tests` and the event strings) to assert the new structlog events (use `structlog.testing.capture_logs`).
- [ ] **Step 6: Add the exception wording** to `AGENTS.md` "Logging" and ADR D3: exclusions are `oeapp/services/logs.py` and `oeapp/models/alembic/` (Alembic's `env.py` and the historical revisions), and `structlog.get_logger` may be used directly where `oeapp.services` would be circular. Change the ADR's "eight call sites" to "seven".
- [ ] **Step 7: Verify imports and tests.** Run `.venv/bin/python -c "import oeapp.db, oeapp.commands.abstract, oeapp.models, oeapp.ui.edit_mode_guard"` (expected: exit 0), then `.venv/bin/pytest tests/test_logging.py tests/test_no_stdlib_logging.py -v` and `.venv/bin/pytest tests -q -x` (expected: no new failures vs Task 1). Run ruff, mypy, `make napoleon-gate` on touched files.
- [ ] **Step 8: Commit** `git add oeapp tests AGENTS.md doc && git commit -m "feat(logging): enrich stdlib records, convert own code to structlog, add guard"`.

---

### Task 3: `LogTail` service

**Files:**
- Create: `oeapp/models/log_entry.py` (in this task: only `MAX_LOG_ROWS: Final[int] = 1000`; Task 4 adds `LogEntry`), `oeapp/services/log_tail.py`
- Test: Create `tests/test_log_tail.py`

**Interfaces:**
- Produces: `MAX_LOG_ROWS` (the one place the 1000-row cap lives; the model and `LogTail` both import it).
- Produces: `class LogTail(path: Path)` with `load_initial() -> list[dict[str, Any]]` (last `MAX_LOG_ROWS` valid JSON-object lines, oldest first; `[]` if the file is missing or unreadable; remembers the byte offset and `st_ino`) and `poll() -> tuple[list[dict[str, Any]], bool]` (new complete records since the last call; the bool is `True` when the file was truncated, replaced (inode changed) or shrank, in which case the list is a full reload of the last `MAX_LOG_ROWS`). Only bytes up to the last `\n` are consumed, so a half-written last line is left for the next poll. Invalid JSON lines and non-dict JSON are skipped.

- [ ] **Step 1: Failing tests** (`tmp_path` files): `test_load_initial_missing_file_is_empty`; `test_load_initial_returns_last_1000_parsed_only` (1,500 lines, assert length 1000 and the first event is line 500; monkeypatch `json.loads` with a counter and assert at most 1000 calls); `test_invalid_and_non_dict_lines_are_skipped`; `test_poll_returns_only_new_lines` (append 2 lines, expect those 2 and `False`); `test_poll_no_change_returns_empty`; `test_poll_reloads_after_truncation` (rewrite a shorter file, expect `True` and the new content); `test_poll_reloads_after_rotation_to_a_larger_file` (replace the file with a new, larger one, so the inode changes: expect `True`); `test_poll_keeps_a_partial_last_line_for_the_next_poll` (append `{"event": "a"}\n{"event": "b` then poll: only `a`; complete the line, poll: `b`).
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_log_tail.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `LogTail`**. `load_initial` streams into `collections.deque(maxlen=MAX_LOG_ROWS)` of raw lines and parses only those. `poll` compares `stat().st_ino` and `st_size` with the remembered values. Read bytes, decode `utf-8` with `errors="replace"`, swallow `OSError` (return `([], False)`).
- [ ] **Step 4:** Tests PASS; ruff, mypy, napoleon gate on touched files.
- [ ] **Step 5: Commit** `feat(logs): LogTail service`.

---

### Task 4: `LogEntry`, `LogTableModel`, `LogFilterProxy`, and minimal dialog adaptation

**Files:**
- Modify: `oeapp/models/log_entry.py` (add `LogEntry`), `oeapp/models/qt/log_table_model.py`, `oeapp/ui/dialogs/log_viewer.py` (adaptation only, no redesign yet)
- Test: Create `tests/test_log_entry.py`; modify `tests/test_log_viewer.py`

**Interfaces:**
- Produces `LogEntry` (frozen, slots dataclass): fields `serial: int`, `raw_timestamp: str`, `timestamp: datetime | None`, `raw_level: str`, `level: str | None` (normalised lower-case; `warn`→`warning`, `exception`→`error`; missing, empty, unknown or `notset`→`None`), `event: str`, `logger: str | None`, `fields: tuple[tuple[str, str], ...]` (all keys except `event`, `level`, `timestamp`, `logger`, in dict order, values `str()`), `details: tuple[tuple[str, str], ...]` (fields keyed `exception` or `stack` whose value contains a newline, with the full text; they are **not** in `fields`), `export_pairs: tuple[tuple[str, str], ...]` (all keys except `event`, `level`, `timestamp`, including `logger` and the full detail text), `search_text: str` (includes each detail's full text), `display_text: str` (a detail shows as `exception=<summary>`). Constant `TIMESTAMP_FORMAT: Final = "%Y-%m-%d %H:%M:%S.%f"`. Members: `from_record(cls, record: Mapping[str, Any], serial: int = 0) -> LogEntry`; property `level_text -> str` (`"ERROR"`, `"—"` for `None`); `rank(self) -> int | None` (standard `logging` value, `None` for `level is None`); `summarise(text: str) -> str` (staticmethod: first non-empty line, ` … `, last non-empty line; just that line when there is only one), `timestamp_text(self, local: bool = False) -> str` (formatted with microseconds; naive read as UTC and converted when `local`; the raw text when unparseable; `""` when there is none); `export_line(self) -> str` (uses `raw_level.upper()` padded to 8, so `warn` exports `WARN` and a record with no level exports eight spaces).
- Produces `LogTableModel` (columns `["Timestamp", "Level", "Message", "Logger"]`, `COLUMN_INDEXES`, `ENTRY_ROLE: Final = Qt.ItemDataRole.UserRole`): `set_logs(logs: Iterable[Mapping[str, Any] | LogEntry]) -> None`, `add_log(log)`, `add_logs(logs)` (cap `MAX_LOG_ROWS`, same remove-then-insert behaviour), `set_display_local_time(local: bool)` (also emits `headerDataChanged` for column 0), `display_local_time: bool` property, `get_log_at(source_row: int) -> LogEntry | None`. `data()` serves `DisplayRole` (Timestamp `timestamp_text(local)`, Level `level_text`, Message `display_text`, Logger `logger or ""`) and `ENTRY_ROLE` (the `LogEntry`, any column). `headerData` returns `"Timestamp (UTC) ▾"`, or `"Timestamp (local) ▾"` when local time is on, then `"Level"`, `"Message"`, `"Logger"`. `format_message`, `SORT_ROLE` and `_timestamp_micros` are removed.
- Produces `LogFilterProxy`: `set_filter(text: str, level: str) -> None` (unchanged signature; a threshold name maps through `logging.getLevelNamesMapping()`, so `"WARN"` still works and an unknown threshold name means 0); newest-first by source row (`self.sort(0, Qt.SortOrder.DescendingOrder)` in `__init__`; `lessThan` compares `left.row() < right.row()`); `filterAcceptsRow` passes when `entry.rank()` is `None` or `>=` the threshold, and the lower-cased text is a substring of `entry.search_text`.

- [ ] **Step 1: Failing tests** in `tests/test_log_entry.py`: `test_fields_exclude_reserved_keys_and_keep_order`; `test_export_pairs_include_logger_in_dict_order` (record `{"backup_path": "x", "event": "e", "level": "info", "logger": "L", "timestamp": "2026-01-01T00:00:00Z"}` gives `export_line() == "[2026-01-01T00:00:00Z] INFO     e backup_path=x logger=L"`); `test_export_line_uses_raw_level_and_pads_bare_records` (`warn` → starts `[ts] WARN     `; a record with no level → eight spaces after `] `); `test_level_normalisation` (`warn`, `exception`, `WARNING`, `notset`, `""`, missing; `level_text` is `"—"` for the last three); `test_bare_record_has_none_level_logger_timestamp`; `test_non_string_values_are_str` (list, dict, `None`); `test_naive_timestamp_is_read_as_utc_and_converted_for_local`; `test_unparseable_timestamp_is_shown_raw`; `test_search_text_contains_event_pairs_and_logger_lowercased`; `test_logger_named_field_is_shadowed_in_fields_but_kept_in_export_pairs`; `test_multiline_exception_becomes_a_detail_not_a_field`; `test_single_line_exception_stays_an_ordinary_field`; `test_multiline_text_oe_stays_an_ordinary_field`; `test_summarise_first_and_last_line` (`Traceback (most recent call last):` ... `OSError: [Errno 30] x` gives `Traceback (most recent call last): … OSError: [Errno 30] x`; a one-line text is itself; blank lines are skipped); `test_search_text_finds_text_inside_a_traceback`; `test_export_pairs_keep_full_traceback_text`.
  In `tests/test_log_viewer.py` (model/proxy section) update to the new API and **rewrite, not delete**: `test_log_table_model_keeps_file_order_and_formats`; `test_log_filter_proxy_filters_text_and_level`; `test_level_threshold_uses_standard_names` (the `bogus`-level row is now visible at DEBUG and INFO; the `"WARN"` threshold still filters); `test_timestamp_display_has_microseconds`; `test_same_second_lines_sort_newest_first` (becomes `test_proxy_is_newest_first_by_source_row`, with a bare record staying at its file position); `test_naive_and_unparseable_timestamps_do_not_raise` (a no-raise assertion on `data()`); `test_local_time_toggle_does_not_reorder_rows` (keeps its intent); `test_log_table_model_ignores_invalid_index` (`get_log_at(5)` is `None`); `test_default_sort_is_newest_first` (first proxy row is the newest source row). Add `test_bare_and_unknown_levels_pass_any_level_filter`; `test_filter_matches_key_value_and_logger`; `test_filter_matches_old_english_without_folding` (`þe` matches `text=þe`, `Þe` matches case-insensitively, `pe` does not; a regression pin that passes before and after); `test_level_display_role_is_upper_case`; `test_message_display_role_contains_fields` (`status=500`); `test_entry_role_returns_the_entry_for_every_column`; `test_header_data_shows_utc_then_local_and_static_arrow`.
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_log_entry.py tests/test_log_viewer.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `LogEntry`** in `oeapp/models/log_entry.py`: `from_record` builds `search_text` as the event, each `key=value` of `fields`, and the logger, joined by `"\n"`, lower-cased; `display_text` as the event plus the `key=value` of `fields` joined by spaces.
- [ ] **Step 4: Rewrite `log_table_model.py`** (`LogTableModel`, then `LogFilterProxy`); the model assigns serials from a counter and caps at `MAX_LOG_ROWS`.
- [ ] **Step 5: Adapt the dialog minimally** so the old UI keeps working: `_write_log_line` writes `entry.export_line()`; drop `setSortingEnabled(True)`/`sortByColumn` (the proxy sorts itself); `level_combo`, buttons and layout stay until Task 11; the dialog still reads files itself until Task 11.
- [ ] **Step 6:** `tests/test_log_viewer.py` and `tests/test_log_entry.py` PASS; ruff, mypy, napoleon gate.
- [ ] **Step 7: Commit** `feat(logs): LogEntry model, newest-first proxy, tolerant of bare records`.

---

### Task 5: Spike, explicit row heights beat `ResizeToContents`

This runs after Task 4 because it needs `LogTableModel`; it still precedes any delegate work.

**Files:** scratch only: a throwaway script in the session scratchpad directory (not committed).

**Interfaces:** Produces a go/no-go note appended to the ADR as a dated "Spike result" paragraph under D7 and committed.

- [ ] **Step 1:** Write a script (offscreen) with a `QTableView` over a `LogTableModel` + `LogFilterProxy` holding 1,000 entries, a counting `QStyledItemDelegate.sizeHint`, a `Fixed` vertical header, and a stub measure that calls `setRowHeight` synchronously in a `proxy.rowsInserted` slot. Measure: (a) measurements per single live insert; (b) measurements and resulting heights after the Message column shrinks from 600 to 200 and a 0 ms debounced re-measure runs; (c) that heights set inside `rowsInserted` stick (a prior experiment showed they do) and that the scrollbar maximum grows only after the event loop turns.
- [ ] **Step 2:** Expected go: (a) one measurement per inserted row; (b) one measurement per row, once; (c) every row height equals its measured value. If not, stop and report to the user before Task 6; do not improvise another design.
- [ ] **Step 3:** Append the numbers to ADR 0038 D7 and commit `docs(adr): record row-height spike result`.

---

### Task 6: `MessageLayout`

**Files:**
- Create: `oeapp/ui/dialogs/log_message_layout.py`
- Test: Create `tests/test_log_message_layout.py`

**Interfaces:**
- Consumes: `LogEntry` (Task 4).
- Produces module constants `ROW_PAD_X: Final = 16`, `ROW_PAD_Y: Final = 8`, `MIN_ROW_HEIGHT: Final = 34` (shared by Tasks 7 to 10).
- Produces: `MessageFonts(event: QFont, mono: QFont)` frozen dataclass; `ItemKind` enum (`EVENT`, `FIELD`, `DETAIL`, `LINK`); `PlacedItem(kind: ItemKind, layout: QTextLayout, x: float, y: float, key_len: int, detail_key: str = "")` frozen dataclass (`y` is the item's top; `key_len` is the length of `key=` in a FIELD's text, `0` for EVENT); `MessageGeometry(items: tuple[PlacedItem, ...], height: int)`; `class MessageLayout(fonts: MessageFonts)` with `GAP_X: Final = 10`, `GAP_Y: Final = 3`, `MAX_VALUE_CHARS: Final = 2000`, `MIN_WIDTH: Final = 120` and `measure(self, entry: LogEntry, width: int) -> MessageGeometry` and `hit_link(self, geometry: MessageGeometry, x: float, y: float) -> str | None` (the `detail_key` of the `LINK` item under the point, else `None`). Each detail is a `DETAIL` item (`key=` plus `LogEntry.summarise(value)`, mono) followed by a `LINK` item `View traceback` (`View stack` for `stack`) that flows like any item. Helper `build_fonts() -> MessageFonts`: event = application default (Inter) 13.5 pt semibold, mono = `QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)` at 12 pt, both with `setFamilies([primary, OE_FAMILY])`.

- [ ] **Step 1: Failing tests** (fonts from `build_fonts()`):
  - `test_pairs_continue_on_the_event_line`: `project.saved` with fields `project_id=21`, `sentences_count=230` at width 800; all items share one baseline (`item.y + item.layout.lineAt(0).ascent()` equal within 0.5), so the mixed Inter and monospace faces line up.
  - `test_pair_that_does_not_fit_starts_a_new_line`: width 140 with three fields; the third item's `y` is greater than the first's and the vertical gap between lines is `GAP_Y`.
  - `test_horizontal_gap_is_10`: the second item's `x` equals the first item's right edge plus 10 (within 0.5).
  - `test_long_unspaced_path_wraps_anywhere`: a 300-character unspaced value at width 200 gives a layout with `lineCount() > 1` and every line's natural width at most 200.
  - `test_multiline_value_splits_and_huge_value_is_capped`: value `"a\nb\nc"` gives `lineCount() == 3`; a 100,000-character value is laid out as 2,000 characters plus `…`.
  - `test_tiny_width_uses_a_floor_and_stays_bounded`: widths `0`, `1`, `-5` with a 2,000-character value return finite positions, positive `height`, and `height` at most 3,000; the same as width `MIN_WIDTH`.
  - `test_height_grows_as_width_shrinks`: one entry at 900 and at 200.
  - `test_no_fields_is_one_line`.
  - `test_exception_collapses_to_summary_and_link_items` (a 40-line `exception`: items are EVENT, DETAIL, LINK; the DETAIL text is the first line, ` … `, the last line; `height` is at most two text lines at width 800).
  - `test_link_text_is_view_stack_for_stack`.
  - `test_hit_link_returns_key_inside_the_link_rect_and_none_outside`.
  - `test_multiline_text_oe_still_splits_on_newlines_and_is_capped` (regression pin).
  - `test_every_font_lists_junicode_fallback`: `build_fonts()` fonts satisfy `font.families() == [primary, OE_FAMILY]`. (Inter and the system fixed font already contain þ ð æ ǣ ā ē ī ō ū ȳ ġ ċ, so the fallback matters only for rarer glyphs; a rendered glyph-run assertion is not reliable and is not used.)
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_log_message_layout.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `_normalise(text: str) -> str`** (`\n`→U+2028, `\t`→four spaces, cap at `MAX_VALUE_CHARS` plus `…`).
- [ ] **Step 4: Implement `_layout_item(...)`**: one `QTextLayout` per item with `QTextOption.WrapAtWordBoundaryOrAnywhere`, the item's natural width and its wrapped line count at a given width.
- [ ] **Step 5: Implement `MessageLayout.measure`** per D7: floor the width at `MIN_WIDTH`, flow items greedily starting on the event's line with the 10 px and 3 px gaps, wrap an item wider than the full width inside its own layout, and place items on a line so their baselines coincide. Keep each method under 60 lines (`_flow`, `_place`).
- [ ] **Step 6:** Tests PASS; ruff, mypy, napoleon gate.
- [ ] **Step 7: Commit** `feat(logs): MessageLayout wraps event and key=value items`.

---

### Task 7: `RowHeightSync`

**Files:**
- Create: `oeapp/ui/dialogs/log_row_height_sync.py`
- Test: Create `tests/test_log_row_height_sync.py`

**Interfaces:**
- Consumes: `MessageLayout`, `MessageGeometry`, `ROW_PAD_X`, `ROW_PAD_Y`, `MIN_ROW_HEIGHT` (Task 6); `LogFilterProxy`, `LogEntry` (Task 4).
- Produces: `class RowHeightSync(view: QTableView, proxy: LogFilterProxy, layout: MessageLayout, message_column: int = 2)` with `attach() -> None` (vertical header `Fixed`; connects `proxy.rowsInserted` **synchronously** to measure the inserted rows and call `setRowHeight`; connects `proxy.modelReset`, `proxy.layoutChanged` and the horizontal header's `sectionResized` for the message column to a single-shot 0 ms debounced `remeasure_all`), `geometry_for(entry: LogEntry) -> MessageGeometry` (cached by `entry.serial` for the current width), `row_height_for(entry: LogEntry) -> int` (`max(geometry.height + 2 * ROW_PAD_Y, MIN_ROW_HEIGHT)`), `remeasure_all() -> None`, `clear_cache() -> None`, `measure_count: int` (layout measurements, for tests). The width used is `view.columnWidth(message_column) - 2 * ROW_PAD_X`.
- **Connection order contract:** `RowHeightSync.attach()` must run before `ScrollAnchor.attach()` (Task 11) so heights exist when the anchor sums them.

- [ ] **Step 1: Failing tests** (qtbot, a 1,000-entry model through the proxy): `test_insert_measures_only_inserted_rows` (`measure_count` grows by the inserted count, not by 1,000, and `view.rowHeight(0)` is set when `rowsInserted` returns, before the event loop turns); `test_resize_remeasures_once_after_debounce` (shrink the column, `qtbot.waitUntil` every row height equals `row_height_for`; `measure_count` grew by at most 1,000); `test_narrow_rows_are_taller_than_wide_rows`; `test_cache_is_keyed_by_serial_not_object_id` (two distinct entries given the same serial after a cap, heights follow the entry that holds the serial; plus a replaced entry with a new serial is re-measured); `test_cache_clears_when_it_exceeds_2000_entries`; `test_every_row_has_at_least_min_height`; `test_geometry_for_returns_the_cached_object_for_the_same_serial_and_width`.
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement `RowHeightSync`** per the interface.
- [ ] **Step 4:** Tests PASS; ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(logs): RowHeightSync sets explicit row heights`.

---

### Task 8: `LogRowDelegate` and column painters

**Files:**
- Create: `oeapp/ui/dialogs/log_row_painters.py` (`RowChrome`, `TimestampPainter`, `LevelBadgePainter`, `MessagePainter`, `LoggerPainter`), `oeapp/ui/dialogs/log_row_delegate.py`
- Test: Create `tests/test_log_row_delegate.py`

**Interfaces:**
- Consumes: `LogEntry`; `MessageGeometry`, `PlacedItem`, `ROW_PAD_X`, `MIN_ROW_HEIGHT` (Task 6); `RowHeightSync.geometry_for` and `row_height_for` (Task 7); `theme().current() -> Palette`.
- Produces painters with `paint(painter: QPainter, rect: QRect, entry: LogEntry, palette: Palette) -> None`; `MessagePainter.paint` takes an extra `geometry: MessageGeometry` argument. `RowChrome.paint(painter, row_rect, palette, *, selected: bool, hovered: bool, first_column: bool)` draws the background (`row_hover` when hovered; accent at alpha 31 when selected), the 3 px accent bar in the first column, and the 1 px `divider` bottom line.
- Produces: `class LogRowDelegate(QStyledItemDelegate)` (`parent: QTableView | None`, `sync: RowHeightSync`) with `GAP: Final = 14`, `BAR_WIDTH: Final = 3`, `FILL_ALPHA: Final = 31`, `set_hover_row(row: int) -> None`, `paint(...)`, `sizeHint(...)` (Message: `QSize(0, sync.row_height_for(entry))`; Timestamp, Level, Logger: `QSize(0, MIN_ROW_HEIGHT)`), `helpEvent(...)` (full Logger text as a tooltip when elided), and `refresh() -> None` (drops fonts built at paint time and repaints the viewport). Text is inset `ROW_PAD_X` at the row's outer edges and `GAP / 2` at inner column edges (see Task 11's widths).

- [ ] **Step 1: Failing tests** (render each column into a `QImage` through `delegate.paint`, in both palettes via the theme switch used in `tests/test_theming.py`): `test_info_badge_uses_chip_background_and_muted_text`; `test_debug_badge_uses_chip_background_and_faint_text`; `test_warning_badge_uses_accent_text_on_accent_tint`; `test_error_and_critical_badges_use_danger`; `test_bare_entry_paints_dash_badge`; `test_selected_row_has_accent_bar_3px_and_12pct_fill` (sample pixels at x=1 and x=10 of column 0); `test_hover_row_uses_row_hover_background`; `test_row_divider_is_the_bottom_pixel_row`; `test_timestamp_date_muted_time_secondary` (pixel scan for `muted` and `text_secondary`); `test_logger_is_right_aligned_and_elided_with_tooltip`; `test_message_event_name_uses_text_primary_and_key_muted`; `test_link_item_is_accent_and_underlined`; `test_size_hint_message_is_synced_height_and_others_are_min_height`; `test_refresh_repaints_with_new_palette` (switch theme, call `refresh()`, a sampled pixel changes to the other palette's colour).
- [ ] **Step 2:** Run the file. Expected: FAIL.
- [ ] **Step 3: Implement `RowChrome` and `TimestampPainter`**: date text in `muted`, time in `text_secondary`, monospace 12 pt, split at the first space; the raw text when unparseable.
- [ ] **Step 4: Implement `LevelBadgePainter`**: Inter 11 pt semibold, letter-spacing 4 %, radius 5, padding 2 by 7; fixed 0x26-alpha tints; DEBUG `faint` on `chip`, INFO `muted` on `chip`, WARNING accent text on accent tint, ERROR and CRITICAL `danger` on danger tint, `—` (no level) `faint` on `chip`.
- [ ] **Step 5: Implement `MessagePainter` and `LoggerPainter`**: draw each `PlacedItem` with `QTextLayout.draw` and format ranges (event `text_primary`; key `muted`, value `text_secondary`; a `LINK` item in `accent`, underlined); Logger monospace 11.5 pt `muted`, right-aligned, elided on the right. Cells align on the first line's baseline: the other columns' text baselines are placed on the first Message line's baseline.
- [ ] **Step 6: Implement `LogRowDelegate`** wiring the painters, `set_hover_row`, `sizeHint`, `helpEvent` and `refresh`. All fonts use `setFamilies([primary, OE_FAMILY])`.
- [ ] **Step 7:** Tests PASS; ruff, mypy, napoleon gate.
- [ ] **Step 8: Commit** `feat(logs): row delegate and column painters`.

---

### Task 9: `ToggleSwitch`, `LevelMenuButton`, `LogToolbar`, `LogStatusBar`

**Files:**
- Create: `oeapp/ui/toggle_switch.py`, `oeapp/ui/dialogs/log_toolbar.py` (`LevelMenuButton`, `LogToolbar`, `LogStatusBar`)
- Test: Create `tests/test_toggle_switch.py`, `tests/test_log_toolbar.py`

**Interfaces:**
- Produces `class ToggleSwitch(QAbstractButton)`: `__init__(text: str, parent: QWidget | None = None)`; checkable; `sizeHint` is the 30 by 18 track plus an 8 px gap plus the text width; paints the track (radius 9; off `input_border`, knob `muted`; on `accent`, knob `on_accent`), a 12 px knob, a focus ring, the label in `text_secondary`; Space toggles; a click on the label toggles; `accessibleName` equals the text.
- Produces `class LevelMenuButton(QToolButton)`: `LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR")`, `level_changed = Signal(str)`, `level() -> str` (upper-case), `set_level(name: str) -> None` (case-insensitive; unknown names are ignored); menu entries "Debug and above", "Info and above", "Warning and above", "Error and above" as exclusive checkable actions; paints a muted `Level:` then the value in `text_primary` and a chevron.
- Produces `class LogToolbar(QFrame)`: padding 12 by 16, 10 px between items, a 1 px `divider` bottom border, and a thin vertical divider between the level button and the switches; attributes `search_input: QLineEdit` (placeholder `Filter messages…`, height 36, max width 360, leading search icon retinted on `theme().changed` as `RememberedFilterBar` does), `level_button: LevelMenuButton`, `live_btn: ToggleSwitch` ("Live", checked), `local_time_btn: ToggleSwitch` ("Local time"), `export_btn: QPushButton` ("Export…", `variant="secondary"`, right-aligned); signal `filter_changed = Signal(str, str)` (text, level name) on text or level change.
- Produces `class LogStatusBar(QFrame)`: height 30, panel background, 1 px top divider; `set_live(live: bool) -> None` shows a `positive` dot and "Live — new entries appear at the top", or "Paused" with no dot.

- [ ] **Step 1: Failing tests:** `test_switch_toggles_on_space_and_click_and_label_click`; `test_switch_colours_off_and_on` (render to `QImage`; track pixel equals `input_border` off and `accent` on; knob pixel `muted` off and `on_accent` on; both themes); `test_switch_size_hint_track_is_30x18`; `test_level_button_default_is_info_and_emits_on_change`; `test_level_button_offers_four_options_and_set_level_is_case_insensitive`; `test_toolbar_filter_changed_emits_text_and_level`; `test_toolbar_placeholder_height_and_max_width`; `test_toolbar_padding_and_spacing` (contents margins 16/12/16/12, spacing 10); `test_status_bar_live_and_paused_text_and_height`.
- [ ] **Step 2:** Run both files. Expected: FAIL.
- [ ] **Step 3: Implement `ToggleSwitch`.**
- [ ] **Step 4: Implement `LevelMenuButton`.**
- [ ] **Step 5: Implement `LogToolbar` and `LogStatusBar`**, the toolbar following `RememberedFilterBar._build_search` for the field and its icon.
- [ ] **Step 6:** Tests PASS; ruff, mypy, napoleon gate.
- [ ] **Step 7: Commit** `feat(logs): toggle switch, level menu, toolbar and status bar`.

---

### Task 10: `LogEntryDialog`

**Files:**
- Create: `oeapp/ui/dialogs/log_entry_dialog.py`
- Modify: `oeapp/themes/default.qss` (a `QDialog#log_entry_dialog` block)
- Test: Create `tests/test_log_entry_dialog.py`; add the dialog to `tests/test_dialog_theme_inheritance.py` if that file enumerates dialogs

**Interfaces:**
- Consumes: `LogEntry` (`details`, `fields`, `export_line`, `timestamp_text`, `level_text`), `LevelBadgePainter` colours (Task 8), `ScreenFit`.
- Produces: `class LogEntryDialog(QDialog)` with `__init__(entry: LogEntry, parent: QWidget | None = None, *, local_time: bool = False)`, object name `log_entry_dialog`, title "Log entry", `copy_text() -> str` (each detail's full text, joined by a blank line), `copy_button: QPushButton` (`variant="secondary"`), `close_button: QPushButton` (`variant="primary"`), and `detail_views: dict[str, QPlainTextEdit]` keyed by the detail key.

- [ ] **Step 1: Failing tests:** `test_dialog_shows_full_traceback_text` (a record with a multi-line `exception`; `detail_views["exception"].toPlainText()` equals the full text); `test_two_details_get_two_views_and_copy_joins_them`; `test_header_shows_level_timestamp_logger_and_event`; `test_local_time_flag_changes_timestamp_text`; `test_long_lines_scroll_instead_of_wrapping` (`lineWrapMode() == NoWrap`, read-only); `test_copy_button_puts_detail_text_on_the_clipboard`; `test_dialog_fits_1280x720`; `test_close_button_closes`; `test_entry_without_details_shows_fields_only` (no views).
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_log_entry_dialog.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `LogEntryDialog`** per D10: header with the level badge (reuse the `LevelBadgePainter` colours through a small QLabel-free paint helper or a pixmap), timestamp, logger, event name; ordinary fields as muted key and monospace value rows; one read-only monospace `QPlainTextEdit` per detail with its key above it; footer buttons; size via `ScreenFit.for_widget(self).default_geometry(760, 520)`; fonts with `setFamilies([primary, OE_FAMILY])`.
- [ ] **Step 4: Add the QSS block** `QDialog#log_entry_dialog ...` (panel backgrounds, `$divider` borders, `QPlainTextEdit` on `$input` background with a `$input_border` border and radius 8; no font rules).
- [ ] **Step 5:** Tests PASS; ruff, mypy, napoleon gate; `tests/test_theming.py` still green.
- [ ] **Step 6: Commit** `feat(logs): Log entry dialog for exceptions and stacks`.

---

### Task 11: Rebuild `LogViewerDialog` on the new parts

**Files:**
- Create: `oeapp/ui/dialogs/log_table_view.py` (`LogTableView`), `oeapp/ui/dialogs/log_scroll_anchor.py` (`ScrollAnchor`)
- Modify: `oeapp/ui/dialogs/log_viewer.py` (rewrite `build`, use `LogTail`; keep `get_log_file_path` imported at module level so the tests' monkeypatch target `oeapp.ui.dialogs.log_viewer.get_log_file_path` stays valid), `oeapp/themes/default.qss` (scoped block)
- Test: modify `tests/test_log_viewer.py`

**Interfaces:**
- Consumes: Tasks 3 to 9 outputs.
- Produces `LogTableView(QTableView)`: `selected_entries() -> list[LogEntry]` (display order, newest first), `copy_selected() -> None` (puts `"\n".join(e.export_line() ...)` on the clipboard), handles `QKeySequence.Copy`; `detail_requested = Signal(object)` (a `LogEntry`) emitted on a click on a `LINK` item, a double-click on a row with details, and Enter or Return on the selected row with details (never for rows without details); `mouseMoveEvent` shows the pointing-hand cursor over a link (`MessageLayout.hit_link`); configures `setShowGrid(False)`, no alternating colours, no frame, `setWordWrap(False)`, `setSortingEnabled(False)`, vertical header hidden, horizontal header not clickable with no sort indicator, `ScrollPerPixel`, `SelectRows`, extended selection, no edit triggers, mouse tracking.
- Produces `ScrollAnchor(view: LogTableView, proxy: LogFilterProxy)` with `attach() -> None`: captures the vertical scrollbar value in `rowsAboutToBeInserted`; in `rowsInserted`, only when the captured value is above 0 and the insert is at proxy row 0, adds the summed `view.rowHeight(r)` of the inserted rows, clamped, re-applied after a 0 ms single-shot if the maximum has not yet grown. It ignores `rowsInserted` caused by filter changes (the dialog resets the scroll to the top for those).
- Produces on `LogViewerDialog` (name, constructor and non-modal behaviour unchanged): object name `logs_dialog`; `toolbar: LogToolbar`, `status_bar: LogStatusBar`, `table_view`, `model`, `proxy`; attributes `search_input`, `live_btn`, `local_time_btn`, `export_btn` aliased from the toolbar; `level_name -> str` and `set_level(name: str) -> None` replacing `level_combo`; `_write_log_line(f, log)` uses `LogEntry.export_line()`.
- Column widths (Qt widths = content width plus the row padding, matching the mockup's 190 / 70 / remaining / 170 content widths): Timestamp `max(190, advance("2026-12-11 19:14:33.015599") in the 12 pt fixed font) + 23`, Level `70 + 14`, Logger `170 + 23`, Message stretches; the dialog minimum width keeps Message at least 240 px wide.

- [ ] **Step 1: Failing tests** (update the existing dialog tests: `level_combo.setCurrentText(x)` → `set_level(x)` with "and above" semantics; `live_btn.text()` assertions → `live_btn.isChecked()` and the status bar text): `test_object_name_and_default_geometry_fits_1280x720`; `test_header_text_and_static_arrow` (`Timestamp (UTC) ▾`; `(local)` when Local time is on; header not clickable); `test_columns_fixed_widths_and_timestamp_fits_text` (replaces `test_dialog_geometry_clamped_and_timestamp_column_fits`; the Timestamp width is at least the mono advance plus 23); `test_live_toggle_updates_status_text`; `test_dialog_with_only_bare_records_shows_them`; `test_empty_and_missing_log_file_show_no_rows`; `test_copy_puts_export_lines_in_display_order` (raw timestamp even with Local time on); `test_row_height_sync_attaches_before_scroll_anchor` (connection order); `test_scroll_anchor_holds_view_when_scrolled_and_new_rows_arrive` (500 rows, scroll to a middle row, append 5 via `update_logs`, the same entry's `visualRect().top()` unchanged within 1 px); `test_scroll_anchor_does_nothing_at_top`; `test_hidden_insert_does_not_move_view`; `test_filter_or_level_change_scrolls_to_top`; `test_export_text_is_byte_identical_to_pre_change_format` (a literal expected file for sorted-key records, `logger=` mid-line, a `warn` level and a bare record); `test_live_update_keeps_selection`; `test_link_click_opens_entry_dialog` (monkeypatch `oeapp.ui.dialogs.log_viewer.LogEntryDialog` with a recorder; `QTest.mouseClick` at the link rect centre); `test_double_click_row_with_exception_opens_dialog`; `test_enter_on_selected_row_with_exception_opens_dialog`; `test_row_without_exception_ignores_double_click_and_enter`; `test_single_click_on_the_summary_only_selects`; `test_link_shows_pointing_hand_cursor`; `test_dialog_receives_local_time_state`; `test_theme_switch_while_open_repaints_and_remeasures`.
- [ ] **Step 2:** Run `.venv/bin/pytest tests/test_log_viewer.py -v`. Expected: FAIL on the new tests.
- [ ] **Step 3: Implement `LogTableView`.**
- [ ] **Step 4: Implement `ScrollAnchor`.**
- [ ] **Step 5: Rewrite `LogViewerDialog.build`** (toolbar, table view with `LogRowDelegate` and `RowHeightSync` attached before `ScrollAnchor`, status bar, column widths as above, `ScreenFit.for_widget(self).default_geometry(920, 620)` in `showEvent`, header font set in code on the header and its viewport as `RememberedAnnotationsDialog` does around lines 303 to 321: 11 pt semibold, `AllUppercase`, `PercentageSpacing` 108).
- [ ] **Step 6: Wire behaviour:** connect `LogTableView.detail_requested` to a slot that opens `LogEntryDialog(entry, self, local_time=self.local_time_btn.isChecked())` with `exec()`; `LogTail(get_log_file_path())` for `load_initial_logs` and `update_logs` (`reloaded=True` calls `set_logs`, else `add_logs`); the 2000 ms `QTimer` and Live skip as today; hover via `entered`, `viewportEntered` and a viewport `Leave` filter to `LogRowDelegate.set_hover_row`; `theme().changed` to a slot that calls `delegate.refresh()`, `RowHeightSync.clear_cache()` and `remeasure_all()`; `set_level` and `level_name`; filter and level changes scroll to the top.
- [ ] **Step 7: Add the QSS block** `QDialog#logs_dialog ...` to `oeapp/themes/default.qss`, modelled on the `remembered_dialog` rules (default.qss lines about 855 to 935): toolbar and status bar panel background (`$toolbar`) with 1 px `$divider` borders; filter field radius 9 and accent focus border; `QTableView` transparent, no border, `outline: none`, `show-decoration-selected: 0`; `::item`, `::item:hover` and `::item:selected` transparent with zero padding; header `::section` panel background, bottom `$divider`, `$muted`, `padding`, arrow `image: none`; the scrollbar rules. No font rules (`test_template_has_no_font_rules` must stay green).
- [ ] **Step 8:** Tests PASS (whole `tests/test_log_viewer.py`, `tests/test_dialog_theme_inheritance.py`, `tests/test_theming.py`); ruff, mypy, napoleon gate.
- [ ] **Step 9: Real-execution check.** Launch with `make dev` (or `.venv/bin/python -m oeapp.main`), open **View → View Logs**, and capture the window at 1280 by 720 in dark and light with a real log. Compare spacing, type and colours with the artboards `Logs` and `LogsLight`; check a long path wraps, `The Institutes of Polity (2)` stays one pair, Old English text shows no boxes, Live, Local time, Level, Filter, Export and ⌘C work, and scrolling away while Live is on keeps position. Save screenshots to the scratchpad and list any deviation.
- [ ] **Step 10: Commit** `feat(logs): Scriptorium Application Logs window`.

---

### Task 12: Help topics

**Files:**
- Modify: `oeapp/help/topics/troubleshooting.md` (the "Log Viewer" section near lines 96 to 108), `oeapp/help/topics/keybindings.md` (add ⌘C / Ctrl+C in the Logs window; line 35 says "Window > View Logs", the menu is **View → View Logs**, fix it); rebuilt: `oeapp/help/assets/*.html` and the macOS help bundle via `make help-assets`
- Test: the existing `tests/test_help_*.py` must pass

**Interfaces:** none.

- [ ] **Step 1:** Rewrite the Log Viewer section: open with **View → View Logs**; newest entries first (fixed order, the header is not sortable); the toolbar (the filter matches the event name, fields and logger; the **Level** menu; the **Live** and **Local time** switches; **Export…**); Message shows the event name then `key=value` fields; an exception or stack shows its first and last lines with a **View traceback** link, and the link, a double-click on the row, or Enter opens the full text in a dialog; **Paused** means Live is off; ⌘C / Ctrl+C copies the selected rows as the exported text; remove the "Click a column header to change the sort order" line. Add the shortcut and fix line 35 in `keybindings.md`.
- [ ] **Step 2:** Run `make help-assets`; `git status --short` shows only the expected topic and bundle files.
- [ ] **Step 3:** Run `.venv/bin/pytest tests -k help -q`. Expected: PASS.
- [ ] **Step 4: Commit** `docs(help): Application Logs window`.

---

### Task 13: Full verification

**Files:** `doc/source/architecture/adr_0038_scriptorium_logs_window.rst` (status), others only if a failure needs a fix.

- [ ] **Step 1:** Run `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`. Expected: no failures beyond the pre-existing list from Task 1 (state the counts).
- [ ] **Step 2:** Run `.venv/bin/ruff check oeapp tests`, `.venv/bin/ruff format --check oeapp tests`, `.venv/bin/mypy oeapp`, `make napoleon-gate`. Expected: no new reports.
- [ ] **Step 3:** Mutation spot checks (restore after each, then rerun green): flip the proxy comparison to ascending; drop the `rank() is None` pass in `filterAcceptsRow`; set `GAP_X` to 0; remove the `rowsInserted` anchor adjustment; make `export_line` use `level_text`. Each must fail at least one test.
- [ ] **Step 4:** Run `graphify update .` and `.venv/bin/python -m sphinx -b html doc/source doc/build -q` (the ADR renders and the toctree resolves).
- [ ] **Step 5:** Re-run the Task 11 Step 9 real-execution check on the final commit. Produce the evidence report required by the `gauntlet` skill (Tier 2).
- [ ] **Step 6:** Change ADR 0038 `:Status:` from Proposed to Accepted. Commit any fixes and this change; do not push.
