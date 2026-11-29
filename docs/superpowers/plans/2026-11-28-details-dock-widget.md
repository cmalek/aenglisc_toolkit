# Details Dock Widget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The token details sidebar becomes a `QDockWidget` that can be hidden, floated and restored from the View menu (or Ctrl+Shift+D), with its state saved between launches and recovered by Reset Layout.

**Architecture:** `WindowStateStore` drops the splitter and saves `window.saveState()` under `window/state`. `MainWindow` builds a `token_details_dock` on the right, makes the content column the central widget, and rebuilds the default layout (including re-docking) in `apply_default_layout`. `ViewMenu` adds the dock's `toggleViewAction`. The sidebar emits a `rendered` signal so `MainWindow` can show a one-time hint when the dock is hidden.

**Tech Stack:** Python, PySide6 6.12 (`QDockWidget`, `QMainWindow.saveState/restoreState/resizeDocks`), pytest with the offscreen platform.

**Spec:** `doc/source/architecture/adr_0018_details_dock_widget.rst` (Accepted). Builds on `adr_0017_window_state_persistence.rst` (merged). The ADR's "Spike results" section holds the Qt behaviour this plan relies on.

## Global Constraints

- Python: `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`; change directory only with `/usr/bin/cd`. Run `ruff format` only on files you changed.
- Settings keys, exactly: `window/geometry` (`saveGeometry()`), `window/state` (`window.saveState()`, no version argument). The 0017 key `window/splitter` is never written again and is removed on every `save()` and `reset()` (hygiene for 0017 development builds; 0017 never shipped). No `LAYOUT_VERSION`.
- Dock: `objectName` `token_details_dock`, blank title (menu action and accessible name `Word Details`), right area, allowed areas left and right only, features closable + movable + floatable, `WA_MacAlwaysShowToolWindow` set. Initial width `MainWindow.SIDEBAR_WIDTH` (350) via `resizeDocks`, called **before** `show()`.
- `MainWindow.token_details_sidebar` stays the inner `TokenDetailsSidebar`; `MainWindow.token_details_dock` is the dock. No caller of `render_token`, `clear_sidebar`, `show_empty` changes.
- Restore order: geometry, screen-fit clamp, then state. `save()` never raises, syncs, and logs a non-clean `QSettings.status()`.
- Shortcut for the dock toggle: `Ctrl+Shift+D` (no other action uses it).
- Hint text, exactly: `Word details are hidden. Show them with View > Word Details.` Shown once per session.
- `SIDEBAR_STYLE` keeps `#sidebar` and `palette(base)`; the 3 px `palette(highlight)` left border is removed.
- Window minimum: no unconditional `setMinimumSize`; set one only when `minimumSizeHint` exceeds the screen's usable area, using `ScreenFit.bound_minimum`.
- Docstring contract and `#:` attribute comments per AGENTS.md; methods at most 60 lines. No Alembic migration. Do not commit or push unless the user asks.
- Offscreen screen is 800 x 800 and Qt clamps restored widths to it. Tests that depend on a screen size patch `ScreenFit` (`for_launch_screen` and `for_widget`) instead.
- Known: `make napoleon-gate` has 18 pre-existing violations in untouched files; only new violations in touched files count. `mypy` has two pre-existing errors in `pos_form_system.py`.

## Review Focus

- A dock saved on a wide window and restored into a narrower one: the content column keeps at least its minimum width (Task 1).
- A floating, hidden dock followed by Reset Layout: docked, visible, 350 wide (Task 2).
- Preferences written by a 0017 development build (`window/splitter`, no `window/state`; 0017 never shipped): the app opens with the default dock and the stale key is gone after the next save (Tasks 1, 2).
- Details rendered while the dock is hidden (selection, or a refresh after an edit): the dock stays hidden, the hint shows once, nothing raises (Task 4).
- The window minimum follows the dock when it floats, and is capped when the content cannot fit the screen (Task 2).

---

### Task 1: `WindowStateStore` saves `window/state`

**Files:**
- Modify: `oeapp/ui/window_state_store.py`
- Test: `tests/test_window_state_store.py`

