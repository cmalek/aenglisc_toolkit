# qtscreenshotter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A scripted `qtscreenshotter` command that retakes every documentation screenshot from the maintainer's real projects, without touching the live database, and tells the maintainer which Shots exist, are stale, or are unregistered.

**Architecture:** A top-level `qtscreenshotter/` package. A parent CLI (never creates a `QApplication`) reads `doc/screenshots.toml`, takes a SQLite Snapshot of the live DB into `.qtscreenshotter/`, and launches one worker subprocess per theme. The worker redirects every per-user path to scratch, runs registered scene functions against the real `MainWindow`, grabs screen rectangles with `QScreen.grabWindow`, and writes PNGs to a staging folder. The parent validates them and `promote` copies changed pixels into `doc/source/_static/`.

**Tech Stack:** Python 3.13, PySide6, SQLAlchemy/SQLite (stdlib `sqlite3` backup API), Pillow (already a dependency), stdlib `tomllib`/`argparse`/`subprocess`, pytest. No new dependencies.

**Spec:** `doc/source/architecture/adr_0036_qtscreenshotter.rst` (Accepted). Decisions are cited below as D1-D10.

## Global Constraints

- Python is `.venv/bin/python`; tests `.venv/bin/pytest`; lint `.venv/bin/ruff`; types `.venv/bin/mypy`. Change directory with `/usr/bin/cd`.
- After Python edits: ruff and mypy on touched files, then `make napoleon-gate`; fix everything reported (AGENTS.md).
- Docstring contract on all non-test code: brief description plus only applicable `Side Effects:`/`Args:`/`Keyword Args:`/`Raises:`/`Returns:` sections; Napoleon `#:` comments on class attributes, instance attributes and module globals. Methods and functions are at most 60 lines.
- Cohesive classes with constructor injection; one clear job per class. No new third-party dependency (D-constraint: "no new dependency").
- Output size is exactly 2x the declared point size; no resampling anywhere (D5).
- The live database file is only ever opened with `mode=ro` (D2). Scratch, staged images and Snapshots live under `.qtscreenshotter/` and are never committed.
- The package must not create a `QApplication` in the parent (`check`, `status`, `bootstrap`, `capture`'s parent half). `QtCore` and SQLAlchemy imports are allowed (D6). Scene modules import `oeapp` UI code only inside function bodies so `check` stays light.
- No ORM model changes, so no Alembic migration. The locator walks existing relationships (`Project.chapters` -> `Chapter.sections` -> `Section.paragraphs` -> `Paragraph.sentences`); the only query is `Project.list(session=...)`.
- Every task ends with its tests green; commit at the end of each task. Tests are flat files `tests/test_qtscreenshotter_*.py`.
- This tool is developer-only, so no in-app help page applies (`oeapp.help` is for the shipped app).

## Review Focus

Inputs the ADR implies that no happy-path task would otherwise exercise, most likely first. Each has its test in the task named in brackets.

1. A Shot names a project that is renamed or deleted in the live DB: that Shot fails with a message naming the project and the projects that do exist; other Shots still run and nothing is promoted for the failed one. [Task 10, Task 12]
2. The screen is smaller than a Shot's region, or its `devicePixelRatio()` is not 2: the Shot fails naming needed vs available, and no image is staged. [Task 11]
3. A scene opens a modal dialog and never returns: the parent's timeout kills the worker, scratch is cleaned, earlier Shots in the run keep their staged images, and nothing is promoted by that run. [Task 12]
4. The real app is open and autosaving while a run takes its Snapshot: the Snapshot is internally consistent and the run does not collide with the real instance lock. [Task 7, Task 8]
5. The live DB is a newer Alembic revision than the code: the worker exits with a distinct code and message instead of showing a dialog and hanging. [Task 8]

---

## File Structure

| Path | Responsibility |
| --- | --- |
| `qtscreenshotter/__init__.py` | Package marker. |
| `qtscreenshotter/cli.py` | `main(argv) -> int`; argparse subcommands; no logic. |
| `qtscreenshotter/shotlist.py` | `Shot`, `Locator`, `ShotList`, `ShotListError`: load/validate `doc/screenshots.toml`. |
| `qtscreenshotter/docrefs.py` | `DocReferenceScanner`: which docs reference which `screenshot-*.png`. |
| `qtscreenshotter/check.py` | `Finding`, `ShotListChecker`. |
| `qtscreenshotter/status.py` | `ShotStatus`, `GitChangeClock`, `StatusReporter`. |
| `qtscreenshotter/bootstrap.py` | `Bootstrapper`: seed the Shot List from existing PNGs and docs. |
| `qtscreenshotter/scratch.py` | `ScratchArea`: scratch dirs, environment, cleanup. |
| `qtscreenshotter/snapshot.py` | `Snapshot`, `LiveFileWitness`. |
| `qtscreenshotter/staging.py` | `StagedImageValidator`, `Promoter`. |
| `qtscreenshotter/composite.py` | `CompositeBuilder`. |
| `qtscreenshotter/runner.py` | `CaptureRunner`: parent orchestration, worker subprocess, timeout, results. |
| `qtscreenshotter/worker/__init__.py`, `__main__.py` | Worker entry: isolate, build app, run scenes, write results. |
| `qtscreenshotter/worker/isolation.py` | `IsolationGuard`: QSettings redirect, path verification, revision pre-check. |
| `qtscreenshotter/worker/locator.py` | `LocatorResolver`, `ResolvedLocation`, `LocatorError`. |
| `qtscreenshotter/worker/grab.py` | `ScreenGrabber`. |
| `qtscreenshotter/worker/context.py` | `SceneContext`, `SceneRunner`. |
| `qtscreenshotter/scenes/__init__.py` | Scene registry (pure Python, no Qt): `scene` decorator, `get_scene()`, `scene_names()`; imports every submodule so decorators run. |
| `oeapp/identity.py` (create) | `ORG_NAME`, `APP_NAME`, `configure_identity()`: the only `oeapp` code the worker runs before the QSettings redirect. |
| `qtscreenshotter/scenes/*.py` | Scene functions, grouped by kind (`windows`, `menus`, `dialogs`). |
| `doc/screenshots.toml` | The Shot List. |
| `oeapp/ui/application.py` (modify) | Use `oeapp.identity`; add `build_app_for_capture()`. |
| `oeapp/ui/theming.py` (modify) | `default_assets_dir()` honours `AENGLISC_TOOLKIT_CACHE_PATH`. |
| `pyproject.toml` (modify) | `[project.scripts]`, `screenshots` pytest marker. |
| `.gitignore` (modify) | `.qtscreenshotter/`. |
| `.github/workflows/docs-screenshots.yml` | Runs `qtscreenshotter check`. |
| `doc/source/runbook/screenshots.rst` | Maintainer runbook; added to runbook toctree. |
| `.claude/skills/qtscreenshotter-config/` | Maintenance skill (written with `/skill-creator`). |

## Phase 1 - Framework and three pilot Shots

### Task 1: Package skeleton, entry point, CLI shell

**Files:**
- Create: `qtscreenshotter/__init__.py`, `qtscreenshotter/cli.py`, `qtscreenshotter/scenes/__init__.py`
- Modify: `pyproject.toml` (`[project.scripts]`, pytest markers), `.gitignore`, `Makefile` (`napoleon-gate` gets `--target qtscreenshotter`; its default targets are only `oeapp` and `bin`, so the gate would otherwise skip the new package)
- Test: `tests/test_qtscreenshotter_cli.py`, `tests/test_qtscreenshotter_registry.py`

**Interfaces:**
- Produces: `scenes.scene(name: str)` decorator registering `fn(ctx) -> QRect | None` (type alias `SceneFn`; duplicate names raise `ValueError` at registration), `scenes.get_scene(name: str) -> SceneFn`, `scenes.scene_names() -> frozenset[str]`; the package `__init__` imports every submodule via `pkgutil.iter_modules` so decorators run. Tests: `test_registry_rejects_duplicate_names`, `test_scene_names_matches_registered`, `test_get_scene_unknown_raises_keyerror`, `test_scene_names_empty_before_any_scene_module_exists`;
  `cli.main(argv: Sequence[str] | None = None) -> int`; subcommands `bootstrap`, `check`, `status`, `capture`, `promote`, each dispatching to a handler registered later (until then exits 2 with "not implemented"); global `--shotlist PATH` (default `doc/screenshots.toml`) and `--repo PATH` (default current directory).

- [ ] **Step 1: Write failing tests** `test_help_lists_all_commands` (capsys: `main(["--help"])` raises `SystemExit(0)`, output contains the five command names), `test_unknown_command_exits_2`, `test_entry_point_declared` (parse `pyproject.toml` with `tomllib`; assert `project.scripts["qtscreenshotter"] == "qtscreenshotter.cli:main"`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_qtscreenshotter_cli.py -v`; expect FAIL (no module).
- [ ] **Step 3: Implement** `cli.main` with `argparse` subparsers; add `[project.scripts] qtscreenshotter = "qtscreenshotter.cli:main"`; add marker `"screenshots: needs a real display and Screen Recording permission; run only with QTSCREENSHOTTER_SMOKE=1"` to `[tool.pytest.ini_options].markers`; add `.qtscreenshotter/` to `.gitignore`; in the `Makefile` change the `napoleon-gate` recipe to `python bin/check_napoleon_gate.py --target oeapp --target bin --target qtscreenshotter`, run `make napoleon-gate`, and regenerate `doc/quality/napoleon_gate_baseline.json` only if the gate reports pre-existing findings in the new package. Confirm ruff and mypy cover the new directory (`.venv/bin/ruff check qtscreenshotter`, `.venv/bin/mypy qtscreenshotter`).
- [ ] **Step 4: Run** the tests; expect PASS. Run `uv sync` then `.venv/bin/qtscreenshotter --help`; expect the command list.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): package skeleton and CLI entry point`.

### Task 2: Shot List model and loader (D3)

**Files:** Create `qtscreenshotter/shotlist.py`; Test `tests/test_qtscreenshotter_shotlist.py`.

**Interfaces:**
- Produces: `Locator(chapter: int | None, section: int | None, sentence: int | None, expect: str | None)` (frozen dataclass); `Shot(id, file, kind: Literal["window","composite","manual"], width: int | None, height: int | None, theme: Literal["light","dark"], scene: str | None, project: str | None, locator: Locator | None, text: Mapping[str,str], inputs: tuple[str,...], size_tolerance: int, needs_review: bool)`; `ShotList.load(path: Path) -> ShotList` (`.shots: tuple[Shot,...]`, `.get(id) -> Shot`, `.by_file(name) -> Shot | None`); `ShotListError(ValueError)`.
- The `width`/`height` of a `window` Shot are the captured rectangle in points (client area, no title bar or shadow, as the existing crops). The main window is sized from `window_size: tuple[int, int] | None` on the Shot, falling back to a top-level `[defaults]` table `window = [1337, 1006]` in the Shot List (`ShotList.default_window`). For the whole-window Shots (`light`, `dark`) the two are equal. Add `window_size` to `Shot`. Tests: `test_window_size_falls_back_to_defaults`, `test_defaults_table_optional`.
- A `composite` Shot also declares `width`, `height` (it is size-checked like any other) and `split: float | None` (fraction of the width, 0-1; the left part comes from `inputs[0]`, the rest from `inputs[1]`). Add `split` to `Shot`; `split` is only legal on a composite with two inputs.
- TOML shape: `[[shot]]` tables with keys equal to the field names; `locator` is an inline table `{chapter=1, section=1, sentence=2, expect="Hwæt"}`. Defaults: `kind="window"`, `theme="light"`, `size_tolerance=0`, `needs_review=false`.

- [ ] **Step 1: Write failing tests:** `test_loads_defaults`, `test_window_requires_width_and_height`, `test_composite_requires_inputs_size_and_forbids_scene`, `test_split_only_on_two_input_composite`, `test_manual_needs_only_id_and_file`, `test_duplicate_id_rejected`, `test_duplicate_file_rejected`, `test_composite_input_must_exist`, `test_unknown_key_rejected` (typos must not pass silently), `test_dark_and_light_same_size_not_enforced_here`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** with `tomllib`; every error is a `ShotListError` naming the shot id and key.
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, `make napoleon-gate` on touched files.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): Shot List model and loader`.

### Task 3: Doc reference scanner (D8)

**Files:** Create `qtscreenshotter/docrefs.py`; Test `tests/test_qtscreenshotter_docrefs.py`.

**Interfaces:**
- Produces: `DocReferenceScanner(repo_root: Path)` with `.scan() -> dict[str, tuple[str, ...]]` mapping an image file name to the sorted repo-relative doc paths referencing it.

- [ ] **Step 1: Write failing tests** against a `tmp_path` fixture repo: `.. thumbnail:: /_static/screenshot-a.png` and `.. image::`/`.. figure::` in `doc/source/**/*.rst` are found; `![](doc/source/_static/screenshot-b.png)` in `README.md` is found; a changelog line mentioning `screenshot-c.png` in prose is ignored; `doc/screenshot_shotlist.md` is ignored; a file referenced from two pages lists both; non-`screenshot-*` images are ignored.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** with two compiled regexes (directive line and markdown image). Only `doc/source/**/*.rst` and `README.md` are scanned.
- [ ] **Step 4: Run;** expect PASS. Then run the scanner against the real repo in a scratch REPL: expect 28 distinct files (all but `light` and `dark`).
- [ ] **Step 5: Commit** `feat(qtscreenshotter): scan docs for screenshot references`.

### Task 4: `check` command (D8)

**Files:** Create `qtscreenshotter/check.py`; Modify `qtscreenshotter/cli.py`; Test `tests/test_qtscreenshotter_check.py`.

**Interfaces:**
- Consumes: `ShotList`, `DocReferenceScanner`.
- Produces: `Finding(code: str, shot_id: str | None, message: str)`; `ShotListChecker(repo_root: Path, shotlist: ShotList, scene_names: frozenset[str])` with `.run() -> list[Finding]`. Codes: `unregistered-reference`, `orphan-file`, `unreferenced-entry`, `unknown-scene` (a Shot names a scene that is not registered), `missing-image`, `size-mismatch`. A `window` Shot with no `scene` at all is **not** a finding (it is `needs scene` in `status`), so CI stays green while scenes are still being written. CLI `check` prints one line per finding and returns 1 if any, else 0.

- [ ] **Step 1: Write failing tests,** one per code, plus `test_composite_inputs_need_no_reference` (an entry listed in another Shot's `inputs` is not `unreferenced-entry`), `test_shot_without_scene_is_not_a_finding`, `test_size_mismatch_uses_2x_and_tolerance` (a 1337x1006 pt Shot expects 2674x2012 px, accepts +/- `2*size_tolerance`), `test_manual_shots_skip_scene_and_size_checks`, and `test_cli_check_exit_codes`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** `ShotListChecker.run`; read PNG size with Pillow without decoding pixels. The CLI passes `scene_names()` from `qtscreenshotter.scenes` (created in Task 1; empty until Task 14).
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): check command`.

### Task 5: `status` command (D8)

**Files:** Create `qtscreenshotter/status.py`; Modify `cli.py`; Test `tests/test_qtscreenshotter_status.py`.

**Interfaces:**
- Produces: `ShotStatus(StrEnum)`: `FRESH`, `STALE`, `MISSING`, `NEEDS_SCENE`, `MANUAL`; `GitChangeClock(repo_root: Path)` with `.latest(paths: Sequence[Path]) -> float` (epoch seconds; for each path the max of its last commit time and, when the working tree has uncommitted changes to it, its mtime); `StatusReporter(repo_root, shotlist, clock: Callable[[Sequence[Path]], float])` with `.report() -> list[tuple[Shot, ShotStatus]]`.
- A Shot is `STALE` when its PNG mtime is older than `clock([scene source file, doc/screenshots.toml, oeapp/ui, oeapp/themes])`. The scene source file is `inspect.getsourcefile(get_scene(name))`. The whole Shot List file is used, not the entry (neither mtime nor `git log` has per-entry resolution), so editing any entry marks every Shot stale. A path with no commit and no working-tree change contributes 0.

- [ ] **Step 1: Write failing tests** with an injected fake clock: missing PNG -> `MISSING`; no scene -> `NEEDS_SCENE`; `kind="manual"` -> `MANUAL`; PNG older than clock -> `STALE`; newer -> `FRESH`. Plus `test_git_change_clock_uses_mtime_for_dirty_files` against a `tmp_path` git repo (init, commit a file, touch it later without committing, assert the clock returns the mtime).
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement.** `GitChangeClock` shells out to `git log -1 --format=%ct -- <paths>` and `git status --porcelain -- <paths>`.
- [ ] **Step 4: Run;** expect PASS. Run `.venv/bin/qtscreenshotter status` in the repo; expect it to run (no Shot List yet -> clear error naming `doc/screenshots.toml` and suggesting `bootstrap`).
- [ ] **Step 5: Commit** `feat(qtscreenshotter): status command`.

### Task 6: `bootstrap` command (D5)

**Files:** Create `qtscreenshotter/bootstrap.py`; Modify `cli.py`; Test `tests/test_qtscreenshotter_bootstrap.py`; Create `doc/screenshots.toml` (generated, then hand-edited in later tasks).

**Interfaces:**
- Produces: `Bootstrapper(repo_root: Path)` with `.build() -> str` (TOML text). CLI `bootstrap` writes `doc/screenshots.toml` and refuses to overwrite an existing file (`--force` not provided).
- Rules: for each `screenshot-*.png`, `id` is the stem minus `screenshot-`; a PNG whose `round(dpi)` is 144 gets `width, height = px // 2` (real files read 143.9926, so never compare to exactly 144); any other DPI gets `width, height = px` and `needs_review = true`; `screenshot-pdf-glossary` and `screenshot-heading-pdf` get `kind = "manual"`; `screenshot-themes` gets `kind = "composite"`, `inputs = ["light","dark"]`; `dark` gets `theme = "dark"`. No `scene` or `locator` is written.

- [ ] **Step 1: Write failing tests** with generated Pillow PNGs carrying `dpi=(143.9926,143.9926)`, `dpi=(72.009,72.009)` (odd size 601x730) and `dpi=(96.012,96.012)`: halving, `needs_review`, manual and composite kinds, output parses with `ShotList.load` once `scene` is absent for `window` Shots (so `ShotList.load` must accept a window Shot without a scene; `check`/`status` report it).
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** with Pillow `Image.info["dpi"]`.
- [ ] **Step 4: Run** tests; then run `.venv/bin/qtscreenshotter bootstrap` in the repo and `.venv/bin/qtscreenshotter check`; expect exactly six `size-mismatch` findings, one for each non-retina image (their pixel size was recorded as points, so the 2x rule expects double): `annotation-sidebar`, `full-translation`, `pos-presets-dialog`, `remembered-annotations-dialog`, `save-as-preset-button`, `settings`. Those six are the ones that change size on first retake. Missing scenes are not findings. Open the generated file and confirm 30 entries.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): bootstrap the Shot List` (include `doc/screenshots.toml`).

### Task 7: Scratch area and Snapshot (D2)

**Files:** Create `qtscreenshotter/scratch.py`, `qtscreenshotter/snapshot.py`; Test `tests/test_qtscreenshotter_snapshot.py`.

**Interfaces:**
- Produces: `ScratchArea(root: Path)`: `.purge_stale() -> None`, `.create() -> None`, `.cleanup() -> None`, properties `data_dir`, `db_path` (`root/projects/default.db`, parent in scratch so backups and the lock follow), `cache_dir`, `settings_dir` (`root/settings`; the worker derives it from `--scratch`, no env var), `staged_dir`; `.environment() -> dict[str, str]` returning `AENGLISC_TOOLKIT_DATA_PATH`, `AENGLISC_TOOLKIT_DB_PATH`, `AENGLISC_TOOLKIT_CACHE_PATH`. `Snapshot.take(live_db: Path, dest: Path) -> None` using `sqlite3.connect(uri=True)` and `.backup(dest_conn, pages=-1)`. The URI is `file:<live>?mode=ro` when `<live>-wal` exists (the real app is running, so a writer already owns the WAL files), and `file:<live>?immutable=1` when it does not (no writer exists, and `immutable` stops SQLite creating `-shm`/`-wal` beside the live file or checkpointing on close).
  `ScratchArea.create()` also creates `root/projects` (nothing else creates it when `AENGLISC_TOOLKIT_DB_PATH` is set, `oeapp/db.py:205`). `LiveFileWitness(live_db: Path)` with `.before()`, `.after() -> WitnessReport(changed: bool, details: str)` over the `.db`, `-wal`, `-shm` files (size, mtime_ns).
- `staged_dir` is `root.parent/"staged"` so cleanup of scratch never deletes staged images; both live under `.qtscreenshotter/`.

- [ ] **Step 1: Write failing tests:** `test_snapshot_copies_rows_from_wal_db` (create a WAL DB with one open writer connection and uncommitted-then-committed rows; snapshot contains the committed rows and passes `PRAGMA integrity_check`), `test_snapshot_leaves_live_files_untouched_when_app_closed` (hash of the `.db` and assert no `-wal`/`-shm` file appears beside it), `test_snapshot_reads_through_wal_when_app_running` (an open writer connection holds the WAL; the Snapshot has its committed rows and the live `.db`/`-wal` bytes are unchanged), `test_snapshot_fails_clearly_on_read_only_directory`, `test_environment_paths_all_under_root`, `test_cleanup_removes_scratch_but_not_staged`, `test_purge_stale_removes_leftover_scratch`, `test_witness_reports_info_not_error_on_change`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement.** The live path helper `resolve_live_db(override: Path | None) -> Path` goes in `snapshot.py`: `--db` override, else `oeapp.db.resolve_project_db_path()` (honours a pre-set `AENGLISC_TOOLKIT_DB_PATH`).
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): scratch area and live-DB Snapshot`.

