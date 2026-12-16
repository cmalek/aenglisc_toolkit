.. _tooling__qtscreenshotter:

===============
qtscreenshotter
===============

What it is
==========

``qtscreenshotter`` is a command-line tool that retakes the screenshots used in
the documentation and the README. It runs the real application, puts it in the
state each screenshot shows, grabs that part of the screen, checks the result,
and copies good images into ``doc/source/_static/``.

It is installed with the repository. After ``uv sync`` the ``qtscreenshotter``
command is in ``.venv/bin``, and ``python -m qtscreenshotter.cli`` does the same
thing. Its design is recorded in :ref:`adr_0036_qtscreenshotter`.

Why it exists
=============

Every UI change can make a documentation image wrong, and retaking them by hand
is slow. Before the tool, nothing recorded which images exist, how big each one
should be, which project and sentence each one shows, or which have been retaken
since the last UI change. Releases waited on that work.

The tool keeps that knowledge in one file, the **Shot List**
(``doc/screenshots.toml``), and does the retaking from it. In this documentation:

Shot
    One image, described by one ``[[shot]]`` entry in the Shot List.

Shot List
    ``doc/screenshots.toml``: every Shot with its size, theme, project, scene
    and locator. See :doc:`shotlist`.

Scene
    A small Python function that drives the app to the state a Shot shows.
    Scenes live in ``qtscreenshotter/scenes/``.

Locator
    The chapter, section and sentence a Shot shows, with an optional ``expect``
    text that must appear in that sentence.

Snapshot
    A read-only copy of your real project database, taken at the start of each
    capture run. The tool works on the Snapshot and never on the live database.

Staging area
    ``.qtscreenshotter/staged/``. New images land here first and only move into
    the docs when they pass validation and you promote them.

How it works
============

A capture run has these steps. Each one is a separate piece of the code, so a
failure at one step is reported at that step.

.. list-table::
   :header-rows: 1
   :widths: 5 25 70

   * - #
     - Step
     - What happens
   * - 1
     - Read the Shot List
     - ``doc/screenshots.toml`` is parsed and validated. An unknown key, a
       duplicate id or file, or a composite that names a missing input stops the
       run before anything starts.
   * - 2
     - Select Shots
     - ``--only``, ``--page`` and ``--theme`` narrow the list. ``manual`` Shots
       are never selected. A composite pulls in its inputs.
   * - 3
     - Take a Snapshot
     - The live database is copied into ``.qtscreenshotter/scratch/`` with
       SQLite's online backup, opened read-only. See `Your data is not touched`_.
   * - 4
     - Start one worker per theme
     - The command itself never creates a GUI. It starts
       ``python -m qtscreenshotter.worker`` as a subprocess, once for the light
       theme and once for the dark theme if both are needed. A crash or a stuck
       dialog kills only the worker.
   * - 5
     - Run each scene
     - The worker opens the Shot's project, moves to its locator, sizes and
       places the main window, then runs the scene. A scene that opens a menu or
       dialog uses ``capture_while_open``, because those block in a nested event
       loop.
   * - 6
     - Grab the screen
     - The worker captures a rectangle of the real screen
       (``QScreen.grabWindow``), so menus and dialogs look as they do to a
       person. The result is exactly 2x the declared size.
   * - 7
     - Validate
     - Each staged image must be readable, not blank, and exactly 2x its
       declared size. A mismatch is a failed Shot. Images are never resized.
   * - 8
     - Build composites
     - A composite (the light/dark split image) is joined with Pillow from its
       staged inputs.
   * - 9
     - Promote (optional)
     - With ``--promote``, or with ``qtscreenshotter promote`` later, valid
       images are copied into ``doc/source/_static/``.

Your data is not touched
------------------------

Screenshots show real projects, and starting the app runs autosave, backups and
database migrations, so the tool never lets the app near the live database. The
command sets these environment variables to paths inside
``.qtscreenshotter/scratch/``:

- ``AENGLISC_TOOLKIT_DATA_PATH`` (logs and help runtime)
- ``AENGLISC_TOOLKIT_DB_PATH`` (the Snapshot; backups and the instance lock sit
  beside it)
- ``AENGLISC_TOOLKIT_CACHE_PATH`` (theme assets)

The worker also redirects ``QSettings`` into scratch. Before it opens anything it
checks that every one of those paths resolves under scratch, and exits if one
does not. That check is the guarantee, not a file comparison. As a courtesy the
tool also records the size and modification time of the live ``.db``, ``-wal``
and ``-shm`` files before and after a run and prints whether they changed.
That line is informational: with the real app open, its autosave changes them.

You can keep the app open while you capture. A live database that is newer than
the code (a "Newer Database" case) is reported by the worker with a distinct
message and does not hang the run.

Scratch is deleted at the end of every run and at the start of the next, so a
killed run leaves nothing behind. Scratch and staged images contain real project
data. ``.qtscreenshotter/`` is gitignored. Only images you promote into
``doc/source/_static/`` are ever committed.

Shot kinds
----------

``window``
    Captured from the running app by a scene. The default.

``composite``
    Built from two other Shots with Pillow. ``screenshot-themes.png`` is the
    light and dark main window joined at a seam.

``manual``
    Made by hand and never retaken. The two PDF pages are manual. The tool lists
    them in ``status`` so they are not forgotten.

Requirements and limits
-----------------------

- A visible macOS desktop. Capture cannot run headless or in CI.
- Screen Recording permission for the terminal that runs the command. Without it
  the capture comes back blank and the Shot fails with a message naming the
  permission.
- A screen whose ``devicePixelRatio`` is 2 (a Retina display). Otherwise every
  Shot fails with a message saying so.
- The region must fit the screen's available area. If it does not, that Shot
  fails with the needed and available sizes and the others still run.
- Do not use the machine during a run. A notification banner over the capture
  region cannot be detected.
- Output is not guaranteed pixel-identical between runs. Caret blink, animation
  and the pointer are suppressed on a best-effort basis.
- ``check`` and ``status`` need no display and never start the app.
- Scenes are hand-written code. ``status`` cannot tell whether a scene still
  reaches the state it was written for after a UI refactor. Look at the staged
  image before you promote.

Where things live
=================

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Path
     - Contents
   * - ``doc/screenshots.toml``
     - The Shot List. Committed.
   * - ``doc/screenshot_shotlist.md``
     - Prose table describing each Shot, for people. Committed. See
       :doc:`/runbook/screenshots`.
   * - ``doc/source/_static/screenshot-*.png``
     - The images the docs use. Committed.
   * - ``qtscreenshotter/``
     - The tool. ``cli.py`` is the entry point.
   * - ``qtscreenshotter/scenes/``
     - Scene functions, registered by name.
   * - ``qtscreenshotter/worker/``
     - The subprocess that runs scenes and grabs the screen.
   * - ``.qtscreenshotter/scratch/``
     - The Snapshot and isolated app state. Deleted after each run.
   * - ``.qtscreenshotter/staged/``
     - New images and per-run result files. Kept between runs, gitignored.
   * - ``.claude/skills/shot-list/``
     - The skill that edits the Shot List. See :doc:`shot_list_skill`.
