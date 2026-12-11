# Scriptorium Preferences Dialog — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Preferences dialog as labelled setting rows with a segmented theme control, a minutes/hours interval stepper, a backups stepper, a "Show backups folder" link, live theme preview that reverts on cancel, and a Cancel/Save footer; tighten the ranges to 30 to 1440 minutes and 1 to 25 backups; update every doc and help page that describes it.

**Architecture:** A pure `BackupInterval` class (services) owns the ranges and the minutes/hours conversion. Three small widgets in `oeapp/ui/dialogs/preferences_widgets.py` (`SettingRow`, `SegmentedControl`, `Stepper`) carry all styling through dynamic properties and object names, with QSS scoped to `QDialog#preferences_dialog`. `SettingsDialog` keeps its public API (`SettingsDialog(main_window).execute()`, constructor does not build) and is split into per-section build methods; it writes only the settings the user changed, and previews the theme live.

**Tech Stack:** Python 3.14, PySide6 6.12 (Fusion style, QSS), pytest + pytest-qt, ruff, mypy.

**Spec:** `doc/source/architecture/adr_0033_scriptorium_preferences_dialog.rst` (Accepted). Also ADRs 0026 (visual system), 0029 (footer buttons), 0030 (`segment` variant), 0032 (`link` and `sort` variants).

## Global Constraints

- Use `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`. Use `/usr/bin/cd` to change directories; bare `cd` breaks agent shells.
- **Gate G** (after Python edits, on touched files; fix everything before the commit): `.venv/bin/ruff check <files>`, `.venv/bin/ruff format <files>`, `.venv/bin/mypy <files>`, `make napoleon-gate`. Report pre-existing failures separately (mypy already reports 2 errors in `oeapp/ui/dialogs/pos_form_system.py:402` and `:485`).
- Docstring contract for non-test Python: class docstrings describe the contract with constructor `Args:`; function docstrings have a brief description plus only applicable `Side Effects:`, `Args:`, `Keyword Args:`, `Raises:`, `Returns:`; Napoleon `#:` comments on class attributes, instance attributes and module globals.
- Methods at most 60 lines; one clear job per class; business logic in `oeapp.services`, UI in `oeapp.ui.dialogs`.
- **QSS rules (ADR 0026):** no font rules in QSS; no new `setStyleSheet` calls; colours only from `Palette` roles through `$token` placeholders; **no new `Palette` role**. Dynamic variants go through `set_style_property(widget, name, value)` with values `"true"` or `None` for flags. Set a widget's `QFont` **before** calling `set_style_property` (a later polish resets it). Scope every new rule as `QDialog#preferences_dialog <Widget>`; chained `QListView#x QScrollBar`-style selectors did not match in this codebase, short dialog-scoped ones did.
- Fonts in code: 13.5 px label, 13 px segment, 12 px help, 11 px section, 18 px title, via `setPointSizeF` (macOS: 1 px = 1 pt; the Open dialog already does this).
- Ranges, enforced by the dialog only (not by `BackupService`): backups to keep 1 to 25 (default 5); interval 30 to 1440 minutes (default 720); in hours 1 to 24. Stored keys unchanged: `backup/num_backups`, `backup/interval_minutes`, `theme/name`. **No schema change, no Alembic migration.**
- Dialog is about 560 x 500, resizable, minimum size bounded with `ScreenFit.for_widget(main_window).bound_minimum(QSize(...))` as `OpenProjectDialog` does (students use about 1280 x 720 laptops).
- Run Python under `.venv`; new `get_runtime_session` uses must also be added to `UOW_GUARDED_MODULES` in `tests/test_runtime_session_freeze.py` (this plan adds none).
- Documentation ships in the same change (Task 6) and the help bundle is rebuilt last of the content edits.
- Conventional-commit messages. Explicit `git add <paths>` only; never `-A`, `.superpowers` or `graphify-out`.

## Review Focus

1. **Over-range legacy values destroyed by Save.** A stored 50 backups (or 10-minute interval) must stay as stored when the user presses Save without touching that control, and be clamped only when edited. Pinned by `test_untouched_over_range_values_are_not_rewritten` and `test_edited_over_range_value_is_clamped` (Task 5).
2. **Lossy unit switching.** 90 minutes must never round to 2 hours; hours must be unavailable unless minutes are a multiple of 60 and at least 60; switching units must keep the same minutes. The disabled Hours item must never look like a bug: while it is disabled the interval row's help line says why. Pinned by Task 1 tests, `test_hours_item_disabled_for_90_minutes` and `test_hours_unavailable_explained` (Task 5).
3. **Theme preview left behind.** Cancel, Esc and the window close button must restore the theme the dialog opened with (including a legacy stored value), only when it differs; Save keeps the preview; fonts set in code must survive the repolish a preview causes. Pinned by `test_cancel_reverts_preview`, `test_escape_reverts_preview`, `test_save_keeps_preview` and `test_fonts_survive_theme_preview` (Task 4).
4. **Enter, typing and defaults.** Enter must save from a spin box; a typed but uncommitted value must be saved; Enter on "Show backups folder" or a segment must not fire it. Pinned by `test_enter_in_spin_box_saves_typed_value` and `test_only_save_is_default` (Task 5).
5. **Missing backups folder and wrong windows.** "Show backups folder" must create the folder before opening it; "Applies to every window" must be true of the Help and Full Translation windows. Pinned by `test_show_backups_folder_creates_and_opens` (Task 5) and `test_theme_preview_reaches_other_windows` (Task 4).

