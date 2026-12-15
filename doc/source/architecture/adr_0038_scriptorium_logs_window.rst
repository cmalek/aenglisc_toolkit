.. _adr_0038_scriptorium_logs_window:

===========================================================
ADR 0038: Scriptorium Application Logs window
===========================================================

:Status: Accepted
:Date: 2026-12-15

Context
=======

The Application Logs window (``oeapp/ui/dialogs/log_viewer.py``,
``LogViewerDialog``) is one of the dialogs the Scriptorium redesign (ADRs 0026 to
0030, 0032 to 0035) has not reached. Today it is a plain ``QDialog`` with a
``QComboBox`` level filter, two checkable ``QPushButton`` toggles ("Live: ON",
"Local Time: OFF"), an "Export..." button, and a ``QTableView`` with alternating
rows, a sortable header and three columns (Timestamp, Level, Message). The
canvas artboards ``Logs`` and ``LogsLight`` (read directly) specify the new look:
a toolbar, a four-column table (Timestamp, Level, Message, Logger) with a Level
badge and a rich, wrapping Message cell, and a status bar.

Facts that constrain the decision (checked in the code and in the user's real log
file, not taken from the brief):

- **The records are already structured.** ``configure_logging``
  (``oeapp/services/logs.py``) writes one JSON object per line through
  ``structlog`` (``event``, ``level``, ``logger``, ``timestamp`` and any bound
  keys). ``LogViewerDialog`` parses each line with ``json.loads`` and hands the
  dict to ``LogTableModel``; ``LogTableModel.format_message`` is the only place
  that flattens it into ``event key=value ...`` text. Nothing needs to be parsed
  back out of a formatted string, so values with spaces (``project_name=The
  Institutes of Polity (2)``) are not a problem.
- **Not every record is structlog-shaped.** In the author's log (111,436 lines),
  24 records carry only ``event``: no ``level``, no ``logger``, no ``timestamp``.
  20 are **Alembic's own** records (``Context impl SQLiteImpl.``, ``Will assume
  non-transactional DDL.``, ``Running upgrade ...``), 4 are ``Cannot find theme
  '...json'.`` from a theming package the app no longer uses. Alembic writes them
  through stdlib ``logging``; ``configure_logging`` sets no ``foreign_pre_chain``
  on its ``ProcessorFormatter``, so they are never enriched. Today the proxy ranks
  an empty level ``0``, so they are hidden by the default INFO filter, and they
  sort as oldest.
- **Our own code still uses stdlib ``logging`` in three modules**
  (``oeapp/commands/abstract.py``, ``oeapp/db.py``, ``oeapp/ui/edit_mode_guard.py``;
  seven call sites, positional ``%s`` style) plus two historical Alembic revision
  scripts (``merge_hyphenated_words.py``, ``7cd945e38aff_...py``). The other 17
  modules that log use ``oeapp.services.logs.get_logger`` (structlog). The stdlib
  call sites emit plain-message records. ``db.py`` passes ``extra={...}``, which
  the file's ``JSONRenderer`` pipeline drops, so those fields never reach the log.
- **The app bundles no monospace font.** ``application.FONTS`` lists Junicode and
  two Inter weights; nothing uses ``QFontDatabase.FixedFont``. The brief's "the
  bundled monospace font" does not exist (ADR 0034 reached the same conclusion
  for its Summary column).
- **The OE face is Junicode** (``theming.OE_FAMILY``), not Gentium. The mockups
  load Gentium and JetBrains Mono from Google Fonts; neither is the app's font.
  The Logs mockup uses Inter and a monospace face only, so Junicode is needed
  only as a glyph fallback for Old English characters in log text
  (``text=þe``, project names, the ``Ænglisc Toolkit`` data path).
- **Row height of a ``QTableView`` comes from the vertical header's section
  size**, not from a delegate's ``sizeHint``, unless the vertical header uses
  ``ResizeToContents`` (which calls ``sizeHint`` for each row, and is what the
  window uses today). ADR 0034 recorded this; wrapped rows need ``ResizeToContents``
  or explicit ``setRowHeight`` calls, and need re-measuring when a column width
  changes.
