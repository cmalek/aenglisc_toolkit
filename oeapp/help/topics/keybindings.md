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

**Note:** If copying an annotation shows "Cannot copy annotation: invalid data", nothing was copied and your previous copy is kept. The details are recorded in the application log (open it from **Window > View Logs**); please include the log when you report the problem.

## View

| Action | Shortcut |
|--------|----------|
| Show or hide Word Details (View > Word Details) | **Ctrl+Shift+D** |

## Editing

| Action | Shortcut |
|--------|----------|
| Save Project | **Ctrl+S** |
| **Undo** (Edit > Undo) | **Ctrl+Z** or **Alt+Backspace** |
| **Redo** (Edit > Redo) | **Ctrl+Y** or **Ctrl+Shift+Z** or **Alt+Shift+Backspace** |
| **Find** (Edit > Find): focus the search box | **Ctrl+F** |
| Export to DOCX | **Ctrl+Shift+E** |

## Help

| Action | Shortcut |
|--------|----------|
| Show Help | **F1** |

## Workflow Tips

1. Use **J** and **K** to quickly navigate between sentences
2. Use **→** and **←** to move between tokens within a sentence
3. Press **A** when a token is selected to open the annotation modal (works even when token table has focus)
4. Use letter keys (like **N**, **V**, etc.) in the token table for incremental search to find tokens starting with that letter
5. In the annotation modal, use single-letter shortcuts (N, V, A, etc.) to quickly select Part of Speech
6. Press **Enter** to apply annotations and return to editing
7. Use **T** to quickly jump to the translation field for the current sentence

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
- [When a Change Is Not Saved](when-a-change-is-not-saved.html)
