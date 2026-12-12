# Start Here

## What This App Is

Ænglisc Toolkit is a desktop applications intended to aid in translation of Old English/Anglo-Saxon text into idiomatic modern English (or your own language if it is not English).  All translation and word annotation is manual, and is done by the translator: Ænglisc Toolkit does not automatically translate or annotate Old English text.  The app is designed to help you keep translation and annotation work organized while you make the linguistic decisions.

Think of it as an efficiency scaffold for the translator: it provides structure, navigation, editing, and organization tools so human translation and annotation work can be done more efficiently.

## What This App Is Not

- It is not an automatic translator.
- It does not automatically assign morphological annotations for you.
- It does not disambiguate grammar or meaning for you.

## Typical Workflow

1. Create a new project or open an existing project.
2. Add or import Old English text and review sentence structure.
3. Annotate tokens and idioms.
4. Add notes and refine paragraph/section/chapter structure.
5. Review highlights, navigation, and translation text.
6. Export to DOCX, PDF or JSON.

## Opening and Deleting Projects

**File > Open Project...** and **File > Delete Project...** show your projects in a list. The same tools work in both.

- **Find a project by name**: type in the box above the list. The list narrows as you type. Capital and small letters count the same, length marks are ignored (`gōd` finds `god`), the dots on `ċ` and `ġ` are ignored, and `ð` is treated as `þ`. Only the project name is searched, not the dates.
- **Sort the list**: click a column heading (**Project Name**, **Last Modified** or **Created**). The most recently changed project is first until you choose another order.
- **Open Project**: typing a name highlights the first match when nothing is highlighted yet, so you can press **Enter** to open it. A project you have already clicked stays highlighted while it still matches what you type. **Open** stays greyed out until a project is highlighted.
- **Delete Project**: typing never highlights a project, so click the one you want to delete. **Export & Delete** and **Delete** stay greyed out until a project is highlighted. Pressing **Enter** does nothing here, so you must click **Delete** or **Export & Delete**.
- **Esc**: works from the list as well as the box. The first press clears the box, and a second press closes the dialog.
- If you have no projects, or nothing matches what you typed, the dialog says so in a message that replaces the list.

**Edit > Edit Project...** changes the title, source, translator and notes of the project that is open. The title is required, and **Save** stays greyed out while it is blank. Press **Cmd+Enter** / **Ctrl+Enter** to save from any field, or **Esc** to cancel.

## Main Interface Areas

- **Sentence cards**: Work area for OE text, Modern English translation, notes, and sentence-level structure actions. See **Working With a Sentence Card** below.
- **Token table**: Row-by-row token view for annotation details.
- **Details sidebar**: Focused view of selected token or idiom annotation data. A **SELECTED WORD** header shows where the word is (for verse, for example, "Line 4 · Lines 1–5"). Below it the word appears in large Old English type with its part of speech in the accent color, then one labelled row per field (the confidence shows as a bar with its percentage), then **ROOT DEFINITION** and **SENSE HERE** (shown as *Not set* until you fill it in). Click **Edit annotation…** at the bottom of the panel to open the annotation modal, the same one double-click or **Enter** opens. The **⋯** button next to it repeats the right-click word actions (**Remember globally**, **Remember for project**, **Propagate annotation**, **Force propagate meaning**) in the same order; it is disabled for an idiom. If the word's sentence is no longer on screen, Edit annotation says so in the status bar instead. It is a dock you can detach and reattach: drag its title bar off the window (or double-click the title bar) to detach it as a floating panel you can move to another monitor; drag it back to the left or right edge of the window, or double-click its title bar again, to reattach it. Hide or show it from **View > Word Details** (**Ctrl+Shift+D**). **View > Reset Layout** always reattaches it on the right.
- **Breadcrumb bar and Go menu**: Navigate the project hierarchy at the top of the main window. The breadcrumb shows the project, chapter and section; click the chapter or section name to pick another from a drop-down, and use the arrows beside it to step to the previous or next section. The **Go** menu has Previous and Next Section and Chapter.
- **Menus**: Project lifecycle, import/export, presets, backups, and Help Center.

The main window reopens at the size, position, and details panel position and size you last used, and it always fits the screen it opens on. If the layout ever looks wrong, choose **View > Reset Layout** to restore the default size and layout.

## Working With a Sentence Card

One sentence is **selected** at a time, except that a card you are editing stays selected. Click anywhere on a card (its header, Old English text, Modern English translation or notes), or select a word on it, to select it. A card you are not working on stays quiet: it shows its reference (for example `5 · ¶3 S5`) and a structure pill only if the sentence starts a chapter, section or paragraph, or is a heading.

The selected card shows the full header:

- **Structure pill**: names the sentence's role (**Chapter start**, **Section heading** and so on, or **Mark as**) and opens the menu for changing it. See [Headings](headings.html).
- **Highlight ▾**: choose **None**, **Part of speech**, **Case** or **Number** to colour the words by their annotation, with a clickable legend under the Old English. See [Annotation Guide](annotation-guide.html).
- **Edit (pen icon)**: edits the Old English text. Hover over it to see its tooltip and shortcut (**Cmd+E** / **Ctrl+E**). While you edit, **Save** and **Cancel** replace the pen and note icons. **Escape** also cancels the edit.
- **Add Note (note icon)**: adds a footnote to the words you selected (greyed out until you select a word range). See [Notes Guide](notes-guide.html).
- **... (more actions)**: Add Sentence (Before or After), Merge with Next, Token Table (a small table mark appears on the card while it is open), and, last, Delete.

The Modern English translation is plain text on a card you are not working on, and sits in a framed box on the selected card. Your first click on another card's translation selects that card and puts the cursor in the box in one step.

**Escape** cancels an Old English edit if you are in one. Otherwise it clears the selection. Every card action is also at the bottom of the **Edit** menu, with shortcuts listed in [Keyboard Shortcuts](keybindings.html).

## Data Safety Model

- Project data is stored locally in SQLite.
- Automatic and manual backups are available.
- JSON export/import is available for transfer and backup workflows.
- DOCX and PDF export are available for presentation and review output.

## Undo Model (Important)

- **Undo available** for sentence edits, annotation changes, note add/edit/delete, sentence add/delete/merge, and paragraph/section/chapter split/merge actions.
- **Undo not available** for project-level destructive actions like deleting a project.
- For operations that are not undoable, use backups and JSON export as safety steps.

## All Topics

- [Settings](settings.html)
- [Keyboard Shortcuts](keybindings.html)
- [Annotation Guide](annotation-guide.html)
- [Remembered Annotations](remembered-annotations.html)
- [Idioms Guide](idioms-guide.html)
- [Incremental Annotation](incremental-annotation.html)
- [Notes Guide](notes-guide.html)
- [Search Guide](search-guide.html)
- [Full Translation Window](full-translation-window.html)
- [Export Formatting](export-formatting.html)
- [Project Export/Import](project-export-import.html)
- [Automatic Backups](automatic-backups.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
- [Morphological Reference](morphological-reference.html)
- [Troubleshooting](troubleshooting.html)
