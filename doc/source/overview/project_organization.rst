======================
Project Organization
======================

Text hierarchy: chapters, sections, paragraphs
==================================================

A project's text is organized as Chapter → Section → Paragraph →
Sentence (see :doc:`/overview/domain_language` for what each level means).
You don't create these ahead of time — you mark sentence boundaries as you
work through the text.

.. TODO: screenshot mark-as-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-mark-as-menu.png
   :alt: The "Mark as ..." dropdown on a sentence card, showing Paragraph
         Start, Section Start, and Chapter Start options.

Select a sentence card and click the structure pill in its header (it reads **Mark as**, or names the sentence's role, such as **Section start**) to open the **Mark as ...** menu. You can also press **Ctrl+Shift+P** or choose **Edit → Mark as ...**. The menu offers the following options:

- **Paragraph Start** / **Not Paragraph Start**
- **Section Start** / **Not Section Start**
- **Chapter Start** / **Not Chapter Start**

Which item is listed depends on the current sentence's position in the hierarchy.
The menu also has heading items (**Chapter heading**, **Section heading**,
**Subsection heading** and **Not a heading**) where a heading is allowed.

.. TODO: screenshot mark-as-pill-states, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-mark-as-pill-states.png
   :alt: Three sentence card headers one above the other, with the
         structure pill reading Chapter heading, Section heading and Mark as.

These toggle whether the current sentence begins a new paragraph, section,
or chapter. All of these split/merge actions are undoable with **Ctrl+Z**.
The first sentence of a project has no earlier boundary to merge into, so
its **Mark as ...** menu offers only the heading choices, such as a chapter
heading.
In a verse project a later chapter's heading waits until every earlier
chapter has one. See :doc:`/overview/headings`.

Navigating the hierarchy
========================

.. TODO: screenshot main-toolbar, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-main-toolbar.png
   :alt: The toolbar at the top of the main window, with the breadcrumb
         Project / Chapter / Section and its section arrows, the search
         field with a match counter, and the Full translation button.

The toolbar at the top of the main window holds a breadcrumb, the search
field and the **Full translation** button. The breadcrumb reads
``Project / Chapter ▾ / Section ▾``. The **Chapter** and **Section**
segments are drop-down menus: click one to jump directly to any chapter,
or to any section of the current chapter, instead of scrolling. The current
entry is checked. A chapter or section without a heading is listed as
``Chapter N`` or ``Section N``.

Two arrow buttons beside the section segment step to the previous and next
section. They continue across chapter boundaries. The breadcrumb has no
chapter arrows. To step through chapters, use the **Go** menu.

.. TODO: screenshot breadcrumb-one-chapter, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-breadcrumb-one-chapter.png
   :alt: The same toolbar in a project with one chapter, where the
         breadcrumb reads Project / Section with no Chapter segment.

When a project has only one chapter, the **Chapter** segment is hidden and
the breadcrumb reads ``Project / Section ▾``.

.. TODO: screenshot go-menu, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-go-menu.png
   :alt: The Go menu open, listing Previous Section, Next Section, Previous
         Chapter and Next Chapter with their shortcuts.

The **Go** menu has the same movements:

- **Previous Section** / **Next Section**: **Ctrl+[** / **Ctrl+]**
- **Previous Chapter** / **Next Chapter**: **Ctrl+Shift+[** /
  **Ctrl+Shift+]**

Navigation is refused while a sentence is in Old English edit mode. Save or
cancel the edit first.

Using the in-app help
========================

.. TODO: screenshot help-center, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-help-center.png
   :alt: The in-app Help Center dialog, showing the topic list and a
         rendered help page.

Press **F1**, or use **Help → Help**, to open the Help Center at any time
— it's non-modal, so you can keep it open for reference while you work. It
covers every workflow topic (annotation, idioms, notes, search, export,
backups, keybindings, troubleshooting) in more field-by-field detail than
these docs, and stays in sync with the version of the app you're running.

Settings
=========

.. thumbnail:: /_static/screenshot-settings.png
   :alt: The Preferences dialog, showing the Dark, Light and System theme
         control, the backup interval and backup count steppers with a unit
         menu, and the Show backups folder link.

Open Settings from **[Application menu] → Preferences...** (**Cmd+,**) on
macOS. On Windows and Linux, use **File → Settings...**, which has no
shortcut. Available settings:

- **Theme** — Dark, Light or System (follows your computer)
- **Back up every** (30 to 1440 minutes, or 1 to 24 hours)
- **Backups to keep** (1 to 25)

.. note::

   A chosen theme is previewed live in every open window. **Save** keeps
   it; **Cancel** reverts to the theme you had when you opened Preferences.

Backups
=======

The app automatically backs up your project database — separate from a
per-project JSON export (see :doc:`/overview/translation`; a Backup covers
every project in the database and is restored, not imported). By default
it keeps the 5 most recent backups, created every 12 hours, configurable
in Preferences above.

See :doc:`/overview/backups` for more details on backups.


Next steps
==========

- :doc:`/overview/headings` — chapter, section, and subsection headings
- :doc:`/overview/annotation` — annotating tokens and idioms
- :doc:`/overview/translation` — writing the translation and exporting
