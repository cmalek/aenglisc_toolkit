.. _adr_0033_scriptorium_preferences_dialog:

=====================================================
ADR 0033: Scriptorium Preferences dialog (row layout)
=====================================================

:Status: Accepted
:Date: 2026-12-11

Context
=======

The Preferences dialog (``oeapp/ui/dialogs/settings.py``) is the last dialog
untouched by the Scriptorium redesign (ADRs 0026 to 0030, 0032). It is a plain
``QVBoxLayout`` with a label above each ``QSpinBox`` or ``QComboBox`` and a
standard ``QDialogButtonBox`` (OK / Cancel). It is not a ``QDialog`` subclass:
``SettingsDialog`` is a builder object that owns a ``QDialog`` and builds it
imperatively in ``build()``.

The design (canvas artboards ``Prefs`` and ``PrefsLight``) changes it in three
ways that touch structure, not just paint:

- Each setting becomes a *row*: label with a help line on the left, control on
  the right. This cannot be a ``QFormLayout``, because help text sits under the
  label.
- Two new composite controls appear: a segmented control (theme) and a stepper
  (minus / value / plus in one frame), plus a unit menu on the backup interval.
- The backup interval is *shown* in hours or minutes but *stored* in minutes.

Facts that constrain the decision:

- Stored keys stay: ``backup/num_backups``, ``backup/interval_minutes`` and
  ``theme/name`` (``system``, ``light`` or ``dark``). ``BackupService`` reads
  the first two directly on every call, so the storage contract must not move.
  The *ranges* do change (D4): interval 30 to 1440 minutes (was 1 to 1440) and
  backups to keep 1 to 25 (was 1 to 100).
- ``MainWindow`` polls ``should_backup()`` every 5 minutes, so the old 1-minute
  minimum was never honoured. Large databases make frequent backups costly, and
  a short interval with many kept backups multiplies the disk use.
- ``system`` is already a supported theme: ``ThemeManager`` follows
  ``QStyleHints.colorSchemeChanged`` (ADR 0026). The design's third "System"
  segment therefore costs nothing. ``ThemeManager.apply()`` does not persist;
  only the dialog writes ``theme/name``.
- ``QPushButton[variant="segment"]`` exists for the Full Translation view
  switch (ADR 0030), but paints the checked segment in accent. The Preferences
  design uses a raised neutral segment instead, so the rules differ.
- ``variant="primary"`` and ``"secondary"`` footer buttons exist (ADRs 0029,
  0032), as do ``variant="link"`` (0032) and the ``variant="sort"`` tool button
  with a menu (0032).
