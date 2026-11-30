.. _adr_0019_dialog_list_proxy_models:

==========================================================
ADR 0019: Back dialog lists with models and a filter proxy
==========================================================

:Status: Accepted
:Date: 2026-11-29

Context
=======

Trello card 127 asks for filter-as-you-type and column sorting in the
dialog lists, starting with the Remembered Annotations dialog. Card 127
also absorbed audit finding B2 (log viewer), so the Log Viewer is in scope.

Today the dialog lists are item-based widgets with no filtering:

- ``RememberedAnnotationsDialog`` uses a ``QTableWidget`` with five columns
  (Token, POS, Summary, Root, Modern English). ``_reload_entries`` rebuilds
  every ``QTableWidgetItem`` and stores the database id in
  ``item.setData(1, entry.id)``. ``_selected_entry`` reads that id back from
  ``currentRow()``. Row indexes and the id are the only link between the view
  and the data. The dialog is a fixed 760 x 420.
- ``LogViewerDialog`` already has a model/view split
  (``LogTableModel(QAbstractTableModel)`` and a ``QTableView``), but filtering
  is hand-rolled: ``_apply_filters`` resets the model and re-walks every log
  on each keystroke. ``LEVEL_MAP`` hand-writes the five standard level
  numbers. Export (``on_export_clicked``) reads view rows and calls
  ``model.get_log_at(row)``.
- ``AnnotationPresetManagementDialog``, ``BackupsView``, ``OpenProjectDialog``
  and ``RestoreDialog`` also use item widgets. Presets mix editing with
  listing, so their conversion carries more risk.

Facts that shape the design:

- ``oeapp.models`` contains only ORM classes, and its ``__init__`` re-exports
  every one of them. Importing it already loads ``PySide6.QtCore``,
  ``QtGui`` and ``QtSvg`` (through ``oeapp.utils``) but not ``QtWidgets``.
  Alembic's ``env.py`` imports individual ORM modules from it. The only
  existing Qt table model, ``TokenTableModel``, lives in ``oeapp.ui``.
- The stored log timestamps already have microsecond resolution (structlog
  ``TimeStamper(fmt="iso")`` writes ``2026-11-29T19:52:53.327359Z``). Only
  the Log Viewer's display format truncates them to whole seconds
  (``%Y-%m-%d %H:%M:%S``), so lines from the same second look identical and
  a sort on the displayed string cannot tell them apart. The exported text
  already carries the raw microsecond string. ``add_logs`` already trims the stored list to ``_max_lines``
  (1000), and the initial load already keeps only the last 1000.
- The repo already has an Old English collation:
  ``GlossaryService.sort_key`` (``oeapp.services.glossary``).
- ``normalize_old_english`` (``oeapp.utils``) lowercases, strips combining
  marks (``ġ`` becomes ``g``, macrons are dropped), maps ``ð`` to ``þ``,
  removes internal hyphens, and keeps ``æ`` and ``þ``.
- ``requires-python`` is ``>=3.13``, so ``logging.getLevelNamesMapping`` is
  available.
- The users are students on small macOS screens. ``ScreenFit`` exists for
  sizing dialogs from the available geometry.
- ``tests/test_log_viewer.py`` imports ``LogTableModel`` from the dialog
  module and calls ``set_filter_level`` / ``set_filter_text``, and
  ``tests/test_runtime_session_freeze.py`` pins how many times
  ``get_runtime_session`` is called per method of
  ``RememberedAnnotationsDialog``. There is no dialog test for Remembered
  Annotations yet.

Decision
========

D1 — Scope and order
--------------------

This ADR converts two dialogs: Remembered Annotations (the card's done
condition) and Log Viewer (the merged audit finding). The other dialogs get
one follow-up card each, and the pattern below is the template. Presets are
last because they combine listing and editing.

D2 — Remembered Annotations gets a table model
----------------------------------------------

A new ``RememberedAnnotationTableModel(QAbstractTableModel)`` holds
lightweight row snapshots (``id`` plus the five display strings), not ORM
instances: the dialog reads through ``get_runtime_session()`` on each
action, and a snapshot does not depend on which session is current.

The model returns the entry id through ``Qt.ItemDataRole.UserRole`` and
offers ``reload(entries)`` (one ``beginResetModel`` / ``endResetModel``
pair). The ``item.setData(1, id)`` hack goes away.

The Summary string is built from ``format_pos`` / ``format_gender`` /
``format_context`` (``AnnotationTextualMixin``). It moves out of the dialog
into a ``summary`` property on ``RememberedAnnotation``, so the row builder
and any future consumer share it.

D2a — Qt models live in ``oeapp.models.qt`` (ruled)
---------------------------------------------------

AGENTS.md says Qt model-like subclasses go in ``oeapp.models``. The
maintainer ruled: put them in a submodule ``oeapp.models.qt`` and do **not**
import it from ``oeapp.models.__init__``. The submodule holds
``RememberedAnnotationTableModel``, ``LogTableModel`` and ``LogFilterProxy``
(modules ``remembered_annotation_table_model.py`` and ``log_table_model.py``).
Callers import them by full path, for example
``from oeapp.models.qt.log_table_model import LogTableModel``.