- **ADR 0026 rules apply:** no font rules in QSS, fonts set in code before
  ``set_style_property``; no new ``setStyleSheet``; no new ``Palette`` role unless
  needed; dialog-scoped selectors ``QDialog#<object_name> <Widget>`` (ADR 0033).
  The palette already has every role the mockup uses: ``toolbar`` (panel),
  ``divider``, ``chip``, ``row_hover``, ``muted``, ``faint``, ``text_primary``,
  ``text_secondary``, ``accent``, ``on_accent``, ``danger``, ``positive`` (the
  status-bar teal ``#6cc4b8`` dark, ``#2f9488`` light) and ``input_border``.
- **No switch widget exists** in ``oeapp/ui``; ``variant="sort"`` menu buttons exist
  (ADR 0032); ``ScreenFit.default_geometry`` sizes dialogs to the screen (the
  audience uses small screens, so 1280 by 720 must fit).
- The dialog is opened by ``menus.py`` (``LogViewerDialog(self.main_window)``,
  non-modal). ``tests/test_log_viewer.py`` pins current behaviour (see D10).
- The mockup's message cell is a flex-wrap row: the event name and every
  ``key=value`` pair are siblings, so **pairs continue on the event name's line**
  and wrap from there. The mockup header reads ``Timestamp (UTC) ▾``.
- **Multi-line values are mostly not exceptions.** In the author's log, 3 of
  111,436 records have an ``exception`` field; 22,444 have a multi-line
  ``text_oe`` and 19,334 a multi-line ``text_modern`` (the translator's own text
  bound to the record). A traceback's first line is always ``Traceback (most
  recent call last):``; the useful line is the last (``OSError: [Errno 30] ...``).
- No SQLAlchemy model changes, so no Alembic migration.

Decision
========

D1 — Same class and entry point; new object name and size
-----------------------------------------------------------

``LogViewerDialog(parent)`` keeps its name, constructor and non-modal behaviour,
so ``menus.py`` does not change. It gets the object name ``logs_dialog`` and every
new QSS rule is written ``QDialog#logs_dialog <Widget>``. Default size comes from
``ScreenFit.for_widget(self).default_geometry(920, 620)``; the dialog stays
resizable.

D2 — A ``LogEntry`` data model built once, in ``oeapp.models``
----------------------------------------------------------------

A frozen ``LogEntry`` dataclass in ``oeapp/models/log_entry.py`` (project rule 1)
holds one record. ``LogEntry.from_record(dict, serial)`` builds it; ``serial`` is a
per-model monotonically increasing integer used as a cache key (D7). Fields:

- ``raw_timestamp`` (``str``, as written) and ``timestamp`` (``datetime | None``,
  parsed; a naive value is read as UTC; ``None`` when missing or unparseable, in
  which case the raw text is shown, as today);
- ``level`` (``str | None``): the normalised lower-case name. ``warn`` maps to
  ``warning``, ``exception`` to ``error``; a missing, empty or unknown name
  (``notset`` included) is ``None``. ``level_text`` is the upper-case display text
  (``"ERROR"``) or ``"—"`` for ``None``;
- ``event`` (``str``) and ``logger`` (``str | None``);
- ``fields`` (``tuple[tuple[str, str], ...]``): every key except ``event``,
  ``level``, ``timestamp`` and ``logger``, in the order the dict gives them;
  values are ``str()``-ed (a list, dict or ``None`` becomes its ``str``);
- ``export_pairs`` (``tuple[tuple[str, str], ...]``): every key except ``event``,
  ``level`` and ``timestamp``, **including** ``logger``, in dict order. This is
  what today's ``format_message`` emits.

**Order is the file's order.** ``JSONRenderer`` writes sorted keys, so in real
files ``fields`` and ``export_pairs`` are alphabetical and ``logger=`` sits
between ``event`` and the other keys in the Export text (for example
``backup.success backup_path=... logger=oeapp.services.backup``). The Export and
copy text keeps exactly that, so **Export is byte-for-byte unchanged**; the
window's Message column omits ``logger`` because it has its own column. A
user-bound field literally named ``logger`` is shadowed in the window (it is the
Logger) but still present in the Export text.

