# QLockFile Single-Instance Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A second copy of the app on the same database refuses to start, shows who holds the lock, and changes nothing on disk; a lock that cannot be taken stops the app with a per-OS fix message.

**Architecture:** First, importing `oeapp.db` must stop creating the data directory (it creates `projects/` and the database file at import time, so today even `import oeapp.main` does, which also defeats the ADR 0016 migration). Then `SingleInstanceGuard` (oeapp/services) wraps one `QLockFile` placed in the cache location, keyed by a hash of the resolved database path. `begin_session()` in `oeapp/ui/application.py` runs right after `QApplication(...)`: lock, then `migrate_legacy_data_path()`, then `configure_logging()`, then the first log line. A refused or failed lock prints to stderr, shows a dialog, and exits before anything touches the data directory.

**Tech Stack:** PySide6 (`QLockFile`, `QStandardPaths`, `QMessageBox`), pytest + pytest-qt (offscreen), `subprocess` for two-process tests.

**Spec:** `doc/source/architecture/adr_0020_qlockfile_single_instance.rst` (Proposed). Trello card 128.

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; use `/usr/bin/cd`, never bare `cd`. Never run `git stash`. Never run `ruff check --fix` on directories; fix lint by hand so earlier `noqa` headers are not stripped.
- Python `>=3.13`, PySide6 `>=6.12` (`pyproject.toml`).
- Methods and function bodies at most 60 lines; Napoleon docstrings on non-test code (including `__init__`), `#:` comments on class attributes and module globals.
- Lock parameters (ADR D4): `setStaleLockTime(0)`; `tryLock(200)` (milliseconds).
- Lock path (ADR D2): `QStandardPaths.RuntimeLocation` / `Ænglisc Toolkit` / `db-<first 16 hex of sha256 of str(resolved database path)>.lock` (Linux `$XDG_RUNTIME_DIR`; macOS Qt returns `~/Library/Application Support`, probed; Windows unverified, pinned in Task 1). The guard creates its directory with `mkdir(parents=True, exist_ok=True)`. Nothing in this plan may create or touch the data directory before the lock is held on Linux, where the legacy migration runs.
- Startup order (ADR D3), in `create_application`: `QApplication` -> guard -> `migrate_legacy_data_path()` -> `configure_logging()` -> log line "Application starting" -> the rest. `main()` no longer calls the migration or logging.
- Failure rule (ADR D5, ruled): held by another process, `PermissionError` and `UnknownError` all stop the app. No "start anyway" button, no "remove the lock" button.
- Importing any module this plan adds or touches must not create or touch the data directory (Task 2 makes `oeapp.db` lazy and adds a subprocess test; every later task that adds a module adds it to that test's list).
- Tests must never touch the real runtime directory: pass `tmp_path` lock paths, and patch `SingleInstanceGuard.lock_path_for` wherever `begin_session` runs.
- No SQLAlchemy column changes, so no Alembic migration. In-app help is mandatory: edit `oeapp/help/topics/troubleshooting.md`, run `make help-assets` once.
- Quality gate per AGENTS.md: ruff, mypy, `make napoleon-gate` on touched files. Baseline on master `b4bd3c3`: pytest 1612 passed 1 skipped 0 failed; mypy 16 errors in 4 files (`pos_form_system.py` etc.); napoleon 18 violations in unrelated files. New violations are fixed; old ones are reported.
- `tests/test_runtime_session_freeze.py` must show no diff: `get_runtime_session` in `oeapp/db.py` must still call `SessionLocal()` exactly once, and `SessionLocal` stays a module-level name. New files contain no `get_runtime_session` calls.

## Review Focus

1. A refused second launch leaves the data directory exactly as it was: no `logs/`, no `projects/`, no log line, legacy Linux directory not renamed, proven in a child process so import-time effects count (Tasks 2 and 6).
2. A first copy killed with SIGKILL does not block the next launch (Tasks 1 and 4).
3. An unwritable runtime directory shows the failure dialog with the lock path and an OS-specific fix, then exits; the app never starts unguarded (Tasks 5 and 6).
4. The same database reached by a relative path, an absolute path or a symlink gets one lock; two different databases get independent locks (Task 4).
5. The lock directory name `Ænglisc Toolkit` (non-ASCII) works with `QLockFile` on the platform under test, and a lock held by another host shows that host and PID in the dialog; an empty or garbage lock file (crash between create and write) tells the user to delete it (Tasks 1, 4 and 5).

---

### Task 1: Pin the `QLockFile` behaviours the ADR relies on

**Files:**
- Create: `tests/test_qlockfile_assumptions.py`
- Create: `tests/support/__init__.py` (empty), `tests/support/lock_holder.py` (script run as `python lock_holder.py <lock path>`: imports only PySide6, locks with `setStaleLockTime(0)`, prints and flushes `locked` only after `tryLock` returned True, then blocks reading stdin so it exits when the parent dies), `tests/support/lockproc.py`

**Interfaces:**
- Consumes: PySide6 only.
- Produces: passing tests later tasks rely on, and `start_holder(lock_path: Path, timeout: float = 10.0) -> subprocess.Popen` in `tests/support/lockproc.py` (starts the script, waits up to `timeout` for the `locked` line, kills the child and raises on timeout or early exit). Each test module that uses it has a local fixture that kills and waits any holder it started. A failing test here means stop and amend ADR D4/D6a.

- [ ] **Step 0: Confirm the baseline** on a clean tree: `.venv/bin/pytest -q -p no:cacheprovider | tail -1` expects `1612 passed, 1 skipped`.
- [ ] **Step 1: Write the tests.** Each locks `tmp_path / "Ænglisc Toolkit" / "x.lock"` (non-ASCII directory):
  - `test_second_process_is_refused_fast`: holder subprocess locked; in the test process `QLockFile` with `setStaleLockTime(0)`, `tryLock(200)` is `False`, `error() == QLockFile.LockError.LockFailedError`, elapsed under 1.5 s.
  - `test_lock_info_names_the_holder`: while the holder lives, `getLockInfo()` returns the 3-tuple `(pid, hostname, appname)` (probed on PySide6 6.12) with `pid == holder.pid` and `hostname == QSysInfo.machineHostName()`. `test_lock_info_is_zero_for_empty_or_garbage_file`: an empty file and a file containing `garbage` both give `tryLock(200)` False with `LockFailedError` and `getLockInfo() == (0, '', '')`.
  - `test_killed_holder_is_recovered`: `holder.kill()` (SIGKILL), `wait()`, then `tryLock(200)` is `True`.
  - `test_missing_directory_gives_unknown_error`: no `mkdir`, so `tryLock(200)` is False with `UnknownError` (this is why the guard creates the directory).
  - `test_foreign_host_lock_with_dead_pid_is_not_recovered`: write a lock file with PID `99999` and another hostname (copy the format from a real lock written by the holder script); `tryLock(200)` is False (documents ADR D6).
  - `test_deleting_a_held_lock_file_lets_a_second_lock_in`: unlink the lock file while held; a new `QLockFile` locks (documents why the lock must not live in a folder the system can purge).
  - `test_release_then_reacquire`: lock, `unlock()`, second `QLockFile` locks.
  - `test_read_only_directory_gives_permission_error`: `os.chmod(dir, 0o500)`; `tryLock(200)` is `False` and `error() == QLockFile.LockError.PermissionError`. Skip on Windows and when `os.geteuid() == 0`. Restore the mode in a `finally`.
  - `test_runtime_location_is_usable_and_not_the_cache`: `QStandardPaths.writableLocation(RuntimeLocation)` is non-empty, differs from `GenericCacheLocation` and from `Path.home()`, and a file can be created in a subfolder of it; on Linux it equals `$XDG_RUNTIME_DIR` when that is set. Print the value (`-s`) so Windows and Linux runs can be recorded in the ADR; if the Windows value is a temp or home folder, stop and amend ADR D2.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_qlockfile_assumptions.py -v`. Expected: all PASS (skips allowed only for the permission test). Any failure: stop and amend the ADR.
- [ ] **Step 3: Record the runtime locations in the ADR** (edit `adr_0020_qlockfile_single_instance.rst`, D2 bullet on `RuntimeLocation`): replace "unverified" for each platform that was actually run with the observed path. Do not change the design; the macOS value (`~/Library/Application Support`) was probed when the ADR was amended.
- [ ] **Step 4: Commit** `git add tests doc && git commit -m "test: pin QLockFile behaviours ADR 0020 relies on"`

---

### Task 2: Make `import oeapp.db` free of side effects

Probed on master: with an unused `AENGLISC_TOOLKIT_DATA_PATH`, `import oeapp.db`, `oeapp.services.logs`, `oeapp.ui.application` and `oeapp.main` each create `<data>/projects/`, because `oeapp/db.py:254` runs `create_engine_with_path()` at import (mkdir plus `touch` of the database). `oeapp.utils` and `oeapp.ui` do not. Without this task the lock could never be taken before the data directory exists, and the ADR 0016 migration stays defeated.

**Files:**
- Modify: `oeapp/db.py` (`_engine` and `SessionLocal` at lines 253-256, `get_runtime_session` line 283, `optimize` helper line 424)
- Create: `tests/test_import_side_effects.py`

**Interfaces:**
- Produces: `get_engine() -> Engine` in `oeapp/db.py`: creates the default engine with `create_engine_with_path()` on first call and caches it. `SessionLocal` stays a module-level `sessionmaker`, now created without `bind`, with `class_` a small `Session` subclass whose `get_bind` returns `get_engine()` when the session has no bind. `get_runtime_session` still calls `SessionLocal()` exactly once. The module-level `_engine` is removed; `optimize` uses `get_engine()`.

- [ ] **Step 1: Write the failing test** `tests/test_import_side_effects.py`, parametrized over `MODULES = ["oeapp.db", "oeapp.utils", "oeapp.services.logs", "oeapp.ui.application", "oeapp.main"]`: for each, run `[sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {repo!r}); import {module}"]` with `cwd=repo` and `env={"AENGLISC_TOOLKIT_DATA_PATH": str(tmp_path / "data"), "QT_QPA_PLATFORM": "offscreen", "PATH": ""}` (no `AENGLISC_TOOLKIT_DB_PATH`) and assert the return code is 0 and `tmp_path / "data"` does not exist. Add `test_default_engine_is_created_on_first_use`: in a child, import `oeapp.db`, assert the data directory is still absent, call `get_engine()`, assert `projects/` now exists. Add `test_session_local_still_binds_to_the_default_engine` in-process: `SessionLocal().get_bind() is get_engine()`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_import_side_effects.py -v`. Expected: the module tests FAIL for `oeapp.db`, `oeapp.services.logs`, `oeapp.ui.application`, `oeapp.main`; `oeapp.utils` passes.
- [ ] **Step 3: Implement** `get_engine`, the `Session` subclass and the `SessionLocal` change per the Interfaces block. If another module still creates the directory at import after this (the Step 4 run shows it), fix that module the same way and say so in the commit message; stop and ask only if it needs a design decision.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_import_side_effects.py tests/test_db.py tests/test_runtime_session_freeze.py tests/test_migration_backup_restore.py tests/test_backup.py -q`. Expected: PASS, no diff in the freeze test.
- [ ] **Step 5: Run the full suite** `timeout 110 .venv/bin/pytest -q -p no:cacheprovider | tail -1`. Expected: zero failures (every fixture that relied on the eager engine must still work; `tests/conftest.py` sets the database env var before the first use).
- [ ] **Step 6: Check ADR D3a** (already written into the ADR with this plan) still describes what was built; edit it only if the implementation differs.
- [ ] **Step 7: Commit** `git add oeapp/db.py tests doc && git commit -m "fix: import oeapp.db without creating the data directory (ADR 0020 D3a)"`

---

### Task 3: Split `get_project_db_path` into a pure path and a `mkdir` step

**Files:**
- Modify: `oeapp/db.py:174-192`
- Test: `tests/test_db.py` (add to `TestGetProjectDbPath`)

**Interfaces:**
- Produces: `resolve_project_db_path() -> Path` in `oeapp/db.py`: the `AENGLISC_TOOLKIT_DB_PATH` value if set, else `get_app_data_path() / "projects" / DEFAULT_DB_NAME`; creates nothing. `get_project_db_path() -> Path` keeps its behaviour and calls it, creating `projects/` only for the default path (as today).

- [ ] **Step 1: Write failing tests** (each calls `monkeypatch.delenv("AENGLISC_TOOLKIT_DB_PATH", raising=False)`, because `tests/conftest.py` sets it for the whole session): `test_resolve_creates_nothing` (`AENGLISC_TOOLKIT_DATA_PATH` set to `tmp_path / "fresh"`; after `resolve_project_db_path()` the `fresh` directory does not exist); `test_resolve_honours_db_override` (set the variable, returns `Path(env)`); `test_get_still_creates_projects_dir`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_db.py -k "resolve or GetProjectDbPath" -v`. Expected: the two `resolve` tests FAIL (name missing).
- [ ] **Step 3: Implement** `resolve_project_db_path` and make `get_project_db_path` call it.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_db.py tests/test_migration_backup_restore.py tests/test_backup.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git add oeapp/db.py tests/test_db.py && git commit -m "refactor: pure resolve_project_db_path split from the mkdir step"`

---

### Task 4: `SingleInstanceGuard`

**Files:**
- Create: `oeapp/services/single_instance.py` (add the module to Task 2's `MODULES` list)
- Test: `tests/test_single_instance.py`

**Interfaces:**
- Consumes: Task 1's `start_holder` (`tests/support/lockproc.py`); Task 3's `resolve_project_db_path` is used by Task 6, not here.
- Produces in `oeapp/services/single_instance.py`:
  - `class LockResult(StrEnum)`: `ACQUIRED = "acquired"`, `HELD = "held"`, `NO_PERMISSION = "no_permission"`, `FAILED = "failed"`.
  - `@dataclass(frozen=True) class LockHolder: pid: int; hostname: str; process_name: str`.
  - `class SingleInstanceGuard` with `LOCK_TIMEOUT_MS: Final[int] = 200`; `__init__(self, lock_path: Path) -> None`; property `lock_path -> Path`; `@staticmethod lock_path_for(db_path: Path, lock_dir: Path | None = None) -> Path` (`lock_dir` defaults to `<RuntimeLocation>/Ænglisc Toolkit`; resolves `db_path` with `Path.resolve()`); `acquire(self) -> LockResult`; `holder(self) -> LockHolder | None` (from `getLockInfo()`, a 3-tuple `(pid, hostname, appname)`; `None` when `pid == 0`, which is what an empty or garbage lock file gives); `release(self) -> None` (safe when not held).
  - `acquire` creates the lock directory first; `PermissionError` from `mkdir` or `LockError.PermissionError` gives `NO_PERMISSION`; `LockFailedError` gives `HELD`; `UnknownError` gives `FAILED`; `setStaleLockTime(0)` before `tryLock(200)`.

- [ ] **Step 1: Write failing tests** (use `tmp_path`; the holder helper from Task 1):
  - `test_acquire_then_second_guard_is_held`: same process, two guards on one path: first `ACQUIRED`, second `HELD`; `holder()` of the second has `pid == os.getpid()`.
  - `test_empty_lock_file_is_held_with_no_holder_info`: an empty file at the lock path gives `HELD` and `holder() is None`.
  - `test_release_allows_reacquire`; `test_release_without_acquire_is_safe`.
  - `test_second_process_holds_lock_refuses_us`: holder subprocess; `acquire()` is `HELD`, `holder().pid == proc.pid`.
  - `test_killed_holder_is_recovered`: SIGKILL the holder; `acquire()` is `ACQUIRED`.
  - `test_missing_lock_directory_is_created_and_data_dir_untouched`: `lock_path` under a non-existent `tmp_path/"run"/"Ænglisc Toolkit"`; after `acquire()` it exists; a separate `tmp_path/"data"` that was never created still does not exist.
  - `test_unwritable_directory_is_no_permission`: `chmod 0o500` parent; result `NO_PERMISSION` (same skips as Task 1).
  - `test_lock_path_for_is_keyed_by_resolved_db_path`: relative path, absolute path and a symlink to the same file give equal lock paths; two different files give different paths; a relative path depends on the working directory (SQLite's does too), so assert the same relative string from two directories gives two locks; name matches `^db-[0-9a-f]{16}\.lock$`; parent is `lock_dir`.
  - `test_default_lock_dir_is_under_runtime_location`: with no `lock_dir`, the path's parent is `<RuntimeLocation>/Ænglisc Toolkit`.
  - `test_env_db_override_changes_the_lock_path`: `lock_path_for(resolve_project_db_path())` differs when `AENGLISC_TOOLKIT_DB_PATH` changes.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_single_instance.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the module per the Interfaces block. One `QLockFile` per guard, created in `acquire` (not in `__init__`).
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Quality gate** ruff, mypy on the new file; `make napoleon-gate` and confirm no new violation.
- [ ] **Step 6: Commit** `git add oeapp/services/single_instance.py tests && git commit -m "feat: SingleInstanceGuard over QLockFile in the cache location"`

---

### Task 5: The refusal and failure dialog text

**Files:**
- Create: `oeapp/ui/dialogs/instance_lock_notice.py` (add the module to Task 2's `MODULES` list)
- Test: `tests/test_instance_lock_notice.py`

**Interfaces:**
- Consumes: Task 4's `SingleInstanceGuard`, `LockResult`, `LockHolder`.
- Produces: `class InstanceLockNotice` with `__init__(self, guard: SingleInstanceGuard, result: LockResult, platform: str | None = None) -> None` (`platform` defaults to `sys.platform`); `title -> str`; `message() -> str`; `show() -> None` (`QMessageBox.critical(None, title, message)`); `stderr_line() -> str` (one line, ends without newline).
  - `HELD`: says Ænglisc Toolkit is already running; includes PID and hostname when `holder()` is known, and says "on another computer" when the hostname differs from `QSysInfo.machineHostName()` (what Qt records); includes the lock path; says to close the other copy. When `holder()` is `None` it instead says no running copy could be identified and, if none is running, to delete the lock file at that path. No fix steps for permissions.
  - `NO_PERMISSION` and `FAILED`: says what failed, the lock path, that the app will not run without the lock, and the fix for `platform`: `darwin` mentions `~/Library/Application Support` and Finder's Get Info, `win32` mentions the user profile folder and the folder's Security tab, anything else mentions `$XDG_RUNTIME_DIR` (normally `/run/user/<id>`), checking that it is set, and `ls -ld`/`chown`/`chmod`. Every variant names `guard.lock_path.parent`.

- [ ] **Step 1: Write failing tests** with a stub guard (a small class with `lock_path` and `holder()`), no Qt needed for text: `test_held_message_has_pid_host_and_path`; `test_held_message_flags_other_computer`; `test_held_message_without_holder_info` (contains the delete-the-file text and the lock path); `test_no_permission_message_per_platform` (parametrize `darwin`, `win32`, `linux`: contains the OS marker above and the lock directory); `test_failed_result_uses_the_same_fix_text`; `test_failure_messages_have_no_start_anyway_text` (no "start anyway", no "remove the lock"); `test_show_uses_critical_box` (monkeypatch `QMessageBox.critical`, assert called once with title and message); `test_stderr_line_is_single_line`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_instance_lock_notice.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the class; text lives in module-level `Final` strings with `#:` comments, one per platform hint. Methods stay under 60 lines.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Quality gate** ruff, mypy, napoleon.
- [ ] **Step 6: Commit** `git add oeapp/ui/dialogs/instance_lock_notice.py tests && git commit -m "feat: dialog text for a held or failed instance lock, with per-OS fixes"`

---

### Task 6: Take the lock at startup, before anything touches the data directory

**Files:**
- Modify: `oeapp/ui/application.py` (add `begin_session`, call it from `create_application`; module-level `_guard: SingleInstanceGuard | None` with a `#:` comment)
- Modify: `oeapp/main.py` (remove `migrate_legacy_data_path()`, `configure_logging()`, the logger and its first log line; drop the now-unused imports)
- Test: `tests/test_application_startup.py` (new)

**Interfaces:**
- Consumes: `SingleInstanceGuard`, `LockResult` (Task 4), `InstanceLockNotice` (Task 5), `resolve_project_db_path` (Task 3), `migrate_legacy_data_path` (`oeapp.utils`), `configure_logging` and `get_logger` (`oeapp.services.logs`).
- Produces: `begin_session(app: QApplication) -> SingleInstanceGuard` in `oeapp/ui/application.py`. Order inside: build the guard from `SingleInstanceGuard.lock_path_for(resolve_project_db_path())`; `acquire()`; on anything but `ACQUIRED` print `InstanceLockNotice.stderr_line()` to stderr (before the dialog, so headless runs see it), call `InstanceLockNotice.show()`, `sys.exit(1)`; on `ACQUIRED` connect `app.aboutToQuit` to `guard.release`, then `migrate_legacy_data_path()`, `configure_logging()`, and log `"Application starting"`. `create_application` calls it immediately after `QApplication(sys.argv)` and keeps a module-level reference to the guard (`#:`-commented) so it is not garbage collected. `MainWindow._handle_migrations` is unchanged.

- [ ] **Step 1: Write failing tests** (a `qapp` from pytest-qt; in every test patch `SingleInstanceGuard.lock_path_for` to a `tmp_path` lock and patch `oeapp.ui.application.configure_logging` and `get_logger` with recorders, so the shared logging setup and the real log directory are never touched; spy on `migrate_legacy_data_path` only where a test does not run the real migration):
  - `test_order_is_lock_then_migrate_then_logging`: a recorder list receives `lock`, `migrate`, `logging` in that order.
  - `test_refused_launch_changes_nothing`: a holder subprocess owns the lock; `begin_session(qapp)` raises `SystemExit` with code 1; `InstanceLockNotice.show` (patched) ran; the migration and logging spies were never called; stderr (capsys) contains the PID. Plus `test_refused_launch_in_a_child_process_leaves_the_data_dir_untouched`: run a child (`python -I -c`, `QT_QPA_PLATFORM=offscreen`, `AENGLISC_TOOLKIT_DATA_PATH=tmp_path/"data"`, `AENGLISC_TOOLKIT_DB_PATH` unset) that stubs `QMessageBox.critical`, patches `SingleInstanceGuard.lock_path_for` to a lock a holder subprocess owns, imports `oeapp.ui.application` and calls `begin_session(QApplication([]))`; assert exit code 1 and that `tmp_path/"data"` does not exist. This is the test that counts import-time effects.
  - `test_unwritable_lock_directory_exits_and_never_starts` (skipped like Task 1's permission test): `SystemExit(1)`, dialog shown, spies not called.
  - `test_failed_result_exits`: patch `SingleInstanceGuard.acquire` to return `LockResult.FAILED`; `SystemExit(1)`.
  - `test_about_to_quit_releases_the_lock`: patch `SingleInstanceGuard.release` with a recorder before `begin_session`; after `qapp.aboutToQuit.emit()` the recorder was called once (a bound-method connection holds only a weak reference, so also assert `application._guard is` the returned guard).
  - `test_legacy_directory_is_kept_by_a_refused_launch_and_migrated_by_an_accepted_one` (monkeypatch as in `tests/test_utils.py::TestAppDataPath._linux`, and also patch `oeapp.db.get_app_data_path` and `oeapp.services.logs.get_app_data_path` to the same new path, since each module imported the name; do not patch the migration): refused launch leaves the legacy directory in place and the new one absent; after the holder is gone, `begin_session` moves it.
  - `test_main_no_longer_touches_data_dir_before_the_lock`: import `oeapp.main` source with `inspect.getsource(main.main)` and assert it contains neither `migrate_legacy_data_path` nor `configure_logging` (guards against someone re-adding them).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_application_startup.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `begin_session` and the `create_application`/`main` edits. Keep `create_application`'s return type.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_application_startup.py tests/test_utils.py tests/test_logging.py tests/test_runtime_session_freeze.py -q`. Expected: PASS, no diff in the freeze test.
- [ ] **Step 5: Quality gate** ruff, mypy on `oeapp/ui/application.py` and `oeapp/main.py`; `make napoleon-gate` and confirm no new violation.
- [ ] **Step 6: Run the app twice** (native platform, temp `AENGLISC_TOOLKIT_DATA_PATH` and `AENGLISC_TOOLKIT_DB_PATH`): start copy 1 in the background (`.venv/bin/python -m oeapp.main`); start copy 2 with `timeout 15`. Expected: copy 2 prints the refusal line to stderr and shows the dialog (screenshot it into the scratchpad and read it). A modal `QMessageBox` has no timeout: close it by hand, or let `timeout` end it, which gives exit code 124, not 1; exit code 1 is proven in-process by `SystemExit`. Copy 1 is unaffected. Then `kill -9` copy 1 and start a third copy: it starts normally. Record what you saw.
- [ ] **Step 7: Commit** `git add oeapp tests && git commit -m "feat: take the instance lock before migration, logging and the database"`

---

### Task 7: Help

**Files:**
- Modify: `oeapp/help/topics/troubleshooting.md` (line 9 and a new short section)
- Modify (regenerated, tracked): the `.qch`, `.qhc` and html files `make help-assets` rewrites

**Interfaces:** consumes the behaviour of Tasks 4 to 6; produces help text only.

- [ ] **Step 1: Replace the "Close other instances" solution** under Database Issues with: the app allows one copy per database; a second launch shows a message naming the copy that holds the lock, with its process ID; close that copy (or end it from Activity Monitor/Task Manager if it is stuck) and start again; a copy that crashed is recovered automatically.
- [ ] **Step 2: Add a section "The app says it cannot lock the database"** covering the failure dialog: what it means, the lock folder named in the message, the macOS/Windows/Linux fix in plain words (same wording as Task 4), a line that if the message names a lock file but no other copy is running (for example after a crash during start-up), the user can delete that file, and a line that the data folder must be on a local disk, not a network drive.
- [ ] **Step 3: Run** `make help-assets` once. Expected: rebuild succeeds; `git status` lists the regenerated tracked files with the markdown.
- [ ] **Step 4: Run** `timeout 110 .venv/bin/pytest tests -k help -q -p no:cacheprovider`. Expected: PASS (a run once stalled right after a rebuild; if it stalls again, kill it and rerun once, and record it).
- [ ] **Step 5: Commit** `git add oeapp/help && git commit -m "docs: help for the single-instance lock and its failure dialog"`

---

### Task 8: Final verification and ADR status

**Files:** `doc/source/architecture/adr_0020_qlockfile_single_instance.rst` (status line only).

- [ ] **Step 1: Run** `timeout 110 .venv/bin/pytest -q -rf -p no:cacheprovider | tail -2`. Expected: zero failures, passed count at least 1612 plus the new tests.
- [ ] **Step 2: Run** `.venv/bin/ruff check oeapp tests | tail -2` and `.venv/bin/mypy oeapp | tail -1`; mypy still 16 errors in 4 files; ruff fixable count not above the master value (`.venv/bin/ruff check oeapp tests | tail -2` on master before Task 1).
- [ ] **Step 3: Run** `make napoleon-gate | tail -2`: still 18, none new. Run `graphify update .`.
- [ ] **Step 4: Run the new test files twice and once with `-p xdist -n 2`** (`tests/test_qlockfile_assumptions.py tests/test_single_instance.py tests/test_instance_lock_notice.py tests/test_application_startup.py tests/test_db.py tests/test_import_side_effects.py`). Expected: identical pass counts.
- [ ] **Step 5: Set the ADR to `Status: Accepted`** only if Step 6 of Task 6 was run and matched. Leave D6a as "unverified for the frozen build" and say so in the report.
- [ ] **Step 6: Report** against the ADR: each decision D1 to D7 and D3a and the test that covers it; what is unverified (frozen PyInstaller build, other-host lock on a real network drive); the maintainer-run frozen-build check below.

**Maintainer-run, not part of the automated tasks (ADR D6a):** build with `./build_macos.sh` (needs signing setup), start the built app with a temp `AENGLISC_TOOLKIT_DB_PATH`, start it a second time and confirm the dialog, `kill -9` the first and confirm a third launch starts. Record the result in D6a.
