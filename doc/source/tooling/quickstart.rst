.. _tooling__quickstart:

==========
Quickstart
==========

Run every command from the repository root. ``qtscreenshotter`` is on the path
once you have run ``uv sync`` and activated ``.venv``. Without activating, use
``.venv/bin/qtscreenshotter``.

.. code-block:: shell

   # Which screenshots are fresh, stale, missing, or still need a scene?
   qtscreenshotter status

   # Is the Shot List consistent with the docs and the images? (no display needed)
   qtscreenshotter check

   # Retake the screenshots a doc page uses, into the staging area
   qtscreenshotter capture --page translation

   # Retake specific Shots by id
   qtscreenshotter capture --only main-toolbar go-menu

   # Retake everything in one theme
   qtscreenshotter capture --theme dark

   # Retake and copy the valid images into the docs in one go
   qtscreenshotter capture --only go-menu --promote

   # Copy whatever is staged and valid into doc/source/_static/
   qtscreenshotter promote

   # Create doc/screenshots.toml from the existing PNGs (first time only)
   qtscreenshotter bootstrap

Options before the command apply to every command:

.. code-block:: shell

   qtscreenshotter --shotlist path/to/other.toml --repo /path/to/repo \
       --log-format json status

The usual loop
==============

1. ``qtscreenshotter status``. Anything ``stale`` or ``missing`` needs a look.
2. ``qtscreenshotter capture --page <page>`` or ``--only <id> ...``. Leave the
   machine alone while it runs.
3. Open the images in ``.qtscreenshotter/staged/`` and compare them with the
   current ones in ``doc/source/_static/``.
4. ``qtscreenshotter promote``.
5. ``qtscreenshotter check`` and a Sphinx build. Commit the changed PNGs.

:doc:`/runbook/screenshots` has this loop with the reasoning and the failure
cases. :doc:`commands` has every option.

What the output looks like
==========================

``status`` prints one line per Shot:

.. code-block:: text

   [info     ] status   [qtscreenshotter.status] file=screenshot-dark.png shot=dark status=needs-scene

``check`` prints one line per finding. A finding is a warning, but any finding
makes the command exit 1:

.. code-block:: text

   [warning  ] dark: screenshot-dark.png is 2674x2008px, expected 2674x2012px [qtscreenshotter.check] code=size-mismatch shot=dark

``capture`` prints one line per Shot, ``ok`` or ``FAILED`` with the reason,
then a line saying whether the live database files changed, then, with
``--promote``, one ``promote`` line per Shot (``copied``, ``unchanged`` or
``skipped``).
