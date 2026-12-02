# Transaction Ownership (F2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Models never commit; each `Command` runs as a unit of work (savepoint, then commit) so a composed create is atomic and a failed command leaves nothing behind.

**Architecture:** Boundaries first, models last, so the suite stays green after every task. A `Command.__init_subclass__` wrapper commits or rolls back for every command. Services and UI handlers that write models commit explicitly. Then the model defaults flip to flush-only, commands stop committing, the `commit` parameter is deleted, a failed change is reported and the screen rebuilt from the database, saving and quitting tell the truth, and guards stop it coming back.

**Tech Stack:** Python 3.14, SQLAlchemy 2.1.6 (`Session.begin_nested`, `get_nested_transaction`, `expire`), SQLite, PySide6, pytest with pytest-qt.

**Spec:** `doc/source/architecture/adr_0023_transaction_ownership.rst` (Accepted 2026-12-01, amended the same day after two plan reviews; D1-D8 and the rulings). Trello card "Audit 2026-11, 07/24" (F2).

## Global Constraints

- Tools: `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Use `/usr/bin/cd`, never bare `cd`. No new dependencies; do not edit `pyproject.toml`.
- Baseline: `.venv/bin/pytest -q` = 1798 passed, 1 skipped (2026-11-30). "Green" means that plus the tests this plan adds.
- Models live in `oeapp.models` and stay fat. Inside ORM classes that define a `list()` classmethod, annotate with `builtins.list[T]`.
- Docstring contract on non-test Python: brief description plus only applicable `Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`. Napoleon `#:` comments on class attributes and module globals. Functions at most 60 lines.
- After Python edits: `.venv/bin/ruff check <files>`, `.venv/bin/mypy <files>`, `source .venv/bin/activate && make napoleon-gate` (the Makefile calls bare `python`), then `graphify update .`. Report pre-existing failures separately.
- No SQLAlchemy model change, so no Alembic migration. User-visible behaviour in Tasks 8 and 9 needs help-topic entries in `oeapp/help/topics/` (registered in `oeapp/help/topics.py`) and changelog lines (ADR D8-D10; AGENTS.md).
- User-facing text avoids "rolled back", "transaction", "database" and exception names (ADR D9). It states what happened, what state the work is in, and what to do.
- ADR 0011 D3: a lookup added, moved or removed needs the same-change edit to `ALLOWLIST` in `tests/test_runtime_session_freeze.py` (exact-equality test).
- `Connection.commit()` in `oeapp/db.py` and `oeapp/services/migration.py` is out of scope.
- `session.refresh(...)` calls stay where they are in `Sentence.update`, `Chapter.create` (`chapter.py:114`), `Section.create` (`section.py:115`) and `headings.py:537`. ADR D3 changes only `SaveDeleteMixin.save`.

## Review Focus

Failure modes the ADR implies that no single task's happy path exercises, most likely first:

1. A service or UI handler writes through `save()` and nobody commits: it shows in the UI and is lost at the next background task. Pinned by `assert_unit_of_work_closed` in Tasks 4 and 10.
2. A command fails while the user has unsaved edits pending. `begin_nested()` flushes them, so the failure path must still commit them. Pinned in Task 3.
3. A flush fails inside a command body (`IntegrityError`). The savepoint is then inactive, and a naive `commit()` raises `PendingRollbackError` and hides the real error. Pinned in Task 3.
4. A stale collection or an un-assigned primary key after a flush-only create (merge sentence, delete sentence, `Note.create`, an int in a string column). Pinned in Task 5.
5. A wrapped command run inside another wrapped command, or a body that commits or rolls back itself, ends the unit of work early. Pinned in Task 3.
6. A failure report pasted into a public GitHub issue leaks the user's unpublished text (SQLAlchemy puts SQL parameters in an exception's message). Pinned in Task 8.
7. After a rollback the screen still shows what the user typed, so they believe it is saved and lose it on quit. The failed command also stays on the undo stack (probed: a raising `redo` leaves `count() == 1`). Pinned in Task 8.
8. A background autosave fails, nothing is shown, and the user quits. Today the error is `print`ed and `closeEvent` cancels the pending save. Pinned in Task 9.

## File Structure

- Create `tests/support/unit_of_work.py` (flush tracking, row counts), `tests/test_unit_of_work_support.py`, `tests/test_atomicity.py`, `tests/test_command_unit_of_work.py`, `tests/test_service_boundaries.py`, `tests/test_models_never_commit.py`.
- Create `oeapp/ui/change_failure.py` (message text and the reporter), `tests/test_change_failure.py`, `tests/test_save_truthfulness.py`, and two help topics.
- Modify `oeapp/commands/undo_command.py`, `oeapp/state.py`, `oeapp/services/autosave.py`, `oeapp/ui/main_window.py` and the 16 `push_command` call sites.
- Modify `oeapp/commands/abstract.py` (wrapper), `oeapp/models/*.py` (flush-only, no `commit`), `oeapp/commands/*.py`, the services and UI handlers named in Task 4, `tests/conftest.py`, `tests/test_runtime_session_freeze.py`, `doc/source/changelog.rst`.

---

### Task 1: Test support for the unit-of-work invariant

**Files:**
- Create: `tests/support/unit_of_work.py`
- Modify: `tests/conftest.py` (`db_session`, line ~153; add `fresh_session`)
- Test: `tests/test_unit_of_work_support.py`