**Interfaces:**
- Produces:
  ```python
  GEOMETRY_KEY: Final[str] = "window/geometry"
  STATE_KEY: Final[str] = "window/state"
  LEGACY_SPLITTER_KEY: Final[str] = "window/splitter"

  class WindowStateStore:
      def __init__(self, window: QMainWindow, settings: QSettings,
                   apply_defaults: Callable[[], None]) -> None: ...
      def save(self) -> None: ...     # geometry + state; removes LEGACY_SPLITTER_KEY; sync; logs status
      def restore(self) -> None: ...  # geometry, clamp, then state; each independent
      def reset(self) -> None: ...    # showNormal(); remove all three keys; sync(); apply_defaults()
  ```
  `SPLITTER_KEY`, the `splitter` constructor argument and `_scale_splitter_to` are deleted. `_read_bytes` is unchanged.
- Task 2 consumes this constructor.

- [ ] **Step 1: Rewrite the tests.** In `tests/test_window_state_store.py`, build a `QMainWindow` with a central `QLabel` (minimum width 100) and a `QDockWidget("Details", window)` with `setObjectName("d")`, a `QLabel` child of minimum width 50, on the right area. Delete the splitter tests (`test_round_trip_restores_splitter`, `test_bad_geometry_does_not_block_splitter`, `test_splitter_state_from_wider_window_is_scaled_down`) and the `_like_main_window` and `_close` helpers. Keep and adapt every other test to the new constructor. Add:
  - `test_round_trip_restores_dock_visibility`: hide the dock, `save()`; a second window restores; its dock `isHidden()` is true.
  - `test_wrong_typed_state_is_ignored`: `setValue(STATE_KEY, "garbage")`; `restore()` leaves the dock visible, raises nothing.
  - `test_bad_geometry_does_not_block_state`: bad geometry key plus valid state; the hidden dock still restores hidden.
  - `test_state_saved_on_wider_window_keeps_content_minimum` **(review focus, characterization)**: this pins Qt's behaviour from the ADR spike, not code we add, so it passes on first run; note that in the ledger rather than forcing it red. Save from a shown 790-wide window with the dock resized to 400; restore into a 500-wide window with geometry key removed; after `show()` and `processEvents()`, `window.centralWidget().width() >= 100`.
  - `test_save_removes_legacy_splitter_key` **(review focus)**: `setValue(LEGACY_SPLITTER_KEY, QByteArray(b"x"))`, `save()`; `contains(LEGACY_SPLITTER_KEY)` is false.
  - `test_reset_removes_all_keys`: after `save()` and a legacy value, `reset()` leaves none of the three keys.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_window_state_store.py -q`. Expected: failures and collection errors on the constructor and `STATE_KEY`.
- [ ] **Step 3: Implement** the interface above. `restore()` calls `self.window.restoreState(state)` for the state step after the geometry and clamp steps; a `None` or `False` result skips only that step. Update the class docstring and `Side Effects:` sections.
- [ ] **Step 4: Run** the same command. Expected: all pass. Run `.venv/bin/ruff check oeapp/ui/window_state_store.py` and `.venv/bin/mypy oeapp/ui/window_state_store.py`; no findings. (`MainWindow` still passes a splitter until Task 2; do not run the whole suite yet.)

---

### Task 2: Dock the sidebar in `MainWindow`

**Files:**
- Modify: `oeapp/ui/main_window.py` (add `cast` to the `typing` import; `SIDEBAR_STYLE` ~194, `build_main_window` ~271, `apply_default_layout` ~343, `build_sidebar_area` ~779)
- Modify: `tests/conftest.py` (`MockMainWindow` ~271)
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `WindowStateStore(window, settings, apply_defaults)` (Task 1); `ScreenFit.for_widget`, `ScreenFit.for_launch_screen`, `ScreenFit.default_geometry`, `ScreenFit.bound_minimum`.
- Produces: `MainWindow.token_details_dock: QDockWidget`; `MainWindow.build_sidebar_area(self) -> QDockWidget`; `MainWindow.apply_default_layout(self) -> None`; `MainWindow._cap_minimum_size(self, *_args: object) -> None`, which clears any earlier cap, re-applies `ScreenFit.bound_minimum`, runs from `build_main_window` and `apply_default_layout`, and is connected to the dock's `visibilityChanged` and `topLevelChanged` (review fix: the cap went stale when the dock was shown on a narrow screen). `MockMainWindow.token_details_dock` is a real `QDockWidget(self)` (the menu action text is set to `Word Details`; the conftest mock keeps a `Word Details` title)``. Tasks 3 and 4 use the dock attribute.

- [ ] **Step 1: Write failing tests** in `tests/test_main_window.py`. Replace `TestSidebarResizing` with `TestDetailsDock`; use a helper that patches `ScreenFit.for_launch_screen` and `ScreenFit.for_widget` to `ScreenFit(QRect(0, 25, 1440, 875))`:
  - `test_dock_identity`: `objectName() == "token_details_dock"`, `windowTitle() == ""` and the toggle action text `"Word Details"`, `main_window.dockWidgetArea(dock) == Qt.DockWidgetArea.RightDockWidgetArea`, features are exactly closable, movable, floatable, allowed areas are left and right, `testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)` is true.
  - `test_dock_holds_the_sidebar`: `dock.widget() is main_window.token_details_sidebar`; `main_window.token_details_sidebar.objectName() == "sidebar"`.
  - `test_no_splitter`: `not hasattr(main_window, "main_splitter")`.
  - `test_dock_starts_at_default_width`: apply default layout under the laptop patch, `show()`, `processEvents()`; `dock.width() == MainWindow.SIDEBAR_WIDTH`.
  - `test_toggle_view_action_hides_and_shows`: show the window; `dock.toggleViewAction().trigger()` makes `dock.isVisible()` false; again, true.
  - `test_dock_floats_and_redocks`: `dock.setFloating(True)` then `setFloating(False)`; `isFloating()` follows.
  - `test_default_layout_redocks_floating_hidden_dock` **(review focus)**: show; float and hide the dock; `apply_default_layout()`; `not dock.isFloating()`, `dock.isVisible()`, `dock.width() == MainWindow.SIDEBAR_WIDTH` after `processEvents()`.
  - `test_minimum_follows_dock` **(review focus)**: under a large patched screen, `main_window.minimumSize() == QSize(0, 0)`; and with a patched `ScreenFit(QRect(0, 0, 400, 300))`, building a window gives `minimumSize().width() <= 400`.
  
  Update `TestWindowStatePersistence`: `test_close_event_saves_layout` asserts `window/geometry` and `window/state` exist and `window/splitter` does not; add `test_second_window_restores_hidden_dock` (hide, close, build another; its dock `isHidden()`), `test_stale_splitter_key_is_removed_on_close` **(review focus)** and `test_legacy_preferences_open_with_default_dock` **(review focus)** (only `window/splitter` set; a fresh window's dock `isVisible()` and `not isFloating()` after `show()`). Delete `test_sidebar_lives_in_a_splitter` and `test_splitter_panes_are_not_collapsible`; keep `test_sidebar_is_not_fixed_width`.
  In `tests/conftest.py` add `self.token_details_dock = QDockWidget(self)` (the menu action text is set to `Word Details`; the conftest mock keeps a `Word Details` title)`` to `MockMainWindow` (import `QDockWidget`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_main_window.py -q`. Expected: the new tests FAIL (no `token_details_dock`), nothing errors at import.
