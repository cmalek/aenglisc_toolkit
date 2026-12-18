CHANGELOG
=========

Unreleased
----------

Enhancements
^^^^^^^^^^^^

- **Dim theme.** A new **Dim** theme sits between Dark and Light and is chosen in Preferences. **System** still follows your operating system and never picks Dim. Its stored setting name is ``dim``.

1.4.0 (2026-12-17)
------------------

Enhancements
^^^^^^^^^^^^

- **New look.** Light and dark themes are redesigned, with Inter as the interface font and a new **System** option, now the default, that follows your operating system. Old English text now uses the Junicode font (SIL Open Font License), which covers every Old English letter and mark in use.
- **One toolbar.** A breadcrumb for Chapter and Section (hidden for a one-chapter project), the search field with its scope chip and match counter, and the Full translation button replace the Chapter and Section drop-downs.
- **New menu bar:** File, Edit, View, Go, Tools, Help. **File → Import...** and **File → Export** (Project file..., Old English..., Translation..., DOCX... with **Ctrl+Shift+E**) replace the old Project menu. **Edit** gains Edit Project..., Append OE text... and the former Sentence menu actions. **View** gains Full Translation and View Logs. The new **Go** menu steps through Previous and Next Section and Chapter, across chapter boundaries and past empty chapters.
- **Full Translation is rebuilt as a table:** a gutter with paragraph and verse line numbers, Old English and Modern English columns whose rows line up, and a switch between Old English, Side by side and Modern English. It has a search counter with previous and next, a collapsible Notes section, a Project info dialog and a Word details dock that can be detached.
- **Search shows where you are.** The Current Match, the one **n** and **Shift+n** step from, is orange with an underline. **n**, **Shift+n** and **Shift+Enter** bring the match into view across chapters and sections, and say when the search wraps. The counter counts stops, so ``6 / 6`` is the last one. Undo, redo and section changes keep the Current Match, and leaving a search with **Esc** or **Clear** returns you to the sentence you were working on (ADR 0025).
- **Highlighting.** A Highlight menu on each card offers four modes with a legend and a Low confidence key. **View → Clear Highlighting** removes them.
- **Sentence cards.** Edit and Add Note are icon buttons with shortcut tooltips, card actions have keyboard shortcuts, and **Esc** cancels an edit, then clears the selection. Notes appear as footnotes under the card, with small numbered badges in the text. The Modern English box fits the whole translation.
- **Annotate dialog.** One scrolling form (Grammar, Meaning, Review) that fits a small screen, a wrapping root definition field, and an **Apply preset** menu with Manage presets. The details dock has an **Edit annotation** button and a menu of token actions.
- **Restyled dialogs.** Open Project, Edit Project (**Ctrl+Enter** saves, titles stay on one line), Preferences (live theme preview, backup limits and a link to the backups folder) and the Remembered Annotations dialogs (filtering ignores case and length marks, sorting by part of speech, full keyboard use).
- **Application Logs window** (**View → View Logs**): filter by level, wrapped messages, a local-time switch, and a dialog that shows an entry's exception and stack.
- **No lost edits.** While a sentence is in Old English edit mode, navigation, search and the dock's Edit annotation and ``...`` menu are blocked: the sentence's outline flashes and the status bar says to finish editing first. A third attempt in a row explains how to Save or Cancel.
- Header buttons show a keyboard focus ring, and the breadcrumb's accessible names carry the full chapter and section titles.

Fixes
^^^^^

- Only one token is highlighted at a time. Closing the Annotate dialog any way, or working in another card, ends the selection, and a card stays selected across reloads.
- An edit is no longer lost, and search no longer stays off, after Previous or Next Section during an edit.
- A note span is two **Shift+click** presses of its own, and a one-token note highlights as a span.
- Undo and redo work in empty Edit Project fields.
- In the Remembered Annotations dialogs, Edit and Delete are disabled once a row is deselected, and the hover highlight clears when the pointer leaves the rows.
- The details sidebar shows the part of speech without its shortcut letter.
- In Full Translation, headings put Old English on the left and Modern English on the right, and switching view mode is fast.
- The header toolbar can no longer be hidden from the dock menu or a saved window state.

1.3.1 (2026-12-02)
------------------

Enhancements
^^^^^^^^^^^^

- Typing in the search box now scrolls the first match into view and shows
  its chapter or section, without moving your cursor out of the search box.
  **Enter** focuses the current match, and emptying the box returns you to
  where the search began (ADR 0022).

Fixes
^^^^^

- A split, merge or delete that fails part-way no longer leaves partial
  changes behind.
- A change that cannot be saved now tells you, shows your saved work, and
  lets you copy an error report for a bug report.
- The window now asks before closing when your work could not be saved.
- Merging two sentences no longer loses a note or idiom that covers several
  words, and undoing the merge puts those notes and idioms back.
- The Bosworth-Toller button stays visible when the details dock is narrowed.

1.3.0 (2026-11-30)
------------------

Breaking changes
^^^^^^^^^^^^^^^^

