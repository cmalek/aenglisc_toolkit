# Notes Guide

## Overview

The Notes system allows you to attach explanatory notes to ranges of words in your Old English text. Notes are footnotes. Each one shows a small numbered pill in the Old English text, and the note itself is listed under the sentence card, like a footnote at the bottom of a page.

## Adding a Note

### Selecting Word Ranges

- Hold down **Shift** and click on the first word you want to include (this clears any word you had clicked, and the Word details panel empties)
- Hold down **Shift** and click on the last word (if you simply want a note for one word, Shift-Click twice on the same word)
- All words between the two points will be selected and highlighted; it does not matter where inside a word you click
- A third Shift-Click starts a new range

### Creating the Note

1. After selecting your word range, click the **Add Note** icon (a note with a plus) in the header of the selected sentence, next to the **Edit** pen icon, or press **Cmd+Shift+N** / **Ctrl+Shift+N**. The icon stays greyed out until you have selected a word range; its tooltip says "Shift-click a token range first", and once it is enabled the tooltip shows the shortcut. The header icons only show on the selected sentence, so click the sentence first if you do not see them.
2. A note dialog opens with:

   - The selected words (shown in italics and quoted)
   - A text area where you type the note body

3. Enter your note text in the text area
4. Click **Save** to add the note, or **Cancel** to discard it

### Note Numbering

- For each sentence, notes are automatically numbered starting from 1
- Numbers increase sequentially based on the note's position in the sentence
- Notes that appear earlier in the sentence have lower numbers
- After saving, the note number appears as a small pill after the last word in the selected range

## Viewing Notes

### In the Text Area

- Note numbers appear as small accent-coloured pills after the last word in each note's range
- Example: `Hwæt (1) we (2) Gar-Dena`, where the numbers are pills
- The pills are only visible when not in edit mode

### In the Footnotes Under the Card

- All notes for a sentence are displayed as footnotes under the card, below the Modern English translation
- Each footnote starts with its numbered pill, the same number that appears in the Old English text
- The highlighted words appear in italics and quoted at the start of the note
- Example: `1. "Hwæt" - This is an interjection meaning "Lo!" or "Listen!"`

## Editing Notes

1. **Double-click** on a footnote under the card
2. The note dialog will open with the current note text
3. Modify the text as needed
4. Click **Save** to update the note, or **Cancel** to discard changes

## Deleting Notes

1. **Double-click** on a footnote under the card
2. In the note dialog, click the **Delete** button
3. The note will be removed and remaining notes will be automatically renumbered

## Highlighting Word Ranges

- **Click** on a footnote under the card to highlight its associated words in the Old English text area
- This helps you quickly locate which words a note refers to

## Editing Mode Behavior

### When Editing Old English Text

- Note pills are **not** displayed in the editable text area
- This keeps the text clean and easy to edit
- When you save or cancel editing, the pills are restored

### Word Changes During Editing

The system automatically handles note associations when words change:

- **Adding words**: If you add words within a note's words range, they are automatically included in the note
- **Removing words**: If you remove words from a note's range, they are automatically removed from the note
- **Empty ranges**: If a note's words range becomes empty (all words deleted), the note is automatically deleted

## Best Practices

1. **Be specific**: Select the exact words range that your note refers to
2. **Use clear language**: Write notes that will be helpful when reviewing the text later
3. **Organize by position**: Notes are numbered by their position in the sentence, making it easy to follow along
4. **Review regularly**: Click on notes to highlight their words and verify they still refer to the correct text

## Keyboard Shortcuts

| Action | Shortcut |
|--------|----------|
| Select words range | **Shift+Click** first word, then **Shift+Click** last word |
| Add note | Click the **Add Note** icon in the header (after selecting words), or **Cmd+Shift+N** / **Ctrl+Shift+N** |
| Edit note | **Double-click** the footnote under the card |
| Highlight note words | **Click** the footnote under the card |

## Workflow Tips

1. Read through a sentence first to identify areas that need notes
2. Select words ranges carefully - you can always edit the note later if needed
3. Use notes to explain:

   - Unusual grammatical constructions
   - Historical or cultural context
   - Translation choices
   - Ambiguous interpretations
   - Cross-references to other parts of the text

4. Click on footnotes while reading to quickly see which words they refer to
5. Notes persist across sessions and are included in project exports

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