**Detail fields.** A field whose key is ``exception`` or ``stack`` and whose
value contains a newline is a *detail*: it is kept out of ``fields`` and held in
``details`` (``tuple[tuple[str, str], ...]``, key and full text). All other
multi-line values (``text_oe``, ``text_modern``) are ordinary fields and follow
D7's rules. ``export_pairs`` still carries the full text, so Export is unchanged.
``LogEntry.summarise(text: str) -> str`` returns the first non-empty line, `` … ``
and the last non-empty line (just that line when there is only one). ``search_text``
includes each detail's full text, so a search for ``OSError`` finds the row.
``display_text`` shows ``exception=<summary>`` for a detail.

``LogEntry`` also provides:

- ``export_line()``: ``[<raw_timestamp>] <LEVEL:8> <event> <k=v ...>`` using
  ``export_pairs`` and the **raw** level text as written, upper-cased (``warn``
  exports as ``WARN``); a record with no level has eight spaces. This is what
  today's code writes, so Export stays byte-for-byte unchanged even for levels the
  window normalises or does not recognise. The one deliberate difference is a
  JSON ``null`` ``event`` or ``timestamp``, which exports as empty text rather
  than ``None`` (legacy-shaped records are byte-for-byte unchanged). The
  clipboard and Export use this one formatter. ``LogViewerDialog._write_log_line``
  calls it and ``LogTableModel.format_message`` is removed.
- ``search_text``: the lower-cased haystack, built once: the event, each
  ``key=value`` of ``fields`` as displayed, and the logger.
- ``display_text``: ``event`` plus ``fields`` joined by spaces, for the Message
  ``DisplayRole`` (accessibility and tests; keeps ``status=500`` present).

``LogTableModel`` stores ``LogEntry`` objects instead of dicts (cap 1000;
``set_logs`` / ``add_logs`` keep their shape and now also accept dicts, building
entries internally, so callers that pass dicts keep working). ``get_log_at``
returns ``LogEntry | None`` (``None`` out of range; the test that pins ``{}`` is
updated). Columns are Timestamp, Level, Message, Logger. ``data()`` serves
``DisplayRole`` (Level stays ``"ERROR"`` etc.) and ``ENTRY_ROLE``, which returns the
entry for the delegate. ``SORT_ROLE`` and ``_timestamp_micros`` are removed (D4).
A naive timestamp displayed in Local time mode is converted from UTC, a deliberate
correction of today's ``astimezone()`` call, which treats a naive value as local.

Bare records (stdlib, no level, logger or timestamp) and unknown levels have
``level is None``. The delegate paints a neutral ``—`` badge, an empty Logger
cell and, when there is no timestamp at all, an empty Timestamp cell.

D3 — Convert our own stdlib logging; enrich the dependencies' records
----------------------------------------------------------------------

Two changes, so every record carries level, logger and time.

1. **Own code moves to structlog.** ``commands/abstract.py``, ``db.py`` and
   ``ui/edit_mode_guard.py`` replace ``logging.getLogger(__name__)`` with
   ``get_logger(__name__)``; ``db.py`` and ``commands/abstract.py`` call
   ``structlog.get_logger(__name__)`` directly, because importing
   ``oeapp.services.logs`` from them is circular. Each call becomes an event name plus bound fields in
   the style the rest of the app uses (``logger.warning("db.pragma.failed",
   pragma=name)``), not a formatted string: the window shows fields as
   ``key=value`` and Filter matches them. ``exception`` calls keep their
   traceback (``logger.exception``). Everything under ``oeapp/models/alembic/`` (``env.py`` and the two historical revision scripts)
   is **left as it is**: they are shipped, immutable history, and rewriting a
   revision's body buys nothing the pre-chain below does not give. A guard, recorded as a rule in ``AGENTS.md`` ("Logging"), keeps new code from
   reintroducing it: ``tests/test_no_stdlib_logging.py`` walks ``oeapp/`` with
   ``ast`` and fails on any stdlib ``getLogger`` outside ``services/logs.py`` and
   ``models/alembic/``.