- [ ] **Step 3: Implement.**
  - `build_sidebar_area() -> QDockWidget`: build the `TokenDetailsSidebar` as today (object name `sidebar`, minimum width 200, `SIDEBAR_STYLE`), wrap it in a `QDockWidget(self)` (the menu action text is set to `Word Details`; the conftest mock keeps a `Word Details` title)`` with object name `token_details_dock`, features and allowed areas per Global Constraints, and `setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)`.
  - `SIDEBAR_STYLE`: `"#sidebar { background-color: palette(base); }"`.
  - `build_main_window`: make `content_column` the central widget; delete `central_widget`, `main_layout`, `main_splitter` and the `QSplitter` import if unused; `self.token_details_dock = self.build_sidebar_area()`, `self.token_details_sidebar = cast(TokenDetailsSidebar, dock.widget())`; `addDockWidget(RightDockWidgetArea, dock)`; call `apply_default_layout()`, then create `self.window_state = WindowStateStore(self, self.app_context.settings, self.apply_default_layout)`, `restore()`, then `self._cap_minimum_size()`.
  - `apply_default_layout`: per ADR D3a. Leave maximized state when visible, `setGeometry(ScreenFit...default_geometry(...))`, then `removeDockWidget(dock)`, `addDockWidget(Right, dock)`, `dock.setFloating(False)`, `dock.show()`, `resizeDocks([dock], [self.SIDEBAR_WIDTH], Qt.Orientation.Horizontal)`. Update the docstring, and the `build_sidebar_area` docstring (it says "sized by the enclosing splitter").
  - `_cap_minimum_size`: `hint = self.minimumSizeHint()`; `bounded = ScreenFit.for_widget(self).bound_minimum(hint)`; call `setMinimumSize(bounded)` only when `bounded != hint`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_main_window.py tests/test_menus.py tests/test_edit_menu.py tests/test_window_state_store.py -q`. Expected: all pass. If `test_dock_starts_at_default_width` is off by a few pixels, the ADR spike measured exactly 350 on Cocoa but the offscreen platform may differ: assert `abs(dock.width() - 350) <= 2` and record a ledger ruling; do not widen further.
- [ ] **Step 5: Remeasure the minimum.** One-off script: build `MainWindow` offscreen, print `minimumSizeHint()` docked, then with `dock.setFloating(True)`, then hidden. Write the three numbers into ADR 0018 D7, replacing the sentence that says the minimum is remeasured when implemented.

---

### Task 3: View menu dock toggle and shortcut

**Files:**
- Modify: `oeapp/ui/menus.py` (`ViewMenu.populate`)
- Test: `tests/test_menus.py`

**Interfaces:**
- Consumes: `main_window.token_details_dock` (Task 2).
- Produces: `ViewMenu.view_menu` lists the dock's `toggleViewAction` first, then a separator, then **Reset Layout**. The toggle action's shortcut is `QKeySequence("Ctrl+Shift+D")`.

- [ ] **Step 1: Write failing tests** in `TestViewMenu` (using `mock_main_window`, which now has a real `token_details_dock`):
  - Update `test_view_menu_lists_reset_layout` to expect non-separator texts `["Word Details", "&Reset Layout"]`.
  - `test_view_menu_toggle_is_the_docks_action`: `view_menu.view_menu.actions()[0] is mock_main_window.token_details_dock.toggleViewAction()`.
  - `test_toggle_action_has_shortcut`: that action's `shortcut() == QKeySequence("Ctrl+Shift+D")`.
  - `test_toggle_action_checks_follow_dock`: `dock.show()` then the action `isChecked()`; `dock.hide()` then not checked (the dock must be a visible child: show `mock_main_window` first).
  In `tests/test_main_window.py::TestDetailsDock` add `test_ctrl_shift_d_is_unique`: exactly one `QAction` in `main_window.findChildren(QAction)` has shortcut `QKeySequence("Ctrl+Shift+D")`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_menus.py -k View -q`. Expected: FAIL.
