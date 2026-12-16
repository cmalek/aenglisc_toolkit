.. _tooling__shotlist:

=====================
Shot List file format
=====================

The Shot List is ``doc/screenshots.toml``. It is plain TOML with an optional
``[defaults]`` table and one ``[[shot]]`` table per image. The loader is strict:
a key it does not know, a wrong type, a duplicate ``id`` or ``file``, or a
composite that names a missing input is an error, and every command that reads
the file stops with a message naming the Shot and the key.

Comments carry the reasons for sizes and project choices, so edit the file by
hand or with the :doc:`shot_list_skill`. Do not load it and dump it back: that
deletes every comment.

A complete example
==================

.. code-block:: toml

   [defaults]
   window = [1337, 1006]

   # Whole main window, light theme. Pilot Shot for the plain-window case.
   [[shot]]
   id = "light"
   file = "screenshot-light.png"
   scene = "main_window"
   width = 1337
   height = 1006
   project = "Ælfric's Life of St. Edmund"
   locator = { chapter = 1, section = 1, sentence = 1, expect = "Sum swyðe ġelǣred munuc" }

   # Dark twin of the Shot above.
   [[shot]]
   id = "dark"
   file = "screenshot-dark.png"
   scene = "main_window"
   theme = "dark"
   width = 1337
   height = 1006
   project = "Ælfric's Life of St. Edmund"
   locator = { chapter = 1, section = 1, sentence = 1, expect = "Sum swyðe ġelǣred munuc" }

   # Light and dark joined at a seam.
   [[shot]]
   id = "themes"
   file = "screenshot-themes.png"
   kind = "composite"
   inputs = ["light", "dark"]
   split = 0.515
   width = 1337
   height = 1006

Top-level keys
==============

Only ``shot`` and ``defaults`` are allowed at the top level.

``[defaults]``
--------------

``window``
    ``[width, height]`` in points: the main window size used by Shots that do not
    set ``window_size``. If absent, ``[1337, 1006]``.

``[[shot]]`` keys
=================

.. list-table::
   :header-rows: 1
   :widths: 18 14 68

   * - Key
     - Type
     - Meaning
   * - ``id``
     - string
     - Required. Unique. By convention the filename without ``screenshot-`` and
       ``.png``. Used by ``--only``.
   * - ``file``
     - string
     - Required. Unique. Output filename in ``doc/source/_static/``, named
       ``screenshot-<id>.png``.
   * - ``kind``
     - string
     - ``window`` (default), ``composite`` or ``manual``. See below.
   * - ``width``, ``height``
     - integers
     - Size in points, at least 1. Required for ``window`` and ``composite``. The
       image is exactly twice this in pixels.
   * - ``window_size``
     - ``[w, h]``
     - Main window size for this Shot, overriding ``[defaults]``. Use it when a
       dialog or panel needs a bigger window than the default.
   * - ``theme``
     - string
     - ``light`` (default) or ``dark``. Decides which worker takes the Shot.
   * - ``scene``
     - string
     - Name of a registered scene function. Without it a ``window`` Shot reports
       ``needs-scene`` and cannot be retaken. Not allowed on a composite.
   * - ``project``
     - string
     - Name of the project in your live database that the Shot is taken in.
   * - ``locator``
     - inline table
     - Where in the project to look. See below.
   * - ``text``
     - table of strings
     - Text a scene types into the UI, for scenes that need it, such as the New
       Project dialog.
   * - ``inputs``
     - list of ids
     - Composite only, and required there. The Shots it is built from.
   * - ``split``
     - number
     - Composite with exactly two inputs only. Where the seam falls, as a
       fraction of the width, strictly between 0 and 1.
   * - ``size_tolerance``
     - integer
     - Points of slack allowed between the captured and declared size. Default
       0. Use it for popups that size themselves to their content.
   * - ``needs_review``
     - boolean
     - ``true`` when the size is a guess or has not been confirmed from a real
       capture. A flag for people; it does not change what the tool does.

Kinds
-----

``window``
    Needs ``width``, ``height`` and, to be retaken, a ``scene``.

``composite``
    Needs ``width``, ``height`` and ``inputs``. It never has a scene and is built
    from the staged images of its inputs. ``capture --only <composite>``
    captures its inputs too.

``manual``
    Needs nothing else. Listed so ``status`` reports it, and never retaken.

