.. _adr_0030_full_translation_table:

=====================================================================
ADR 0030: Full Translation as one table document
=====================================================================

:Status: Accepted
:Date: 2026-12-06

Context
=======

``FullTranslationWindow`` shows the Old English and Modern English in two
read-only ``QTextEdit`` widgets in a splitter, with their vertical
scrollbars synchronized by pixel value
(``full_translation_window.py:1286-1291``). The two languages wrap
differently, so equal scroll offsets do not keep paragraphs level. The
redesign requires paragraph tops (prose) and stanza tops (verse) to align
across columns, with a paragraph-number gutter, a verse-number label, a shared
line pitch in verse, and a fixed gap at a caesura (three or more spaces in the
source; ``export_pdf.py:904`` already splits on ``(?<=\S) {3,}(?=\S)`` for the
PDF).

What the window does today, which this ADR must keep or consciously change:

- A pinned source banner (Title, Source, Translator).
- A "Show notes" button that opens the **project notes** text in a non-modal
  dialog and is disabled when empty. Separately, ``FullProjectNotesArea``
  shows per-sentence notes.
- Search highlights matches in both editors and the notes area
  (``_on_search_changed``). It has **no** match counter, previous or next, and
  no match scroller.
- Double-clicking a token navigates the main window to its sentence;
  clicking selects a token or sentence; the sidebar opens on token selection
  with an animation; ``closeEvent`` stops an in-flight PDF compile.
- Heading display through ``HeadingStyle`` for chapter, section and
  subsection headings.
- Verse numbers print ``verse_line_end`` after each verse sentence. The
  reading-text export prints a number every fifth line
  (``VERSE_NUMBER_INTERVAL``), and the PDF has its own convention.
- ``FullProjectOldEnglishTextEdit`` keeps ``token_positions`` keyed by
  ``(sentence_id, token_id)`` and never fills ``token_to_position``.
  :ref:`adr_0004_highlight_layers` left this window out of scope (F9).

A spike (offscreen PySide6 6.12, DOE 23 px, three columns of ~350 characters)
measured ``QTextTable`` layout: 200 rows 0.16 s, 1,000 rows 0.87 s and
5,000 rows 4.7 s on first show, and about half that again on every
resize. The same text as plain blocks shows in milliseconds, because
plain-text layout is lazy and table layout is not. ``QTextCursor.insertTable``,
``mergeCells`` and ``QTextTableFormat.setColumnWidthConstraints`` all work. DOE
contains U+2003 and U+2005.

Decision
========

D1 — One ``QTextDocument`` with a ``QTextTable`` per chapter
------------------------------------------------------------

One read-only text widget per chapter holds a table whose rows are headings,
paragraphs and stanzas, and whose columns are gutter, Old English and Modern
English; the chapter widgets stack in one scroll area with one scrollbar.
Rows align by construction, and the scrollbar synchronization is deleted.
Splitting by chapter bounds the layout cost of D6 while keeping alignment
exact inside every chapter. Old English only and Modern English only modes
rebuild the documents with one content column. All three heading roles
(chapter, section, subsection) merge across the columns and keep
``HeadingStyle``'s separator and official-title rules.

D2 — Prose
----------

A paragraph row holds the paragraph's sentences as continuous text in each
column, with the paragraph number in the gutter. No inline sentence numbers.

D3 — Verse
----------

