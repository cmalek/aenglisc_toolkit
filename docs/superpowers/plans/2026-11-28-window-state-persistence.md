# Window Geometry and Splitter Persistence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The main window reopens at its last size, position and splitter layout, never larger than the screen it opens on, with a View → Reset Layout escape hatch.

**Architecture:** `ScreenFit` (new) answers "how much room does this screen offer" and clamps rectangles to it. `WindowStateStore` (new) saves, restores and resets two `QSettings` keys using `ScreenFit`. `MainWindow` owns one store, restores at the end of `build_main_window`, saves first in `closeEvent`. `MainMenu` gains a View menu whose Reset Layout calls `store.reset()`.

**Tech Stack:** Python, PySide6 6.12 (`QSettings`, `QMainWindow.saveGeometry/restoreGeometry`, `QSplitter.saveState/restoreState`, `QGuiApplication.screenAt`), pytest with the offscreen platform.

**Spec:** `doc/source/architecture/adr_0017_window_state_persistence.rst` (Accepted). Later: `adr_0018_details_dock_widget.rst` removes the splitter and adds `window/state`; do not implement that here.

## Global Constraints

- Python: `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; change directory only with `/usr/bin/cd`.
- Settings keys, exactly: `window/geometry` (`saveGeometry()`), `window/splitter` (`main_splitter.saveState()`). No `window/state` and no `LAYOUT_VERSION` (ADR 0018).
- Default size: `MAIN_WINDOW_GEOMETRY`'s width and height (1600 x 800) capped at 90% of the launch screen's `availableGeometry`, centred. A restored size may use up to 100% of the available area.
- Launch screen: the screen under the mouse cursor, else the primary screen.
- Restore order: geometry, then screen-fit clamp, then splitter.
- `save()` can never raise; it logs and ends with `QSettings.sync()`.
- Settings come from `app_context.settings`. Tests already get a cleared `QSettings` per test (`isolated_qsettings` in `tests/conftest.py`); add no new fixture.
- New UI classes live in `oeapp/ui/`. Docstring contract and `#:` attribute comments per AGENTS.md; methods at most 60 lines.
- Do not commit or push unless the user asks. No Alembic migration (no ORM change).
- Pre-existing failure to ignore, and report as unchanged: `tests/test_edit_menu.py::test_keybindings_list_frozen_bindings[path1-frozen1]`. Test files already show ruff `S101`/`EM101` findings; only new non-style findings count.
- Offscreen screen is about 800 x 600. Tests that depend on a screen size patch `ScreenFit` instead of relying on it.

## Review Focus

- Saved geometry from a large external monitor opened on a laptop screen: window must shrink and sit fully on screen (Tasks 1, 2).
- Corrupt or wrong-typed saved value (hand-edited plist, a `str` where bytes belong): defaults apply, no crash, the other key still restores (Task 2).
- Settings write fails at quit (read-only or locked preferences file): `closeEvent` still stops the timers and finishes (Task 2).
- No screen reported (headless or screenless session): `for_launch_screen` still returns usable bounds (Task 1).
- Reset Layout while the window is maximized or the splitter was dragged: window returns to the normal default size and the default splitter (Task 2).

---

### Task 1: `ScreenFit`

**Files:**
- Create: `oeapp/ui/screen_fit.py`
- Test: `tests/test_screen_fit.py`

**Interfaces:**
- Produces:
  ```python
  class ScreenFit:
      DEFAULT_FRACTION: Final[float] = 0.9
      def __init__(self, available: QRect) -> None: ...
      @classmethod
      def for_launch_screen(cls) -> "ScreenFit": ...   # cursor screen, else primary, else QRect(0, 0, 1920, 1080)
      @classmethod
      def for_widget(cls, widget: QWidget) -> "ScreenFit": ...  # widget.screen().availableGeometry()
      def default_geometry(self, width: int, height: int) -> QRect: ...
      def clamp(self, frame: QRect) -> QRect: ...
      def bound_minimum(self, hint: QSize) -> QSize: ...
  ```