Locator
-------

.. code-block:: toml

   locator = { chapter = 1, section = 2, sentence = 3, expect = "text in that sentence" }

``chapter``, ``section`` and ``sentence`` are numbers in the order the app shows
them. ``expect`` is a substring the located sentence's Old English must contain.
If the project or position does not exist, or ``expect`` is not found, the Shot
fails with a message saying what was found and what was expected. It never
captures the wrong sentence. Without ``expect`` a locator still has to resolve,
but a moved sentence would go unnoticed, so set it for any Shot that shows
specific text.

Sizes
-----

Sizes are in points. The captured image must be exactly 2x, and is checked
against the declared size without any resizing. Three things change a size:

- ``size_tolerance`` allows a few points of difference.
- ``qtscreenshotter capture --accept-size`` rewrites ``width`` and ``height`` in
  the file from the captured image, after you have looked at it.
- Editing the numbers by hand.

``qtscreenshotter bootstrap`` halves the pixel size of a 144 dpi image. For
images without that tag it records the pixel size and sets ``needs_review =
true``.

Scenes that exist today
=======================

Scene names must match a function registered in ``qtscreenshotter/scenes/``.

.. list-table::
   :header-rows: 1
   :widths: 25 20 55

   * - Scene
     - Module
     - What it captures
   * - ``main_window``
     - ``windows.py``
     - The main window's client area at the located project.
   * - ``mark_as_menu``
     - ``menus.py``
     - The located card with its open "Mark as" pill menu.
   * - ``main_toolbar``
     - ``windows.py``
     - The header toolbar. Splits the project into three chapters in the
       Snapshot first (``split_into_chapters`` in ``scenes/_structure.py``), so
       the breadcrumb shows its Chapter segment, and undoes the splits after.
   * - ``go_menu``
     - ``menus.py``
     - The Go menu, opened as a free-standing popup (macOS draws menu bar menus
       itself) on the second of three chapters, with shortcuts shown.
   * - ``file_menu``
     - ``menus.py``
     - The File menu with its Export submenu open.
   * - ``edit_menu``
     - ``menus.py``
     - The Edit menu with the located sentence selected, so the sentence
       actions are enabled.
   * - ``view_menu``
     - ``menus.py``
     - The View menu.
   * - ``open_project_dialog``
     - ``dialogs.py``
     - The Open Project dialog (File, Open Project).
   * - ``new_project_dialog``
     - ``dialogs.py``
     - The New Project dialog, with the login name in Translator replaced by a placeholder.
   * - ``edit_project_dialog``
     - ``dialogs.py``
     - The Edit Project dialog for the located project, with the translator's name replaced by a placeholder.
   * - ``backups_dialog``
     - ``dialogs.py``
     - The Backups dialog (Tools, Backups).
   * - ``restore_dialog``
     - ``dialogs.py``
     - The Restore dialog with the first backup selected.
   * - ``settings_dialog``
     - ``dialogs.py``
     - The Preferences dialog.
   * - ``pos_presets_dialog``
     - ``dialogs.py``
     - The annotation presets management dialog.
   * - ``log_viewer``
     - ``dialogs.py``
     - The View Logs window (a non-modal window, grabbed with its frame). A fresh Snapshot has no log file, and a real one holds the person's paths, so the scene fills the window with sample rows that use the app's own event names, and turns Live off.
   * - ``help_center``
     - ``dialogs.py``
     - The Help Center window.
   * - ``annotate_dialog``
     - ``annotation.py``
     - The Annotate dialog on the token named by ``text.token``, with the part of
       speech in ``text.pos`` chosen.
   * - ``annotate_dialog_review``
     - ``annotation.py``
     - The same dialog with the confidence slider at 60% and TODO ticked. The
       dialog's height follows the screen, so a 1280x720 window does not give
       the small-screen layout on a tall display.
   * - ``annotate_dialog_idiom``
     - ``annotation.py``
     - The dialog for a new idiom over the tokens ``text.start`` to
       ``text.end``.
   * - ``token_selected_window``
     - ``selection.py``
     - The main window with the token named by ``text.token`` selected and the
       Word details dock filled in.
   * - ``idiom_selection_card``
     - ``selection.py``
     - One sentence card with the tokens ``text.start`` to ``text.end``
       highlighted as an idiom selection.
   * - ``details_dock_menu``
     - ``selection.py``
     - The Word details dock with the more actions menu open. Needs a
       ``window_size`` near the screen width so the menu stays inside the window.
   * - ``remembered_dialog_global``
     - ``remembered.py``
     - The Global Remembered Annotations dialog, opened from the Tools menu.
   * - ``remembered_dialog_project``
     - ``remembered.py``
     - The Project Remembered Annotations dialog. ``text.pos`` (a part-of-speech letter) sets the filter and ``text.filter`` fills the search field.
   * - ``apply_remembered_menu``
     - ``remembered.py``
     - The Tools menu, which holds Apply Remembered Annotations.
   * - ``apply_remembered_result``
     - ``remembered.py``
     - The summary dialog after Apply Remembered Annotations. The scene undoes the applied annotations afterwards.
   * - ``propagate_result_dialog``
     - ``remembered.py``
     - The summary dialog after Propagate annotation, on the first token in the project that has matching words. The scene undoes the change afterwards.
   * - ``remember_mode_dialog``
     - ``remembered.py``
     - The Annotate dialog in Remember mode for the global entry named by ``text.token``.
   * - ``apply_preset_menu``
     - ``remembered.py``
     - The Annotate dialog on ``text.token`` with ``text.pos`` chosen and the Apply preset menu open.
   * - ``presets_manage_edit``
     - ``remembered.py``
     - The POS Presets window on the tab ``text.pos`` (for example ``Verb (V)``) with the preset ``text.preset`` chosen and Edit clicked.
   * - ``token_context_menu``
     - ``selection.py``
     - The right-click menu on the token ``text.token``, cropped to the menu.
       The click is a real context-menu event, so the entries match the app.
   * - ``full_translation_window``
     - ``full_translation.py``
     - The Full Translation window on the located project. The translator's name is swapped for a placeholder in the Snapshot while the window is open.
   * - ``full_translation_search``
     - ``full_translation.py``
     - The window with ``text.query`` typed in the search box and the second match shown.
   * - ``full_translation_notes``
     - ``full_translation.py``
     - The window with the Notes section open and note ``text.note`` chosen.
   * - ``project_info_dialog``
     - ``full_translation.py``
     - The Project info dialog opened from the Full Translation window.
   * - ``breadcrumb_toolbar``
     - ``breadcrumb.py``
     - The header toolbar as the project is. Use a one-chapter project for the Project / Section form.
   * - ``breadcrumb_section_menu``
     - ``breadcrumb.py``
     - The toolbar with the Section drop-down open.
   * - ``heading_cleared_dialog``
     - ``headings.py``
     - The dialog after Not a heading on a chapter heading whose next sentence is a section heading. The scene undoes the clear afterwards.
   * - ``sentence_card``
     - ``headings.py``
     - The located sentence card with its notes.
   * - ``full_translation_toolbar``
     - ``full_translation.py``
     - The Full Translation toolbar alone.
   * - ``full_translation_modes``
     - ``stacked.py``
     - The Full Translation toolbar in Old English, Side by side and Modern English, stacked into one image.
   * - ``full_translation_details_dock``
     - ``stacked.py``
     - The Full Translation window with the Word details dock open and a word (``text.token``) selected, beside the dock floating on its own.
   * - ``mark_as_pill_states``
     - ``stacked.py``
     - The headers of the project's first three cards, stacked, so the structure pill shows three states.
   * - ``save_as_preset_dialog``
     - ``remembered.py``
     - The Annotate dialog on ``text.token`` with ``text.pos`` chosen, and the POS Presets save window beside it. Needs a nearly screen-wide ``window_size`` so no desktop shows.
   * - ``refused_move_warning``
     - ``dialogs.py``
     - The warning shown when Add Sentence, Before is refused on a chapter
       heading.

Run ``qtscreenshotter check`` to find any Shot that names a scene that is not
registered. For how to add a scene, see :ref:`runbook__screenshots_scene`.

How the Shot List relates to the docs
=====================================

The pages that use a Shot are not stored in the file. ``check`` and ``status``
find them by scanning ``doc/source/**/*.rst`` for ``thumbnail``, ``image`` and
``figure`` directives and ``README.md`` for ``![...](...)``, limited to files
named ``screenshot-*.png``. That keeps the list from going out of date. Prose
mentions of an image, and ``doc/screenshot_shotlist.md``, are ignored.
