=======================
Remembered Annotations
=======================

Remembered annotations let you save a token annotation as a reusable
template and apply it later to matching tokens — useful when the same Old
English word appears many times with the same analysis and you don't want
to re-enter it repeatedly. (This is a companion to
:doc:`/overview/presets`, which reuses grammatical fields for a *part of
speech*; remembered annotations instead reuse a whole annotation for one
partially normalized *spelling*.)

.. note::

   The idea here is that as you become more proficient in Old English, you will start recognizing words that you know the morphology of on sight.  For example, you might start knowing on sight that ``wæs`` is the 3rd person singular past indicative of **wesan**, *to be*, and that **wesan** is an anomolous verb which takes a nominative object.  To save yourself from having to re-enter this annotation for each occurrence of ``wæs`` in your project, you can remember this annotation and apply it to other occurrences of ``wæs`` in your project with ``Tools → Apply Remembered Annotations``.

What gets remembered
=======================

Remembered annotations are **token-only** — they save the grammatical
fields and shared metadata you'd normally set on a token annotation: part
of speech, inflectional details, Modern English meaning, and root. They do
**not** remember idiom annotations, and they don't store per-instance
sense information, since sense is specific to one occurrence in context.

Matching
========

Remembered annotations match by partially normalized spelling.

- Capitalization is ignored, so ``Hē`` matches ``hē``.
- Eth and thorn match, so ``ðæt`` matches ``þæt``.
- Hyphens are ignored, and the dots on ``ċ`` and ``ġ`` are ignored, so
  ``ġe-wāt`` matches ``gewāt``.
- Length marks still count, so ``gē`` does not match ``ge``, and ``gōd``
  does not match ``god``.

The spelling shown in the list stays as it was first saved. Remembering
another casing updates that entry instead of adding a second one.

If one scope already has two entries with the same partially normalized
spelling, neither is applied. Remember refuses to pick one, and names both
spellings so you can delete one. See
:ref:`adr_0008_partially_normalized_spelling`.

Scopes
========

There are two remembered-annotation scopes:

- **Global** — available across all projects.
- **Project** — available only inside the current project.

If both a global and a project remembered annotation exist for the same
partially normalized spelling, the **project** one wins inside that
project. Those two are not a conflict.

Remembering an annotation from the text
==========================================

.. TODO: screenshot remember-context-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-remember-context-menu.png
   :alt: Right-click context menu on an annotated token, cropped to the
         menu, showing "Remember globally" and "Remember for project".

To save a token's current annotation as a remembered annotation:

1. In the Old English text area, right-click a token that already has an
   annotation.
2. Choose **Remember globally** to save it as a global remembered
   annotation, or **Remember for project** to save it only for the current
   project.

These options are greyed out until the token has an annotation to copy
from, and **Remember for project** also needs an open project. A message in
the status bar confirms what was remembered. The same actions are in the
**⋯** menu of the Word details dock (see :doc:`/overview/annotation`).

Managing remembered annotations
===================================

.. thumbnail:: /_static/screenshot-remembered-annotations-dialog.png
   :alt: The Remembered Annotations management dialog, showing a filter
         box, a Part of speech menu, and a table of entries (Token, POS,
         Summary, Root, Modern English) with New/Edit…/Delete/Close
         buttons.

.. TODO: screenshot remembered-project-window, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-remembered-project-window.png
   :alt: The Project Remembered Annotations window with a part of speech
         filter applied, showing a populated Summary column.

Use the **Tools** menu to manage remembered annotations directly:

- **Tools → Global Remembered Annotations...**
- **Tools → Project Remembered Annotations...**

The two windows are titled **Global Remembered Annotations** and
**Project Remembered Annotations**, and share one layout. A help line under
the heading explains the scope. The heading reads "Remembered annotations"
in both windows. In the global window the help line reads "Shared by every
project. Applied when you choose Tools → Apply Remembered Annotations." In
the project window it reads "All
remembered annotations (Project and Global) are applied when you choose
Tools → Apply Remembered Annotations."

The table has five columns:

- **Token** — the spelling the entry matches.
- **POS** — the part of speech, as a coloured badge. The badge colours
  match the colours used to highlight tokens in the text.
- **Summary** — only the qualifiers, such as declension, gender, or case
  and number. The part of speech has its own column, so it is not repeated.
- **Root**.
- **Modern English**.

Filtering and sorting
---------------------