- **Linux: your data folder moves.** The application now keeps its data in
  the standard XDG data folder, ``~/.local/share/Ænglisc Toolkit``, instead of
  ``~/.config/Ænglisc Toolkit``. That folder holds your project database, its
  backups, the logs, and the help files. The first time you start 1.3.0, the
  old folder is moved to the new location automatically. If the move fails
  (for example because the two folders are on different drives), the
  application prints the reason to the terminal, leaves your old folder
  untouched, and starts with an empty database; move the folder yourself
  before you start the application again. Scripts, backups, or sync tools
  that point at ``~/.config/Ænglisc Toolkit`` must be updated. The
  ``AENGLISC_TOOLKIT_DATA_PATH`` override still wins and is never migrated.
- macOS and Windows: no change. Your data stays in
  ``~/Library/Application Support/Ænglisc Toolkit`` (macOS) and
  ``%LOCALAPPDATA%\Ænglisc Toolkit`` (Windows), and nothing is moved.

Enhancements
^^^^^^^^^^^^

- The main window now remembers its size, position, and the details dock, and
  reopens the way you left it (ADR 0017).
- The token details sidebar is now a dock. Hide it from **View > Word
  Details** or with Ctrl+Shift+D. Drag its title bar off the window, or
  double-click it, to detach it (for example onto another monitor); drag it
  back to either side, or double-click again, to reattach it. **Reset Layout**
  reattaches it on the right (ADR 0018).
- The main window now opens sized to fit your screen: on first run it takes
  at most 90% of the usable area, and a saved size is never larger than the
  screen it opens on. This helps on small laptop screens.
- **View > Reset Layout** restores the default window size and details dock.
- The Open Project and Delete Project dialogs now filter the project list as
  you type, ignoring upper and lower case and length marks (``gōd`` finds
  ``god``), and you can sort the list by any column. In Open Project, typing
  highlights the first match so Enter opens it; Delete Project never
  highlights a project for you (ADR 0021).
- The app now allows one copy per database. If you start a second one, it
  tells you which process holds the lock (its process ID, computer name and
  program name). The remembered-annotations dialog has a filter box and
  sortable columns, and the Log Viewer can now be sorted by any column and
  shows timestamps with microseconds.

Fixes
^^^^^

- Opening a project from the Open Project dialog no longer loads it twice.
- A filter can no longer leave a hidden project selected, so OK and the delete
  buttons never act on a project you cannot see.
- Pressing Enter in the Delete Project dialog no longer closes it. Click
  **Delete** or **Export & Delete** to delete a project.
- The macOS help book now lists every shortcut with the Command key (for
  example Command+S, Command+E, Command+C and Command+V) instead of Ctrl, keeps
  doing so when it is rebuilt, and its search finds the new Opening and
  Deleting Projects section.

Changed
^^^^^^^

- Data locations come from Qt's ``QStandardPaths`` instead of hand-built
  per-platform paths (ADR 0016). The FAQ now lists the correct Windows and
  Linux database locations.

1.2.0 (2026-11-17)
------------------

Enhancements
^^^^^^^^^^^^

- Headings are now sentences you mark from **Mark as ...**, instead of a
  separate title line printed above the text. Full Translation, the PDF, the
  DOCX export, and the plain-text exports print that sentence once: the Old
  English side uses the sentence's Old English, and the Modern English side
  uses the translation (or the Old English again if it is still empty, so the
  heading stays visible). Existing projects are updated once, when the database
  migrates.  A verse project (every sentence is verse) has no section headings
  and names later chapters only after earlier ones already have a chapter
  heading; a mixed prose-and-verse text such as Cædmon's Hymn follows the prose
  rules.  Marking a heading keeps you on that sentence. The in-app help has a
  new Headings topic.
- Undo, Redo, and Find now live on an **Edit** menu and use each platform's
  standard keys (on macOS, Redo is Command+Shift+Z). Undo history belongs to
  the open project and clears when you switch projects or append Old English
  text. Typing, deleting, and pasting in one sentence's Modern English counts
  as a single undo step, so a long translation does not fill the history;
  Undo returns you to that sentence if it is off screen. Steps whose sentence
  or token is gone are dropped, a failed undo stays undoable, and the menu
  names each step in plain language.
- Long-running work no longer freezes the main window. PDF compile runs in the
  background with a progress dialog and a **Cancel** button. DOCX export,
  project import and export, reading-text export, Backup Now, new-project
  ingest, and append show a progress dialog and wait until they finish; the
  application still paints. Automatic backup runs without a dialog: the
  status bar says "Backing up…", you can keep working, and unsaved edits are
  not written into that backup.
- Apply Remembered Annotations, annotation propagation, and meaning
  propagation now match by partially normalized spelling: case, eth and thorn,
  hyphens, and the dots on ``ċ`` and ``ġ`` are ignored, but length marks still
  count (``Hē`` matches ``hē``; ``gōd`` does not match ``god``). Apply always
  finishes in a summary dialog that reports how many tokens were updated,
  skipped, or left untouched because remembered spellings conflict.

Fixes
^^^^^

- Undo after editing an annotation now restores the annotation as it was
  before the edit, instead of leaving the new values in place.