- [ ] **Step 3: Implement** in `ViewMenu.populate`: `toggle = self.main_window.token_details_dock.toggleViewAction()`, `toggle.setShortcut(QKeySequence("Ctrl+Shift+D"))`, `self.view_menu.addAction(toggle)`, `addSeparator()`, then the existing Reset Layout action. Store the toggle as `self.details_action` with a `#:` comment. Update the `populate` docstring list.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_menus.py tests/test_main_window.py -q`. Expected: pass.

---

### Task 4: One-time hint when the dock is hidden

The hint fires on any render while hidden (selection, or refresh after an edit); the ADR says so. Other status messages may overwrite it; accepted.

**Files:**
- Modify: `oeapp/ui/token_details_sidebar.py` (`BaseTokenDetailsSidebar.render_token` ~607, `render_idiom` ~640), `oeapp/ui/main_window.py`
- Test: `tests/test_token_details_sidebar.py`, `tests/test_main_window.py`

**Interfaces:**
- Consumes: `MainWindow.token_details_dock` (Task 2).
- Produces: `BaseTokenDetailsSidebar.rendered: Signal()` emitted at the end of `render_token` and `render_idiom`; `MainWindow._on_details_rendered(self) -> None` connected to `token_details_sidebar.rendered`; attribute `MainWindow._hidden_hint_shown: bool` (starts `False`). Constant `MainWindow.HIDDEN_HINT` holds the exact text from Global Constraints.

- [ ] **Step 1: Write failing tests.**
  - In `tests/test_token_details_sidebar.py`: `test_render_token_emits_rendered` using the file's existing token fixture pattern: connect a list append to `sidebar.rendered`, call `render_token`, assert one emission. Same for `render_idiom` if the file already builds an idiom; otherwise cover it through the main-window test below.
  - In `TestDetailsDock`: `test_hint_shown_once_when_dock_hidden` **(review focus)**: show the window, hide the dock, patch `main_window.messages.show_message`, emit `main_window.token_details_sidebar.rendered` twice; the mock is called once with `MainWindow.HIDDEN_HINT` as its first argument; `dock.isHidden()` still true.
  - `test_no_hint_when_dock_visible`: dock shown, emit once; `show_message` not called with the hint.
  - `test_hint_flag_is_per_window`: a second `MainWindow` shows its own hint (flag is an instance attribute).
- [ ] **Step 2: Run** both files with `-k "rendered or hint"`. Expected: FAIL.
- [ ] **Step 3: Implement.** Add `rendered = Signal()` to `BaseTokenDetailsSidebar` (import `Signal`; `#:` comment) and emit it as the last statement of `render_token` and `render_idiom`. In `MainWindow.build_main_window`, after the dock is built, set `self._hidden_hint_shown = False` and connect `self.token_details_sidebar.rendered` to `_on_details_rendered`. `_on_details_rendered` returns early if the flag is set or `not self.token_details_dock.isHidden()`; otherwise sets the flag and calls `self.messages.show_message(self.HIDDEN_HINT, 6000)`. `isHidden()` is used, not `isVisible()`, so an unshown window does not trigger it.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_token_details_sidebar.py tests/test_main_window.py -q`. Expected: pass.

