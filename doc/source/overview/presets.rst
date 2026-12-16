========================
Annotation Presets
========================

A preset is a named, saved set of grammatical field values for one part of
speech — for example, "Weak Masc Nom Sg" for nouns, or "3rd Sg Present
Indicative" for verbs. Presets let you fill in the repetitive grammatical
fields of an annotation from one menu instead of re-selecting them every
time, and are a companion to :ref:`annotation-incremental` and
:doc:`/overview/annotation`'s remembered annotations — remembered
annotations reapply a whole annotation to a recurring *spelling*, while
presets reapply just the grammatical fields to any word of the same part of
speech.

Presets are supported for **Noun, Verb, Adjective, Pronoun, and Article**
only. Adverbs, Prepositions, Conjunctions, Interjections, and Numbers have
too few fields (0–1) for a preset to save any real effort, so they're
intentionally left out.

Applying a preset while annotating
=====================================

.. TODO: screenshot apply-preset-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-apply-preset-menu.png
   :alt: The Annotate dialog with Noun chosen and the Apply preset menu
         open, listing two presets, a separator and Manage presets.

1. Open the annotation modal for a token (see :doc:`/overview/annotation`)
   and choose its part of speech.
2. In the **Grammar** section, click **Apply preset ▾** on the **Preset**
   row. The menu lists the presets for that part of speech by name, then a
   separator, then **Manage presets…**, which opens the preset manager
   (see below). The button is disabled until a part of speech is chosen.
3. Choose a preset to fill in its saved field values at once. Only fields
   the preset actually sets are applied — fields it
   left blank are untouched, so you can layer a preset on top of values
   you've already entered.
4. Continue filling in whatever the preset didn't cover (root, meaning,
   confidence, etc.), then **Apply** the annotation as usual.

The menu lists only the presets for the chosen part of speech, since a
preset is always specific to one part of speech. **Apply preset** is also
disabled while you edit a remembered annotation.

Saving a preset from the annotation modal
============================================

.. TODO: screenshot save-as-preset-button, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-save-as-preset-button.png
   :alt: The footer of the Annotate dialog with the "Save as preset" button
         next to Clear all, and the POS Presets save window beside it
         showing a Name field and the preset's fields.

While annotating, once you've chosen a supported part of speech, the
**Save as preset** button in the dialog footer (after **Clear all**)
becomes enabled. Clicking it opens the **POS Presets** window in a
single-form save mode, pre-loaded with the values currently in the form:

1. Enter a name for the preset (must be unique for that part of speech).
2. Adjust any fields if needed.
3. Click **Save** to store it for reuse, or **Cancel** to discard.

The **Save as preset** button is disabled while editing a remembered
annotation, since remembered annotations already capture a full field set
for a specific spelling.

Managing presets
===================

.. TODO: screenshot pos-presets-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-pos-presets-dialog.png
   :alt: The POS Presets management dialog, showing one tab per supported
         part of speech with a preset list, detail form, and
         New/Edit/Delete/Clear/Save buttons.

Use **Tools → POS Presets...** to open the full preset management dialog.
It has one tab per supported part of speech. Each tab has:

- A **list** of existing presets for that part of speech.
- **New**, **Edit**, and **Delete** buttons for the selected preset (Delete
  asks for confirmation).
- A **detail form** with a **Name** field and the grammatical fields for
  that part of speech, plus **Clear** (empties the form) and **Save**
  (creates or updates the preset) buttons.

The window also has a **Close** button. Select a preset in the list and
click **Edit** to load it into the detail form.

.. TODO: screenshot presets-manage-edit, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-presets-manage-edit.png
   :alt: The POS Presets window on the Verb tab with a preset selected and
         Edit clicked, so the detail form shows the preset's values.

Preset names must be unique within a part of speech, but the same name can
be reused across different parts of speech.

Presets are stored in the local database (not per-project), so they're
available across every project and included in :doc:`/overview/backups`
like the rest of your data — they are **not** included in a per-project
export/import file, since they're independent of any one project.

Related topics
================

- :doc:`/overview/annotation` — annotating tokens and idioms
- :doc:`/overview/backups` — how presets are backed up
