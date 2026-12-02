# F10 Test Ownership and Failure-Path Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every test one owner module, and give each in-scope uncovered failure branch a test that fails when the branch is removed.

**Architecture:** Test-only change. A scratch script (Appendix A, never committed) derives targets from coverage data and proves no executed line was lost. Reorganisation tasks (T3-T7) run before gap tasks (T8-T17) so new tests land in their final owner files. T18 is the boot test; T19 is final verification.

**Tech Stack:** pytest, `coverage` 7.17 (no `pytest-cov`), PySide6 offscreen, SQLAlchemy, `ast`.

**Spec:** `doc/source/architecture/adr_0024_test_ownership_and_failure_path_coverage.rst` (Accepted 2026-12-02, revised after the plan review). Trello card `i84WdtPM`; follow-up card `7LLk4ZA5` owns the other ~80 uncovered sites.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; `/usr/bin/cd`, never bare `cd`; `source .venv/bin/activate` before Python work.
- `S` below means the session scratchpad directory. Baseline/final command, identical both times: `COVERAGE_FILE=$S/.coverage QT_QPA_PLATFORM=offscreen .venv/bin/python -m coverage run --source=oeapp -m pytest -q -p no:cacheprovider`, then `COVERAGE_FILE=$S/.coverage .venv/bin/python -m coverage json -q -o $S/<name>.json`. Line coverage, no `--branch`.
- Baseline: 1901 passed, 1 skipped; 87% total; 123 `tests/test_*.py` files; 40 in-scope sites.
- Edits: tests, the `omit` entry in `pyproject.toml`, and the three docs files committed in T1. No production change. No committed script, no new dependency, no mutation tool, no `pytest-randomly`/`pytest-xdist`.
- Do not weaken, delete or skip a test except under ADR D3.
- A test fakes external boundaries only (filesystem errors, `subprocess`, `platform`, the clock, `QMessageBox`, injected collaborator services, library exceptions). It never replaces a function of the unit under test. Assert behaviour: `type(exc) is X` (not `isinstance`), `__cause__` type, DB state, spied calls, signals. Do not copy message text; use ADR 0023 constants where they exist.
- Mutant protocol (every gap task): mutate one production file with no other edit; observe at least one test fail; restore with `git checkout -- <file>` and confirm `git diff --exit-code -- <file>`; rerun green. Mutant line numbers in this plan are from 2026-12-02: re-read the file and re-derive the exact line before mutating. Never leave a mutant in place.
- Start of every gap task: run `sites $S/<latest>.json <file>` for the touched production file and reconcile with the task's table; stop and report if they differ.
- After every task: run the full suite (baseline command, `-q`); no new failure.
- Quality gates after the last edit of each task that touched Python: `ruff check` and `ruff format --check` and `.venv/bin/mypy` on touched files. `make napoleon-gate` runs in T19.
- Do not rename or move a file another test imports from without updating importers (`grep -rn "from tests\." tests`). Known importers: `test_headings` (by `test_migration_heading_role`, `test_refusals`), `test_migration_backup_restore` (by `test_migration_flow`).
- Commit with explicit `git add <paths>`; never `git add -A` or `git add tests` (unrelated `graphify-out/` changes exist). Work happens on branch `test/f10-ownership-and-failure-paths`, created in T1. Plan approval authorises these commits; it does not authorise pushing or a PR.
- Defects a test exposes are filed (named in the commit message), not fixed. Dead handlers are recorded with a reason and exempted.

## Review Focus

- A merge or drop silently loses an assertion although executed lines do not fall (T3-T7): compare case counts and assertions per test.
- A mutant left in production source after an interrupted task (all gap tasks): every task ends with `git diff --exit-code` on the mutated file.
- A trigger that cannot reach its branch (T9, T10, T17): every gap test must be shown, by trace or coverage, to execute its target line before the mutant step.
- The boot test writes real user preferences or hangs on a modal dialog (T18): the QSettings IniFormat redirect and the stubbed startup dialog are part of the test.
- An assertion on exception type alone survives the mutant (T11, T13): assert `type(exc) is ...` and `__cause__`.

---

### Task 1: Branch, docs commit, scratch tool, baseline

**Files:**
- Modify: `pyproject.toml` (add `[tool.coverage.run]` with `omit = ["oeapp/types.py"]`; the table does not exist today)
- Commit (already written, uncommitted): `doc/source/architecture/adr_0024_test_ownership_and_failure_path_coverage.rst`, `doc/source/architecture/index.rst`, `docs/superpowers/plans/2026-12-02-f10-test-ownership-and-failure-paths.md`
- Create (scratch only, not in the repo): `$S/failure_sites.py` from Appendix A

