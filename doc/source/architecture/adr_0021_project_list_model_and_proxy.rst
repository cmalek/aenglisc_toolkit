.. _adr_0021_project_list_model_and_proxy:

==========================================================
ADR 0021: Back the project lists with a model and a proxy
==========================================================

:Status: Accepted
:Date: 2026-11-29
:Amended: 2026-12-11 by :ref:`adr_0032_open_dialog_and_breadcrumb_amendments` (Open Project uses its own picker)

Context
=======

Trello card 179 asks the Open Project dialog to filter and sort through a
``QSortFilterProxyModel`` instead of hiding rows by hand. ADR 0019 (D1) set the
pattern and said each remaining item-widget dialog gets one follow-up card.
ADR 0019 has shipped: ``RememberedAnnotationsDialog`` uses
``RememberedAnnotationTableModel`` and a stock proxy, and the models live in
``oeapp.models.qt``.

How the project lists work today:

- ``OpenProjectDialog`` builds a ``QTableWidget`` (Project Name, Last Modified,
  Created). ``load_projects_into_table`` (``oeapp/ui/dialogs/utils.py``) calls
  ``Project.list``, sorts by ``updated_at`` newest first in Python, and writes
  one ``QTableWidgetItem`` per cell. The project id rides on the name item's
  ``UserRole``. Date columns use ``DateTimeTableWidgetItem`` so they sort by
  value, not by text.
- ``filter_projects_table`` runs on every keystroke. It lowercases the query
  and calls ``setRowHidden`` on each row whose name does not contain it. It
  looks at the name column only, and does not fold Old English letters.
- ``DeleteProjectDialog`` repeats the same table and search-box setup (about
  33 lines, plus about 24 lines of helper methods) and calls both helpers.
  Those two dialogs are the only callers of ``load_projects_into_table`` and
  ``filter_projects_table``. ``DateTimeTableWidgetItem`` is also used by
  ``BackupsView`` and ``RestoreDialog`` (cards 180 and 181), so it must stay
  in ``utils.py``. No card covers the Delete dialog (cards 179 to 182 are
  Open, Backups, Restore and Presets).
- Both dialogs read the selection as ``currentRow()`` and then
  ``item(row, 0)``. Nothing outside the two dialogs touches their internals:
  ``main_window.py`` and ``menus.py`` only call ``execute()``.

Defects in the current code, each reproduced by running it:

- **A hidden row stays the current row.** With an offscreen ``QApplication``
  and a three-row ``QTableWidget``, ``setCurrentCell(0, 0)`` followed by
  ``setRowHidden(0, True)`` leaves ``currentRow() == 0`` and the item still
  reads "Alpha". So in the Open dialog a user can type a filter that hides
  the selected project, press OK, and open a project that is not on screen.
  In the Delete dialog the delete buttons stay enabled and the confirmation
  names a project the user cannot see.
- **The accepted project is opened twice.** ``button_box.accepted`` is wired
  to ``open_project``, which ends with ``dialog.accept()``. ``execute()`` then
  sees ``dialog.exec()`` return true and calls ``open_project()`` again. With
  a mocked ``Project`` and a real ``QDialog.exec`` that clicked OK,
  ``load_project`` and ``show_message`` were each called twice.
- **OK with nothing selected does nothing and says nothing.**
- **An empty list pops a modal.** ``load_projects_into_table`` shows a "No
  Projects" message box from inside ``build()``, before the dialog is on
  screen.

Qt behaviour, probed with a stock ``QSortFilterProxyModel`` over a
``QAbstractTableModel`` and a ``QTableView`` in ``SingleSelection`` +
``SelectRows`` (the setup this ADR uses):

- **A filter that removes the selected row does not clear the selection.** If
  any row survives, Qt moves the current index and the selection to a
  neighbouring visible row (the view keeps one item selected in single
  selection mode). Only when the filter hides every row does the current index
  become invalid. Clearing the filter afterwards does not restore the old
  selection. ``reload`` (a model reset) leaves the current index invalid and
  emits no ``currentChanged``.
