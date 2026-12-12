.. _adr_0034_scriptorium_remembered_annotations_dialog:

=====================================================================
ADR 0034: Scriptorium Remembered Annotations dialogs (table layout)
=====================================================================

:Status: Accepted
:Date: 2026-12-11

Context
=======

``RememberedAnnotationsDialog`` (``oeapp/ui/dialogs/remembered_annotations_dialog.py``)
manages remembered annotations for one scope: global (``project_id is None``)
or one project. The same class serves both windows; only the title differs.
It is a plain ``QVBoxLayout`` with a ``QLineEdit``, a stock ``QTableView`` over
a ``QSortFilterProxyModel``, and four unstyled ``QPushButton``\ s. It is one of
the dialogs the Scriptorium redesign (ADRs 0026 to 0030, 0032, 0033) has not
reached. The design (canvas artboards ``Remembered`` and ``RememberedLight``)
changes it in structure, not just paint:

- a header (heading and a help line), a filter row with a new **Part of speech**
  menu, a frameless borderless table with a custom header, badge cells and
  Junicode cells, and a footer frame;
- the filter becomes *token, root and Modern English only*, plus the POS filter;
- the POS column shows a coloured badge instead of a stored letter.

Facts that constrain the decision (checked in the code):

- ``RememberedAnnotationTableModel`` already has the five columns, row
  snapshots (``RememberedRow``), ``FILTER_ROLE`` and ``SORT_ROLE``. Its filter
  role folds with ``normalize_old_english``, which **keeps** ``æ`` and ``þ``.
  The brief's "aer finds ǣr" therefore does *not* work today: ``ǣr`` folds to
  ``ær``. The current filter also searches every column, including ``Summary``
  and the stored ``POS`` letter.
- ``fold_for_search`` (``open_project_list.py``, ADR 0032) already folds ``æ`` to
  ``ae`` and ``þ`` to ``th``, so "aer" finds "ǣr" and "aethele" finds "æþele".
  The brief's second example, "aepele finds æþele", is a typo: ``þ`` folds to
  ``th``, not ``p``. It lives in a dialog module, which a model or proxy must
  not import.