---

### Task 5: Help, changelog and ADR text

**Files:**
- Modify: `oeapp/help/topics/start-here.md`, `oeapp/help/topics/keybindings.md`, `doc/source/changelog.rst`, `doc/source/architecture/adr_0017_window_state_persistence.rst`
- Rebuilt: compiled help via `make help-assets`

- [ ] **Step 1:** In `start-here.md`, rewrite the **Details sidebar** bullet to say it is a dock you can hide, float and restore with **View > Word Details** (**Ctrl+Shift+D**), and change the 0017 sentence's "splitter position" to "the details panel's position and size". In `keybindings.md`, add a new **View** section (no window-level section exists) with a table in the topic's existing format and one row: `Show or hide Word Details (View > Word Details)` with `Ctrl+Shift+D`.
- [ ] **Step 2:** In `doc/source/changelog.rst` under `1.3.0 (unreleased)` Enhancements, add: the token details sidebar is now a dock; hide it from **View > Word Details** or with Ctrl+Shift+D, drag it, or float it onto another monitor; **Reset Layout** brings it back; the layout is remembered. Rewrite the two existing 1.3.0 bullets from 0017 that mention the splitter ("remembers … the splitter between the sentence column and the details sidebar" and "Reset Layout restores … splitter") to say the details dock instead. Add no **Changed** note: 0017 is unreleased, so no user has a saved splitter.
- [ ] **Step 3:** In ADR 0017, add one sentence to D1 and Consequences saying ADR 0018 replaces `window/splitter` with `window/state` and removes the splitter. Do not change ADR 0018's status; the user does that.
- [ ] **Step 4: Run** `make help-assets`. Expected: succeeds, compiled `.qch`/`.qhc` change. For each changed topic, if `git show HEAD:oeapp/help/assets/<topic>.html` equals the macOS help-book copy under `oeapp/help/macos/AengliscToolkit.help/Contents/Resources/en.lproj/`, copy the new HTML over it; for `keybindings.html` (which has hand-written `Command` wording on macOS) edit the macOS copy by hand to add the View section with `Command+Shift+D`. Run `.venv/bin/pytest tests/test_help_paths.py tests/test_help_center_dialog.py tests/test_edit_menu.py -q`; expected pass.

---

### Task 6: Quality gate and manual checks

- [ ] **Step 1: Run** `.venv/bin/pytest -q`. Expected: no failures; every new test passes.
- [ ] **Step 2: Run** `.venv/bin/ruff check` and `.venv/bin/mypy` on `oeapp/ui/window_state_store.py oeapp/ui/main_window.py oeapp/ui/menus.py oeapp/ui/token_details_sidebar.py`. Expected: no new findings (the two `pos_form_system.py` mypy errors are pre-existing).
- [ ] **Step 3: Run** `make napoleon-gate`. Expected: no violations in touched files; report the pre-existing baseline problem separately.
- [ ] **Step 4: Run** `graphify update .`.
- [ ] **Step 5: Manual real-desktop checks on macOS** (offscreen tests cannot prove these); record results in the final report:
  1. Launch: the dock opens about 350 px wide on the right with a blank title bar.
  2. Hide it from **View > Word Details**, and again with **Ctrl+Shift+D**; the sentence column widens. Select a token: the hint appears once (it may be replaced by an autosave message within seconds).
  3. Float the dock, switch to another application: the dock stays visible.
  4. Float it on a second monitor, quit, unplug the monitor, relaunch: the dock is on screen, or **View > Reset Layout** brings it back docked.
  5. Drag the dock to the left edge, quit, relaunch: it is still on the left. Drag it wide, quit, relaunch on a smaller display: the sentence column stays usable.
  6. Switch light and dark themes: the dock title bar and sidebar are readable.
  7. Start from preferences written by a 0017 development build (set `window/splitter` in the plist): the app opens with the default dock.
  8. Note the minimum window sizes from Task 2 Step 5 against a display scaled to about 1280 x 720.