- [ ] **Step 1: Write failing tests** in `tests/test_screen_fit.py`, with `available = QRect(0, 25, 1440, 875)` unless stated:
  - `test_default_geometry_caps_at_ninety_percent_and_centres`: `default_geometry(1600, 800) == QRect(72, 69, 1296, 787)`.
  - `test_default_geometry_keeps_preferred_size_on_large_screen`: available `QRect(0, 0, 2560, 1415)` gives `QRect(480, 307, 1600, 800)`.
  - `test_clamp_shrinks_and_moves_onto_screen`: `clamp(QRect(-50, 10, 2000, 1200)) == QRect(0, 25, 1440, 875)`.
  - `test_clamp_moves_overhanging_frame_back`: `clamp(QRect(1300, 700, 400, 300)) == QRect(1040, 600, 400, 300)`.
  - `test_clamp_leaves_fitting_frame_alone`: `clamp(QRect(100, 100, 500, 400))` returns it unchanged.
  - `test_bound_minimum_never_exceeds_available`: `bound_minimum(QSize(1500, 500)) == QSize(1440, 500)`.
  - `test_for_launch_screen_without_screens`: patch `QGuiApplication.screenAt` and `QGuiApplication.primaryScreen` to return `None`; `for_launch_screen().default_geometry(1600, 800)` fits inside `QRect(0, 0, 1920, 1080)`.
  - `test_for_launch_screen_prefers_cursor_screen`: patch `screenAt` to return a stub whose `availableGeometry()` is `QRect(0, 0, 1000, 700)` and `primaryScreen` to a stub with a different rectangle; assert the cursor screen's rectangle is used.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_screen_fit.py -v`. Expected: collection FAIL, module missing.
- [ ] **Step 3: Implement `ScreenFit`** exactly as the interface above. `default_geometry` uses `int(available.width() * DEFAULT_FRACTION)` and `//2` for centring; `clamp` shrinks each dimension to the available size, then moves the top-left so the frame lies inside `available`.
- [ ] **Step 4: Run** the same command. Expected: 8 passed.

---

### Task 2: `WindowStateStore`

**Files:**
- Create: `oeapp/ui/window_state_store.py`
- Test: `tests/test_window_state_store.py`

**Interfaces:**
- Consumes: `ScreenFit.for_widget(widget) -> ScreenFit`, `ScreenFit.clamp(QRect) -> QRect` (Task 1); `oeapp.services.logs.get_logger`.
- Produces:
  ```python
  GEOMETRY_KEY: Final[str] = "window/geometry"
  SPLITTER_KEY: Final[str] = "window/splitter"

  class WindowStateStore:
      def __init__(self, window: QMainWindow, splitter: QSplitter,
                   settings: QSettings, apply_defaults: Callable[[], None]) -> None: ...
      def save(self) -> None: ...      # never raises; logs failures; ends with settings.sync()
      def restore(self) -> None: ...   # geometry, clamp, splitter; each independent
      def reset(self) -> None: ...     # showNormal(), remove both keys, apply_defaults()
  ```
  A private `_read_bytes(key) -> QByteArray | None` returns `None` for anything that is not `QByteArray` or non-empty `bytes`.