---

## Task 1: `BackupInterval` — ranges and unit conversion

**Files:**
- Create: `oeapp/services/backup_interval.py`
- Test: `tests/test_backup_interval.py`

**Interfaces:**
- Consumes: nothing.
- Produces (all in `oeapp/services/backup_interval.py`):
  - `class IntervalUnit(StrEnum)`: `MINUTES = "minutes"`, `HOURS = "hours"`.
  - `class BackupInterval` with `Final` class constants `MIN_MINUTES = 30`, `MAX_MINUTES = 1440`, `DEFAULT_MINUTES = 720`, `MIN_BACKUPS = 1`, `MAX_BACKUPS = 25`, `DEFAULT_BACKUPS = 5`, and `@staticmethod`s:
    - `unit_for(minutes: int) -> IntervalUnit` — `HOURS` when `60 <= minutes <= 1440 and minutes % 60 == 0`, else `MINUTES` (so a stored 1500 is shown in minutes, never as 25 hours).
    - `hours_allowed(minutes: int) -> bool` — same condition as `unit_for(...) is HOURS`.
    - `hours_unavailable_reason(minutes: int) -> str | None` — `None` when hours are allowed; for `minutes < 60` `"Hours is unavailable because {minutes} minutes is less than one hour."`; for any other disallowed value `"Hours is unavailable because {minutes} minutes is not a whole number of hours."` (1500 and 90 fall in the second case).
    - `to_display(minutes: int, unit: IntervalUnit) -> int` — `minutes // 60` for hours, else `minutes`, then clamped into `display_range(unit)`.
    - `to_minutes(value: int, unit: IntervalUnit) -> int` — `value * 60` for hours, else `value`, clamped to `MIN_MINUTES..MAX_MINUTES`.
    - `display_range(unit: IntervalUnit) -> tuple[int, int]` — `(1, 24)` for hours, `(30, 1440)` for minutes.

- [ ] **Step 1: Write the failing tests** in `tests/test_backup_interval.py` (parametrized, no Qt):
  - `unit_for`: 720 → HOURS, 90 → MINUTES, 1440 → HOURS, 30 → MINUTES, 60 → HOURS, 10 → MINUTES, 1500 → MINUTES, 1560 → MINUTES.
  - `hours_allowed`: 720 True, 90 False, 30 False, 60 True, 1500 False.
  - `hours_unavailable_reason`: 720 → `None`; 90 → "Hours is unavailable because 90 minutes is not a whole number of hours."; 45 → "Hours is unavailable because 45 minutes is less than one hour."
  - `to_display(720, HOURS) == 12`, `to_display(90, MINUTES) == 90`, `to_display(10, MINUTES) == 30` (clamped up), `to_display(5000, MINUTES) == 1440`.
  - `to_minutes(12, HOURS) == 720`, `to_minutes(90, MINUTES) == 90`, `to_minutes(25, HOURS) == 1440` (clamped), `to_minutes(5, MINUTES) == 30`.
  - `display_range(HOURS) == (1, 24)`, `display_range(MINUTES) == (30, 1440)`.
  - Round trip: for every multiple of 60 in 60..1440, `to_minutes(to_display(m, HOURS), HOURS) == m`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_backup_interval.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `oeapp/services/backup_interval.py` as specified. Pure Python, no Qt import. The class docstring states the contract and that these limits are dialog policy: `BackupService` does not use them (ADR D4); the module sits in `services` only because it is Qt-free business rules.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Gate G** on both files, then commit: `git add oeapp/services/backup_interval.py tests/test_backup_interval.py && git commit -m "feat(backup): BackupInterval ranges and minutes/hours conversion"`.

---

## Task 2: `SettingRow`, section label and the dialog's base QSS

**Files:**
- Create: `oeapp/ui/dialogs/preferences_widgets.py`
- Modify: `oeapp/themes/default.qss` (append a "Preferences dialog" block)
- Test: `tests/test_preferences_widgets.py`

