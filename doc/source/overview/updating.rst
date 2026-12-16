=========
Updating
=========

Getting a new version
=======================

``Ænglisc Toolkit`` has no auto-update mechanism yet — update the same way
you installed it:

- **Packaged app (macOS)**: download the latest ``.dmg`` from the
  `Releases page <https://github.com/cmalek/aenglisc_toolkit/releases>`_ and
  drag it into **Applications** again, replacing the old copy. See
  :doc:`/overview/installation`.
- **From source**: ``git pull`` the latest changes, then run ``uv sync`` to
  pick up any dependency changes, before launching the app again.

Your database (all projects, settings, and backups) lives outside the
application bundle, so updating never touches your data directly — only
the database migration step described below does.

Upgrading to 1.3.2: what moved
================================

Version 1.3.2 reorganizes the window. If you used an earlier version, this
is where things went:

- The **Project**, **Sentence** and **Window** menus are gone. Project
  actions are under **File**, including **Import...** and the **Export**
  submenu. Sentence actions and **Edit Project...** are under **Edit**.
  Window and panel actions are under **View**.
- The Chapter and Section drop-downs are now a breadcrumb at the left of the
  toolbar, and the **Go** menu steps between sections and chapters. With
  only one chapter, the breadcrumb shows ``Project / Section ▾``.
- DOCX export is under **File → Export → DOCX...**.
- Junicode replaces the DOE font for Old English text.

.. TODO: screenshot edit-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-edit-menu.png
   :alt: The Edit menu open, showing Edit Project, Append OE text and the sentence actions with their shortcuts.
   :title: The Edit menu

Database migrations
=====================

Each release may include schema changes to the local database (adding
fields, tables, etc.). These are handled as **migrations**, which run
automatically the next time you launch the application after an update — no
separate command required.

What happens on startup
--------------------------

1. **Check for pending migrations.** If the database is already at the
   current version, the application starts normally and nothing else in
   this section applies.
2. **Backup first.** Before applying any migration, the application makes a
   full backup of the database (the same kind of backup described in
   :doc:`/overview/backups`).
3. **Apply the migrations.**
4. **On success**, the pre-migration backup is kept and a second backup of
   the migrated database is added. Both appear in the **Tools → Restore...** list and count
   toward the retention limit. The application then starts normally.
5. **On failure**, the application:

   - Restores the database from the backup taken in step 2, so your data is
     back exactly as it was before the update (if the automatic restore
     fails, see below).
   - Shows a **Migration Failed** dialog with the full exception trace, and
     buttons to **Save Stack Trace** to a file or **Copy to Clipboard**.
     Please attach this trace when
     `filing an issue <https://github.com/cmalek/aenglisc_toolkit/issues>`_
     so the migration can be fixed.
   - Exits the application once you close the dialog. Since your database
     was restored to its pre-migration state, it's safe to keep using the
     previous version of the application (the dialog tells you which
     application version the restored backup was made with) until a fix is
     available.

A failed migration is rolled back automatically before you see the failure
dialog, so you end up fully on the new version or fully back on the old one.
If the automatic restore also fails, the dialog says so, shows the path of the
pre-migration backup, and lists the steps to restore it by hand: close the
application, rename the broken database aside (add ``.broken``), move or delete
its ``-wal`` and ``-shm`` files if they exist, then move a copy of the backup
into the database's folder under the database's original name. Leftover
``-wal``/``-shm`` files would otherwise be replayed onto the backup. Do not use
the database until you have done that.

.. important::

  If the update fails, look at the **Migration Failed** dialog for the full exception trace -- this will tell you the version of the application that was running when the backup was made.  You can then download that version from the `Releases page <https://github.com/cmalek/aenglisc_toolkit/releases>`_ and install it manually to get back to a working version of the application.