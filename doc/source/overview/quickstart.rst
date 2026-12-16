Quickstart
==========

This page assumes you've already followed :doc:`/overview/installation`.

Five minutes to your first annotation
---------------------------------------

1. Launch the app. On first launch the **New Project** dialog opens for
   you. Otherwise choose **File → New Project...** (**Ctrl+N**).
2. Enter a **Project Title** (required). You can also fill in the
   **Source**, the **Translator** (it defaults to your user name) and
   **Notes**.
3. Paste the Old English into the **Old English Text** box, or set
   **Input Method** to **Import from file**, then click **OK**. You can add
   more text later with **Edit → Append OE text...**.
4. Select a word and press **Enter** (or double-click it) to open the
   **Annotate** dialog. The **Left** and **Right** arrow keys move between
   words.
5. Press a letter key to pick a part of speech (**N** noun, **V** verb,
   **A** adjective, **R** pronoun, **D** determiner or article, **B** adverb,
   **C** conjunction, **E** preposition, **I** interjection, **L** number),
   fill in what you're confident about, and press **Enter** to apply. The
   dialog is one scrolling form with Grammar, Meaning and Review sections,
   and an **Apply preset** menu for saved grammar templates.
6. Type a Modern English rendering of the sentence into its **Modern English
   Translation** field.

.. TODO: screenshot annotate-dialog, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-annotate-dialog.png
   :alt: The Annotate dialog open on a noun, showing the Grammar section with the part of speech combo and the Apply preset button.
   :title: The Annotate dialog

That's the whole loop: annotate a word, translate a sentence, repeat. You
don't need to fill in every annotation field on the first pass — see
:doc:`/overview/annotation` for the incremental workflow.

.. tip::

   Press **F1** or use the **Help** menu at any time to open the in-app Help Center — it covers
   every workflow in more depth than these docs, and is always in sync
   with the version of the app you're running.

Know your window
------------------

The top of the main window is a single toolbar. On the left is the
breadcrumb, which reads ``Project / Chapter ▾ / Section ▾`` and lets you
jump to another chapter or section. If the project has only one chapter, the
chapter segment is hidden and you see ``Project / Section ▾``. Next to it are
the search field, with a scope chip and a match counter, and the **Full
translation** button.

.. TODO: screenshot main-toolbar, see doc/screenshot_shotlist.md
.. thumbnail:: /_static/screenshot-main-toolbar.png
   :alt: The main toolbar with the breadcrumb, the search field with its scope chip and match counter, and the Full translation button.
   :title: The main toolbar

Below the toolbar, each sentence is a card holding its Old English text and
its Modern English translation. The **Word details** dock shows the
annotation of the selected word. You can detach or close it, and bring it
back with **View → Word Details** (**Ctrl+Shift+D**).

.. thumbnail:: /_static/screenshot-light.png
   :alt: The main window in the light theme, with the toolbar, sentence cards and the Word details dock.
   :title: The main window

Where to go next
------------------

- :doc:`/overview/projects` — starting a project, entering metadata,
  loading text, and project structure
- :doc:`/overview/annotation` — the full annotation workflow, idioms, the
  Word details dock
- :doc:`/overview/translation` — writing the translation, the Full
  Translation window, and exporting
- :doc:`/overview/domain_language` — the terms this app (and its docs) use
  consistently