A stanza row uses a fixed block line height of 29 px in both columns. The
gutter labels the **first** line of the stanza with its line number (a third
convention beside the reading-text export's every-fifth-line and the PDF's;
the plan decides whether to align them). At a caesura the source's run of
three or more spaces keeps its characters, so search and copy still see the
original text, and the run's character format gets a letter spacing computed
so the run totals 1.25 em (the spacing is negative whenever the run's natural width exceeds 1.25 em, which in DOE at 23 px is every run of five or more spaces). B-verses are
not column-aligned. A line with only a b-verse is indented by a fixed
amount. The data convention (three or more spaces) is unchanged. Em-space
replacement is the fallback if letter spacing does not render evenly.

D4 — One interactive editor per chapter, one position map
---------------------------------------------------------

``FullProjectOldEnglishTextEdit`` and ``FullProjectModernEnglishTextEdit`` merge
into one widget class with one position map from table cells to
``(sentence_id, token_id)``, built from the **rendered** text. Selection,
token and sentence highlighting, note highlighting, search highlighting and
the highlight layers move to that map, which also activates
:ref:`adr_0028_inline_highlighting`'s decorations here and supersedes
:ref:`adr_0004_highlight_layers`'s deferral of this window. What a click, a double click
(navigate the main window) and a hover do stays the same. Collaborators, each
with methods of at most 60 lines: a document builder, the position map, a
view-mode switcher, and the notes footer.

D5 — Chrome
-----------

The toolbar holds search (with a hit counter and previous and next, which are
new here and reuse ``search_controller``'s match logic where it applies), a
segmented Old English / Side by side / Modern English switch, a Notes toggle, a
Word details toggle and Export PDF. The pinned source banner becomes the
document header under the toolbar (title, then one source and translator
line, with the full text on hover). The Notes toggle covers **both** notes:
the footer shows per-sentence notes, and a "Project notes" item at its left
opens the existing project-notes dialog, disabled when empty. Word details uses
the same ``TokenDetailsSidebar`` content in a ``QDockWidget`` with
``DockTitleBar`` (closing card kxz3gLoC), opening on token selection as today.
Export PDF is unchanged in mechanics (``pdf_export_job.py``).

D6 — Performance gate
---------------------

Before D1 ships, a spike builds the chapter tables for the user's largest real
project and a synthetic 5,000-row project. The budget is first paint within
1 s for the largest real project and a debounced resize relayout within
300 ms per visible chapter. The chapter split is the first mitigation; if the
budget still fails, the fallback is lazy construction of chapter widgets as
they scroll into view. This ADR is revisited only if both fail.

Consequences
============

- Alignment is exact and robust to resizing; scroll sync disappears.
- The chapter split bounds layout cost only if chapter widgets are built
  lazily. Table layout cost is linear in rows (about 0.9 ms per row), so a
  stack that builds every chapter pays the project-wide cost at first paint
  and on every resize; lazy construction is therefore expected for large
  projects, not a rare fallback.
- ``full_translation_window.py`` (1924 lines) is substantially rewritten and
  its tests (``tests/test_full_translation_window.py``) re-based on the new
  position map. It is a separate phase after the main-window work.
- Search and copy see the original text across a caesura; only the offsets
  need mapping.
- Hit counter and stepping in this window are new functionality, not a move.
- Mode changes rebuild the documents; acceptable for a read-only view.

Alternatives considered
=======================

- **Two editors with padded paragraph tops.** Rejected: breaks on any resize
  or rewrap and fights Qt's layout.
- **A scroll area of per-row widgets.** Rejected as the primary design:
  thousands of widgets and awkward cross-row selection.
- **One table for the whole project.** Rejected by the spike numbers above.

Amendment (2026-12-08): Junicode replaces DOE
=============================================

DOE's GPL licence does not allow the app to bundle and redistribute it, so
the Old English face is now Junicode (SIL Open Font License 1.1, family
"Junicode", ``assets/Junicode-Regular.ttf``, licence in
``assets/licenses/Junicode-OFL.txt``). Junicode was checked against every Old
English character in the translator's corpus (ash, eth, thorn, wynn,
precomposed macron vowels, dotted c and g, combining marks) and covers all of
them. ``DOE.ttf`` and its licence file are removed. The decisions above are
kept as written for the record; wherever they say DOE, read Junicode. The space-advance figures quoted above were measured with DOE and are not re-measured; the caesura spacing formula does not depend on them.

Amendment (2026-12-10): reconciled with Plans 1-4 as built
==========================================================

This ADR and its plan (``docs/superpowers/plans/2026-12-06-full-translation-table.md``)
were written before the visual-system work of :ref:`adr_0026_visual_system`
to :ref:`adr_0029_chrome_dock_dialogs` was built. Plans 1-4 are now committed
on ``ui-redesign-visual-system`` (unmerged), and the plan has been reconciled
with them. The decisions above are kept as written; this note corrects what is
now wrong and records what the built code settles.

Junicode figures. D3's parenthesis (every run of five or more spaces is wider
than 1.25 em) and the spike in Context were measured with DOE, whose space
advance is 6.27 px. With Junicode at 23 px the space advance is 5.578 px and
1.25 em is 28.75 px. The letter spacing that makes a run total 1.25 em is
+4.005 px per character for three spaces, +1.609 for four, +0.172 for five,
and negative from **six** spaces (-0.786 for six, -3.661 for fifteen, -4.841
for thirty-nine); the first negative case is six, not five. Laid out, the
runs measured 28.73 px (three), 28.75 (four and five), 28.78 (six), 28.83
(fifteen) and 29.25 (thirty-nine) against the 28.75 px target, so the formula
needs no clamp and the em-space fallback stays unbuilt unless a width test
fails by more than 1 px. Junicode has U+2003 and U+2005. The real verse
exports use runs of exactly five spaces, so they take the small positive
spacing; only longer runs take the negative one. The rest of D3 is unchanged.