**Interfaces:**
- Consumes: `set_style_property` (`oeapp/ui/theming.py`).
- Produces (in `preferences_widgets.py`):
  - `section_label(text: str, parent: QWidget | None = None) -> QLabel` — object name `prefs_section`, `QFont` 11 px semibold, `setCapitalization(QFont.Capitalization.AllUppercase)`, `setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)`, text stored as given.
  - `class SettingRow(QWidget)` with `__init__(self, label: str, help_text: str, control: QWidget, parent: QWidget | None = None)`; object name `setting_row`; attributes `label: QLabel` (13.5 px), `help_label: QLabel` (12 px, object name `setting_help`, word wrap), `control: QWidget`; method `set_help(text: str) -> None`.

- [ ] **Step 1: Write the failing tests** (`qtbot`; show the widgets): `section_label("Appearance").text() == "Appearance"` and `.font().capitalization() == QFont.Capitalization.AllUppercase`; `SettingRow` shows the label and help texts, holds the control in its layout, `set_help("x")` updates `help_label`; row object name is `setting_row`; the help label has word wrap on; `SettingRow` has `WA_StyledBackground` set; **`test_row_divider_paints`** (parametrized over `DARK_PALETTE` and `LIGHT_PALETTE`): put a row in a shown `QDialog` named `preferences_dialog` with the application stylesheet applied, `grab()` it, and assert the bottom-row pixel equals `palette.divider` and a pixel one row above does not.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_preferences_widgets.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** both in `preferences_widgets.py`. `SettingRow.__init__` calls `setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)` (a plain `QWidget` paints no QSS border without it; see `main_toolbar.py:62`). Left column `QVBoxLayout` (label, 3 px gap, help label), the control right-aligned vertically centred; row margins 0 and vertical padding 14 by layout margins. Set fonts before any `set_style_property`.
- [ ] **Step 4: Add QSS** to `default.qss` (placeholders `$divider`, `$muted`, `$text_body`, `$input`, `$dialog`, `$toolbar`): `QDialog#preferences_dialog { background-color: $dialog; }`, `QDialog#preferences_dialog QWidget#setting_row { border-bottom: 1px solid $divider; }`, label colours for `QLabel#setting_help` (`$muted`) and `QLabel#prefs_section` (`$muted`), body label colour `$text_body`, and `QDialog#preferences_dialog QFrame#prefs_footer { background-color: $toolbar; border-top: 1px solid $divider; }`. No font properties. Add a test that renders both palettes' stylesheet (see `tests/test_theming.py` for the renderer helper) and asserts `preferences_dialog` appears and no `font` declaration is inside the block.
- [ ] **Step 5: Run** the tests, then `.venv/bin/pytest tests/test_theming.py -q`. Expected: PASS.
- [ ] **Step 6: Gate G**, commit `feat(ui): Preferences setting row and section label`. Paths: the three files above.

---

## Task 3: `SegmentedControl` and `Stepper`

**Files:**
- Modify: `oeapp/ui/dialogs/preferences_widgets.py`, `oeapp/themes/default.qss`
- Test: `tests/test_preferences_widgets.py`

**Interfaces:**
- Consumes: Task 2 module.
- Produces:
  - `class SegmentedControl(QFrame)`: `__init__(self, options: Sequence[tuple[str, str]], parent: QWidget | None = None)` where each option is `(value, label)`; object name `segmented_control`; `buttons: dict[str, QPushButton]` (checkable, `variant="segment"`, `setAutoDefault(False)`, fixed height 30, 13 px font, accessible name = label, object name `segment_button`); exclusive `QButtonGroup`; `value() -> str`; `set_value(value: str) -> None` (no signal when unchanged; unknown value ignored); `value_changed = Signal(str)` emitted only on a user-driven change **and** on `set_value` that changes the value.
  - `class Stepper(QFrame)`: `__init__(self, minimum: int, maximum: int, parent: QWidget | None = None)`; object name `stepper`; attributes `spin: QSpinBox` (object name `stepper_spin`, `NoButtons`, tabular figures via `QFont.setFeature(QFont.Tag("tnum"), 1)`, centered, min width 44), `minus` and `plus: QToolButton` (object name `stepper_button`, text "−" and "+", `setAutoRepeat(True)`, accessible names "Decrease" and "Increase", `setAutoRaise(True)`, width 34); height 36; methods `value() -> int`, `set_value(value: int) -> None`, `set_range(minimum: int, maximum: int) -> None`, `commit() -> None` (calls `spin.interpretText()`); signal `value_changed = Signal(int)` (forwards `spin.valueChanged`); a `focused` dynamic property set to `"true"`/`None` from a focus-in/out event filter on the spin, via `set_style_property`.