### Task 8: Worker isolation guard (D2)

**Files:** Create `oeapp/identity.py` (`ORG_NAME = "Chris Malek"`, `APP_NAME = "Ænglisc Toolkit"`, `configure_identity() -> None`; imports only `PySide6.QtCore`), `qtscreenshotter/worker/__init__.py`, `qtscreenshotter/worker/isolation.py`; Modify `oeapp/ui/application.py` (call `configure_identity()` in place of its two inline `setOrganizationName`/`setApplicationName` lines) and `oeapp/ui/theming.py` (`default_assets_dir()` returns `Path(os.environ["AENGLISC_TOOLKIT_CACHE_PATH"]) / "theme"` when set); Test `tests/test_qtscreenshotter_isolation.py`.

**Interfaces:**
- Produces: `IsolationGuard(scratch_root: Path)` with `.redirect_settings() -> None` (calls `oeapp.identity.configure_identity()` (created in this task), which sets the organization and application names and imports nothing else from `oeapp`; then `QSettings.setDefaultFormat(IniFormat)` and `setPath(IniFormat, UserScope/SystemScope, <settings_dir>)`), `.verify_paths() -> None` raising `IsolationError` listing every offender among `get_app_data_path()`, `resolve_project_db_path()` and its parent, `default_assets_dir()`, `QSettings().fileName()`, and `BackupService`'s `db_path.parent/"backups"`; `.check_revision() -> None` calling `MigrationService.ensure_known_revision` (`oeapp/services/migration.py`) and converting its `UnknownDatabaseRevision` into `NewerDatabaseError`. `oeapp.db`, `oeapp.utils`, `oeapp.ui.theming` and the services are imported lazily inside `verify_paths`/`check_revision`, never at module level, so nothing but `oeapp.identity` runs before the settings redirect. Exit codes: `EXIT_ISOLATION = 4`, `EXIT_NEWER_DB = 3`.

