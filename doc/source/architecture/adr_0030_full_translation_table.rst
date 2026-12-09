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

Related
=======

- :ref:`adr_0004_highlight_layers`, :ref:`adr_0018_details_dock_widget`,
  :ref:`adr_0025_current_match_and_aligned_reveal`.
- :ref:`adr_0026_visual_system`, :ref:`adr_0028_inline_highlighting`,
  :ref:`adr_0029_chrome_dock_dialogs`.
