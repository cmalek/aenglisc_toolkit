==========
Annotation
==========

This page walks through annotating tokens and idioms. It's a condensed,
screenshot-illustrated version of the in-app **Annotation Guide**,
**Idioms Guide**, and **Incremental Annotation** help topics — press
**F1** in the app for the full reference with every field and edge case.
Remembered annotations have their own page:
:doc:`/overview/remembered_annotations`.

Annotating a single token
============================

.. TODO: screenshot annotate-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-annotate-dialog.png
   :alt: The Annotate dialog for a noun, with the word at the top and the
         Grammar section showing the part of speech list and the Apply
         preset button.

1. Select a word in the Old English text.
2. Press **Enter** or double-click the word to open the **Annotate**
   dialog. It is a single column: the word (or, for an idiom, its words)
   stays at the top, the buttons stay at the bottom, and in between are
   three sections, **Grammar**, **Meaning** and **Review**. On a small
   screen the sections scroll.
3. In **Grammar**, choose a part of speech, either from the dropdown or
   with a keyboard shortcut:

   ========  =================
   Key       Part of Speech
   ========  =================
   ``N``     Noun
   ``V``     Verb
   ``A``     Adjective
   ``R``     Pronoun
   ``D``     Determiner/Article
   ``B``     Adverb
   ``C``     Conjunction
   ``E``     Preposition
   ``I``     Interjection
   ``L``     Number
   ========  =================

4. Fill in the grammatical fields that appear under **Grammar** for that
   part of speech (case, number, gender, declension, verb class, and so on
   — see the in-app **Morphological Tag Reference** for the full set of
   codes).