Note markers are pills, not superscripts. D4 lists note highlighting among the
things that move to the position map, and the plan first wrote note numbers as
superscript runs. Since :ref:`adr_0029_chrome_dock_dialogs` (note pill) a note
marker is transparent text (the number wrapped in no-break spaces, in the
pill's own font) with a pill painted over it (``NoteBadge``,
``oeapp/ui/note_badge.py``, 16 px high, ``accent`` fill, ``on_accent`` number),
and this window uses the same gap and pill. For the table this means: the
document builder writes the gap text and ``PositionMap`` reads the gaps back
from the rendered document, so the editor's ``note_badges`` list is rebuilt
with the document; gap text is not content, so search ranges, hit counts and
the position map's content ranges exclude it; a pattern that would span a gap
finds nothing, as in the card editor; a copy across a gap still holds the
number; one pill is drawn per note number, as today's window does (the card
joins several into one pill); a click inside a pill selects its note and a
click on the word before it still selects the word; the notes footer shows the
same pill before each note. Pills are painted from the palette at paint time,
so a theme switch needs a repaint, not a rebuild.

Highlighting and clicks. The selected word is the ring (``SELECTION_STYLE``);
a note's tokens use ``SPAN_STYLE``, also for a one-token note, as in the card.
The window is read-only: Shift+click (the two-click note span) and Cmd/Ctrl+click
(idiom) belong to the main editor and are ordinary clicks here, as today.
``TokenDecorations`` already takes block origins from
``documentLayout().blockBoundingRect``, so D4's activation of decorations here
needs no change to it; the part-of-speech, case and number mode layer is still
not used in this window.

Entry points and chrome. The window is opened by View > Full Translation
(Ctrl+Shift+F) and by the main toolbar's Full translation button, both through
``ViewMenu._show_full_translation``. Export PDF stays in this window's toolbar;
File > Export has no PDF item. The details dock is built like the main window's
(:ref:`adr_0029_chrome_dock_dialogs` D4), shares ``TokenDetailsSidebar`` with
``show_actions=False``, and defaults to the main dock's 350 px. The old window
sets Helvetica 16 on both editors; the Old English column is Junicode at 23 px
and the Modern English column is Inter (see the user decisions below).

Edit-mode guard (:ref:`adr_0029_chrome_dock_dialogs`). Opening this window is
not guarded, and double-click navigation to the main window only selects and
focuses a card that is already loaded; it never loads a section, so it cannot
delete a card being edited. If that ever changes to load a section it must call
``EditModeGuard.blocked`` first.

Theming (:ref:`adr_0026_visual_system`). New code sets no style sheet and no
QSS font rule; the QSS selectors for the old note row, banner and toolbar are
renamed with the classes, and the segmented switch is one new ``variant`` rule.
The hook for theme changes is ``on_theme_changed(palette)`` on
``ThemedWidgetMixin``, which ``OldEnglishTextEdit`` already is.

User decisions and the mockups (2026-12-10). The user chose, and the plan
records as decided: the Modern English column is Inter in the ``text_modern``
colour (the Old English column stays Junicode); the sentence tint stays the
accent tint, checked against a note span in the manual check; a selected note
in the footer uses an accent tint with normal text so its pill stays visible; a
search hit is a result (one stop per sentence column or per note, the first
occurrence is the Current Match), as in the main window; UI-state dataclasses
(``ChapterSlot``, ``StackHit``, ``Hit``) stay in ``oeapp/ui/full_translation/``
(:ref:`adr_0026_visual_system` D1 precedent); Esc clears the toolbar search
field; double-click navigation stays as today (loaded cards only). The two real
exports became tracked test fixtures, ``tests/fixtures/The_Battle_of_Maldon.json``
and ``tests/fixtures/The_Institutes_of_Polity_2.json``; the gate script and the
parity tests require them.

Column-match requirement. The two columns must present as one typeset page:
every Old English and Modern English block, prose and verse, takes the same
fixed line height (29 px), so the per-line pitch is identical, paragraph and
stanza tops align across the gutter and both columns, and a stanza's lines share
one grid. Inter's x-height at 18 px (9.81 px) is the closest match to Junicode
at 23 px (9.53 px), so the Modern English size is pinned at 18 px and may be
retuned only in the manual check. A rendered test compares the pitch for real
exports. D3's caesura treatment applies to the Modern English column too, the
gap computed from that column's own font.