- **"Current" and "selected" differ.** Tabbing into the table gives a valid
  current index with no selected row. Ctrl+click on the selected row
  deselects it, leaves the current index valid, and emits ``selectionChanged``
  but not ``currentChanged``. The old ``currentRow()`` code has the same flaw.
  ``selectionModel().selectedRows()`` is the reliable answer.
- **Esc must be handled above both children.** An event filter on the filter
  box clears the text when the box has focus, but when focus is in the table
  Esc closes the dialog and discards the filter with it. A ``keyPressEvent``
  override on a parent widget of both works from either focus.
- **Sorting.** An integer ``SortRole`` sorted descending keeps source order
  for ties on a fresh sort. After two filter-then-clear cycles, tied rows may
  reorder. The proxy's sort column, order and header indicator survive a
  ``reload``. ``setFilterKeyColumn(0)`` with a custom ``setFilterRole`` works
  and does not see text in other columns.
- **Enter.** With OK disabled, Enter in the filter box does nothing.

Other facts:

- ``Project.created_at`` and ``updated_at`` are naive datetimes holding UTC.
  The dialogs print them as-is with ``%b %d, %Y %I:%M %p``, so the times shown
  are UTC and unlabeled. This ADR keeps the display unchanged.
- ``normalize_old_english`` lowercases, strips leading and trailing
  whitespace, removes diacritics, maps ``ð`` to ``þ``, keeps ``æ`` and ``þ``,
  and removes a hyphen or dash that has a non-space character on both sides.
- ``ScreenFit.bound_minimum(QSize)`` caps a minimum size at the full usable
  screen area (not at 90%). ``default_geometry`` is the 90% cap that
  ``RememberedAnnotationsDialog`` uses from ``showEvent``. The Open and Delete
  dialogs use a fixed minimum of 600 x 500 on a plain, unsubclassed
  ``QDialog``.
- ``tests/test_runtime_session_freeze.py`` is keyed by file path and requires
  the found set to equal the allowlist exactly. A stale file key fails, and
  files with no lookups are not scanned.
- The existing dialog tests only assert ``search_box.text()`` after typing and
  a row count, so nothing pins filtering today.
- The model changes nothing in the database, so there is no schema change and
  no Alembic migration.
- The users are students on small macOS screens.

Decision
========

D1 — Scope: Open and Delete convert together
--------------------------------------------

Convert ``OpenProjectDialog`` and ``DeleteProjectDialog`` in one change and
delete ``load_projects_into_table`` and ``filter_projects_table`` from
``utils.py``. The card's done condition ("``filter_projects_table`` is gone")
cannot be met while Delete still calls it, and the hidden-row defect is worse
in Delete, which deletes data. Converting Delete adds no new model: it uses
the same one. Backups, Restore and Presets keep their own cards.

This is wider than card 179 as written. The maintainer rules on it (see
Maintainer rulings).

D2 — ``ProjectTableModel`` in ``oeapp.models.qt``
-------------------------------------------------

A new ``ProjectTableModel(QAbstractTableModel)`` in
``oeapp/models/qt/project_table_model.py``, following ADR 0019 D2 and D2a. It
holds frozen ``ProjectRow`` snapshots (``id``, ``name``, ``updated_at``,
``created_at``), not ORM instances, so the view never touches a session.

- Columns: Project Name, Last Modified, Created.
- ``DisplayRole``: the name, and the two dates formatted with one format
  constant on the model (same format as today).
- ``ENTRY_ID_ROLE`` (``UserRole``): the project id.
- ``FILTER_ROLE``: ``normalize_old_english`` of the name. Other columns do not
  use it (the proxy filters column 0 only).
- ``SORT_ROLE``: the name for column 0 (the proxy compares it
  case-insensitively); for the date columns an integer, microseconds since the
  epoch in UTC, with naive values read as UTC. Not a ``datetime``: a stock
  proxy cannot order ``datetime`` roles reliably (ADR 0019 D6).
- ``reload(projects)`` builds rows and resets the model once.
  ``row_id(source_row)`` returns the id or ``None``.