- [ ] **Step 1:** `git switch -c test/f10-ownership-and-failure-paths`
- [ ] **Step 2:** Write `$S/failure_sites.py` from Appendix A. Run `.venv/bin/python $S/failure_sites.py compare X.json X.json` after the baseline exists → exit 0.
- [ ] **Step 3:** Run the baseline command with `<name>=baseline`. Expected: `1901 passed, 1 skipped`. Record `.venv/bin/pytest --collect-only -q | tail -1` and per-file case counts for `test_token.py`, `test_token_create.py`, `test_token_update.py`, `test_sentence_card_selection.py`, `test_hierarchy_models.py`, `test_annotation_copy_paste.py` into `$S/baseline_collected.txt`.
- [ ] **Step 4:** `.venv/bin/python $S/failure_sites.py sites $S/baseline.json oeapp/services/import_export.py oeapp/services/backup.py oeapp/services/pdf_engine.py oeapp/services/migration.py oeapp/ui/dialogs/note_dialog.py oeapp/commands/annotation.py oeapp/models/project.py` → `TOTAL 40` (14, 5, 6, 7, 4, 3, 1). Different count: stop and report.
- [ ] **Step 5:** Add the `omit` entry. `COVERAGE_FILE=$S/.coverage .venv/bin/python -m coverage report` still runs.
- [ ] **Step 6: Commit** `git add doc/source/architecture/adr_0024_test_ownership_and_failure_path_coverage.rst doc/source/architecture/index.rst docs/superpowers/plans/2026-12-02-f10-test-ownership-and-failure-paths.md pyproject.toml && git commit -m "docs: ADR 0024 and F10 plan; omit types.py from coverage"`

### Task 2: Document the ownership convention

**Files:** Modify `tests/conftest.py` (module docstring only).

- [ ] **Step 1:** Extend the docstring with ADR 0024 D2 in seven lines or fewer (owner = module whose behaviour the assertions pin; `test_<module>.py`; `_<family>` split when large; hierarchy cohort; no `*_bug`/`*_repro*`/`*_robustness` files; behaviour/seam suites allowed if they restate no owner; rule governs new tests and touched files) and the D3 guideline (tests differing only in literals are parametrized). Reference `adr_0024`.
- [ ] **Step 2:** `.venv/bin/ruff check tests/conftest.py && .venv/bin/mypy tests/conftest.py`; full suite → green.
- [ ] **Step 3: Commit** `git add tests/conftest.py && git commit -m "docs: document test ownership rule in conftest"`

### Task 3: Fold `TestTokenize` into `test_token.py`

**Files:** Modify `tests/test_token.py` (tokenize tests at ~350-376), `tests/test_token_create.py` (`TestTokenize` at ~12-100).

