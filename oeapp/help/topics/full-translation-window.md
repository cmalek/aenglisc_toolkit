# Full Translation Window

## Overview

The Full Translation Window is a reading and export view for a single project. It shows the whole Old English text and the Modern English translation in a table, one row per sentence or verse line, with your notes and word details close by while you read. You cannot edit in this window.

## How to Open It

1. Open a project.
2. Use **View → Full Translation**, press **Ctrl+Shift+F**, or click the **Full translation** button in the main toolbar.

The window title is `Full Translation - <project name>`.

## What You Can Do in This Window

### Read the Full Text

The text is one table per chapter, and one scrollbar moves the whole window. From left to right:

- **Gutter**: paragraph numbers for prose, and verse line numbers for verse.
- **Old English**.
- **Modern English**.

Rows line up, so each Old English line sits level with its translation. In verse, the pause in the middle of a line (the caesura) is shown as a gap.

Above the table, a header shows the project title and its source and translator, with a **Project info** button.

Line numbers are counted differently in three places:

- This window labels the first line of each stanza.
- The reading-text export numbers every fifth line.
- The PDF numbers the end of a stanza.

### Switch Between Old English, Side by Side and Modern English

Use the three buttons in the toolbar to show **Old English** only, **Side by side**, or **Modern English** only. The window opens side by side each time; it does not remember your last choice.

### Headings

Chapter, section, and subsection headings are sentences in that flow. They are not printed again as a separate title. In the side-by-side view a heading's Old English sits in the left column and its Modern English in the right, level with each other. See **Headings** for which sentence can be which heading, and for capitals, weight, and page breaks.

### Search Across the Full Project

- Type in the toolbar search field to highlight matches in the Old English text, the Modern English text, and the note list.
- The counter in the field reads `n / m`: the match you are on and the total. It reads **Searching…** while a long search runs, and shows a count such as `500+` when there are more matches than it keeps.
- Press **Enter** or the down arrow button for the next match, and **Shift+Enter** or the up arrow button for the previous one. The current match is orange with an underline; other matches stay yellow.
- Press **Esc** to clear the search.

### Notes

- Each note shows as a small accent-coloured number pill after the last word of its range, in the text and in the notes list.
- The **Notes** bar at the bottom of the window lists the sentence notes. Click the bar, or the **Notes** button in the toolbar, to open and close the list. The window remembers whether it was open. The number on the toolbar button is the total number of sentence notes in the project. The button is greyed out when the project has none.
- Click a pill in the text, or a note in the list, to select that note and tint its words. Click again to clear it. Shift+click and Ctrl+click do nothing special here.
- The part-of-speech, case and number underlines and the legend appear on sentence cards only, not in this window.

### Project Info

The **Project info** button in the header opens a read-only box with the title, source, translator, project notes, and when the project was created and last changed.

### Use Word/Idiom Details

- Click a word in the Old English column to open the **Word details** dock. You can also open or close it with the **Word details** button in the toolbar.
- The dock shows annotation information for the selected word or idiom. It is read-only.
- Drag the dock's title bar to detach it into its own window.

### Navigate Back to Main Editor Context

- Double-clicking Old English text scrolls the main window to the corresponding sentence and selects its card, so the header buttons and the sentence actions in the Edit menu act on it straight away.

## Exporting PDF from Full Translation Window

Use the **Export PDF** button in the toolbar.

1. Click **Export PDF**.
2. Choose a file location and name.
3. Save as `.pdf`.

A progress dialog stays open while the PDF compiles. **Cancel** stops the compile. This window waits until the compile finishes or you cancel it. The application does not freeze.

The PDF is generated using a LaTeX-based layout pipeline for high-quality print output.

## PDF Structure

The exported PDF includes these sections in this order:

1. **Title**: `Translation: <project title>`
2. **Source** line (if set)
3. **Translator** line (if set)
4. **Two side-by-side columns**

   - Left: Old English
   - Right: Translation
   - Notes appear as real footnotes in the Old English flow

5. **About this text** (only if project-level notes exist)
6. **Glossary**

   - Legend
   - Alphabetized entries
   - Three-column glossary layout

## Notes About Footnotes and Glossary

- Footnote markers are placed from note spans and rendered as real PDF footnotes.
- The glossary is built from word annotations (normalized root + part of speech groupings).
- Root display preserves original diacritics/dashes and can show alternate variants.
- Attested forms can include an italicized contextual sense in parentheses when provided.
- Verb entries can include contextual markers such as `[impers]`, `[intrans]`, and `(+ inf)`.

## Back to Start Here

- [Start Here](start-here.html)