- [ ] **Step 1: Write failing tests.** Anything that calls `redirect_settings()` runs in a fresh subprocess (`subprocess.run([sys.executable, "-c", ...])`), because `tests/conftest.py:110-152` pins `QSettings` for the whole session and an in-process redirect would break every later test. `test_default_assets_dir_honours_cache_env` imports the real `default_assets_dir` at module top (conftest monkeypatches `theming.default_assets_dir` session-wide, as `tests/test_theming.py:21` works around). Tests: `test_identity_sets_org_and_app_names`, `test_identity_module_imports_only_qtcore` (subprocess: `import oeapp.identity` leaves `oeapp.ui.application` out of `sys.modules`), `test_verify_paths_passes_when_all_under_scratch`; `test_verify_paths_names_each_offender` (point `AENGLISC_TOOLKIT_CACHE_PATH` outside scratch and assert the message names the theme cache); `test_settings_file_is_under_scratch_after_redirect` (assert `QSettings().fileName()` startswith scratch); `test_check_revision_raises_for_unknown_revision` (stamp a temp DB with a made-up revision); `test_default_assets_dir_honours_cache_env`; `test_importing_isolation_module_does_not_import_oeapp_ui` (fresh subprocess: after `import qtscreenshotter.worker.isolation` and `redirect_settings()`, `oeapp.ui.application` and `oeapp.db` are not in `sys.modules`).
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement.** `check_revision` mirrors `MainWindow._handle_migrations` (`oeapp/ui/main_window.py:1166-1175`) without showing the dialog.
- [ ] **Step 4: Run;** expect PASS. Run the existing theming tests: `.venv/bin/pytest tests -k theming -q`; expect no regressions.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): worker isolation guard and theme cache override`.

### Task 9: `build_app_for_capture` (D6)

**Files:** Modify `oeapp/ui/application.py`; Test `tests/test_application_capture_build.py`.

**Interfaces:**
- Produces: `build_app_for_capture(theme: str) -> tuple[QApplication, MainWindow]` that, in order: reuses or creates the `QApplication`, calls `register_fonts()`, `apply_ui_font(app)`, writes the theme key to `QSettings` then `apply_theme(theme)`, builds and shows `MainWindow`. It does not create a `QSystemTrayIcon`, does not call `begin_session` (no lock, no legacy migration, no logging setup), and does not schedule `_show_startup_dialog`.
- Consumes: `oeapp.identity.configure_identity` (Task 8). The worker runs `IsolationGuard` before calling this function; this function never calls it.

- [ ] **Step 1: Write failing tests** with spies: `test_capture_build_creates_no_tray_icon` (monkeypatch `QSystemTrayIcon` to raise on construction), `test_capture_build_takes_no_instance_lock` (monkeypatch `SingleInstanceGuard.acquire` to fail), `test_capture_build_schedules_no_startup_dialog`, `test_capture_build_applies_requested_theme`, `test_create_application_still_uses_configure_identity` (existing behaviour preserved).
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** the extraction. Keep `create_application`'s behaviour byte-for-byte equivalent.
- [ ] **Step 4: Run** the new tests and `.venv/bin/pytest tests -k "application or main_window or startup" -q`; expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `refactor(ui): extract build_app_for_capture from create_application`.

### Task 10: Locator resolver (D4)

**Files:** Create `qtscreenshotter/worker/locator.py`; Test `tests/test_qtscreenshotter_locator.py`.

**Interfaces:**
- Consumes: `Locator`, and the worker's runtime session (`oeapp.db.get_runtime_session()`), so the `Project` passed to `MainWindow.load_project` belongs to the same session the window uses.
- Produces: `ResolvedLocation(project: Project, sentence: Sentence | None, chapter_id: int | None, section_id: int | None, sentence_id: int | None)`; `LocatorResolver(session: Session)` with `.resolve(project_name: str, locator: Locator | None) -> ResolvedLocation`; `LocatorError(RuntimeError)`. `chapter`/`section` are 1-based `Chapter.number`/`Section.number` values; `sentence` is the 1-based index among that section's sentences in `display_order` across paragraphs; omitted levels mean "first". `expect` is a substring of `Sentence.text_oe`.

- [ ] **Step 1: Write failing tests** with a small project built through the existing model factories (see `tests/conftest.py`): resolves chapter 1/section 1/sentence 2; `test_missing_project_lists_existing_names` (Review Focus 1); `test_missing_chapter_message_names_what_exists`; `test_expect_mismatch_reports_found_and_expected`; `test_no_locator_resolves_project_only`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** by `Project.list(session=...)` plus relationship traversal; no new ORM methods. This is deliberately outside the models (AGENTS.md "fat ORM"): it is read-only traversal of existing relationships with no query of its own, and a model method would ship in the app for a developer tool.
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): locator resolver with expect assertion`.

