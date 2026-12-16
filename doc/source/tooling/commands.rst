.. _tooling__commands:

========
Commands
========

.. code-block:: text

   qtscreenshotter [--shotlist PATH] [--repo PATH] [--log-format {text,json}] COMMAND ...

Global options
==============

``--shotlist PATH``
    The Shot List. Default ``doc/screenshots.toml``. A relative path is resolved
    against ``--repo``.

``--repo PATH``
    The repository root. Default is the current directory. Paths such as
    ``doc/source/_static`` and ``.qtscreenshotter`` are relative to it.

``--log-format {text,json}``
    ``text`` (default) prints readable lines. ``json`` prints one JSON object per
    line, which is easier to parse in a script.

Global options go before the command name.

Exit codes
==========

.. list-table::
   :header-rows: 1
   :widths: 10 90

   * - Code
     - Meaning
   * - 0
     - Success.
   * - 1
     - The command ran and found a problem: ``check`` had any finding, ``capture``
       had a failed Shot or selected nothing, or the Shot List could not be
       loaded, or ``bootstrap`` found the file already there.
   * - 2
     - Bad command-line arguments, or a command with no handler.

check
=====

.. code-block:: shell

   qtscreenshotter check

Validates the Shot List against the docs and the image files. It starts no app
and needs no display. It reports one line per finding and exits 1 if there is
any, including findings that were already there, so read the list and compare it
with what you changed.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Finding code
     - Meaning
   * - ``unregistered-reference``
     - A doc or the README references a ``screenshot-*.png`` that has no Shot.
   * - ``orphan-file``
     - A ``screenshot-*.png`` is in ``_static`` with neither a Shot nor a
       reference.
   * - ``unreferenced-entry``
     - A Shot that no doc references and that is not another Shot's input. The
       light and dark inputs of a composite are fine.
   * - ``unknown-scene``
     - A window Shot names a scene that is not registered.
   * - ``missing-image``
     - A Shot (other than manual) has no PNG.
   * - ``size-mismatch``
     - The PNG's pixel size is not 2x the declared size.

Use it after every edit to the Shot List and every change to a doc image
reference.

status
======

.. code-block:: shell

   qtscreenshotter status

Prints one line per Shot with a state. No display needed.

``fresh``
    The image is newer than everything it depends on.

``stale``
    The image is older than the latest change to its scene file, to
    ``doc/screenshots.toml``, or to anything under ``oeapp/ui/`` or
    ``oeapp/themes/``. A change's time is its latest commit time, or the file's
    modification time if it has uncommitted edits, so work in progress marks
    Shots stale. Because the Shot List counts, any edit to
    ``doc/screenshots.toml`` makes every Shot stale until its image is retaken or
    re-verified with ``capture`` and ``promote``. Treat stale as a prompt to
    look, not proof that the image is wrong.

``missing``
    There is no PNG.

``needs-scene``
    A window Shot has no registered scene, so the tool cannot retake it. This
    is the list of what is left to automate.

``manual``
    Made by hand and never retaken.

capture
=======

.. code-block:: text

   qtscreenshotter capture [--only ID ...] [--page PAGE] [--theme {light,dark}]
                           [--promote] [--accept-size] [--db PATH]

Retakes Shots into ``.qtscreenshotter/staged/`` and validates them. Needs a
visible desktop and Screen Recording permission. With no filter it covers every
Shot that is not manual.

``--only ID [ID ...]``
    Only these Shot ids. An unknown id is an error. Naming a composite also
    captures its inputs in both themes.

``--page PAGE``
    Only Shots whose image is used by a doc whose path contains ``PAGE``. For
    example ``--page translation`` matches ``overview/translation.rst``. This
    answers "I changed this page, which Shots do I retake?".

``--theme {light,dark}``
    Only Shots of that theme. A composite is kept only if you also name it with
    ``--only``.

``--promote``
    After validating, copy valid images into ``doc/source/_static/``.

``--accept-size``
    When a captured image is the wrong size, rewrite ``width`` and ``height`` in
    the Shot List from the captured image and validate again. Only the numbers
    change; comments and every other line are kept. Look at the staged image
    first. A wrong size can mean the UI is broken.

``--db PATH``
    Snapshot this database instead of the default. Without it the tool uses
    ``AENGLISC_TOOLKIT_DB_PATH`` if set, otherwise the app's default project
    database.

The run: purges stale scratch, snapshots the database, starts a worker per
needed theme (killed after 300 seconds, or after 90 seconds without progress),
validates each image, builds composites, prints a line per Shot, prints whether
the live files changed, and promotes if asked. It exits 0 only if every selected
Shot is valid.

A failed Shot never replaces an existing image. The other Shots in the run
continue.

promote
=======

.. code-block:: shell

   qtscreenshotter promote

Copies valid staged images into ``doc/source/_static/``. It promotes only Shots
whose latest run was ``ok``, so an old image left in staging cannot be promoted.
It compares pixel content, not file bytes: an image whose pixels already match
keeps its bytes (no git change) and has its modification time refreshed, which
makes ``status`` see it as fresh. It prints ``copied``, ``unchanged`` or
``skipped`` for each Shot. Git is the undo.

bootstrap
=========

.. code-block:: shell

   qtscreenshotter bootstrap

Creates ``doc/screenshots.toml`` from the ``screenshot-*.png`` files in
``doc/source/_static/``, one entry per image, sized from the pixels. It marks
``pdf-glossary`` and ``heading-pdf`` as manual, ``themes`` as a composite of
``light`` and ``dark``, and ``dark`` as the dark theme. It is a one-time command:
if the file already exists it refuses and exits 1. It cannot infer scenes or
locators, so every entry starts without them. Do not use it to edit an existing
Shot List. Use the :doc:`shot_list_skill` or edit the file.