- ``Palette.category_color("pos", code)`` returns the solid POS hue for the
  stored letters (``N V A R D B C E I L``, ``highlight_categories.POS_CATEGORIES``)
  and ``Palette.tint(color)`` applies the theme's tint alpha, which is the alpha
  token highlighting uses. Badges that use them match the main window by
  construction. (The brief asks for the same alpha "as token highlighting in each
  theme"; the palette already is that alpha: ``0x70`` dark, ``0x4D`` light.)
- The global rule ``QListView, QTableView, QTreeView`` (``default.qss``) gives a
  table the ``input`` background, a 1 px border and radius 6, and the scrollbar
  rules are scoped to the Open dialog only. Row height of a ``QTableView`` comes
  from the vertical header's section size, not from a delegate's ``sizeHint``;
  ``State_MouseOver`` is set only on the hovered *cell*; and ``activated`` is not
  emitted for Return on macOS with ``NoEditTriggers``, and is emitted together with
  ``doubleClicked`` on a double-click. Return in a ``QLineEdit`` inside a
  ``QDialog`` presses the default button. These were checked offscreen and drive
  D4 and D5.
- ADR 0032 built the same kind of surface for Open Project: a frameless view, a
  ``QStyledItemDelegate`` that paints hover and selected from the palette, a
  ``BottomFade`` overlay, a ``fold_for_search``-based proxy, an accent focus
  border on the search field, and ``variant="sort"`` menu buttons. ADR 0033
  built the dialog footer and the QSS scoping convention
  (``QDialog#<object_name> <Widget>``).
- ``variant="primary"``, ``"secondary"`` and ``"danger-text"`` exist. The brief
  asks for a danger *text* button for Delete, which is ``danger-text``.
- Project rules (ADR 0026): no font rules in QSS; no new ``setStyleSheet``; no
  new ``Palette`` role unless needed; fonts are set in code *before*
  ``set_style_property`` because a repolish can reset them. Dialog-scoped
  selectors (``QDialog#name Widget``) are the convention (ADR 0033).
- The bundled Old English face is Junicode (``theming.OE_FAMILY``), not Gentium.
  The brief's layout section says Junicode and its implementation notes say
  Gentium; the app's decision (ADR 0026) stands, and Junicode is used.
- The app bundles no monospace font and uses none today. The Summary column is
  the only place the brief wanted one; it is decided below that Inter serves.
- ``RememberedAnnotation.summary`` joins ``format_pos``, ``format_gender`` and
  ``format_context``. ``format_pos`` returns ``abbr`` or ``abbr:qualifier[:qualifier]``
  (``n``, ``adj:strong:pos``, ``conj:sub``). Only the table model reads
  ``summary``, so changing it affects one column. The abbreviation duplicates the
  POS column; the qualifiers (declension, verb class, adjective inflection and
  degree, pronoun, determiner and conjunction type, adverb degree) do not.
- ``MainWindowActions`` (``main_window.py``) and ``menus.py`` construct the dialog
  and call ``exec()``;
  ``tests/test_remembered_annotations_dialog.py`` and
  ``tests/test_remembered_annotation_table_model.py`` pin behaviour that must be
  kept (see D9).

Decision
========

D1 — One dialog class, two scopes; wording differs by scope
-----------------------------------------------------------

``RememberedAnnotationsDialog(project_id, parent)`` stays one class with its
public API and ``title`` property unchanged. The window titles stay "Global
Remembered Annotations" and "Project Remembered Annotations" (as asked). The
in-dialog heading is "Remembered annotations" for both. The help line depends on
scope:

- global: "Shared by every project. Applied when you choose Tools → Apply
  Remembered Annotations." (the brief's text);
- project: "All remembered annotations (Project and Global) are applied when you
  choose Tools → Apply Remembered Annotations." (wording chosen by the user; the
  brief gives none.)

The dialog gets the object name ``remembered_dialog``, and every new QSS rule is
written as ``QDialog#remembered_dialog <Widget>``. It is about 920 by 600,
resizable; the minimum size and the default are clamped to the screen's
available geometry through the existing ``ScreenFit`` so it fits 1280 by 720.

D2 — A proxy that owns the filter: ``RememberedAnnotationProxy``
-----------------------------------------------------------------

A new ``QSortFilterProxyModel`` subclass, ``RememberedAnnotationProxy`` in
``oeapp/models/qt/remembered_annotation_proxy.py`` (project rule 1; imported by
full path), replaces the stock proxy. ``FILTER_ROLE`` is deleted from the model,
together with the two tests that pin it. The proxy has two
inputs, ``set_text(str)`` and ``set_pos(str | None)``, and overrides
``filterAcceptsRow``:

- the text matches when the folded query is a substring of the folded token,
  root **or** Modern English (not Summary, not POS); an empty query matches all;
- the POS filter matches when it is ``None`` or equals the row's stored letter;
- the two combine with AND. The row text is folded on demand in
  ``filterAcceptsRow`` (no cache: about three folds per row per keystroke, a few
  ms at 500 rows), so source inserts, edits and removals can never leave a stale
  fold.

The fold is ``fold_for_search``. It moves to ``oeapp/utils.py`` next to
``normalize_old_english`` so the model layer does not import a dialog module;
``open_project_list.py`` re-imports it from there, with no behaviour change.
Sorting keeps ``SORT_ROLE`` and its Old English collation for Token and Root.

The POS column sorts by the **short badge name** (Adj, Conj, …), which is what
the user sees, not by the stored letter. The proxy overrides ``lessThan`` for the
POS column so a blank POS sorts last in ascending order (a plain string sort puts
it first). Default sort is Token ascending.

**Selection follows the filter by id.** On every filter change the proxy's owner
keeps the selected entry if it is still visible, found by id. Otherwise it
selects the top visible row (as ``OpenProjectPicker`` does), or clears the
selection when nothing is visible. Qt's own move to the "next" row is never left
to decide which entry Delete targets, and Edit and Delete enable from the result.

D3 — Model additions: a code role and a short-name table
--------------------------------------------------------

``RememberedAnnotationTableModel`` gains ``POS_CODE_ROLE`` (the stored letter)
and keeps ``DisplayRole`` returning the display text. The short names are a frozen
mapping ``POS_SHORT_NAMES`` in the model module (so ``oeapp.models.qt`` does not
import ``oeapp.ui``): ``N Noun, V Verb, A Adj, R Pron, D Det, B Adv, C Conj,
E Prep, I Interj, L Num``. A test asserts its keys equal the codes in
``highlight_categories.POS_CATEGORIES`` so the two cannot drift. ``DisplayRole`` for the POS column returns the
short name, so a plain-text read (tests, accessibility, copy) sees the label. An
unknown or empty code displays as empty and gets no badge; the delegate draws a
badge only for a known code, because ``Palette.category_color`` raises
``KeyError`` for an unknown one. ``ToolTipRole`` returns the full cell text for
Summary and Modern English.

The model keeps no colour. It stays ORM-free and palette-free.

D4 — Table: ``QTableView`` with one custom delegate and a styled header
-----------------------------------------------------------------------

The view is a ``QTableView``, as the brief asks (a ``QListView`` is not a table
and has no header). ``setShowGrid(False)``, ``setAlternatingRowColors(False)``,
frameless, vertical header hidden, ``setWordWrap(False)``, ``ScrollPerPixel``,
selection by row, single selection, no edit triggers.

- **Header** is the stock ``QHeaderView``, styled in QSS (height 34, panel
  background, 1 px bottom divider, ``muted``). Uppercase and letter-spacing
  cannot be done in QSS, so the header's *font* is set in code
  (``setCapitalization(AllUppercase)``, ``setLetterSpacing(PercentageSpacing,
  108)``, 11 px semibold). The sort arrow is **not** the QSS indicator (Qt reports
  ``SortDown`` for ascending and draws the image at the section edge, away from
  the label). ``headerData`` appends ▴ or ▾ to the label of the sorted column from
  the proxy's sort state. A test asserts the glyph for each order. Clicking a
  header sorts.
- **Rows** are 38 px: ``verticalHeader().setDefaultSectionSize(38)`` with
  ``ResizeMode.Fixed`` and a ``minimumSectionSize`` of 38 so the style cannot raise
  it. No grid. The faint 1 px divider between rows is painted by
  the delegate, not by ``showGrid``, so it can use the ``divider`` palette role
  and skip the last row.
- **``RememberedCellDelegate``** (one ``QStyledItemDelegate`` for all columns,
  switching on the column) paints, from the current palette:

  - hover (``row_hover``) and selected (accent at 12% alpha) backgrounds, and a
    3 px accent bar on the left edge of the selected row (drawn in column 0
    only). Hover covers the whole row: the view turns mouse tracking on, records
    the hovered row on ``entered`` and clears it on leave, and the delegate
    compares ``index.row()`` (Qt sets ``State_MouseOver`` on one cell only);
  - Token: Junicode 17 px, ``text_primary``; Root: Junicode 17 px,
    ``text_secondary``;
  - POS: a badge (radius 5, padding 2 by 8, Inter 11.5 pt semibold, 1 px on macOS). The fill is
    ``palette.tint(category_color("pos", code))``; text is ``text_primary``; a 2 px
    underline in the full colour runs along the bottom of the badge;
  - Summary: Inter 12 pt, ``muted``; Modern English: Inter 13 pt,
    ``text_secondary``;
  - Summary and Modern English are elided on the right when too long. The model
    supplies the full text through ``ToolTipRole``; the delegate's ``helpEvent``
    shows it only when the text was elided, and otherwise calls
    ``QToolTip.hideText()`` and returns ``True`` so the base class does not show
    it anyway.

  The delegate pulls colours and fonts at paint time (as ADR 0032's does), so a
  theme switch needs only a viewport repaint. The delegate lives in
  ``oeapp/ui/dialogs/remembered_cell_delegate.py``.
- **Column widths:** 110, 70, 140, 110, and Modern English stretches; 16 px
  side padding and 14 px between columns are the delegate's text insets, so
  widths stay column widths. Token, POS, Summary and Root are
  ``Interactive`` (user-resizable) with those defaults; Modern English is the
  stretch section. The horizontal scrollbar is off, so column 0 and its accent bar
  can never scroll out of view; Modern English absorbs the remaining width.
- **Bottom fade:** ``BottomFade`` (ADR 0032) is defined inside
  ``open_project_list.py``, but its placement and visibility logic
  (``_place_fade`` and ``_update_fade``) lives in ``OpenProjectPicker``. Both move
  to ``oeapp/ui/bottom_fade.py``: ``BottomFade`` gains ``attach(view)``, which owns
  placement and visibility from the view's scrollbar and resize events, and the
  Open dialog calls it too. The fade colour is the dialog colour, which matches
  the table only because D7 makes the table transparent.

D5 — Search, POS filter, and the footer
---------------------------------------

- **Search field**: a ``QLineEdit``, 36 px, radius 9, with a search icon added by
  ``addAction(..., LeadingPosition)``; the accent focus border comes from the
  global ``QLineEdit:focus`` rule, not a ``focused`` property. Placeholder "Filter
  by token, root or meaning…", focused on open, clear button kept, accessible name
  "Filter remembered annotations" kept, and cleared first on Esc when it has text
  (existing behaviour, D9).
- **POS filter button**: a ``QToolButton`` with ``variant="sort"``,
  ``InstantPopup``, and a ``QMenu`` of checkable, exclusive ``QAction``\ s: "All"
  then the ten POS names with their **full** names (Noun, …, Determiner/Article)
  and a colour swatch icon. A ``QToolButton`` cannot draw two-colour text, so the
  control is a muted ``QLabel`` "Part of speech:" with ``setBuddy`` to the button,
  which shows "<value> ▾" in ``text_primary``; the button's accessible name is
  "Filter by part of speech". The swatch icons depend on the theme, so they are
  rebuilt on a theme change. The control is enabled even when no entries exist.
  Choosing a value calls the proxy's ``set_pos``.
- **Footer**: a ``QFrame#remembered_footer`` with 12/20 padding, top divider and
  toolbar background, like ``prefs_footer``. Left: "+ New" (primary), "Edit…"
  (secondary), "Delete" (``variant="danger-text"``); right: "Close" (secondary).
  "Close" is the dialog's default button. The other footer buttons keep
  ``autoDefault``, so Return on a focused "Delete" or "+ New" activates that
  button, and Return elsewhere falls to the default (but see Keyboard).
- **Enabling**: "Edit…" and "Delete" are disabled until a row is selected and
  re-evaluated on selection change and after reload.
- **Keyboard**: ``activated`` is **not** used. Double-click is ``doubleClicked``
  only (``activated`` fires with it and would open the editor twice). Return and
  Enter are handled in ``RememberedAnnotationsDialog.keyPressEvent`` (or an event
  filter on the table and the search field): with the table or the search field
  focused and a row selected, it calls ``_edit_selected`` and accepts the event;
  with no row selected it swallows the event, so Return in the search field never
  closes the dialog. With a footer button focused, the event goes to that button.
  Esc clears a non-empty filter first and closes otherwise. Up and Down in the
  search field move the table selection, as in the Open dialog. Delete asks for
  confirmation first (existing).
- **Selection after a change**: after a save, the edited or new entry is
  re-selected by id and scrolled into view; after a delete, the next row is
  selected (or the previous when it was last); if the list is then empty,
  nothing is selected. When the active filter hides the saved (edited or new)
  entry, nothing is selected either. Edit and Delete enable accordingly (and are
  disabled when nothing is selected).

D6 — Empty and filtered-empty states
------------------------------------

The two existing messages are kept and restyled as one centered ``muted`` label
over the table area: "No remembered annotations in this scope." (no entries) and
"No entries match the filter." (a filter hides everything; the POS filter counts).
The table and the bottom fade are hidden while the label shows. The footer buttons
and the filter row stay visible. "+ New" always works.

D7 — Fonts, colours, QSS
------------------------

All colours come from existing ``Palette`` roles (``toolbar`` for the "panel" backgrounds,
``divider``, ``muted``, ``text_primary``, ``text_secondary``, ``accent``,
``row_hover``, ``danger``), and ``category_color`` and ``tint``
for badges. The selected fill is the ``accent`` role at
``ProjectRowDelegate.FILL_ALPHA`` (31). **No new palette role.** QSS adds a block
scoped to
``QDialog#remembered_dialog`` for the dialog background, header labels, header
view, filter row and footer. There are no font rules in QSS; fonts are set in code
before ``set_style_property``. The block overrides the global table rule:
``QDialog#remembered_dialog QTableView`` has a transparent background, no border
and no radius, and the scrollbar rules of the Open dialog are repeated for this
dialog's id (they are scoped by id today).

**No monospace.** Summary uses Inter 12 pt (1 px on macOS), ``muted``, like the other UI text.
The column is the only one that would have used a monospace face, so none is
bundled or looked up, and the rendering is the same on every OS. Inter's
``tnum`` feature (ADR 0033 D3) is enabled for the column so digits line up.

**Inter and Junicode** are already bundled and loaded; no change.

D8 — Summary drops the leading part-of-speech abbreviation
----------------------------------------------------------

``RememberedAnnotation.summary`` no longer begins with the POS abbreviation,
because the POS column beside it already shows that. It keeps the qualifiers:
the leading ``abbr`` is removed up to the first ``:`` and the rest stays, so
``adj:strong:pos`` becomes ``strong:pos``, ``conj:sub`` becomes ``sub``, and a
bare ``n`` or ``prep`` becomes empty. Gender and context follow as before (for a
strong masculine noun, ``strong m nom1``; context is the case then the number
code). The rule is a small ``RememberedAnnotation`` method (fat ORM), not a string
hack in the model. ``format_pos`` itself is unchanged: other callers use it
(``annotation_propagation`` and the DOCX export). An entry with no POS has an
empty Summary, because ``format_gender`` and ``format_context`` both return
nothing without a POS. The test that pins ``summary`` is updated.

D9 — Behaviour kept, and what changes
-------------------------------------

Kept unchanged: all data and actions (New, Edit, Delete, the ambiguity checks and
messages in ``_create_new`` and ``_open_editor``, the delete confirmation and
failure reporting), ``project_id`` scoping, the ``title`` property, ``service`` and
``_reload_entries``, ``source_model``, ``table``, ``filter_edit`` and ``proxy``
attribute names (``proxy`` is now the new class), the empty-state texts, and Esc
clearing the filter first.

Changed on purpose:

- the filter **no longer matches Summary or the stored POS letter**; the POS menu
  covers POS, and Summary is a derived display string;
- the filter now folds ``æ`` to ``ae`` and ``þ`` to ``th`` (so "aer" finds "ǣr");
- the POS column displays and sorts by short name, and Summary no longer repeats
  it (D8);
- "Close" is the default button, and Return edits the selected row through the
  dialog's key handling (D5);
- the selection follows the filter and survives reloads by id (D2, D5);
- buttons read "+ New", "Edit…", "Delete", "Close".

These existing tests are rewritten, not kept: the ones that pin ``FILTER_ROLE`` and
the old filter (``test_remembered_annotation_table_model.py``), the POS
``DisplayRole`` and ``SORT_ROLE`` expecting ``"N"`` (same file), the summary
test (D8), and ``test_selected_entry_after_reload_is_none``
(``test_remembered_annotations_dialog.py``, replaced by the by-id selection
tests). Every other existing test must pass unchanged. Any new
``get_runtime_session`` call is registered in ``tests/test_runtime_session_freeze.py``.

D9b — Structure
---------------

``RememberedAnnotationsDialog._build`` is split into short methods (heading,
filter bar, table, footer), each under the 60-line rule. The collaborators are
named: ``RememberedAnnotationProxy`` (``oeapp/models/qt``),
``RememberedCellDelegate`` (``oeapp/ui/dialogs``), ``BottomFade`` with
``attach`` (``oeapp/ui/bottom_fade.py``), and a small filter-bar widget holding
the search field and the POS control.

D10 — Documentation ships with the dialog
-----------------------------------------

The change is not done until the user-facing docs describe the new dialog:
``oeapp/help/topics/remembered-annotations.md`` (the filter fields and folding,
the POS filter, the sort headers, the buttons and Enter and Esc), the matching
section of ``doc/source/overview/remembered_annotations.rst``, a retaken
screenshot of each scope if the docs show one, and the regenerated help bundle
(``oeapp/help/assets`` and the macOS help book). The help tests that check topic
links must pass.

Consequences
============

Good:

- Both windows match the Scriptorium dialogs in both themes with no new colour
  role, and POS badges cannot drift from token highlighting because they use the
  same palette lookup and tint.
- Filtering moves out of the dialog into a tested proxy; the fold is shared with
  Open Project.
- "aer" now finds "ǣr", which the old filter did not.
- ``BottomFade`` and the footer, search and sort styles are reused.

Costs and risks:

- A custom delegate (about 150 lines) and header treatment need pixel-level tests
  in both themes; the delegate's paint cannot be asserted from QSS alone.
- The filter loses Summary and POS-letter matching. A user who typed ``conj`` to
  find conjunctions now uses the POS menu instead.
- The sort arrow is text appended to the header label, not Qt's indicator, so
  the label's width must leave room for the glyph.
- A tooltip that appears only when text is elided needs a custom ``helpEvent``.
- ``fold_for_search`` and ``BottomFade`` move modules, so ``open_project_list.py``
  (which also gives up its fade-placement code) and its tests are touched by an unrelated dialog's change (imports only).
- Summary's qualifiers read ``strong:pos`` without the word they qualify; the POS
  badge to the left supplies it. A reader scanning the column alone sees
  qualifiers only.
- Real macOS rendering is verified only by offscreen screenshots unless run by
  hand.

Alternatives considered
=======================

``QListView`` with a header row, like Open Project
   Rejected: sort by column and a real header need a ``QHeaderView``; the brief
   specifies a ``QTableView``.

Paint badges with a QSS-styled ``setIndexWidget``
   Rejected: one widget per row is slow in a long list and breaks hover and
   selection painting. A delegate paints them directly.

Keep the stock proxy and extend ``FILTER_ROLE``
   Rejected: combining a text filter and a POS filter needs a custom
   ``filterAcceptsRow``; the role trick cannot express AND.

Keep matching Summary
   Rejected: the brief names token, root and meaning, and Summary text such as
   "prep dat" would give surprising hits for a short query.

A monospace Summary (bundled or platform)
   Rejected: one short column does not justify a font, and Inter looks uniform.

Remove ``format_pos`` from ``summary`` entirely
   Rejected: that would drop the qualifiers (declension, verb class, conjunction
   type…) that the POS column does not show.

Separate dialogs for global and project scope
   Rejected: they differ only in title and help line; one class already serves
   both.

Related
=======

- :ref:`adr_0026_visual_system` (palette roles, no font rules in QSS, fonts in code)
- :ref:`adr_0028_inline_highlighting` (POS hues and tint alpha)
- :ref:`adr_0029_chrome_dock_dialogs` (footer pattern, search field, variants)
- :ref:`adr_0032_open_dialog_and_breadcrumb_amendments` (frameless list, delegate,
  ``BottomFade``, ``fold_for_search``)
- :ref:`adr_0033_scriptorium_preferences_dialog` (dialog-scoped QSS, footer)
- :ref:`adr_0019_dialog_list_proxy_models` (proxy models in dialogs)