### Task 11: Screen grab, scene context, scene runner (D1, D3)

**Files:** Create `qtscreenshotter/worker/grab.py`, `qtscreenshotter/worker/context.py`; Test `tests/test_qtscreenshotter_scenes.py`, `tests/test_qtscreenshotter_grab.py`.

**Interfaces:**
- Consumes: the scene registry from Task 1 (`scene`, `get_scene`, `SceneFn`), with `ctx` typed as `SceneContext` below.
- `ScreenGrabber(screen: QScreen, expected_dpr: float = 2.0)` with `.grab(rect: QRect) -> QImage` raising `GrabError` when `screen.devicePixelRatio() != expected_dpr` ("needs a 2x screen"), when `rect` exceeds `availableGeometry` ("needs WxHpt, screen offers WxHpt"), or when the image is blank/desktop-only ("check Screen Recording permission").
- `SceneContext(window, location: ResolvedLocation, shot: Shot, text: Mapping[str,str], grabber: ScreenGrabber)` with `.region(widget: QWidget, *, margin: int = 0) -> QRect` (global coordinates), `.with_popup(anchor: QWidget, popup: QWidget) -> QRect`, and `.capture_while_open(opener: Callable[[], None], rect_fn: Callable[[], QRect], *, timeout_ms: int = 5000) -> QImage`. `capture_while_open` arms a `QTimer` that polls every 50 ms, up to `timeout_ms`, for a visible popup or modal (`QApplication.activePopupWidget()` or `activeModalWidget()`), waits a 150 ms settle delay and for the event loop to go idle, grabs `rect_fn()`, closes the popup, and lets `opener()` return. For non-modal windows (the Help Center) there is `capture_visible(show: Callable[[], QWidget], rect_fn: Callable[[], QRect]) -> QImage`: it calls `show()`, waits for `isVisible()` and idle, grabs, and closes the widget. The watchdog only interrupts a nested event loop; a scene stuck in plain Python (a sleep or a loop) is stopped only by the parent's timeout (Task 12). A timeout, or an exception in the timer slot, is recorded on the context (a slot cannot raise through the nested `exec()`), the popup is closed, and `SceneTimeout`/the recorded error is raised after `opener()` returns.
- `SceneRunner(context, *, scene_timeout_s: int = 60)` runs one Shot and returns `QImage`. Per Shot it: (1) `prepare_window()` sizes the main window to `shot.window_size` or the Shot List default (never to the declared capture size, which is only the grabbed rectangle), moves it to the top-left of `window.screen().availableGeometry()`, parks the pointer at a screen corner with `QCursor.setPos` (no hover states in the capture), calls `activateWindow()` and `raise_()`, processes events until idle, waits 300 ms, and waits until `ui_db_busy()` is false and the status-bar message is clear; the grabber uses `window.screen()`; (2) loads the project with `MainWindow.load_project(location.project)` and, when `location.sentence` exists, `ProjectWorkspace.navigate_to_sentence(chapter_id, section_id, sentence_id)` using the ids carried on `ResolvedLocation`; (3) runs the scene under a watchdog `QTimer` that, after `scene_timeout_s`, closes any active popup/modal and marks the Shot failed (deferred raise as above); (4) if the scene returned a `QRect`, grabs it, otherwise returns the image captured by `capture_while_open`. A `GrabError` or scene exception becomes that Shot's failure and never ends the worker.