- [ ] **Step 1: Write failing tests.** Build a `QMainWindow` plus a two-widget horizontal `QSplitter` per test; patch `ScreenFit.for_widget` to return `ScreenFit(QRect(0, 0, 3000, 2000))` unless a test says otherwise.
  - `test_round_trip_restores_size`: resize to 640 x 420, `save()`, resize a second window to 500 x 400, `restore()`, assert its size is 640 x 420.
  - `test_round_trip_restores_splitter`: `setSizes([300, 200])`, show and `processEvents()` as in `tests/test_main_window.py::TestSidebarResizing`, `save()`; a second splitter restores to the same sizes.
  - `test_restore_with_nothing_saved_keeps_defaults`: size unchanged.
  - `test_wrong_typed_value_is_ignored`: `settings.setValue(GEOMETRY_KEY, "garbage")`; `restore()` leaves size unchanged and raises nothing.
  - `test_corrupt_bytes_are_ignored`: `setValue(GEOMETRY_KEY, QByteArray(b"junk"))`; size unchanged.
  - `test_bad_geometry_does_not_block_splitter`: bad geometry key plus a valid splitter key; the splitter still restores.
  - `test_restore_clamps_to_small_screen`: save at 1200 x 700, then restore with `for_widget` patched to `ScreenFit(QRect(0, 0, 800, 600))`; resulting frame fits inside 800 x 600.
  - `test_save_failure_never_raises`: pass a settings stub whose `setValue` raises `RuntimeError`; `save()` returns normally and a log call is recorded (patch the module's logger).
  - `test_reset_removes_keys_and_applies_defaults`: after `save()`, `reset()` leaves `settings.contains(GEOMETRY_KEY)` and `contains(SPLITTER_KEY)` false and calls `apply_defaults` once.
  - `test_reset_leaves_maximized_state`: `window.setWindowState(Qt.WindowState.WindowMaximized)`, `reset()`, assert `not window.isMaximized()`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_window_state_store.py -v`. Expected: collection FAIL.
- [ ] **Step 3: Implement `WindowStateStore`** per the interface. `restore()` calls `window.restoreGeometry`, then replaces the frame with `ScreenFit.for_widget(window).clamp(window.frameGeometry())` and applies it with `setGeometry`/`move`, then `splitter.restoreState`; a failed or missing key skips only that step.
- [ ] **Step 4: Run** the same command. Expected: 10 passed.

---

### Task 3: Wire the store into `MainWindow`

**Files:**
- Modify: `oeapp/ui/main_window.py` (`create_application` ~line 688, `build_main_window` ~269-330, `closeEvent` ~763)
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `ScreenFit.for_launch_screen/default_geometry/for_widget/bound_minimum` (Task 1); `WindowStateStore(window, splitter, settings, apply_defaults)`, `.save()`, `.restore()` (Task 2); `AppContext.settings` (already set before `build()`).
- Produces: `MainWindow.apply_default_layout(self) -> None` (normal window state, `default_geometry(*MAIN_WINDOW_GEOMETRY[2:])`, splitter sizes `[width - SIDEBAR_WIDTH, SIDEBAR_WIDTH]`); attribute `MainWindow.window_state: WindowStateStore`. Task 4 calls `main_window.window_state.reset()`.

- [ ] **Step 1: Write failing tests** in a new `TestWindowStatePersistence` class using the existing `main_window` fixture:
  - `test_close_event_saves_layout`: `main_window.closeEvent(QCloseEvent())`; `QSettings().contains("window/geometry")` and `contains("window/splitter")` are true.
  - `test_second_window_restores_saved_size`: write a `window/geometry` produced from a 900 x 560 window (with `ScreenFit.for_widget` patched to a large area), build a new `MainWindow(app_context=AppContext(session=db_session))`, assert its size is 900 x 560.
  - `test_default_size_fits_small_screen`: patch `ScreenFit.for_launch_screen` to `ScreenFit(QRect(0, 0, 1280, 720))`; a fresh window's `frameGeometry()` is inside that rectangle and no wider than 1152.
  - `test_apply_default_layout_is_idempotent`: call it twice; geometry equal.
  - `test_close_event_saves_before_backup_timer_stops`: with a stub timer recording calls, patch `main_window.window_state.save` to record; assert `save` precedes the timer's `stop`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_main_window.py -k WindowStatePersistence -v`. Expected: FAIL (`window_state` missing).
- [ ] **Step 3: Implement.** Remove the `setGeometry(*MAIN_WINDOW_GEOMETRY)` line from `create_application`. In `build_main_window`, replace the `setSizes` block with a call to the new `apply_default_layout()` after the splitter is added to the layout; then create `self.window_state`, call `self.window_state.restore()`, and finally `self.setMinimumSize(ScreenFit.for_widget(self).bound_minimum(self.minimumSizeHint()))`. In `closeEvent`, call `self.window_state.save()` as the first statement. Keep `MAIN_WINDOW_GEOMETRY` as the cap.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_main_window.py -v`. Expected: all pass, including the existing `TestSidebarResizing::test_sidebar_starts_at_default_width`. If that test fails because the content column's minimum width exceeds the default width on the 800 x 600 offscreen screen, that is the small-screen risk ADR 0017 warns about: do not loosen the assertion; patch `ScreenFit.for_launch_screen` to a 1600 x 900 area inside that test and record the finding for Task 6.
- [ ] **Step 5: Measure the minimum.** Run a one-off script that builds `MainWindow` offscreen and prints `minimumSizeHint()`. Write the number into ADR 0017 D5a ("The exact minimum is chosen during implementation") and into Task 6's manual check.

---

### Task 4: View menu with Reset Layout

**Files:**
- Modify: `oeapp/ui/menus.py` (new `ViewMenu`; `MainMenu.build` ~line 80)
- Test: `tests/test_menus.py`

**Interfaces:**
- Consumes: `main_window.window_state.reset() -> None` (Task 3).
- Produces: `class ViewMenu` with `__init__(self, main_menu: MainMenu, main_window: MainWindow)`, `populate()`, attributes `view_menu: QMenu` and `reset_layout_action: QAction`. `MainMenu.build` creates `self.view_menu_obj = ViewMenu(self, self.main_window)` right after the Edit menu. ADR 0018 adds the dock toggle to `view_menu`.

- [ ] **Step 1: Write failing tests** in `tests/test_menus.py` using `mock_main_window` with `window_state = MagicMock()` set on it:
  - `test_view_menu_lists_reset_layout`: `_non_separator_action_texts(menu.view_menu_obj.view_menu) == ["&Reset Layout"]`.
  - `test_reset_layout_calls_store`: `reset_layout_action.trigger()`; `mock_main_window.window_state.reset.assert_called_once_with()`.
  - `test_view_menu_sits_between_edit_and_project`: top-level menu titles order is `File, Edit, View, Project, ...` (read from `menuBar().actions()`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_menus.py -k view -v`. Expected: FAIL.
- [ ] **Step 3: Implement `ViewMenu`** following the shape of `WindowMenu`; the action's `triggered` connects to a method, not a lambda. Insert it in `MainMenu.build`; confirm the existing top-level order assertions in `tests/test_menus.py` still hold and update them for the new menu.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_menus.py tests/test_edit_menu.py -v`. Expected: only the pre-existing `test_keybindings_list_frozen_bindings[path1-frozen1]` failure.

---

### Task 5: Help, changelog

**Files:**
- Modify: `oeapp/help/topics/start-here.md`, `doc/source/changelog.rst`
- Rebuilt: compiled help assets via `make help-assets`

- [ ] **Step 1:** In `start-here.md`, add to the main-window section one sentence that the window reopens at its last size and splitter position and always fits the screen, and one line that **View → Reset Layout** restores the default size and layout. Use the topic's existing tone.
- [ ] **Step 2:** In `doc/source/changelog.rst`, under `1.3.0 (unreleased)`, add an `Enhancements` section (between Breaking changes and Changed): the main window remembers its size, position and splitter layout; it now opens sized to fit your screen (at most 90% on first run); **View → Reset Layout** restores the defaults.
- [ ] **Step 3: Run** `make help-assets`. Expected: succeeds and the compiled `.qch`/`.qhc` change. Run `.venv/bin/pytest tests/test_help_paths.py tests/test_help_engine.py -q` if present; expected pass.

---

### Task 6: Quality gate and manual checks

- [ ] **Step 1: Run** `.venv/bin/pytest -q`. Expected: 1 failure, the pre-existing one; every new test passes.
- [ ] **Step 2: Run** `.venv/bin/ruff check oeapp/ui/screen_fit.py oeapp/ui/window_state_store.py oeapp/ui/main_window.py oeapp/ui/menus.py` and `.venv/bin/mypy` on the same files. Expected: no new findings versus before this work (the three existing mypy errors are in other files).
- [ ] **Step 3: Run** `make napoleon-gate`. Expected: no violations in the new or edited files. Report the existing baseline problem separately.
- [ ] **Step 4: Run** `graphify update .`.
- [ ] **Step 5: Manual real-desktop checks on macOS** (offscreen tests cannot prove these), and record the results in the final report:
  1. Launch, resize and move the window, drag the splitter, quit, relaunch: same size, position and splitter.
  2. With a second monitor: save a large window there, relaunch with only the laptop screen: window fits and is fully visible.
  3. Launch with the mouse on the external monitor, then on the laptop: confirm which screen the window opens on.
  4. Run with the display scaled to about 1280 x 720: toolbars and sidebar usable; note the measured minimum from Task 3 Step 5.
  5. **View → Reset Layout** after maximizing and dragging the splitter: normal default size, default splitter.
  6. Quit with the preferences file read-only (`chmod 444` on the app plist): app quits cleanly.

## Self-Review

- **Spec coverage:** D1 keys (Task 2), D2 typed reads (Task 2 `_read_bytes`), D3 store and restore order (Tasks 2, 3), D4 save never raises and syncs (Tasks 2, 3), D5 fallback (Task 2), D5a screen fit, default, clamp, minimum (Tasks 1, 3), D6 Reset Layout in a View menu (Task 4), D7 no new fixture (Global Constraints), help and changelog (Task 5), manual desktop checks (Task 6). Full Translation window stays out of scope (Trello card https://trello.com/c/kxz3gLoC).
- **Type consistency:** `ScreenFit.for_widget`, `clamp`, `default_geometry`, `bound_minimum`, `for_launch_screen`; `WindowStateStore.save/restore/reset`; `MainWindow.window_state` and `apply_default_layout` are spelled the same in every task.
- **Known open item:** the numeric minimum window size comes from Task 3 Step 5 and is written back into the ADR.