- Project rules (ADR 0026) forbid font rules in QSS and new ``setStyleSheet``
  calls; colours come from ``Palette`` roles, and fonts are set in code.
  Repolishing a widget can reset a font set earlier (seen in ADR 0032's work),
  and only ``QDialog#object_name Widget`` selectors matched in QSS there.
- ``MainWindow`` opens the dialog with ``SettingsDialog(self).execute()``.
  ``tests/test_settings_dialog.py`` constructs the object without building it,
  and uses ``theme_combo``, ``interval_spin``, ``num_backups_spin``,
  ``_on_theme_changed`` and a patched ``QTimer.singleShot``.

Decision
========

D1 — Rows are small widgets in a ``QVBoxLayout``; sections are labels
---------------------------------------------------------------------

The body is a ``QVBoxLayout`` of ``SettingRow`` widgets. A ``SettingRow`` is a
``QWidget`` holding a ``QHBoxLayout``: a left column (label, 3 px gap, help
label, stretch) and the control on the right, with 14 px vertical padding and a
1 px bottom divider. The divider is drawn by QSS on an object name
(``QWidget#setting_row``), not by a separate ``QFrame`` line. Section headers
are ``QLabel`` widgets using ``QFont.AllUppercase`` capitalization and
``QFont.setLetterSpacing``, so the text stays readable by tests and screen
readers, 22 px above every section after the first.

``SettingRow`` and the two controls below live in a new module,
``oeapp/ui/dialogs/preferences_widgets.py``. ``settings.py`` keeps persistence
and orchestration.

The dialog gets the object name ``preferences_dialog``, and every new QSS rule
is written as ``QDialog#preferences_dialog <Widget>``. Fonts (13.5, 13, 12 and
11 px) are set in code before ``set_style_property`` is called, with
``setPixelSize`` or ``setPointSizeF`` for fractional sizes.

The dialog is about 560 by 500, resizable, and both its size and minimum size
are clamped to the screen's ``availableGeometry`` so it fits a 1280 by 720
display. The title is an 18 px semibold label, and the footer buttons are 36 px
high.

D2 — Segmented control: exclusive checkable buttons, own rules
---------------------------------------------------------------

``SegmentedControl`` is a ``QFrame`` holding an exclusive ``QButtonGroup`` of
checkable ``QPushButton``\ s with ``variant="segment"``. QSS scoped to
``QDialog#preferences_dialog`` gives the container the ``input`` background, a
1 px ``input_border``, radius 9 and 2 px padding. A segment is 30 px high with
radius 7; the checked segment uses ``chip`` (the raised background) and
``text_primary``, the others ``muted``. No new palette role is added. The
Full Translation switch of ADR 0030 is untouched because these rules are scoped.

It exposes ``value()``, ``set_value()`` and ``value_changed``, and is keyed by
the stored strings (``"dark"``, ``"light"``, ``"system"``). Segments set
``setAutoDefault(False)`` so Enter never activates them, are Tab-focusable, and
move with the arrow keys (the exclusive group handles this). Each has an
accessible name.

D3 — Stepper: a ``QSpinBox`` that keeps the clamping, flanked by two buttons
----------------------------------------------------------------------------

``Stepper`` is a ``QFrame`` containing a flat "−" ``QToolButton``, a
``QSpinBox`` with ``NoButtons``, and a flat "+" ``QToolButton`` wired to
``stepDown()`` and ``stepUp()``, both with ``setAutoRepeat(True)`` and
accessible names ("Decrease", "Increase"). The spin box keeps the minimum,
maximum, arrow keys and typed entry; out-of-range typed values clamp on commit,
which is ``QSpinBox``'s own behaviour.

The frame draws the border (height 36, radius 9, ``input_border``) and two thin
dividers. The inner spin box has no outer border and a transparent
background, so the frame is the only outer border; the spin box's left and
right edges carry the two 1 px dividers. The frame shows a focus border in
``accent`` when the spin box has focus, set with a ``focused`` property in the
manner of ``full_search_field``. The value uses Inter's ``tnum`` feature through
``QFont.setFeature``; the bundled ``Inter-Regular.ttf`` and ``Inter-SemiBold.ttf``
both declare it.

D4 — Ranges, and the interval's minutes model and display unit
----------------------------------------------------------------

New ranges, enforced by the dialog:

- backups to keep: 1 to 25, default 5;
- backup interval: 30 to 1440 minutes, default 720.

**Over-range stored values are not rewritten silently.** A user who stored 50
backups would otherwise lose the oldest 25 files the next time Save was pressed.
The dialog writes a setting only when the user changed its control, so an
untouched legacy value stays as it is and ``BackupService`` keeps honouring it.
The control shows the clamped value; when the stored value was out of range, the
row's help line says "Currently <n>; the limit is <m>." until the user edits it
(for the interval the numbers are in minutes, whatever the display unit).
If the user *does* edit it, the clamped value is saved and the oldest backups
beyond it are pruned by the next backup, exactly as today when lowering the
count.

``BackupService`` is not changed: it still reads minutes and a count. The limits
are a dialog policy, not a service guard, so existing databases and tests that
store other values keep working.

The interval is stored in minutes. The stepper shows it in a display unit
(``minutes`` or ``hours``), with a unit button that reuses ``variant="sort"``
and a two-item menu:

- On load, the unit is ``hours`` when ``minutes`` is a multiple of 60 between 60
  and 1440, else ``minutes``
  (720 shows as 12 hours; 90 shows as 90 minutes).
- The dialog holds the canonical minutes. Changing the unit only changes the
  display; it never rounds the stored number. The ``hours`` menu item is
  disabled while the minutes are not a multiple of 60, so 90 minutes cannot
  become 2 hours. A disabled item must not look like a defect, so while it is
  disabled the interval row's help line says why ("Hours is unavailable because
  90 minutes is not a whole number of hours.", or "... is less than one hour."
  below 60), and the item's tooltip repeats it. The "Currently <n>; the limit
  is <m>." sentence takes precedence when both apply. Editing the interval to a
  whole number of hours re-enables the item and restores the normal help text.