- [ ] **Step 1: Write the failing tests:**
  - Segmented: every button has a `focusPolicy()` other than `NoFocus`; `value()` follows `set_value`; clicking another button emits `value_changed` once with its value and unchecks the first; exclusive; all buttons have `autoDefault() is False`; accessible names equal labels; arrow-key navigation is not tested (Qt behaviour).
  - Stepper: clicking `plus` and `minus` changes the value by one and clamps at both ends; `set_range` re-clamps the value; `spin.lineEdit().setText("999")` then `commit()` yields 25 (digit-by-digit typing of an out-of-range value is rejected by `QSpinBox` as Invalid, so the clamp is tested this way); `keyClicks("12")` then `commit()` yields 12; `QFont.Tag("tnum")` is in `spin.font().featureTags()`; arrow Up/Down keys step; `focused` property is `"true"` after `spin.setFocus()` with the widget shown, `None` after `clearFocus()`; `spin.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_preferences_widgets.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** both widgets. Fonts before `set_style_property`.
- [ ] **Step 4: Add QSS.** Every selector has exactly two levels, `QDialog#preferences_dialog <Widget>#object_name`, using the object names above (three-level selectors did not match earlier in this repo):
  - `QFrame#segmented_control`: `$input` background, `1px solid $input_border`, radius 9, padding 2; `QPushButton#segment_button`: transparent background, `$muted` text, radius 7, `border: none`, padding `0 14px`; `:checked`: `$chip` background, `$text_primary` text; `:hover:!checked` `$text_body` text. The dialog scope plus the object name is more specific than the shared `QPushButton[variant="segment"]:checked` accent rule, so it wins; Step 5 proves it by pixels.
  - `QFrame#stepper`: `$input` background, `1px solid $input_border`, radius 9; `[focused="true"]` border `$accent`; `QSpinBox#stepper_spin`: no top or bottom border, transparent background, `$text_body`, and only `border-left`/`border-right: 1px solid $divider` for the two dividers (ADR D3 as amended); `QToolButton#stepper_button`: transparent, `$text_body`, `border: none`, `:hover` `$chip`.
- [ ] **Step 5: Pixel tests, parametrized over `DARK_PALETTE` and `LIGHT_PALETTE`** (apply that palette's application stylesheet, put the widget in a shown `QDialog` named `preferences_dialog`, `grab()`): `test_checked_segment_is_chip_not_accent` (checked segment centre pixel equals `palette.chip` and differs from `palette.accent`; the container's padding pixel equals `palette.input`); `test_full_translation_segment_still_accent` (a checked `QPushButton` with `variant="segment"` outside the dialog still paints `palette.accent`); `test_stepper_border_and_focus` (frame edge pixel is `input_border`, and `accent` after `spin.setFocus()` in a shown, active window); `test_stepper_dividers` (a pixel at each divider position equals `palette.divider`). Run all widget tests plus `tests/test_theming.py`. Expected: PASS.
- [ ] **Step 6: Gate G**, commit `feat(ui): Preferences segmented control and stepper`.

---

## Task 4: Dialog skeleton, appearance section, footer, live theme preview

**Files:**
- Modify: `oeapp/ui/dialogs/settings.py`, `oeapp/ui/theming.py` (add read-only `Theme.setting` property), `oeapp/themes/default.qss` (footer button rules), `tests/test_settings_dialog.py`
- Test: `tests/test_settings_dialog.py`, `tests/test_theming.py`

