# Full Translation Window

## Overview

The Full Translation Window is a focused reading and export view for a single project. It presents the entire Old English text and Modern English translation side by side, with project notes and word details available while you read.

## How to Open It

1. Open a project.
2. Use **View → Full Translation**.

The window title is `Full Translation - <project name>`.

## What You Can Do in This Window

### Read the Full Text Side by Side

- Left pane: full Old English text.
- Right pane: full Modern English translation.
- Scrolling is synchronized.

Chapter, section, and subsection headings are sentences in that flow. They are not printed again as a separate title. See **Headings** for which sentence can be which heading, and for capitals, weight, and page breaks.

### Search Across the Full Project

- Use the toolbar search field to highlight matches in:

    - Old English text
    - Modern English text
    - Note list

### Highlighting

- The part-of-speech, case and number underlines and the legend appear on sentence cards only, not in this window.

### Inspect Notes in Context

- Notes are listed under the text panes.
- Click a note to highlight the corresponding word span in the Old English pane.
- Click again to clear the note highlight.

### Use Word/Idiom Details

- Click a word in the Old English pane to open the details sidebar.
- The sidebar shows annotation information for the selected word/idiom.

### Navigate Back to Main Editor Context

- Double-clicking OE text scrolls the main window to the corresponding sentence and selects its card, so the header buttons and the sentence actions in the Edit menu act on it straight away.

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