- The range follows the unit: 1 to 24 hours (60 to 1440 minutes) or 30 to 1440
  minutes. Switching from hours to minutes keeps the same minutes.
- On Save the dialog writes the canonical minutes.

The conversion is a pure function pair, ``to_display(minutes, unit)`` and
``to_minutes(value, unit)``, with no Qt dependency, tested without a display.
It lives in ``oeapp/services/backup_interval.py`` with the limits as constants;
the module is Qt-free business rules, and ``BackupService`` does not use it.
The unit is a presentation choice and is not persisted; ``BackupService`` needs
no change for it.

D5 — Theme previews live and reverts on Cancel
----------------------------------------------

Choosing a segment applies the theme at once through ``apply_theme()`` (never
on open). The dialog captures the theme manager's setting when it opens, which
needs a small read-only ``Theme.setting`` property in ``theming.py``. Save
writes ``theme/name`` only if the user changed the segment, the same rule as
D4, so a legacy stored name is left alone. Cancel, Esc and the
window close button go through ``reject()``, which re-applies the captured
setting only when it differs from the current one, deferred with
``QTimer.singleShot(0, …)`` as the old code deferred its apply. **Save** writes
``theme/name`` and keeps the preview. This reverses the old behaviour, which
applied on OK only.

A test toggles the theme while the dialog is open and asserts that the fonts set
in code survive the repolish. Another test checks that the Help and Full
Translation windows follow the change, since the help line reads "Applies to
every window."

D6 — Footer and keyboard
------------------------

The footer is a ``QFrame#prefs_footer``: 12 px vertical and 20 px horizontal
padding, a top divider and the toolbar background. It holds a right-aligned
"Cancel" (``variant="secondary"``) and "Save" (``variant="primary"``, the dialog
default), the same pair as the Annotate dialog. "Save" replaces "OK". Enter
saves and Esc cancels. Every other button in the dialog uses
``setAutoDefault(False)``, and Save calls ``interpretText()`` on both spin boxes
first so a typed but uncommitted value is not lost. The standard
``QDialogButtonBox`` is dropped.

D7 — "Show backups folder"
--------------------------

A ``QPushButton[variant="link"]`` under the Backups section opens
``BackupService.backup_dir`` with
``QDesktopServices.openUrl(QUrl.fromLocalFile(...))``. The folder is created
first if absent. No new dependency.

D8 — Structure of ``SettingsDialog``
-------------------------------------

The public API stays: ``SettingsDialog(main_window).execute()``, and
construction does not build. Internally the imperative ``build()`` is replaced
by short methods (``_build_appearance``, ``_build_backups``, ``_build_footer``),
each under the 60-line rule. ``SettingsDialog`` remains a builder object rather
than a ``QDialog`` subclass, so ``MainWindow`` is unaffected. The tests that use
``theme_combo``, ``_on_theme_changed`` and ``QTimer.singleShot`` are rewritten
for the new controls; the legacy checks (``nord`` is dark, ``modern_light`` is
light, garbage is system, unset is system) are kept.

D9 — Documentation ships with the dialog
----------------------------------------

The change is not done until these describe the new dialog and limits. All
currently say "Backup interval (minutes)", "1-100" backups and "1-1440"
minutes, and the settings topic says the theme applies on **OK**:

