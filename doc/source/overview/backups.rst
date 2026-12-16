=======
Backups
=======

``Ænglisc Toolkit`` protects your work at two levels: whole-database
backups (all projects, automatic and manual), and per-project export/import
files you can use to move a single project between machines or keep as an
independent archive.

Database backups
=================

Automatic backups
------------------

Every 5 minutes, the application checks whether it's time to make an
automatic backup of the whole database. A backup is taken if the configured
interval has elapsed since the last one (or if no backup has been made yet).

- **How often**: every 12 hours (720 minutes) by default. Change this under
  **Preferences → Back up every** (30 to 1440 minutes, or 1 to 24 hours).
- **How many are kept**: the 5 most recent automatic/manual backups are
  kept; older ones are deleted automatically. Change this under
  **Preferences → Backups to keep** (1 to 25).

On Windows and Linux, open the dialog with **File → Settings...**.

The interval can be shown in hours only when it is a whole number of
hours; otherwise **Hours** is greyed out and a line under the field says
why. **Show backups folder** in Preferences opens the folder holding them.

Backups are also taken automatically before risky operations, such as
deleting a project or restoring another backup, so those actions can't
destroy data that wasn't already backed up.

Manual backups
---------------

Use **Tools → Backup Now** to create a backup immediately, regardless of
the automatic schedule. A confirmation dialog names the backup file and the
status bar reads **Backup created**. The backup counts toward the same
retention limit as automatic backups.

Listing existing backups
--------------------------

.. TODO: screenshot backups-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-backups-dialog.png
   :alt: The Backups window with a table of backups and a Close button.

Use **Tools → Backups...** to open a read-only table of every backup
currently on disk. The columns are **Backup Date/Time**, **File Size**,
**Migration Version**, **App Version** and **Projects** (the number of
projects and tokens the backup contains). You can sort by any column. The
window has only a **Close** button. To restore a backup, use **Restore...**.

Restoring a backup
--------------------

.. TODO: screenshot restore-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-restore-dialog.png
   :alt: The Restore Backup dialog with one backup selected in the table,
         and the OK and Cancel buttons.

Use **Tools → Restore...** to open the **Restore Backup** dialog. It lists
the backups with **Backup Date/Time**, **File Size**, **Migration Version**
and **App Version**. Select one and click **OK**. In order, the restore:

1. Refuses a backup whose database revision this build does not know
   (**Cannot Restore Backup**), since restoring it would leave the
   application unable to open its own database.
2. Asks you to answer **Yes** or **No** in a **Confirm Restore** prompt.
3. Takes a backup of the *current* database, so restoring is itself
   undoable.
4. Copies the selected backup file over the current database.

The application exits by itself after a successful restore; start it again
to continue.

Per-project backups
====================

Use **File → Export → Project file...** and **File → Import...** to save or
load a single project as a standalone file, independent of the automatic/manual
database backups above. This is useful for archiving a finished project,
sharing one project with someone else, or moving a project between
machines without copying the whole database.

Export writes a JSON file (optionally gzip-compressed, ``.json.gz``)
containing the project's metadata, its full chapter/section/paragraph
hierarchy, every sentence with its tokens and annotations, and any
project-scoped remembered annotations. The file also records the database
migration version it was exported from, so importing into a newer version
of the application can transform older data forward automatically. If a
project with the same name already exists, the import gives the new
project a distinguishing name (e.g. ``Project (1)``) rather than
overwriting it. If the file contains two remembered annotations with the
same partially normalized spelling, both are imported and the import
dialog names them. Delete one of them. Apply Remembered Annotations will
not use that spelling until you do.
