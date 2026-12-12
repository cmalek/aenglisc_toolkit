.. _adr_0035_scriptorium_edit_project_dialog:

====================================================
ADR 0035: Scriptorium Edit Project dialog (stacked)
====================================================

:Status: Accepted
:Date: 2026-12-11

Context
=======

The Edit Project dialog (``oeapp/ui/dialogs/edit_project.py``) is one of the
dialogs the Scriptorium redesign (ADRs 0026 to 0030, 0032 to 0034) has not
reached. Today it is a builder object, like ``SettingsDialog``: it owns a plain
``QDialog`` (600 by 500) with a ``QVBoxLayout`` of ``QLabel`` and edit pairs
("Project Title:", "Source:", ...), two ``QTextEdit`` widgets capped at 100 px
(``Source`` and ``Notes``), and a standard OK / Cancel ``QDialogButtonBox``.
``MainWindowActions.edit_project`` opens it with
``EditProjectDialog(main_window, project).execute()``.

The design (canvas artboards ``EditProject`` and ``EditProjectLight``) keeps the
four fields and the save behaviour and changes the form:

- a heading, then label-above-field blocks, with one help line under Source;
- **Notes takes all the remaining height** and grows with the dialog;
- Save is disabled while the title is blank, and Cmd/Ctrl+Enter saves from any
  field;
- a footer frame with Cancel and Save replaces ``QDialogButtonBox``.

Facts that constrain the decision (checked in the code, not taken from the
brief):

- **The OE face is Junicode, not Gentium.** ``theming.OE_FAMILY`` is
  ``"Junicode"``, ``application.py`` bundles only ``Junicode-Regular.ttf`` and
  the Inter weights, and the project owner has said to use the Old English face
  rather than Gentium. The brief's "Gentium Book Plus 17 px" for the title
  therefore means *the app's OE face at 17 px*.
- **No dialog has a focus glow.** The brief asks for "a faint 3 px accent glow
  (same focus style as the other redesigned dialogs)". The global rule
  ``QLineEdit:focus`` and every scoped dialog rule change only the border to
  ``$accent``. QSS has no ``box-shadow``. The only composite focus treatment is
  the Preferences stepper's ``focused`` property on a wrapper frame.
- **64 px cannot hold three lines.** Source is "about 64 px tall (3 lines)" at
  13.5 px with line-height 1.5 and 9 px vertical padding. Three lines need
  3 x 20.25 + 2 x 9 + 2 (border) = about 81 px. 64 px shows about two lines.
- ``QTextEdit`` is used today and accepts rich text on paste. The save path
  already writes ``toPlainText()`` only. ``QPlainTextEdit`` **ignores
  block-format line height** (verified: block positions do not move),
  while ``QTextEdit`` honours it and, with ``setAcceptRichText(False)``, pastes
  plain text. The brief's "``QPlainTextEdit`` with line-height 1.5" is therefore
  contradictory.
- Inter Medium is not bundled (only Regular and SemiBold), so a 12.5 px "medium"
  label renders as Regular.
- 640 px plus the macOS title bar overflows 720 px when the Dock shows, so the
  clamp must use the frame-aware sizing the Remembered Annotations dialog uses
  (``ScreenFit.default_geometry`` / ``dialog_size``), not the ADR 0033 clamp.
- Pasting into a ``QLineEdit`` keeps ``\n``, ``\r\n`` and ``\t``; today these
  reach the database, window title, breadcrumb and PDFs.
- Existing tests and guards depend on the builder API: ``EditProjectDialog``
  (not a ``QDialog`` subclass), ``build()``, ``execute()``, ``save_project()``,
  ``.dialog``, ``.title_edit``, ``.source_edit``, ``.translator_edit``,
  ``.notes_edit``. ``tests/test_runtime_session_freeze.py`` allows exactly one
  ``get_runtime_session`` call inside ``save_project`` and none elsewhere in the
  module. ``tests/test_undo_navigation.py`` and
  ``tests/test_append_text_dialog.py`` call ``save_project()`` directly.