- ``oeapp/help/topics/settings.md``: the new rows and labels ("Back up every",
  "Backups to keep"); the ranges (30 to 1440 minutes or 1 to 24 hours, and 1 to
  25 backups); the minutes/hours unit; **Show backups folder**; the theme
  segments, with the live preview and the revert on **Cancel**; **Save**
  replacing **OK**; and why **Hours** is greyed out unless the interval is a
  whole number of hours.
- ``oeapp/help/topics/automatic-backups.md``: the same ranges; the
  "Configuring Backup Settings" steps and labels; the recommended settings;
  and the troubleshooting line that gives 1 minute as the minimum, which becomes
  30 minutes. A note says a saved value above the new limits keeps working until
  edited, and a troubleshooting entry explains the greyed-out **Hours** item.
- ``doc/source/overview/backups.rst``: the "How often" and "How many are kept"
  bullets, which name the old labels and give no ranges, plus a short note on
  when **Hours** is available.
- ``doc/source/overview/project_organization.rst``: the Preferences screenshot
  and its alt text, retaken in the new design, and the Settings text, which
  still says the theme needs a restart and offers only dark or light.
- ``doc/screenshot_shotlist.md`` if it describes the Preferences shot.

The help bundle (``oeapp/help/assets`` and the macOS help book) is regenerated
from the topics in the same change, and the help tests that check topic links
and labels must pass.

Consequences
============

Good:

- Preferences matches the other dialogs in both themes, with no new colour
  roles.
- No stored key or default changes; existing users' values load, and values
  outside the new ranges are not destroyed by merely pressing Save.
- Capping backups at 25 and the interval at 30 minutes bounds disk use and
  backup load on large databases.
- The stepper and segmented control are reusable.

Costs and risks:

- Two new composite widgets and about 80 lines of QSS need a test in both
  themes.
- D5 changes behaviour: the theme previews before Save and reverts on Cancel.
  The preview does not persist if the app exits, because ``QSettings`` is
  written on Save only.
- Four doc and help files, a screenshot and a regenerated help bundle ship in
  the same change (D9).
- The limits live in the dialog, not the service. A value set by another route
  (an old install, a hand-edited ``QSettings`` file) can exceed them and is
  honoured. Moving the limits into ``BackupService`` was rejected for now so
  legacy data is never pruned without a user action.
- A row of help text appears only for an over-range legacy value, which is one
  more state to test.
- "Show backups folder" opens differently on each OS file manager, and is tested
  only for the URL it builds.

Alternatives considered
=======================

``QFormLayout`` rows
   Rejected: the help line under the label cannot be expressed.

``QDialogButtonBox`` kept, restyled
   Rejected: button order and the "Save" label follow platform rules, and the
   Annotate and Open dialogs already use an explicit footer frame.

``QComboBox`` for theme, restyled
   Rejected: three always-visible choices are clearer than a dropdown.

Persist the interval unit
   Rejected: the unit is derived from the stored minutes on every open, and
   ``BackupService`` only reads minutes, so a second setting could only
   disagree with the first.

Round when switching units
   Rejected: 90 minutes would become 120 and could not be restored. The hours
   item is disabled instead.

Enforce the limits in ``BackupService``
   Rejected for now: it would prune or rewrite legacy values without user
   action. Revisit if values arrive by another route.

A custom-painted stepper
   Rejected: composing ``QSpinBox`` with two buttons keeps the clamping,
   keyboard and accessibility behaviour.

Related
=======

- :ref:`adr_0026_visual_system` (palette roles, no font rules in QSS, Fusion
  style, ``system`` theme)
- :ref:`adr_0029_chrome_dock_dialogs` (footer pattern, primary and secondary
  buttons)
- :ref:`adr_0030_full_translation_table` (the ``segment`` variant)
- :ref:`adr_0032_open_dialog_and_breadcrumb_amendments` (the ``link`` and
  ``sort`` variants)
