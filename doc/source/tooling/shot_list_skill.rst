.. _tooling__shot_list_skill:

===================
The shot-list skill
===================

``shot-list`` is a Claude Code skill in this repository
(``.claude/skills/shot-list/SKILL.md``). You describe a screenshot change in
plain language and it makes the matching edits to the Shot List and the files
that go with it. It exists because adding one screenshot touches five places,
and the order and the details are easy to get wrong by hand.

What it does
============

Add
    Appends a ``[[shot]]`` entry in the file's style, with a comment saying what
    it shows and why it has that size or project. Creates a gray placeholder PNG
    at the right 2x size so the docs build before the real image exists. If a
    page should show it, adds the ``.. thumbnail::`` directive with ``:alt:``
    and a ``.. TODO: screenshot <id>`` line. Adds a row to
    ``doc/screenshot_shotlist.md``.

Update
    Edits only the lines that change, never the whole file, so comments survive.
    Sets ``needs_review = true`` when a size changes, and changes the Shot's row
    in ``doc/screenshot_shotlist.md`` in the same step. A rename changes the id,
    the file, the PNG name and every page reference together.

Remove
    Finds every reference first, then removes the page directives, the entry and
    its row in ``doc/screenshot_shotlist.md``. It asks before deleting the PNG,
    because for a Shot nobody has retaken yet the old image is the only copy of
    that part of the UI.

List and explain
    Answers "what Shots exist?" and "what is left to automate?" from ``status``.

It finishes each job by running ``qtscreenshotter check`` and a Sphinx build, and
reports which findings are new and which were already there.

What it does not do
===================

- It does not capture. ``capture`` and ``promote`` need a visible desktop and
  Screen Recording permission, so it runs them only if you ask.
- It does not write scenes. If no registered scene fits it leaves ``scene`` off
  and tells you a scene still has to be written. It will not invent a scene name,
  because an unregistered name fails ``check``.
- It does not run ``bootstrap``, which only creates a new file.
- If the Shot you describe already has an entry, it does not add a second one
  and does not edit the first unless you asked for a change. It tells you which
  entry covers the request, what state it is in, and what is missing.

How to use it
=============

Ask in plain language in a Claude Code session started in this repository.
Claude loads the skill when the request is about documentation screenshots. You
do not need to say "shot list" or "toml". Say what you want, and give the page or
the UI element if you have one.

Examples
--------

Add a shot:

.. code-block:: text

   I need a screenshot of the Go menu.

Expected result: a new entry, a gray placeholder PNG, a thumbnail and TODO line on
the page you name, and a table row. If a ``go-menu`` entry already exists, the
skill reports it and its state instead of adding a second one. Because no scene opens
the Go menu yet, the entry has no ``scene`` and ``status`` reports
``needs-scene``.

Change a Shot:

.. code-block:: text

   The go-menu shot should be dark theme and 500x300. Update it.

Expected result: ``theme = "dark"``, ``width = 500`` and ``height = 300`` on that
entry only, ``needs_review = true`` kept, and the table row changed to match. The
existing PNG is left alone, so ``check`` then reports a ``size-mismatch`` for it
until the image is retaken.

Rename a Shot:

.. code-block:: text

   Rename the log-viewer shot to logs-window.

Expected result: the ``id`` and ``file`` in the Shot List, the PNG renamed with
``mv``, the thumbnail path and TODO comment in the page that uses it, and the
table row. No old name is left behind.

Retire a Shot:

.. code-block:: text

   Retire the chapter-section-toolbar shot. main-toolbar replaced it and nothing
   should use it any more.

Expected result: the entry and table row are removed after checking that no page
references it. The skill then asks whether to delete
``screenshot-chapter-section-toolbar.png`` instead of deleting it.

Ask what is left:

.. code-block:: text

   Which shots still can't be retaken automatically?

Expected result: the ``needs-scene`` and ``manual`` Shots from ``status``.

Tips
----

- Name the Shot id when you know it. It avoids a guess.
- Say what a Shot should show ("the Mark as menu open on sentence 2"), not only
  its name. The comment above the entry comes from that.
- Review the diff. The skill edits a file people read line by line, so the diff
  should be small and every line should be one you asked for.

Where the skill's own tests are
===============================

``.claude/skills/shot-list/evals/evals.json`` holds the prompts and checks used
to test the skill: a rename, an update with its companion edits, and two retires
(one with a PNG that must not be deleted without asking, one for a Shot whose
PNG is still in ``_static``). If you change ``SKILL.md``, rerun those
prompts against the change before you rely on it.