- [ ] **Step 1: Write failing tests** (offscreen is fine here; the grabber takes an injected fake `QScreen`-like and fake image source): `test_grab_rejects_non_2x_screen`, `test_grab_rejects_region_larger_than_available_geometry` (Review Focus 2; message contains both sizes), `test_grab_rejects_blank_image`, `test_capture_while_open_grabs_popup_then_closes_it` (a `QMenu` opened via `exec` in `opener`; assert the rect_fn was evaluated while visible and the menu is closed afterwards), `test_capture_while_open_times_out_when_nothing_opens` (error raised after `opener()` returns, popup closed), `test_blank_detection_names_screen_recording_permission` (a uniform-colour image, or one with pixel standard deviation below 1.0, fails with a message containing "Screen Recording"), `test_prepare_window_sizes_and_positions` (window ends at the Shot's window size at the top-left of the available geometry; activation is asserted only in the smoke test, since `isActiveWindow` is unreliable offscreen), `test_capture_visible_for_non_modal_window`, `test_scene_watchdog_fails_only_that_shot`, `test_runner_loads_project_and_navigates_to_sentence`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement.** The popup rect for menu Shots is `region(anchor).united(popup.geometry())` - provide `SceneContext.with_popup(anchor: QWidget, popup: QWidget) -> QRect`.
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): grabber, scene context and registry`.

### Task 12: Worker entry and parent runner (D6)

**Files:** Create `qtscreenshotter/worker/__main__.py`, `qtscreenshotter/runner.py`; Test `tests/test_qtscreenshotter_runner.py`.

**Interfaces:**
- Produces: `python -m qtscreenshotter.worker --scratch DIR --shotlist PATH --theme light|dark --ids a,b,c` which runs in this order: `IsolationGuard.redirect_settings()`, `verify_paths()`, `check_revision()`, `build_app_for_capture(theme)`, per Shot `LocatorResolver` + `SceneRunner`, write `<staged_dir>/<id>.png`, and append one line per Shot to `<staged_dir>/results-<theme>.jsonl` as each finishes: `{"id", "ok", "message"}`. One Shot failing never stops the others. After the last Shot the worker stops the backup timer and the autosave service and exits with `os._exit(0)`: it never calls `MainWindow.close`, which can raise the unsaved-changes prompt. Before the first Shot it waits until `ui_db_busy()` is false so the startup backup check cannot paint "Backing up..." over a capture.
- `ShotResult(id: str, ok: bool, message: str)`; `CaptureRunner(scratch: ScratchArea, shotlist: ShotList, live_db: Path, python: str = sys.executable, timeout_s: int = 300, worker_module: str = "qtscreenshotter.worker", extra_env: Mapping[str, str] | None = None)` with `.run(ids: Sequence[str] | None, themes: Sequence[str]) -> list[ShotResult]`: purge/create scratch; delete any existing `<staged>/<id>.png` for each requested id and any `results-*.jsonl` (so a stale image from an earlier run can never be promoted); `Snapshot.take`; one subprocess per theme with `ScratchArea.environment()` and the repo root as cwd; each worker runs only the requested Shots whose `shot.theme` equals its theme; kill on timeout and still read the `.jsonl` lines the worker had already written (Shots that finished before the kill keep their results); remove `QT_QPA_PLATFORM` from the child's environment (a maintainer shell with `offscreen` would otherwise fail every Shot with "needs a 2x screen"); always `cleanup()` and report the `LiveFileWitness` outcome. A `GrabError` or scene error is a per-Shot `ok=false` result, never a worker exit. A worker that exits with 3 or 4 yields a result per requested Shot with the matching message; a worker killed by timeout yields failures for every Shot with no result.

- [ ] **Step 1: Write failing tests** using a stub worker module put on `PYTHONPATH` through `extra_env` and selected with `worker_module`: `test_runner_collects_results_per_theme`, `test_failed_shot_does_not_stop_others`, `test_timeout_kills_worker_and_reports_every_pending_shot` (Review Focus 3, with a stub that sleeps), `test_exit_code_3_reports_newer_database`, `test_scratch_removed_after_run_even_after_timeout`, `test_staged_images_from_earlier_shots_survive_timeout`, `test_partial_results_survive_a_kill` (the stub writes one `.jsonl` line then sleeps; that Shot is reported `ok`, the pending ones failed), `test_child_environment_has_no_qt_qpa_platform`.
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement** the runner with `subprocess.Popen` and `communicate(timeout=...)`.
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): worker entry point and capture runner`.