Why ``oeapp.models.__init__`` does not import it:

- ``oeapp.models`` is the ORM namespace. Its ``__init__`` re-exports ORM
  classes so SQLAlchemy mappers register on ``Base`` and Alembic can see
  them. The Qt classes are view adapters, not mapped classes, and do not
  belong in that registry.
- The Qt models import ORM classes (``RememberedAnnotation``), so importing
  them from ``oeapp.models.__init__`` would make a circular import.
- It keeps ``import oeapp.models`` as small as it is. This is *not* about
  avoiding PySide6: that is already loaded through ``oeapp.utils``, and the
  new models need only ``QtCore``.

A comment stating this reason is placed in both ``oeapp/models/__init__.py``
and ``oeapp/models/qt/__init__.py``. ``TokenTableModel`` stays in
``oeapp.ui`` in this change. ``LogTableModel`` moves out of
``oeapp/ui/dialogs/log_viewer.py``: ``log_viewer.py`` and
``tests/test_log_viewer.py`` update their imports, and no re-export is left
behind.

D3 — A stock proxy, filtered on fixed strings
---------------------------------------------

The dialog puts a ``QSortFilterProxyModel`` between the model and a
``QTableView``. No proxy subclass for this dialog.

- ``setFilterKeyColumn(-1)`` matches against all columns.
- ``setFilterCaseSensitivity(CaseInsensitive)``.
- A ``QLineEdit`` with a clear button feeds ``setFilterFixedString``. Fixed
  string, not regex, so a user typing ``(`` or ``*`` gets no error.
- Sorting uses a ``SortRole`` that returns the Old English collation key
  (``Glossary.sort_key``) for the Token and Root columns and the plain text
  for the others. The key is returned as a fixed-width string
  (``"".join(f"{n:07d}" for n in key)``), not as the tuple: a stock proxy
  cannot order Python tuples (probed: ``c, a, b`` came back as ``b, a, c``).
  A scalar role keeps the proxy stock. ``setSortRole`` selects it. Qt's stock default
  is neither case-insensitive nor locale-aware, and platform collation would
  not place ``þ``, ``ð`` and ``æ`` as readers of Old English expect, so
  ``setSortLocaleAware`` is not used.
- ``setSortingEnabled(True)`` with an initial sort on Token ascending.

``_selected_entry`` and ``_delete_selected`` go through
``proxy.mapToSource``. Row numbers from the view are no longer model rows
once the proxy filters or sorts. This is the main regression risk and gets a
dedicated test, together with a test that an edit made while the filter is
active still reloads into the filtered view.

D4 — Old English folding in the filter (ruled)
----------------------------------------------

Students will type ``giefu`` and expect to find ``ġiefu``. Project search
folds text with ``normalize_old_english``. The maintainer ruled that the
filter folds the same way.

The model answers a custom ``FilterRole`` with the folded text of
the requested column only (not a concatenation of the row, which would
allow matches that span column boundaries). The proxy sets
``setFilterRole`` to it with ``filterKeyColumn == -1``, so it tests each
column in turn. The dialog folds the typed query once, with the same
function, and passes the result to ``setFilterFixedString``. The proxy does
not fold the query itself.

Folding drops macrons, so ``gōd`` and ``god`` match each other. That
differs from the Remembered Annotations help, where length marks count for
lookup, and the help states that the filter is looser than the lookup.

D5 — Empty states
-----------------

The dialog has an "empty" label for an empty scope. With a filter there is a
second empty state. The label text depends on which applies: "No remembered
annotations in this scope." when the model has no rows, "No entries match the
filter." when the proxy has none. The table is hidden only in the first case,
so the filter box stays usable.

The label is updated from the proxy's ``modelReset``, ``rowsInserted`` and
``rowsRemoved`` signals, so clearing the filter restores the table without
an explicit refresh. After ``reload`` the selection is lost, as it is today;
restoring it is a non-goal of this ADR.

D6 — Log Viewer: proxy for level and text, standard level map
-------------------------------------------------------------

``LogTableModel`` keeps all loaded logs and stops filtering itself. A
``QSortFilterProxyModel`` subclass overrides ``filterAcceptsRow`` for the
level threshold (a minimum level cannot be expressed as a string match) and
the message text. ``set_filter_text`` and ``set_filter_level`` move to the
proxy. ``on_filter_changed`` sets both values and calls ``invalidateFilter``
once, not once per setter.

``LEVEL_MAP`` is replaced by ``logging.getLevelNamesMapping()``. That mapping
also holds ``WARN``, ``FATAL`` and ``NOTSET``, which the old table did not;
unknown level strings in log lines still resolve to ``0`` as today. The
level combo box keeps its five hard-coded entries.

File loading and tail polling (``load_initial_logs``, ``update_logs``) stay.
The audit question "replace polling with a logging handler?" is answered no:
the tail also shows entries written by earlier runs and by other processes,
which an in-process handler cannot see.

Behaviours the current filter loop provides, and how they are kept:

- **Microsecond timestamps.** The Timestamp column displays microseconds
  (``%Y-%m-%d %H:%M:%S.%f``) in both UTC and local-time modes, through one
  format constant on ``LogTableModel``. Nothing changes in what is written to
  the log file, which already has them. The column is a little wider, so the
  column width is checked at 1280 x 720 (D9).
- **Newest first.** The proxy overrides ``lessThan`` for the Timestamp
  column. It compares a ``SortRole`` that returns the timestamp as an
  integer (microseconds since the epoch in UTC; naive values are read as UTC;
  an unparseable or missing timestamp is ``-1``), not the formatted string
  and not a ``datetime`` (a stock proxy cannot order timezone-aware
  ``datetime`` roles, and naive and aware values cannot be compared). It
  falls back to the source row number when two timestamps are equal. Switching to local-time display cannot reorder rows,
  and entries that share a microsecond keep their true order. Default sort:
  Timestamp descending.
- **Line cap.** Trimming already exists in ``add_logs``. The change is that
  trimming the oldest rows emits ``beginRemoveRows`` instead of a reset.
- **Live tail.** ``add_logs`` appends with ``beginInsertRows``, one call per
  poll batch, so selection and scroll position survive the 2-second poll.
  At 1000 rows the per-insert re-sort cost is negligible.
- **Export.** ``on_export_clicked`` reads view rows. It must map selected
  rows through ``proxy.mapToSource`` and, for "export all", iterate the proxy
  (visible rows in display order) and map each. ``get_log_at`` keeps taking a
  source row. A test exports with a filter active and checks the lines.

D7 — No shared base class yet
-----------------------------

Two dialogs share a few lines of wiring (line edit to
``setFilterFixedString``, sort setup). That does not justify a shared
widget. Extract one when the third dialog converts and the real overlap is
visible.

D8 — Help
---------

``remembered-annotations.md`` documents the filter box, sortable columns,
and that the filter ignores macrons. Help pages are built into HTML and the
QCH package from the markdown, so the help assets are regenerated as part
of the change. There is no log viewer help topic today; the log viewer gets
one sentence in ``troubleshooting.md`` describing level and text filtering.

D9 — Keyboard, focus and small screens
--------------------------------------

- The filter box is first in the tab order, has initial focus, and an
  accessible name. Esc in the box clears the text when it is not empty, and
  closes the dialog only when it is empty, so Esc does not discard a filter
  and the dialog together.
- Filter text is not remembered between openings.
- The filter row adds about 30 px of height. The fixed 760 x 420 size is
  replaced by a size clamped through ``ScreenFit``, and the dialog is checked
  at 1280 x 720.

Consequences
============

- Remembered Annotations filters as you type and sorts by any column. Logic
  that selected rows by index becomes id-based and is easier to test.
- The Log Viewer loses the full reset-and-rewalk on every keystroke. Level
  names come from the standard library.
- Tests that change with this work: ``tests/test_log_viewer.py`` (imports,
  ``set_filter_*``, row counts and ordering read from the model, and
  ``_display_local_time``; the UTC display assertion still passes as a
  substring, and a new test pins the microsecond part);
  ``tests/test_runtime_session_freeze.py`` (the
  per-method ``get_runtime_session`` counts for the Remembered Annotations
  dialog, which refactoring ``_create_new``, ``_reload_entries`` and
  ``_selected_entry`` will touch). New tests cover filtering, sorting,
  selection through the proxy, empty states, and export with a filter.
- A proxy adds one indirection. Any new code reading a view index must map it
  to the source.
- Item-based dialogs remain until their follow-up cards, so the codebase is
  mixed in the meantime.
- Qt models in ``oeapp.models.qt``, not re-exported from ``oeapp.models``,
  is a small departure from the AGENTS.md wording ("in ``oeapp.models``").
  AGENTS.md is updated in the implementation to name the submodule.
- Behaviour not verified by running Qt: stable-sort ties, ``FilterRole`` per
  column with ``filterKeyColumn == -1``, and sort-indicator state after
  ``reload``. The implementation plan starts with a short PySide6 script that
  checks each.

Alternatives considered
=======================

Keep ``QTableWidget`` and hide rows by hand
    Smallest diff, but it keeps the row-index bookkeeping and gives sorting
    only through item comparison. Rejected; this is the thing the card wants
    gone.

``QStandardItemModel`` instead of a custom table model
    Less code than a ``QAbstractTableModel``, but it brings back per-cell
    item objects and the ``setData`` id hack. A table model over row
    snapshots is about the same size and clearer. Rejected.

Regex filtering
    Lets users type patterns, but invalid patterns need error handling and
    students do not need it. Rejected.

Platform locale-aware sorting
    Cheap, but it does not know Old English letters, and the repo already has
    a collation. Rejected for D3.

Do all dialogs in one change
    Presets, backups, open-project and restore each have their own selection
    and editing logic. One change would be large and hard to review.
    Rejected in favour of one card per dialog.

A shared filtered-table widget now
    See D7. Rejected until a third user exists.

Related
=======

- Trello card 127 (and merged audit finding B2)
- :ref:`adr_0020_qlockfile_single_instance`