- [ ] **Step 1: Inventory.** Record test names and input literals in both `TestTokenize` classes; list fixture/helper names defined in both files and resolve collisions. Copy literals from the files; do not invent any.
- [ ] **Step 2:** Build one parametrized `TestTokenize.test_tokenize_cases` in `test_token.py` with one id per distinct input/expected pair, using `==`: the four exact duplicates (`"Se cyning"`, `""`, `"   "`, `"þā ðæt"`) once each; `"Se cyning wæs."` → `["Se","cyning","wæs"]` (this subsumes `test_token.py`'s weaker `in` version, which is dropped); every other distinct case from `test_token_create.TestTokenize` kept. Merge `test_tokenize_standalone_hyphen` and `test_tokenize_hyphen_with_spaces` into one parametrized test with both inputs.
- [ ] **Step 3:** Delete `TestTokenize` from `test_token_create.py`.
- [ ] **Step 4: Verify.** The set of (input, expected) pairs before = after, minus only the dropped weaker duplicate; write the before/after pair counts in the commit body. `.venv/bin/pytest tests/test_token.py tests/test_token_create.py -q` → pass. Run baseline command (`name=t3`); `compare $S/baseline.json $S/t3.json` (all files) → exit 0, or each reported lost line is investigated (rerun once; report any real loss).
- [ ] **Step 5: Commit** `git add tests/test_token.py tests/test_token_create.py && git commit -m "test: one owner for Token.tokenize cases"`

### Task 4: Fold `test_annotation_shift_bug.py` into `test_token_update.py`

**Files:** Delete `tests/test_annotation_shift_bug.py` (5 tests, at lines 9, 66, 116, 142, 171). Modify `tests/test_token_update.py` (572 lines; stays one file — ADR D2.2 says "may split"; it ends near 790 lines and later tasks add more; record this in the commit body).

- [ ] **Step 1:** Confirm no importers (`grep -rn annotation_shift_bug tests`). Confirm by reading that each test drives `sentence.update(...)` and asserts on `Token.list` and annotation retention (behaviour = `Token.update_from_sentence`). List fixtures/helpers in both files; the destination file uses the `project_and_sentence` fixture, the old file uses `create_test_project`/`create_test_sentence`: keep each test's own setup.
- [ ] **Step 2:** Move the five tests into class `TestAnnotationFollowsTokenIdentity` in `test_token_update.py`, renamed for behaviour (for example `test_inserting_a_token_keeps_later_annotations_on_their_words`); keep bodies and assertions; original bug description goes in each docstring.
- [ ] **Step 3: Verify.** Case count of `test_token_update.py` = baseline + 5. Full suite green; baseline command (`name=t4`); `compare $S/baseline.json $S/t4.json` all files → exit 0 or explained.
- [ ] **Step 4: Commit** `git add tests/test_token_update.py tests/test_annotation_shift_bug.py && git commit -m "test: move annotation-shift regressions into test_token_update"`

### Task 5: Fold the SentenceCard regression trio into `test_sentence_card_selection.py`

**Files:** Delete `tests/test_user_repro_clicks.py` (43 lines), `tests/test_selection_edges.py` (37), `tests/test_token_selection_robustness.py` (139). Modify `tests/test_sentence_card_selection.py` (155; defines `MockSentenceCard`; ends ~370).

- [ ] **Step 1:** `grep -rn "user_repro_clicks\|selection_edges\|token_selection_robustness" tests` → none. Confirm each moved test drives `SentenceCard` and asserts on selection. List fixtures/helpers in all four files and resolve collisions.
- [ ] **Step 2:** Move each test under a behaviour name (for example `test_clicking_every_token_of_a_long_sentence_selects_it`), preserving assertions and the long Old English literal; docstring names its origin.
- [ ] **Step 3: Verify.** Case count of `test_sentence_card_selection.py` = baseline + moved; under 500 lines. Full suite; `name=t5`; `compare` all files → exit 0 or explained.
- [ ] **Step 4: Commit** `git add tests/test_sentence_card_selection.py tests/test_user_repro_clicks.py tests/test_selection_edges.py tests/test_token_selection_robustness.py && git commit -m "test: move SentenceCard regression files into the selection suite"`

### Task 6: Hierarchy model merge; delete `test_cursor_behavior.py`

**Files:** Modify `tests/test_hierarchy_models.py` (91 lines). Delete `tests/test_hierarchy_model_methods.py` (155), `tests/test_cursor_behavior.py` (44).

- [ ] **Step 1:** Confirm no importers of either deleted file; list and de-collide fixtures/helpers.
- [ ] **Step 2:** Append the `test_hierarchy_model_methods.py` tests to `test_hierarchy_models.py` with assertions unchanged; merge module docstrings. `test_hierarchy_commands.py` and `test_sentence_card_hierarchy.py` are untouched.
- [ ] **Step 3:** Delete `test_cursor_behavior.py` (ADR O3).
- [ ] **Step 4: Verify.** Merged file case count = sum of the two. Full suite; `name=t6`; `compare` all files → exit 0 or explained.
- [ ] **Step 5: Commit** `git add tests/test_hierarchy_models.py tests/test_hierarchy_model_methods.py tests/test_cursor_behavior.py && git commit -m "test: one hierarchy model suite; drop Qt-only cursor test"`

### Task 7: Screen copy-only annotation tests

**Files:** Modify `tests/test_annotation_copy_paste.py` (12 tests, 359 lines).

- [ ] **Step 1:** For `test_copy_annotation_success` (55), `test_copy_annotation_copies_none_values` (91), `test_copy_annotation_stores_annotation_json` (131) against the paste tests (213, 245, 293, 327), and `test_paste_annotation_is_redoable` (245) against `test_paste_annotation_success_and_undo` (213): write a table `candidate | each assertion | made by | verdict` into the commit body.
- [ ] **Step 2:** Drop a candidate only when every one of its assertions is made by the overlapping test; otherwise parametrize it into that test with each case as an id. If nothing qualifies, change nothing and say so in the commit.
- [ ] **Step 3: Verify.** Case count change equals the dropped tests only. Full suite; `name=t7`; `compare` all files → exit 0 or explained.
- [ ] **Step 4: Commit** `git add tests/test_annotation_copy_paste.py && git commit -m "test: fold overlapping copy/paste annotation tests"` (skip if no change).

### Task 8: `Token.tokenize` leftover and hyphen branches

**Files:** Modify `tests/test_token.py`. Targets: `oeapp/models/token.py` 821, 836-847, 869.

Inputs traced on 2026-12-02 to reach the missed lines:

| id | input | expected | reaches |
|---|---|---|---|
| quote-only | `'."'` | `[]` | 821 |
| comma-before | `'x,ge-myndig'` | `["x","ge-myndig"]` | 836-847 |
| period-before | `'.ge-myndig'` | `[".","ge-myndig"]` | 836-847 |
| quote-before | `'"ge-myndig'` | `["ge-myndig"]` | 836-843 |
| quote-combo-before | `'."ge-myndig'` | `["ge-myndig"]` | 846 |
| period-quote-after | `'ge-myndig."'` | `["ge-myndig"]` | 869 |

- [ ] **Step 1:** Add `TestTokenize.test_tokenize_punctuation_around_hyphenated_words`, parametrized over the table with those ids.
- [ ] **Step 2:** Run → passes on current code. Run the baseline command (`name=t8`) and confirm 821, 836-847, 869 are executed (`coverage report --no-skip-covered --show-missing --include=oeapp/models/token.py`).
- [ ] **Step 3: Mutants** (re-derive lines): in `before_text` handling, change the comma/hyphen/quote skip `continue` (≈843) to `pass`; change the quote-combination skip `continue` (≈846) to `pass`; change the guarded `continue` at ≈869 to `pass`. Each fails at least one param. Line 821 is not mutated: its `continue` is equivalent to the later `else` branch (record this in the commit body).
- [ ] **Step 4: Commit** `git add tests/test_token.py && git commit -m "test: cover tokenize punctuation around hyphenated words"`. Defect note in the body: `'ge-myndig-"'` tokenizes to `["ge-myndig", '-"']`; a maintainer should decide whether that is intended.

### Task 9: `Token.update_from_sentence` exact-anchor and similarity reuse

**Files:** Modify `tests/test_token_update.py`. Targets: `token.py` 483-486 (exact-surface anchor in an equal-length replace window) and 502-525 (same-position reuse only if similarity ≥ `Token.REUSE_SIMILARITY_THRESHOLD` = 0.75, else a new token).

These branches are reachable only through `difflib` autojunk (ADR D4): a new-side list of 200 or more tokens containing a popular token. Verified shape: old sentence of about 250 words with a repeated token `x` roughly every 40 words; the new text edits around index 160 so that `new[160] = "zzzz"` and `new[161] = "x"`.

- [ ] **Step 1: Build a helper** `_long_sentence(words: list[str])` in the test file (fixture `project_and_sentence` is the file's pattern) and trace first (a throwaway script under `$S`, as in T8) to choose edits that reach 483-486, 502-506 and 515-525.
- [ ] **Step 2: Write tests** (each annotates a token with a distinguishing value, runs `Token.update_from_sentence`, asserts token ids and annotation values):
  - `test_exact_surface_in_a_replace_window_keeps_its_annotation_after_a_shift`
  - `test_similar_surface_in_a_replace_window_reuses_the_token` (ratio ≥ 0.75; token id unchanged)
  - `test_dissimilar_surface_in_a_replace_window_creates_a_new_token` (ratio < 0.75; old annotation not carried over)
- [ ] **Step 3:** Run → pass on current code; run `name=t9` and confirm 483-486 and 502-525 are executed. If a range cannot be reached, mark it dead-defensive in the commit body and exempt it; do not fake `difflib`.
- [ ] **Step 4: Mutants:** at ≈484 skip the `assignments[new_rel] = old_rel` assignment; at ≈511 change `>=` to `<`; at ≈512 remove the assignment. Each fails a named test.
- [ ] **Step 5: Commit** `git add tests/test_token_update.py && git commit -m "test: cover replace-opcode token reuse and similarity threshold"`

### Task 10: Note and idiom branches in `Token`

**Files:** Modify `tests/test_token_update.py`. Targets and findings (ADR D4):

| Lines | Decision |
|---|---|
| 625-626 | Test: a note with NULL token foreign keys (for example `note_type="sentence"`) is deleted by `update_from_sentence`. Pins current behaviour; defect note: such notes are deleted on every retokenize |
| 632-648 | Dead-defensive: `ondelete="CASCADE"` with `foreign_keys=ON` removes the note first; a note loaded beforehand raises `StaleDataError`. Exempt; file the `StaleDataError` as a defect note |
| 656-663 | Dead-defensive: matched blocks are monotone, a range cannot invert. Exempt |
| 682-710 | Test `Token._find_replacement_tokens_for_note` directly with plain stand-in objects (nearest new token by position; `(None, None)` when an old token is missing) — a pure helper, not a fake |
| 752-756 | Test `Token._update_idioms_for_token_changes` directly with an idiom whose `start_token_id` is absent from `original_orders`: the idiom is deleted and the returned messages list has exactly one entry |

- [ ] **Step 1:** Write `test_note_without_boundary_tokens_is_deleted`, `test_replacement_boundary_is_the_nearest_surviving_token`, `test_replacement_boundary_is_none_when_an_old_token_is_missing`, `test_idiom_with_unknown_boundary_tokens_is_deleted_with_one_message`.
- [ ] **Step 2:** Run → pass; `name=t10`; confirm 625-626, 682-710, 752-756 executed (632-648 and 656-663 remain, recorded as exempt).
- [ ] **Step 3: Mutants:** remove the `notes_to_delete.append(note)` at ≈625; replace `return None, None` at ≈688 with `pass`; remove `session.delete(idiom)` at ≈752; each fails a named test.
- [ ] **Step 4: Commit** `git add tests/test_token_update.py && git commit -m "test: cover note and idiom boundary handling in Token"` with the exemptions and defect notes in the body.

### Task 11: `import_export.py` failure paths

**Files:** Modify `tests/test_import_export.py`. One test per `ExceptHandler`/`Raise` node (14); generate the node list with `sites` and keep this table 1:1 with it. Every assertion is `type(exc) is ValueError` plus a `__cause__` assertion where a cause exists.

| Node(s) | Test | Trigger (boundary only) | Assertion |
|---|---|---|---|
| except 130 + raise 132 | `test_export_wraps_payload_validation_failure` | fake `ProjectExportPayload.model_validate` to raise a real `ValidationError` (`ValidationError.from_exception_data`) | `ValueError`, `__cause__` is `ValidationError`; no file written |
| except 152 + raise 154 | `test_export_wraps_write_failure` | path inside a nonexistent directory | `ValueError`, `__cause__` is `OSError` |
| except 262 + raise 267 | `test_corrupt_gzip_with_gzip_magic_is_rejected` | file `b"\x1f\x8b" + b"junk"` named `.json.gz` | `ValueError`, `__cause__` is `gzip.BadGzipFile` or `EOFError` (not `UnicodeDecodeError`) |
| except 274 + raise 276 | `test_non_utf8_content_is_rejected` | file `b"\xff\xfe\x00"` named `.json` | `ValueError`, `__cause__` is `UnicodeDecodeError` |
| except 329 + raise 340 | `test_unbuildable_chain_names_the_minimum_version` | `migration_service.revision_chain` raises `RuntimeError`; export version non-empty and different from the code version; injected metadata service returns `"1.2.0"` | `ValueError`, `__cause__` is that `RuntimeError`; the version string appears |
| raise 345 | `test_unbuildable_chain_without_a_minimum_is_incompatible` | same, metadata service returns `None` | `ValueError`; the minimum-version text is absent |
| except 372 | `test_transform_survives_an_unreadable_chain` | `migration_service.revision_chain` raises `KeyError` inside the transform path | import proceeds; data unchanged |
| raise 427 | `test_malformed_values_mapping_is_rejected` | point `FieldMappingService.FIELD_MAPPINGS_PATH` at a tmp JSON whose entry has `"values": "not-a-dict"`, chain contains that sha | `ValueError` |
| raise 582 | `test_paragraph_lookup_for_a_missing_project_raises` | `project_id=999999` | `ValueError` |

Nine rows cover the 14 nodes: five rows each span an `except` and its `raise` (10 nodes), and four rows are single nodes (345, 372, 427, 582). Every node maps to exactly one row; if `sites` lists a node that is not in this table, add a row.

- [ ] **Step 1:** Write the tests (read each site first for the exact trigger).
- [ ] **Step 2:** Run → pass; `name=t11`; `sites $S/t11.json oeapp/services/import_export.py` → `TOTAL 0`.
- [ ] **Step 3: Mutants** (one per node): each `raise ValueError(...)` → `pass`/`return`; each `except` type → `ZeroDivisionError`. Each fails a named test with a precise assertion. Record `node | mutant | failing test` in the commit body.
- [ ] **Step 4: Commit** `git add tests/test_import_export.py && git commit -m "test: cover import/export failure paths"`

### Task 12: `backup.py` failure paths

**Files:** Modify `tests/test_backup.py`. New tests go inside class `TestBackupService` (the `backup_service`, `temp_backup_dir`, `mock_db_path` fixtures are class-scoped there).

| Node | Test | Trigger (boundary only) | Assertion |
|---|---|---|---|
| except 348 `_collect_metadata` | `test_metadata_extraction_failure_falls_back_to_empty_metadata` | database file containing garbage bytes (real `DatabaseError` → `SQLAlchemyError`) | `projects == []`, `database_file_size == 0`, `migration_version is None` |
| except 365 `_prune_quietly` | `test_prune_failure_is_logged_and_does_not_raise` | `monkeypatch` `Path.unlink` to raise `OSError` | no exception; the new backup still exists |
| except 405 | `test_unreadable_metadata_sidecar_is_ignored` | invalid JSON sidecar | backup listed |
| except 417 | `test_backup_whose_stats_cannot_be_read_is_skipped` | `monkeypatch` `Path.stat` to raise `OSError` for one backup file | that backup absent, others listed |
| except 434 | `test_invalid_timestamp_in_sidecar_falls_back_to_mtime` | sidecar timestamp `"not-a-date"` | listed, time equals file mtime |

- [ ] **Steps 1-2:** Write; run → pass; `name=t12`; `sites` → none for this file.
- [ ] **Step 3: Mutants:** each `except` type → `ZeroDivisionError`; each fails a named test.
- [ ] **Step 4: Commit** `git add tests/test_backup.py && git commit -m "test: cover backup metadata and listing failure paths"`

### Task 13: `pdf_engine.py` failure paths

**Files:** Modify `tests/test_pdf_engine.py`. All use `monkeypatch`; `AENGLISC_TOOLKIT_TECTONIC_BINARY`/`_BUNDLE` are cleared first; resource paths come from a faked `get_resource_path` over a tmp tree.

| Node | Test | Trigger | Assertion |
|---|---|---|---|
| raise 64 | `test_unsupported_platform_raises` | `platform.system` → `"Plan9"` | `type(exc) is PDFEngineError` |
| raise 74 | `test_unsupported_architecture_raises` | `platform.system` → `"Darwin"`, `platform.machine` → `"mips"` | `PDFEngineError` |
| raise 93 | `test_resolve_rejects_missing_env_binary` | env binary → nonexistent path | `PDFEngineError` |
| raise 99 | `test_resolve_rejects_missing_env_bundle` | env binary → existing tmp file; env bundle → nonexistent | `PDFEngineError` |
| raise 127 | `test_missing_bundled_binary_without_path_fallback_raises` | no env vars; bundled binary absent (path from `_normalize_platform()`); `shutil.which` → `None` | `PDFEngineError` |
| raise 142 | `test_frozen_app_rejects_an_invalid_bundle` | `sys.frozen = True` via `monkeypatch.setattr(sys, "frozen", True, raising=False)`; binary present; bundle dir without `SHA256SUM` | `PDFEngineError` |

- [ ] **Steps 1-2:** Write; run → pass; `name=t13`; `sites` → none.
- [ ] **Step 3: Mutants:** each `raise PDFEngineError(msg)` → `pass`; each fails its own test (the six tests use different triggers, so a later raise does not mask an earlier one).
- [ ] **Step 4: Commit** `git add tests/test_pdf_engine.py && git commit -m "test: cover tectonic engine resolution failures"`

### Task 14: `migration.py` failure paths

**Files:** Modify `tests/test_migration_flow.py` (698, 832; uses its `flow` fixture) and `tests/test_migration_engine.py` (130, 597, 961; uses its local `_service(engine)` helper or tmp files; `flow` is not available there).

| Node | Test | Trigger | Assertion |
|---|---|---|---|
| except 698 `_backup_after_migration` | `test_a_failing_old_backup_cleanup_does_not_fail_the_migration` | `backup_service.cleanup_old_backups` raises `OSError` | migration reports success; error logged |
| except 832 `_restore_foreign_keys` | `test_failure_restoring_foreign_keys_is_logged_not_raised` | connection fake whose `exec_driver_sql` raises | no exception propagates |
| except 130 `MigrationMetadataService.versions` (runtime read, in scope) | `test_unreadable_versions_file_reads_as_none` | `MIGRATION_VERSIONS_PATH` → file with invalid JSON | `versions is None` |
| raise 597 `MigrationService.create` | `test_create_raises_when_alembic_returns_no_revision` | fake `alembic.command.revision` → `None` | `type(exc) is MigrationCreationFailed` |
| raise 961 `extract_revision_id` | `test_extract_revision_id_raises_when_absent` | tmp `.py` without `revision =` | `type(exc) is KeyError` |

Exempt (recorded in the commit body): 164 (`except KeyError` around `dict.get`, cannot fire; follow-up removes it) and 233 (`FieldMappingService.mapping`, repo-metadata tooling, ADR O2). 130 is in scope because ADR O2 excludes only `MigrationMetadataService.update` and `FieldMappingService`.

- [ ] **Steps 1-2:** Write; run → pass; `name=t14`; `sites` for `migration.py` → only 164 and 233.
- [ ] **Step 3: Mutants:** each `except` type → `ZeroDivisionError` / each `raise` → `pass`; each fails a named test.
- [ ] **Step 4: Commit** `git add tests/test_migration_flow.py tests/test_migration_engine.py && git commit -m "test: cover migration cleanup, metadata and creation failures"`

### Task 15: `commands/annotation.py` failure returns

**Files:** Create `tests/test_annotation_commands.py` (mirrors the `test_paragraph_commands.py` precedent; `ApplyRememberedAnnotationsCommand` and `ApplyAnnotationPropagationCommand` are tested today only incidentally in `test_commands.py`, `test_stack_maintenance.py`, `test_undo_command.py`).

| Node | Test | Trigger | Assertion |
|---|---|---|---|
| except 328 `ApplyRememberedAnnotationsCommand.undo` | `test_remembered_apply_undo_returns_false_when_restore_fails` | `before` lacks a target token id | `undo() is False` |
| except 368 `ApplyAnnotationPropagationCommand.execute` | `test_propagation_execute_returns_false_when_apply_fails` | `after` lacks a target id | `execute() is False`; no annotation changed |
| except 383 `...undo` | `test_propagation_undo_returns_false_when_restore_fails` | `before` lacks a target id | `undo() is False` |

- [ ] **Steps 1-2:** Write using `db_session` and the helpers other command tests use; run → pass; `name=t15`; `sites` → none for this file.
- [ ] **Step 3: Mutants:** each `return False` → `return True`; each fails a named test.
- [ ] **Step 4: Commit** `git add tests/test_annotation_commands.py && git commit -m "test: cover annotation command failure returns"`

### Task 16: `touch_project_on_change` swallowed error

**Files:** Modify `tests/test_project_touch.py`. Target: `project.py` 987-990.

- [ ] **Step 1: Write** `test_touch_skips_an_object_whose_project_cannot_be_resolved_and_logs`: `monkeypatch.setattr(Token, "sentence", property(<raises RuntimeError>))` for one `Token`, flush it alongside a second object whose project resolves; assert the flush completes, the event `project.touch_on_change.error` is logged (via `caplog` or the project's logger fixture — confirm the capture mechanism first), and the second object's project `updated_at` changed.
- [ ] **Step 2:** Run → pass; `name=t16`; confirm 987-990 executed. **Mutant:** change `project.py:987` to `except ZeroDivisionError:` → the test fails (exception escapes). Restore.
- [ ] **Step 3: Commit** `git add tests/test_project_touch.py && git commit -m "test: cover touch_project_on_change error isolation"`

### Task 17: `NoteDialog` save and delete failure paths

**Files:** Modify `tests/test_note_dialog.py`. Targets: `note_dialog.py` 322-325 (`_on_save_clicked` shared `except`/`raise`) and 354-356 (`_on_delete_clicked`).

Decision (ADR D4): `_on_save_clicked` asserts a session exists before its `try`, so the rollback branch needs a parent carrying `app_context`. One test cannot reach both the rollback and no-rollback branches.

| Node | Test | Setup | Trigger | Assertion |
|---|---|---|---|---|
| except 322 / raise 325, rollback branch | `test_save_failure_with_a_context_session_rolls_back_and_raises` | `NoteDialog(..., session=None, parent=mock_main_window)` then `dialog.undo_stack = None` | fake `Note.save` raises `RuntimeError` | `type(exc) is RuntimeError`; rollback spy on the runtime session called once; no note persisted |
| except 322 / raise 325, no-rollback branch | `test_save_failure_with_an_injected_session_does_not_roll_back` | parent-less `NoteDialog(..., session=db_session)` | same | propagates; rollback spy not called |
| except 354 / raise 356 | `test_delete_failure_rolls_back_and_raises` | parent-less, existing note | fake `Note.delete` raises `RuntimeError` | propagates; rollback spy called once |

If the undo-stack path (`_push`) also reaches the shared `except`, add one test for it; if `_push` swallows failures (check `change_failure`), record that in the commit body and skip.

- [ ] **Steps 1-2:** Write; run → pass; `name=t17`; `sites` for `note_dialog.py` → none.
- [ ] **Step 3: Mutants:** invert `if self.session is None` at ≈323; delete the `raise` at 325; delete `session.rollback()` in the delete handler (≈355); each fails a named test.
- [ ] **Step 4: Commit** `git add tests/test_note_dialog.py && git commit -m "test: cover NoteDialog save and delete failure handling"`

### Task 18: `create_application` boot smoke test

**Files:** Modify `tests/test_application_startup.py`. Follows `test_refused_launch_in_a_child_process_leaves_the_data_dir_untouched` in the same file.

- [ ] **Step 1: Write** `test_create_application_builds_the_app_and_schedules_the_startup_dialog`. The parent writes a child script under `tmp_path` and runs `subprocess.run([sys.executable, "-I", script], env=env, capture_output=True, timeout=60)`. `env` holds only `PATH`, `QT_QPA_PLATFORM=offscreen`, `AENGLISC_TOOLKIT_DB_PATH=<tmp>/t.db`, `AENGLISC_TOOLKIT_DATA_PATH=<tmp>/data`. No `PYTHONPATH`, no `HOME` override. The child, in order: `sys.path.insert(0, <repo root>)`; `QSettings.setDefaultFormat(IniFormat)` and `QSettings.setPath(IniFormat, UserScope, <tmp>)`; patches the lock path to `<tmp>/app.lock` as the in-process test does; replaces `MainWindow._show_startup_dialog` with a recorder; `app = create_application()`; `QCoreApplication.processEvents()` once; finds the window via `[w for w in app.topLevelWidgets() if type(w).__name__ == "MainWindow"]`; prints JSON `{app_name, version_set, window_visible, dialog_calls, settings_file}` and exits 0.
- [ ] **Step 2:** Parent asserts: return code 0; `app_name == "Ænglisc Toolkit"`; `version_set` true; `window_visible` true; `dialog_calls == 1`; `settings_file` starts with the tmp directory.
- [ ] **Step 3:** Run → pass. A 2026-12-02 probe ran such a child in about 1.5 s with no Qt stub needed. If `QSystemTrayIcon.showMessage` misbehaves in the test environment, stub it in the child and say so in the docstring.
- [ ] **Step 4: Mutants** (`application.py`; restore after each): remove `window.show()` (≈108); remove the `QTimer.singleShot(...)` line; remove `app.setApplicationVersion(__version__)`. Each fails an assertion above. Child coverage is not collected, so the mutants are the evidence.
- [ ] **Step 5:** Record the test's runtime (`--durations=3`).
- [ ] **Step 6: Commit** `git add tests/test_application_startup.py && git commit -m "test: boot-smoke create_application in a child process"`

### Task 19: Final verification and evidence

**Files:** none modified.

- [ ] **Step 1:** Rerun the baseline command (`name=final`) twice. Expected: no failure; pass count = 1901 minus dropped duplicates plus new tests; both runs agree.
- [ ] **Step 2:** `python $S/failure_sites.py compare $S/baseline.json $S/final.json` (all files) → exit 0; investigate each reported line (rerun once; report real losses).
- [ ] **Step 3:** `sites $S/final.json <the seven in-scope files>` → only recorded exemptions: `migration.py` 164 and 233; `token.py` 632-648 and 656-663 (not handler nodes; confirm by coverage report).
- [ ] **Step 4:** `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy` on every touched test file; `make napoleon-gate`; `graphify update .`.
- [ ] **Step 5:** `git diff --stat master...HEAD -- oeapp bin` → empty. `git status` shows no mutated production file.
- [ ] **Step 6:** Report using the gauntlet evidence structure: source SHA, commands rerun, counts, the `node | mutant | failing test` ledger, exemptions and defect notes (`StaleDataError` on cascade, sentence notes deleted on retokenize, `'ge-myndig-"'` tokenization), runtime of the boot test, and known limits (the boot test is not coverage-measured; line supersets do not prove assertions; the other ~80 sites are on card `7LLk4ZA5`).

---

## Appendix A: scratch tool (write to `$S/failure_sites.py`; never commit)

```python
"""Scratch dev aid for ADR 0024: uncovered failure sites and lost lines.

  sites   <cov.json> [file ...]            list uncovered except/raise nodes
  compare <baseline.json> <final.json>     list lines executed in baseline only
                                           (all files, or the files given)
Run from the repo root. Not committed (ADR 0024 D7).
"""
import ast
import json
import sys
from pathlib import Path


def sites(cov: str, files: list[str]) -> list[tuple[str, str, int, str]]:
    out = []
    for f, v in sorted(json.load(open(cov))["files"].items()):
        if files and f not in files:
            continue
        miss = set(v["missing_lines"])
        if not miss:
            continue
        tree = ast.parse(Path(f).read_text())
        funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        for n in sorted(ast.walk(tree), key=lambda n: getattr(n, "lineno", 0)):
            if isinstance(n, ast.ExceptHandler | ast.Raise) and miss & set(range(n.lineno, n.end_lineno + 1)):
                inner = [x for x in funcs if x.lineno <= n.lineno <= x.end_lineno]
                name = max(inner, key=lambda x: x.lineno).name if inner else "<module>"
                out.append((f, "except" if isinstance(n, ast.ExceptHandler) else "raise", n.lineno, name))
    return out


def lost(base: str, final: str, files: list[str]) -> dict[str, list[int]]:
    b, f = (json.load(open(p))["files"] for p in (base, final))
    res = {}
    for name, v in b.items():
        if files and name not in files:
            continue
        gone = sorted(set(v["executed_lines"]) - set(f.get(name, {}).get("executed_lines", [])))
        if gone:
            res[name] = gone
    return res


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    if cmd == "sites":
        rows = sites(a[0], a[1:])
        for r in rows:
            print(*r)
        print("TOTAL", len(rows))
    else:
        res = lost(a[0], a[1], a[2:])
        for k, v in res.items():
            print(k, v)
        sys.exit(1 if res else 0)
```