The box at the top ("Filter by token, root or meaning…") narrows the list
as you type. It looks at the Token, Root and Modern English columns only —
not Summary, and not the part-of-speech letter. Matching ignores
capitalization and folds diacritics and ``æ``/``þ``, so typing ``aer``
finds ``ǣr`` and typing ``aethele`` finds ``æþele``. Hyphens and the dots
on ``ċ`` and ``ġ`` are ignored as well. This only changes what you see;
matching and applying still use the stricter rules above.

The **Part of speech** menu limits the list to one part of speech. It
combines with the text filter, so an entry must pass both to be shown. If
nothing passes, the window says "No entries match the filter." A scope with
no entries at all says "No remembered annotations in this scope."

In the filter box, the **Up** and **Down** arrow keys move the selection in
the table.

Click a column header to sort by that column (Token ascending by default);
click again to reverse the order.

Actions and keys
----------------

From the window you can:

- **+ New** — create an entry by typing the token spelling it should match.
  The prompt asks for that spelling, not an exact copy of one token.
  Then fill in its annotation in the same dialog used for regular token
  annotation, titled **Remember Annotation** (see below). If that spelling is already remembered in the scope, the
  existing entry opens for editing and keeps the spelling already saved.
  If two entries already share that spelling, the dialog names both and
  does not save a third.
- **Edit…** (or press **Enter**, or double-click a row) — reopen the
  selected entry's annotation for changes.
- **Delete** — remove the selected entry, after a confirmation.

Press **Esc** once to clear the filter, and again to close the window. The
**Close** button also closes it.

The Remember Annotation dialog
------------------------------

.. TODO: screenshot remember-mode-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-remember-mode-dialog.png
   :alt: The Remember Annotation dialog for the token wæs, with the
         Confidence, TODO and Sense controls and the preset buttons
         disabled.

**+ New** and **Edit…** open the Annotate dialog in Remember mode. Its
window title is **Remember Annotation: <token>**. **Confidence**, **TODO**
and **Sense in this instance** are switched off, because a remembered
annotation does not store them, and **Apply preset** and **Save as
preset** are disabled too.

Applying remembered annotations
===================================

.. TODO: screenshot apply-remembered-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-apply-remembered-menu.png
   :alt: The Tools menu open with "Apply Remembered Annotations"
         highlighted, shown under the current menu bar.

To apply remembered annotations across the current project:

1. Choose **Tools → Apply Remembered Annotations**.
2. The app finds every token in the project whose partially normalized
   spelling matches a remembered entry visible to that project (global
   entries, plus any project-scoped entries, with project entries taking
   precedence).
3. Matching tokens that are safe to auto-fill are updated in a single
   batch.
4. When the run finishes, a summary dialog titled **Apply Remembered
   Annotations** appears. It reports how many tokens were updated. When
   some tokens already had an annotation, it says how many were skipped.
   When remembered spellings conflict, it names those saved spellings and
   does not apply those entries. When nothing matched, it says so. The
   dialog reports counts. It does not list each token.

.. TODO: screenshot apply-remembered-result, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-apply-remembered-result.png
   :alt: The Apply Remembered Annotations summary dialog showing the
         updated and skipped counts.

With no project open, the menu item shows a "No project open" warning.

The app never blindly overwrites an existing annotation — tokens that
already contain meaningful annotation data are skipped, so it's safe to run
this repeatedly as you add new remembered entries.

Undo support
============

Applying remembered annotations is undoable as a single batch operation:
**Ctrl+Z** undoes the whole batch apply, and redo (**Ctrl+Y** /
**Ctrl+Shift+Z**) restores it. This makes it safe to try applying
remembered annotations and roll back if the result isn't what you wanted.

When to use remembered annotations
==================================

Remembered annotations work best when:

- the same spelling repeats often with a stable reading, including
  differences of case, eth and thorn, hyphenation, or consonant dots,
- you want a project-specific override for one spelling, or
- you've settled on a stable annotation for a common form.

.. important::

   Do be careful when remembering annotations for words that can legitimately take different analyses in different contexts.  Examples of words that are not good candidates for remembered annotations are:

   - ``hild``  This is a feminine noun that takes two entirely different meanings in different contexts.  In poetry, it can take the meaning of *war, battle*, but in other places it can take the meaning of *safe-keeping, safety, preservation*.  So this would not be a good candidate for a remembered annotation.
   - ``brocen`` This is a past participle which can come from either **brūcan**, *to make use of*, or **brecan**, *to break*.  Again, not disambiguated enough globally to be a good candidate for a remembered annotation.

Related topics
==============

- :doc:`/overview/annotation` — annotating tokens and idioms
- :doc:`/overview/presets` — saving and applying grammatical field presets
