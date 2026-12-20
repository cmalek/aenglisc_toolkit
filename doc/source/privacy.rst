==============
Privacy Policy
==============

*Effective 2026-12-19.*

``Ænglisc Toolkit`` is a desktop application that works on your own computer.
It has no accounts, no advertising, no analytics, no usage tracking and no
crash reporting, and it never checks for updates. The developer receives no
data from the app. This page describes what the app stores on your computer
and the few times it contacts anything else.

What the app stores on your computer
====================================

Everything you create stays in files on your own computer:

- **Your projects.** The Old English source text, annotations, notes,
  translations, headings and settings you enter, in a local database.
- **Backups.** The app makes automatic copies of that database.
- **Logs.** Technical records of what the app did, such as a backup finishing
  or an error. They can contain file paths. Old logs are deleted automatically
  after a few weeks.
- **Preferences.** Your theme and window layout, kept in your operating
  system's normal place for application settings.
- **Failed PDF exports.** If a PDF export fails, the app keeps the LaTeX source
  and its log next to where you chose to save the PDF, so you can see what went
  wrong. Nothing is sent anywhere.

Where the files are
-------------------

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Platform
     - Data folder (projects, backups and logs)
   * - macOS
     - ``~/Library/Application Support/Ænglisc Toolkit``
   * - Windows
     - ``%LOCALAPPDATA%\Ænglisc Toolkit``
   * - Linux
     - ``~/.local/share/Ænglisc Toolkit``

What leaves your computer
=========================

Nothing leaves your computer on its own. The app contacts no server, and
making a PDF works offline using a copy of the typesetting software and its
files that come with the app.

Only your own actions send anything outside the app:

- **Dictionary lookup.** Choosing to look up a word opens the Bosworth-Toller
  Anglo-Saxon Dictionary website in your web browser. The Old English root
  word you looked up is part of that web address, with hyphens removed. No
  other part of your project is included. That website's own privacy practices
  apply.
- **Links in Help.** A link to a web page opens in your web browser. The page
  you visit applies its own policies.
- **Exports and backups you make.** Project, text, translation and Word files
  are saved where you choose. Who receives them is up to you.

The developer does not sell, rent or share your data, because the developer
never has it.

Third parties
=============

The way you get the app and this documentation involves other services that
keep their own records under their own policies:

- **Microsoft Store** (Windows) and **GitHub Releases** (macOS), where you
  download the app.
- **Read the Docs**, which hosts this documentation.

Removing your data
==================

Your data is only in the data folder above. To remove everything, quit the app
and delete that folder.

.. note::

   On Windows, uninstalling the app does **not** delete this folder, and
   Windows' *Reset* option for the app does not clear it. This is deliberate:
   it keeps your projects safe when the app is updated or reinstalled. Delete
   the folder yourself if you want your data gone.

Children
========

The app is a study and research tool for Old English. It does not ask for or
collect personal information from anyone, of any age.

Changes
=======

If this policy changes, this page is updated and the effective date above
changes. Earlier versions are in the
`project history <https://github.com/cmalek/aenglisc_toolkit/commits/master/doc/source/privacy.rst>`_.

Questions
=========

Ask on the project's
`issue tracker <https://github.com/cmalek/aenglisc_toolkit/issues>`_.