**Interfaces:**
- Produces:
  - `track_unit_of_work(session: Session) -> None`: listeners `after_flush` (set `session.info["flushed_uncommitted"] = True`), `after_commit` (clear), `after_soft_rollback(session, previous_transaction)` (clear only when `not previous_transaction.nested`, because a savepoint rollback leaves earlier flushed work uncommitted; probed 2026-12-01).
  - `assert_unit_of_work_closed(session: Session) -> None`: raises `AssertionError` when the flag is set.
  - `table_row_counts(session: Session) -> dict[str, int]`: rows per table in `Base.metadata.sorted_tables`.
  - fixture `fresh_session(db_session) -> Iterator[Session]`: a `Session` on its own connection to the same file database, closed on teardown.
  - `db_session` calls `track_unit_of_work(session)` right after creating the session.

- [ ] **Step 1: Write failing tests** in `tests/test_unit_of_work_support.py`: `test_flush_without_commit_trips_the_guard`; `test_commit_clears_it`; `test_outer_rollback_clears_it`; `test_savepoint_rollback_does_not_clear_the_guard` (flush "b", `begin_nested()`, flush "c", roll the savepoint back, guard still trips); `test_fresh_session_sees_only_committed_rows` (`Project.__tablename__` is `"projects"`: 0 after a flush, 1 after `db_session.commit()`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_unit_of_work_support.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the helpers and the fixture with `sqlalchemy.event.listen`. `fresh_session` binds `create_engine_with_path(session.info["db_path"])` and disposes that engine on teardown.
- [ ] **Step 4: Run** the same command, then `.venv/bin/pytest -q`. Expected: 5 new passes; suite 1798 + 5.
- [ ] **Step 5: Commit** `test: unit-of-work tracking helpers (ADR 0023 D6)`.

---

### Task 2: Red tests for atomic composed creates

**Files:**
- Test: `tests/test_atomicity.py`

**Interfaces:**
- Consumes: `table_row_counts`, `db_session` (Task 1).

- [ ] **Step 1: Write two tests**, each `@pytest.mark.xfail(strict=True, reason="ADR 0023: models commit inside commit=False chains")`:
  - `test_ingest_failure_midway_leaves_zero_rows`: build `WyrdcraeftIngestService()` as `tests/test_wyrdcraeft_ingest.py` does; monkeypatch `Sentence.create` with a wrapper that calls the original once and raises `RuntimeError` on the second call; `pytest.raises(RuntimeError)` around `create_project(name="p", text=<two-sentence Old English text>)`; then `db_session.rollback()` and `assert sum(table_row_counts(db_session).values()) == 0`.
  - `test_heading_title_sentence_failure_leaves_zero_rows`: build a project, chapter, section and paragraph with `add` and `flush()` only, then call `oeapp.models.headings._insert_title_sentence` (line 365) with `Token.create_from_sentence` monkeypatched to **call the original and then raise** `RuntimeError` (a raise before the original runs commits nothing and would XPASS today; verified by review); `rollback()`; assert zero rows.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_atomicity.py -v`. Expected: 2 xfailed (the wrap-then-raise variant leaves 9 rows today).
- [ ] **Step 3: Commit** `test: atomicity of composed creates (expected failure until ADR 0023 lands)`.

---

### Task 3: Command unit-of-work wrapper (ADR D4)

**Files:**
- Modify: `oeapp/commands/abstract.py` (`Command.__init_subclass__`, module-private `_unit_of_work`); import `SessionMixin` at module top (no import cycle, verified)
- Modify: `tests/test_runtime_session_freeze.py` (the allowlist entry the failing freeze test prints for the wrapper's scope)
- Test: `tests/test_command_unit_of_work.py`

**Interfaces:**
- Consumes: `SessionMixin._get_session()`, Task 1 helpers.
- Produces: `Command.__init_subclass__(cls, **kwargs: Any) -> None` replaces `execute` and `undo` found in `cls.__dict__` with `_unit_of_work(method)`, built with `functools.wraps` so `__wrapped__` is set. `_unit_of_work(method: Callable[..., bool]) -> Callable[..., bool]` behaves, in this order:
  1. `self` not a `SessionMixin`: call the method unwrapped.
  2. `session = self._get_session()`. Depth lives in `session.info["command_unit_of_work_depth"]`; the increment, `begin_nested()` and the call all sit inside one `try`, the restore in its `finally`. Depth > 0 on entry: call the method and return its result with no savepoint and no commit.
  3. Depth 0: `savepoint = session.begin_nested()`; `ok = method(self, ...)`.
  4. Exception: if `session.get_nested_transaction() is savepoint`, `savepoint.rollback()`; then `session.commit()`, and if that raises, `session.rollback()`; re-raise the original exception.
  5. Result: if `session.get_nested_transaction() is savepoint`, `savepoint.commit()` for a truthy result and `savepoint.rollback()` for a falsy one. Then `session.commit()`; if it raises, `session.rollback()` and re-raise it. Return `ok`.
  `is_active` must not be used: it is false after a failed flush, the case where the rollback is needed (probed 2026-12-01, both ways).

- [ ] **Step 1: Write failing tests.** A test-only `_Flusher(SessionMixin, Command)` takes `body: Callable[[Session], bool]` and `undo_body` in its constructor; `menu_text` returns `"flusher"`. Each test asserts the guard is closed and checks rows through `fresh_session`:
  - `test_success_commits`: body adds `Project(name="a")`, flushes, returns `True`; `fresh_session` has `a`. Keep the `assert_unit_of_work_closed` call: with a clean session pysqlite makes the savepoint outermost, so the fresh connection alone does not show a missed final commit.
  - `test_false_result_leaves_no_fragment_and_commits_pending_edits`: `db_session.add(Project(name="pending"))` first; body flushes `Project(name="fragment")`, returns `False`; `fresh_session` names are exactly `["pending"]`.
  - `test_exception_rolls_back_keeps_pending_edit_and_reraises`: same setup, body raises `RuntimeError`; `pytest.raises(RuntimeError)`; names exactly `["pending"]`.
  - `test_failed_flush_propagates_the_integrity_error`: seed a `Project(name="dup")` (committed); body adds a second `dup` and flushes; `pytest.raises(IntegrityError)` (not `PendingRollbackError`); `pending` is committed.
  - `test_caught_failed_flush_returning_false`: body catches that `IntegrityError` and returns `False`; no exception; `pending` committed, no duplicate.
  - `test_body_that_commits_itself`: body adds a `Project`, calls `session.commit()`, returns `False`; no exception.
  - `test_nested_wrapped_call_does_not_commit_early`: outer body flushes `Project(name="outer")`, runs an inner `_Flusher` that succeeds, then raises; no `outer` row.
  - `test_undo_is_wrapped_too`: `undo_body` flushes a fragment and returns `False`; no fragment row.
  - `test_every_concrete_command_is_wrapped`: import every `oeapp.commands.*` module; for every concrete (`not inspect.isabstract`) `Command` subclass defined in `oeapp.commands`, assert `issubclass(cls, SessionMixin)` and that `cls.__dict__["execute"]` and `cls.__dict__["undo"]` each have `__wrapped__`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_command_unit_of_work.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified. Existing commands still commit and roll back inside their bodies until Task 6; the `get_nested_transaction() is savepoint` test is what lets the wrapper tolerate that.
- [ ] **Step 4: Run** the new tests, then `.venv/bin/pytest -q`. If `test_oeapp_lookups_match_the_allowlist` fails, add the `_get_session` count it prints for the wrapper's scope. Expected: green.
- [ ] **Step 5: Commit** `feat(commands): run each command as a unit of work (ADR 0023 D4)`.

---

### Task 4: Explicit commits at service and UI boundaries (ADR D5)

**Files:**
- Modify: `oeapp/services/remembered_annotation_service.py` (`remember_token_annotation`, `save_entry`), `oeapp/services/annotation_preset_service.py` (`create_preset`, `update_preset`, `delete_preset`)
- Modify: `oeapp/ui/dialogs/delete_project.py:183`, `edit_project.py:141`, `note_dialog.py` (`save()` at ~246 and ~283, `delete()` at ~311), `remembered_annotations_dialog.py:313`, `oeapp/ui/main_window.py` (the model write in `MainWindowActions.autosave`, ~1510)
- Test: `tests/test_service_boundaries.py`; the existing dialog and autosave tests

**Interfaces:**
- Consumes: `assert_unit_of_work_closed`, `fresh_session`.
- Produces: each function above ends with one `session.commit()` after its last model write. `main_window.py:1112` (`project_ui.save`) writes no model; it calls `autosave_service.save_now()`, which reaches the 1510 commit, so it is not edited. `WyrdcraeftIngestService` and `ProjectImporter` already commit (`wyrdcraeft_ingest.py:133,186`, `import_export.py:714`) and are unchanged. A transitive AST scan on 2026-12-01 found no other production caller outside commands, services and worker tasks that relies on a model's default commit; the Task 10 guard is what catches an indirect one.

- [ ] **Step 1: Write tests** in `tests/test_service_boundaries.py`, one per service function, that call it on a project fixture, then `assert_unit_of_work_closed(db_session)` and read the row back through `fresh_session`. They pass today because models still commit; their job is to go red in Task 5 if a commit was missed. Say so in the module docstring. The UI handlers are covered by their existing modules (`test_edit_project_dialog`, `test_delete_project_dialog`, `test_note_dialog`, `test_remembered_annotations_dialog`, the autosave test in `test_main_window`), which join the guarded set in Task 10; they need `qtbot` and the same dialog construction they use today.
- [ ] **Step 2: Add the commits** on the session each function already holds (`self.session` or `self.app_context.session`); add no new lookup. In `note_dialog.py` (rollbacks at 291, 318, 320) and `edit_project.py` put the `commit()` inside the same `try` as the write, so a failing commit reaches the handler's existing `except` and `rollback()`.
- [ ] **Step 3: Run** `.venv/bin/pytest -q`. Expected: green, freeze test unchanged.
- [ ] **Step 4: Commit** `fix: services and UI handlers commit their own writes (ADR 0023 D5)`.

---

### Task 5: Models stop committing (ADR D2 behaviour, D3, D8)

The open-ended task. This is the discovery loop the ADR names. Follow the steps and the checkpoint exactly.

**Files:**
- Modify: `oeapp/models/*.py` (not `alembic/`), plus production and test files as the loop requires
- Test: `tests/test_atomicity.py` and existing suites

**Interfaces:**
- Consumes: Tasks 1, 3, 4.
- Produces: `SaveDeleteMixin.save(self, commit: bool = False) -> None` is `session.add(self)`, `session.flush()`, `session.expire(self)`, then `session.commit()` only if `commit`. `SaveDeleteMixin.delete(self, commit: bool = False) -> None` is `session.delete(self)`, `session.flush()`, then commit only if `commit`. Every other `commit: bool = True` in `oeapp/models` and `AnnotationPresetService` becomes `= False`.

- [ ] **Step 1: Flip the defaults and the five unconditional commits.** Change the 37 defaults and the mixin as above. For `Sentence.renumber_sentences`, `restore_display_orders`, `recalculate_project_structure` and `Project.append_oe_text`, keep only the flush that already follows the commit. For `Token.update_from_sentence` (`token.py:340`), which has no flush after its commit, add `session.flush()` (it is followed by `Sentence.get`), and compute its `token_count` log from `len(cls.list(...))` rather than a possibly stale `sentence.tokens`. Where `if commit: session.commit()` was the only flush after `session.add` (`Note.create` ~149, `Paragraph.create` ~78, `Idiom.create` ~123), replace it with `session.flush()`; otherwise those return objects with `id is None`. `Idiom.create` calls `session.refresh(idiom)` after the flush, which is fine.
- [ ] **Step 2: `Annotation.from_annotation` always saves.** Its only save sits under `if commit:` (`annotation.py:611`), so the flip would make it stop saving. It now always calls `self.save()`. Rewrite `test_from_annotation_commit_false` (~806) to assert the row is flushed and invisible to `fresh_session`, and keep `tests/test_annotation.py:827` as a flushed-then-`session.commit()` check.
- [ ] **Step 3: Move every `if commit:` body, not only logs.** `grep -n "if commit" oeapp/models/*.py`. Log calls (`sentence.created`, `token.create_from_sentence.success`, `annotation.*.from_annotation`, `annotation.token.save`, `annotation.*.delete`, `project.created`, `project.saved`, `project.deleted`, the Idiom, Note, Section, Chapter and Paragraph logs) run unconditionally after the flush with unchanged wording (ADR D8). Note in the scratch list each body moved or dropped. Update docstrings that say a model method "commits" (`headings.py` ~439, 471, 521 for `renumber_sentences`).
- [ ] **Step 4: Run the suite and list every failure.** `.venv/bin/pytest -q -p no:cacheprovider`. Reviewers' mutation runs saw about 12 real failures and many fixture errors (`tests/test_typed_run.py`, `test_translation_undo_keys`, `test_undo_navigation`, the `create_test_project` helper, `command_setup`): fix those once at the shared fixture or helper with rule (a), not per test. The existing `TestDeleteRecheck`, `TestCardDialogs`, `test_merge_moves_the_annotation_locator_with_its_token`, `test_create_with_all_fields` and `tests/test_service_boundaries.py` are the ADR D6.5 regression tests: they must go red under the flip and green after the fix; a red `test_service_boundaries` means a missing Task 4 commit.
- [ ] **Step 5: Fix each failure with exactly one rule; record the rule in the commit body.**
  - (a) A test relied on a model commit to survive a rollback or a second session: add `session.commit()` in the test or its fixture.
  - (b) Production code read a stale instance or collection that a commit used to expire: add `session.expire(obj, ["relationship"])` or `session.expire_all()` at that line with the comment `# was an expiry side effect of commit; ADR 0023 D3`, and add a test that fails without it. Known sites: `MergeSentenceCommand` before `next_sentence.delete()` (`commands/sentence.py:259-387`); `Sentence.recalculate_project_structure` reached from `DeleteSentenceCommand` (`InvalidRequestError` at `sentence.py:517`, reproduced by review).
  - (c) A production path had no committing owner: add the commit at the owning boundary (service entry point or UI handler), never in a model, with a `assert_unit_of_work_closed` test.
  - (d) A creator relied on the commit to assign the primary key: add `session.flush()` in the model.
- [ ] **Step 6: Checkpoint.** Count the rule (b) sites. If more than about ten, stop and report to the maintainer (ADR ruling 2): there is no wrapper-level fallback, because the wrapper's commit already expires everything and cannot reach a mid-command read.
- [ ] **Step 7: Check bulk cost and migrations.** Time `ProjectImporter` or ingest of a many-sentence fixture before and after Step 1; the logs now read `self.token.sentence.project.name` through lazy loads after `expire(self)`. If it is materially slower, bind log fields from ids already held. Run the migration tests (`.venv/bin/pytest -q tests -k "migration or alembic"`) and inspect `oeapp/models/alembic/versions/92ac9a3a52db_add_sentence_heading_role.py`, which reaches `Sentence.create` on a connection-bound session: `Token.create_from_sentence` no longer commits inside that migration, and Alembic owns the commit.
- [ ] **Step 8: Remove the `xfail` markers** from `tests/test_atomicity.py` (the strict marker fails until you do). Add `test_save_returns_column_typed_values`: `Annotation(token_id=t.id, verb_person=3)` saved through `save()` reads back `"3"`; and `test_sentence_update_leaves_tokens_fresh` for the kept `refresh`: after `sentence.update("a b c")` on a one-token sentence, `len(sentence.tokens) == 3`.
- [ ] **Step 9: Run** `.venv/bin/pytest -q`, `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`. Expected: 1798 + new tests passed, 1 skipped.
- [ ] **Step 10: Commit** `refactor(models): models flush, they never commit (ADR 0023 D2, D3, D8)`.

---

### Task 6: Commands stop committing (ADR D4)

**Files:**
- Modify: `oeapp/commands/annotation.py`, `heading.py`, `hierarchy.py`, `paragraph.py`, `sentence.py`; `tests/test_runtime_session_freeze.py`
- Test: `tests/test_commands.py`

**Interfaces:**
- Consumes: the wrapper (Task 3).
- Produces: no `session.commit()` or `session.rollback()` inside any command class. The 28 commits and 4 rollbacks are at (file:line, as of 2026-12-01; Task 5 rule (b) edits can shift them, so re-run the AST listing of `commit`/`rollback` calls in `oeapp/commands` first) `annotation.py:263,312,314,333,335,376,378,394,396`, `heading.py:175,195,290,314`, `hierarchy.py:97,100,173,191,289,292,402,491,578,671,752`, `paragraph.py:99,141,241,289`, `sentence.py:262,500,898,1206`.

- [ ] **Step 1: Write the failing test** `test_a_failing_apply_leaves_no_rows_changed_and_keeps_pending_edits` in `tests/test_commands.py`: `db_session.add(Project(name="pending"))` unflushed; run `ApplyRememberedAnnotationsCommand.execute()` with `Annotation.from_json` monkeypatched to raise on the second token; assert it returns `False`, the first token's annotation is unchanged in `fresh_session`, and a `pending` project exists in `fresh_session`.
- [ ] **Step 2: Run** it. Expected: FAIL on the `pending` assertion, because the command's own `session.rollback()` discards the user's pending edit. The annotation assertion already passes today; that is why the pending edit is in the test.
- [ ] **Step 3: Edit each site.** Delete a `session.commit()` that ends a body. Replace a mid-body `session.commit()` followed by `session.expire_all()` with `session.flush()` followed by the existing `expire_all()`. In the four `try/except Exception: session.rollback(); return False` blocks keep the `except` and `return False`, delete the `rollback()`. In those four methods (`ApplyRememberedAnnotationsCommand.execute` and `undo`, `ApplyAnnotationPropagationCommand.execute` and `undo`) the `session = self._get_session()` line then has no other use: delete it and its four `_get_session` entries in `ALLOWLIST`, in the same commit.
- [ ] **Step 4: Run** `.venv/bin/pytest -q`. Expected: green. A command that now reads a stale instance gets Task 5 rule (b).
- [ ] **Step 5: Commit** `refactor(commands): the unit-of-work wrapper owns commit and rollback (ADR 0023 D4)`.

---

### Task 7: Delete the `commit` parameter (ADR D2)

Mechanical. No behaviour change: after Task 5 every caller passes `False` or the default.

**Files:**
- Modify: every file below that the scans report; `oeapp/models/*.py`, `oeapp/services/{annotation_preset_service,wyrdcraeft_ingest,import_export}.py`, `oeapp/commands/*.py`, `tests/**`

- [ ] **Step 1: Delete the parameter** from the 37 signatures and its `Keyword Args:` docstring lines. After Task 5 no `if commit:` body remains; delete the empty branches. `commit=commit` forwards disappear with their callee's parameter.
- [ ] **Step 2: Delete the keyword at call sites**: `commit=False,` lines and `, commit=False` fragments (66 sites in `oeapp`, 119 in tests). Replace each of the 3 `commit=True` in tests (`test_annotation.py:827`, `test_commands.py:678,702`) with a following `session.commit()`.
- [ ] **Step 3: Find leftovers.** `.venv/bin/mypy oeapp` reports every stale keyword in `oeapp`. It does **not** report them in `tests/`: those test functions are unannotated and `pyproject.toml` has no `check_untyped_defs`. For `tests/`, run an `ast` scan for any `Call` with a `commit` keyword, then `.venv/bin/pytest -q`. Run `.venv/bin/ruff check --fix` then `.venv/bin/ruff format` on touched files.
- [ ] **Step 4: Run** `.venv/bin/pytest -q`. Expected: same counts as Task 5.
- [ ] **Step 5: Verify none left:** `grep -rnw "commit=" oeapp tests --include=*.py` returns nothing.
- [ ] **Step 6: Commit** `refactor: remove the commit parameter from models and services (ADR 0023 D2)`.

---

### Task 8: A failed change is reported and the screen is rebuilt from the database (ADR D9)

**Files:**
- Create: `oeapp/ui/change_failure.py`, `oeapp/models/failure_report.py`, `oeapp/services/failure_report.py`, `oeapp/help/topics/when-a-change-is-not-saved.md`
- Modify: `oeapp/commands/abstract.py`, `oeapp/commands/undo_command.py`, `oeapp/state.py`, `oeapp/ui/sentence_card.py`, `oeapp/ui/sentence_card_controller.py`, `oeapp/ui/main_window.py`, `oeapp/ui/dialogs/{note_dialog,edit_project,delete_project,remembered_annotations_dialog,annotation_modal}.py`, `oeapp/help/topics.py`, and the generated `oeapp/help/assets/*` and `.qhp`
- Test: `tests/test_change_failure.py`. Copy the `main_window` and `mock_services` fixtures from `tests/test_typed_run.py` (line 31; a two-sentence project) into it, or promote them to `tests/conftest.py`. There is no `main_window` fixture in `conftest.py`.

**Interfaces:**
- Consumes: the wrapper (Task 3), `MainWindow.reload_project(sentence_id: int | None = None)`, `AppContext.typed_run`, `Command.locators()`, `RefusalMixin.refused`, `EditSentenceCommand.after`.
- Produces:
  - `Command.last_error: BaseException | None = None` (class attribute, `#:` comment). `UndoCommand.redo` and `undo` catch `Exception`, set `command.last_error`, and record `ok=False` (`"ok"` / `"undo_ok"`); `redo` also calls `setObsolete(True)`. They do not log; the reporter logs once. The existing `_skip_next_redo` logic keeps `undo_step` correct (probed).
  - `oeapp/models/failure_report.py`: `@dataclass class FailureReport` with `error_id: str`, `occurred_at: datetime`, `action: str`, `recent_actions: list[str]`, `ids: dict[str, int | None]`, `versions: dict[str, str]`, `error_chain: list[tuple[str, str]]`, `traceback_text: str`, `log_file_name: str` (`get_log_file_path().name`, never the directory), and `to_clipboard_text(self) -> str` (a heading, one `Label: value` line per field, the traceback in a fenced block; when there is no exception, the line "No exception: the command reported failure.").
  - `oeapp/services/failure_report.py`: `class FailureReportBuilder(app_context: AppContext)` with `build(self, *, command: Command | None, error: BaseException | None, action: str | None) -> FailureReport`. `error_id = uuid.uuid4().hex[:8]`. Versions from `oeapp.__version__`, `read_alembic_revision(engine)`, `platform`, `sys.version`, `PySide6.__version__`, `sqlalchemy.__version__`, `sqlite3.sqlite_version`. `ids`: `current_project_id`, `current_chapter_id`, `current_section_id`, `command.locators()` ids; never names or text. `recent_actions`: `menu_text` and class name of the last five undo-stack commands. Sanitizing is an **allowlist** (verified 2026-12-01: `ValueError` and `KeyError` leak values, not only SQLAlchemy): walk the `__cause__` and `__context__` chain; each exception contributes `module.QualName`, and its `str()` only when `type(e).__module__ == "sqlite3"`; `traceback_text` is `traceback.format_tb` plus those chain lines, never `format_exception`, `format_exception_only`, `format_exc` or `str(error)`; replace `str(Path.home())` and `str(Path.home().resolve())` with `~` in the final string. Every field is read through a guarded helper that returns `"unknown"` on any exception (`read_alembic_revision` hits the database, which may be locked exactly now); use the engine, never the session.
  - `oeapp/ui/change_failure.py`: constants `CHANGE_NOT_SAVED_TITLE = "Change not saved"`, `CHANGE_NOT_SAVED_TEXT`, `SAVE_FAILED_TEXT`, `UNDO_NOT_DONE_TEXT`, `REDO_NOT_DONE_TEXT` (wording in ADR D9, copied verbatim), and `dialog_not_saved_text(what: str) -> str` ("Your {what} could not be saved. It is still in this window; nothing was changed.").
  - `class ChangeFailureReporter(app_context: AppContext)` with `report(self, command: Command | None = None, *, error: BaseException | None = None, action: str | None = None, detail: str | None = None, text: str = CHANGE_NOT_SAVED_TEXT, reload: bool = True, sentence_id: int | None = None) -> None`, in this order:
    1. `assert QThread.currentThread() is QApplication.instance().thread()`.
    2. Reentrancy guard `self._reporting`: if already set, log and return.
    3. End `typed_run`; `error` defaults to `command.last_error`; clear `command.last_error` when `report` returns.
    4. Build the report and log one `change.failed` record: `get_logger(...).error("change.failed", error_id=..., action=..., ids=..., recent_actions=..., versions=..., exc_info=error)` (full, unsanitized exception).
    5. For each card whose `oe_text_edit.in_edit_mode`, append its `live_text` to `detail` and finish its edit state (`update_search_ui_state(False)`). Verify these attribute names against `sentence_card.py` and `main_window.py:727-743` when implementing; this keeps `_edit_mode_count` from sticking above zero.
    6. If `reload`: `try: main_window.reload_project(sentence_id=<explicit, else min(command.locators().sentence_ids & loaded card ids), else None>)`; then `QTimer.singleShot(0, ...)` to scroll that card into view (`reload` does not scroll). The box is shown even if the reload raises.
    7. Show a `QMessageBox` (an instance, not the static `warning`, because of `setDetailedText`): text `text` plus `Error ID: <id>` and "The report is designed to leave out your project text. Please read it before you post it."; `setDetailedText(detail)` when there is detail; a button "Copy Error Report" (`ActionRole`) and OK, with `setEscapeButton(ok)`. Loop on `exec()`: when `clickedButton()` is the copy button, put `report.to_clipboard_text()` on `QGuiApplication.clipboard()`, set the button text to "Copied" and show again; leave on any other result, including `None` from Esc or the window close button (probed: the loop, the button text and the Show Details state survive re-showing offscreen; the box disappears and reappears on each Copy on a real display, which is accepted). The whole of steps 4 to 7 is wrapped so that a failure while building the report still shows the box and still reloads.
  - `AppContext.push_command(self, command: Command, stack: QUndoStack | None = None, *, sentence_id: int | None = None) -> bool`: `ok = push_command(stack or self.undo_stack, command)`; on failure that is not a refusal, call the reporter with `sentence_id`; return `ok`.
  - `SentenceCard.push(self, command: Command) -> bool`: with `main_window is None` call `push_command(self.undo_stack, command)`, else `self.main_window.app_context.push_command(command, stack=self.undo_stack, sentence_id=self.sentence.id)`. The 9 controller sites call `card.push(command)`. `MainWindowActions` (4 sites) and `NoteDialog` (3 sites) call `self.app_context.push_command(command[, sentence_id=...])`; menu sites pass the selected card's sentence id.
  - `AppContext._undo_step` / `_redo_step` on failure call `report(text=UNDO_NOT_DONE_TEXT / REDO_NOT_DONE_TEXT, reload=command.needs_full_reload)`.

- [ ] **Step 1: Write failing tests** in `tests/test_change_failure.py`. Capture the box by patching `QMessageBox.exec` with a function that records `self` and clicks OK; no dialog blocks.
  - `test_a_raising_execute_is_not_left_on_the_undo_stack`: `push_command` returns `False`; `stack.count() == 0`.
  - `test_failed_change_shows_one_box_after_the_reload`: one box; text starts with `CHANGE_NOT_SAVED_TEXT`; none of `rolled back`, `transaction`, `database`, `exception`, `Traceback`, `Backups`, `Restore`; `reload_project` was called before `exec`.
  - `test_refusal_shows_no_generic_box_and_no_reload`.
  - `test_report_has_no_project_text_or_sql_parameters`: a duplicate-key `IntegrityError` on a real row, a project named `SECRET-NAME`, a home-directory path in a frame; the clipboard text has the Error ID, the command's menu text, the project id and `UNIQUE constraint failed: projects.name`, and has neither `SECRET-NAME` nor the home path.
  - `test_report_allowlist_leaks_nothing_from_any_exception_type`: `ValueError("SECRET-TEXT")`, `KeyError("SECRET-TEXT")`, and a chained exception whose `__context__` carries the secret; the report has none of it and still names the types.
  - `test_report_still_appears_when_building_it_fails`: `read_alembic_revision` raises; the box is shown and `reload_project` is called; the revision reads "unknown".
  - `test_failure_with_no_exception_says_so`: a command that returns `False`; the report contains "No exception: the command reported failure.".
  - `test_log_record_matches_the_report`: with `structlog.testing.capture_logs()` one `change.failed` record with `log_level == "error"` (the capture key is `log_level`; `exc_info` is the exception instance), the dialog's `error_id`, `recent_actions`, `ids`, and no second error record from `UndoCommand`.
  - `test_copy_button_copies_the_report_and_keeps_the_box_open`: click Copy then OK; clipboard equals `to_clipboard_text()`; the box was shown twice; the button reads "Copied" the second time. A second case where `clickedButton()` is `None` (Esc) ends the loop.
  - `test_failed_edit_puts_the_typed_text_in_the_details` and `test_screen_and_database_agree_after_a_failed_edit`: type with `qtbot.keyClicks(card.translation_edit, ...)` as `tests/test_typed_run.py::_type` does; inject the failure **inside the wrapped body** (`monkeypatch.setattr(Sentence, "save", raiser)` for the `text_modern` path, `Token.update_from_sentence` for `text_oe`), never by replacing `execute`, which would skip the savepoint and pass trivially. Afterwards `qapp.processEvents()`, re-fetch `main_window.sentence_cards[0]` (the old card is stale), and assert the card text equals the saved text, `fresh_session` has the original, the undo stack is unchanged, and Undo does nothing.
  - `test_failed_undo_says_work_is_as_it_was_and_does_not_reload`.
  - `test_dialog_failure_keeps_the_dialog_open_and_does_not_reload`: a `NoteDialog` whose commit raises; text is `dialog_not_saved_text("note")`; `reload_project` not called; a later command still succeeds (the session was rolled back).
  - `test_nested_failure_during_report_shows_one_box` (reentrancy guard).
  - `test_card_push_without_a_main_window_falls_back_to_the_plain_push`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_change_failure.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified, then remove the per-site messages the shared one replaces: `main_window.py` "Failed to apply remembered annotations", "Failed to propagate annotation", "Failed to propagate meaning" and "Paste failed"; the controller's "Merge Failed" (`on_merge_clicked`), "Add Sentence Failed" and the delete-sentence `else` warning. Keep `_push_guarded` and the refused-move dialog (specific; refusals skip the shared message).
- [ ] **Step 4: Dialogs.** In `edit_project.py:141`, `delete_project.py:183` and `remembered_annotations_dialog.py:313`, add `session.rollback()` before reporting (they have none; `note_dialog.py` already does), and replace `edit_project.py:143`'s raw `f"Failed to update project: {e!s}"` with the shared report. `NoteDialog`, `EditProjectDialog` and `RememberedAnnotationsDialog` call `report(error=exc, action=..., text=dialog_not_saved_text(...), reload=False)`. `AnnotationModal` puts its annotation summary in `detail`.
- [ ] **Step 5: Help topic.** Write `when-a-change-is-not-saved.md` in the existing topic style: what the message means; that the screen shows saved work; where unsaved text is (Show Details); what Copy Error Report copies and does not copy (read it before posting), and that the text in Show Details is the user's own text and should not be pasted into an issue; how to send the log (Window, then View Logs; the log can contain project names and sentence text, which the report does not); and, with the caution that it replaces current work with the older copy, Tools, then Restore. Register it in `oeapp/help/topics.py`, run `make help-assets`, and commit the generated `oeapp/help/assets/when-a-change-is-not-saved.html` and the `.qhp` with it (as commit 7706893 did for `headings`). Run the help tests.
- [ ] **Step 6: Run** `.venv/bin/pytest -q`, `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`. Expected: green.
- [ ] **Step 7: Commit** `feat(ui): report a failed change and rebuild the screen from the database (ADR 0023 D9)`.

---

### Task 9: Saving and quitting tell the truth (ADR D10)

**Files:**
- Modify: `oeapp/services/autosave.py`, `oeapp/ui/main_window.py` (`closeEvent`, `MainWindowActions.autosave`), `oeapp/ui/project_workspace.py` (`save`), `oeapp/ui/change_failure.py`, the Task 8 help topic and its generated assets
- Test: `tests/test_save_truthfulness.py`; update `tests/test_autosave.py` for the removed `print`

**Interfaces:**
- Consumes: `ChangeFailureReporter` (Task 8), the commit Task 4 adds to `autosave`, `oeapp.db.ui_db_busy` / `on_ui_db_idle` / `drop_ui_db_idle`.
- Produces:
  - `AutosaveService.failed = Signal(object)` (the exception); `last_error: Exception | None`; `save_now(self) -> bool`; `has_unsaved` property (`_pending or _last_failed`); `acknowledge_failure(self) -> None` clears the failed state; `cancel()` also clears it. A failed `_save` or `save_now` logs with `logger.exception`, emits `failed`, and no longer calls `print`.
  - `MainWindow` connects `failed` to a slot that, unless `self._closing`, calls `get_runtime_session().rollback()`, then `ChangeFailureReporter(app_context).report(error=exc, action="Saving the project", text=SAVE_FAILED_TEXT)` (which reloads), then `autosave_service.acknowledge_failure()`. There is no permanent "Not saved" label (ADR D10).
  - `MainWindowActions.autosave` shows "Saved" after its commit, outside the `except RuntimeError`. `ProjectWorkspace.save` shows "Project saved" only when `save_now()` returned `True`.
  - `confirm_quit_with_unsaved(parent: QWidget) -> bool` in `change_failure.py`: a box "Your changes could not be saved. If you quit now they will be lost." with "Keep Working" (default) and "Quit Without Saving"; returns `True` to quit.
  - `MainWindow._has_unsaved_work(self) -> bool`: `autosave_service.has_unsaved` or any of `session.new`, `dirty`, `deleted` on the runtime session.
  - `MainWindow.closeEvent` order: `window_state.save()` (first, as today); if `ui_db_busy()`: `event.ignore()`, show "Finishing a background task. The window will close when it is done.", and register a one-shot `on_ui_db_idle` callback that drops itself with `drop_ui_db_idle` and calls `self.close()`; else if `_has_unsaved_work()`: set `self._closing = True`, call `save_now()`; on failure `session.rollback()` and `confirm_quit_with_unsaved(self)`; on "Keep Working" set `_closing = False`, call `reload_project()`, `event.ignore()` and return, leaving the autosave service and backup timer in place. Only after a decision to close do `cancel_reveal`, the backup-timer stop, `autosave_service = None` and `run_pragma_optimize` run, then `super().closeEvent(event)`.

- [ ] **Step 1: Write failing tests** in `tests/test_save_truthfulness.py` (tests that need a pending autosave use `@pytest.mark.enable_autosave`, because an autouse fixture disables `trigger`):
  - `test_failed_autosave_rolls_back_reports_and_reloads`: the save callback raises a `PendingRollbackError`-causing commit; `failed` is emitted once; `reload_project` was called; a later command still succeeds (the session is usable); `has_unsaved` is `False` afterwards.
  - `test_cancel_clears_the_failed_state`.
  - `test_saved_message_only_after_a_successful_commit`: with a raising save the status bar never shows "Saved".
  - `test_project_workspace_save_does_not_claim_saved_on_failure`.
  - `test_quit_with_a_failing_save_and_keep_working_leaves_the_window_intact`: monkeypatch `confirm_quit_with_unsaved` to return `False`; the window is still visible, `autosave_service` and `backup_timer` are not `None`, `reload_project` was called.
  - `test_quit_with_a_failing_save_and_quit_anyway_closes_and_tears_down`.
  - `test_quit_with_nothing_unsaved_closes_without_asking_or_committing`.
  - `test_quit_while_a_background_task_runs_waits_then_closes`: `push_ui_db_busy()`, `close()` is ignored; `pop_ui_db_busy()` closes the window; no failure box is shown.
  - Before writing them, check for fixtures that give `main_window.autosave_service` a `MagicMock` (its `has_unsaved` would be truthy and block the suite on the prompt); `test_main_window.py:663, 677, 853` call `closeEvent` with a real service.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** as specified.
- [ ] **Step 4: Help and changelog.** Add a short section "If saving fails" to the Task 8 help topic, run `make help-assets`, commit the generated files. Add changelog lines under `1.3.0 (unreleased)`, `Fixes`: a failed change now tells you, shows your saved work and lets you copy an error report; the window asks before closing with unsaved work.
- [ ] **Step 5: Run** `.venv/bin/pytest -q`, `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, and the help tests. Expected: green.
- [ ] **Step 6: Commit** `feat(ui): saving and quitting report failures (ADR 0023 D10)`.

---

### Task 10: Guards, changelog, gates

**Files:**
- Create: `tests/test_models_never_commit.py`
- Modify: `tests/conftest.py`, `doc/source/changelog.rst`, `oeapp/models/mixins.py` (docstrings)

**Interfaces:**
- Consumes: Task 1 helpers, Task 3 wrapper.
- Produces: in `tests/conftest.py`, `UOW_GUARDED_MODULES: Final[frozenset[str]]` and `UOW_EXEMPT_MODULES: Final[frozenset[str]]`, and an autouse fixture that calls `assert_unit_of_work_closed(db_session)` at teardown for guarded modules. Initial guarded set: `test_commands`, `test_hierarchy_commands`, `test_paragraph_commands`, `test_sentence_commands`, `test_stack_maintenance`, `test_undo_command`, `test_wyrdcraeft_ingest`, `test_import_export`, `test_service_boundaries`, `test_atomicity`, `test_edit_project_dialog`, `test_delete_project_dialog`, `test_note_dialog`, `test_remembered_annotations_dialog`. `test_headings`, `test_annotation_apply_service`, `test_annotation_preset_service`, `test_remembered_annotations`, `test_annotation_propagation` and `test_autosave` are evaluated when the fixture is added and land in one set, each exempt entry with a one-line reason. A test also fails when a `tests/test_*.py` that imports `oeapp.commands`, `oeapp.services` or `oeapp.ui.dialogs` is in neither set.

- [ ] **Step 1: Write `test_models_never_commit`.** Parse every `*.py` under `oeapp/models` except `alembic/`; fail on an attribute call named `commit`, `rollback`, `close`, `reset`, `invalidate`, `expunge_all`, `begin` or `begin_nested`; a string constant `"COMMIT"`; a function parameter named `commit`; an import from `oeapp.services` other than `logs` and `glossary`. Message names `file:line`. The docstring states `getattr` and `functools.partial` are not matched. Add `test_scan_catches_each_forbidden_construct`, parametrized over one planted source per construct above, each expecting exactly one violation.
- [ ] **Step 2: Run** it. Expected: PASS on the real tree. If it fails, fix the model, not the test.
- [ ] **Step 3: Add the sets, the autouse fixture and the coverage test** as specified. Run `.venv/bin/pytest -q`. Reviewers saw flagged tests that were test-setup commits (`test_import_export`, `test_stack_maintenance`): fix those setup helpers (rule (a)). A flag that points at production is a missing Task 4 commit (rule (c)).
- [ ] **Step 4: Update docstrings** on `SaveDeleteMixin.save` and `delete`: "Adds and flushes. The caller commits."
- [ ] **Step 5: Changelog.** Under `1.3.0 (unreleased)`, in the existing `Fixes` section (line ~54): "A split, merge or delete that fails part-way no longer leaves partial changes behind."
- [ ] **Step 6: Full gate.** `.venv/bin/pytest -q`, `.venv/bin/ruff check oeapp tests`, `.venv/bin/mypy oeapp`, `source .venv/bin/activate && make napoleon-gate`, `graphify update .`. Expected: all clean; report pre-existing napoleon baseline noise separately.
- [ ] **Step 7: Commit** `test: guard models against committing; changelog (ADR 0023 D6, D8)`.