### Task 7: Dock title bar that shows it can be detached (ADR 0018 D8)

Start only after the user accepts D8.

**Files:**
- Create: `oeapp/ui/dock_title_bar.py`
- Modify: `oeapp/ui/main_window.py` (`build_sidebar_area`)
- Test: `tests/test_dock_title_bar.py`, `tests/test_main_window.py`

**Interfaces:**
- Produces: `DockTitleBar(dock: QDockWidget, parent: QWidget | None = None)`: attributes `grip: QLabel`, `float_button: QToolButton`, `close_button: QToolButton`, `hovered: bool`; `enterEvent` and `leaveEvent` set `hovered` and call `update()`; `paintEvent` fills the rect with `palette(window)`, blended 70/30 with `palette(highlight)` while hovered; open-hand cursor; tooltip `Drag to detach, double-click to detach or reattach`; the float button toggles `dock.setFloating`, its tooltip reads `Detach` when docked and `Reattach` when floating (updated on `topLevelChanged`); the close button calls `dock.close`.
- Consumes: `MainWindow.build_sidebar_area` (Task 2) calls `dock.setTitleBarWidget(DockTitleBar(dock))`.

- [ ] **Step 1: Write failing tests** in `tests/test_dock_title_bar.py`: `test_hover_flag_follows_enter_and_leave` (call `enterEvent`/`leaveEvent` with a `QEnterEvent`/`QEvent`); `test_hover_tint_differs_from_idle` (grab a shown bar idle and with `hovered = True`; the pixel at (2, 2) differs); `test_float_button_toggles_floating`; `test_float_button_tooltip_follows_state`; `test_close_button_hides_dock_and_unchecks_toggle`; `test_tooltip_and_cursor`. In `TestDetailsDock`: `test_dock_uses_title_bar` (`isinstance(dock.titleBarWidget(), DockTitleBar)`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_dock_title_bar.py -q`. Expected: collection error (module missing).
- [ ] **Step 3: Implement** `DockTitleBar` and wire it in `build_sidebar_area`; keep the `toggleViewAction().setText("Word Details")` line.
- [ ] **Step 4: Run** `.venv/bin/pytest -q`; ruff, mypy and `make napoleon-gate` on `oeapp/ui/dock_title_bar.py` and `oeapp/ui/main_window.py`. Expected: pass, no new findings.
- [ ] **Step 5: Docs.** Confirm `start-here.md` and the changelog say the sidebar detaches and reattaches (done); rebuild help only if the text changes.
- [ ] **Step 6: Manual checks on macOS** (add to Task 6's list): the grip tints and the cursor becomes an open hand over the title bar; a real mouse drag detaches the dock and a drag back re-docks it; double-click detaches and reattaches; both themes show a visible tint and readable glyphs; float and close buttons behave.

## Self-Review

- **Spec coverage:** D1 dock, attributes, allowed areas, Mac tool window (Task 2); D2 toggle and shortcut (Task 3); D3 store changes, stale key, restore order, no version (Task 1); D3a default layout and Reset Layout (Task 2, `test_default_layout_redocks_floating_hidden_dock`); D4 hidden dock and hint (Task 4); D5 toolbars untouched (no task); D6 styling (Task 2); D7 minimum size (Task 2, remeasure in Step 5); D8 title bar (Task 7, awaiting acceptance); Consequences tests, help, changelog (Tasks 1-5); manual checks including the unplugged-monitor, other-application and dark-theme cases (Task 6). The ADR's "Full Translation window" difference stays with Trello card kxz3gLoC.
- **Type consistency:** `token_details_dock`, `token_details_sidebar`, `apply_default_layout`, `_cap_minimum_size`, `_on_details_rendered`, `_hidden_hint_shown`, `HIDDEN_HINT`, `STATE_KEY`, `LEGACY_SPLITTER_KEY`, `WindowStateStore(window, settings, apply_defaults)` are spelled the same in every task.
- **Ordering:** Task 1 changes the store constructor, so `MainWindow` is broken between Tasks 1 and 2; the plan says not to run the whole suite until Task 2. Execute them back to back.
- **Known open item:** the three minimum-size numbers come from Task 2 Step 5 and are written into ADR 0018 D7. ADR 0018 stays Proposed until the user accepts it.
