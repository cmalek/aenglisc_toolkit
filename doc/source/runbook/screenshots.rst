.. _runbook__screenshots:

====================
Managing screenshots
====================

The procedures for keeping the documentation images correct. For what the tool
is and how it works, see :doc:`/tooling/qtscreenshotter`. For the file format and
every command, see :doc:`/tooling/shotlist` and :doc:`/tooling/commands`.

Before you start
================

Retaking images (steps that say **capture**) needs:

- a Mac with a Retina display, with the terminal's Screen Recording permission
  turned on in System Settings, Privacy & Security
- the real project the Shot is taken in, in your project database
- a quiet machine: no notifications, no other windows over the capture area, and
  your hands off the keyboard and pointer until it finishes. Stay on the macOS
  Space the app opens on: a capture reads whatever the display shows, so the
  tool checks that the app window is on screen with nothing in front of it, and
  refuses the Shot if not
- the repository venv: ``uv sync``, then run commands from the repo root

Everything else (``status``, ``check``, editing the Shot List, placeholders) needs
no display.

The files, and who owns what
============================

.. list-table::
   :header-rows: 1
   :widths: 38 62

   * - File
     - Role
   * - ``doc/screenshots.toml``
     - The Shot List: the machine-readable record. The tool reads it.
   * - ``doc/screenshot_shotlist.md``
     - The human-readable table: what each Shot shows and how to set it up by
       hand. Keep each Shot's row in step with its entry.
   * - ``doc/source/_static/screenshot-*.png``
     - The images. Placeholders are gray 2x images that stand in until the real
       one is taken.
   * - ``.. thumbnail::`` and ``.. TODO: screenshot <id>`` in a page
     - Where a Shot is used. The TODO comment stays until the real image is
       promoted.

After a UI change
=================

1. Find what is out of date:

   .. code-block:: shell

      qtscreenshotter status

   ``stale`` means a UI source, a theme file, the scene, or the Shot List is newer
   than the image. If you changed one page, narrow it down by page in the next
   step instead.

2. Retake what the changed page uses, or the Shots you know are affected:

   .. code-block:: shell

      qtscreenshotter capture --page project_organization
      qtscreenshotter capture --only go-menu file-menu

   Leave the machine alone until it prints a line for every Shot.

3. Look at each image in ``.qtscreenshotter/staged/<id>.png`` next to the current
   one in ``doc/source/_static/``. The tool checks size and blankness, not
   whether the Shot shows what the page says. A UI refactor can leave a scene
   running but showing the wrong thing.

4. Promote the good ones:

   .. code-block:: shell

      qtscreenshotter promote

5. Remove the ``.. TODO: screenshot`` line from any page whose image is now real,
   and set ``needs_review`` to ``false`` (or delete it) on entries whose size you
   have now confirmed.

6. Check and build:

   .. code-block:: shell

      qtscreenshotter check
      .venv/bin/sphinx-build -q -b html doc/source /tmp/doc-build

7. Commit the changed PNGs and the Shot List together.

Add a screenshot
================