2. **Dependencies' records get a ``foreign_pre_chain``.** ``configure_logging``
   gives both ``ProcessorFormatter`` instances ``foreign_pre_chain=processors``:
   the **whole** shared list it already builds (``add_log_level``,
   ``add_logger_name``, ``TimeStamper(fmt="iso")``, ``StackInfoRenderer``,
   ``format_exc_info``), not a subset. With only the first three,
   ``logging.exception()`` from a stdlib caller writes ``exc_info`` as a list
   containing a ``<traceback object at 0x...>`` repr; with all five it writes a
   readable ``exception`` string. This is what enriches Alembic, SQLAlchemy and
   any other library using stdlib ``logging``. Records created by structlog are
   unaffected (the pre-chain is not run for them). The console formatter
   (``AENGLISC_TOOLKIT_DEBUG``) also gains levels, logger names and tracebacks
   for stdlib records.

Old records already in users' files stay bare, hence D2's tolerance. Tests: a
stdlib info record gains ``level``, ``logger`` and ``timestamp``; a stdlib
``logging.exception`` record has an ``exception`` string and no ``exc_info``
list; the three converted modules emit structlog records (existing tests that
assert stdlib ``caplog`` records for them are updated).

D4 — Fixed newest-first order; no header sorting
--------------------------------------------------

The header is not sortable. The window always shows the newest entry first. The
proxy orders by **source row, descending** (file order is chronological for one
writing process), not by timestamp. This puts a bare record where it was written
instead of at the bottom. Two app instances writing one file could interleave
lines; the file is not locked today and this ADR does not change that.
``setSortingEnabled(False)``; the proxy calls ``sort(0, Qt.DescendingOrder)`` once
with a ``lessThan`` that compares source rows. The header text is
``Timestamp (UTC) ▾`` (``(local)`` when Local time is on); the glyph is a static
label that matches the mockup and states the order. ``LogFilterProxy.lessThan``'s
microsecond comparison is deleted. Tests that pin timestamp ordering are rewritten
(D11).

D5 — Filtering
-----------------

``LogFilterProxy`` keeps ``set_filter(text, level)``. Text matches
``entry.search_text`` by case-insensitive substring (``str.lower``; no diacritic
folding, so ``þ`` and ``ð`` are distinct and exactly what the user types).
Level is "this level and above": a record passes when its rank is at least the
chosen minimum, **or when its level is ``None``** (bare records and unknown
levels always show; text filtering still applies to them). The level control offers four options
(Debug, Info, Warning, Error "and above"); Error and above includes CRITICAL.
Default is Info and above, as today.

D6 — The table and its delegate
----------------------------------

