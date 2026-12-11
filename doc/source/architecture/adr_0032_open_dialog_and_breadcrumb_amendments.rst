.. _adr_0032_open_dialog_and_breadcrumb_amendments:

===========================================================================
ADR 0032: Scriptorium Open Project dialog; breadcrumb hides one chapter
===========================================================================

:Status: Accepted
:Date: 2026-12-11

Context
=======

The redesign (ADRs 0026 to 0030) missed the Open Project dialog, which still
used the shared ``ProjectListPanel`` table from ADR 0021. After the redesign
was in daily use, the breadcrumb of ADR 0029 also proved noisy for the common
single-chapter project, where the chapter segment names the only chapter there
is and adds a click that leads nowhere.

Decision
========

D1 — A dedicated picker for Open Project
----------------------------------------

``OpenProjectDialog`` no longer uses ``ProjectListPanel``. It builds an
``OpenProjectPicker`` (``oeapp/ui/dialogs/open_project_list.py``): a title, a
search field, a "RECENTLY MODIFIED" header with a sort menu button, and a
frameless ``QListView`` over a ``ProjectSearchProxy`` and the existing
``ProjectTableModel``. A ``QStyledItemDelegate`` paints each row (title left,
"modified · created" right) with hover and selected states from the palette. A
gradient overlay fades the bottom edge while more rows are hidden. The
scrollbar stays visible, restyled in QSS, because users expect it.

The behaviour changes from ADR 0021 D5, for Open only:

- the newest project is selected on open, and the selection follows the
  filter by moving to the top visible row when the selected row is hidden;
- Up and Down move the selection from the search field; Enter or a
  double-click opens; Esc cancels (it no longer clears the filter first);
- search folds diacritics and ``æ`` to ``ae``, so ``aelfric`` finds
  ``Ælfric``;
- sort is a menu (date modified, date created, name), not column headers.

ADR 0021 D1 to D4 stand. ``DeleteProjectDialog`` keeps ``ProjectListPanel``
and its D5 selection policy unchanged.

The palette gains one role, ``row_hover``, for the list row hover colour.
``ProjectTableModel`` gains ``DATES_ROLE`` for the compact date text.

D2 — The breadcrumb hides the chapter for a one-chapter project
---------------------------------------------------------------

``BreadcrumbBar`` shows ``Project / Chapter ▾ / Section ▾`` only when the
navigator lists more than one chapter. With one chapter it shows
``Project / Section ▾``, and the chapter segment and its separator are hidden
and leave the width budget. The bar re-evaluates on every ``location_changed``,
so adding a second chapter restores the segment at once. The Previous and Next
Chapter menu actions are unaffected.

Consequences
============

- Two project lists now exist. A change to project listing must consider both
  ``ProjectListPanel`` (Delete) and ``OpenProjectPicker`` (Open).
- A one-chapter project has no breadcrumb route to its chapter's title; the
  heading is still edited from the card and the Go menu.
- Tests that exercised chapter elision now build two-chapter projects.

Related
=======

- Amends :ref:`adr_0021_project_list_model_and_proxy` (D3 and D5, Open only)
  and :ref:`adr_0029_chrome_dock_dialogs` (the breadcrumb).
- :ref:`adr_0026_visual_system`.