Ask the :doc:`/tooling/shot_list_skill` ("I need a screenshot of X for the Y
page"), or do the same by hand:

1. Choose an ``id`` and ``file``. ``id`` is the filename minus ``screenshot-`` and
   ``.png``. Neither may exist already.
2. Append a ``[[shot]]`` entry to ``doc/screenshots.toml`` with a comment above it.
   Give ``width`` and ``height`` in points. If the size is a guess, set
   ``needs_review = true``. Add ``project`` and ``locator`` (with ``expect``) for
   a Shot that shows specific content.
3. Create the placeholder so the docs build. Use the entry's size in points for
   ``W`` and ``H``:

   .. code-block:: shell

      .venv/bin/python -c "from PIL import Image; Image.new('RGB',(W*2,H*2),(200,200,200)).save('doc/source/_static/FILE', dpi=(144,144))"

4. In the page, add the image and a TODO line:

   .. code-block:: rst

      .. TODO: screenshot go-menu, see doc/screenshot_shotlist.md
      .. thumbnail:: /_static/screenshot-go-menu.png
         :alt: The Go menu open, listing Chapter and Section.

         The Go menu.

5. Add a row to ``doc/screenshot_shotlist.md``.
6. Run ``qtscreenshotter check``. A thumbnail with no entry is reported as
   ``unregistered-reference``.
7. If a scene already fits, set ``scene`` and capture it. If none fits, the Shot
   stays ``needs-scene``; see below.

.. _runbook__screenshots_scene:

Write a scene
=============

A scene is a function in ``qtscreenshotter/scenes/`` that takes a
``SceneContext`` and puts the UI in the state a Shot shows. Pick the module by
what is captured: ``windows.py`` for a whole window, ``menus.py`` for an open
popup menu, ``dialogs.py`` for a modal dialog.

Whole window or fixed region: return the global rectangle to grab.

.. code-block:: python

   @scene("main_window")
   def main_window(ctx: SceneContext) -> QRect:
       return ctx.region(ctx.window)

Popup or dialog: they block in a nested event loop, so do not return while one
is open. Give ``ctx.capture_while_open`` the call that opens it and a function
that returns the rectangle to grab once it is shown.

.. code-block:: python

   ctx.capture_while_open(
       header.pill_button.showMenu,
       lambda: visible_card(ctx, card).united(ctx.region(header.mark_as_menu)),
   )

Rules that keep scenes working:

- The name in ``@scene("...")`` is what ``scene = "..."`` refers to. One scene can
  serve many Shots with different locators, so reuse before you add.
- Use the helpers in ``scenes/_cards.py`` (``focus_card``, ``visible_card``) to
  select a sentence card from the located position.
- Fail with a clear message when the content is not what the scene expects, as
  ``refused_move_warning`` does for a sentence that is not a chapter heading. A
  scene that silently captures the wrong thing is worse than one that fails.
- Never leave a popup open or an unrequested change made. The run is on a
  Snapshot, but a scene that mutates state can change what later Shots show.
- ``check`` reports ``unknown-scene`` for a name that is not registered.

Then run ``qtscreenshotter capture --only <id>``, look at the staged image,
promote, and run ``check``.

Retake everything before a release
==================================

1. The real app may stay open. Close other windows and silence notifications.
2. ``qtscreenshotter status``. Resolve anything ``needs-scene`` or ``missing``
   first, or accept that those images stay as they are.
3. ``qtscreenshotter capture``. With no filter it covers every Shot that is not
   manual, one worker per theme.
4. Review every staged image.
5. ``qtscreenshotter promote``, then ``check`` and a Sphinx build.
6. Retake the ``manual`` Shots by hand (the two PDF pages). ``status`` lists them.
7. Commit.

A popup or dialog changed size
==============================

A popup sizes itself to its content, so a new menu item or a macOS point release
changes its region and the Shot fails with a size mismatch. After looking at the
staged image, accept the new size:

.. code-block:: shell

   qtscreenshotter capture --only heading-section-menu --accept-size --promote

This rewrites only ``width`` and ``height`` of that entry. For a Shot that varies
a little from run to run, set ``size_tolerance`` (points) on the entry instead.

Retire a screenshot
===================

Ask the skill ("Retire the X shot; Y replaced it"), or by hand: find every
reference (``grep -rn 'screenshot-<id>' doc README.md``), remove the page
directives, then the entry and its row in ``doc/screenshot_shotlist.md``. Delete
the PNG last, and only once the replacement has been taken, because until then
the old image is the only copy of that UI. ``check`` reports a leftover PNG as
``orphan-file``.

Rename a screenshot
===================

Change the entry's ``id`` and ``file``, rename the PNG (``mv``), update every
page's thumbnail path and TODO comment, and update the row in
``doc/screenshot_shotlist.md``, all in one commit. Then ``qtscreenshotter check``
and a Sphinx build.

When something fails
====================

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - What to do
   * - Capture is blank, or the message names Screen Recording
     - Allow your terminal under System Settings, Privacy & Security, Screen
       Recording, then quit and reopen the terminal.
   * - ``Refusing to capture`` with ``another Space`` or ``in front of the app``
     - The app window was not the only thing on screen, so the image would have
       held other content. Switch back to the Space the app opened on, close or
       move the windows in front, and run it again. No image is staged for that
       Shot.
   * - Every Shot fails and the message mentions the screen scale
     - The window is on a screen that is not 2x. Use a Retina display, or move
       the terminal there.
   * - A Shot fails with needed and available sizes
     - The region does not fit the screen's usable area. Use a larger display or
       a smaller declared size. Other Shots still run.
   * - ``Project '...' not found. Existing projects: ...``
     - The ``project`` name does not match a project in your live database. The
       message lists the names that exist.
   * - A locator or ``expect`` failure
     - The chapter, section or sentence moved or was edited. Fix the locator, or
       the ``expect`` text, after checking the Shot still shows what its page
       describes.
   * - ``Refusing to run: paths outside scratch``
     - The isolation check stopped the worker before it touched anything. Do not
       work around it. It means an environment variable or settings path would
       have pointed at real data. Report it.
   * - ``Newer database than this build understands``
     - Your live database was migrated by a newer app version than this checkout.
       Update the checkout or use ``--db`` with a copy the checkout understands.
   * - Worker timed out, or stalled
     - A dialog may be stuck or a scene waited for something that never appeared.
       The worker was killed. Run the one Shot again with ``--only``, and read
       the scene.
   * - ``size-mismatch`` from ``check`` on old images
     - Several images were taken at 72 dpi before the tool existed and are not
       2x. They clear when the Shot is retaken and promoted.
   * - ``unreferenced-entry`` or ``orphan-file``
     - An entry or image no doc uses. Add the reference, or retire the Shot.
   * - Every image shows ``stale``
     - You edited ``doc/screenshots.toml``, which every Shot depends on. Retake
       and promote, or accept it until the next capture.
   * - A leftover ``.qtscreenshotter/`` directory
     - Safe to delete. It is gitignored and holds scratch and staged images,
       which contain real project data. Do not copy it anywhere or commit it.

What to commit
==============

Commit the PNGs in ``doc/source/_static/``, ``doc/screenshots.toml``,
``doc/screenshot_shotlist.md`` and the doc pages you changed. Do not commit
``.qtscreenshotter/`` (the Snapshot and staged images contain your real
projects).
