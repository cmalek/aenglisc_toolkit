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
- **Open Project**: typing a name highlights the first match when nothing is highlighted yet, so you can press **Enter** to open it. A project you have already clicked stays highlighted while it still matches what you type. **OK** stays greyed out until a project is highlighted.
- **Delete Project**: typing never highlights a project, so click the one you want to delete. **Export & Delete** and **Delete** stay greyed out until a project is highlighted. Pressing **Enter** does nothing here, so you must click **Delete** or **Export & Delete**.
- **Esc**: works from the list as well as the box. The first press clears the box, and a second press closes the dialog.
- If you have no projects, or nothing matches what you typed, the dialog says so in a message that replaces the list.

## Main Interface Areas

- **Sentence cards**: Work area for OE text, Modern English translation, note actions, and sentence-level structure actions.
- **Token table**: Row-by-row token view for annotation details.
- **Details sidebar**: Focused view of selected token or idiom annotation data. It is a dock you can detach and reattach: drag its title bar off the window (or double-click the title bar) to detach it as a floating panel you can move to another monitor; drag it back to the left or right edge of the window, or double-click its title bar again, to reattach it. Hide or show it from **View > Word Details** (**Ctrl+Shift+D**). **View > Reset Layout** always reattaches it on the right.
- **Chapter/Section toolbar**: Navigate project hierarchy at the top of the main window.
- **Menus**: Project lifecycle, import/export, presets, backups, and Help Center.

The main window reopens at the size, position, and details panel position and size you last used, and it always fits the screen it opens on. If the layout ever looks wrong, choose **View > Reset Layout** to restore the default size and layout.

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