5. Fill in **Meaning**, the same for every part of speech:

   - **Root** — the dictionary headword (e.g. ``sumor``)
   - **Root definition** — the dictionary meaning (e.g. "time, season")
   - **Sense in this instance** — the contextual sense (e.g. "season in
     this line")

6. Fill in **Review**:

   - **Confidence** — a 0–100% slider for how certain you are
   - **TODO (needs review)** — flag the annotation for later review

7. Click **Apply** or press **Enter** to save (**Ctrl+S** also works).
   **Clear all** empties every
   field in all three sections; **Cancel** or **Escape** discards your
   changes. However the dialog closes (Apply, Cancel, Escape or the
   window's close button), the word is no longer selected afterwards, so
   select a word again before pressing **Enter**.

.. TODO: screenshot annotate-dialog-review, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-annotate-dialog-review.png
   :alt: The Annotate dialog on a small screen, scrolled to the Meaning and
         Review sections, with the Confidence slider at 60%, TODO ticked
         and the footer buttons pinned at the bottom.

**Shift+click** does not select words for annotation: it starts a word
range for a note (see the in-app **Notes Guide**).

You don't have to fill in every field at once — see
:ref:`annotation-incremental` below.

.. _annotation-incremental:

Incremental annotation
========================

Annotation is iterative by design:

1. Start broad — tag just the part of speech across a whole sentence or
   passage.
2. Come back later and add grammatical detail (gender, case, verb class,
   etc.) as you firm up your reading.
3. For a genuinely ambiguous form, lower **Confidence** and set the
   **TODO** flag for later review, rather than guessing.

The Annotate dialog remembers your last-used values per part of speech,
so annotating a run of similar words (a string of nouns, say) gets faster
as you go — fill in the first fully, then adjust only what differs on the
rest. These remembered values last until you quit the app.

Presets
=======

For fields you fill in the same way over and over (a recurring noun
declension, a common verb tense), save them as a reusable **preset** and
apply them from the **Apply preset** menu instead of re-selecting each field — see
:doc:`/overview/presets` for the full walkthrough.

Multi-word idioms
=================

.. TODO: screenshot idiom-selection, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-idiom-selection.png
   :alt: Two adjacent words selected in the Old English text of a sentence
         card, ready for idiom annotation.

Use an idiom when meaning or grammatical function belongs to a phrase as a
whole, not to one head word.

1. In the Old English text (not edit mode), **Cmd/Ctrl+Click** a word to
   start an idiom range selection.
2. **Cmd/Ctrl+Click** additional words to extend the span.
3. Press **Enter** (or double-click a word in the span) to open the
   Annotate dialog for that span, and annotate it the same way as a single
   token — choose the part of speech that matches the *phrase's* role in
   the sentence, not just its head word.
4. Click **Apply** (or press **Enter**) to save.

Clicking any word that belongs to a saved idiom selects the whole idiom
span. To inspect an idiom's individual words, open the idiom's Annotate
dialog — the words are shown as clickable labels at the top — or select the
word's row directly in the token table. Clicking one of those words closes
the idiom dialog without saving and opens that word's own dialog.

.. TODO: screenshot annotate-dialog-idiom, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-annotate-dialog-idiom.png
   :alt: The Annotate dialog for an idiom, with the "Idiom:" header and the
         idiom's words shown as underlined, clickable buttons.

If a phrase is genuinely ambiguous, the idioms guide's advice is the same
as above: lower **Confidence** and mark **TODO**.

The Word details dock
=====================

.. TODO: screenshot annotation-sidebar, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-annotation-sidebar.png
   :alt: The main window with the Word details dock beside the sentences,
         showing the full annotation for a selected token and the book
         button outlined in light blue.

Selecting a token (in the text or in the token table) shows its full
annotation — every grammatical field, the root, meaning, sense, and
metadata — in the **Word details** dock beside the sentences
(**View → Word Details**, or **Ctrl+Shift+D**, shows or hides it). Use it to check a word's
morphology at a glance without re-opening the Annotate dialog, especially
useful while reviewing an idiom's individual words. **Edit annotation…**
at the bottom of the dock opens the same dialog.

.. TODO: screenshot view-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-view-menu.png
   :alt: The View menu open, listing Word Details with its Ctrl+Shift+D
         shortcut, Full Translation, View Logs and Reset Layout.

Next to **Edit annotation…** is a **⋯** button (tooltip "More word
actions"). Its menu repeats **Remember globally**, **Remember for
project**, **Propagate annotation** and **Force propagate meaning** (see
below), so you can use them without right-clicking in the text. The menu is
enabled when a token is shown and disabled for an idiom. The Word details
dock in the Full Translation window is read-only and has neither the
**Edit annotation…** button nor the **⋯** menu.

.. TODO: screenshot details-dock-actions, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-details-dock-actions.png
   :alt: The Word details dock with a token selected, showing the Edit
         annotation button and the open menu with Remember globally,
         Remember for project, Propagate annotation and Force propagate
         meaning.

Bosworth-Toller's Anglo-Saxon Dictionary Online
-----------------------------------------------

Note the book button in the dock's screenshot above, outlined in light blue. It contains an icon of a book.  Clicking this button will open your default browser to the search results for the value of **Root** on the `Bosworth-Toller's Anglo-Saxon Dictionary Online <https://bosworthtoller.com/>`_ website.

Remembered annotations
======================

When the same Old English spelling recurs often with the same reading,
save time by remembering it — right-click an already-annotated token and
choose **Remember globally** or **Remember for project**, then later use
**Tools → Apply Remembered Annotations** to batch-fill matching tokens
across the project in one undoable step. See
:doc:`/overview/remembered_annotations` for the full workflow, including
scopes, matching rules, and managing saved entries.

Propagating an annotation or meaning
=====================================

.. TODO: screenshot propagate-context-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-propagate-context-menu.png
   :alt: Right-click context menu on an annotated token, cropped to the
         menu, with "Propagate annotation" and "Force propagate meaning"
         outlined in yellow next to the Remember options.

Right-clicking a token also offers two one-shot, project-wide actions, next
to **Remember globally**/**Remember for project**. All four are greyed out
until the token has an annotation, and while a range of several words is
selected:

- **Propagate annotation** — copies this token's whole annotation (everything
  except its per-instance sense) onto every
  *other* token in the project with the same partially normalized spelling
  — but only into tokens that don't already have a meaningful annotation.
  It never overwrites existing work.
- **Force propagate meaning** — copies just this token's **Modern English
  meaning** onto every other annotation in the project whose root has the
  same partially normalized spelling, *even if those tokens already have a
  meaning set*. Use this when you've corrected or refined a root's meaning
  and want that correction to apply everywhere at once. It's disabled until
  the token has both a root and a Modern English meaning filled in.

Both actions show a confirmation dialog with the count of words updated,
or a line that no matching words were found. That count sentence includes
the one source spelling, with its length marks kept. Propagating ``gōd``
reads ``3 words updated to match gōd``. **Force propagate meaning** puts
the root's spelling in that same sentence. The dialog does not list the
words that changed. Both actions are undoable in one step with **Ctrl+Z**.

.. TODO: screenshot propagate-result-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-propagate-result-dialog.png
   :alt: The information dialog reporting how many words were updated to
         match the propagated spelling.

Propagation differs from :doc:`/overview/remembered_annotations` in one
way: it acts immediately on tokens already in the current project instead
of saving a template for future use. Both use partially normalized
spelling. That ignores case, eth and thorn, hyphens, and the dots on
``ċ`` and ``ġ``, and it keeps length marks, so ``gē`` does not match
``ge`` and ``gōd`` does not match ``god``. Because "Force propagate
meaning" can overwrite existing meanings, use it deliberately, and prefer
plain **Propagate annotation** when you only want to fill in tokens that
are still blank.

Copying and pasting an annotation
=================================

With a token selected in the Old English text, **Ctrl+C** (**Cmd+C** on
macOS) copies its annotation and **Ctrl+V** (**Cmd+V**) pastes it onto the
selected token. This works while the text is not in edit mode.

Undo
====

Annotation changes, idiom creation, and batch-applying remembered
annotations are all undoable with **Ctrl+Z** (redo: **Ctrl+Y** /
**Ctrl+Shift+Z**). Project-level destructive actions (like deleting a
project) are not — see :doc:`/overview/project_organization` for backups
and export as your safety net there.

Related topics
================

- :doc:`/overview/presets` — saving and applying grammatical field presets
- :doc:`/overview/remembered_annotations` — reusing whole annotations for
  recurring spellings
- :doc:`/overview/translation` — writing the translation and exporting
- :doc:`/overview/project_organization` — project structure, Settings, and
  backups
