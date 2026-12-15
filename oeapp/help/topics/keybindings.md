# Keyboard Shortcuts

## Navigation

| Action | Shortcut |
|--------|----------|
| Next Word in OE Text | **→** (Right Arrow) |
| Previous Word in OE Text | **←** (Left Arrow) |
| Focus Translation Field | **T** |

## Annotation

| Action | Shortcut |
|--------|----------|
| Annotate Selected Word | **A** |
| Copy Annotation | **Cmd+C** / **Ctrl+C** |
| Paste Annotation | **Cmd+V** / **Ctrl+V** |
| In Annotation Modal: | |
| - Apply Annotation | **Enter** or **Return** |
| - Cancel | **Escape** |
| - Select POS (Noun) | **N** |
| - Select POS (Verb) | **V** |
| - Select POS (Adjective) | **A** |
| - Select POS (Pronoun) | **R** |
| - Select POS (Determiner) | **D** |
| - Select POS (Adverb) | **B** |
| - Select POS (Conjunction) | **C** |
| - Select POS (Preposition) | **E** |
| - Select POS (Interjection) | **I** |

**Note:** When the token table has focus, pressing **A** opens the annotation dialog. Other letter keys (including **N**, **V**, etc.) can be used for incremental search to find tokens starting with that letter.

**Note:** Copy and Paste annotation shortcuts only work when a token is selected. When editing text fields, these shortcuts work normally for text operations.

**Note:** If copying an annotation shows "Cannot copy annotation: invalid data", nothing was copied and your previous copy is kept. The details are recorded in the application log (open it from **View → View Logs**); please include the log when you report the problem.

## Sentence

These shortcuts act on the **selected sentence** (the card with the full header). They are also at the bottom of the **Edit** menu in the menu bar, which shows the same choices in this order: Edit Old English, Save OE, Cancel Edit, Add Note, Add Sentence After, Add Sentence Before, Merge with Next, Toggle Token Table, Mark as..., Delete Sentence. A choice that cannot be used right now is greyed out.

| Action | Shortcut |
|--------|----------|
| Edit Old English | **Cmd+E** / **Ctrl+E** |
| Save OE (while editing), or Save in Edit Project | **Cmd+Enter** / **Ctrl+Enter** |
| Cancel Edit (while editing) | **Escape** |
| Add Note (after selecting words) | **Cmd+Shift+N** / **Ctrl+Shift+N** |
| Add Sentence After | **Cmd+Shift+A** / **Ctrl+Shift+A** |
| Add Sentence Before | **Cmd+Option+A** / **Ctrl+Alt+A** |
| Merge with Next | **Cmd+Shift+M** / **Ctrl+Shift+M** |
| Toggle Token Table | **Cmd+T** / **Ctrl+T** |
| Mark as... (opens the structure pill menu) | **Cmd+Shift+P** / **Ctrl+Shift+P** |
| Delete Sentence | none (use the **...** menu or **Edit > Delete Sentence**) |

**Note:** **Escape** does one thing at a time. If you are editing Old English it cancels the edit. Otherwise it clears the selected sentence. (If the search box has text, or your cursor is in it, **Escape** clears the search first.)

**Note:** Cancel Edit and Delete have no shortcut of their own, so a stray key press cannot discard an edit or delete a sentence.

## Leaving Edit Mode

While a sentence is in **Old English edit mode** (you clicked **Edit Old English**), the app protects your unsaved changes. Moving to another section or chapter (the breadcrumb, its arrows, and the Go menu with its shortcuts), searching (the search box and the Find shortcut), the **Edit annotation** button and **...** menu in the details dock, opening the annotation dialog on another sentence (double-click, **Enter**, or the right-click menu), **File > New Project**, **Open Project**, **Delete Project** and **Import**, **Edit > Append OE text**, **Tools > Restore**, and **Edit > Undo** and **Redo** are paused. Undo and Redo still work on the text you are typing: with the cursor in the sentence being edited, the Undo and Redo shortcuts and the Edit menu undo and redo your typing there. **Save** keeps working. These controls are not greyed out; if you use one, the sentence's outline flashes and the status bar says "Finish editing the sentence first". If you try three times in a row, a message explains how to get out.

To leave edit mode:

- Click **Save** on the sentence (or use its shortcut) to keep your changes.
- Click **Cancel** on the sentence (or press **Escape**) to discard them.

Everything works as usual again as soon as the sentence is saved or cancelled.

## View

| Action | Shortcut |
|--------|----------|
| Show or hide Word Details (View > Word Details) | **Ctrl+Shift+D** |

## Application Logs window

These work in the Application Logs window (View → View Logs).

| Action | Shortcut |
|--------|----------|
| Copy the selected rows, as the exported text | **Cmd+C** (**Ctrl+C** on Windows and Linux) |
| Open the full text of the selected entry | **Enter** |

## Go

| Action | Shortcut |
|--------|----------|
| Previous Section (Go > Previous Section) | **Cmd+[** / **Ctrl+[** |
| Next Section (Go > Next Section) | **Cmd+]** / **Ctrl+]** |
| Previous Chapter (Go > Previous Chapter) | **Cmd+Shift+[** / **Ctrl+Shift+[** |
| Next Chapter (Go > Next Chapter) | **Cmd+Shift+]** / **Ctrl+Shift+]** |

**Note:** Previous and Next Section move across chapter boundaries. A choice with nowhere to go (for example Next Section on the last section) is greyed out.

## Editing

| Action | Shortcut |
|--------|----------|
| Save Project | **Ctrl+S** |
| **Undo** (Edit > Undo) | **Ctrl+Z** or **Alt+Backspace** |
| **Redo** (Edit > Redo) | **Ctrl+Y** or **Ctrl+Shift+Z** or **Alt+Shift+Backspace** |
| **Find** (Edit > Find): focus the search box | **Ctrl+F** |
| Previous search match (while in the search box) | **Shift+Enter** |
| Export to DOCX | **Ctrl+Shift+E** |

## Help

| Action | Shortcut |
|--------|----------|
| Show Help | **F1** |

## Workflow Tips

1. Use **J** and **K** to quickly navigate between sentences
2. Use **→** and **←** to move between tokens within a sentence
3. Press **Enter** when a word is selected in the Old English text, or **A** when a row is selected in the token table, to open the annotation modal
4. Use letter keys (like **N**, **V**, etc.) in the token table for incremental search to find tokens starting with that letter
5. In the annotation modal, use single-letter shortcuts (N, V, A, etc.) to quickly select Part of Speech
6. Press **Enter** to apply annotations and return to editing
7. Use **T** to quickly jump to the translation field for the current sentence

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