### Task 13: Staging validation, promote, composite (D7)

**Files:** Create `qtscreenshotter/staging.py`, `qtscreenshotter/composite.py`; Modify `cli.py` (wire `capture`, `promote`); Test `tests/test_qtscreenshotter_staging.py`, `tests/test_qtscreenshotter_composite.py`.

**Interfaces:**
- Produces: `StagedImageValidator(shot) .validate(path: Path) -> str | None` (None means valid; message otherwise: size not `2*width x 2*height` within `2*size_tolerance`, or blank); `Promoter(staged_dir: Path, static_dir: Path)` with `.promote(ids: Sequence[str], valid: Mapping[str, bool]) -> PromoteReport(copied: list[str], unchanged: list[str], skipped: list[str])` comparing pixel hashes (`hashlib.sha256(img.convert("RGBA").tobytes())`) and copying only when different; an `unchanged` file keeps its bytes but gets its mtime set to now with `os.utime`, so `status` sees a re-verified Shot as fresh without a git change; a Shot whose capture failed is in `skipped` and its existing file is untouched. The standalone `promote` command builds `valid` from `results-*.jsonl` (a Shot is valid only if its result is `ok` **and** `StagedImageValidator` accepts the image), so a failed Shot is never promoted even if an old PNG sits in staging. `CompositeBuilder(shotlist: ShotList)` with `.build(shot: Shot, staged_dir: Path) -> Path` building from `inputs`' staged images.
- CLI `capture [--only ID...] [--page PAGE] [--theme light|dark] [--promote] [--accept-size] [--db PATH]` selects Shots (`--page` uses `DocReferenceScanner`), runs `CaptureRunner`, validates, builds composites, prints a per-Shot table plus the live-file witness line, and promotes only with `--promote`; `promote` promotes whatever is staged and valid. `--accept-size` rewrites the declared `width`/`height` of a Shot in `doc/screenshots.toml` from its staged image (after printing the change). It is a targeted text edit of that Shot's `[[shot]]` block (find the block by its `id = "..."` line, replace only the two lines), because `tomllib` is read-only and a dump would destroy comments. `--page PAGE` selects Shots referenced by any doc whose repo-relative path contains `PAGE` as a substring. `--theme` limits the run to Shots whose declared `theme` matches.
- The `themes` composite rule is already decided from the existing image: a vertical split. The left part is `light`, the right part is `dark`, the seam is at `split = 0.515` of the width (about 1377 px of 2674; measured from `screenshot-themes.png`). `CompositeBuilder` crops both inputs to the shorter height, takes `[0, seam)` from `inputs[0]` and `[seam, width)` from `inputs[1]`. `light` and `dark` are declared at the same point size (the existing `dark` is 4 px shorter).

