===========
Translation
===========

This page covers writing the Modern English translation, notes, the Full
Translation reading view, exporting, and search. It condenses the in-app
**Notes Guide**, **Full Translation Window**, **Export Formatting**,
**Project Export/Import**, and **Search Guide** help topics — press
**F1** in the app for the full reference.

Editing the Old English text
============================

Occasionally, the source text itself needs a correction.  When this happens, you can edit the Old English text directly in the sentence card.

To do this, select the sentence and click the pen icon (**Edit Old English**) in its header, choose it from the **Edit** menu, or press **Ctrl+E** (**Cmd+E** on macOS). This hides the pen and note icons and shows
**Save**/**Cancel** in their place. Make your change, then click **Save** to commit it (undoable) or **Cancel** (or **Esc**) to discard it —
either way the original buttons return. Editing re-tokenizes the sentence, so
annotations on unaffected tokens are kept and note/idiom spans are adjusted
automatically — a note or idiom whose range is entirely deleted is removed with
it.

While you edit the Old English, navigation and search are paused. The app
flashes the sentence and explains why in the status bar until you save or
cancel.

Writing the translation
=======================

Each sentence card has a ``Modern English translation`` field below its ``Old
English text`` field. Type your translation there; it autosaves as you work. Click the field to start typing.

Notes
=====

.. TODO: screenshot notes, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-notes.png
   :alt: A sentence card with a numbered note pill after a word span and
         the note text in the sentence's Notes section.

Attach explanatory commentary to any span of words:

1. Click the first word of the span, then **Shift+Click** the last word
   (Shift-click the same word twice for a one-word note).
2. Click the note icon (**Add Note**) in the header of the selected sentence, or press **Ctrl+Shift+N**.
3. Type the note text and click **Save**.

Note references in the Old English text appear as small numbered pills after the
last word in their span, and the related note is listed in full under the
sentence's ``Notes`` section. Click a listed note to highlight its words in the
text; double-click it to edit or delete.  Numbering, highlighting, and span
adjustment (when the underlying words change) are all automatic.

To edit a note, double-click the note in the Notes section, update the note, and click the **Save** button.

To delete a note, double-click the note in the Notes section and click the **Delete** button.

The Full Translation window
===========================

.. TODO: screenshot full-translation, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation.png
   :alt: The Full Translation window in Side by side view, with line numbers
         in the gutter, Old English and Modern English columns, and the
         toolbar above.

Open it with **View → Full Translation** (**Ctrl+Shift+F**) or the
**Full translation** button in the main toolbar. It is a focused,
project-wide reading view. You cannot edit text in it.

The text is one table per chapter. From left to right:

- A gutter with paragraph numbers in prose and verse line numbers in verse.
- The Old English column.
- The Modern English column.

The whole window is one scroll area with one scroll bar. Each Old English
row sits level with its Modern English row, including after you resize the
window. In verse, the pause in the middle of a line (the caesura) shows as a
gap.

.. TODO: screenshot full-translation-verse, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation-verse.png
   :alt: The Full Translation window on a verse chapter, with verse line
         numbers in the gutter and a gap at each caesura.

A pinned header above the text shows the title, source, and translator, and
holds the **Project info** button.

.. TODO: screenshot project-info, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-project-info.png
   :alt: The Project info dialog opened from the Full Translation window.

Choosing what to show
---------------------

The switch in the toolbar has three settings: **Old English**,
**Side by side**, and **Modern English**. The window opens in **Side by
side** each time.

.. TODO: screenshot full-translation-modes, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation-modes.png
   :alt: Three crops of the toolbar switch showing Old English, Side by side,
         and Modern English as the active setting.

Searching
---------

Type in the toolbar search field to highlight matches in the text and in the
notes. The counter shows the position and total, such as ``2 / 7``. The
Current Match is orange and underlined; the other matches are yellow. Press
**Enter** or the down arrow button for the next match, and **Shift+Enter** or
the up arrow button for the previous one. **Esc** clears the search. In the
**Old English** or **Modern English** setting, only the visible column is
searched.

.. TODO: screenshot full-translation-search, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation-search.png
   :alt: The Full Translation window with a search term typed, the counter
         at 2 / 17, the Current Match in orange and the others in yellow.

Notes
-----

The **Notes** button in the toolbar shows how many notes the project has.
Click it to expand or collapse the Notes section at the bottom of the window.
Clicking a note pill in the text also expands it. Click a listed note to
select it and scroll its sentence into view; click it again to clear the
selection.

.. TODO: screenshot full-translation-notes, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation-notes.png
   :alt: The Full Translation window with the Notes section expanded, note
         pills in the text, one note selected, and the Notes button with its
         count badge.

Word details
------------

Click a word to show its annotation in the **Word details** dock. The dock is
read-only. The **Word details** button in the toolbar shows or hides it, and
you can drag it by its title bar to detach it as a floating window.
Double-click a word to jump back to that sentence in the main editor.

.. TODO: screenshot full-translation-details-dock, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-full-translation-details-dock.png
   :alt: The Word details dock open beside the text with a word selected,
         and a second view with the dock detached.

The **Export PDF** button in the toolbar exports the project to PDF (see
below).

.. TODO: screenshot export-pdf-button, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-export-pdf-button.png
   :alt: The Full Translation toolbar with the Export PDF button highlighted.

Exporting
=========

.. TODO: screenshot pdf-glossary, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-pdf-glossary.png
   :alt: A page from an exported PDF showing the two-column glossary.

There are five exports, each for a different purpose. Four are under
**File → Export**:

.. TODO: screenshot file-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-file-menu.png
   :alt: The File menu open with the Export submenu expanded, listing
         Project file, Old English, Translation, and DOCX.

.. list-table::
   :header-rows: 1

   * - Export
     - Where
     - Use it for
   * - DOCX
     - File → Export → DOCX... (**Ctrl+Shift+E**)
     - A formatted Word document — annotations as superscripts/subscripts
       on the Old English text, translation below.  This is meant for exporting to a word processor for further editing.
   * - Old English text
     - File → Export → Old English...
     - The Old English reading text as a UTF-8 ``.txt`` file.
   * - Translation text
     - File → Export → Translation...
     - The Modern English translation as a ``.txt`` file.
   * - PDF
     - Full Translation window → **Export PDF**
     - A publication-style, landscape, side-by-side layout with real
       footnotes and an auto-generated glossary. Built with a bundled
       LaTeX (Tectonic) pipeline. A progress dialog with a **Cancel**
       button shows while it compiles, and the PDF opens when it finishes.
   * - JSON
     - File → Export → Project file...
     - A complete, re-importable copy of one project — for sharing,
       backing up a specific project, or moving it between machines. See
       :doc:`/overview/backups` for the difference between
       this and an automatic Backup.

The PDF's glossary groups one entry per unique root + part-of-speech pair,
merging duplicate senses and showing verb classifiers like ``[impers]``,
``[intrans]``, or ``(+ inf)`` where relevant — it's built entirely from
your annotations, so a more complete annotation pass produces a richer
glossary.

The two ``.txt`` items are disabled when the project has nothing to export.

To bring a JSON export back in, use **File → Import...**; the app
handles both plain ``.json`` and gzip-compressed ``.json.gz`` files, and
resolves a project-name collision by renaming the import.

Search
======

Use the search bar at the top of the main window (or the toolbar search
in the Full Translation window). Choose a scope — **OE Text**, **ModE
text**, **Notes**, or **All** — with the scope chip in the field. Typing
shows the first match; press **Enter** to focus the current match,
**N**/**Shift+N** for next/previous, and **Ctrl+F** to move to the field. The
counter shows the position and total. Old English matching is
diacritic- and case-insensitive and partial, so ``cyn`` matches
``cyning``.

Related topics
================

- :doc:`/overview/annotation` — annotating tokens and idioms
- :doc:`/overview/project_organization` — backups, Settings, and project
  structure
- :doc:`/overview/backups` — backups and restore