**Interfaces:**
- Consumes: Tasks 2 and 3 widgets; `apply_theme`, `normalize_theme_setting`, `theme()`.
- Produces:
  - `Theme.setting` property → `SettingValue | None` (the manager's current normalized setting).
  - `SettingsDialog` keeps `__init__(main_window)`, `execute()`, `get_int_value`, `get_str_value`, `settings`, `main_window`, and **construction does not build**. New/changed attributes after `build()`: `dialog` (`QDialog`, object name `preferences_dialog`, title "Preferences"), `theme_control: SegmentedControl` with options `[("dark","Dark"),("light","Light"),("system","System")]`, `save_button`, `cancel_button` (`QPushButton`; "Save" `variant="primary"`, default; "Cancel" `variant="secondary"`; both `setFixedHeight(36)`), footer `QFrame` object name `prefs_footer`. Methods: `build()` calling `_build_title()`, `_build_appearance(layout)`, `_build_footer(layout)`; `_on_theme_chosen(value: str)` applies the theme live; `_on_rejected()` reverts; `save_settings()` writes `theme/name` and accepts. `theme_combo`, `_on_theme_changed` and the `QDialogButtonBox` are removed. **Until Task 5 the existing `num_backups_spin` and `interval_spin` rows stay as they are** (built by the old helper) and `save_settings` keeps writing them, so the app can still set backups between the two commits; Task 5 replaces them.

- [ ] **Step 1: Write the failing tests** (replace the old theme tests in `tests/test_settings_dialog.py`; keep `test_settings_dialog_initializes`, `..._builds` with title "Preferences", and the legacy mapping checks adapted to `theme_control.value()`):
  - `nord` stored → `theme_control.value() == "dark"`; `modern_light` → `"light"`; `bogus` → `"system"`; unset → `"system"`.
  - Options are exactly dark, light, system in that order.
  - `test_choosing_a_segment_applies_theme_live`: patch `oeapp.ui.dialogs.settings.apply_theme`; click "light"; assert called with `"light"`.
  - `test_cancel_reverts_preview`, `test_escape_reverts_preview` (`QTest.keyClick(dialog, Qt.Key.Key_Escape)`), `test_close_button_reverts_preview` (`dialog.close()`, which emits `rejected` only on a visible dialog): show the dialog first in all three; open with stored `dark`, choose `light`, cancel, process events (`qapp.processEvents()` or `qtbot.wait(0)` for the deferred call); assert `theme().setting == "dark"` using the real `apply_theme`, and that no `theme/name` was written.
  - `test_revert_uses_opening_theme_even_if_legacy`: stored `nord`, choose `light`, cancel → `theme().setting == "dark"`.
  - `test_cancel_without_change_does_not_reapply`: patch `apply_theme`; cancel with no change; not called.
  - `test_save_keeps_preview`: choose `light`, Save → `QSettings` `theme/name == "light"`, `theme().setting == "light"`, no revert.
  - `test_fonts_survive_theme_preview`: build and show the dialog; record `section label`, `setting row label` and `Save` button font pixel/point sizes; click another theme segment; assert sizes unchanged.
  - `test_theme_preview_reaches_other_windows`: `HelpCenterDialog.refresh_theme` is called only from `MainWindow._on_theme_changed` (connected at `main_window.py:293`), and `MockMainWindow` is a plain widget. Use a real `MainWindow` if an existing fixture provides one (look in `tests/test_main_window.py`); otherwise assert that `MainWindow` connects `theme().changed` to a handler that refreshes the help dialog, and that the Full Translation window is a `ThemedWidgetMixin`. Do not edit other windows' modules in this plan; if a window genuinely does not follow the theme, say so in the commit message and report it to the user.
  - `test_no_theme_apply_on_open`: patch `apply_theme`, build and show the dialog, assert it was not called (connect `value_changed` only after the initial `set_value`).
  - `test_save_writes_theme_only_when_changed`: stored `nord`, Save without touching the segments leaves `theme/name` as `nord`; after choosing `light` it is `light`.
  - `test_footer_buttons_are_36_high`; `test_layout_spacing`: the second section label has 22 px above it and the title has 18 px below it (read from the layout).
  - `test_only_save_is_default`: `save_button.isDefault()` and every other `QPushButton` in the dialog has `autoDefault() is False`. Delete the obsolete tests `test_theme_change_applies_theme_immediately`, `test_save_from_legacy_value_schedules_apply` and `test_save_stores_system`; rewrite `test_settings_module_no_longer_uses_message_boxes` to assert only that `QMessageBox` is absent from the module source.
  - Dialog metrics: `dialog.objectName() == "preferences_dialog"`; with `ScreenFit` patched to an available area of 500 x 400 the dialog's size and minimum size are no larger than that area; with a large area the size is 560 x 500.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_settings_dialog.py -q`. Expected: FAIL.
- [ ] **Step 3: Add `Theme.setting`** (`@property def setting(self) -> SettingValue | None: return self._setting`) with a test in `tests/test_theming.py`.
- [ ] **Step 4: Rewrite `settings.py`'s build path.** Title "Preferences" as a `QLabel` (18 px semibold, 18 px below, margins 20 top / 24 sides); an APPEARANCE `section_label`; one `SettingRow("Theme", "Applies to every window.", theme_control)`; the footer frame with right-aligned Cancel and Save (12 px / 20 px padding). Add footer button QSS, copying the numbers from the Open dialog's footer rules at `default.qss:251-259`: `QDialog#preferences_dialog QPushButton#prefs_save` (primary: `$accent` background, `$on_accent` text, radius 9, padding `0 18px`) and `QDialog#preferences_dialog QPushButton#prefs_cancel` (secondary: transparent, `1px solid $input_border`, `$text_body`, radius 9, padding `0 18px`); give the buttons those object names; remove `QDialogButtonBox`. At `build()` capture `self._opened_setting = theme().setting` (fall back to the normalized stored value when `None`). `theme_control.value_changed` → `_on_theme_chosen` → `apply_theme(value)`. Connect `dialog.rejected` to `_on_rejected`, which, when `theme().setting != self._opened_setting`, runs `QTimer.singleShot(0, lambda: apply_theme(self._opened_setting))` (the old code deferred its apply; keep that). `save_settings` writes `theme/name` (the chosen value, if changed) and calls `dialog.accept()`; it does not re-apply. Set the minimum size with `ScreenFit.for_widget(...).bound_minimum(QSize(560, 500))` **and** resize to `min(560, available.width())` by `min(500, available.height())`. `save_settings` writes `theme/name` only when the user changed the segment (same dirty rule as ADR D4; `migrate_theme_setting` already normalizes legacy names at startup).
- [ ] **Step 5: Run** the dialog, theming and help-dialog tests. Expected: PASS.
- [ ] **Step 6: Gate G**; commit `feat(ui): Scriptorium Preferences shell with live theme preview`. Paths: `settings.py`, `theming.py`, `default.qss`, and the two test files.

---

## Task 5: Backups section, limits, dirty-only saving, backups folder

**Files:**
- Modify: `oeapp/ui/dialogs/settings.py`, `oeapp/themes/default.qss` (unit button and link rules if missing)
- Test: `tests/test_settings_dialog.py`

**Interfaces:**
- Consumes: Task 1 `BackupInterval`/`IntervalUnit`; Task 3 `Stepper`; Task 4 dialog; `variant="sort"` tool button (Open dialog) and `variant="link"` push button.
- Produces on `SettingsDialog` after `build()`: `num_backups_stepper: Stepper` (1 to 25), `interval_stepper: Stepper`, `unit_button: QToolButton` (`variant="sort"`, `ToolButtonPopupMode.InstantPopup`), `unit_actions: dict[IntervalUnit, QAction]` (exclusive, checkable), `interval_row` and `backups_row: SettingRow`, `show_folder_button: QPushButton` (`variant="link"`, text "Show backups folder", `setAutoDefault(False)`). Methods: `_build_backups(layout)`, `_on_unit_chosen(unit)`, `_refresh_interval_display()`, `_commit_steppers()`, `_backup_dir() -> Path` (returns `BackupService().backup_dir`; tests patch it), `show_backups_folder()`, and `save_settings()` extended. Internal state: `self._interval_minutes: int` (canonical), `self._unit: IntervalUnit`, `self._dirty: set[str]` containing `"num_backups"` and/or `"interval"`, `self._stored_num_backups`, `self._stored_interval`.

Behaviour:
- Load: stored minutes `m` (default 720) → `self._interval_minutes = m`, `self._unit = BackupInterval.unit_for(m)`, stepper range `display_range(unit)`, value `to_display(m, unit)`. Stored backups `n` (default 5) → stepper shows `clamp(n, 1, 25)`.
- A user change of a stepper (connect to `value_changed`, ignoring programmatic updates via a guard flag) sets `_dirty`, and for the interval sets `_interval_minutes = to_minutes(value, unit)`.
- `_on_unit_chosen(unit)`: keep `_interval_minutes` unchanged; set range and display value for the new unit using a guard flag; this alone does not mark dirty. The HOURS action is `setEnabled(BackupInterval.hours_allowed(self._interval_minutes))`, re-evaluated after every interval change. The same re-evaluation sets the interval row's help line and the disabled item's tooltip to `BackupInterval.hours_unavailable_reason(...)`. Precedence for the help line: the over-range "Currently …" sentence first, then the hours-unavailable reason, then the normal text. Editing the stepper to 120 minutes re-enables Hours and restores the normal text.
- Over-range stored values (`n > 25`, or `m` outside 30 to 1440): the row's help line becomes `"Currently {n}; the limit is {limit}."` for backups and, for the interval, the same sentence in minutes (`"Currently {m} minutes; the limit is {limit} minutes."`), until the control is edited, then returns to its normal help text ("When the limit is reached, the oldest backup is deleted." and "Projects are backed up automatically in the background.").
- `save_settings()`: call `_commit_steppers()` (both `commit()`), then write `backup/num_backups` only if `"num_backups"` is dirty and `backup/interval_minutes` only if `"interval"` is dirty, then `theme/name`, then accept.
- `show_backups_folder()`: `path = self._backup_dir()`; `path.mkdir(parents=True, exist_ok=True)` (explicit and idempotent although `BackupService()` already creates it; tests patch `_backup_dir` because building a `BackupService` touches the real project db path); `QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))`.

- [ ] **Step 1: Write the failing tests:**
  - Load: stored 720 → interval stepper shows 12, `_unit == HOURS`; stored 90 → 90 minutes; stored 1440 → 24 hours; unset → 12 hours and 5 backups.
  - Ranges: the backups stepper range is 1..25; interval stepper in hours is 1..24 and in minutes 30..1440.
  - `test_hours_item_disabled_for_90_minutes`: stored 90 → `unit_actions[HOURS].isEnabled() is False`; stored 720 → enabled.
  - `test_hours_unavailable_explained`: stored 90 → the interval row's help label reads "Hours is unavailable because 90 minutes is not a whole number of hours." and the Hours action's tooltip equals it; stored 720 → normal help text; stored 90 then set the stepper to 120 minutes → Hours enabled and normal text returns; stored 10 (over range) → the "Currently 10 minutes; the limit is 30 minutes." sentence wins.
  - `test_unit_switch_keeps_minutes`: stored 720, choose minutes → stepper shows 720, `_interval_minutes == 720`; choose hours again → 12; with no edit, Save writes no interval key.
  - `test_save_writes_minutes`: stored 720, click `interval_stepper.plus` twice in hours → Save writes `backup/interval_minutes == 840`.
  - `test_untouched_over_range_values_are_not_rewritten`: stored `num_backups=50`, `interval_minutes=10` → stepper shows 25 and 30; the help lines read "Currently 50; the limit is 25." and "Currently 10 minutes; the limit is 30 minutes."; a stored interval of 1500 shows 1440 in minutes (never 25 hours) with "Currently 1500 minutes; the limit is 1440 minutes."; Save → `QSettings` still 50 and 10.
  - `test_edited_over_range_value_is_clamped`: same start; click `num_backups_stepper.minus` once → shows 24 and Save writes 24; help line restored.
  - `test_enter_in_spin_box_saves_typed_value`: show dialog, focus the backups spin, select all, `keyClicks("12")`, press Return → dialog result accepted and `num_backups == 12`. A second case sets `spin.lineEdit().setText("99")` (digit-by-digit typing of an out-of-range value is rejected by `QSpinBox`) then presses Return → 25.
  - `test_save_commits_pending_typed_value`: type "7" into the spin without Return, click Save → 7 written.
  - `test_show_backups_folder_creates_and_opens`: patch `_backup_dir` to `tmp_path / "backups"` (absent) and patch `oeapp.ui.dialogs.settings.QDesktopServices.openUrl`; click; the folder exists and `openUrl` got a `QUrl` for it.
  - `test_enter_on_link_button_does_not_save`: the show-folder button has `autoDefault() is False` (covered also by `test_only_save_is_default`).
  - `test_cancel_discards_backup_changes`: change both steppers, Cancel → nothing written.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_settings_dialog.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `_build_backups`: a BACKUPS section label (22 px above), the "Back up every" row (control = a horizontal container holding `interval_stepper` and `unit_button`), the "Backups to keep" row, then the link button, left-aligned, 10 px below. The unit button's text follows the unit ("minutes"/"hours") with the sort-variant chevron. Reuse existing `sort`/`link` QSS; add dialog-scoped rules only where the global ones are scoped to the Open dialog (the Open dialog's `QToolButton[variant="sort"]` rules are `QDialog#open_project_dialog`-scoped, only its `color: $muted` rule is dialog-scoped while background, border, padding, hover and `::menu-indicator` are global, so add just `QDialog#preferences_dialog QToolButton[variant="sort"] { color: $muted; }`; read how `open_project_list.py` draws the chevron and reuse it). Keep each method under 60 lines.