- [ ] **Step 1: Write failing tests:** validator size/blank cases; `test_promote_copies_only_changed_pixels` (same pixels, different PNG metadata -> `unchanged`); `test_failed_shot_never_overwrites_existing_image`; `test_capture_only_themes_also_captures_inputs`; `test_page_filter_selects_shots_on_that_page`; `test_accept_size_rewrites_toml_after_validation`, `test_accept_size_preserves_comments_and_other_entries`, `test_accept_size_does_not_match_id_substrings` (`id = "dark"` must not edit `heading-dark`), `test_accept_size_adds_width_height_when_absent`, `test_promote_refuses_shot_with_failed_result_even_if_png_staged`, `test_promote_touches_unchanged_file_mtime`; `test_composite_splits_left_light_right_dark_at_split_fraction` (two solid-colour images of different heights: output is the shorter height, left of the seam is the first colour, right of it the second).
- [ ] **Step 2: Run;** expect FAIL.
- [ ] **Step 3: Implement.** Declare `light` and `dark` at the same point size and the `themes` entry with `inputs = ["light", "dark"]`, `split = 0.515` in `doc/screenshots.toml`.
- [ ] **Step 4: Run;** expect PASS. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): staging validation, promote, composites, capture command`.

### Task 14: Three pilot scenes and smoke test (D10)

**Files:** Create `qtscreenshotter/scenes/windows.py` (`main_window`), `qtscreenshotter/scenes/menus.py` (`mark_as_menu`), `qtscreenshotter/scenes/dialogs.py` (`refused_move_warning`); Modify `doc/screenshots.toml` (entries for `light`, `heading-section-menu`, `heading-refused`); Test `tests/test_qtscreenshotter_smoke.py` (marked `screenshots`).

**Interfaces:**
- Scenes: `main_window` returns the region of the central workspace; `mark_as_menu` locates the sentence card for `ctx.location.sentence` via `ProjectWorkspace.navigate_to_sentence`, opens the card's "Mark as" pill menu via `capture_while_open`, and captures `ctx.with_popup(card, menu)`; `refused_move_warning` performs **Add Sentence -> Before** on a chapter-heading sentence and captures the resulting warning dialog via `capture_while_open`.
- Pilot Shot List entries use the real project and locator the maintainer names in Step 1.
- Smoke test: `@pytest.mark.screenshots` plus `@pytest.mark.skipif(os.environ.get("QTSCREENSHOTTER_SMOKE") != "1", reason="needs a real display and Screen Recording permission")`; runs `qtscreenshotter capture --only light` as a subprocess with `QT_QPA_PLATFORM` removed from the environment; asserts exit 0 and a staged `light.png` of the declared 2x size.

- [ ] **Step 1 (stop here and ask the maintainer; an autonomous executor must not guess):** which live projects and positions to use for the pilots (the heading-section-menu needs a prose project, second sentence of the first section, first sentence a chapter heading) and whether the pilots should use `expect` strings; record the answers in `doc/screenshots.toml`.
- [ ] **Step 2: Write the smoke test and the three Shot List entries;** run `QTSCREENSHOTTER_SMOKE=1 .venv/bin/pytest tests/test_qtscreenshotter_smoke.py -v`; expect FAIL (scenes missing).
- [ ] **Step 3: Implement the three scenes** against the real UI, using Task 11's helpers.
- [ ] **Step 4: Run** `.venv/bin/qtscreenshotter capture --promote --only light heading-section-menu heading-refused`; expect three PNGs promoted into `doc/source/_static/`, an unchanged-live-file witness line, and `git status` showing exactly those three files changed (git is the undo). Run `qtscreenshotter check`; expect no findings for the three pilot Shots.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): pilot scenes for window, popup menu and dialog`.

### REVIEW GATE - stop here

The maintainer compares the three promoted pilot images (use `git diff` or Preview against `git show HEAD:<path>`) with the existing ones and either accepts them or lists what must change in the approach (popup placement, crop, sizing, permission handling). **No Phase 2 task starts until the maintainer says the pilots are accepted.**

## Phase 2 - Remaining Shots, CI, docs, skill

The existing image is the acceptance reference for every scene: stage it, then the maintainer compares against the current file. Each task adds scenes to the matching module, Shot List entries with locators/`expect`, and ends with `qtscreenshotter check` clean for those Shots.

### Task 15: Popup-menu scenes (9 Shots)

`heading-chapter-menu`, `heading-subsection-menu`, `verse-section-menu` (toolbar section dropdown, not Mark as), `verse-no-section-heading`, `mark-as-menu`, `propagate-context-menu`, `remember-context-menu`, `apply-remembered-menu`, `annotation-preset-dropdown`.