Ties (equal timestamps, or names equal ignoring case) keep source order on a
fresh sort and may reorder after filtering. That is accepted; tests do not
assert tie order after a filter. ``DateTimeTableWidgetItem`` stays in
``utils.py`` for cards 180 and 181.

D3 — ``ProjectListPanel``, one widget for both dialogs
------------------------------------------------------

ADR 0019 D7 said to extract a shared widget when the third dialog converts and
the overlap is visible. Open and Delete build the same search box and table,
so they share one ``ProjectListPanel(QWidget)`` in
``oeapp/ui/dialogs/project_list_panel.py``. It is project-specific by design.
``RememberedAnnotationsDialog`` keeps its own copy of the filter box, label
and proxy wiring: its columns, roles, folding and actions differ, and moving
it would widen this change. A generic filtered-table widget for Backups,
Restore and Presets is deferred until those cards show what they share.

The panel owns the filter ``QLineEdit`` (clear button, placeholder "Search
projects...", accessible name "Filter projects"), the empty-state label, the
``QTableView``, the ``ProjectTableModel`` and a stock proxy. The constructor
takes ``empty_text`` and ``select_first_match`` (D5). Public surface:

- ``reload()``: reads ``Project.list(session=get_runtime_session())`` and
  calls ``model.reload``. As in ``RememberedAnnotationsDialog``, a widget
  reads the runtime session itself; AGENTS.md prefers a service, and this ADR
  follows the shipped pattern rather than adding one for a single query.
- ``selected_project_id() -> int | None``: reads
  ``selectionModel().selectedRows()``, maps the first row with
  ``proxy.mapToSource``, and returns the row id. It never reads
  ``currentIndex()``.
- ``selection_changed``: a signal, emitted from the selection model's
  ``selectionChanged`` and explicitly after ``reload`` and after each filter
  change.
- ``focus_filter()``: gives the filter box focus.
- Test accessors: ``filter_edit``, ``proxy`` and ``table`` are plain
  attributes; ``visible_count()`` returns the proxy row count.

Table configuration kept from today: ``SelectRows``, ``SingleSelection``,
alternating row colours, no edit triggers, Project Name stretches and the two
date columns resize to contents. The vertical header is hidden, because its
row numbers mean nothing once the view is sorted or filtered.

On the dialogs: ``search_box``, ``project_table``, ``all_projects``,
``load_project_list``, ``_filter_projects`` and ``_on_selection_changed`` go
away; each dialog keeps a ``panel`` attribute. ``DeleteProjectDialog
.selected_project_id`` is set to ``None`` and never read, so it is removed
along with its test assertion.

D4 — Proxy configuration
------------------------

A stock ``QSortFilterProxyModel``, no subclass:

- ``setFilterKeyColumn(0)``. ADR 0019 D3 used ``-1`` because every Remembered
  Annotation column is searchable text. Here the other two columns are
  formatted dates, so searching them would make "Nov" or "2026" match every
  project, and today's filter looks at the name only.
- ``setFilterRole(FILTER_ROLE)``, case-insensitive, fixed string. The panel
  passes ``normalize_old_english(text) or ""`` to ``setFilterFixedString``, as
  in ADR 0019 D4, so ``giefu`` finds ``Ġiefu`` and ``gōd`` finds ``god``.
- ``setSortRole(SORT_ROLE)``, case-insensitive. No locale-aware sort, for the
  reason in ADR 0019 D3.
- ``setSortingEnabled(True)`` and an initial ``sortByColumn(1,
  DescendingOrder)``: Last Modified, newest first, as today. Any column header
  is clickable.

D5 — Selection, buttons and actions
-----------------------------------

Because Qt moves the selection to a neighbouring row when a filter removes the
selected one (Context), the panel sets the policy itself. Before each
``setFilterFixedString`` it records ``selected_project_id()``. After the
filter is applied:

- If that project is still visible, it stays selected.
- If it is not visible, or if there was no selection and Qt selected a
  neighbour of a hidden current row (after Tab-in, or after a Ctrl+click
  deselect), the panel clears the selection (``clearSelection()`` and an
  invalid current index) so the dialog never acts on a row the user did not
  choose.
- If the filter text is non-empty (text that is empty after stripping counts
  as empty), ``select_first_match`` is true, and no row is selected, the
  panel selects the first visible row. Open passes true, so typing a name and
  pressing Enter opens the top match. The choice is made once: if the user
  keeps typing or backspaces and the chosen row is still visible, it stays
  selected, so Enter opens the highlighted row, which may no longer be the top
  one. Delete passes false: it is destructive, so the user selects the row to
  delete explicitly.

The Open dialog's OK button and the Delete dialog's two delete buttons are
enabled only while ``selected_project_id()`` is not ``None``.

``OpenProjectDialog.open_project`` stays the accept handler. It resolves the
selected id with ``Project.get(id, session=get_runtime_session())``, warns
"Project not found" if it is gone, otherwise loads the project, sets the
window title, shows the message and calls ``dialog.accept()``. ``execute()``
becomes ``build()`` then ``dialog.exec()`` with no second call, which fixes
the double open.

``DeleteProjectDialog._get_selected_project`` uses ``selected_project_id()``.
The delete, export-and-delete and post-delete-dialog flows are unchanged. A
failed export or delete still leaves the dialog open with the list as it was;
that is existing behaviour and stays.

D6 — Empty states
-----------------

Two states, as in ADR 0019 D5, and no modal. The label sits above the table.
When the model has no rows it shows the panel's empty text (Open: "No projects
yet. Use New project to create one."; Delete: "No projects to delete."). When
the model has rows and the proxy shows none, it shows "No projects match the
filter." The table is hidden when the proxy shows nothing; the filter box
stays visible. If the table had focus when it was hidden, the panel moves
focus to the filter box. The state is recomputed explicitly after ``reload``
and after each filter change, as the shipped Remembered Annotations code does.

D7 — Sizing, focus and keyboard
-------------------------------

- The filter box is first in the tab order and has initial focus
  (``focus_filter()`` from the dialog's ``showEvent`` equivalent: the dialog
  calls it right after ``build()``).
- Esc: the panel overrides ``keyPressEvent``. If the key is Esc and the filter
  box has text, it clears the text and accepts the event. Otherwise it ignores
  the event so the ``QDialog`` rejects. This works from either child. It
  differs from ADR 0019 D9 only in that 0019 overrides on the dialog itself;
  these dialogs are not ``QDialog`` subclasses.
- Sizing: ``dialog.setMinimumSize(ScreenFit.for_widget(main_window)
  .bound_minimum(QSize(DIALOG_WIDTH, DIALOG_HEIGHT)))``. ``bound_minimum``
  caps at the full usable area, so it only changes anything on a screen with
  under about 500 px of usable height, and 1280 x 720 never triggers it. The
  test patches ``ScreenFit`` to a small area and asserts the minimum. Using
  ``default_geometry`` as ADR 0019 does would need a ``QDialog`` subclass;
  that is not worth it for a fixed-size list dialog.
- Filter text is not remembered between openings.

D8 — Help
---------

Add a short section to ``start-here.md`` on Open Project: the filter box
ignores case and macrons, columns sort when clicked, and the newest project is
first. Regenerate the help assets (``make help-assets``) as in ADR 0019 D8.

D9 — Tests and the session allowlist
------------------------------------

- New: ``tests/test_project_table_model.py`` (rows, roles, date sort value,
  reload) and ``tests/test_project_list_panel.py``: filter, folding, default
  order, header sort, selection through the proxy with the filter and sort
  active, the three filter-removal cases of D5 (still visible, hidden and
  cleared, first match selected), Tab-focus-in with no selected row, Ctrl+click
  deselect, both empty states, Esc with focus in the box and in the table.
- Rewritten: ``tests/test_open_project_dialog.py`` and
  ``tests/test_delete_project_dialog.py``. They assert real behaviour: the
  clicked project opens from a filtered and sorted view (``load_project``
  called exactly once, with that project), OK and the delete buttons are
  disabled with no selection, and Delete acts on the selected visible row.
- ``tests/test_runtime_session_freeze.py``: remove the whole
  ``oeapp/ui/dialogs/utils.py`` key, and add
  ``oeapp/ui/dialogs/project_list_panel.py`` with
  ``ProjectListPanel.reload: {get_runtime_session: 1}``. The entries for
  ``open_project.py`` and ``delete_project.py`` stay as they are, because each
  keeps its single lookup.
- The plan starts with a short PySide6 script that re-runs the probes in the
  Context (selection after a filter, ``selectedRows`` after Tab and Ctrl+click,
  Esc from both focuses) against the real panel, so the tests encode observed
  behaviour.

Non-goals
---------

- Double-click to open.
- Preselecting a row when the dialog opens (``select_first_match`` applies
  only after the user types a filter).
- Labeling or converting the stored UTC times.
- Moving ``RememberedAnnotationsDialog`` onto ``ProjectListPanel``, or fixing
  its own selection-after-filter behaviour (it uses ``currentIndex()``; it is
  not destructive there).
- Sorting project names with the Old English collation.
- Restoring selection after ``reload``.

Consequences
============

- The hidden-row open/delete defect and the double open go away, and the
  selection logic is id-based and testable.
- Behaviour changes users will see: OK and the delete buttons are disabled
  until a row is selected; the "No Projects" popup becomes an inline message;
  in Open, typing a filter selects the first match.
- The filter matches more in some cases (``Ġ``, macrons, ``ð``) and less in
  others, because ``normalize_old_english`` folds both sides:

  - A query with a leading or trailing hyphen or dash no longer matches
    (``old-`` against ``Old-English``, folded ``oldenglish``), where today's
    ``lower()`` substring does. The list shows "No projects match the filter."
    for one keystroke, until the next character.
  - A trailing space is stripped, so typing "old" and then a space cannot
    narrow to a word boundary, and a whitespace-only query shows everything.
  - ``æ`` is kept, so ``ae`` does not find ``Æ``.

  These are accepted. A maintainer who prefers today's exact match can choose
  the plain filter (ruling 3).
- ``load_projects_into_table`` and ``filter_projects_table`` are deleted. Two
  dialogs lose their duplicated setup, and one panel replaces it.
- A proxy adds an indirection. Any new code that reads a view index must map
  it to the source.
- The codebase has two copies of the filter-box and label wiring
  (Remembered Annotations and the panel) until a generic widget is justified.
- Item-based dialogs remain for Backups, Restore and Presets, so the codebase
  stays mixed until those cards ship.

Alternatives considered
=======================

Open only, keep the helpers for Delete
    Smallest diff, but the card's done condition fails, two table
    implementations stay side by side, and the hidden-row defect stays in the
    dialog that deletes data. Rejected.

Two copies of the table wiring, no panel
    Each dialog would build its own model, proxy, label and filter box. That
    repeats the duplication the card is removing. Rejected in favour of one
    panel (D3).

A generic filtered-table widget now, shared with Remembered Annotations
    The reviewable overlap is Open and Delete only; the other dialogs have
    different columns, roles and folding. Deferred (D3).

Leave Qt's neighbour re-selection alone
    Simplest, but in Delete it silently moves the selected row to another
    project while the delete buttons stay enabled. Rejected (D5).

Filter on all columns (``setFilterKeyColumn(-1)``)
    Matches ADR 0019 D3, but date text would match nearly every project.
    Rejected (D4).

Filter without Old English folding
    Matches today exactly and avoids the hyphen edge, but differs from project
    search and from ADR 0019 D4. Rejected unless the maintainer prefers it.

``QStandardItemModel``
    Rejected in ADR 0019: it brings back per-cell items and the ``setData`` id
    hack.

Maintainer rulings
==================

Settled in review on 2026-11-29. All four recommendations were accepted:

1. D1: the Delete dialog converts in this change.
2. D3: ``ProjectListPanel`` is extracted and shared by Open and Delete.
3. D4: the filter folds Old English letters.
4. D5: Open selects the first match while typing; Delete does not.

Related
=======

- :ref:`adr_0019_dialog_list_proxy_models`
- Trello cards 179, 127, 180, 181, 182