- [ ] **Step 4: Run** the full settings, widgets, interval and help-dialog tests. Expected: PASS.
- [ ] **Step 5: Gate G**; commit `feat(ui): Preferences backups section with limits and backups folder link`. Remove the old `num_backups_spin` and `interval_spin` rows and their `add_spin_box` helper in this commit.

---

## Task 6: Documentation, help topics and screenshot

**Files:**
- Modify: `oeapp/help/topics/settings.md`, `oeapp/help/topics/automatic-backups.md`, `doc/source/overview/backups.rst`, `doc/source/overview/project_organization.rst`, `doc/screenshot_shotlist.md` (if it lists the settings shot)
- Modify (regenerated): `oeapp/help/assets/*` and `oeapp/help/macos/AengliscToolkit.help/**` via the project's own build
- Test: `tests/test_help_paths.py` (extend), existing help tests

- [ ] **Step 1: Extend `tests/test_help_paths.py`** with `test_settings_topic_documents_new_preferences`: the settings topic contains "Back up every", "Backups to keep", "Show backups folder", "Save", "1 to 25" (or the chosen phrasing, kept in the test), "30"; it does not contain "(1-100)", "(1-1440)" or "click **OK**". Add `test_settings_topic_documents_units_and_revert`: `settings.md` contains "hours", "minutes", "Cancel" and states that the theme reverts on cancel; `automatic-backups.md` contains "Minimum interval is 30 minutes"; `project_organization.rst` contains neither "1–100" nor "1–1440" (en dash) nor "fully quit and restart". Add `test_backup_docs_use_new_limits`: neither `automatic-backups.md` nor `backups.rst` contains "1-100", "1–100" or "Minimum interval is 1 minute". Existing `test_settings_topic_describes_system_theme_and_no_restart` must stay green (keep the three backticked theme names and never use the word "restart").
- [ ] **Step 2: Run** them. Expected: the new tests FAIL.
- [ ] **Step 3: Edit the four documents** as ADR D9 lists:
  - `settings.md`: rows and labels ("Theme", "Back up every", "Backups to keep"), ranges (30 to 1440 minutes or 1 to 24 hours; 1 to 25 backups), the minutes/hours menu, **Show backups folder**, the segments **Dark / Light / System** with the three backticked names and their meanings kept, live preview and revert on **Cancel**, **Save** instead of **OK**, a note that a saved value above the limits keeps working until edited ("Currently 50; the limit is 25."), a note that **Hours** is greyed out unless the interval is a whole number of hours, with the dialog's wording ("Hours is unavailable because 90 minutes is not a whole number of hours."), keep "Notes" and "Undo Support" sections.
  - `automatic-backups.md`: the "Default Settings" labels (lines 19-20, "Backup Interval" and "Number of Backups Kept") and ranges in "Configuring Backup Settings", new labels, "Recommended Settings" within the new ranges (frequent work: 30 to 120 minutes; number of backups 5 to 10), troubleshooting "Minimum interval is 30 minutes", "Why is Hours greyed out?" (the interval must be a whole number of hours; set it in minutes, or change it to a multiple of 60), the over-limit note, and **Show backups folder** in "Backup Location".
  - `backups.rst`: the two bullets use the new labels ("Preferences → Back up every", "Preferences → Backups to keep") and ranges, plus one short paragraph or note: the interval can be shown in hours only when it is a whole number of hours; otherwise **Hours** is greyed out and a line under the field says why.
  - `project_organization.rst`: replace the Settings block's ranges and the stale "takes effect after you fully quit and restart" note and the "``dark`` or ``light``" theme line with the System/Light/Dark choice and live preview; update the alt text; update the later Backups paragraph if it names the old labels. Update `doc/screenshot_shotlist.md` if it describes the settings shot.