Notes section. The design shows a bar below the text, 44 px high, that
expands to the per-sentence notes; the plan builds it as a Notes section:
collapsed by default, toggled from the bar and from the toolbar Notes button,
capped at 160 px with the rows scrolling inside, remembered across sessions in
``QSettings``, keyboard operable with accessible names. The mockups draw only
the collapsed bar, so the expanded look is derived from it.

Project info. In place of the link and of the old Project notes item, the
header has a Project info button that opens a read-only, non-modal dialog with
title, source, translator, project notes, and the created and last-modified
dates in a humanized form ("Created 3 days ago · Dec 7, 2026"). The project
record already has ``created_at`` and ``updated_at``, so there is no schema
change. The dialog is the single place for project notes; the Notes section
lists sentence notes only.

Differences between the mockups and this ADR, none of them adopted unless
stated. (a) The mockups set text in Gentium Book Plus, this application in
Junicode (amendment 2026-12-08). (b) The prose mockup sets Modern English at
15 px with line height 1.7 beside Old English at 20 px with line height 1.55;
the column-match requirement overrides that, and the verse mockup already uses
one 29 px line height for both columns. (c) The search counter sits inside the field
with the previous and next buttons, as drawn, but keeps the main window's
``n / m`` form rather than "1 of 2". (d) The Notes toolbar button carries a
count badge, adopted; it always shows the total number of sentence notes in the
project. (e) The document header has an "Edit details" link and a column header
strip ("Line" or a paragraph sign, Old English, Modern English); the strip is
adopted, the link is dropped because the window is view-only. (f) The mockup
notes dock is 300 px wide; the plan keeps the main dock's 350 px (approved).
(g) The mockup fills the current search
hit with the accent; ADR 0025's current-match style is kept. (h) Heading rows
are italic 12 px muted in the mockup; the heading roles of
:ref:`adr_0014_heading_sentences` govern. (i) Gutter 44 px and column gap 32 px
follow the verse mockup (the prose mockup has 34 px and 28 px); row spacing is
tuned in the manual check. (j) The verse mockup labels every fifth line; this
window labels the first line of each stanza, which coincides for five-line
stanzas such as Maldon.

Consequences. ``full_translation_window.py`` is 1918 lines (the figure in
Consequences above is 1924). Tests to rebase include
``tests/test_full_translation_window.py``, ``tests/test_highlight_layers.py``
and ``tests/test_token_details_sidebar.py``, the last two because they import
classes this work deletes.

Implementation notes
====================

Recorded when the work shipped (2026-12-10).

Gate numbers. First paint with lazy chapters, against the 1.0 s budget:
Institutes 0.720 s, Maldon 0.309 s, Cædmon 0.172 s, Seafarer 0.068 s, Beowulf
0.107 s, simulated Bede 0.159 s, simulated Chronicle 0.104 s, and a synthetic
5,000-row, 50-chapter project 0.784 s. All are under budget. The known
exception is a single 1,000-row chapter: 8.07 to 8.19 s first paint and about
2.3 s relayout. The largest real chapter has 230 rows, so this is accepted as a
limit rather than a defect.

Verse numbers. The first line of each stanza is labelled in the gutter. This
coincides with every fifth line for five-line stanzas such as Maldon. The
reading-text export (every fifth line) and the PDF (end of a stanza) keep their
own conventions.

Headings. A heading is one unmerged row: the Old English title sits in the
Old English column and the Modern English title in the Modern English column,
level with each other (amended 2026-12-10; previously one merged row). An
untranslated heading leaves the Modern English cell empty.

Fonts and pitch. Modern English is set in Inter and Old English in Junicode.
The columns match by fixing one 29 px line pitch in both, with the Modern
English size (18 px) chosen from an x-height measurement.

Lazy chapters. One table per chapter; a chapter is built only when it nears the
viewport, and an unbuilt chapter is a placeholder of estimated height. The
estimate is scaled by view mode and by row kind.

Eviction. At most 12 built chapters are kept. Chapters within one viewport of
the view, and the chapter holding the current search hit, are never evicted. An
evicted chapter becomes a placeholder of its real height, so nothing moves.

Search. The scan runs in 10 ms slices on a timer and can be cancelled by a new
query. It stops at 500 hits (shown as ``500+``). The last finished, uncapped
search is remembered, so repeating a query rebuilds nothing and extending it
scans only the chapters that had hits. A mode change invalidates that memo.

Related
=======

- :ref:`adr_0004_highlight_layers`, :ref:`adr_0018_details_dock_widget`,
  :ref:`adr_0025_current_match_and_aligned_reveal`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0027_sentence_card`,
  :ref:`adr_0028_inline_highlighting`, :ref:`adr_0029_chrome_dock_dialogs`.