- A right-click in the Old English text no longer drops the first token of
  the selection.

Changed
^^^^^^^

- The application now requires PySide6 6.12 or newer.
- Runtime database sessions are injected explicitly (ADRs 0011 and 0012);
  Full Translation and PDF export were split into smaller collaborators
  (ADR 0013). There are no intended behaviour changes from those internals.
- Docs: the architecture section now records ADRs 0008 to 0015, screenshots
  were added for headings, and the in-app help covers headings, the Edit
  menu, background export, and remembered-annotation matching.

1.1.0 (2026-10-04)
------------------

Enhancements
^^^^^^^^^^^^

- Added a **Project > Export** submenu with three items: **Project file...**
  (JSON or ``.json.gz``, importable), **Old English...** and **Translation...**
  (plain ``.txt`` reading copies with official titles, verse indent and a line
  number every five verse lines, no notes or annotations). The reading-text
  items are disabled until there is text to export, and importing one of those
  ``.txt`` files now fails with an explanation instead of a confusing error.
- Highlighting is now layered: the highlighting mode, the selected token or
  span, and search matches are independent, so changing the mode no longer
  clears the selected span, and search matches always show on top.
- Pasting a copied annotation onto another token now gives the target a fresh
  updated time instead of the source's timestamps.
- Copying an annotation that cannot be validated is refused with "Cannot copy
  annotation: invalid data" and your previous copy is kept; the details are
  written to the application log (**Window > View Logs**).
- Starting the app on a database made by a newer version, or restoring such a
  backup, now tells you which version to install (or that it can't tell, with a
  link to the FAQ) instead of failing later. The FAQ has a new "Database
  version mismatch" entry.

Fixes
^^^^^

- Annotation fields now have one label and one order everywhere. The sidebar
  shows "Class", "Type", "Degree" and so on, matching the annotation form, and
  a value that is unset or unrecognised shows ``?``.
- Annotation presets store field codes instead of labels. Older presets and
  imports that used label forms for declension and verb class are repaired
  automatically, and presets can no longer save an invalid value for them.
- Corrected the annotation guide to match the annotation form: Governed Case
  lists Instrumental, and the Conjunction **Type** field (coordinating or
  subordinating) is documented.
- Fixed token-id search being lost when a sentence card first renders, and
  highlight colours not updating for every layer when the light/dark theme is
  switched while the app is running.
- Fixed verse-line numbering in the reading-text exports: lines are counted
  from the Old English text, a number appears whenever a stanza crosses a
  multiple of five, and the count restarts after prose.
- Backups and restores use SQLite's backup API, so pages still in the
  write-ahead log are no longer missed.
- A failed migration now restores the database that was backed up. Backup
  filenames no longer collide, and restoring a backup can no longer delete a
  backup before it is restored.
- Restoring a backup is refused when its database revision is not one this
  version knows, and an empty or missing backup file can no longer overwrite
  your database.
- Migrations run with foreign keys off on the database that was opened, so a
  table rebuild cannot delete child rows.
- When a failed migration cannot be rolled back automatically, the failure
  dialog now says so and names the backup to restore by hand, instead of
  claiming the database was restored.

Changed
^^^^^^^

- Switch to direnv from autoenv for environment management.
- Added the `make backup` and `make restore` commands to the Makefile, which backup your entire application data to a tar.gz file in the current directory and restore it respectively.
- A migration now takes a backup before and after it runs; both appear in the
  Restore dialog. Restoring a backup exits the application.
- Removed the unused ``migration/skip_until_version`` setting.
- Reworked the application internals toward Qt models and controllers (token
  table, search, project workspace, sentence cards). There are no intended
  behaviour changes.
- Docs: the architecture section now records ADRs 0003 to 0007, screenshots were
  retaken, and readthedocs installs only the documentation dependencies.

1.0.1 (2026-09-06)
------------------

Enhancements
^^^^^^^^^^^^

- Published the full Sphinx user's guide for readthedocs.org.

Fixes
^^^^^

- Fixed the macOS app bundle not including the Qt theme files, which
  silently left dark/light themes unavailable.
- Reduced macOS app startup time by switching the PyInstaller build from
  onefile to onedir mode, which previously required re-extracting the
  entire app on every launch.
- Fixed missing ``.ttf`` font files in the macOS PyInstaller bundle.
- Fixed dark text being used for OE token selection highlighting in dark
  mode.
- Fixed the Bosworth-Toller dictionary icon not following the light/dark
  theme.

Changed
^^^^^^^

- Renamed the ``OE_ANNOTATOR_*`` environment variables to
  ``AENGLISC_TOOLKIT_*`` (affects ``AENGLISC_TOOLKIT_TECTONIC_BINARY`` and
  ``AENGLISC_TOOLKIT_TECTONIC_BUNDLE``). Update any scripts or environment
  configuration that set the old names.
- Renamed the application log file from ``oe_annotator.log.json`` to
  ``aenglisc_toolkit.log.json``.

1.0.0 (2026-09-04)
------------------

Enhancements
^^^^^^^^^^^^

- Initial release.