**Files:** Modify `qtscreenshotter/scenes/menus.py`, `doc/screenshots.toml`.
- [ ] **Step 1:** Add the nine Shot List entries (locators from `doc/screenshot_shotlist.md`: chapter heading in a prose project or a verse project's first chapter; subsection on a later sentence; a verse section for the dropdown).
- [ ] **Step 2:** Implement scenes reusing `mark_as_menu` with different locators where the menu is the same; context-menu scenes post a `QContextMenuEvent` at the token's position to the OE text edit whose `contextMenuEvent` is at `oeapp/ui/oe_text_edit.py:1635` (it opens the menu with `exec`, so use `capture_while_open`).
- [ ] **Step 3:** `qtscreenshotter capture --only <the nine>`; expect nine staged PNGs, none failed.
- [ ] **Step 4:** Maintainer compares each against the existing image; fix scenes until accepted. Ruff, mypy, napoleon gate.
- [ ] **Step 5: Commit** `feat(qtscreenshotter): popup menu scenes`.

### Task 16: Dialog scenes (8 Shots)

`new-project-dialog` (uses typed-in `text` from the Shot List), `settings`, `pos-presets-dialog`, `save-as-preset-button`, `remembered-annotations-dialog`, `heading-cleared-dialog` (prose project: "Not a heading" on a chapter heading whose next sentence is a section heading), `help-center`, `annotation-modal`.

**Files:** Modify `qtscreenshotter/scenes/dialogs.py`, `doc/screenshots.toml`.
- [ ] **Step 1:** Add the eight entries. **Step 2:** Implement scenes with `capture_while_open` (modal dialogs) or `capture_visible` (the Help Center and any other non-modal window); the New Project scene types the Shot List `text` into the dialog fields on the scratch DB only and never saves. **Step 3:** `capture --only <the eight>`; expect eight staged PNGs. **Step 4:** Maintainer comparison and fixes; ruff, mypy, napoleon gate. **Step 5: Commit** `feat(qtscreenshotter): dialog scenes`.

### Task 17: Window and region scenes (7 Shots)

`dark` (and `light` already done), `annotation-sidebar`, `chapter-section-toolbar`, `full-translation`, `heading-full-translation` (chapter heading in capitals and bold, section heading bold, subsection italics, one heading with no Modern English), `notes`, `idiom-selection`.

**Files:** Modify `qtscreenshotter/scenes/windows.py`, `doc/screenshots.toml`.
- [ ] **Step 1:** Add the entries. **Step 2:** Implement scenes; the Full Translation window is opened through the real menu action on the scratch window. **Step 3:** `capture --only <the seven>`; expect seven staged PNGs. **Step 4:** Maintainer comparison and fixes; ruff, mypy, napoleon gate. **Step 5: Commit** `feat(qtscreenshotter): window and region scenes`.

### Task 18: Composite `themes`, full run, promote

**Files:** Modify `doc/screenshots.toml` (finalize `themes` entry per Task 13's recorded join rule).
- [ ] **Step 1:** `qtscreenshotter capture --theme light` then `--theme dark`, then `qtscreenshotter capture --only themes`; expect `themes.png` at its declared 2x size, left half light and right half dark. Note: the existing `screenshot-light.png` is a byte-identical copy of `screenshot-themes.png`, so retaking `light` makes it a true light-theme shot for the first time.
- [ ] **Step 2:** Maintainer reviews the staged set; then `qtscreenshotter promote`. Run `git status`; expect only the changed PNGs under `doc/source/_static/` plus `doc/screenshots.toml`.
- [ ] **Step 3:** `qtscreenshotter status`; expect every Shot `FRESH` except the two `MANUAL` PDFs. `qtscreenshotter check`; expect exit 0 (the six `size-mismatch` findings from Task 6 are gone because the six non-retina images were retaken at 2x).
- [ ] **Step 4:** Build the docs (`make -C doc html` or the project's docs target) and confirm no broken image references.
- [ ] **Step 5: Commit** `docs: retake screenshots with qtscreenshotter`.

### Task 19: CI check and runbook

**Files:** Create `.github/workflows/docs-screenshots.yml`, `doc/source/runbook/screenshots.rst`; Modify `doc/source/index.rst` (the Development toctree, which holds `runbook/*`; there is no `runbook/index.rst`). `doc/screenshot_shotlist.md` is left alone: its per-shot prose has no home in the Shot List.
- [ ] **Step 1:** Workflow (Python 3.14 like `windows-build.yml`; added only now, because `check` is red until Task 18 retakes the six non-retina images): checkout, `uv sync`, `uv run qtscreenshotter check`. Locally run `uv run qtscreenshotter check`; expect exit 0, then add a fake `thumbnail` to a temp doc and expect exit 1 (undo after).
- [ ] **Step 2:** Runbook: commands, Screen Recording permission, the 2x-screen requirement, where scratch lives, how to add a Shot, what `needs_review` means, an occlusion warning (close other windows, do not touch the machine during a run, keep the terminal off the capture region, since `grabWindow` captures whatever is on screen), and that `status` is meaningful only on the maintainer's machine (a fresh clone resets every mtime).
- [ ] **Step 3:** Build the docs; expect no warnings for the new page.
- [ ] **Step 4: Commit** `docs: qtscreenshotter runbook and CI check`.

### Task 20: Maintenance skill, bundle verification

**Files:** Create `.claude/skills/qtscreenshotter-config/SKILL.md` (and references) using the `/skill-creator` skill.
- [ ] **Step 1:** Invoke `/skill-creator`; the skill teaches: run `qtscreenshotter check`, add the reported entries to `doc/screenshots.toml` (schema and defaults from `shotlist.py`), write or reuse a scene in `qtscreenshotter/scenes/`, run `capture --only`, never edit `_static` PNGs by hand.
- [ ] **Step 2:** Run the skill's own eval prompts (adding a Shot for a new fictional dialog) and confirm it produces a valid entry that passes `check`.
- [ ] **Step 3:** Verify the packaged app excludes the tool: build the app bundle per `doc/source/runbook/packaging.rst` and confirm no `qtscreenshotter` directory inside it.
- [ ] **Step 4: Commit** `feat: qtscreenshotter maintenance skill`.

---

## Self-review notes

- ADR coverage: D1 (Task 11, 14), D2 (7, 8, 9), D3 (2, 11), D4 (10), D5 (6, 13), D6 (9, 12), D7 (13), D8 (1, 4, 5, 6, 13), D9 (tests in every task, smoke in 14, CI in 19), D10 (14, gate, 20).
- ADR clarifications this plan relies on (the ADR text is updated to match): `promote` refreshes the mtime of an unchanged image (D7); `status` staleness uses the whole Shot List file (D8); `check` scans only `screenshot-*` images (D8); composites declare a size and a `split` fraction, and the `themes` join is a vertical split at 0.515 (D3); the three pilots are promoted before the review gate (D10).
- First-run effects to expect: six `size-mismatch` findings straight after `bootstrap`; `light` changes from a copy of `themes` to a real light shot.