- [ ] **Step 4: Retake the screenshot.** Render the dialog offscreen in dark and light (scratch script in the session scratchpad, run from a fresh subdirectory with `PYTHONPATH=.`, like the Open dialog's `openshots/shot_open.py`), save the dark one as `doc/source/_static/screenshot-settings.png` (look at how other screenshots are stored first; keep the existing filename), and open it to confirm it matches the mockups.
- [ ] **Step 5: Rebuild the help bundle.** First run `git diff --stat -- oeapp/help` and note which generated files are **already modified** (`.qch`, `.qhc` and `full-translation-window.html` were before this plan). Then `make help-assets` (needs `qhelpgenerator` on PATH or at the path hard-coded at `scripts/build_help.py:293`) and `.venv/bin/python scripts/build_macos_helpbook.py` (runs `hiutil`; use `--skip-index` only if `hiutil` is missing, and say so). If a tool is missing, stop and report instead of hand-editing generated files. Run `.venv/bin/pytest tests/test_help_paths.py tests/test_build_macos_helpbook.py tests/test_help_center_dialog.py -q` and `.venv/bin/python -m sphinx -b html -q doc/source <scratch dir>`; expect no new warnings. Report separately that these generated files already had uncommitted changes before this plan if `git status` shows it.
- [ ] **Step 6: Commit** only the files this task changed: `git add` the four docs, the topics, the screenshot, and only the regenerated help files that differ because of these topic edits (compare `git diff --stat` before and after; leave the unrelated pre-existing changes unstaged). Message `docs: Preferences dialog, backup limits and help`.

---

## Task 7: Visual verification, full gate and wrap-up

**Files:** none new (fixes only, if verification finds problems).

- [ ] **Step 1: Visual check.** Render the dialog offscreen in dark and light at 560 x 500 and at the minimum size, with (a) default values, (b) stored 90 minutes, (c) stored 50 backups and 10 minutes. Compare against the canvas artboards `Prefs` and `PrefsLight` for padding (20/24), title (18 px), section labels (11 px uppercase, spaced), row height/dividers, segmented control (radius 9, segment 30 high), stepper (36 high, dividers), footer. Fix any mismatch and rerun.
- [ ] **Step 2: Interaction check.** Drive the dialog under `QT_QPA_PLATFORM=offscreen`: click ±, press arrows and Enter, type out-of-range values, switch units, toggle themes and cancel; confirm each matches the ADR.
- [ ] **Step 3: Full gate.** `.venv/bin/ruff check` and `ruff format --check` on all touched Python, `.venv/bin/mypy` on them, `make napoleon-gate`, then the suite: `.venv/bin/pytest -n 4 --ignore=tests/test_search.py -q`. Expected: no new failures (the earlier run needed about 9 minutes). Run `tests/test_search.py` separately if time allows and report if skipped.
- [ ] **Step 4: Sphinx** build has no new warnings; ADR 0033 status reads Accepted.
- [ ] **Step 5: Commit** any fixes from Steps 1 to 4 with explicit paths; do not push (the user approves pushes individually).

---

## Self-review against the ADR

| ADR | Task |
|---|---|
| D1 rows, section labels, object name, fonts, size | 2, 4 |
| D2 segmented control | 3, 4 |
| D3 stepper (focus ring, auto-repeat, `tnum`, a11y) | 3 |
| D4 ranges, legacy values, unit model | 1, 5 |
| D5 live preview, revert, tests for fonts and other windows | 4 |
| D6 footer, Enter/Esc, `autoDefault`, `interpretText` | 4, 5 |
| D7 backups folder | 5 |
| D8 structure, public API, test rewrite | 4, 5 |
| D9 docs, help bundle, screenshot | 6 |
