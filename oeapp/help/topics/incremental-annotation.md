# Incremental Annotation

## Philosophy

Old English annotation is an iterative process. You don't need to annotate everything perfectly on the first try. The system supports incremental refinement of your annotations.

## Workflow

### Step 1: Basic POS Tagging

Start by identifying the Part of Speech for each word:

- Select the word and press **Enter** or double-click it
- Select POS (N, V, A, etc.)
- Press **Enter** to apply

### Step 2: Add Grammatical Features

Later, return to word and add morphological details:

- Select the word again
- Press **Enter** (or **A** in the token table)
- The modal remembers your previous POS selection
- Add gender, number, case, etc.
- Press **Enter** to update

### Step 3: Refinement

Continue refining as you work:

- Add verb class, tense, mood
- Specify declension types
- Include preposition cases

## Partial Annotations

All annotation fields are optional. You can:

- Leave fields empty if unknown
- Fill in only what you're certain about
- Add more details later

## Confidence Levels

Set a confidence percentage (0-100):

- Helps track annotation quality
- Useful for statistical analysis
- Can filter by confidence level later

## TODO Markers

Use the **TODO** checkbox to mark annotations needing further work:

- Helps track incomplete annotations
- Can filter to show only TODO items
- Useful for project management

## Best Practices

1. **Start broad**: Begin with POS tags across the entire text
2. **Work systematically**: Process one sentence at a time
3. **Refine incrementally**: Add details as you become more familiar with the text
4. **Use confidence level**: Indicate your level of certainty with the confidence slider rather than guessing
5. **Review regularly**: Periodically review and refine your annotations

## Keyboard Efficiency

The annotation modal remembers your last-used values for each POS type:

- First noun: Fill in all fields
- Subsequent nouns: Previous values are restored automatically
- Adjust only what differs
- Press **Enter** to apply quickly

This makes annotating similar words much faster!

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