The view is a ``QTableView`` (``setShowGrid(False)``,
``setAlternatingRowColors(False)``, frameless, vertical header hidden, single
``SelectRows``/extended selection kept from today, ``ScrollPerPixel``, no edit
triggers, ``setWordWrap(False)`` since the delegate wraps). The header is the
stock ``QHeaderView`` styled in QSS (panel background, 1 px bottom divider,
``muted``); uppercase, letter-spacing 108 % and 11 px semibold are set in code
(``QFont.setCapitalization(AllUppercase)``, ``QFont.setLetterSpacing(PercentageSpacing, 108)``), per ADR 0034. Columns are
``Fixed`` width except Message, which stretches. The mockup's 190 / 70 / 170 are
*content* widths with 16 px at the row's outer edges and 14 px between columns,
so the Qt widths add that space: Timestamp ``max(190, advance("2026-12-11
19:14:33.015599") in the 12 pt fixed font) + 23``, Level ``70 + 14``, Logger
``170 + 23`` (a 190 px content width only just holds 26 mono characters, so it is
measured, not assumed). At 920 px the Message content width is 416 px without a
vertical scroll bar, as in the mockup, and 406 px with one (the 10 px scroll bar
takes its width from the Message column). The Level badge can run about 2 px into
the 14 px inner gap on its right; that is accepted.

One ``LogRowDelegate(QStyledItemDelegate)`` in
``oeapp/ui/dialogs/log_row_delegate.py`` serves every column, switching on the
column (as ``RememberedCellDelegate`` does) but **delegating each column to a
small painter collaborator** (``TimestampPainter``, ``LevelBadgePainter``,
``MessagePainter``, ``LoggerPainter``) so no method passes 60 lines. Its
``sizeHint`` returns a constant single-line height for Timestamp, Level and Logger
and the measured height for Message. It reads palette and fonts at paint
time, so a theme switch needs only a repaint. It paints:

- the row background: ``row_hover`` on the hovered row (row-wide, tracked the way ``RememberedCellDelegate.set_hover_row`` does; the
  view needs ``setMouseTracking(True)`` and clears the hover row when the mouse
  leaves the viewport), or the accent at
  alpha 31 (about 12 %) when selected, plus a 3 px accent bar at the left edge of
  column 0; and the faint 1 px bottom divider;
- **Timestamp**: monospace 12 px; date in ``muted``, time in ``text_secondary``;
- **Level**: a badge, Inter 11 px semibold, letter-spacing 4 %, radius 5, padding
  2 by 7. DEBUG: ``faint`` on ``chip``; INFO: ``muted`` on ``chip``; WARNING:
  accent text on accent tint; ERROR and CRITICAL: ``danger`` text on danger tint;
  ``—`` (bare): ``faint`` on ``chip``. Tints use a fixed 0x26 alpha as the mockup does.
  All sizes are logical pixels; Qt scales them, so 1 px and 3 px lines hold on
  high-DPI screens;
- **Message** (D7);
- **Logger**: monospace 11.5 px, ``muted``, right-aligned, elided on the right,
  full text as a tooltip (``helpEvent``, as the Remembered delegate does).

D7 — Message layout: a ``MessageLayout`` collaborator, measured once per width
-------------------------------------------------------------------------------

A ``MessageLayout`` class (``oeapp/ui/dialogs/log_message_layout.py``) turns
``(LogEntry, width, fonts)`` into a list of positioned items and a height. The rule
mirrors the mockup's CSS:

1. The event name is one item: Inter 13.5 px semibold, ``text_primary``.
2. Each field is one item: the text ``key=value`` in the monospace 12 px font,
   measured as one ``QTextLayout``. The item records ``key_len`` (the length of
   ``key=``); the painter draws the layout with a ``QTextLayout.FormatRange``
   selection that colours the key ``muted`` and the rest ``text_secondary`` at
   paint time. Link items use the monospace font too and are painted in the accent
   colour with an underline at paint time, from the item's kind.
3. Items flow left to right, **starting on the event name's line**, with a 10 px
   horizontal and 3 px vertical gap. An item that does not fit the remaining width
   starts a new line. An item wider than the full width is itself wrapped by its
   ``QTextLayout`` with ``QTextOption.WrapAtWordBoundaryOrAnywhere``.
4. Items on a line share a baseline.

**Details collapse.** Each detail is laid out as two items: ``key=`` plus the
summary (D2's first line, `` … ``, last line), then a link item ``View traceback``
(``View stack`` for ``stack``) in the accent colour, underlined. A detail
therefore never adds more than the wrapped summary to the row. ``MessageLayout``
also answers ``hit_link(geometry, point) -> str | None`` (the detail key under a
point), which the view uses for the pointing-hand cursor and for clicks.

**Display text is normalised.** An ordinary value or event containing ``\n``
(the translator's ``text_oe`` or ``text_modern``; details are collapsed above)
would render as one line in a
``QTextLayout``; the layout replaces ``\n`` with U+2028 (a line break) and ``\t``
with four spaces. Each displayed value is capped at 2000 characters followed by
``…`` (a 100 KB unspaced value would otherwise lay out as over 1600 lines). The
full text stays in the entry and in Export and copy.

Fonts use ``QFont.setFamilies([primary, "Junicode"])`` so a glyph missing from
Inter or the system fixed font (þ ð æ ǣ ā ē ī ō ū ȳ ġ ċ) falls back to Junicode,
not to an arbitrary system face. Families are set in code (ADR 0026).

**Row heights are set explicitly, not by ``ResizeToContents``.** A measurement
showed that with ``ResizeToContents`` one appended row makes the view call
``sizeHint`` for every row (about 2000 calls at 1000 rows) and a column resize
leaves heights stale until a later event pass. Instead a ``RowHeightSync``
collaborator, with the vertical header ``Fixed``:

- on proxy ``rowsInserted`` measures only the inserted rows and calls
  ``setRowHeight``;
- on a Message-column width change, re-measures all rows once, debounced by a
  single-shot 0 ms timer;
- on a theme or font change, clears the cache and re-measures.

The height cache is a dict for the **current width** keyed by ``entry.serial``
(never ``id()``, which CPython reuses after the 1000-row cap frees entries). It is
cleared when the width changes, on theme or font change, and whenever it grows past
2000 entries. The plan opens with a spike that counts ``sizeHint``/measure calls per
live insert and per resize at 1000 rows, and proves heights are correct after a
resize before the delegate is built on this approach.

**Spike result (2026-12-15): GO.** Offscreen run with a ``QTableView`` over
``LogTableModel`` and ``LogFilterProxy`` at 1,000 entries (multi-line values and
long paths, 18 distinct row heights from 73 to 396 px), a ``Fixed`` vertical
header, a counting ``sizeHint`` and a stub measure calling ``setRowHeight``
synchronously in a ``proxy.rowsInserted`` slot:

- one live insert: 1 measurement and 0 ``sizeHint`` calls; 20 successive inserts:
  20 measurements and 0 ``sizeHint`` calls;
- Message column shrunk from 600 to 200 with a 0 ms debounced re-measure: 1,000
  measurements (one per row, once) and 0 ``sizeHint`` calls;
- every row height equalled its measured value (0 mismatches of 1,000) right after
  the re-measure, after a further event pass, and after a later insert;
- heights set inside ``rowsInserted`` stick (row 0: set 871, actual 871);
- the scrollbar maximum does not change synchronously on insert and grows only
  after the event loop turns (296 then 297 below the row cap).

``set_logs`` resets the model and emits no ``rowsInserted``, so ``RowHeightSync``
must also measure on ``modelReset`` (a requirement the spike surfaced, implemented).

D8 — Toolbar, switches, level menu, status bar
-------------------------------------------------

- **Filter field**: a ``QLineEdit`` (height 36, radius 9, max width 360) with a
  search icon via the existing header-icon mechanism, placeholder "Filter
  messages…", accent focus border as ADR 0032's search field.
- **Level**: a ``QToolButton`` with a ``QMenu`` of four checkable, exclusive
  actions, using the existing secondary-button look. Text is a muted "Level:" then
  the value: a small ``LevelMenuButton(QToolButton)`` subclass paints the two runs
  itself. The dialog exposes ``set_level(name)`` and ``level_name`` in place of the
  old ``level_combo``.
- **Switches**: a new ``ToggleSwitch(QAbstractButton)`` in
  ``oeapp/ui/toggle_switch.py``, checkable, paints a 30 by 18 track (radius 9),
  a 12 px knob and its own label, from the palette at paint time (off: track
  ``input_border``, knob ``muted``; on: track ``accent``, knob ``on_accent``).
  Focusable, Space toggles, ``accessibleName`` set, label click toggles. It
  replaces the two ``QPushButton`` toggles; the attribute names ``live_btn`` and
  ``local_time_btn`` are kept (tests use them) and ``isChecked()`` is unchanged.
- **Export…**: ``variant="secondary"``, right-aligned; behaviour unchanged
  (selected rows, or all visible rows, in display order).
- **Window lifetime**: the dialog sets ``WA_DeleteOnClose`` (each open builds a
  fresh dialog) and its minimum width is the fixed columns plus a 240 px Message
  plus the scroll bar (about 740 px, depending on the timestamp font's advance),
  bounded by the screen. The poll timer (D9) runs only while the window is shown
  and Live is on: ``hideEvent`` stops it and ``showEvent`` restarts it with a
  catch-up poll.
- **Status bar**: a 30 px frame with a ``positive`` dot and a label: "Live — new
  entries appear at the top" when Live is on, "Paused" when off.

D9 — Live tail, scroll anchoring, copy
-----------------------------------------

**Tailing is a service.** File reading and JSON parsing move out of the dialog
(project rule 2) into ``LogTail`` in ``oeapp/services/log_tail.py``:
``load_initial()`` returns the last 1000 records (it streams the file into a
``deque(maxlen=1000)`` of raw lines and parses only those), and ``poll()`` returns
newly appended records, detects truncation or rotation and reloads. The 2-second
``QTimer`` stays in the dialog and calls ``LogTail``; Live off still skips the poll
and turning it on catches up. Opening reads a large file (111 k lines in the
author's) in one streaming pass; this is today's behaviour minus the parsing of
every line.

**Scroll anchoring.** New rows insert at proxy row 0. The dialog captures the
vertical scrollbar value in ``rowsAboutToBeInserted`` and in the proxy's
``rowsInserted`` slot, **only if that value is above 0**, adds the summed heights
of the inserted proxy rows to it. The scroll range is not yet updated at that
moment, so the new value is clamped and applied after a 0 ms single-shot if the
maximum has not grown. At value 0 nothing is done (new rows appear at the top).
Inserts hidden by the active filter emit no proxy ``rowsInserted``, so there is
nothing to adjust. Rows removed at the 1000 cap leave from the visual bottom; a user
scrolled to the very bottom sees the content shift as the scroll range shrinks, an
accepted limit. The status text does not change when scrolled away (no "N new"
counter). A filter or level change scrolls to the top.

**Copy.** A ``LogTableView(QTableView)`` handles ``QKeySequence.Copy`` and puts
the selected rows' ``export_line()`` text on the clipboard, one line per row, in
display order (newest first). It is the text Export writes, so the clipboard
timestamp is the raw timestamp, not the Local time display.

**Theme switch.** The dialog connects ``theme().changed`` (``theming.py``) to a
slot that clears the layout cache, re-measures and repaints.

D10 — Exception and stack details open in a dialog
------------------------------------------------------

Opening a detail: clicking the ``View traceback`` link, double-clicking the row,
or pressing Enter on the selected row emits
``LogTableView.detail_requested(entry: LogEntry)`` and the dialog opens
``LogEntryDialog(entry, parent)``; none of these applies to a row with no detail.
A single click anywhere else only selects, so ⌘C and Export are unaffected, and a
tooltip on the link says "Click, double-click the row or press Enter to view the
full text".

``LogEntryDialog`` (``oeapp/ui/dialogs/log_entry_dialog.py``, object name
``log_entry_dialog``, title "Log entry", sized with
``ScreenFit.default_geometry(760, 520)``) is read-only. It shows the entry's level
badge, timestamp (Local time follows the Logs window's switch), logger and event
name; each ordinary field as a muted key with a monospace value; and each detail in
its own read-only monospace ``QPlainTextEdit`` (no wrapping, scrolls both ways)
under its key. The footer has **Copy** (the detail text, joined by a blank line when
there are two) and **Close** (primary). Fonts follow D7 (``setFamilies([primary,
"Junicode"])``) and QSS is scoped ``QDialog#log_entry_dialog``.

D11 — Tests and docs that come with the change
-------------------------------------------------

Existing tests in ``tests/test_log_viewer.py`` that **change** because the
behaviour they pin changes (each is rewritten to assert the new rule, not
deleted):

- same-second ordering, Ascending/Descending flips, the ``SORT_ROLE`` ``-1``
  and naive-timestamp assertions, the mixed-offset "true instant" ordering test,
  and ``test_default_sort_is_newest_first`` (header sort indicator): replaced by
  newest-first-by-source-row tests (D4);
- about six tests that call ``dialog.level_combo.setCurrentText``: use
  ``set_level``;
- ``get_log_at`` out of range (``{}`` becomes ``None``);
- ``live_btn`` / ``local_time_btn`` keep their names and ``isChecked()``; tests
  that read their text ("Live: ON") change.

Kept as is: the 1000-row cap, add-without-reset and selection kept on live add,
Export contents (byte-identical), the Level ``DisplayRole`` ``"ERROR"`` and the
Message ``DisplayRole`` containing ``status=500``, and the unparseable-timestamp
raw display.

New offscreen tests: ``LogEntry`` (fields, ``export_pairs`` order with ``logger``
in the middle, bare record, level normalisation, non-string values, naive
timestamp); proxy (level rank, bare and unknown levels visible, text matches
``key=value``, newest-first); ``MessageLayout`` (a long value wraps; a pair that
fits stays on the event's line; ``\n`` becomes extra lines; a 100 KB value is
capped; height grows as width shrinks); the **Junicode fallback**, which registers
the bundled fonts through ``application.FONTS``, uses a glyph the primary face
lacks and asserts the family of ``QTextLayout.glyphRuns()`` raw fonts (offscreen
``FixedFont`` is not monospace, so the test does not rely on it); delegate paint
into a ``QImage`` in both themes (badge colours, selected bar, hover);
``ToggleSwitch`` (toggle, colours, keyboard); ``RowHeightSync`` (heights correct
after a resize and an insert; bounded measure calls); scroll anchoring (top row
unchanged after a live insert when scrolled; nothing when at 0; hidden insert);
copy; ``LogTail`` (initial tail, poll, rotation); the ``foreign_pre_chain`` tests
from D3.

- Help: ``oeapp/help/topics/troubleshooting.md`` and ``keybindings.md`` are
  updated (View Logs, the two switches, the level menu, ⌘C / Ctrl+C), and the help
  assets are rebuilt.
- ``CONTEXT.md`` has the glossary entries **Application Log**, **Log Entry**,
  **Event Name** and **Log Field** (already added).
- The default size changes from 800 by 600 to about 920 by 620 (deliberate, per
  the mockup), clamped by ``ScreenFit``.
- Mockup comparison is by running the app in both themes at 1280 by 720
  (``qtscreenshotter`` scenes are out of scope).

Consequences
============

- The Logs window matches the Scriptorium mockups in both themes and reuses the
  palette; no new ``Palette`` role and no new bundled font or asset.
- Wrapped rows make row height depend on column width. This is the main risk (D7):
  mitigated by explicit row heights, the per-width cache, the 1000-row cap, and a
  spike before the delegate is built.
- The model, proxy and ``format_message`` API change; every caller in the repo is
  ``log_viewer.py`` and ``tests/test_log_viewer.py`` (CodeGraph: 13 and 4 callers),
  so the viewer's blast radius is one dialog, one new service and one test module; the logging conversion touches three more modules.
- Header click-sorting is gone. A user who wants oldest-first uses Export.
- System fixed fonts differ by platform (SF Mono or Menlo, Consolas, DejaVu Sans
  Mono), so pixel-level agreement with the JetBrains Mono mockup is not possible;
  the checks are spacing, size, colour and wrapping, not glyph shapes.
- Stdlib-logged records written before this change stay bare; the viewer handles
  them. Stdlib records after it are enriched. Console output under
  ``AENGLISC_TOOLKIT_DEBUG`` also gains level and logger for them.
- No database or migration impact.

Alternatives considered
=======================

- **Rich text in a ``QStyledItemDelegate`` via ``QTextDocument``** (HTML per
  cell). Simple to write and wraps for free, but ``QTextDocument`` cannot break a
  long unspaced path anywhere without extra work, cannot give per-pair flex-wrap
  with a 10 px / 3 px gap, and is heavier per row. Rejected for ``QTextLayout``
  items.
- **``setIndexWidget`` with a ``QLabel`` per row.** Same wrapping limits, one widget
  per row, breaks with live inserts and selection. ADR 0034 rejected the same
  idea for badges.
- **A ``QListView`` or custom scroll area of row widgets.** Not a table and has no
  header; loses selection and model machinery.
- **Keep header sorting.** Needs the microsecond key, a sort indicator not in the
  mockup, and anchoring logic that is only valid for one sort state.
- **Bundle JetBrains Mono** to match the mockup exactly. Adds an asset, a licence
  entry and packaging work for a diagnostic window; rejected for the system fixed
  font.
- **Parse the formatted line back into parts.** Unnecessary and wrong for values
  with spaces; the structured record is already available.

Related
=======

- :ref:`adr_0026_visual_system` (palette roles, fonts in code, no new
  ``setStyleSheet``)
- :ref:`adr_0032_open_dialog_and_breadcrumb_amendments` (menu buttons, search
  field, frameless view with a palette-painting delegate)
- :ref:`adr_0033_scriptorium_preferences_dialog` (dialog-scoped QSS)
- :ref:`adr_0034_scriptorium_remembered_annotations_dialog` (header styling in
  code, row height, hover by row, elided tooltips)