- ``Project.exists`` is checked on save, and a duplicate title is reported with
  ``app_context.show_error``. A failed commit rolls back and goes to
  ``failure_reporter``. Empty Source, Translator and Notes are stored as
  ``None`` after ``strip()``.
- Project rules (ADR 0026) forbid font rules in QSS and new ``setStyleSheet``
  calls. Colours come from ``Palette`` roles (``text_secondary``, ``muted``,
  ``input``, ``input_border``, ``accent``, ``toolbar``, ``divider`` all exist),
  and fonts are set in code before ``set_style_property``. Only
  ``QDialog#object_name Widget`` selectors have matched reliably (ADRs 0032 and
  0033). The thin themed scrollbar exists only as per-dialog copies
  (``open_project_dialog``, ``remembered_dialog``).
- ``ScreenFit`` exists to keep a dialog inside ``availableGeometry``; at
  1280 by 720 on macOS the usable height is well under 720.

Decision
========

D1 — Same builder object, rebuilt body, named methods
-----------------------------------------------------

``EditProjectDialog`` stays a builder object that owns a ``QDialog``. Its public
surface is unchanged: constructor, ``build()``, ``execute()``, ``save_project()``,
``dialog``, ``title_edit``, ``source_edit``, ``translator_edit`` and
``notes_edit``. ``source_edit`` and ``notes_edit`` **stay ``QTextEdit``**, with
``setAcceptRichText(False)`` so paste is plain text (see D3 and Q4). New attributes: ``save_button``, ``cancel_button`` and ``source_help``.
``button_box`` is removed; nothing outside the module reads it.

``build()`` is split into ``_create_layout``, ``_build_heading``,
``_build_fields`` (one helper per labelled block) and ``_build_footer``, each
under the 60-line rule. The dialog gets the object name ``edit_project_dialog``,
and every new QSS rule is written as ``QDialog#edit_project_dialog <Widget>``.
The window title stays "Edit Project" (the menu item is "Edit Project...").

D2 — Layout and size
--------------------

An outer ``QVBoxLayout`` with no margins holds a body layout and the footer. The
body has margins 24 / 20 / 24 / 20 and 16 px between blocks. A block is a
``QVBoxLayout`` of a label, a 6 px gap and the field; Source's block adds a
second 6 px gap and the help line. The Notes block has stretch factor 1 and
the others none, so Notes absorbs all extra height. Each label is a ``QLabel``
with ``setBuddy`` pointing at its field.

The heading "Edit project" is a ``QLabel``, Inter 18 px DemiBold, colour
``text_primary``. Labels are Inter 12.5 px Regular (Medium is not bundled and no font asset is
added; Q6), colour ``text_secondary``. The
Source help line is Inter 12 px, ``muted``.

The dialog is 640 by 640, resizable. Its initial size comes from
``ScreenFit.default_geometry`` (about 0.9 of the usable area, frame-aware), as
the Remembered Annotations dialog does, so it fits 1280 by 720 with the Dock
showing; the fit is taken for the screen of the parent main window. The minimum
width is a fixed floor of 540 (a constant, because nothing in the layout
imposes one) and the minimum height is the layout's minimum as read when the
dialog is built, before the stylesheet applies (about 587 at 96 dpi offscreen;
the styled layout wants about 24 px more, which the Notes field gives up, so the
footer always stays inside); both are bounded by the same fit. The Source help line has word wrap on,
so it cannot widen the minimum. The window title "Edit Project" and the heading
"Edit project" differ on purpose (title case for the window, sentence case for
the heading, as drawn).

D3 — Field styling, and the focus decision
-------------------------------------------

Scoped QSS gives every field: ``input`` background, 1 px ``input_border``,
radius 9, and hover and focus borders (``hover_border`` and ``accent``) like the
global rule. Per field:

- **Title**: ``QLineEdit``, fixed height 36, padding 0 x 12, OE face at 17 px
  (see Context). Text is selected-for-caret only: the field takes focus when the
  dialog opens with the caret at the end and no selection, so a stray keystroke
  does not overwrite the title.
- **Translator**: ``QLineEdit``, fixed height 36, padding 0 x 12, Inter 13.5 px.
- **Source**: ``QTextEdit``, fixed height, padding 9 x 12, Inter 13.5 px
  (height: Q2).
- **Notes**: ``QTextEdit``, padding 10 x 12, Inter 13.5 px, expanding.

The old placeholders ("Enter bibliographic source...", "Enter translator
name...", "Enter project notes...") are kept (Q7).

**Focus is the accent border, with no glow.** A 3 px glow in QSS is impossible,
no existing dialog has one, and the only way to draw it is to wrap every field
in a frame with a translucent 3 px border and drive it from a ``focused``
property (as the stepper does), four extra widgets and four focus event
filters. We reject it and keep the focus style the other dialogs actually use.
The brief's phrase "same focus style as the other redesigned dialogs" is taken
as the rule; "faint 3 px accent glow" is not.

**Line height** (1.5 for Source, 1.55 for Notes) uses ``QTextEdit`` because
``QPlainTextEdit`` cannot honour it. A small helper
``apply_line_height(edit, factor)`` sets a proportional ``QTextBlockFormat``
line height. It formats the whole document once with undo disabled, an empty
document included, so typed and pasted text inherits the format inside its own
undo step (new blocks copy the format of the block they split). Qt treats Enter
on an empty block with a non-default format as "leave this list": it resets the
format and drops the newline, which made blank lines impossible and swallowed
the first Enter in an empty field. The helper therefore handles Enter itself
(an event filter inserts the block, keeping the format). Blocks that still lack
the height (``setPlainText`` clears formats) are formatted from
``contentsChange``: only blocks inside the changed range whose format differs,
inside ``joinPreviousEditBlock``, with a re-entrancy guard, and never while Redo
is available (that change is an Undo or Redo, and a new format step would wipe
Redo). Re-applying to every block on every change was shown to make Undo a
no-op and clear Redo, so it is forbidden. An earlier version formatted an empty
field only when text arrived, as a separate undo step; Undo then reverted the
format alone and the helper re-applied it, clearing Redo.
``OldEnglishTextEdit._apply_line_height`` is the precedent but runs only when
undo history is empty, which does not hold here. Tests: block height ratio after
typing, ``setPlainText`` and a multi-line paste; Undo and Redo round-trip after a
multi-line paste and in an initially empty field (one undo step per typing run);
Enter in an empty field and on a blank line; no undo step after opening with
stored text; the 1.5 and 1.55 ratios are asserted as ratios, not pixels
(offscreen tests run at 96 dpi).

**Scrollbar.** Notes (and Source if it overflows) use the thin themed scrollbar:
the 10 px transparent track, 4 px radius ``chip`` handle and ``hover_border``
hover from the other dialogs, as a third scoped copy of those rules. Folding the
copies into one shared rule is Trello card 124 (consolidate the stylesheets) and
is not done here, so no other dialog's QSS is touched. The vertical scrollbar
appears only when needed; word wrap is on, so no horizontal one appears.

D4 — Behaviour
--------------

- **Save is enabled only while ``title_edit.text().strip()`` is non-empty.** It
  is evaluated when the dialog opens and on every ``textChanged``.
- **Cmd+Enter (Ctrl+Enter elsewhere) saves from any field.** Two ``QShortcut``
  objects, ``Ctrl+Return`` and ``Ctrl+Enter``, with
  ``Qt.WidgetWithChildrenShortcut`` on the dialog call a ``_try_save`` method
  that does nothing while Save is disabled. Qt maps ``Ctrl`` to Cmd on macOS.
  The text editors do not consume a Ctrl-modified Return, so the shortcut
  reaches the dialog; a test proves it from Title, Source, Translator and Notes.
- **Plain Enter** inserts a newline in Source and Notes and activates the
  default button, Save, from Title and Translator (as the old OK already did;
  the brief is silent). With a blank title it does nothing. Return on a focused
  Cancel clicks Save, because every button has ``autoDefault`` off; this is
  correct on macOS and is tested.
- **Esc** cancels through ``reject()``. There is no discard-changes prompt
  (unchanged from today).
- **Tab order** is set explicitly: Title, Source, Translator, Notes, Cancel,
  Save. Both ``QTextEdit`` widgets use ``setTabChangesFocus(True)``, so a
  Tab character cannot be typed into Source or Notes.
- ``save_project()`` keeps its guards and order exactly: blank title shows the
  existing error and returns, duplicate title shows the existing error and
  returns, the other-edits commit, the writes, the ``Project.save`` and commit,
  the rollback and ``failure_reporter`` on failure, and on success the window
  title, breadcrumb, "Project updated" and ``accept()``. The blank-title guard
  stays even though Save is disabled, because tests, the shortcut and any
  programmatic caller reach it. ``get_runtime_session`` stays called once, in
  ``save_project``.
- Values load and save as before: ``strip()`` on save, ``None`` for empty
  Source, Translator and Notes. The editor classes are unchanged.
- **Title and Translator are single-line values (Q5).** On save, runs of
  whitespace that contain a newline or tab are replaced by one space, so a
  pasted line break cannot reach the database, window title, breadcrumb or PDFs.
  Source and Notes are left as typed.
- A project whose stored title is blank starts with Save disabled; the user
  types a title to enable it.

D5 — Footer
-----------

``QFrame#edit_project_footer``: 12 px vertical and 20 px horizontal padding, a
top ``divider`` border and the ``toolbar`` background. It holds a right-aligned
Cancel (``variant="secondary"``) and Save (``variant="primary"``, the dialog
default), both 36 px high with radius 9 and 18 px side padding, the same pair as
the Preferences and Remembered Annotations dialogs. Save replaces OK. Every
button uses ``setAutoDefault(False)``; only Save is the default. Fonts (13.5 pt)
are set before the variant property, as in ADR 0033 D6. No new ``Palette`` role
and no new ``setStyleSheet`` call.

D6 — Accessibility
------------------

Each field has an accessible name matching its label ("Title", "Source",
"Translator", "Notes"), labels are buddies of their fields (a no-op on macOS
without a mnemonic, harmless elsewhere), the help line is the
accessible description of Source, and Save's disabled state is announced by Qt's
own enabled flag. Contrast of ``text_secondary``, ``muted`` and the accent border
is already covered by the theme tests.

D7 — Documentation ships with the dialog
----------------------------------------

``doc/source/overview/projects.rst`` (the "Edit Project" paragraph) describes
the four fields, that Save needs a title, and Cmd/Ctrl+Enter. The in-app help
topics ``start-here.md`` (where projects are created) and ``keybindings.md``
(the new shortcut) get the same short note, and
the help bundle is regenerated from the topics in the same change, with the help
tests passing. No help topic or screenshot of the Edit Project dialog exists
today, so none is retaken.

D8 — Tests that must exist
---------------------------

Edit Project is added to ``DIALOG_FACTORIES`` in
``tests/test_dialog_theme_inheritance.py`` so both themes are checked; fonts set
in code survive a theme switch while the dialog is open; Save enable and disable
including whitespace-only and a stored blank title; the shortcut from each of the
four fields; Enter in Source and Notes inserts a newline; tab order; Notes
grows on resize and its scrollbar appears only when needed; the dialog fits a
1280 by 720 screen; the existing attribute contract and the one
``get_runtime_session`` call; values load and save exactly as before.

D9 — Open decisions, with the default we will build
----------------------------------------------------

Q1. **Title font**: the OE face (Junicode) at 17 px. Junicode's x-height at 17 px
is slightly below Inter 13.5, so the size may be raised to 18 px if it looks
small in the mockup comparison. Gentium is not bundled.

Q2. **Source height**: the brief's 64 px shows about two lines once Qt's 4 px
document margins are counted. Default: size it for three real lines (about 88 px
at line height 1.5), because the brief says "3 lines". It is one constant; set
it to 64 to match the mockup pixel for pixel.

Q3. **Focus glow**: accent border only, as every other dialog. A wrapper-frame
glow is available at a cost (D3) if the owner wants it.

Q4. **Editor class**: ``QTextEdit`` with ``setAcceptRichText(False)``, so line
height works. The alternative, ``QPlainTextEdit`` with the default line height,
drops the 1.5 and 1.55 spacing.

Q5. **Line breaks in Title and Translator**: collapsed to a space on save
(D4). Alternative: leave as today.

Q6. **Label weight**: Regular, since Inter Medium is not bundled. Alternative:
bundle Inter Medium (a new font asset and a licence line).

Q7. **Placeholders**: keep the three old placeholders.

Consequences
============

Good:

- The dialog matches the other redesigned dialogs in both themes with no new
  palette roles, no font rules in QSS and no new ``setStyleSheet`` calls.
- No stored value, schema or save order changes. The public builder API and the
  ``get_runtime_session`` guard keep their meaning, so ``main_window`` and the
  four test modules that touch the dialog need no change beyond the widget class.
- Notes can hold long text: it grows with the dialog and scrolls themed.
- Save cannot be pressed with a blank title, and the keyboard path is the same
  as the button path.

Costs and risks:

- Proportional line height with undo intact is the riskiest detail (D3); it has
  its own tests.
- A third copy of the scrollbar QSS. It is removed when Trello card 124 lands.
- ``QTextEdit`` is kept, so rich-text paste is refused by
  ``setAcceptRichText(False)`` rather than by the widget class. Tab no longer
  types a tab character in Source or Notes.
- Title and Translator now normalise embedded line breaks and tabs on save (Q5),
  a small change to "saves as before" that only affects values that contained
  them.
- ``toPlainText`` turns non-breaking spaces into spaces and CRLF into LF in both
  old and new widgets, so a save with no edits can still change imported text;
  this is unchanged.
- The dialog is taller (640) than before; ``ScreenFit`` keeps it on a 720 px
  display, and on a very short screen the minimum size is capped by the same fit.

Alternatives considered
=======================

``QFormLayout``
   Rejected: labels sit above the fields, and the help line sits under only one
   of them. ADR 0033 rejected it for the same reason.

Focus glow through wrapper frames
   Rejected for now (D3): four extra widgets, a property and an event filter per
   field, for an effect no other dialog shows. Reversible later.

``QDialogButtonBox`` kept and restyled
   Rejected: button order and the "Save" label follow platform rules, and every
   other redesigned dialog uses an explicit footer frame.

Turn the builder into a ``QDialog`` subclass
   Rejected: it would churn four test modules and ``MainWindowActions`` for no
   user-visible gain. ADR 0033 D8 made the same call.

``QPlainTextEdit`` as the brief suggests
   Rejected: it ignores block line height (verified), so the 1.5 and 1.55
   spacing could not be drawn. ``QTextEdit`` with rich text off pastes plain
   text.

Share one scrollbar rule across dialogs now
   Rejected: it touches the Open and Remembered Annotations dialogs for a
   cosmetic merge that Trello card 124 already covers.

Related
=======

- :ref:`adr_0026_visual_system` (palette roles, no font rules in QSS)
- :ref:`adr_0029_chrome_dock_dialogs` (footer pattern, primary and secondary
  buttons)
- :ref:`adr_0033_scriptorium_preferences_dialog` (builder object kept, footer,
  fonts before polish, screen fit)
- :ref:`adr_0034_scriptorium_remembered_annotations_dialog` (scoped scrollbar,
  object-name scoping)
