========
Projects
========

Starting a new project
=========================

.. TODO: screenshot new-project-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-new-project-dialog.png
   :alt: The New Project dialog, showing Project Title, Source,
         Translator, and Notes fields, and the Old English text input
         method selector.

**File → New Project...** (**Ctrl+N**) opens the **New Project** dialog.
Fill in:

- **Project Title:** — required
- **Source:** — the bibliographic origin of the text (edition, manuscript,
  anthology, etc.); multi-line
- **Translator:** — pre-filled with your system username, editable
- **Notes:** — free-form project-level notes (not the same as a per-word
  Note; see :doc:`/overview/translation`); multi-line

Loading the Old English text
===============================

The same dialog includes an **Input Method** choice:

- **Paste in text** — paste or type directly into the **Old English
  Text:** box.
- **Import from file** — browse to a file. Supported formats: ``.txt``,
  ``.xml``, ``.tei``, ``.md``.

Click **OK** to create the project. Your text is automatically split into
sentences and tokenized, ready for annotation.

Opening a project
=================

.. TODO: screenshot open-project-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-open-project-dialog.png
   :alt: The Open Project dialog listing several projects, with the search
         box and sort menu at the top and the + New project and Open buttons
         at the bottom.

**File → Open Project...** (**Ctrl+O**) opens the **Open Project** dialog.
Type in the search box to filter the list by project name. **Up** and
**Down** in the search box move the selection. The sort menu orders the
list by **Date modified**, **Date created** or **Name**. Select a project and
click **Open**, or double-click it. **+ New project** closes the dialog and
opens the **New Project** dialog.

Adding more text to an existing project
==========================================

Use **Edit → Append OE text...** to open the same paste-or-file input
(the **Append OE Text** dialog) and add more text onto the end of the
current project without starting over.

Editing project metadata later
==================================

Use **Edit → Edit Project...** to change the title, source, translator,
or notes after creation. The dialog has four fields:

- **Title** (required): **Save** stays greyed out while the title is blank.
- **Source**: where the text comes from. Press **Enter** to add a line.
- **Translator**: who made the translation.
- **Notes**: free-form notes about the project. Press **Enter** to add a
  line.

Press **Cmd+Enter** (macOS) or **Ctrl+Enter** to save from any field. In
**Title** and **Translator**, **Enter** also saves. **Cancel** or **Esc**
closes the dialog without saving.

.. TODO: screenshot edit-project-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-edit-project-dialog.png
   :alt: The Edit Project dialog with the Title, Source, Translator and
         Notes fields, a help line under Source, and Cancel and Save
         buttons.

A help line under **Source** says that the text appears under the title in
the full translation and in exported PDFs.

Deleting a project
==================

**File → Delete Project...** removes a project from the database. The app
first makes an automatic database backup and cancels the deletion if that
backup fails. It then opens the **Delete Project** dialog, which lists your
projects with a search box. Select a project, then choose:

- **Delete**, which asks you to confirm in a **Confirm Deletion** prompt
  (the default answer is **No**).
- **Export & Delete**, which first asks where to save the project as a
  JSON file and deletes the project only if the export succeeds.

Deletion cannot be undone from inside the app. To get the project back,
restore the backup (see :doc:`/overview/backups`). If you delete the project
that is open, the app opens the **Open Project** dialog, or the **New
Project** dialog when no projects remain. Deleting is refused while a
sentence is in Old English edit mode.

Next steps
============

- :doc:`/overview/project_organization` — chapter/section structure,
  Settings, backups
- :doc:`/overview/annotation` — annotating the text you just loaded
